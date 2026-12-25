# 칩이 Sitronix ST7735 TFT 제어기를 4선 직렬로 부리는 호스트일 때, 데이터시트 V2.1(9.3 절, 표 8.3.1)로 쓴 수신 모델로 명령·파라미터·시간을 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row st7735 (heldout/sigrok_list, batch A).

Model: Sitronix ST7735 datasheet V2.1 (2010-02-01). 9.3: the serial interface is
initialized while CSX is high; with CSX low SDA is sampled on each rising SCL edge, MSB
first, and D/CX at the 8th rising edge (0 command, 1 parameter / RAM data); CSX may stay
low across bytes. Table 8.3.1 write minimums: TSCYCW 66 ns, TSHW 30 ns, TSLW 30 ns, TCSS
15 ns, TCSH 15 ns, TCHW 40 ns, TDCH 10 ns, TSDS 10 ns, TSDH 10 ns. Parameter counts of the
commands used are those of the datasheet's command list (chapter 10). Written from the
datasheet, not from the decoder; only the description texts in expect.json are the
decoder's wording (its META table)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

CSX, SCL, SDA, DCX = 0, 1, 2, 3
CLK_NS = 20
NPARAM = {0x01: 0, 0x11: 0, 0x3A: 1, 0x36: 1, 0x2A: 4, 0x2B: 4, 0x29: 0, 0x13: 0, 0x2C: None}
DESC = {0x01: "SWRESET: Software reset", 0x11: "SLPOUT: Sleep out & booster on",
        0x3A: "COLMOD: Interface pixel format", 0x36: "MADCTL: Memory data address control",
        0x2A: "CASET: Column address set", 0x2B: "RASET: Row address set",
        0x2C: "RAMWR: Memory write", 0x29: "DISPON: Display on", 0x13: "NORON: Partial off (normal)"}
PIX = [0xF8, 0x00, 0x07, 0xE0, 0x00, 0x1F, 0xFF, 0xFF, 0x00, 0x00, 0x84, 0x10]  # RGB565
CMDS = [(0x01, []), (0x11, []), (0x3A, [0x05]), (0x36, [0xC8]), (0x2A, [0x00, 0x02, 0x00, 0x03]),
        (0x2B, [0x00, 0x01, 0x00, 0x02]), (0x2C, PIX), (0x13, []), (0x29, [])]


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_st7735(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(4)]
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1)
    host = Host(b)
    for c, p in CMDS:
        host.out += [c, len(p)] + p
    await host.wait_sent(timeout_us=50_000)
    await Timer(50, unit="us")
    await host.stop()
    assert (await late(b))[0] == 0

    # ST7735 receive model on the recorded lines
    cs, scl, sda, dc = lines
    ev = sorted({c for e in lines for c, _ in e.ev})
    prev = [e.init for e in lines]
    nbits, acc, rises, got = 0, 0, [], []   # got: (dc, byte, first rise, 8th fall)
    last_rise = last_fall = cs_fall = cs_rise = None
    pending = None
    for c in ev:
        now = [e.level_at(c) for e in lines]
        if prev[CSX] == 0 and now[CSX] == 1:
            assert nbits == 0, f"CSX rose inside a byte at {c}"
            if last_rise is not None:
                assert (c - last_rise) * CLK_NS >= 15, "TCSH"
            cs_rise = c
        if prev[CSX] == 1 and now[CSX] == 0:
            if cs_rise is not None:
                assert (c - cs_rise) * CLK_NS >= 40, "TCHW"
            cs_fall, nbits, acc = c, 0, 0
        if now[CSX] == 0 and prev[SCL] == 0 and now[SCL] == 1:
            assert all(abs(x - c) * CLK_NS >= 10 for x, _ in sda.ev), f"TSDS/TSDH at {c}"
            if nbits == 0 and cs_fall is not None and cs_fall > (last_rise or -1):
                assert (c - cs_fall) * CLK_NS >= 15, "TCSS"
            if last_rise is not None:
                assert (c - last_rise) * CLK_NS >= 66, f"TSCYCW at {c}"
            if last_fall is not None:
                assert (c - last_fall) * CLK_NS >= 30, f"TSLW at {c}"
            if nbits == 0:
                rises = []
            rises.append(c)
            acc = (acc << 1) | now[SDA]
            nbits += 1
            last_rise = c
            if nbits == 8:
                assert all(not (c <= x < c + 1) for x, _ in dc.ev), "TDCH"
                pending = (now[DCX], acc, rises[0])
                nbits, acc = 0, 0
        if prev[SCL] == 1 and now[SCL] == 0:
            if last_rise is not None:
                assert (c - last_rise) * CLK_NS >= 30, f"TSHW at {c}"
            last_fall = c
            if pending:
                got.append(pending + (c,))
                pending = None
        prev = now
    # bytes to commands, checked against the datasheet parameter counts
    frames = []
    for d, v, _, _ in got:
        if d == 0:
            frames.append((v, []))
        else:
            assert frames, "parameter before any command"
            frames[-1][1].append(v)
    for c, p in frames:
        assert c in NPARAM, f"command {c:02X}"
        assert NPARAM[c] is None or NPARAM[c] == len(p), f"command {c:02X} with {len(p)} parameters"
    assert frames == CMDS, (frames, CMDS)
    dut._log.info(f"st7735: {len(frames)} commands, {len(got)} bytes")

    # sigrok st7735: command and data bytes as two hex digits, and the description of each
    # command but the last (the decoder writes it when the next command comes)
    anns, cur = [], None
    for d, v, ss_r, es_f in got:
        ss, es = 2 * ss_r, 2 * es_f
        anns.append((ss, es, "%02X" % v))
        if d == 0:
            if cur:
                anns.append((cur[0], cur[1], DESC[cur[2]]))
            cur = [ss, es, v]
        else:
            cur[1] = es
    anns.sort()
    i = next(k for k, g in enumerate(got) if g[0] == 0 and g[1] == 0x2C)
    pix = got[i + 1]  # the first RAMWR data byte (a flipped command byte could leave
    # the decoder's table: its META lookup raises KeyError on an unknown command)
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "st7735:cs=p0:clk=p1:mosi=p2:dc=p3", "ann": "st7735=command:data:description",
                   "expect": [t for _, _, t in anns],
                   # SDA of the first bit of the first pixel byte (F8 becomes 78)
                   "flip": {"ch": "p2", "t_ns": pix[2] * CLK_NS - 40, "dur_ns": 80},
                   "speed": "느리게(SCL 6.25 MHz, 규격 최대 약 15 MHz 의 절반 아래; 규격 시간 안)"},
                  f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
