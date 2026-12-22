# ETSI TS 102 221 의 문자 틀, 오류 신호, T=0 procedure byte 규칙으로 쓴 독립 단말·카드 모델로 iso7816.pe 의 카드 흉내와 단말을 etu 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/iso7816.md), COCOTB_TEST_MODULES=test_iso7816;
ISO_FW selects another firmware file (controls).

ISO/IEC 7816-3 itself was not read (not freely available). The models are written from
ETSI TS 102 221 V17.4.0 (2023-02), "Smart Cards; UICC-Terminal interface; Physical and
logical characteristics", which restates the ISO/IEC 7816-3 rules it uses:
- 5.1.4: the terminal supplies CLK, 1 to 5 MHz, duty cycle 40 % to 60 %.
- 7.2.1.0: a character is a start bit (L), 8 data bits, an even parity bit; the receiver
  samples bit n at (n + 0.5 +- 0.2) etu after the start's leading edge; within a
  character the trailing edge of bit n is at (n +- 0.2) etu; I/O is H in the guard time.
- 7.2.2.1: at least 12 etu between the start bits of two consecutive characters; Fi =
  372, Di = 1 when TA1 is absent (etu = 372 clock cycles).
- 7.2.2.4: on a wrong parity the receiver holds I/O low from (10.5 +- 0.2) etu for 1 to
  2 etu; the sender looks at (11 +- 0.2) etu and sends the character again after at
  least 2 etu.
- 7.2.2.2 / 7.2.2.3, Tables 7.1 and 7.2: the five-byte header CLA INS P1 P2 P3; procedure
  bytes INS (all remaining data), complement of INS (one byte), '60' NULL, '61' xx (GET
  RESPONSE 'C0' of xx bytes), '6C' xx (the header again with P3 = xx); status words
  '6X'/'9X'.
Secondary sources: the ATR timing (first character between 400 and 40 000 clock cycles
after RST rises) and the ATR structure (TS, T0 with K in its low nibble and Y1 in its
high nibble, TAi/TBi/TCi/TDi, historical bytes, TCK present when a TDi offers a T other
than 0, XOR of T0 to TCK = 0) are taken from the Wikipedia article "Answer to reset",
which cites ISO/IEC 7816-3:2006. RST held low for at least 400 clock cycles before it
rises is ISO/IEC 7816-3 as remembered (delay ta); it was not checked against a document.
Only the host interface (settings, command bytes, report bytes, data memory addresses)
is taken from docs/iso7816.md. Results are printed as 'ISO ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ISO_FW", os.path.join(HERE, "..", "firmware", "iso7816.pe"))
CLK, RST, IO = 0, 1, 2
S_MODE, S_ATRN, S_WT, C_PERR, C_REP, C_FAIL = 0, 1, 2, 3, 4, 5
FILE, BUF, ATRB = 0xA0, 0xC0, 0xE0
TOL = 0.2


def now():
    return get_sim_time("ps")


def parity(v):
    return bin(v).count("1") & 1


class Clk:
    """The chip's CLK: period and phase from 200 rising edges, checked again later."""

    def __init__(self, dut):
        self.line = dut.p0

    async def measure(self, n=200):
        rises, falls = [], []
        while len(rises) < n:
            await Edge(self.line)
            (rises if self.line.value else falls).append(now())
        per = (rises[-1] - rises[0]) / (n - 1)
        assert all(abs(r - (rises[0] + i * per)) < 1 for i, r in enumerate(rises)), "CLK not periodic"
        hi = [f - r for r, f in zip(rises, [f for f in falls if f > rises[0]])]
        self.per, self.t0 = per, rises[0]
        return per, min(hi) / per, max(hi) / per

    def clocks(self, t):
        """Rising CLK edges from t0 up to time t."""
        return int((t - self.t0) // self.per) + 1

    @property
    def etu(self):
        return 372 * self.per


class Io:
    """I/O, open drain: the model pulls low or lets go. Every edge is recorded."""

    def __init__(self, b, clk):
        self.b, self.clk, self.line, self.ev = b, clk, b.line(IO), []
        self.starts = []          # (time, who) of every character start
        self.errs = []            # error signals seen: (from start in etu, length in etu)
        cocotb.start_soon(self._rec())

    async def _rec(self):
        while True:
            await Edge(self.line)
            self.ev.append((now(), int(self.line.value)))

    def pull(self, low):
        self.b.drive(IO, 0 if low else None)

    def level(self):
        return int(self.line.value)

    async def send(self, v, bad=False):
        """Model sends v (7.2.1.0); True when no error signal at 11 etu (7.2.2.4)."""
        e = self.clk.etu
        t0 = now()
        self.starts.append((t0, "model"))
        for bit in [0] + [v >> i & 1 for i in range(8)] + [parity(v) ^ bad]:
            self.pull(bit == 0)
            await Timer(round(e), unit="ps")
        self.pull(False)
        await Timer(round(e), unit="ps")
        if self.level():
            return True
        # the error signal: falling edge near 10.5 etu, rising 1 to 2 etu later
        while self.level() == 0:
            await RisingEdge(self.line)
        fall = [t for t, lv in self.ev if lv == 0 and t > t0 + 9.9 * e][0]
        rise = now()
        self.errs.append(((fall - t0) / e, (rise - fall) / e))
        await Timer(round(2 * e), unit="ps")        # again after at least 2 etu
        return False

    async def recv(self, timeout_etu=40, error=False):
        """Model receives a character (7.2.1.0). error=True signals an error regardless of
        the parity. Returns (value, parity_ok) or None on timeout."""
        e = self.clk.etu
        if self.level():
            r = await First(FallingEdge(self.line), Timer(round(timeout_etu * e), unit="ps"))
            if isinstance(r, Timer):
                return None
        t0 = now()
        self.starts.append((t0, "chip"))
        bits = []
        for n in range(1, 10):
            await Timer(round((n + 0.5) * e - (now() - t0)), unit="ps")
            bits.append(self.level())
        await Timer(round(10.5 * e - (now() - t0)), unit="ps")
        v = sum(b << i for i, b in enumerate(bits[:8]))
        ok = (sum(bits) & 1) == 0
        for t, lv in self.ev:
            if t0 < t < t0 + 10 * e:
                k = (t - t0) / e
                assert abs(k - round(k)) <= TOL, f"edge at {k:.3f} etu inside a character"
        if error or not ok:
            self.pull(True)
            await Timer(round(1.5 * e), unit="ps")
            self.pull(False)
            await Timer(1, unit="ns")       # let the line rise before the next character
        return v, ok

    def spacing(self):
        """Smallest interval between consecutive character starts, in etu."""
        s = [t for t, _ in self.starts]
        return min((b - a) / self.clk.etu for a, b in zip(s, s[1:]))


async def boot(dut, settings):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, 0x00] + [0] * 32)
    for addr, data in settings.items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    st = (await b.status())[3]
    return st >> 3 & 1, st >> 7 & 1


async def clk_check(dut):
    clk = Clk(dut)
    per, dmin, dmax = await clk.measure()
    f = 1e12 / per
    assert 1e6 <= f <= 5e6, f"CLK {f / 1e6:.3f} MHz (5.1.4: 1 to 5 MHz)"
    assert 0.4 <= dmin and dmax <= 0.6, f"duty {dmin:.2f}..{dmax:.2f}"
    return clk, f, dmin, dmax


# ---------------------------------------------------------------- card mode: terminal model
ATR_CARD = [0x3B, 0x13, 0x11, 0x4A, 0x53, 0x45]       # TS, T0 (TA1, K = 3), TA1, 'JSE'


async def activate(b, clk, io, low_clocks=500):
    """RST low for low_clocks, then high; returns the clock count at the rise."""
    b.drive(RST, 0)
    await Timer(round(low_clocks * clk.per), unit="ps")
    b.drive(RST, 1)
    return now()


async def card_cmd(io, hdr, data=(), ndata_out=0, procs=None):
    """Terminal model side of one T=0 command (Tables 7.1, 7.2). Sends the header, then
    follows the procedure bytes. Returns (procedure bytes seen, data received, SW)."""
    await Timer(round(2 * io.clk.etu), unit="ps")       # 12 etu after the last character
    for v in hdr:
        assert await io.send(v), "card signalled an error on a good character"
        await Timer(round(io.clk.etu), unit="ps")     # 12 etu between starts
    seen, out, data = [], [], list(data)
    ins, left = hdr[1], ndata_out if ndata_out else len(data)
    while True:
        r = await io.recv()
        assert r is not None, f"no procedure byte after {seen}"
        p, ok = r
        assert ok
        if p == 0x60:
            seen.append(p)
            continue
        if p in (ins, ins ^ 0xFF):
            seen.append(p)
            k = left if p == ins else 1
            for _ in range(k):
                if data:
                    await Timer(round(1.5 * io.clk.etu), unit="ps")
                    assert await io.send(data.pop(0))
                    await Timer(round(io.clk.etu), unit="ps")
                else:
                    r = await io.recv()
                    assert r is not None and r[1]
                    out.append(r[0])
            left -= k
            continue
        assert p >> 4 in (6, 9), f"not a procedure byte {p:02x}"
        r = await io.recv()
        assert r is not None and r[1]
        return seen, out, (p, r[0])


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_iso_card_atr(dut):
    """Card mode: CLK range and duty, the ATR window after a cold reset, character
    timing, the card's repetition after the terminal model's error signal on the third
    ATR character, and the ATR again after a warm reset."""
    b, words = await boot(dut, {S_MODE: [0], S_ATRN: [len(ATR_CARD)], ATRB: ATR_CARD})
    clk, f, dmin, dmax = await clk_check(dut)
    io = Io(b, clk)
    b.drive(RST, 1)
    await Timer(20, unit="us")
    t_rst = await activate(b, clk, io)
    got = []
    first = None
    for i in range(len(ATR_CARD)):
        r = await io.recv(timeout_etu=600, error=(i == 2))
        assert r is not None
        if first is None:
            first = io.starts[-1][0]
        if i == 2:
            t_err = io.starts[-1][0]
            r = await io.recv()                       # the repetition
            rep = (io.starts[-1][0] - t_err) / clk.etu
            assert rep >= 13 - TOL, f"repeated {rep:.2f} etu after the first start (11 + 2)"
        assert r[1], "parity"
        got.append(r[0])
    d_clk = (first - t_rst) / clk.per
    assert got == ATR_CARD, f"ATR {got}"
    assert 400 <= d_clk <= 40000, f"ATR {d_clk:.0f} clocks after RST rose"
    # warm reset
    await Timer(5, unit="ms")
    t_rst = await activate(b, clk, io, low_clocks=450)
    got2 = []
    for i in range(len(ATR_CARD)):
        r = await io.recv(timeout_etu=600)
        assert r is not None and r[1]
        if i == 0:
            d2 = (io.starts[-1][0] - t_rst) / clk.per
        got2.append(r[0])
    assert got2 == ATR_CARD and 400 <= d2 <= 40000
    sp = io.spacing()
    assert sp >= 12 - TOL, f"characters {sp:.2f} etu apart"
    rep_cnt = (await mem(b, C_REP))[0]
    assert rep_cnt == 1, f"repetitions {rep_cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"ISO card ATR: CLK {f / 1e6:.4f} MHz duty {dmin:.2f}..{dmax:.2f}, etu {clk.etu / 1e6:.3f} us; "
                  f"ATR {[hex(x) for x in got]} {d_clk:.0f} clocks after RST rose (warm reset {d2:.0f}); "
                  f"third character repeated {rep:.2f} etu after its first start; starts >= {sp:.2f} etu apart; "
                  f"words {words}")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_iso_card_cmds(dut):
    """Card mode, T=0 commands from the terminal model: READ BINARY, a wrong Le answered
    6C and repeated, UPDATE BINARY under ~INS then INS with a NULL, case 4 with 61 xx and
    GET RESPONSE (a wrong Le first), an unknown INS, and a header character with a wrong
    parity (the card's error signal is timed)."""
    file0 = list(range(0x30, 0x40))
    b, _ = await boot(dut, {S_MODE: [0], S_ATRN: [len(ATR_CARD)], ATRB: ATR_CARD, FILE: file0})
    clk, _, _, _ = await clk_check(dut)
    io = Io(b, clk)
    b.drive(RST, 1)
    await Timer(20, unit="us")
    await activate(b, clk, io)
    for i in range(len(ATR_CARD)):
        assert await io.recv(timeout_etu=600) is not None
    await Timer(round(2 * clk.etu), unit="ps")
    res = {}
    res["read"] = await card_cmd(io, [0x00, 0xB0, 0x00, 0x02, 0x04], ndata_out=4)
    assert res["read"] == ([0xB0], file0[2:6], (0x90, 0x00)), res["read"]
    seen, out, sw = await card_cmd(io, [0x00, 0xB0, 0x00, 0x00, 0x14], ndata_out=0x14)
    assert (seen, out, sw) == ([], [], (0x6C, 0x10)), (seen, out, sw)
    res["6c"] = await card_cmd(io, [0x00, 0xB0, 0x00, 0x00, 0x10], ndata_out=0x10)
    assert res["6c"] == ([0xB0], file0, (0x90, 0x00)), res["6c"]
    new = [0xA1, 0xA2, 0xA3, 0xA4, 0xA5]
    res["update"] = await card_cmd(io, [0x00, 0xD6, 0x00, 0x03, 0x05], data=new)
    assert res["update"] == ([0x29, 0xD6, 0x60], [], (0x90, 0x00)), res["update"]
    file1 = file0[:3] + new + file0[8:]
    assert await mem(b, FILE, 16) == file1
    res["case4"] = await card_cmd(io, [0x00, 0x88, 0x00, 0x00, 0x04], data=[1, 2, 3, 4])
    assert res["case4"] == ([0x88], [], (0x61, 0x04)), res["case4"]
    res["getwrong"] = await card_cmd(io, [0x00, 0xC0, 0x00, 0x00, 0x05], ndata_out=5)
    assert res["getwrong"] == ([], [], (0x6C, 0x04)), res["getwrong"]
    res["get"] = await card_cmd(io, [0x00, 0xC0, 0x00, 0x00, 0x04], ndata_out=4)
    assert res["get"] == ([0xC0], [0xFE, 0xFD, 0xFC, 0xFB], (0x90, 0x00)), res["get"]
    res["unknown"] = await card_cmd(io, [0x00, 0x44, 0x00, 0x00, 0x00])
    assert res["unknown"] == ([], [], (0x6D, 0x00)), res["unknown"]
    # a header character with a wrong parity: error signal, then the model repeats it
    hdr = [0x00, 0xB0, 0x00, 0x00, 0x01]
    await Timer(round(2 * clk.etu), unit="ps")
    assert await io.send(hdr[0])
    await Timer(round(clk.etu), unit="ps")
    assert not await io.send(hdr[1], bad=True), "no error signal for a wrong parity"
    err_at, err_len = io.errs[-1]
    assert abs(err_at - 10.5) <= TOL and 1 <= err_len <= 2, f"error signal at {err_at:.3f} etu for {err_len:.3f} etu"
    for v in hdr[1:]:
        assert await io.send(v)
        await Timer(round(clk.etu), unit="ps")
    r = await io.recv()
    assert r[0] == 0xB0
    r = await io.recv()
    assert r[0] == file1[0]
    sws = [(await io.recv())[0], (await io.recv())[0]]
    assert sws == [0x90, 0x00]
    cnt = await mem(b, C_PERR, 3)
    assert cnt == [1, 0, 0], f"counters {cnt}"
    sp = min(io.spacing(), 99)
    assert sp >= 12 - TOL, f"characters {sp:.2f} etu apart"
    assert await late(b) == (0, 0)
    dut._log.info(f"ISO card commands: {len(res)} exchanges as expected ({', '.join(res)}); error signal at "
                  f"{err_at:.3f} etu for {err_len:.3f} etu; starts >= {sp:.2f} etu apart; counters {cnt}")


# ---------------------------------------------------------------- terminal mode: card model
ATR_T = [0x3B, 0xD5, 0x11, 0x00, 0x81, 0x31, 0xFE, 0x45, 0x4A, 0x53, 0x37, 0x38, 0x31]
ATR_T.append(0)
for _v in ATR_T[1:-1]:
    ATR_T[-1] ^= _v                               # TCK: T0 .. TCK XOR to 0


class RstRec:
    """Every edge of RST, from the start of the run."""

    def __init__(self, b):
        self.line, self.ev, self.used = b.line(RST), [], 0
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.ev.append((now(), int(self.line.value)))


class Card:
    """UICC model: ATR after RST rises, then scripted answers to each header."""

    def __init__(self, b, clk, io, rst):
        self.b, self.clk, self.io, self.rst = b, clk, io, rst
        self.low_clocks = []

    async def wait_reset(self):
        """Wait for the next rise of RST; returns its time; records how long RST was low."""
        while True:
            ev = self.rst.ev[self.rst.used:]
            k = [i for i, (t, lv) in enumerate(ev) if lv == 1 and i > 0 and ev[i - 1][1] == 0]
            if k:
                i = k[0]
                self.rst.used += i + 1
                self.low_clocks.append((ev[i][0] - ev[i - 1][0]) / self.clk.per)
                return ev[i][0]
            await Timer(5, unit="us")

    async def send_seq(self, vals, first_delay_etu=2.5, bad_at=None):
        await Timer(round(first_delay_etu * self.clk.etu), unit="ps")
        for i, v in enumerate(vals):
            while not await self.io.send(v, bad=(i == bad_at)):
                bad_at = None if i == bad_at else bad_at
            await Timer(round(self.clk.etu), unit="ps")

    async def header(self, error_at=None):
        h = []
        while len(h) < 5:
            r = await self.io.recv(timeout_etu=400, error=(len(h) == error_at))
            assert r is not None, f"header stops after {h}"
            if len(h) == error_at:
                error_at = None
                continue
            assert r[1]
            h.append(r[0])
        return h

    async def data_in(self, n):
        out = []
        for _ in range(n):
            r = await self.io.recv()
            assert r is not None and r[1]
            out.append(r[0])
        return out


async def term_boot(dut, wt=4):
    b, words = await boot(dut, {S_MODE: [1], S_WT: [wt]})
    rst = RstRec(b)
    clk, f, dmin, dmax = await clk_check(dut)
    io = Io(b, clk)
    return b, words, clk, io, Card(b, clk, io, rst)


async def host_cmd(b, hdr, data=()):
    await b.send([len(data)] + list(hdr) + list(data))


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_iso_terminal(dut):
    """Terminal mode with the card model: activation, an ATR with TA1 TC1 TD1 TD2 TA3 TB3,
    five historical bytes and TCK; READ (INS), a wrong Le (6C), UPDATE byte by byte (~INS)
    with two NULLs, case 4 (61 xx, GET RESPONSE), an error signal from the card on a
    header character, a card byte with a wrong parity, and a card that does not answer."""
    b, words, clk, io, card = await term_boot(dut)
    t_r = await card.wait_reset()
    await card.send_seq(ATR_T, first_delay_etu=600 / 372)
    st = (await b.recv(1, 50))[0]
    assert st == len(ATR_T), f"ATR report {st:#x}"
    assert await mem(b, ATRB, len(ATR_T)) == ATR_T
    res = {}

    async def exchange(hdr, data, script, name, error_at=None):
        await host_cmd(b, hdr, data)
        h = await card.header(error_at)
        assert h == list(hdr), f"{name}: header {h}"
        got = []
        for kind, arg in script:
            if kind == "send":
                await card.send_seq(arg, bad_at=None)
            elif kind == "sendbad":
                await card.send_seq(arg[0], bad_at=arg[1])
            elif kind == "in":
                got += await card.data_in(arg)
            elif kind == "header":
                h = await card.header()
                assert h == arg, f"{name}: header again {h}"
        rep = await b.recv(3, 50)
        res[name] = (rep, got)
        return rep, got

    data8 = [0x10 + i for i in range(8)]
    rep, _ = await exchange([0x00, 0xB0, 0x00, 0x00, 0x08], [],
                            [("send", [0xB0] + data8 + [0x90, 0x00])], "read")
    assert rep == [8, 0x90, 0x00] and await mem(b, FILE, 8) == data8, rep
    rep, _ = await exchange([0x00, 0xB0, 0x00, 0x00, 0x10], [],
                            [("send", [0x6C, 0x05]), ("header", [0x00, 0xB0, 0x00, 0x00, 0x05]),
                             ("send", [0xB0] + data8[:5] + [0x90, 0x00])], "6c")
    assert rep == [5, 0x90, 0x00], rep
    wr = [0xC1, 0xC2, 0xC3, 0xC4]
    script = []
    for i in range(4):
        script += [("send", [0x29]), ("in", 1)]
    script += [("send", [0x60, 0x60, 0x90, 0x00])]
    rep, got = await exchange([0x00, 0xD6, 0x00, 0x00, 0x04], wr, script, "update")
    assert rep == [0, 0x90, 0x00] and got == wr, (rep, got)
    rep, got = await exchange([0x00, 0x88, 0x00, 0x00, 0x03], [7, 8, 9],
                              [("send", [0x88]), ("in", 3), ("send", [0x61, 0x05]),
                               ("header", [0x00, 0xC0, 0x00, 0x00, 0x05]),
                               ("send", [0xC0, 1, 2, 3, 4, 5, 0x90, 0x00])], "case4")
    assert rep == [5, 0x90, 0x00] and got == [7, 8, 9] and await mem(b, FILE, 5) == [1, 2, 3, 4, 5], (rep, got)
    # the card model signals an error on the third header character
    rep, _ = await exchange([0x00, 0xB0, 0x00, 0x00, 0x01], [], [("send", [0xB0, 0x77, 0x90, 0x00])],
                            "header error", error_at=2)
    assert rep == [1, 0x90, 0x00], rep
    # a data byte with a wrong parity from the card: the terminal signals, the card repeats
    rep, _ = await exchange([0x00, 0xB0, 0x00, 0x00, 0x02], [], [("sendbad", ([0xB0, 0x5A, 0xA5, 0x90, 0x00], 2))],
                            "parity")
    assert rep == [2, 0x90, 0x00] and await mem(b, FILE, 2) == [0x5A, 0xA5], rep
    err_at, err_len = io.errs[-1]
    assert abs(err_at - 10.5) <= TOL and 1 <= err_len <= 2, f"error signal at {err_at:.3f} etu for {err_len:.3f}"
    # no answer: the terminal reports 00 00 after its waiting time
    await host_cmd(b, [0x00, 0xB0, 0x00, 0x00, 0x01])
    await card.header()
    t0 = now()
    rep = await b.recv(3, 100)
    wait_etu = (now() - t0) / clk.etu
    assert rep == [0, 0, 0] and wait_etu >= 4 * 120000 * 40000 / clk.etu - 2, (rep, wait_etu)
    cnt = await mem(b, C_PERR, 3)
    assert cnt == [1, 1, 0], f"counters {cnt}"
    sp = io.spacing()
    assert sp >= 12 - TOL, f"characters {sp:.2f} etu apart"
    assert min(card.low_clocks) >= 400, f"RST low {card.low_clocks} clocks"
    assert await late(b) == (0, 0)
    dut._log.info(f"ISO terminal: RST low {card.low_clocks[0]:.0f} clocks; ATR of {len(ATR_T)} bytes parsed; "
                  f"{', '.join(res)} as expected; the terminal's error signal at {err_at:.3f} etu for "
                  f"{err_len:.3f} etu; no answer reported after {wait_etu:.0f} etu; starts >= {sp:.2f} etu apart; "
                  f"counters {cnt}; words {words}")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_iso_terminal_atr(dut):
    """Terminal mode: an ATR that starts 39 000 clocks after RST rose (taken), an ATR with
    a wrong TCK (reported), no ATR (reported after 40 000 clocks), warm resets by the
    host."""
    b, _, clk, io, card = await term_boot(dut)
    out = []
    t_r = await card.wait_reset()
    await card.send_seq(ATR_T, first_delay_etu=39000 / 372)
    first = [t for t, w in io.starts if w == "model"][0]
    out.append(((first - t_r) / clk.per, (await b.recv(1, 50))[0]))
    assert out[-1][1] == len(ATR_T), out
    await b.send([0x80])                               # warm reset
    t_r = await card.wait_reset()
    bad = ATR_T[:-1] + [ATR_T[-1] ^ 0x01]
    await card.send_seq(bad, first_delay_etu=3)
    out.append((None, (await b.recv(1, 50))[0]))
    assert out[-1][1] == 0x80 | len(ATR_T), out
    await b.send([0x80])
    t_r = await card.wait_reset()
    st = (await b.recv(1, 60))[0]
    late_clk = (now() - t_r) / clk.per
    assert st == 0 and 40000 <= late_clk <= 44000, (st, late_clk)
    await b.send([0x80])
    t_r = await card.wait_reset()
    await card.send_seq(ATR_T[:5], first_delay_etu=3)       # the ATR breaks off after TD1
    st = (await b.recv(1, 80))[0]
    assert st == 0x40 | 5, f"broken ATR {st:#x}"
    assert min(card.low_clocks) >= 400
    dut._log.info(f"ISO terminal ATR: taken {out[0][0]:.0f} clocks after RST rose; wrong TCK reported {out[1][1]:#x}; "
                  f"no ATR reported {late_clk:.0f} clocks after RST rose; a broken ATR reported {st:#x}; "
                  f"RST low {min(card.low_clocks):.0f}..{max(card.low_clocks):.0f} clocks")
