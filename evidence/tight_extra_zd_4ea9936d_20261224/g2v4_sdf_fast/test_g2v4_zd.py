# G2 ADD4 자극(_tight_v4)만 지연 0 netlist 에서 돌려 4ea9936d hold_ffs 열두 개의 D 핀 0/1 변화 수를 세는 탐침
import cocotb
from cocotb.triggers import Edge
from test import Bench
from tight_extra import _tight_v4
from nl_names import TABLES


async def _count(sig, out, key):
    prev = None
    while True:
        await Edge(sig)
        v = str(sig.value)
        if v not in ("0", "1"):
            continue
        if prev is not None and v != prev:
            out[key] += 1
        prev = v


@cocotb.test()
async def test_g2v4_zd(dut):
    up = dut.user_project
    ffs = TABLES["4ea9936d"]["hold_ffs"]
    b = Bench(dut)
    await b.start()
    cnt = {q: 0 for _, q, _, _ in ffs}
    ts = [cocotb.start_soon(_count(up[inst].D, cnt, q)) for inst, q, _, _ in ffs]
    await _tight_v4(b)
    for t in ts:
        t.cancel()
    cocotb.log.info(f"G2V4_ZD {cnt}")
