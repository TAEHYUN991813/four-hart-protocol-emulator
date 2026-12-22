# PCA9555 GPIO expander 흉내 펌웨어(pca9555.pe)를 TI 데이터시트(SCPS131J) 모델로 판정하는 cocotb 시험: 레지스터 쌍, 극성 반전, 출력 핀, INT 발생과 해제 시간
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/pca9555.pe (docs/pca9555.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_pca9555; PCA_FW selects another firmware file (controls).

Pca9555 below is written from the Texas Instruments PCA9555 data sheet SCPS131J (2005,
revised March 2021), not from the firmware: Table 8-2 address 0100 A2 A1 A0; Table 8-3
command byte and power-up defaults; 8.5.2.3 input registers (pin levels, writes have no
effect; polarity inversion of pins configured as inputs), output registers (drive pins
configured as outputs), configuration (1 = input); 8.5.2.4.1 writes alternate inside the
register pair; 8.5.2.4.2 reads alternate inside the pair and after a restart the stored
command is the register being read; 8.4.1 INT: low when an input pin differs from the
value last read from its port, reset by reading that port (at the ACK or NACK clock) or by
the pin returning, never caused by an output; 6.7 tiv and tir at most 4 us, tpv 200 ns.
The chip's port 1 is split (docs/pca9555.md): outputs on uo[2..7], inputs on ui[3..7].
The controller and bus monitor are the UM10204 models of test_i2c.py.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import Bus, Controller, Monitor, fmt_mins, gpi  # noqa: E402
from test_i2c_maps import tvd_max  # noqa: E402

FW = os.environ.get("PCA_FW", os.path.join(HERE, "..", "firmware", "pca9555.pe"))
SCL, SDA, INT = 6, 7, 5
CLK_NS = 20


def now_ns():
    return get_sim_time("ns")


class Pca9555:
    """Register model of SCPS131J (see the module docstring)."""

    def __init__(self):
        self.reg = {2: 0xFF, 3: 0xFF, 4: 0x00, 5: 0x00, 6: 0xFF, 7: 0xFF}
        self.cmd = 0
        self.ref = [None, None]

    def write(self, data):
        self.cmd = data[0] & 7
        for v in data[1:]:
            if self.cmd >= 2:
                self.reg[self.cmd] = v
            self.cmd ^= 1

    def value(self, k, raw):
        if k >= 2:
            return self.reg[k]
        return raw[k] ^ (self.reg[4 + k] & self.reg[6 + k])

    def read(self, n, cmd, raw):
        if cmd is not None:
            self.cmd = cmd
        out = []
        for i in range(n):
            out.append(self.value(self.cmd, raw))
            if self.cmd < 2:
                self.ref[self.cmd] = raw[self.cmd]
            if i < n - 1:
                self.cmd ^= 1
        return out

    def int_low(self, raw):
        return any((raw[k] ^ self.ref[k]) & self.reg[6 + k] & 0x1F for k in (0, 1))

    def p0_drive(self):
        """Per P0..P4: None (input, released) or the output level."""
        return [None if self.reg[6] >> k & 1 else self.reg[2] >> k & 1 for k in range(5)]

    def gpo(self):
        return (self.reg[3] | self.reg[7]) & 0x3F


class Env:
    """The pins around the chip: P0..P4 (test drivers, None = pull-up), ui[3..7]."""

    def __init__(self, b):
        self.b, self.g = b, 0

    def drive(self, k, level):
        self.b.drive(k, level)

    def set_gpi(self, v):
        self.g = v
        gpi(self.b, v)

    def raw(self):
        r0 = sum(self.b.level(k) << k for k in range(5)) | 0xE0
        return [r0, self.g | 0xE0]


async def boot(dut, a=0):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0x10, a])
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await Timer(20, unit="us")
    c = Controller(bus, low_ns=1300, high_ns=1200, hold_ns=300)
    return b, bus, mon, c, len(words)


def check_pins(b, m):
    oe = int(b.dut.uio_oe.value)
    for k, want in enumerate(m.p0_drive()):
        if want is None:
            assert not oe >> k & 1, f"P{k} driven while an input"
        else:
            assert oe >> k & 1 and b.level(k) == want, f"P{k}: want {want}"
    gpo = int(b.dut.uo_out.value) >> 2 & 0x3F
    assert gpo == m.gpo(), f"general outputs {gpo:#x}, model {m.gpo():#x}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pca9555_regs(dut):
    """400 kHz: power-up defaults; output, polarity and configuration pairs written and read
    back with the pair alternation (3 bytes from register 3: 3, 2, 3); outputs on the pins as
    configured, timed against the ACK clock; input registers with polarity inversion on
    input pins only, writes to them ignored; the restart rule of 8.5.2.4.2; another address
    and the general call not acknowledged."""
    b, bus, mon, c, words = await boot(dut)
    env, m = Env(b), Pca9555()
    m.ref = env.raw()
    e1 = Edges(b, 1)
    mon.clear()

    async def rd(n, cmd=None):
        acks, out = await c.read(0x20, n, ptr=cmd)
        assert all(acks), acks
        want = m.read(n, cmd, env.raw())
        assert out == want, f"read {n}@{cmd}: {[hex(x) for x in out]} model {[hex(x) for x in want]}"

    async def wr(data):
        acks = await c.write(0x20, data)
        assert all(acks), acks
        m.write(data)
        await Timer(2, unit="us")
        check_pins(b, m)

    check_pins(b, m)
    assert b.level(INT) == 1
    for cmd in (2, 4, 6, 0):
        await rd(2, cmd)
    await wr([2, 0x15, 0x2A])
    await rd(2, 2)
    await rd(2, 3)                                    # 3 then 2
    await wr([6, 0xF0, 0xC0])                         # P0-P3 and port 1 bits 0-5 outputs
    t_p1 = e1.ev[-1][0] * CLK_NS
    ev = mon.ev
    t_s = max(t for (_, s0, d0), (t, s, d) in zip(ev, ev[1:])
              if s0 == s == 1 and d0 == 1 and d == 0 and t <= t_p1)
    rises = [t for (_, s0, _), (t, s, _) in zip(ev, ev[1:]) if s0 == 0 and s == 1 and t > t_s]
    t_ack = rises[26]                     # address, command, first data byte: 27th clock
    assert t_p1 - t_ack <= 200, t_p1 - t_ack    # tpv: at most 200 ns after the ACK clock
    await wr([3, 0x01, 0x11, 0x3C])                   # OUT1, OUT0, OUT1
    assert m.reg[3] == 0x3C and m.reg[2] == 0x11
    await wr([0, 0x55, 0x66])                         # input registers: no effect
    await wr([4, 0x11, 0xFF])                         # bit 0 is an output: not inverted
    env.drive(4, 0)
    env.set_gpi(0b10110)
    await Timer(2, unit="us")
    await rd(2, 0)
    await rd(1, 1)
    # restart rule: command 1, read 1 (ACK) and 0 (NACK), then a current read gets 0
    await rd(2, 1)
    await rd(1)
    assert m.cmd == 0
    await rd(8, 2)                                    # 2 3 2 3 ... from the pair
    assert (await c.write(0x21, [2, 0]))[0] is False
    assert (await c.write(0x00, [6]))[0] is False     # general call
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    tvd = tvd_max(mon.ev)
    assert tvd <= 900, tvd
    dut._log.info(f"PCA9555: {words} words; P1 output changed {t_p1 - t_ack:+.0f} ns "
                  f"({(t_p1 - t_ack) / CLK_NS:+.0f} clocks) from the rising edge of the "
                  f"configuration byte's ACK clock; tVD;DAT max {tvd:.0f} ns "
                  f"({tvd / CLK_NS:.0f} clocks); bus {fmt_mins(mins)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_pca9555_int(dut):
    """INT at address 25h (A2..A0 = 5 by DATA_W): an input change asserts it (tiv); reading
    the other port leaves it; reading the port that changed resets it at the NACK clock
    (tir); a pin that returns to the value last read resets it; port 1 inputs the same way;
    output pins never cause it; turning an output into an input whose level differs from
    the last read causes the false interrupt the data sheet describes."""
    b, bus, mon, c, words = await boot(dut, a=5)
    env, m = Env(b), Pca9555()
    m.ref = env.raw()
    eint = Edges(b, INT)
    log = {}

    async def rd(n, cmd=None):
        acks, out = await c.read(0x25, n, ptr=cmd)
        assert all(acks), acks
        want = m.read(n, cmd, env.raw())
        assert out == want, f"read {n}@{cmd}: {[hex(x) for x in out]} model {[hex(x) for x in want]}"

    async def wr(data):
        acks = await c.write(0x25, data)
        assert all(acks), acks
        m.write(data)

    async def int_is(what):
        want = 0 if m.int_low(env.raw()) else 1
        t0 = now_ns()
        while b.level(INT) != want:
            assert now_ns() - t0 < 4000, f"{what}: INT not {want} within 4 us"
            await ClockCycles(dut.clk, 2)
        assert b.level(INT) == want, what

    async def change(what, fn):
        t0 = now_ns()
        fn()
        await Timer(1, unit="ns")         # the pin write lands at the end of this time step
        await int_is(what)
        log[what] = now_ns() - t0
        await Timer(10, unit="us")
        await int_is(what)

    await rd(2, 0)
    await int_is("references read")
    await change("P4 low (tiv)", lambda: env.drive(4, 0))
    assert b.level(INT) == 0
    await rd(1, 1)
    await int_is("port 1 read: kept")
    assert b.level(INT) == 0
    mon.clear()
    await rd(1, 0)
    await int_is("port 0 read")
    t_int = eint.ev[-1][0] * CLK_NS
    rises = [t for (_, s0, _), (t, s, _) in zip(mon.ev, mon.ev[1:]) if s0 == 0 and s == 1]
    t9 = max(t for t in rises if t <= t_int)
    log["port 0 read (tir, from the NACK clock rise)"] = t_int - t9
    assert b.level(INT) == 1 and t_int - t9 <= 4000
    await change("P4 released", lambda: env.drive(4, None))
    assert b.level(INT) == 0
    await change("P4 back to the value read", lambda: env.drive(4, 0))
    assert b.level(INT) == 1
    await change("ui[5] high (port 1 bit 2)", lambda: env.set_gpi(0b00100))
    assert b.level(INT) == 0
    await rd(1, 0)
    await int_is("port 0 read: kept")
    assert b.level(INT) == 0
    await rd(1, 1)
    await int_is("port 1 read")
    assert b.level(INT) == 1
    await wr([6, 0xFE, 0xFF])                         # P0 an output
    await wr([2, 0xFE])                               # P0 low: an output, no INT
    await Timer(10, unit="us")
    await int_is("output change")
    assert b.level(INT) == 1 and b.level(0) == 0
    await rd(1, 0)                                    # P0 read as 0
    await wr([6, 0xFF])                               # P0 an input again: pulled up to 1
    await Timer(5, unit="us")
    await int_is("output turned input (false interrupt)")
    assert b.level(INT) == 0
    await rd(1, 0)
    await int_is("read")
    assert b.level(INT) == 1
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    dut._log.info("PCA9555 INT: " + "; ".join(f"{k} {v:.0f} ns ({v / CLK_NS:.0f} clocks)"
                                             for k, v in log.items()))
