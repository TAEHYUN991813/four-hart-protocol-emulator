# I2C 수동 sniffer 펌웨어(i2c_sniff.pe)의 사건 보고를 UM10204 버스 해독기(test_i2c.Monitor)와 비교하고 Fm+ 1 MHz 와 Table 10 최소 시간에서 판정, clock 단위로 한계를 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/i2c_sniff.pe. Run from a private run directory (docs/i2c_sniff.md),
COCOTB_TEST_MODULES=test_i2c_sniff; SNIFF_FW selects another firmware file (controls).

The reference is the bus itself: test_i2c.Monitor decodes every SCL/SDA edge into START,
repeated START, STOP and bytes with ACK/NACK (UM10204 Rev. 7.0, 3.1.4 to 3.1.6). The
traffic comes from the UM10204 controller and target models of test_i2c.py. The
sniffer's event stream must equal the Monitor's decode, and the chip must never drive
SCL or SDA. Only the event byte layout comes from the firmware header. Results are
printed as 'SNIFF ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, Lock, Timer
from cocotb.utils import get_sim_time
import late_check
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import SPEC, Bus, Controller, Monitor, Target  # noqa: E402

FW = os.environ.get("SNIFF_FW", os.path.join(HERE, "..", "firmware", "i2c_sniff.pe"))
SCL, SDA = 6, 7
OVF = 0x10
CLK_NS = 20


def now():
    return get_sim_time("ps")


class Host:
    """Drains the chip's FIFO; pause() stops reading (to fill the ring)."""

    def __init__(self, b):
        self.b, self.got, self.lock, self.run = b, [], Lock(), True
        late_check.hold_host.append(self.lock.acquire)  # stops _run before the late read
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            if self.run:
                async with self.lock:
                    n = (await self.b.status())[3] & 7
                    if n:
                        self.got += (await self.b.xfer([0x21] + [0] * n))[1:]
            await Timer(5, unit="us")

    async def xfer(self, data):
        async with self.lock:
            return await self.b.xfer(data)

    async def drain(self, n_events, quiet_us=300):
        """Wait until n_events are read, or nothing new came for quiet_us. The host link
        reads 4 bytes about every 25 us, slower than a 1 MHz bus makes events; the ring
        holds them meanwhile."""
        last, t_last = len(self.got), get_sim_time("us")
        while len(self.got) < 2 * n_events and get_sim_time("us") - t_last < quiet_us:
            await Timer(10, unit="us")
            if len(self.got) != last:
                last, t_last = len(self.got), get_sim_time("us")

    def events(self):
        return [(self.got[i], self.got[i + 1]) for i in range(0, len(self.got) - 1, 2)]


def first_diff(got, want):
    k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
    return f"lengths {len(got)} {len(want)}, first difference at {k}: chip {got[max(0, k - 2):k + 3]} bus {want[max(0, k - 2):k + 3]}"


def reference(tokens):
    """Monitor tokens -> the sniffer's events."""
    ev, first, partial = [], False, 0
    for t in tokens:
        if t == "S":
            ev.append((0x01, 0))
            first, partial = True, 0
        elif t == "Sr":
            ev.append((0x02, 0))
            first, partial = True, 0
        elif t == "P":
            ev.append((0x03, partial))
            partial = 0
        elif isinstance(t, tuple) and t[0] == "bits":
            partial = len(t[1]) - 1             # the Monitor counts the S/P clock too
        else:
            v, a = t
            ev.append(((0x14 if first else 0x10) | (a == "N"), v))
            first = False
    return ev


async def setup(dut):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    h = Host(b)
    await ClockCycles(dut.clk, 100)
    return b, bus, mon, h, len(words)


async def traffic(c, t, rounds=1):
    """Write, write-then-read with a repeated START, plain read, an address nobody has."""
    for k in range(rounds):
        await c.write(0x2A, [0x00, 0x11 + k, 0x22, 0x33])
        await c.read(0x2A, 3, ptr=0x01)
        await c.read(0x2A, 2)
        await c.write(0x13, [0x55])


CUT_BITS = (1, 3, 7, 5)


async def cut_traffic(c):
    """A STOP inside a byte (UM10204 3.1.4: START and STOP are recognized anywhere): after
    1, 3 and 7 bits of an address byte, and after 5 bits of the byte that follows a whole
    (not acknowledged) address byte."""
    for n in CUT_BITS[:3]:
        await c.start()
        for i in range(n):
            await c._clock(0x54 >> (7 - i) & 1, arb=False)
        await c.stop()
    await c.start()
    await c.write_byte(0x26)
    for i in range(CUT_BITS[3]):
        await c._clock(0xA5 >> (7 - i) & 1, arb=False)
    await c.stop()


def ctl_for(f_hz, bus):
    p = 1e9 / f_hz
    return Controller(bus, low_ns=round(0.6 * p), high_ns=round(0.4 * p), hold_ns=max(40, round(0.15 * p)))


async def run_round(c, t, mon, h, mode, rounds=1):
    """One traffic round; returns (sniffer events == bus decode, bus timing errors
    against the Table 10 minimums of `mode`, measured minimums)."""
    mon.clear()
    h.got.clear()
    await traffic(c, t, rounds)
    await Timer(20, unit="us")
    tokens, mins, errs = mon.check(mode)
    want = reference(tokens)
    await h.drain(len(want))
    return h.events() == want, errs, mins, h.events(), want


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_sniff_speeds(dut):
    """The same traffic (the target changes SDA 30 ns after the SCL fall) at 100 kHz,
    400 kHz and 1 MHz (UM10204 Sm, Fm and Fm+, SCL low 60 % of the period) must decode
    exactly; then 1.25 to 2.5 MHz to find where the firmware stops keeping up. The chip
    never drives SCL or SDA."""
    b, bus, mon, h, words = await setup(dut)
    t = Target(bus, addr=0x2A, regs=[0x40 + i for i in range(16)], tvd_ns=30)
    results = {}
    for f in (100e3, 400e3, 1e6, 1.25e6, 1.6e6, 2e6, 2.5e6):
        c = ctl_for(f, bus)
        mon.clear()
        h.got.clear()
        await traffic(c, t)
        await Timer(20, unit="us")
        want = reference(mon.check("Sm")[0])
        await h.drain(len(want))
        got = h.events()
        results[f] = got == want
        if f <= 1e6:
            assert got == want, f"{f / 1e3:.0f} kHz: {first_diff(got, want)}"
            # STOPs inside a byte: the STOP event carries the SCL pulses since the last whole byte
            mon.clear()
            h.got.clear()
            await cut_traffic(c)
            await Timer(20, unit="us")
            want_cut = reference(mon.check("Sm")[0])
            assert tuple(n for k, n in want_cut if k == 0x03) == CUT_BITS, want_cut
            await h.drain(len(want_cut))
            got_cut = h.events()
            assert got_cut == want_cut, f"{f / 1e3:.0f} kHz, STOP inside a byte: {first_diff(got_cut, want_cut)}"
        if not got == want:
            dut._log.info(f"SNIFF {f / 1e3:.0f} kHz: first difference at event "
                          f"{next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))}")
    assert not mon.drive_high and int(dut.uio_oe.value) & 0xC0 == 0
    ok = [f for f, r in results.items() if r]
    dut._log.info(f"SNIFF speeds: {words} words, exact at {[round(f / 1e3) for f in ok]} kHz, "
                  f"STOP after {CUT_BITS} bits of a byte reported with these counts up to 1 MHz, "
                  f"not at {[round(f / 1e3) for f, r in results.items() if not r]} kHz")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_sniff_ring_overflow(dut):
    """400 kHz with the host not reading: the ring (48 events) plus the FIFO fill, later
    events are dropped and counted (OVF); after the host reads again the events it gets
    are the first ones of the traffic, in order."""
    b, bus, mon, h, words = await setup(dut)
    t = Target(bus, addr=0x2A, regs=[0x40 + i for i in range(16)], tvd_ns=100)
    c = ctl_for(400e3, bus)
    h.run = False
    mon.clear()
    await traffic(c, t, rounds=6)
    await Timer(50, unit="us")
    h.run = True
    await Timer(2, unit="ms")
    want = reference(mon.check("Fm")[0])
    got = h.events()
    ovf = (await h.xfer([0x13, OVF, 0]))[2]
    dut._log.info(f"SNIFF overflow: {len(want)} events on the bus, {len(got)} delivered, OVF {ovf}")
    assert 47 <= len(got) <= 50 and got == want[:len(got)], (len(got), got[-3:])
    assert ovf == len(want) - len(got), (ovf, len(want), len(got))


def fmp_ctl(bus, low, high, buf=500, edge=260):
    """A controller at the Fm+ minimums of UM10204 Table 10: SDA changed 1 ns after the
    SCL fall (tHD;DAT 0), tHD;STA = tSU;STA = tSU;STO = `edge` ns, tBUF = `buf` ns."""
    return Controller(bus, low_ns=low, high_ns=high, hold_ns=1, su_sta=edge, hd_sta=edge,
                      su_sto=edge, buf=buf)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_sniff_fmplus(dut):
    """1 MHz with the Fm+ minimums of Table 10 on the bus, checked by the bus monitor:
    tHIGH 260 ns with tLOW 740 ns, and tLOW 500 ns with tHIGH 500 ns; tHD;STA, tSU;STA,
    tSU;STO 260 ns, tBUF 500 ns, the controller's data hold 0 (1 ns), the target's data
    valid 1 ns and 450 ns after the SCL fall (450 ns with tLOW 500 ns leaves the 50 ns
    tSU;DAT). Every round must decode exactly."""
    b, bus, mon, h, words = await setup(dut)
    rows = []
    for low, high in ((740, 260), (500, 500)):
        for tvd in (1, 450):
            t = Target(bus, addr=0x2A, regs=[0x40 + i for i in range(16)], tvd_ns=tvd,
                       name=f"t{low}_{tvd}")
            ok, errs, mins, got, want = await run_round(fmp_ctl(bus, low, high), t, mon, h, "Fm+", 2)
            t.task.cancel()
            assert not errs, f"traffic not inside Fm+: {errs}"
            assert ok, f"tLOW {low} tHIGH {high} tVD {tvd}: {first_diff(got, want)}"
            rows.append((low, high, tvd, mins["low"], mins["high"], mins["su_dat"], mins["buf"], len(want)))
    assert int(dut.uio_oe.value) & 0xC0 == 0
    for r in rows:
        dut._log.info(f"SNIFF Fm+ tLOW {r[0]} tHIGH {r[1]} tVD;DAT {r[2]} ns: exact, {r[7]} events; bus "
                      f"minimums tLOW {r[3]:.0f} tHIGH {r[4]:.0f} tSU;DAT {r[5]:.0f} tBUF {r[6]:.0f} ns")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sniff_limits(dut):
    """Where the sampler stops keeping up, in clocks of 20 ns: tLOW lowered one clock at a
    time (tHIGH 260 ns), tHIGH lowered (tLOW 500 ns), tBUF lowered (tLOW 500, tHIGH
    260 ns, tHD;STA 260 ns). The smallest value that still decodes exactly must be below
    the Fm+ minimum."""
    b, bus, mon, h, words = await setup(dut)
    t = Target(bus, addr=0x2A, regs=[0x40 + i for i in range(16)], tvd_ns=1)
    found = {}
    for name, spec, mk in (
            ("tLOW", 500, lambda v: fmp_ctl(bus, v, 260)),
            ("tHIGH", 260, lambda v: fmp_ctl(bus, 500, v)),
            ("tBUF", 500, lambda v: fmp_ctl(bus, 500, 260, buf=v))):
        await h.xfer([0x01, 0])            # a failed round can leave the sniffer mid-byte:
        await h.xfer([0x01, 4])            # restart both harts before each sweep
        await h.xfer([0x01, 3])
        await Timer(20, unit="us")
        best = None
        v = spec
        while v > 0:
            ok, errs, mins, got, want = await run_round(mk(v), t, mon, h, "Fm+")
            if not ok:
                break
            best = v
            v -= CLK_NS
        found[name] = (best, v)
        assert best is not None and best < spec, f"{name}: not exact at the Fm+ minimum {spec} ns"
        dut._log.info(f"SNIFF limit {name}: exact down to {best} ns ({best // CLK_NS} clocks), "
                      f"wrong at {v} ns ({v // CLK_NS} clocks); Fm+ minimum {spec} ns ({spec // CLK_NS} clocks)")

