# 칩이 Dreamcast Maple 버스 호스트(명령 송신)일 때, Comstedt 의 Maple 선로 문서(동기, phase 1/2, 체크섬, 종료)로 쓴 수신 모델로 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row maple_bus (heldout/sigrok_list, batch D).

Model (Marcus Comstedt, "Maple bus wire protocol", mc.pp.se/dc/maplewire.html, and his
"Maple bus" frame page for the header; see notes/maple_bus.md): both lines idle high. Sync:
SDCKA low, then four falls of SDCKB while SDCKA stays low, SDCKA back high, SDCKB low. Bits:
a fall of SDCKA means the bit on SDCKB is valid (phase 1), a fall of SDCKB the bit on SDCKA
(phase 2), strictly alternating, MSB first; at the start of phase 1 SDCKA is high and SDCKB
low, at the start of phase 2 SDCKA low and SDCKB high. The bytes: size (words), sender,
recipient, command, size x 4 data bytes, then the XOR of all of them. End: phase 2 with a
1, two phase 1 with 0, then both lines high. The data line must be still for 200 ns on each
side of its clock fall (this test's own number; the page's value is garbled)."""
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
SA, SB = 0, 1
# get condition (9) of the controller function, then device info request (1); host AP 0x00, controller 0x20.
# Wire order: each 4-byte group goes out in reverse order of its big-endian value (maplewire.html), so the
# header word 0x09200001 (command, recipient, sender, words) is sent 01 00 20 09 and the function code
# 0x00000001 is sent 01 00 00 00.
FRAMES = [[0x01, 0x00, 0x20, 0x09, 0x01, 0x00, 0x00, 0x00], [0x00, 0x00, 0x20, 0x01]]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_maple_bus(dut):
    b = Bench(dut)
    await b.start()
    la, lb = Edges(b, SA), Edges(b, SB)
    data, a = {0: len(FRAMES)}, 0xA0
    for fr in FRAMES:
        for x in fr:
            data[a] = x
            a += 1
        data[a] = 0
        a += 1
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data=data)
    await Timer(250, unit="us")
    assert (await late(b))[0] == 0

    # merged event list: (clock, line, level)
    ev = sorted([(c, 0, v) for c, v in la.ev] + [(c, 1, v) for c, v in lb.ev])
    lv = {0: la.init, 1: lb.init}
    edges = {0: la, 1: lb}
    frames, i = [], 0
    while True:
        while i < len(ev) and not (ev[i][1] == 0 and ev[i][2] == 0 and lv[1] == 1):
            lv[ev[i][1]] = ev[i][2]
            i += 1
        if i >= len(ev):
            break
        t_sync = ev[i][0]
        lv[0] = 0
        i += 1
        falls = 0
        while not (ev[i][1] == 0 and ev[i][2] == 1):
            if ev[i][1] == 1 and ev[i][2] == 0:
                falls += 1
            lv[ev[i][1]] = ev[i][2]
            i += 1
        assert falls == 4 and lv[1] == 1, f"sync with {falls} SDCKB falls at {t_sync}"
        lv[0] = 1
        i += 1
        assert ev[i][1:] == (1, 0), "SDCKB low after the sync"
        lv[1] = 0
        i += 1
        bits, phase, t_bits = [], 1, []
        while True:
            c, ln, v = ev[i]
            if v == 0:
                clock, dline = ln, 1 - ln
                if bits and len(bits) % 8 == 0 and clock == 1 and lv[0] == 1 and phase == 1:
                    # end: phase 2 with 1, then phase 1 with 0, phase 1 with 0
                    lv[1] = 0
                    i += 1
                    c2, l2, v2 = ev[i]
                    assert (l2, v2) == (0, 0) and lv[1] == 0, "end: phase 1 with 0"
                    i += 1
                    assert ev[i][1:] == (0, 1), "end: SDCKA back high"
                    i += 1
                    assert ev[i][1:] == (0, 0) and lv[1] == 0, "end: second phase 1 with 0"
                    i += 1
                    assert ev[i][1:] == (0, 1) and ev[i + 1][1:] == (1, 1), "end: both lines high"
                    i += 2
                    lv = {0: 1, 1: 1}
                    break
                want_clock = 0 if phase == 1 else 1
                assert clock == want_clock, f"phase {phase} expected, fall of line {clock} at {c}"
                d = edges[dline]
                assert all(abs(x - c) * CLK_NS >= 200 for x, _ in d.ev), f"data line moves within 200 ns of the clock at {c}"
                bits.append(lv[dline])
                t_bits.append((c, dline))
                phase = 3 - phase
            lv[ln] = v
            i += 1
        assert len(bits) % 8 == 0, f"{len(bits)} bits"
        by = [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8)]
        frames.append((by, t_bits))
    got = [f for f, _ in frames]
    want = []
    for fr in FRAMES:
        x = 0
        for v in fr:
            x ^= v
        want.append(fr + [x])
    assert got == want, ([[hex(v) for v in f] for f in got])
    for f in got:
        assert len(f) == 4 * (f[0] + 1) + 1, f"size {f[0]} with {len(f)} bytes"
    dut._log.info(f"maple_bus: frames {[[hex(v) for v in f] for f in got]}")

    names = ["Size", "SrcAP", "DstAP", "Cmd"]
    expect = []
    for f in got:
        expect.append("Start pattern")
        for k, v in enumerate(f):
            nm = names[k] if k < 4 else ("Cksum" if k == len(f) - 1 else "Data")
            expect.append("%s: %02X" % (nm, v))
        expect.append("End pattern")
    c, dline = frames[0][1][23]     # LSB of the recipient byte 0x20 (a 0)
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as fo:
        json.dump({"pd": "maple_bus:sdcka=p0:sdckb=p1",
                   "ann": "maple_bus=start:end:size:source:dest:command:data:checksum",
                   "expect": expect,
                   "flip": {"ch": "p%d" % dline, "t_ns": c * CLK_NS - 100, "dur_ns": 200},
                   "speed": "느리게 (규격 2 Mbit/s)"}, fo, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
