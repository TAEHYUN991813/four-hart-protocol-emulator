# X-10 기술 문서가 허용하는 범위의 끝에서 x10_tw523.pe 를 돌리는 경계 시험 (동결된 모형과 시험의 함수를 그대로 씀)
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests for firmware/x10_tw523.pe, on the frozen Tw523 model and the frozen judges.

Each test sits at an end of a range that the technical note allows and that test_x10_tw523.py
does not run ([TN p.N]: printed page numbers of the source). All at 1/25 of the true times, as
the frozen scaled tests. X10_FW selects another firmware file, as there."""
import contextlib

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

import test_x10_tw523 as base
from test_x10_tw523 import RX, TICKS, TX, ZC, Chip, Rig, chip, receive
from test import CLK_PS, Bench
from x10_tw523_model import BLOCK_HC, GAP_HC, HALF_US, Scale, Tw523, code, now, until

SC = Scale(TICKS / base.REAL)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_tx_rising_late(dut):
    """The detect 100 us late at its rising and 0 at its falling transitions ("either transition"
    [TN p.9]; the frozen test has the other way round), all bits 1 (J/Status Request), the start
    at a falling transition.
    Passes when every envelope keeps its limits and the block comes back once."""
    c = code("J", "Status Request")
    await base.transmit(chip(dut), "edge tx, detect 100/0 us late", [(c, 2)], [c], zc_delay=(100, 0), zc_first=0)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_rx_mixed(dut):
    """The shortest receive pulse, 200 us to 1 ms after the zero crossing [TN p.7 Figure 9], with the
    detect late at its rising transitions only: valid from 100 to 900 us after one transition and
    from 200 to 1000 us after the other. All bits 0 (M/13).
    Passes when the code is reported once."""
    await receive(chip(dut), "edge rx M/13, detect 100/0 us late", code("M", "13"), zc_delay=(100, 0),
                  rx_fall=200, rx_rise=1000)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_rx_long_low(dut):
    """Figure 9 gives the end of the receive pulse as "1 ms Min." and no maximum: here the output
    stays low for 8 of the 8.33 ms, all bits 1.
    Passes when each half cycle is still read as its own bit."""
    await receive(chip(dut), "edge rx J/Status Request, low 100 to 8000 us", code("J", "Status Request"),
                  rx_fall=100, rx_rise=8000)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_dim_run(dut):
    """A pair, then five blocks of Bright: "transmitted continuously with no gaps", and "a 3 cycle gap
    is necessary between different codes" [TN p.5 NOTE 1]; the output shows the first and every
    third [TN p.5 NOTE 3].
    Passes when the gap is 3 cycles exactly (the host interface: the first zero crossing that
    the rules allow), and pair, block 2 and block 5 are reported."""
    pair, bright = code("M", "13"), code("M", "Bright")
    async with chip(dut)() as r:
        await r.product.send(pair, 2)
        await r.go()
        await r.product.send(bright, 5)
        starts = await r.tw.sent([(pair, 2), (bright, 5)])
        await r.reports([pair, bright, bright])
        r.log(f"edge pair, five blocks of Bright, starts at half cycles {starts}")
        assert starts[1] - (starts[0] + 2 * BLOCK_HC) == GAP_HC, starts


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_rx_closest(dut):
    """Two pairs on the line 3 cycles apart, the least the source allows [TN p.5 NOTE 1]: 3 cycles and
    the first transmission of the second pair lie between the two outputs.
    Passes when both are reported once and in order."""
    a, z = code("P", "16"), code("E", "Off")
    async with chip(dut)(zc_first=1) as r:
        r.tw.remote(a, 1)
        r.tw.remote(z, 1 + BLOCK_HC + GAP_HC + BLOCK_HC + 1)
        await r.go()
        await r.reports([a, z])
        assert not any(r.tw.bits), "something was transmitted without a request"
        r.log("edge rx, two pairs 3 cycles apart")


class SilentHost(Chip):
    """A host that writes requests but reads nothing until `listen` is set."""
    listen = False

    async def _fifo(self):
        if self.listen:
            return await super()._fifo()
        async with self.lock:
            st = (await self.b.status())[3]
            n = min(4 - (st >> 4 & 7), len(self.todo))
            if n > 0:
                await self.b.xfer([0x20] + self.todo[:n])
                del self.todo[:n]


@contextlib.asynccontextmanager
async def rig(dut, cls, **mains):
    """As chip() of the frozen test, with another class for the chip."""
    b = Bench(dut)
    await b.start()
    tw = Tw523(b, SC, ZC, TX, RX, **mains)
    r = Rig(dut, tw, cls(b, TICKS))
    await r.product.load()
    try:
        yield r
    finally:
        r.tw.stop()
        await r.product.stop()


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_silent_host(dut):
    """The host reads nothing during three requests, two pairs and three blocks of Dim; their three
    reports are 6 bytes, the output FIFO holds 4, and the third report falls due before the last
    block of Dim. The envelopes have their limits whatever the host does [TN p.5, p.9].
    Passes when every envelope is right and the three codes come out in order afterwards."""
    codes = [code("A", "3"), code("L", "On"), code("D", "Dim")]
    want = list(zip(codes, (2, 2, 3)))
    async with rig(dut, SilentHost) as r:
        await r.product.send(*want[0])
        await r.go()
        for c, n in want[1:]:
            await r.product.send(c, n)
        starts = await r.tw.sent(want)
        assert not r.product.reports
        r.product.listen = True
        await r.tw.done(len(r.tw.bits) + 2)
        assert [c for _, c in r.product.reports] == codes, r.product.reports
        r.log(f"edge silent host, starts at half cycles {starts}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_x10_edge_request_phase(dut):
    """The last byte of a request arrives at 26 times from 3.2 us before to 0.8 us after a zero
    crossing (true time 80 us before to 20 us after), in steps of 0.16 us, 4 ticks: whatever the
    firmware does for the host then may not delay the first envelope beyond 50 us [TN p.5, p.9].
    Between the steps the chip is soft reset and the mains start again.
    Passes when each request starts at the first or the second zero crossing after it and every
    envelope keeps its limits. Prints the largest delay seen."""
    c = code("A", "2")
    async with rig(dut, Chip) as r:
        b, worst, first = r.tw.b, 0.0, []
        for i in range(26):
            if i:
                r.tw.stop()
                await b.xfer([0x01, 4])
                r.tw = Tw523(b, SC, ZC, TX, RX, zc_delay=(0, 0), zc_first=i & 1)
                await b.xfer([0x01, 1])
                r.product.tw = r.tw
                await Timer(10, unit="us")
            tw = r.tw
            tw.start()
            # four bytes of 80 clocks and the lead of the transfer: 325 clocks to the last bit
            arrive = tw.t0 + SC.ps(HALF_US) + SC.ps(-80 + 4 * i)
            await until(arrive - 325 * CLK_PS)
            await b.xfer([0x20, c[0], c[1], 2])
            starts = await tw.sent([(c, 2)], limit=12, stop=2)
            assert starts[0] in (1, 2), f"step {i}: started at half cycle {starts[0]}"
            tw.check()
            z = tw.zc_edges[starts[0]]
            delay = SC.us(min(p[0] for p in tw.pulses if p[0] >= z) - z)
            worst = max(worst, delay)
            first.append(starts[0])
        dut._log.info(f"X10 edge request phase: starts at half cycles {first}, largest delay of an envelope "
                      f"{worst:.1f} us of 50, at {now()} ps")
