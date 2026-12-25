# G2 ADD4 자극(_tight_v4)만 돌려 4ea9936d hold_ffs 중 넷의 0/1 변화 수를 세는 RTL 탐침
import cocotb
from cocotb.triggers import Edge
from test import Bench
from tight_extra import _tight_v4


async def _count(sig, bit, out, key):
    prev = None
    while True:
        await Edge(sig)
        v = sig.value
        if not v.is_resolvable:
            continue
        x = (int(v) >> bit) & 1
        if prev is not None and x != prev:
            out[key] += 1
        prev = x


@cocotb.test()
async def test_g2v4_probe(dut):
    up = dut.user_project
    b = Bench(dut)
    await b.start()
    sigs = {"on_q[4]": (up.u_dly.on_q, 4), "u_pblock1.tq0[3]": (up.u_pblock1.tq0, 3),
            "u_pblock1.smpr[3]": (up.u_pblock1.smpr, 3), "start3[9]": (up.start3, 9)}
    cnt = {k: 0 for k in sigs}
    ts = [cocotb.start_soon(_count(s, i, cnt, k)) for k, (s, i) in sigs.items()]
    await _tight_v4(b)
    for t in ts:
        t.cancel()
    cocotb.log.info(f"G2V4_PROBE {cnt}")
    assert all(v >= 2 for v in cnt.values()), cnt
