# 칩이 Renesas AUD 분기 추적 출력을 흉내 낼 때, 하드웨어 매뉴얼의 분기 추적 출력 형식(명령 니블, 아래 니블부터, 달라진 비트만)으로 쓴 디버거 모델로 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row aud (heldout/sigrok_list, batch D).

Model (debugger side of the AUD branch trace mode; see notes/aud.md for the manual used):
AUDATA3..0 and nAUDSYNC are sampled on rising AUDCK. Idle: AUDSYNC = 1, AUDATA = 0011.
A branch: one cycle with AUDSYNC = 1 and command 1000/1001/1010/1011 (1, 2, 4 or 8
nibbles follow), then exactly that many cycles with AUDSYNC = 0 carrying the destination
address, lowest nibble first; the upper bits are those of the previous destination. The
test also checks that the firmware sends no more nibbles than the bits that changed need,
and the AUDATA/AUDSYNC set-up and hold around rising AUDCK (>= 20 ns, this test's own)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load  # noqa: E402
from test import Bench  # noqa: E402

CLK_NS = 20
ADDRS = [0x00401A2C, 0x00401A3E, 0x00401A37, 0x00405F00, 0xFFFF8010, 0x0040A5C3]
NIB = {0x8: 1, 0x9: 2, 0xA: 4, 0xB: 8}


def need(prev, a):
    """Nibbles the compressed output needs: 1, 2, 4 or 8."""
    d = prev ^ a
    return 1 if d < 0x10 else 2 if d < 0x100 else 4 if d < 0x10000 else 8


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_aud(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(6)]
    data = {0: len(ADDRS), 28: 0, 29: 0, 30: 0, 31: 0}
    for i, a in enumerate(ADDRS):
        for k in range(4):
            data[1 + 4 * i + k] = (a >> (8 * k)) & 0xFF
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data=data)
    await Timer(250, unit="us")
    assert (await late(b))[0] == 0

    ck = lines[0]
    rises = [c for c, v in ck.ev if v == 1]
    assert len(rises) > 40, f"{len(rises)} AUDCK rising edges"
    for c in rises:
        for e in lines[1:]:
            assert all(abs(x - c) * CLK_NS >= 20 for x, _ in e.ev), f"set-up/hold < 20 ns at {c}"
    got, prev, cur, n, k, ss = [], 0, 0, 0, 0, None
    for c in rises:
        sync = lines[1].level_at(c)
        nib = sum(lines[2 + i].level_at(c) << i for i in range(4))
        if sync:
            assert n == 0 or k == n, f"AUDSYNC high after {k} of {n} nibbles at {c}"
            if n:
                got.append((cur, n, ss))
                prev = cur
            assert nib == 0x3 or nib in NIB, f"AUDATA {nib:04b} with AUDSYNC high at {c}"
            n, k, cur, ss = NIB.get(nib, 0), 0, prev, c
        else:
            assert n and k < n, f"nibble outside a branch output at {c}"
            cur = (cur & ~(0xF << (4 * k))) | (nib << (4 * k))
            k += 1
    p = 0
    for a, nn, _ in got:
        assert nn == need(p, a), f"{a:#010x}: {nn} nibbles, the changed bits need {need(p, a)}"
        p = a
    assert [a for a, _, _ in got] == ADDRS, [hex(a) for a, _, _ in got]
    dut._log.info(f"aud: {[(hex(a), n) for a, n, _ in got]}")

    # flip AUDATA0 of the first address nibble (the cycle after the first command)
    i = rises.index(got[0][2])
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "aud:audck=p0:naudsync=p1:audata0=p2:audata1=p3:audata2=p4:audata3=p5",
                   "ann": "aud",
                   "expect": ["0x%08X" % a for a, _, _ in got],
                   "flip": {"ch": "p2", "t_ns": rises[i + 1] * CLK_NS - 100, "dur_ns": 200},
                   "speed": "느리게"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
