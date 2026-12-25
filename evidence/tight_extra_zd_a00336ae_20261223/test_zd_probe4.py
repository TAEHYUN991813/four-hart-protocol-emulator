# 확인 전용(등록 시험 아님): 지연 0 게이트 수준에서 _tight_run, _tight_more, _tight_extra 를 돌리며 hold_ffs 마다 D 변화를 원래 수, 같은 시각 합친 수(1), clk 하강 표본 변화 수(2)로 세는 cocotb 시험(netlist·이름표를 환경 변수로 바꿔 씀)
"""Counts per flip-flop of the hold_ffs table, for each stage:
  raw: 0/1 to 0/1 changes at every Edge of the D pin (X and Z left out), as test_zd_probe2/3;
  (1): the D changes recorded as (time, value), the changes at one sim time merged into the last
       value of that time, then the 0/1 to 0/1 changes of the merged sequence (X and Z left out);
  (2): D sampled at every falling edge of the tb clock, the samples that are 0 or 1 and differ
       from the previous 0/1 sample.
The pass rule of the caller is (1) >= 1 for every flip-flop.

Environment: NETLIST (the netlist file, its MD5 picks the table, as test_sdf), NL_NAMES (optional:
the path of an nl_names.py to take the table from instead of test/nl_names.py)."""
import importlib.util
import os
import time

import cocotb
from cocotb.triggers import Edge, FallingEdge, ReadOnly
from cocotb.utils import get_sim_time

import test_sdf as T
from tight_extra import _tight_extra


def _table():
    path = os.environ.get("NL_NAMES", "")
    if not path:
        return T.nl_table(os.environ.get("NETLIST", ""))
    spec = importlib.util.spec_from_file_location("nl_names_alt", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.table(os.environ.get("NETLIST", ""))


async def _edges(sig, raw, seq):
    last = str(sig.value)
    seq.append((get_sim_time("ps"), last))
    while True:
        await Edge(sig)
        v = str(sig.value)
        if last in ("0", "1") and v in ("0", "1") and v != last:
            raw[0] += 1
        seq.append((get_sim_time("ps"), v))
        last = v


async def _samples(clk, sigs, cnt):
    prev = {n: None for n in sigs}
    while True:
        await FallingEdge(clk)
        await ReadOnly()
        for n, s in sigs.items():
            v = str(s.value)
            if v in ("0", "1"):
                if prev[n] is not None and v != prev[n]:
                    cnt[n] += 1
                prev[n] = v


def _merged(seq):
    """0/1 changes after merging the changes of one time into its last value."""
    vals, n = [], 0
    for i, (t, v) in enumerate(seq):
        if i + 1 < len(seq) and seq[i + 1][0] == t:
            continue
        vals.append(v)
    for a, c in zip(vals, vals[1:]):
        if a in ("0", "1") and c in ("0", "1") and a != c:
            n += 1
    return n


@cocotb.test()
async def test_zd_probe4(dut):
    up = dut.user_project
    md5, nl = _table()
    names = [n for n, _, _, _ in nl["hold_ffs"]]
    q = {n: qq for n, qq, _, _ in nl["hold_ffs"]}
    raw = {n: [0] for n in names}
    seq = {n: [] for n in names}
    smp = {n: 0 for n in names}
    for n in names:
        cocotb.start_soon(_edges(up[n]["D"], raw[n], seq[n]))
    cocotb.start_soon(_samples(dut.clk, {n: up[n]["D"] for n in names}, smp))
    b = T.Bench(dut)
    await b.start()
    w0 = time.time()

    def rep(stage):
        cocotb.log.info(f"ZDPROBE4 after {stage} ({get_sim_time('ns'):.0f} ns, wall {time.time() - w0:.0f} s) "
                        "raw/(1)/(2): " + ", ".join(f"{q[n]}={raw[n][0]}/{_merged(seq[n])}/{smp[n]}" for n in names))
    cocotb.log.info(f"ZDPROBE4 netlist {md5}, table {nl.get('run', '?')}")
    await T._tight_run(b, T.HOLDTIGHT)
    rep("_tight_run")
    await T._tight_more(b)
    rep("_tight_more")
    t1 = get_sim_time("ns")
    mark, rxs = await _tight_extra(b)
    rep("_tight_extra")
    bad = [q[n] for n in names if _merged(seq[n]) == 0]
    cocotb.log.info(f"ZDPROBE4 _tight_extra took {get_sim_time('ns') - t1:.0f} ns; sym marker {mark:#04x}; "
                    f"rmii {rxs}; (1) = 0: {bad}; {len(names) - len(bad)}/{len(names)} by (1)")
