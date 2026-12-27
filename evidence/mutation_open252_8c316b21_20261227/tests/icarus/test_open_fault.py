# 메모리 자가 시험이 센 실패 읽기 수의 위 바이트를, 셀 여러 개를 고장 낸 메모리 모델로 확인하는 시험 (RTL 전용)
"""docs/mbist.md, result bytes 1 and 2: "failing reads ... (high byte first)". A block of cells that
cannot hold 1 gives two failing reads a cell in March C- with one background, as in
test_mbist_chip.test_fault_is_found. RTL only: the fault is put into the memory model (macro/)."""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_mbist_chip import FILL, WORDS, decode, macro, mbist  # noqa: E402


async def stuck_block(dut, mac, words, b_):
    """Bit b_ of the given words is cleared after every clock edge that writes one of them."""
    m = macro(dut, mac)
    cells = m.i_SRAM_1P_behavioral_bm_bist.memory
    while True:
        await RisingEdge(dut.clk)
        a = m.A_BIST_ADDR.value
        await Timer(2, unit="ns")
        if a.is_resolvable and int(a) in words:
            v = cells[int(a)].value
            if v.is_resolvable and int(v) >> b_ & 1:
                cells[int(a)].value = int(v) & ~(1 << b_)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_count_of_many_failing_reads(dut):
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    for n in (100, 300):
        task = cocotb.start_soon(stuck_block(dut, 1, range(40, 40 + n), 5))
        d = decode(await mbist(b, 1))
        task.cancel()
        dut._log.info(f"OPEN FAULT {n} cells stuck at 0: {d}")
        assert (d["fail"], d["done"], d["count"], d["addr"], d["syn"]) == (1, 1, 2 * n, 40, 1 << 5), d
        assert d["cycles"] == 4 + 10 * WORDS[1], d
