# 칩 없이 hdq_model.py 의 host 와 device 를 서로 통신시켜 test_hdq.py 의 모든 case 를 돌리고, 규격을 어긴 모형이 걸리는지 보는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The two sides of hdq_model.py against each other, without the chip and without firmware
(COCOTB_TEST_MODULES=test_hdq_model): the clock does not run and the chip stays in reset, so
its pins are released. These tests say nothing about the chip and are not tests of the pick.

- test_hdq_model_source: what the models put on the line equals what the source shows, the
  read cycle of Figure 1 (p. 1) and the UART bytes of p. 5 and 6.
- test_hdq_model_sides: every case of test_hdq.py passes with a model in the chip's place.
- test_hdq_model_faults: every case fails with a model in the chip's place that breaks one
  rule of the source (FAULTS names the rule and the case that must fail).
"""
import cocotb
from cocotb.triggers import Edge, FallingEdge, Timer

import test_hdq as T
from hdq_model import UART_BIT, UART_CYCLE, UART_LOW0, UART_LOW1, Bus, HdqDevice, HdqHost, now, ps, uart_rule
from test import Bench

CASES = {n[5:]: f for n, f in vars(T).items() if n.startswith("case_")}


class ModelDut:
    """A model in the chip's place, with the calls of test_hdq.ChipDut."""

    def __init__(self, dut, host=HdqHost, device=HdqDevice, **times):
        self.log, self.bus = dut._log, Bus(Bench(dut))
        self.host, self.device, self.times = host, device, times
        self.side = None

    async def start_host(self):
        self.side = self.host(self.bus, **{"cycd_max": T.T_CYCD_BQ2650X, **self.times})
        await Timer(100, unit="us")

    async def write(self, addr, value):
        await self.side.write(addr, value)

    async def read(self, addr):
        return await self.side.read(addr)

    async def start_device(self, regs):
        self.side = self.device(self.bus, regs, **self.times)
        await Timer(100, unit="us")

    async def registers(self):
        return list(self.side.regs)

    def finish(self, what, model):
        assert not model.errors, f"{what}: {model.errors[:6]}"
        self.log.info(f"HDQ MODEL {what}: PASS, times (min, max) in us {model.ranges()}")


async def reset(dut):
    """Chip in reset, both sides off the line."""
    for sig in (dut.clk, dut.rst_n, dut.ena, dut.ui_in, dut.ext_oe, dut.ext_out):
        sig.value = 0
    await Timer(1, unit="us")
    assert int(dut.uio_oe.value) == 0 and int(dut.p0.value) == 1, "the chip in reset holds P0"


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_hdq_model_source(dut):
    """Figure 1: break, lows narrow wide wide wide wide narrow narrow, wide (R/W), eight wide;
    t(RSPS) from the fall of the R/W bit. The UART bytes 0xFE and 0xC0."""
    await reset(dut)
    bus = Bus(Bench(dut))
    lows = []

    async def record():
        while True:
            await FallingEdge(bus.line)
            t = now()
            await Edge(bus.line)
            lows.append((t, (now() - t) / 1e6))
    cocotb.start_soon(record())
    dev = HdqDevice(bus, T.registers())
    host = HdqHost(bus)
    assert await host.read(0x61) == (0, 0x00)
    await Timer(1, unit="us")  # the recorder takes the last rise
    assert len(lows) == 1 + 8 + 8, lows
    assert lows[0][1] >= 190
    kinds = "".join("n" if w <= 50 else "W" for _, w in lows[1:])
    assert kinds == "nWWWWnn" + "W" + "W" * 8, kinds
    assert host.times["RSPS"] == [(lows[9][0] - lows[8][0]) / 1e6]
    assert not dev.errors and not host.errors, (dev.errors, host.errors)
    # p. 5: 17.3 us per bit, 0xFE low for 34.6 us, 0xC0 for 121.5 us, 190.9 us in total
    for exact, text in ((UART_BIT, 17.3), (UART_LOW1, 34.6), (UART_LOW0, 121.5), (UART_CYCLE, 190.9)):
        assert abs(exact - text) < 0.15, (exact, text)
    # p. 6: a 1 (32 to 50 us) and a 0 (80 to 145 us) of the device as a UART host reads them
    assert [uart_rule(w) for w in (32, 50, 80, 145)] == [1, 1, 0, 0]
    dut._log.info(f"HDQ MODEL source: Figure 1 {kinds}, lows {[round(w, 1) for _, w in lows]} us")


@cocotb.test(timeout_time=1000, timeout_unit="ms")
async def test_hdq_model_sides(dut):
    """Every case of test_hdq.py with a model in the chip's place; no error on either side."""
    for name, case in CASES.items():
        await reset(dut)
        d = ModelDut(dut)
        t0 = now()
        await case(d)
        assert not d.side.errors, f"{name}: stand-in {d.side.errors[:6]}"
        dut._log.info(f"HDQ MODEL {name}: both sides agree, {(now() - t0) / 1e9:.1f} ms on the line")
        d.bus.stop()


# Stand-ins that break one rule each. ----------------------------------------------------------

def msb_first(value, n=8):
    return [(value >> i) & 1 for i in reversed(range(n))]


def from_msb_first(bits):
    return int("".join(map(str, bits)), 2)


class HostMsb(HdqHost):
    order, value = staticmethod(msb_first), staticmethod(from_msb_first)


class HostRw(HdqHost):
    WRITE = 0


class HostNoBreak(HdqHost):
    async def brk(self, us=None, interrupt=False):
        pass


class HostFalseOk(HdqHost):
    """Reports whatever bits came as data."""
    async def read(self, addr, gaps=None, brk=True):
        await self.brk()
        await self.send(self.command(addr, False))
        return 0, self.value(await self._response())


def sampler(side, at):
    """The side reads a bit by the level `at` us after the fall."""
    class Sampler(side):
        def bit(self, low, one, zero, names):
            return int(low < ps(at))
    return Sampler


class DevMsb(HdqDevice):
    order, value = staticmethod(msb_first), staticmethod(from_msb_first)


class DevRw(HdqDevice):
    WRITE = 0


class DevSixBits(HdqDevice):
    """Ignores the last address bit."""
    async def _low(self, t0, t1):
        if len(self.bits) == 6 and t1 - t0 < ps(T.T_B):
            t1 = t0 + ps(110)
        return await super()._low(t0, t1)


class DevNoReset(HdqDevice):
    """A break does not clear the bits received so far."""
    def reset(self, t):
        self.t_break, self.t_host = t, None


class DevEarlyStore(HdqDevice):
    """Writes each data bit into the register as it comes."""
    async def _low(self, t0, t1):
        r = await super()._low(t0, t1)
        if len(self.bits) > 8:
            a, i = self.value(self.bits[:7]), len(self.bits) - 9
            self.regs[a] = self.regs[a] & ~(1 << i) | self.bits[-1] << i
        return r


class DevDeaf(HdqDevice):
    """Does not look at the line while it answers."""
    async def _respond(self, addr, t_rw):
        fall = t_rw + self._draw("rsps")
        for v in self.order(self.regs[addr]):
            await Timer(max(1, fall - now()), unit="ps")
            self.bus.pull(self, True)
            await Timer(self._draw("dw1" if v else "dw0"), unit="ps")
            self.bus.pull(self, False)
            fall += self._draw("cycd")


class DevGapLimit(HdqDevice):
    """Gives up a communication after 2 ms without a bit."""
    async def _low(self, t0, t1):
        if self.t_host is not None and t0 - self.t_host > ps(2000):
            self.bits = []
        return await super()._low(t0, t1)


class DevAck(HdqDevice):
    """Acknowledges a write with a low."""
    async def _low(self, t0, t1):
        n = len(self.writes)
        r = await super()._low(t0, t1)
        if len(self.writes) > n:
            await Timer(20, unit="us")
            self.bus.pull(self, True)
            await Timer(20, unit="us")
            self.bus.pull(self, False)
        return r


H, D = "host", "device"
FAULTS = [
    # (role, what is wrong, stand-in arguments, the case that must fail)
    (H, "t(B) 189 us", dict(b=189), "host_write"),
    (H, "t(BR) 39 us", dict(br=39), "host_write"),
    (H, "t(HW1) 31 us", dict(hw1=31), "host_write"),
    (H, "t(HW1) 51 us", dict(hw1=51), "host_write"),
    (H, "t(HW0) 99 us", dict(hw0=99), "host_read"),
    (H, "t(HW0) 146 us", dict(hw0=146), "host_read"),
    (H, "t(CYCH) 189 us", dict(cych=189), "host_write"),
    (H, "most-significant bit first", dict(host=HostMsb), "host_write"),
    (H, "most-significant bit first", dict(host=HostMsb), "host_read"),
    (H, "R/W inverted", dict(host=HostRw), "host_write"),
    (H, "R/W inverted", dict(host=HostRw), "host_read"),
    (H, "no break", dict(host=HostNoBreak), "host_read"),
    (H, "gives up 300 us after the R/W bit", dict(patience=-20), "host_read_corners"),
    (H, "gives up 255 us after a data bit", dict(cycd_max=250, patience=5), "host_read_corners"),
    (H, "samples at 48 us", dict(host=sampler(HdqHost, 48)), "host_read_corners"),
    (H, "samples at 82 us", dict(host=sampler(HdqHost, 82)), "host_read_corners"),
    (H, "missing bits reported as data", dict(host=HostFalseOk), "host_no_response"),
    (D, "t(RSPS) 189 us", dict(rsps=189), "device_read"),
    (D, "t(RSPS) 321 us", dict(rsps=321), "device_read"),
    (D, "t(DW1) 31 us", dict(dw1=31), "device_read"),
    (D, "t(DW1) 51 us", dict(dw1=51), "device_read"),
    (D, "t(DW0) 79 us", dict(dw0=79), "device_read"),
    (D, "t(DW0) 146 us", dict(dw0=146), "device_read"),
    (D, "t(CYCD) 189 us", dict(cycd=189), "device_read"),
    (D, "t(CYCD) 251 us", dict(cycd=251), "device_read"),
    (D, "most-significant bit first", dict(device=DevMsb), "device_read"),
    (D, "most-significant bit first", dict(device=DevMsb), "device_write"),
    (D, "R/W inverted", dict(device=DevRw), "device_read"),
    (D, "last address bit ignored", dict(device=DevSixBits), "device_read"),
    (D, "last address bit ignored", dict(device=DevSixBits), "device_write"),
    (D, "a low after a write", dict(device=DevAck), "device_write"),
    (D, "samples at 48 us", dict(device=sampler(HdqDevice, 48)), "device_host_corners"),
    (D, "samples at 102 us", dict(device=sampler(HdqDevice, 102)), "device_host_corners"),
    (D, "break taken from 200 us on", dict(b_min=200), "device_host_corners"),
    (D, "gives up after 2 ms high", dict(device=DevGapLimit), "device_gaps"),
    (D, "break does not clear the bits", dict(device=DevNoReset), "device_break"),
    (D, "stores a write that is not complete", dict(device=DevEarlyStore), "device_break"),
    (D, "answers on through a break", dict(device=DevDeaf), "device_break"),
]


@cocotb.test(timeout_time=3000, timeout_unit="ms")
async def test_hdq_model_faults(dut):
    """Each fault makes the case named for it fail."""
    missed = []
    for role, what, args, case in FAULTS:
        await reset(dut)
        d = ModelDut(dut, **args)
        try:
            await CASES[case](d)
        except AssertionError as e:
            dut._log.info(f"HDQ FAULT {role} {what}: {case} fails: {str(e)[:150]}")
        else:
            missed.append((role, what, case))
        d.bus.stop()
    assert not missed, missed
    dut._log.info(f"HDQ MODEL faults: {len(FAULTS)} of {len(FAULTS)} caught")
