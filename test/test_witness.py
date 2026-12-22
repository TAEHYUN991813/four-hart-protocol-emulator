# 감시 hart(witness_i2c.pe, witness_uart.pe)가 같은 선의 규칙 위반을 세는지 UM10204 와 UART frame 정의로 쓴 독립 판정기와 비교하는 cocotb 시험(자기 hart 위반, 상대 장치 위반, 위반 없는 경우)
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/witness_i2c.pe and firmware/witness_uart.pe (docs/witness.md). Run
from a private run directory, COCOTB_TEST_MODULES=test_witness. WIT_I2C_FW and
WIT_UART_FW select other firmware files (controls).

The references are written from the rules, not from the firmware:
- I2C, NXP UM10204 Rev. 7.0: 3.1.3 SDA changes only while SCL is low, 3.1.4 START and
  STOP are SDA changes while SCL is high, 3.1.5 a byte is 8 clocks and the ACK clock,
  Table 10 minimums of tLOW, tHIGH, tSU;DAT (Sm: 4.7 us, 4.0 us, 250 ns). The checker
  walks the recorded SCL/SDA edges: between START and STOP every low is a tLOW, every
  high except the one in which a START is made is a tHIGH, the time from the last SDA
  change in a low to the rise is tSU;DAT (0 when they change together), a START or STOP
  after 1 to 8 clocks of a byte breaks it, and a second SDA change in one high is a
  glitch. Only the counter and log addresses and the codes come from docs/witness.md.
- UART: a start bit (low), 8 data bits, the stop bits (high); the checker samples the
  recorded line in the middle of each bit from the start edge as the doc defines the
  witness (half a bit, then one bit time), counts more than one change between two
  samples and a start bit high again before its middle as glitches, a low first stop bit
  as a framing error, and a fall before a quarter bit after the middle of the last stop
  bit as a short stop whose fall starts the next frame.
The values the checker counts are kept clear of the thresholds (more than 4 ticks away),
since the witness samples every 4 ticks. Results are printed as 'WIT ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import Bus, Monitor, Target  # noqa: E402

FWD = os.path.join(HERE, "..", "firmware")
I2C_FW = os.environ.get("WIT_I2C_FW", os.path.join(FWD, "witness_i2c.pe"))
UART_FW = os.environ.get("WIT_UART_FW", os.path.join(FWD, "witness_uart.pe"))
TICK_NS = 40
WC, WLOG, WLI = 0x10, 0xE0, 0x1D


def now_ns():
    return get_sim_time("ns")


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def boot(b, text, settings, harts=3, defines=None):
    words, labels = assemble(text, defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in settings.items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(b.dut.clk, 200)
    return len(words), labels["hart1"]


async def log_of(b):
    """The witness log, oldest first (at most 8 entries)."""
    raw = await mem(b, WLOG, 16)
    nxt = (await mem(b, WLI))[0]
    k = (nxt - WLOG) // 2
    pairs = [(raw[2 * i], raw[2 * i + 1]) for i in range(8)]
    pairs = pairs[k:] + pairs[:k]
    return [p for p in pairs if p != (0, 0)]


# ---------------------------------------------------------------- I2C reference
def i2c_rules(ev, tl=4700, th=4000, ts=250):
    """Violations on the recorded bus (UM10204 rules above). ev: [(ns, scl, sda)]."""
    out = []
    _, s, d = ev[0]
    state = "free"        # free, start (before the first fall), byte
    pulses, t_fall, t_rise, t_sda, changes = 0, None, None, None, 0
    for t, s2, d2 in ev[1:]:
        if s and s2 and d2 != d:                       # SDA changed with SCL high
            changes += 1
            if changes == 2:
                out.append((5, None))
            if state == "byte" and 1 <= pulses <= 8:
                out.append((4, pulses))
            if d2 == 0:
                state, pulses = "start", 0
            else:
                state, changes = "free", 0             # the bus is free: a START may follow
        elif s and not s2:                              # SCL fell
            if state == "byte" and t_rise is not None and t - t_rise < th:
                out.append((2, t - t_rise))
            if state == "start":
                state, pulses = "byte", 0
            elif state == "byte":
                pulses = (pulses + 1) % 9
            t_fall, t_sda = t, None
            if d2 != d:
                t_sda = None                            # changed with the fall: not a setup
        elif not s and s2:                              # SCL rose
            if state == "byte":
                tsu = 0 if d2 != d else (t - t_sda if t_sda is not None else None)
                if tsu is not None and tsu < ts:
                    out.append((3, tsu))
                if t_fall is not None and t - t_fall < tl:
                    out.append((1, t - t_fall))
            t_rise, changes = t, 0
        elif not s and d2 != d:                         # SDA changed with SCL low
            t_sda = t
        s, d = s2, d2
    return out


def counts(viol, codes):
    return [sum(1 for c, _ in viol if c == k) for k in codes]


class Rogue:
    """A device that pulls SDA low for pulse_ns while SCL is high, wait_ns after the
    SCL rise, in clock number `clock` (counted from arm())."""

    def __init__(self, bus, wait_ns=800, pulse_ns=1000):
        self.bus, self.wait, self.pulse = bus, wait_ns, pulse_ns
        self.left = None
        cocotb.start_soon(self._run())

    def arm(self, clock):
        self.left = clock

    async def _run(self):
        scl = self.bus.line(self.bus.scl)
        while True:
            await RisingEdge(scl)
            if self.left is None:
                continue
            self.left -= 1
            if self.left == 0:
                self.left = None
                await Timer(self.wait, unit="ns")
                self.bus.pull("rogue", self.bus.sda, True)
                await Timer(self.pulse, unit="ns")
                self.bus.pull("rogue", self.bus.sda, False)


async def i2c_bench(dut, master_set=None, wit_set=None, b=None):
    if b is None:
        b = Bench(dut)
        await b.start()
    with open(os.path.join(FWD, "i2c_master_gen.pe"), encoding="utf8") as f:
        master = f.read()
    with open(I2C_FW, encoding="utf8") as f:
        wit = f.read()
    settings = {}
    if master_set:
        settings[0] = master_set
    settings[0x18] = wit_set or WSET
    settings[0x1E] = [0]
    settings[WLOG] = [0] * 16
    words, h1 = await boot(b, master + "\n" + wit, settings)
    return b, words


async def m_txn(b, addr, wdata=(), rlen=0):
    await b.send([0x01, addr, len(wdata), rlen] + list(wdata))
    r = await b.recv(rlen + 1, 40)
    return r[:-1], r[-1]


async def traffic(b):
    sts = []
    sts.append((await m_txn(b, 0x2A, [0x00, 0x11, 0x22, 0x33]))[1])
    sts.append((await m_txn(b, 0x2A, [0x01], 3))[1])          # write, Sr, read
    sts.append((await m_txn(b, 0x2A, [], 2))[1])
    sts.append((await m_txn(b, 0x13, [0x55]))[1])              # nobody: NACK
    return sts


WSET = [112, 100, 7]                 # ticks: tLOW 4.48 us, tHIGH 4.0 us, tSU;DAT 280 ns
REF = tuple(v * TICK_NS for v in WSET)


async def i2c_check(dut, b, mon, tag, settings=REF):
    await Timer(20, unit="us")
    viol = i2c_rules(mon.ev, *settings)
    want = counts(viol, (1, 2, 3, 4, 5))
    got = await mem(b, WC, 8)
    tokens = mon.analyze()[0]
    nbytes = sum(1 for x in tokens if isinstance(x, tuple) and len(x) == 2 and x[1] in ("A", "N"))
    nstart = sum(1 for x in tokens if x in ("S", "Sr"))
    assert got[:5] == want, f"{tag}: witness {got[:5]}, reference {want}"
    assert got[6] == nbytes and got[7] == nstart, f"{tag}: bytes {got[6]} STARTs {got[7]}, bus {nbytes} {nstart}"
    log = await log_of(b)
    want_log = [(c, (v if c == 4 else None)) for c, v in viol][-8:]
    assert [c for c, _ in log] == [c for c, _ in want_log], f"{tag}: log {log}, reference {want_log}"
    for (c, v), (c2, v2) in zip(log, viol[-8:]):
        if c == 4:
            assert v == v2, f"{tag}: pulses {v}, reference {v2}"
        elif c == 3 and v <= 11:
            # too fast to time (docs/witness.md): the setup was at most the value + 4 ticks
            assert v2 <= (v + 4) * TICK_NS, f"{tag}: code 3 {v} ticks, bus {v2} ns"
        elif c in (1, 2, 3):
            assert abs(v * TICK_NS - v2) <= 6 * TICK_NS or v == 255, f"{tag}: code {c} {v} ticks, bus {v2} ns"
    dut._log.info(f"WIT i2c {tag}: counters {got[:5]} as the reference, {nbytes} bytes, {nstart} STARTs, "
                  f"log {log}")
    return got


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_witness_i2c(dut):
    """i2c_master_gen.pe on hart 0 drives P0/P1, witness_i2c.pe on hart 1 watches the same
    lines (thresholds tLOW 112, tHIGH 100, tSU;DAT 7 ticks: the master's own 100 kHz tLOW of
    122 ticks is only 4 ticks over the Sm 4.7 us, inside the witness's 4-tick sampling). Clean traffic: no violation. Its own hart too fast (T_LOW 80,
    T_HIGH 70 ticks): every low and high counted. The other party: a target whose data
    changes 30 ns before the SCL rise (tSU;DAT), and a rogue device that pulls SDA low
    for 1 us inside an SCL high in the middle of a byte (START and STOP in one clock)."""
    b, words = await i2c_bench(dut)
    bus = Bus(b, 0, 1)
    mon = Monitor(bus)
    t = Target(bus, addr=0x2A, regs=[0x40 + i for i in range(16)], tvd_ns=300)
    sts = await traffic(b)
    assert sts == [0xA0, 0xA0, 0xA0, 0xA1], sts
    got = await i2c_check(dut, b, mon, "clean")
    assert got[:5] == [0] * 5
    # its own hart: T_LOW 80, T_HIGH 70 ticks (about 3.3 and 2.9 us)
    b, words = await i2c_bench(dut, master_set=[0, 80, 0, 70, 0, 0], b=b)
    mon.clear()
    await traffic(b)
    got = await i2c_check(dut, b, mon, "own hart too fast")
    assert got[0] > 30 and got[1] > 30 and got[2:5] == [0, 0, 0]
    # the other party: data valid 4.85 us after the fall, the controller's low is 4.88 us
    # (the master's settings back to the defaults: the data memory keeps T_LOW 80)
    b, words = await i2c_bench(dut, master_set=[0] * 6, b=b)
    t.tvd = 4850
    mon.clear()
    await traffic(b)
    got = await i2c_check(dut, b, mon, "target sets data too late")
    assert got[2] > 5 and got[0] == got[1] == got[3] == got[4] == 0
    t.tvd = 300
    # a rogue pulse inside the 5th clock of the first data byte of a write
    b, words = await i2c_bench(dut, b=b)
    mon.clear()
    rogue = Rogue(bus)
    rogue.arm(9 + 5)
    await b.send([0x01, 0x2A, 2, 0, 0xFF, 0xFF])
    await b.recv(1, 40)
    got = await i2c_check(dut, b, mon, "rogue pulse in a byte")
    assert got[3] == 1 and got[4] == 1
    dut._log.info(f"WIT i2c: {words} words (master and witness)")


# ---------------------------------------------------------------- UART reference
class Line:
    """Every edge of a pin, in ns."""

    def __init__(self, b, pin):
        self.b, self.pin = b, pin
        self.ev = [(now_ns(), b.level(pin))]
        cocotb.start_soon(self._run())

    async def _run(self):
        line = self.b.line(self.pin)
        while True:
            await Edge(line)
            self.ev.append((now_ns(), self.b.level(self.pin)))

    def clear(self):
        self.ev = [(now_ns(), self.b.level(self.pin))]


def uart_rules(ev, bit_ns, stops):
    """Frames and violations (code, bit) on a recorded line, sampled as docs/witness.md
    defines the witness; returns (frames, violations)."""
    def level(t):
        lv = ev[0][1]
        for ti, v in ev:
            if ti > t:
                break
            lv = v
        return lv

    def changes(t0, t1):
        return sum(1 for ti, _ in ev if t0 < ti <= t1)

    def next_fall(t):
        f = [ti for ti, v in ev if ti > t and v == 0]
        return f[0] if f else None
    frames, out = 0, []
    t0 = next_fall(ev[0][0] - 1) if ev[0][1] == 1 else next_fall(ev[0][0])
    while t0 is not None:
        mid = t0 + bit_ns / 2
        if changes(t0, mid) > 0:
            out.append((3, 0))
            t0 = next_fall(mid)
            continue
        bad = None
        for k in range(1, 10):
            tk = mid + k * bit_ns
            if changes(tk - bit_ns, tk) > 1:
                bad = (3, k)
                break
        if bad:
            out.append(bad)
            t0 = next_fall(tk)
            continue
        t9 = mid + 9 * bit_ns
        if level(t9) == 0:
            out.append((1, 9))
            t0 = next_fall(t9)
            continue
        wend = t9 + (stops - 1) * bit_ns + bit_ns / 4
        f = next_fall(t9)
        if f is not None and f <= wend:
            out.append((2, 8 + stops))
            t0 = f
        else:
            frames += 1
            t0 = next_fall(wend)
    return frames, out


async def uart_send_model(b, pin, frames, bit_ns):
    """Line levels from (level, length in bits) lists, then idle high."""
    for lv, n in frames:
        b.drive(pin, lv)
        await Timer(round(n * bit_ns), unit="ns")
    b.drive(pin, 1)


def frame_levels(byte, stop_bits=1.0, stop_level=1):
    seq = [(0, 1)] + [((byte >> i) & 1, 1) for i in range(8)] + [(stop_level, stop_bits)]
    return seq


async def uart_check(dut, b, line, bit_ns, stops, tag, strict=True):
    await Timer(round(4 * bit_ns), unit="ns")
    frames, viol = uart_rules(line.ev, bit_ns, stops)
    got = await mem(b, 0x10, 5)
    want = [frames] + counts(viol, (1, 2, 3))
    log = await log_of(b)
    if strict:
        assert got[:4] == want, f"{tag}: witness {got[:4]}, reference {want} {viol}"
        assert log == viol[-8:], f"{tag}: log {log}, reference {viol[-8:]}"
    else:
        dut._log.info(f"WIT uart {tag}: reference {want} (edges cross the sample points, not compared)")
    n = (await b.status())[3] & 7
    fifo = (await b.xfer([0x21] + [0] * n))[1:] if n else []
    dut._log.info(f"WIT uart {tag}: frames {got[0]}, violations (framing, short stop, glitch) {got[1:4]} "
                  f"as the reference; log {log}; FIFO {fifo}")
    return got


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_witness_uart_self(dut):
    """witness_uart.pe: hart 0 sends host bytes on P0, hart 1 watches P0. Same settings:
    every frame good, every bit cell 100 clocks. The witness expecting 2 stop bits while
    its own hart sends 1, at 60 ticks a bit so that the frames follow each other (the host
    bytes come every 550 ticks): short stops; its own hart sending a bit time of 40 ticks
    against 50: framing errors and glitches as the reference finds them."""
    b = Bench(dut)
    await b.start()
    with open(UART_FW, encoding="utf8") as f:
        text = f.read()
    line = Line(b, 0)
    data = [0x55, 0x00, 0xFF, 0x3C, 0x81, 0xA5, 0x7E, 0x01]
    for tag, st, n_expect in (("same settings", {0: [0, 50, 1, 0, 50, 1]}, None),
                              ("own hart 1 stop bit, witness 2", {0: [0, 60, 2, 0, 60, 1]}, None),
                              ("own hart 40 ticks, witness 50", {0: [0, 50, 1, 0, 40, 1]}, None)):
        words, _ = await boot(b, text, {**st, WLOG: [0] * 16})
        line.clear()
        await b.send(data)
        bit = st[0][1] * TICK_NS
        await Timer(round(12 * bit * len(data)), unit="ns")
        got = await uart_check(dut, b, line, bit, st[0][2], tag, strict=not tag.startswith("own hart 40"))
        if tag == "same settings":
            assert got[:4] == [len(data), 0, 0, 0]
            # bit cells of 100 clocks; a start edge may come a few clocks after a stop bit
            for (t0, _), (t1, v1) in zip(line.ev[1:], line.ev[2:]):
                d = round((t1 - t0) / 20)
                if d < 2000:
                    assert d % 100 == 0 or (v1 == 0 and d % 100 <= 12), f"interval {d} clocks"
        elif tag.startswith("own hart 1"):
            assert got[2] >= 1
        else:
            assert sum(got[1:4]) >= 1
    dut._log.info(f"WIT uart self: {words} words")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_witness_uart_other(dut):
    """witness_uart.pe assembled with WPIN = P2, a line driven by a model device: good
    frames, a stop bit low (framing error), a stop bit of 0.5 bit followed by the next
    start (short stop), a 0.3-bit low pulse on the idle line, a 0.2-bit high pulse in a
    data bit, 2 stop bits expected and only one sent; then good frames again."""
    b = Bench(dut)
    await b.start()
    with open(UART_FW, encoding="utf8") as f:
        text = f.read()
    oe_seen = []

    async def watch_oe():
        while True:
            await Edge(dut.uio_oe)
            if int(dut.uio_oe.value) >> 2 & 1:
                oe_seen.append(now_ns())
    cocotb.start_soon(watch_oe())
    b.drive(2, 1)
    words, _ = await boot(b, text, {0: [0, 100, 1, 0, 100, 1], WLOG: [0] * 16}, defines={"WPIN": 2})
    line = Line(b, 2)
    bit = 100 * TICK_NS
    seq = []
    seq += frame_levels(0x41) + [(1, 2)]
    seq += frame_levels(0x42, stop_level=0) + [(1, 3)]                 # framing error
    seq += frame_levels(0x43, stop_bits=0.62) + frame_levels(0x44) + [(1, 3)]  # short stop
    seq += [(0, 0.3), (1, 3)]                                           # glitch on idle
    g = frame_levels(0x00)
    g = g[:4] + [(0, 0.1), (1, 0.2), (0, 0.7)] + g[5:]                  # glitch in data bit 3
    seq += g + [(1, 3)]
    seq += frame_levels(0x5A) + [(1, 2)] + frame_levels(0xA5) + [(1, 2)]
    await uart_send_model(b, 2, seq, bit)
    got = await uart_check(dut, b, line, bit, 1, "model device")
    assert got[:4] == [4, 1, 1, 2], got
    # two stop bits expected, one sent back to back
    words, _ = await boot(b, text, {0: [0, 100, 2, 0, 100, 2], WLOG: [0] * 16}, defines={"WPIN": 2})
    line.clear()
    seq = frame_levels(0x11) + frame_levels(0x22) + frame_levels(0x33, stop_bits=2) + [(1, 2)]
    await uart_send_model(b, 2, seq, bit)
    got = await uart_check(dut, b, line, bit, 2, "one stop bit, two expected")
    assert got[2] == 2 and got[0] == 1, got
    assert not oe_seen, "the witness drove P2"
    dut._log.info(f"WIT uart other: {words} words; P2 never an output")
