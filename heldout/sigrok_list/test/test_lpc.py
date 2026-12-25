# 칩이 LPC 호스트일 때, Intel LPC 1.1 의 사이클 형식(START, CYCTYPE+DIR, ADDR, DATA, TAR, SYNC)으로 쓴 주변장치 모델이 응답하고 판정하며 sigrok 기대값을 남기는 시험
"""sigrok row lpc (heldout/sigrok_list, batch D).

Model (Intel Low Pin Count Interface Specification 1.1, chapter 4 fields and chapter 5 cycle
types; see notes/lpc.md): fields are sampled on rising LCLK. A cycle starts with LFRAME#
low; the START value is the LAD of the last clock with LFRAME# low (0000: start of a target
cycle); the next clock is CYCTYPE+DIR (0000 I/O read, 0110 memory write); then ADDR, MSN
first (4 nibbles for I/O, 8 for memory); a write then has DATA, LSN first; then TAR, two
clocks of 1111 (the host drives it, then floats); then the peripheral's SYNC (0101 / 0110
wait, 0000 ready); a read then has DATA from the peripheral, LSN first; then the
peripheral's TAR (drives 1111, then floats). The peripheral here is this test: it answers
the write with one short wait and the read with two long waits. Timing: the host's LAD and
LFRAME# do not change within 20 ns of a rising LCLK (the specification asks Tsu 7 ns,
Th 0 ns of a 33 MHz PCI clock; at this slow clock the outputs change on falling LCLK)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

CLK_NS = 20
LFRAME, LCLK = 0, 1
LAD = [2, 3, 4, 5]
MW_ADDR, MW_DATA = 0xFED40A3C, 0xC5
IO_ADDR, IO_DATA = 0x0F2E, 0x96
START = {0b0000: "Start of cycle for a target"}
CT = {0b0000: "I/O read", 0b0110: "Memory write"}


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_lpc(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(6)]
    cycles, resp, st = [], [], {"s": "IDLE"}

    def lad():
        return sum(b.level(p) << i for i, p in enumerate(LAD))

    def on_rise(c):
        s, v, fr = st["s"], lad(), b.level(LFRAME)
        if s == "IDLE":
            if fr == 0:
                st.update(s="START", start=v, t=c)
        elif s == "START":
            if fr == 0:
                st["start"] = v                       # the last START value counts
            else:
                assert st["start"] == 0, f"START {st['start']:04b}"
                assert v in CT, f"CYCTYPE+DIR {v:04b}"
                st.update(s="ADDR", ct=v, addr=0, n=8 if v == 0b0110 else 4, k=0, ts=[c])
        elif s == "ADDR":
            st["addr"] = (st["addr"] << 4) | v
            st["k"] += 1
            st["ts"].append(c)
            if st["k"] == st["n"]:
                st.update(s="WDATA" if st["ct"] == 0b0110 else "TAR", k=0, data=0)
        elif s == "WDATA":
            st["data"] |= v << (4 * st["k"])
            st["k"] += 1
            st["ts"].append(c)
            if st["k"] == 2:
                st.update(s="TAR", k=0)
        elif s == "TAR":
            assert v == 0b1111, f"host TAR {v:04b} at {c}"
            st["k"] += 1
            if st["k"] == 2:
                d = IO_DATA
                resp.extend([0b0101, 0b0000, 0b1111, None] if st["ct"] == 0b0110 else
                            [0b0110, 0b0110, 0b0000, d & 0xF, d >> 4, 0b1111, None])
                st.update(s="SYNC", syncs=[])
        elif s == "SYNC":
            st["syncs"].append(v)
            if v == 0b0000:
                st.update(s="RDATA" if st["ct"] == 0 else "PTAR", k=0, data=st.get("data", 0) if st["ct"] else 0)
        elif s == "RDATA":
            st["data"] |= v << (4 * st["k"])
            st["k"] += 1
            if st["k"] == 2:
                st.update(s="PTAR", k=0)
        elif s == "PTAR":
            assert v == 0b1111, f"peripheral TAR {v:04b}"
            st["k"] += 1
            if st["k"] == 2:
                cycles.append(dict(ct=st["ct"], addr=st["addr"], data=st["data"], syncs=st["syncs"], ts=st["ts"]))
                st["s"] = "IDLE"

    def on_fall():
        if resp:
            v = resp.pop(0)
            for i, p in enumerate(LAD):
                b.drive(p, None if v is None else (v >> i) & 1)

    async def periph():
        clk = b.line(LCLK)
        while True:
            await clk.value_change
            if int(clk.value):
                on_rise(round(cocotb.utils.get_sim_time("ps") / 20000))
            else:
                on_fall()

    data = {0: MW_ADDR >> 24, 1: (MW_ADDR >> 16) & 0xFF, 2: (MW_ADDR >> 8) & 0xFF, 3: MW_ADDR & 0xFF,
            4: MW_DATA, 5: IO_ADDR >> 8, 6: IO_ADDR & 0xFF, 7: 0}
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data=data)
    task = cocotb.start_soon(periph())
    await Timer(110, unit="us")
    task.cancel()
    assert (await late(b))[0] == 0

    ck = lines[LCLK]
    rises = [c for c, v in ck.ev if v == 1]
    for c in rises:
        for p in [LFRAME] + LAD:
            assert all(abs(x - c) * CLK_NS >= 20 for x, _ in lines[p].ev), f"pin {p} changes within 20 ns of LCLK rise {c}"
    got = [(x["ct"], x["addr"], x["data"], x["syncs"]) for x in cycles]
    want = [(0b0110, MW_ADDR, MW_DATA, [0b0101, 0b0000]), (0b0000, IO_ADDR, IO_DATA, [0b0110, 0b0110, 0b0000])]
    assert got == want, got
    rd = (await mem(b, 7))[0]
    assert rd == IO_DATA, f"host stored {rd:#x}, peripheral sent {IO_DATA:#x}"
    dut._log.info(f"lpc: cycles {[(CT[c], hex(a), hex(d)) for c, a, d, _ in got]}, read byte stored {rd:#x}")

    expect = []
    for x in cycles:
        expect += [START[0], "Cycle type: %s" % CT[x["ct"]],
                   ("Address: 0x%08x" if x["ct"] == 0b0110 else "Address: 0x%04x") % x["addr"],
                   "DATA: 0x%02x" % x["data"]]
    t = cycles[0]["ts"][1]          # first address nibble of the write (1111): flip LAD[0]
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "lpc:lframe=p0:lclk=p1:lad0=p2:lad1=p3:lad2=p4:lad3=p5",
                   "ann": "lpc=start:cycle-type:addr:data",
                   "expect": expect,
                   "flip": {"ch": "p2", "t_ns": t * CLK_NS - 100, "dur_ns": 200},
                   "speed": "느리게"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
