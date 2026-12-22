# 둘째 SRAM 깊은 캡처(512 entry)와 트리거, pre-trigger 를 알려진 파형으로 기록하고 복원해 비교하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Deep capture checks. The test drives the protocol pins itself (no firmware runs, so
the chip only listens), logs every pin change with its clock number, and judges the
capture three independent ways:
  1. against a spec model of the entry rules (model_capture below, written from
     docs/capture.md, not from the RTL),
  2. by rebuilding the waveform from the entries ({pins, dt}: entry time = previous
     entry time + dt + 1 clocks at prescale 0) and comparing it with the log,
  3. by decoding the protocol (UART bytes, I2C transaction) from the rebuilt waveform.
"""
import random

import cocotb
from cocotb.triggers import ClockCycles
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import CLK_PS, Bench
from test_status_ext import RTL_REV  # the one expected value, raised with each revision

CAP_CFG, CAP_ARM, CAP_R, CAP_STOP, STATUS = 0x30, 0x31, 0x32, 0x33, 0x03
RISE, FALL = 0x08, 0x10  # CAP_CFG byte 5: edge bits, pin in bits 2..0


class Pins:
    """Drives all eight protocol pins from the test and logs (clock, value) per change."""

    def __init__(self, b, value=0xFF):
        self.b, self.value, self.log = b, None, []
        self.set(value)

    def clock(self):
        return int(get_sim_time("ps")) // CLK_PS

    def set(self, value):
        if value == self.value:
            return
        self.value = value
        self.b.oe, self.b.out = 0xFF, value
        self.b.dut.ext_oe.value = 0xFF
        self.b.dut.ext_out.value = value
        self.log.append((self.clock(), value))

    def pin(self, n, level):
        self.set((self.value & ~(1 << n)) | (int(level) << n))

    async def hold(self, clocks):
        await ClockCycles(self.b.dut.clk, clocks)

    def mark(self):
        """Index in the log of the next change (for slicing the log of one capture)."""
        return len(self.log)


async def cfg(b, mask, prescale=0, deep=1, pre=0, trigger=None):
    """CAP_CFG. trigger = (tmask, tval, edge byte) adds bytes 3 to 5."""
    data = [CAP_CFG, mask, (pre << 5) | (deep << 4) | prescale]
    if trigger is not None:
        data += list(trigger)
    await b.xfer(data)


async def status(b):
    st = (await b.xfer([STATUS] + [0] * 11))[1:]
    return {
        "state": st[0] & 3,
        "count6": st[4] & 0x3F,
        "trig": st[7] >> 7,
        "deep": (st[7] >> 6) & 1,
        "count": ((st[7] & 3) << 8) | st[8],
        "tpos": ((st[9] & 1) << 8) | st[10],
        "raw": st,
    }


async def read_deep(b, start, n):
    """CAP_R on the deep memory: entries start .. start+n-1 (mod 512), (pins, dt) each."""
    r = (await b.xfer([CAP_R, 0x80 | (start >> 8), start & 0xFF] + [0] * (2 * n)))[3:]
    return [(r[2 * i], r[2 * i + 1]) for i in range(n)]


async def read_all(b):
    st = await status(b)
    entries = await read_deep(b, 0, st["count"]) if st["count"] else []
    return st, entries


def model_capture(log, start, mask, deep=1, pre=0, tmask=0, tval=0, edge=0):
    """Spec model at prescale 0 (one tick per clock). log[start-1] holds the pin value
    at arm and log[start:] the changes after it, (clock, value). Returns (entries,
    trig, tpos); the dt of a first entry measured from the arm is None (the test does
    not know the arm clock exactly; every capture starts its pins within 200 clocks)."""
    size = 512 if deep else 32
    keep = pre * 64 if deep else 0
    cur = log[start - 1][1]
    last_w = None  # clock of the last write; None = the arm
    ring, trig, tpos = [], 0, 0

    def write(c, pins):
        nonlocal last_w
        dt = None if last_w is None else c - last_w - 1
        ring.append((pins, dt))
        last_w = c

    for c, v in log[start:]:
        if len(ring) == size and trig:
            break
        recording = trig or keep > 0
        if recording and last_w is not None:
            # Fillers: the 256th clock without a write, strictly before this change
            # (a change on that clock is one entry with dt = 255).
            while last_w + 256 < c and not (trig and len(ring) == size):
                write(last_w + 256, cur)
                if not trig and len(ring) > keep:
                    ring.pop(0)
            if trig and len(ring) == size:
                break
        changed = ((v ^ cur) & mask) != 0
        e = edge & 7
        edge_hit = ((edge & RISE) and not (cur >> e) & 1 and (v >> e) & 1) or \
                   ((edge & FALL) and (cur >> e) & 1 and not (v >> e) & 1)
        hit = ((v ^ tval) & tmask) == 0 and (edge_hit if edge & (RISE | FALL) else changed)
        if not trig and hit:
            if keep == 0:
                last_w = c - 1  # no recording before the trigger: its dt is 0
            write(c, v)
            trig, tpos = 1, len(ring) - 1
        elif changed and recording:
            write(c, v)
            if not trig and len(ring) > keep:
                ring.pop(0)
        cur = v
    return ring, trig, tpos


def check_entries(dut, got, want, what):
    """got must start with want (dt None = not compared); later entries only fillers."""
    assert len(got) >= len(want), f"{what}: {len(got)} entries, model {len(want)}"
    for i, ((gp, gd), (wp, wd)) in enumerate(zip(got, want)):
        assert gp == wp and (wd is None or gd == wd), \
            f"{what}: entry {i} got ({gp:#04x}, {gd}) want ({wp:#04x}, {wd})"
    for i in range(len(want), len(got)):
        prev = got[i - 1][0]
        assert got[i] == (prev, 255), f"{what}: extra entry {i} {got[i]} is not a filler"
    dut._log.info(f"{what}: {len(got)} entries match the model ({len(got) - len(want)} trailing fillers)")


def entry_times(entries, prescale=0):
    """Time of each entry in clocks from entry 0: an entry comes dt x 2^prescale + 1
    clocks after the one before (exact at prescale 0, within 2^prescale - 1 otherwise)."""
    times, t = [], 0
    for i, (_, dt) in enumerate(entries):
        if i:
            t += (dt << prescale) + 1
        times.append(t)
    return times


def rebuild(entries, mask, prescale=0):
    """Waveform from the entries: (time in clocks from entry 0, watched pins) at every
    entry that changes the watched pins (fillers and unwatched-pin entries vanish)."""
    wave, prev = [], None
    for t, (p, _) in zip(entry_times(entries, prescale), entries):
        if p & mask != prev:
            wave.append((t, p & mask))
            prev = p & mask
    return wave


def log_wave(log, mask):
    wave, prev = [], None
    for c, v in log:
        if v & mask != prev:
            wave.append((c, v & mask))
            prev = v & mask
    return wave


def same_wave(dut, rebuilt, logged, what):
    """The rebuilt waveform equals a stretch of the logged one, with the same spacing."""
    first = rebuilt[0][1]
    t0 = rebuilt[0][0]
    # Align on the logged change whose time difference pattern matches.
    for k in range(len(logged)):
        if logged[k][1] != first:
            continue
        seg = logged[k:k + len(rebuilt)]
        if len(seg) == len(rebuilt) and all(
                lv == rv and lc - seg[0][0] == rt - t0 for (lc, lv), (rt, rv) in zip(seg, rebuilt)):
            dut._log.info(f"{what}: rebuilt waveform = logged changes {k}..{k + len(rebuilt) - 1}")
            return k
    raise AssertionError(f"{what}: rebuilt waveform {rebuilt[:6]}... not in the log {logged[:6]}...")


def level_at(wave, t, bit):
    """Level of one bit of a rebuilt waveform at time t."""
    v = wave[0][1]
    for wt, wv in wave:
        if wt > t:
            break
        v = wv
    return (v >> bit) & 1


def uart_decode(wave, bit, period):
    """8N1 bytes from a rebuilt waveform of one line (every entry is an edge): a start
    bit is a falling edge outside a byte, the bits are sampled in the middle."""
    out, busy_until = [], -1
    for t, v in wave:
        if t <= busy_until or (v >> bit) & 1:
            continue
        byte = 0
        for k in range(8):
            byte |= level_at(wave, t + period * (k + 1) + period // 2, bit) << k
        assert level_at(wave, t + period * 9 + period // 2, bit) == 1, f"no stop bit at {t}"
        out.append(byte)
        busy_until = t + period * 9
    return out


def i2c_decode(wave, scl, sda):
    """Tokens from a rebuilt waveform: S, P and (byte, ack) per nine SCL rising edges."""
    tokens, bits, prev = [], [], wave[0][1]
    for _, v in wave[1:]:
        c0, d0 = (prev >> scl) & 1, (prev >> sda) & 1
        c1, d1 = (v >> scl) & 1, (v >> sda) & 1
        if c0 and c1 and d0 and not d1:
            tokens.append("S")
            bits = []
        elif c0 and c1 and not d0 and d1:
            tokens.append("P")
            bits = []
        elif not c0 and c1:
            bits.append(d1)
            if len(bits) == 9:
                byte = 0
                for x in bits[:8]:
                    byte = byte << 1 | x
                tokens.append((byte, "A" if bits[8] == 0 else "N"))
                bits = []
        prev = v
    return tokens


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b, Pins(b)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_deep_uart_bytes(dut):
    """40 random UART bytes (13 clocks per bit) with idle gaps of up to 700 clocks on P0,
    deep mode, no trigger: the capture equals the model, the rebuilt waveform equals the
    driven one, and the UART decode of the rebuilt waveform gives the bytes back."""
    b, pins = await setup(dut)
    rng = random.Random(2026)
    data = [rng.randrange(256) for _ in range(40)]
    gaps = [rng.choice((20, 40, 90, 255, 256, 257, 300, 700)) for _ in data]
    period = 13
    await cfg(b, 0x01)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for byte, gap in zip(data, gaps):
        for level in [0] + [(byte >> k) & 1 for k in range(8)] + [1]:
            pins.pin(0, level)
            await pins.hold(period)
        await pins.hold(gap)
    await b.xfer([CAP_STOP])
    st, got = await read_all(b)
    dut._log.info(f"status {st}")
    assert st["deep"] == 1 and st["trig"] == 1 and st["tpos"] == 0 and st["state"] == 0
    want, trig, tpos = model_capture(pins.log, start, 0x01)
    check_entries(dut, got, want, "uart")
    assert sum(1 for e in got if e[1] == 255) > 10, "the gaps must have made fillers"
    wave = rebuild(got, 0x01)
    k = same_wave(dut, wave, log_wave(pins.log[start - 1:], 0x01), "uart")
    assert k == 1, "the first change after arm is the first entry"
    assert uart_decode(wave, 0, period) == data


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_deep_i2c_start_trigger_pretrigger(dut):
    """I2C on P0 = SCL, P1 = SDA. Trigger = SDA falling while SCL is high (START),
    pre-trigger 64 entries. Before it: 40 SCL pulses with SDA high and an SDA fall and
    rise while SCL is low (neither is a START). The 64 kept entries are the last 64
    changes before the START, the trigger index is 64, and the decode of the rebuilt
    waveform from the trigger on is the transaction that was driven."""
    b, pins = await setup(dut)
    half = 10
    await cfg(b, 0x03, pre=1, trigger=(0x01, 0x01, FALL | 1))
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for _ in range(40):
        pins.pin(0, 0)
        await pins.hold(half)
        pins.pin(0, 1)
        await pins.hold(half)
    pins.pin(0, 0)
    await pins.hold(half)
    pins.pin(1, 0)  # SDA falls while SCL is low: not a START
    await pins.hold(half)
    pins.pin(1, 1)
    await pins.hold(half)
    pins.pin(0, 1)
    await pins.hold(half)
    assert (await status(b))["trig"] == 0, "triggered before the START"
    tx = [0x5A << 1, 0x12, 0x34, 0xA5]
    pins.pin(1, 0)  # START
    await pins.hold(half)
    for byte in tx:
        for k in range(9):
            pins.pin(0, 0)
            await pins.hold(half // 2)
            pins.pin(1, (byte >> (7 - k)) & 1 if k < 8 else 0)  # ninth bit: ACK
            await pins.hold(half - half // 2)
            pins.pin(0, 1)
            await pins.hold(half)
    pins.pin(0, 0)
    await pins.hold(half // 2)
    pins.pin(1, 0)
    await pins.hold(half)
    pins.pin(0, 1)
    await pins.hold(half)
    pins.pin(1, 1)  # STOP
    await pins.hold(half)
    await b.xfer([CAP_STOP])
    st, got = await read_all(b)
    dut._log.info(f"status {st}")
    assert st["trig"] == 1 and st["tpos"] == 64, st
    want, trig, tpos = model_capture(pins.log, start, 0x03, pre=1, tmask=0x01, tval=0x01, edge=FALL | 1)
    assert (trig, tpos) == (1, 64)
    check_entries(dut, got, want, "i2c")
    assert got[64][0] & 3 == 0b01 and got[63][0] & 3 == 0b11, "trigger entry is the START"
    wave = rebuild(got, 0x03)
    same_wave(dut, wave, log_wave(pins.log[start - 1:], 0x03), "i2c")
    tokens = i2c_decode(rebuild(got[64 - 1:], 0x03), 0, 1)
    assert tokens == ["S"] + [(x, "A") for x in tx] + ["P"], tokens


async def pretrigger_case(dut, b, pins, n, pre, post):
    """n changes of P0 (6 clocks apart), then the trigger (P1 rising), then post changes."""
    await cfg(b, 0x03, pre=pre, trigger=(0x00, 0x00, RISE | 1))
    pins.set(0x00)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for i in range(n):
        pins.pin(0, (i + 1) & 1)
        await pins.hold(6)
    pins.pin(1, 1)
    await pins.hold(6)
    for i in range(post):
        pins.pin(0, (n + i + 1) & 1)
        await pins.hold(6)
    await b.xfer([CAP_STOP])  # no effect once the memory is full
    st, got = await read_all(b)
    want, trig, tpos = model_capture(pins.log, start, 0x03, pre=pre, edge=RISE | 1)
    check_entries(dut, got, want, f"pre={pre} n={n}")
    assert st["trig"] == 1 and st["tpos"] == tpos == min(n, pre * 64), (st, tpos)
    assert got[st["tpos"]][0] & 2, "trigger entry has P1 high"
    # The kept entries are the newest ones: entry 0 is change n - 64 pre of P0.
    if 0 < pre * 64 < n:
        assert got[0][0] & 1 == (n - pre * 64 + 1) & 1
    pins.set(0x00)
    return st, got


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_pretrigger_boundary(dut):
    """Pre-trigger 64: 63, 64 and 65 changes before the trigger keep 63, 64 and 64
    entries; the trigger index follows. pre = 0 records nothing before the trigger."""
    b, pins = await setup(dut)
    for n in (63, 64, 65):
        st, got = await pretrigger_case(dut, b, pins, n, 1, 3)
        assert st["count"] == min(n, 64) + 1 + 3, st
    st, got = await pretrigger_case(dut, b, pins, 10, 0, 3)
    assert st["tpos"] == 0 and st["count"] == 4 and got[0][1] == 0, (st, got)


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_pretrigger_ring_wraps_and_fills_512(dut):
    """Pre-trigger 7 x 64 = 448 with 600 changes before the trigger (the ring passes the
    end of the SRAM), then the post-trigger part fills the memory: the capture stops by
    itself at 512 entries with the trigger at index 448, and reads in time order across
    the SRAM end, also from a start in the middle."""
    b, pins = await setup(dut)
    st, got = await pretrigger_case(dut, b, pins, 600, 7, 100)
    assert st["count"] == 512 and st["tpos"] == 448 and st["state"] == 0, st
    assert len(got) == 512
    part = await read_deep(b, 510, 4)  # logical 510, 511, then wraps to 0, 1
    assert part == got[510:] + got[:2], part


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_deep_full_512(dut):
    """No trigger, 600 changes: entries 0 to 511 are the first 512 changes (the first
    with dt 0), the capture is idle after the 512th and later changes are lost."""
    b, pins = await setup(dut)
    await cfg(b, 0xFF)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for i in range(600):
        pins.set((i * 37 + 1) & 0xFF)
        await pins.hold(3 + (i % 5))
    st, got = await read_all(b)
    assert st["count"] == 512 and st["state"] == 0 and st["count6"] == 0, st
    want, _, _ = model_capture(pins.log, start, 0xFF)
    assert len(want) == 512
    check_entries(dut, got, want, "full")
    assert len(got) == 512 and got[0][1] == 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dt_overflow_fillers(dut):
    """Gaps of 255 to 1,000 clocks at prescale 0: one filler per 256 clocks, and the
    rebuilt change times are exact. At prescale 3 the rebuilt times are within one tick."""
    b, pins = await setup(dut)
    gaps = [255, 256, 257, 511, 512, 513, 1000, 3, 1]
    await cfg(b, 0x04)
    pins.set(0x00)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for g in gaps + [5]:
        pins.pin(2, not (pins.value >> 2) & 1)
        await pins.hold(g)
    await b.xfer([CAP_STOP])
    st, got = await read_all(b)
    want, _, _ = model_capture(pins.log, start, 0x04)
    check_entries(dut, got, want, "overflow")
    fillers = sum((g - 1) // 256 for g in gaps)
    assert len(want) == len(gaps) + 1 + fillers, (len(want), fillers)
    same_wave(dut, rebuild(got, 0x04), log_wave(pins.log[start - 1:], 0x04), "overflow")
    # Prescale 3: tick = 8 clocks, so the times are only known to a tick.
    await cfg(b, 0x04, prescale=3)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    gaps = [40, 100, 2047, 2048, 2049, 5000, 17]
    for g in gaps + [5]:
        pins.pin(2, not (pins.value >> 2) & 1)
        await pins.hold(g)
    await b.xfer([CAP_STOP])
    st, got = await read_all(b)
    times = entry_times(got, prescale=3)
    edges = [i for i in range(len(got)) if i == 0 or (got[i][0] ^ got[i - 1][0]) & 0x04]
    assert len(edges) == len(gaps) + 1, got
    for (i0, i1), g in zip(zip(edges, edges[1:]), gaps):
        # every entry in between (fillers, then the change) adds at most 7 clocks of error
        assert abs((times[i1] - times[i0]) - g) <= 7 * (i1 - i0), (i0, i1, times[i1] - times[i0], g)


async def trigger_case(dut, b, pins, mask, trigger, seq, what, deep=1):
    """Arm with a trigger, play seq (values 5 clocks apart), stop, compare with the model."""
    await cfg(b, mask, deep=deep, trigger=trigger)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    for v in seq:
        pins.set(v)
        await pins.hold(5)
    await b.xfer([CAP_STOP])
    want, trig, tpos = model_capture(pins.log, start, mask, deep=deep, tmask=trigger[0],
                                     tval=trigger[1], edge=trigger[2])
    st = await status(b)
    assert st["trig"] == trig and st["tpos"] == 0, (st, trig)
    if deep:
        got = await read_deep(b, 0, st["count"]) if st["count"] else []
    else:
        r = (await b.xfer([CAP_R, 0] + [0] * (2 * st["count6"])))[2:]
        got = [(r[2 * i], r[2 * i + 1]) for i in range(st["count6"])]
    check_entries(dut, got, want, what)
    return got


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_trigger_conditions(dut):
    """Pattern, rising, falling, either edge, edge plus pattern, an edge on a pin that is
    not watched, and the pattern trigger in the 32-entry mode."""
    b, pins = await setup(dut)
    count = [i & 0x0F for i in range(1, 40)]  # binary counter on P0..P3
    got = await trigger_case(dut, b, pins, 0x0F, (0x0F, 0x0B, 0), count, "pattern 0xB")
    assert got[0] == (0x0B, 0) and got[1][0] == 0x0C
    toggle = [0x04 if i % 2 else 0x00 for i in range(1, 12)]
    got = await trigger_case(dut, b, pins, 0x0F, (0, 0, RISE | 2), [0x01, 0x00] + toggle, "rise P2")
    assert got[0][0] & 0x04
    pins.set(0x04)
    got = await trigger_case(dut, b, pins, 0x0F, (0, 0, FALL | 2), [0x05, 0x04, 0x00, 0x04], "fall P2")
    assert got[0][0] & 0x04 == 0 and got[0][0] & 0x01 == 0
    pins.set(0x00)
    got = await trigger_case(dut, b, pins, 0x0F, (0, 0, RISE | FALL | 2), [0x01, 0x05, 0x01], "either P2")
    assert got[0][0] == 0x05
    # Rising P2 only while P3 is high: the first two P2 rises have P3 low.
    seq = [0x04, 0x00, 0x04, 0x00, 0x08, 0x0C, 0x08]
    pins.set(0x00)
    got = await trigger_case(dut, b, pins, 0x0F, (0x08, 0x08, RISE | 2), seq, "rise P2 with P3")
    assert got[0][0] == 0x0C and len(got) == 2
    # Edge on P5, which is not watched: the trigger entry has no watched change.
    pins.set(0x00)
    got = await trigger_case(dut, b, pins, 0x01, (0, 0, RISE | 5), [0x01, 0x00, 0x20, 0x21, 0x20], "rise P5")
    assert got[0] == (0x20, 0) and got[1][0] == 0x21 and len(got) == 3
    # The same pattern trigger in the 32-entry flip-flop mode.
    pins.set(0x00)
    got = await trigger_case(dut, b, pins, 0x0F, (0x0F, 0x06, 0), count, "pattern 6, 32 entries", deep=0)
    assert got[0] == (0x06, 0) and len(got) == 32


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_default_mode_unchanged(dut):
    """After a deep capture with a trigger, a two-byte CAP_CFG is the old capture again
    (the trigger is cleared): the steps of test.test_event_capture give the same
    entries. A deep capture leaves the frame buffer alone, STATUS bytes 0 to 6 keep
    their meaning, bytes 11 to 15 read 0x50 and the 16 bytes repeat, a sixth CAP_CFG
    byte changes nothing, and soft reset clears the trigger flag and the count."""
    b, pins = await setup(dut)
    await b.xfer([0x40, 40] + [0xC0, 0xDE, 0xBE, 0xEF])  # frame buffer words 40, 41
    await cfg(b, 0x01, pre=2, trigger=(0x02, 0x02, RISE | 0))
    await b.xfer([CAP_CFG, 0x01, 0x10 | (2 << 5), 0x02, 0x02, RISE | 0, 0xFF])  # sixth byte ignored
    pins.set(0x03)
    await b.xfer([CAP_ARM])
    pins.pin(0, 0)
    await pins.hold(10)
    pins.pin(0, 1)  # trigger
    await pins.hold(10)
    pins.pin(0, 0)
    await pins.hold(10)
    await b.xfer([CAP_STOP])
    st = await status(b)
    assert st["trig"] == 1 and st["tpos"] == 1 and st["count"] == 3 and st["deep"] == 1, st
    assert (await b.xfer([CAP_R, 40, 0, 0, 0, 0]))[2:] == [0xC0, 0xDE, 0xBE, 0xEF], "frame buffer"
    # The old test, unchanged (P0, P1 watched, tick = 4 clocks), on the floating bus.
    b.oe, b.out = 0, 0
    dut.ext_oe.value = 0
    await b.xfer([0x30, 0x03, 2])
    await b.xfer([0x31])
    b.drive(0, 0)
    await ClockCycles(dut.clk, 40)
    b.drive(2, 0)  # masked pin: no entry
    await ClockCycles(dut.clk, 40)
    b.drive(1, 0)
    await ClockCycles(dut.clk, 1200)  # one filler entry at dt=255
    b.drive(0, 1)
    await ClockCycles(dut.clk, 10)
    status7 = await b.status()
    assert status7[4] == 4, f"entries {status7[4]}"
    rx = (await b.xfer([0x32, 0] + [0] * 8))[2:]
    entries = [(rx[i], rx[i + 1]) for i in range(0, 8, 2)]
    assert [e[0] & 3 for e in entries] == [0b10, 0b00, 0b00, 0b01]
    # 80 clocks = 20 ticks; 1200 clocks = 300 ticks: a filler after 256 (dt 255), then 44
    assert entries[1][1] == 20, entries
    assert entries[2][1] == 255 and entries[3][1] == 44, entries
    await b.xfer([0x33])  # (fillers kept coming while the host read)
    st = await status(b)
    assert st["state"] == 0 and st["deep"] == 0 and st["trig"] == 1 and st["tpos"] == 0, st
    assert 4 <= st["count"] == st["count6"] <= 6, st
    raw = (await b.xfer([STATUS] + [0] * 32))[1:]
    assert raw[5] == 0x50 and raw[11:16] == [RTL_REV] + [0x50] * 4 and raw[16:32] == raw[0:16], raw   # byte 11: RTL revision
    await b.xfer([0x01, 4])  # soft reset
    st = await status(b)
    assert st["trig"] == 0 and st["count"] == 0 and st["tpos"] == 0, st


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_default_capture_view(dut):
    """Branch int5: the default capture records into the capture SRAM, not into the frame
    buffer. CAP_R still shows entry w at word w until something writes frame buffer word
    w (FRAME_W, a store) or a deep capture is armed; a hart's ld of the frame buffer and
    the frame buffer itself keep their own bytes (docs/capture.md, Default capture)."""
    b, pins = await setup(dut)
    fb = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88]  # frame buffer words 0 to 3
    await b.xfer([0x40, 0] + fb)
    await cfg(b, 0x01, deep=0)
    pins.set(0xFF)
    start = pins.mark()
    await b.xfer([CAP_ARM])
    await pins.hold(20)
    pins.pin(0, 0)
    await pins.hold(9)
    pins.pin(0, 1)
    await pins.hold(14)
    pins.pin(0, 0)
    await pins.hold(10)
    await b.xfer([CAP_STOP])
    want, _, _ = model_capture(pins.log, start, 0x01, deep=0)
    assert len(want) == 3, want
    st = await status(b)
    assert st["count"] == 3 and st["deep"] == 0, st

    async def cap_r(word, n):
        r = (await b.xfer([CAP_R, word] + [0] * (2 * n)))[2:]
        return [(r[2 * i], r[2 * i + 1]) for i in range(n)]

    got = await cap_r(0, 4)
    check_entries(dut, got[:3], want, "default entries")
    assert got[3] == (0x77, 0x88), f"word 3 is frame buffer: {got[3]}"
    # A hart's ld reads the frame buffer bytes, not the entries.
    await b.run_program(text="ld r0, 0x20\ntxb r0\nld r0, 0x23\ntxb r0\nhalt\n")
    assert await b.recv(2) == [0x11, 0x44], "ld of the frame buffer"
    # FRAME_W of word 1 and a store into word 2 end the view of those words only.
    await b.xfer([0x40, 1, 0xA1, 0xA2])
    await b.run_program(text="ldi r0, 0x5A\nst r0, 0x24\nhalt\n")
    await ClockCycles(dut.clk, 20)
    got = await cap_r(0, 4)
    check_entries(dut, got[:1], want[:1], "entry 0 kept")
    assert got[1:] == [(0xA1, 0xA2), (0x5A, 0x66), (0x77, 0x88)], got
    # Arming a deep capture ends the view of every word.
    await b.xfer([0x40, 1, 0xB1, 0xB2])
    await cfg(b, 0x01, deep=0)
    await b.xfer([CAP_ARM])
    pins.pin(0, 1)
    await pins.hold(10)
    await b.xfer([CAP_STOP])
    got = await cap_r(0, 2)
    assert got[0] == (0xFF, 0) and got[1] == (0xB1, 0xB2), got
    await cfg(b, 0x01, deep=1)
    await b.xfer([CAP_ARM])
    await b.xfer([CAP_STOP])
    got = await cap_r(0, 4)
    assert got == [(0x11, 0x22), (0xB1, 0xB2), (0x5A, 0x66), (0x77, 0x88)], got


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_tick_grid_from_arm_exact(dut):
    """The prescaler restarts at arm: at prescale n the ticks fall on the 2^n-th clock
    after the arm, then every 2^n clocks (formal/pe_capture_props.sv, the reference model
    the capture is proved against: its counter is 0 after the arm and a tick is a count
    whose low n bits are all ones). With a pre-trigger the first entry's dt counts the
    ticks from the arm, so the arm's clock is measured once at prescale 0 (a tick every
    clock) and each later capture, armed the same way, must give exactly the dt of that
    grid for a change 0 to 2^n - 1 clocks later, and for a second change after it."""
    b, pins = await setup(dut)

    async def one(prescale, delay, second):
        await cfg(b, 0x01, prescale=prescale, deep=1, pre=1)
        await b.xfer([CAP_ARM])
        await pins.hold(delay)
        pins.pin(0, 0)
        await pins.hold(second)
        pins.pin(0, 1)
        await pins.hold(20)
        got = await read_deep(b, 0, 2)
        await b.xfer([CAP_STOP])
        await pins.hold(30)
        return got

    # Prescale 0: the first entry's dt is the number of clocks between the arm's clock
    # and the clock that sees the change (exclusive), so it locates the arm.
    base = await one(0, 40, 37)
    a0 = base[0][1]  # change seen a0 + 1 clocks after the arm
    assert base[1][1] == 36, f"prescale 0: second entry dt {base[1][1]}"
    dut._log.info(f"arm to first change: {a0 + 1} clocks")
    for prescale in (2, 3):
        step = 1 << prescale
        for j in range(step):
            got = await one(prescale, 40 + j, 37)
            w1 = a0 + 1 + j          # clocks from the arm to the first change
            w2 = w1 + 37             # and to the second
            want0 = (w1 - 1) // step                    # ticks at arm + k * step, k >= 1
            want1 = (w2 - 1) // step - w1 // step       # ticks strictly between the changes
            assert (got[0][1], got[1][1]) == (want0, want1), \
                f"prescale {prescale}, change {w1} clocks after the arm: dt {got[0][1]}, {got[1][1]}" \
                f" want {want0}, {want1}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_trigger_edge_on_upper_pins(dut):
    """An edge trigger on P4 to P7 looks at that pin's own previous level: each case
    holds the pin four below at the level that would hide the edge if it were read
    instead (test_trigger_conditions uses edges on P0 and P1)."""
    b, pins = await setup(dut)
    for pin in (4, 5, 6, 7):
        low = 1 << (pin - 4)
        for edge, before, after in ((RISE, low, low | (1 << pin)), (FALL, (1 << pin), 0)):
            pins.set(before)
            await pins.hold(20)
            got = await trigger_case(dut, b, pins, 1 << pin, (0x00, 0x00, edge | pin),
                                     [after, after ^ (1 << pin), after], f"edge on P{pin}")
            assert got, f"P{pin} {'rising' if edge == RISE else 'falling'}: no trigger"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_store_dropped_while_capture_armed(dut):
    """A hart's st into the frame buffer (0x20 to 0x9F) is dropped while the capture is
    armed or recording (fb_ok in pe_capture.v is idle only; dm_skip in project.v), so a
    later ld reads the old byte. After CAP_STOP the same st lands (docs/capture.md).
    run_program ends with a soft reset, which also clears the capture, so the hart is
    started first and waits in rxb; the capture is armed while it waits."""
    b, pins = await setup(dut)
    prog = "rxb r2\nldi r0, 0x5A\nst r0, 0x20\nld r1, 0x20\ntxb r1\nhalt\n"
    await b.xfer([0x40, 0, 0x11, 0x22])          # FRAME_W: frame buffer word 0 = 0x11, 0x22
    pins.set(0xFF)
    for deep in (1, 0):
        await b.run_program(text=prog)
        await cfg(b, 0x01, deep=deep)
        await b.xfer([CAP_ARM])
        assert (await status(b))["state"] != 0, f"deep={deep}: capture not armed"
        await b.send([1])
        assert await b.recv(1) == [0x11], f"deep={deep}: st taken while armed"
        assert (await status(b))["state"] != 0, f"deep={deep}: capture left the arm"
        await b.xfer([CAP_STOP])
    # Control: with the capture idle the same program writes the byte.
    await b.run_program(text=prog)
    await b.send([1])
    assert await b.recv(1) == [0x5A], "st not taken with the capture idle"
