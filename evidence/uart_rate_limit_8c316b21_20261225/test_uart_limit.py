# UART receiver: how far the sender's bit time may be off, at sender phases down to 0.1 ns around the chip's clock edge
# Put this file into test/ and run it as COCOTB_TEST_MODULES=test_uart_limit (the two commands are in README.md).
import os, cocotb
from cocotb.triggers import RisingEdge
from cocotb.utils import get_sim_time
import test_uart as tu

starts, plain = [], tu.drive_levels


async def timed(b, levels, bit_ps):
    starts.append(get_sim_time("ps"))
    await plain(b, levels, bit_ps)


tu.drive_levels = timed


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def test_limit(dut):
    b = await tu.new_bench(dut)
    await RisingEdge(dut.clk)
    edge = get_sim_time("ps")
    phases = [float(x) for x in os.environ["PHASES"].split(",")]
    for pct in [float(x) for x in os.environ["PCTS"].split(",")]:
        sbit = round(50 * tu.TICK_PS * (100 + pct) / 100)
        for ph in phases:
            # 8E1, 50 ticks set, the four characters of test_uart_rate_tolerance, nothing sent by the chip
            _, ok, d = await tu.duplex(b, 50, 8, tu.EVEN, 1, [], [0x55, 0x00, 0xF0, 0x0F], phase_ps=round(ph * 1000), sender_bit_ps=sbit)
            dut._log.info(f"LIMIT {pct:+g} % sender bit {sbit / 1000:g} ns phase {ph:g} ns, first edge {(starts[-1] - edge) % 20000 / 1000:g} ns "
                          f"after a rising clock edge: {'pass' if ok else 'FAIL'}, received {bytes(d['rx']).hex(' ')}, late flags {d['late']}")
