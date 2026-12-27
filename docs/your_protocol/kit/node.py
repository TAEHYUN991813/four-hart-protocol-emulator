# 지어낸 프로토콜의 시험이 부르는 start_node, end_node: 등록된 벤치의 두 함수에 시험마다의 시간 한도를 더함
"""start_node(dut) and end_node(bench, pc) for test_protocol.py. BENCH.md says how to use them.

The two functions are those of node_bench.py, the bench of the invented protocols (heldout/invented_fast/kit). Under
./run model the author's model of the node stands in the place of the chip. Here a limit is added: a test that still
runs limit_ms after the start fails."""
import cocotb
from cocotb.triggers import Timer

import node_bench
from node_bench import end_node  # noqa: F401


async def _limit(ms):
    await Timer(ms, "ms")
    raise AssertionError(f"the test still runs {ms} ms after the start of the program")


async def start_node(dut, limit_ms=20):
    bench, pc = await node_bench.start_node(dut)
    cocotb.start_soon(_limit(limit_ms))
    return bench, pc
