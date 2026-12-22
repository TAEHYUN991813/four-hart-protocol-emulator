# MIL-STD-1553B 원문으로 쓴 독립 모델(Manchester II, sync, 홀수 parity, 응답 시간, zero crossing 허용치)로 mil1553.pe 의 BC 와 RT 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/mil1553.pe. Run from a private run directory (docs/mil1553.md),
COCOTB_TEST_MODULES=test_mil1553; MIL_FW selects another firmware file (controls).

The model is written from MIL-STD-1553B (21 September 1978) with Notice 2 (8 September
1986), not from the firmware:
- 4.3.3.2: a logic one is a positive pulse followed by a negative pulse, a zero the
  reverse, with a zero crossing at the middle of every bit time;
- 4.3.3.3: 1.0 Mbit/s; 4.3.2: most significant bit first; 4.3.3.4: 20 bit times per word;
- 4.3.3.5.1.1, 4.3.3.5.3.1: command and status sync positive for 1.5 bit times, then
  negative for 1.5; 4.3.3.5.2.1: data sync negative, then positive;
- 4.3.3.5.1.x: command word = RT address (5 bits), T/R (1 = transmit), subaddress/mode
  (00000 and 11111 = mode code), word count (00000 = 32); 4.3.3.5.1.7: mode codes from
  10000 on carry one data word; odd parity;
- 4.3.3.5.3.x: status word = RT address, message error (bit time 9), ..., broadcast
  command received (bit time 15), ...;
- 4.3.3.6.1: command and data words contiguous, no gaps;
- 4.3.3.7: intermessage gap at least 4.0 us, mid-bit crossing of the last bit to the
  mid-sync crossing of the next command;
- 4.3.3.8: response time 4.0 to 12.0 us, mid-bit crossing of the last bit to the mid-sync
  crossing of the status word; 4.3.3.9: no-response time-out at least 14.0 us;
- 4.5.2.1.1.2: transmitter zero crossings within 25 ns of the ideal, measured with respect
  to the previous zero crossing (0.5, 1.0, 1.5, 2.0 us +-25 ns);
- 4.5.2.1.2.1: the receiver takes zero crossings up to +-150 ns off the ideal with respect
  to the previous zero crossing;
- 4.4.1.1, 4.4.3.x: invalid words and messages get no status word.
The logic pins follow a transceiver such as the Holt HI-1573 (TX/TX-bar, both low = not
driving; RX high for a positive bus, RX-bar for negative, both low when idle). Only the
pin numbers, the host byte layout and the data memory addresses come from the firmware
header. Results are printed as '1553 ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("MIL_FW", os.path.join(HERE, "..", "firmware", "mil1553.pe"))
BTXP, BTXN, RP, RN, RTXP, RTXN = 0, 1, 2, 3, 4, 5
RTADR = 11
RME, RBCR = 12, 13
RCMD, RRSP, RWERR, RMERR = 18, 19, 20, 21
RBUF = 0xA0
HALF = 25  # clocks per half bit


# ---------------------------------------------------------------- MIL-STD-1553B model
def parity(data):
    """Odd parity bit over the 16 data bits."""
    return 1 - bin(data).count("1") % 2


def halves(data, sync, bad_parity=False):
    """The 40 half-bit levels of a word (+1 positive, -1 negative)."""
    h = [1, 1, 1, -1, -1, -1] if sync == "C" else [-1, -1, -1, 1, 1, 1]
    bits = [(data >> (15 - i)) & 1 for i in range(16)] + [parity(data) ^ bad_parity]
    for v in bits:
        h += [1, -1] if v else [-1, 1]
    return h


def decode(h):
    """40 half-bit levels -> (sync 'C'/'D', data, why) with why None for a valid word."""
    if h[:6] == [1, 1, 1, -1, -1, -1]:
        sync = "C"
    elif h[:6] == [-1, -1, -1, 1, 1, 1]:
        sync = "D"
    else:
        return None, None, "sync"
    bits = []
    for k in range(17):
        a, b = h[6 + 2 * k], h[7 + 2 * k]
        if (a, b) not in ((1, -1), (-1, 1)):
            return sync, None, "manchester"
        bits.append(1 if a == 1 else 0)
    data = sum(v << (15 - i) for i, v in enumerate(bits[:16]))
    if bits[16] != parity(data):
        return sync, data, "parity"
    return sync, data, None


def command(rta, tr, sa, wc):
    return rta << 11 | tr << 10 | sa << 5 | (wc & 31)


def status(rta, me=0, bcr=0):
    return rta << 11 | me << 10 | bcr << 4


def nwords(cmd):
    """Data words of a message and their direction (True: RT to BC), from the command."""
    tr, sa, wc = (cmd >> 10) & 1, (cmd >> 5) & 31, cmd & 31
    if sa in (0, 31):
        return (1 if wc >= 16 else 0), bool(tr)
    return (wc or 32), bool(tr)


# ---------------------------------------------------------------- pins
def _int(sig):
    try:
        return int(sig.value)
    except ValueError:
        return 0


class Pair:
    """Records the state of a TX pair: +1 (P high), -1 (N high), 0 (both low), 2 (both
    high), with the clock of each change; collects finished transmissions (from a change
    away from 0 to the return to 0)."""

    def __init__(self, b, pp, pn):
        self.lp, self.ln = b.line(pp), b.line(pn)
        self.ev = []
        self.txs = []
        self.new = Event()
        self.start = None
        cocotb.start_soon(self._run())

    def state(self):
        p, n = _int(self.lp), _int(self.ln)
        return {(1, 0): 1, (0, 1): -1, (0, 0): 0}.get((p, n), 2)

    async def _run(self):
        while True:
            await First(self.lp.value_change, self.ln.value_change)
            await ReadOnly()
            s, c = self.state(), now_clk()
            if self.ev and self.ev[-1][0] == c:
                self.ev[-1] = (c, s)
            elif not self.ev or self.ev[-1][1] != s:
                self.ev.append((c, s))
            if s not in (0, 2) and self.start is None:
                self.start = len(self.ev) - 1
            elif s == 0 and self.start is not None:
                self.txs.append(self.ev[self.start:])
                self.start = None
                self.new.set()

    async def wait_tx(self, timeout_us):
        """The next finished transmission, or None if none has started within timeout_us."""
        n = len(self.txs)
        t0 = get_sim_time("us")
        while len(self.txs) == n:
            left = timeout_us - (get_sim_time("us") - t0)
            if left <= 0:
                if self.start is None:
                    return None
                left = 100
            self.new.clear()
            await First(self.new.wait(), Timer(left, unit="us"))
        return self.txs[n]


def tx_words(tx):
    """Words of one transmission, sampled in the middle of every ideal half bit."""
    start, end = tx[0][0], tx[-1][0]
    n = round((end - start) / (40 * HALF))
    lv = []
    for j in range(40 * n):
        t = start + HALF / 2 + HALF * j
        s = 0
        for c, v in tx:
            if c > t:
                break
            s = v
        lv.append(s)
    return [decode(lv[40 * k:40 * k + 40]) for k in range(n)]


def tx_timing(tx):
    """MIL-STD-1553B 4.5.2.1.1.2 on a recorded transmission: every zero crossing within
    25 ns of 0.5, 1.0, 1.5 or 2.0 us after the previous one; the first crossing 1.5 us
    after the start, the end 0.5 or 1.0 us after the last crossing, the length a whole
    number of 20 us words; no other states inside. Returns (worst deviation in clocks,
    crossing clocks)."""
    states = [s for _, s in tx[:-1]]
    assert all(s in (1, -1) for s in states), f"states {sorted(set(states))} inside a transmission"
    cross = [c for (c, s), (_, p) in zip(tx[1:-1], tx[:-2]) if s == -p]
    worst = 0
    pts = [tx[0][0]] + cross
    for a, b in zip(pts, pts[1:]):
        iv = b - a
        k = round(iv / HALF)
        assert k in (1, 2, 3, 4) and abs(iv - k * HALF) <= 1.25, \
            f"crossing interval {iv} clocks at {b} (from start: {[c - tx[0][0] for c in pts]})"
        worst = max(worst, abs(iv - k * HALF))
    assert cross[0] - tx[0][0] in (74, 75, 76), f"sync first half {cross[0] - tx[0][0]} clocks"
    tail = tx[-1][0] - cross[-1]
    assert min(abs(tail - 25), abs(tail - 50)) <= 1.25, f"last half bit {tail} clocks"
    length = tx[-1][0] - tx[0][0]
    assert length % (40 * HALF) in (0, 1, 40 * HALF - 1), f"transmission {length} clocks"
    return worst, cross


class Bus:
    """The bus the chip hears on RP/RN: the model terminal's level or'ed with the chip's
    two transmitters (the pins it drives). Zero delay."""

    def __init__(self, b):
        self.b, self.dut, self.m = b, b.dut, 0
        self._apply()
        cocotb.start_soon(self._run())

    def _apply(self):
        oe, out = _int(self.dut.uio_oe), _int(self.dut.uio_out)
        on = oe & out
        p = self.m == 1 or bool(on & (1 << BTXP)) or bool(on & (1 << RTXP))
        n = self.m == -1 or bool(on & (1 << BTXN)) or bool(on & (1 << RTXN))
        self.b.drive(RP, int(p))
        self.b.drive(RN, int(n))

    async def _run(self):
        while True:
            await First(self.dut.uio_out.value_change, self.dut.uio_oe.value_change)
            self._apply()

    def level(self, v):
        self.m = v
        self._apply()

    async def send(self, words, half_ps=500_000, disp=None):
        """Send words [(data, sync, bad_parity)] back to back. disp(kind, j) returns a
        displacement in ps for the crossing between halves j-1 and j (kind 'mid', 'bnd',
        'sync', 'word'). Returns the sim time (ps) of the last mid-bit crossing."""
        lv = []
        for w in words:
            lv += halves(*w)
        t0 = get_sim_time("ps")
        changes = [(0, lv[0])]
        last_mid = None
        for j in range(1, len(lv)):
            if lv[j] != lv[j - 1]:
                r = j % 40
                kind = "word" if r == 0 else "sync" if r == 3 else "mid" if (r - 6) % 2 else "bnd"
                t = j * half_ps + (disp(kind, j) if disp else 0)
                changes.append((t, lv[j]))
                if j == len(lv) - 1:
                    last_mid = t
        changes.append((len(lv) * half_ps, 0))
        now = 0
        for t, v in changes:
            if t > now:
                await Timer(t - now, unit="ps")
                now = t
            self.level(v)
        return t0 + last_mid


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def start(dut, harts, rtadr=5, defines=None):
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    words, _ = await load(b, fw_text(), harts, defines,
                          data={RTADR: rtadr, RME: 0, RBCR: 0, RCMD: 0, RRSP: 0, RWERR: 0, RMERR: 0})
    await ClockCycles(dut.clk, 200)
    return b, bus, len(words)


async def rt_counters(b):
    """(commands, responses, word errors, message errors)."""
    if isinstance(b, Host):
        return tuple(await b.mem(RCMD, 4))
    return tuple(await mem(b, RCMD, 4))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_1553_model(dut):
    """The model alone: sync shapes, Manchester one = positive then negative, odd parity,
    word count 0 = 32, mode codes from 16 carry a word."""
    assert halves(0, "C")[:8] == [1, 1, 1, -1, -1, -1, -1, 1]
    assert halves(0x8000, "D")[:8] == [-1, -1, -1, 1, 1, 1, 1, -1]
    assert halves(0, "C")[-2:] == [1, -1]  # 16 zeros: the parity bit is a one
    assert halves(1, "C")[-2:] == [-1, 1]
    assert nwords(command(5, 0, 1, 0)) == (32, False)
    assert nwords(command(5, 1, 0, 2)) == (0, True)
    assert nwords(command(5, 0, 31, 17)) == (1, False)
    rng = random.Random(1)
    for _ in range(200):
        d = rng.randrange(1 << 16)
        s = rng.choice("CD")
        assert decode(halves(d, s)) == (s, d, None)
        assert decode(halves(d, s, True))[2] == "parity"
    dut._log.info("1553 model: syncs, Manchester II, odd parity, word count and mode code rules")


async def bc_message(h, bc, cmd, data=()):
    """Host side of one BC message: returns (code, status, time ticks, data words)."""
    n0 = len(h.got)
    h.out += [cmd >> 8, cmd & 0xFF] + [x for d in data for x in (d >> 8, d & 0xFF)]
    await h.wait_got(n0 + 5, 3000)
    code, sh, sl, th, tl = h.got[n0:n0 + 5]
    nw, to_bc = nwords(cmd)
    words = []
    if code == 0 and to_bc:
        await h.wait_got(n0 + 5 + 2 * nw, 3000)
        g = h.got[n0 + 5:n0 + 5 + 2 * nw]
        words = [g[2 * i] << 8 | g[2 * i + 1] for i in range(nw)]
    return code, sh << 8 | sl, th << 8 | tl, words


class ModelRT:
    """A remote terminal model on the bus: answers the BC's commands to its address with
    a status word at a chosen response time, and data words for transmit commands."""

    def __init__(self, bus, bc, rta=5):
        self.bus, self.bc, self.rta = bus, bc, rta
        self.resp_us, self.mode = 6.0, "ok"
        self.store = {}
        self.log = []
        self.answered = []  # (message index, last mid-bit crossing of the answer in ps)
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            tx = await self.bc.wait_tx(1e9)
            words = tx_words(tx)
            _, cross = tx_timing(tx)
            cmd = words[0][1]
            last_mid = cross[-1] * CLK_PS
            self.log.append((tx, words, last_mid))
            if cmd is None or (cmd >> 11) != self.rta or self.mode == "silent":
                continue
            nw, to_bc = nwords(cmd)
            if not to_bc:
                self.store[(cmd >> 5) & 31] = [w[1] for w in words[1:]]
            st = status(self.rta if self.mode != "addr" else self.rta + 1)
            out = [(st, "C", self.mode == "parity")]
            if to_bc:
                src = self.store.get((cmd >> 5) & 31, [])
                dw = [src[i] if i < len(src) else 0x1000 + i for i in range(nw)]
                if self.mode == "short":
                    dw = dw[:-1]
                out += [(d, "D", False) for d in dw]
            # status mid-sync crossing resp_us after the last mid-bit crossing
            t_start = last_mid + round(self.resp_us * 1e6) - 1_500_000
            await Timer(t_start - get_sim_time("ps"), unit="ps")
            self.mid_sync = t_start + 1_500_000
            self.answered.append((len(self.log) - 1, await self.bus.send(out)))


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_1553_bc(dut):
    """Hart 0 alone (BC) against a model RT at address 5: receive commands with data words,
    a transmit command, mode code 2, responses at 4.0, 6.0, 12.0 and 13.9 us, no response,
    a status from another address, a status with even parity, a missing data word, a
    broadcast; every BC transmission timed to the clock."""
    b, bus, nw = await start(dut, 1)
    bc = Pair(b, BTXP, BTXN)
    rt = ModelRT(bus, bc)
    h = Host(b)
    rng = random.Random(3)
    results = []

    async def msg(cmd, data, mode, resp_us, want_code):
        rt.mode, rt.resp_us = mode, resp_us
        code, st, ticks, words = await bc_message(h, bc, cmd, data)
        tx, dec, last_mid = rt.log[-1]
        assert [d[2] for d in dec] == [None] * len(dec), f"BC words invalid: {dec}"
        assert [d[0] for d in dec] == ["C"] + ["D"] * len(data), f"syncs {dec}"
        assert [d[1] for d in dec] == [cmd] + list(data), "BC words differ"
        assert code == want_code, f"command {cmd:04x} mode {mode}: code {code}, want {want_code}"
        if code == 0:
            real = (rt.mid_sync - last_mid) / 40_000
            assert abs(ticks - real) <= 2, f"BC response time {ticks} ticks, real {real:.1f}"
            results.append((resp_us, ticks, real))
        return code, st, words

    d4 = [rng.randrange(1 << 16) for _ in range(4)]
    await msg(command(5, 0, 1, 4), d4, "ok", 6.0, 0)
    code, st, words = await msg(command(5, 1, 1, 4), [], "ok", 4.0, 0)
    assert st == status(5) and words == d4, f"transmit: status {st:04x} words {words}"
    d32 = [rng.randrange(1 << 16) for _ in range(32)]
    await msg(command(5, 0, 2, 0), d32, "ok", 12.0, 0)
    code, st, words = await msg(command(5, 1, 2, 0), [], "ok", 13.9, 0)
    assert words == d32, "32 words back"
    code, st, words = await msg(command(5, 1, 0, 2), [], "ok", 6.0, 0)  # transmit status word
    assert st == status(5) and words == []
    # 4.3.3.9: the BC waits at least 14.0 us, so a status whose mid-sync comes 14.0 us
    # after the last mid-bit crossing must still be taken.
    code, st, words = await msg(command(5, 1, 0, 2), [], "ok", 14.0, 0)
    assert st == status(5) and words == []
    await msg(command(5, 1, 1, 2), [], "silent", 6.0, 1)
    await msg(command(5, 1, 1, 2), [], "addr", 6.0, 3)
    await msg(command(5, 1, 1, 2), [], "parity", 6.0, 2)
    await msg(command(5, 1, 1, 3), [], "short", 6.0, 4)
    await msg(command(31, 0, 1, 2), [0x1234, 0x5678], "ok", 6.0, 5)
    await msg(command(5, 0, 3, 1), [0xBEEF], "ok", 6.0, 0)
    await h.stop()
    # clock-exact timing of every BC transmission, and the gap between messages
    worst = 0
    for tx, _, _ in rt.log:
        w, _ = tx_timing(tx)
        worst = max(worst, w)
    gaps = []
    ans = dict(rt.answered)
    for k in range(1, len(rt.log)):
        _, c1 = tx_timing(rt.log[k][0])
        end = ans.get(k - 1, rt.log[k - 1][2])  # last mid-bit crossing of the message before
        gaps.append((c1[0] * CLK_PS - end) / 1e6)
    assert min(gaps) >= 4.0, f"intermessage gaps {gaps}"
    assert await late(b) == (0, 0)
    dut._log.info(f"1553 bc: {len(rt.log)} messages, words as sent, codes right; zero crossings at most "
                  f"{worst} clocks ({worst * 20} ns) off; response times (model us, BC ticks, real ticks) "
                  f"{results}; shortest gap to the next command's mid-sync {min(gaps):.2f} us; words {nw}")


class ModelBC:
    """A bus controller model: sends commands and data words on the bus and times the
    RT's answer from its own last mid-bit crossing."""

    def __init__(self, bus, rtpair):
        self.bus, self.rt = bus, rtpair

    async def message(self, cmd, data=(), bad=None, disp=None, half_ps=500_000):
        """bad: (word index, 'parity'|'count') to spoil the message. Returns
        (response time in us or None, decoded RT words, transmission)."""
        words = [(cmd, "C", False)] + [(d, "D", False) for d in data]
        if bad and bad[1] == "parity":
            k = bad[0]
            words[k] = (words[k][0], words[k][1], True)
        if bad and bad[1] == "count":
            words = words[:-1]
        last_mid = await self.bus.send(words, half_ps, disp)
        tx = await self.rt.wait_tx(30)
        await Timer(6, unit="us")
        if tx is None:
            return None, None, None
        _, cross = tx_timing(tx)
        return (cross[0] * CLK_PS - last_mid) / 1e6, tx_words(tx), tx


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_1553_rt(dut):
    """Hart 1 alone (RT 5) against a model BC: receive and transmit commands (4 and 32
    words), a command to RT 6, broadcast receive, mode code 2, a missing data word, a data
    word with even parity, a command with even parity; response times 4.0 to 12.0 us;
    status bits ME and BCR; every RT transmission timed to the clock."""
    b, bus, nw = await start(dut, 2)
    rtp = Pair(b, RTXP, RTXN)
    bc = ModelBC(bus, rtp)
    rng = random.Random(5)
    resp = []
    worst = 0
    sent = {"good": 0, "answered": 0, "count": 0, "parity data": 0, "parity command": 0}

    async def expect(cmd, data, want, bad=None):
        nonlocal worst
        r, words, tx = await bc.message(cmd, data, bad)
        if bad:
            sent[bad[1] if bad[1] == "count" else "parity data" if bad[0] else "parity command"] += 1
        elif (cmd >> 11) in (5, 31):
            sent["good"] += 1
        sent["answered"] += r is not None
        if want is None:
            assert r is None, f"command {cmd:04x}: answered {words}"
            return None
        assert r is not None, f"command {cmd:04x}: no answer"
        assert 4.0 <= r <= 12.0, f"response time {r:.3f} us"
        resp.append(round(r, 3))
        w, _ = tx_timing(tx)
        worst = max(worst, w)
        assert [x[2] for x in words] == [None] * len(words), f"RT words invalid {words}"
        assert [x[0] for x in words] == ["C"] + ["D"] * (len(words) - 1)
        got = [x[1] for x in words]
        assert got == want, f"command {cmd:04x}: RT sent {[hex(x) for x in got]}, want {[hex(x) for x in want]}"
        return got

    d4 = [rng.randrange(1 << 16) for _ in range(4)]
    await expect(command(5, 0, 1, 4), d4, [status(5)])
    await expect(command(5, 1, 1, 4), [], [status(5)] + d4)
    d32 = [rng.randrange(1 << 16) for _ in range(32)]
    await expect(command(5, 0, 1, 0), d32, [status(5)])
    await expect(command(5, 1, 1, 0), [], [status(5)] + d32)
    await expect(command(6, 1, 1, 2), [], None)  # another RT
    await expect(command(31, 0, 1, 2), [0x1111, 0x2222], None)  # broadcast: no answer
    await expect(command(5, 1, 0, 2), [], [status(5, bcr=1)])  # transmit status word: BCR
    await expect(command(5, 1, 1, 2), [], [status(5), 0x1111, 0x2222])  # BCR cleared
    await expect(command(5, 0, 1, 3), [1, 2, 3], None, bad=(0, "count"))  # 2 of 3 words
    await expect(command(5, 1, 31, 2), [], [status(5, me=1)])  # transmit status word: ME
    await expect(command(5, 0, 1, 2), [7, 8], None, bad=(2, "parity"))  # data word parity
    await expect(command(5, 0, 1, 2), [7, 8], None, bad=(0, "parity"))  # command parity
    await expect(command(5, 1, 0, 2), [], [status(5, me=1)])
    await expect(command(5, 0, 1, 1), [0xA5A5], [status(5)])  # ME cleared
    c = await rt_counters(b)
    # The RT's counters against what the model BC sent and saw on the pins: valid commands
    # to RT 5 or broadcast, status words seen, command words with even parity, messages
    # with a missing or an invalid data word.
    assert c == (sent["good"], sent["answered"], sent["parity command"],
                 sent["count"] + sent["parity data"]), f"RT counters {c}, the model BC sent {sent}"
    assert await late(b) == (0, 0)
    dut._log.info(f"1553 rt: answers as the standard says; response times {sorted(set(resp))} us; zero "
                  f"crossings at most {worst} clocks off; counters (commands, responses, word errors, "
                  f"message errors) {c}; words {nw}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_1553_rt_mode_codes(dut):
    """Hart 1 alone (RT 5): mode commands through subaddress 0 and 31, mode codes below 16
    (no data word) and from 16 on (one data word), both directions. These are the longest
    decision paths between `tset RTDLY` and the answer (tools/petime.py, docs/petime.md), so
    the late flag is read after every message and the response time must be the same for
    every command."""
    b, bus, _ = await start(dut, 2)
    bc = ModelBC(bus, Pair(b, RTXP, RTXN))
    await bc.message(command(5, 0, 1, 1), [0x3C5A])      # RBUF word 0
    resp = {}
    for sa in (0, 31):
        for tr, mc, data, want in ((1, 1, [], [status(5)]),
                                   (1, 16, [], [status(5), 0x3C5A]),
                                   (1, 31, [], [status(5), 0x3C5A]),
                                   (0, 17, [0x3C5A], [status(5)]),
                                   (0, 31, [0x3C5A], [status(5)]),
                                   (0, 15, [], [status(5)])):
            cmd = command(5, tr, sa, mc)
            r, words, _ = await bc.message(cmd, data)
            assert r is not None, f"command {cmd:04x}: no answer"
            assert [x[1] for x in words] == want and all(x[2] is None for x in words), \
                f"command {cmd:04x}: RT sent {words}"
            assert 4.0 <= r <= 12.0, f"command {cmd:04x}: response time {r:.3f} us"
            flags = await late(b)
            assert flags == (0, 0), f"command {cmd:04x} (SA {sa}, T/R {tr}, mode code {mc}): late flags {flags}"
            resp[(sa, tr, mc)] = round(r, 3)
    assert max(resp.values()) - min(resp.values()) <= 0.045, f"response times differ: {resp}"
    dut._log.info(f"1553 rt mode codes: 12 mode commands answered, late flags 0, response times "
                  f"{sorted(set(resp.values()))} us")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_1553_rt_tolerance(dut):
    """Hart 1 alone: commands whose zero crossings are moved +-150 ns (4.5.2.1.2.1) in four
    patterns (every mid-bit crossing late or early, every bit-boundary crossing late or
    early) and +-75 ns at random, and bit rates of 1 Mbit/s +-0.1 %; then the largest
    displacement and rate error that still work, found by stepping."""
    b, bus, _ = await start(dut, 2)
    rtp = Pair(b, RTXP, RTXN)
    bc = ModelBC(bus, rtp)
    rng = random.Random(9)
    d4 = [rng.randrange(1 << 16) for _ in range(4)]
    await bc.message(command(5, 0, 1, 4), d4)

    async def works(disp=None, half_ps=500_000):
        r, words, _ = await bc.message(command(5, 1, 1, 4), [], disp=disp, half_ps=half_ps)
        r2, _, _ = await bc.message(command(5, 0, 1, 4), d4, disp=disp, half_ps=half_ps)
        return words is not None and [x[1] for x in words] == [status(5)] + d4 and r2 is not None

    pats = {
        "mid +150": lambda k, j: 150_000 if k == "mid" else 0,
        "mid -150": lambda k, j: -150_000 if k == "mid" else 0,
        "boundary +150": lambda k, j: 150_000 if k == "bnd" else 0,
        "boundary -150": lambda k, j: -150_000 if k == "bnd" else 0,
        "sync +150": lambda k, j: 150_000 if k == "sync" else 0,
        "sync -150": lambda k, j: -150_000 if k == "sync" else 0,
        "random +-75": lambda k, j: rng.randint(-75_000, 75_000),
    }
    for name, f in pats.items():
        assert await works(f), f"zero crossings {name} ns: not taken"
    for ppm in (-1000, 1000):
        assert await works(half_ps=round(500_000 * (1 + ppm / 1e6))), f"bit rate {ppm} ppm: not taken"
    dut._log.info("1553 rt tolerance: +-150 ns patterns and +-0.1 % bit rate all taken")
    edges = {}
    for kind in ("mid", "bnd"):
        for sign in (1, -1):
            ok = 0
            for d in range(150, 500, 25):
                if not await works(lambda k, j, d=d: sign * d * 1000 if k == kind else 0):
                    break
                ok = d
            edges[f"{kind} {'+' if sign > 0 else '-'}"] = ok
    rate = {}
    for sign in (1, -1):
        ok = 0
        for pct in (0.5, 1, 2, 3, 4, 5, 6, 8, 10):
            if not await works(half_ps=round(500_000 * (1 + sign * pct / 100))):
                break
            ok = pct
        rate["slower" if sign > 0 else "faster"] = ok
    dut._log.info(f"1553 rt tolerance: largest displacement taken (ns) {edges}; largest bit time "
                  f"error taken (%) {rate}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_1553_loop(dut):
    """Both harts: the BC on the chip commands the RT on the same chip (address 9): receive
    32 words, transmit them back, mode code 2, a command to an absent RT (no response)."""
    b, bus, nw = await start(dut, 3, rtadr=9)
    bcp, rtp = Pair(b, BTXP, BTXN), Pair(b, RTXP, RTXN)
    h = Host(b)
    rng = random.Random(13)
    d32 = [rng.randrange(1 << 16) for _ in range(32)]
    code, st, ticks, words = await bc_message(h, bcp, command(9, 0, 4, 0), d32)
    assert (code, st) == (0, status(9)), f"receive: code {code} status {st:04x}"
    code, st, ticks2, words = await bc_message(h, bcp, command(9, 1, 4, 0), [])
    assert (code, st, words) == (0, status(9), d32), f"transmit: code {code} words {words[:3]}"
    code, st, _, words = await bc_message(h, bcp, command(9, 1, 0, 2), [])
    assert (code, st, words) == (0, status(9), [])
    code, st, _, _ = await bc_message(h, bcp, command(10, 1, 1, 1), [])
    assert code == 1, f"absent RT: code {code}"
    await h.stop()
    for tx in bcp.txs + rtp.txs:
        tx_timing(tx)
    resp = []
    for tb_, tr_ in zip(bcp.txs, rtp.txs):
        _, cb = tx_timing(tb_)
        _, cr = tx_timing(tr_)
        resp.append((cr[0] - cb[-1]) * 0.02)
    assert all(4.0 <= r <= 12.0 for r in resp), f"response times {resp}"
    c = await rt_counters(b)
    # three messages to RT 9, each answered on the RT's pins; the command to RT 10 is not counted
    assert c == (3, len(rtp.txs), 0, 0) and len(rtp.txs) == 3, f"RT counters {c}, RT transmissions {len(rtp.txs)}"
    assert await late(b) == (0, 0)
    dut._log.info(f"1553 loop: 32 words there and back, mode code 2, absent RT -> code 1; response times "
                  f"{[round(r, 2) for r in resp]} us (BC counted {ticks}, {ticks2} ticks); RT counters {c}")
