# 확인 전용(등록 시험 아님): RTL 에서 _tight_run, _tight_more, _tight_extra 를 차례로 돌리며 a00336ae hold_ffs 9개의 0/1 변화 수(u_core.polyB[14] 는 D 인 u_hartB.poly_d, 나머지는 Q)를 단계별로 세는 cocotb 시험
import time

import cocotb
from cocotb.triggers import Edge
from cocotb.utils import get_sim_time

import test_sdf as T
from tight_extra import _tight_extra

# (RTL name in nl_names.py, handle path below user_project, bit). The RTL has no D net for most of
# these registers: their Q is counted (a Q change needs a D change, so it is a lower bound of the
# D count). u_core.polyB[14] is the poly register of u_hartB, whose D is its port poly_d
# (exec ? poly_d : polyA in pe_core.v): that net is counted, as at gate level.
SIGS = [("u_sym.nx[0]", "u_sym.nx", 0), ("u_sym.tsr[8]", "u_sym.tsr", 8), ("u_sym.tq1[6]", "u_sym.tq1", 6),
        ("u_shm.qd2[15]", "u_shm.qd2", 15), ("u_sym.tq1[0]", "u_sym.tq1", 0), ("u_sym.nx[9]", "u_sym.nx", 9),
        ("u_shm.xq[11]", "u_shm.xq", 11), ("u_core.polyB[14]", "u_core.u_hartB.poly_d", 14),
        ("u_in_fifo.mem1[1]", "u_in_fifo.mem1", 1)]


def _bit(sig, i):
    s = str(sig.value)
    return s[len(s) - 1 - i]


async def _count(sig, i, out):
    last = _bit(sig, i)
    while True:
        await Edge(sig)
        v = _bit(sig, i)
        if last in "01" and v in "01" and v != last:
            out[0] += 1
        last = v


@cocotb.test()
async def test_tight_extra_rtl(dut):
    up = dut.user_project
    cnt = {n: [0] for n, _, _ in SIGS}
    for n, path, i in SIGS:
        h = up
        for p in path.split("."):
            h = getattr(h, p)
        cocotb.start_soon(_count(h, i, cnt[n]))
    b = T.Bench(dut)
    await b.start()
    w0 = time.time()

    def rep(stage):
        cocotb.log.info(f"RTLPROBE after {stage} ({get_sim_time('ns'):.0f} ns, wall {time.time() - w0:.0f} s): "
                        + ", ".join(f"{n}={cnt[n][0]}" for n, _, _ in SIGS))
    await T._tight_run(b, T.HOLDTIGHT)
    rep("_tight_run")
    await T._tight_more(b)
    rep("_tight_more")
    t1 = get_sim_time("ns")
    mark, rxs = await _tight_extra(b)
    rep("_tight_extra")
    cocotb.log.info(f"RTLPROBE _tight_extra took {get_sim_time('ns') - t1:.0f} ns; sym marker {mark:#04x}; rmii {rxs}")
    still = [n for n, _, _ in SIGS if cnt[n][0] == 0]
    cocotb.log.info(f"RTLPROBE still: {still}")
