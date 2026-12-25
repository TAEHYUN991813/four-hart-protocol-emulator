# 칩이 공통 음극 7-세그먼트 표시기를 구동할 때, 세그먼트 배치와 MAX7219 Code B·16진 글꼴로 쓴 모델로 보이는 글자·동시 전환·유지 시간을 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row seven_segment (heldout/sigrok_list, batch A).

Model: segments a..g, dp as in a common-cathode 7-segment LED datasheet (a top, b upper
right, c lower right, d bottom, e lower left, f upper left, g middle; anode high = lit).
Font 0-9 and E: MAX7219 datasheet Table 5 (Code B); A b C d F: the usual hexadecimal font.
The test reads the eight pins, checks that each pattern change moves all pins in the same
clock and lasts at least HOLD, and reads the shown characters with its own font. Written
from those documents, not from the decoder (the decoder's table is the same shapes)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, now_clk  # noqa: E402
from test import Bench  # noqa: E402

CLK_NS = 20
HOLD = 1000  # ticks, 40 us
SEG = {  # character: lit segments
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg",
    "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "A": "abcefg", "B": "cdefg",
    "C": "adef", "D": "bcdeg", "E": "adefg", "F": "aefg", " ": ""}
PAT = {sum(1 << "abcdefg".index(s) for s in segs): ch for ch, segs in SEG.items()}
# host bytes: hex digit, 0x10 blank, 0x80 dp
TEXT = [0x0, 0x1, 0x2, 0x83, 0x4, 0x5, 0x6, 0x7, 0x10, 0x8, 0x9, 0xA, 0xB, 0x8C, 0xD, 0xE,
        0xF, 0x90, 0x7, 0x3, 0x10]


def shown(byte):
    ch = " " if byte & 0x10 else "0123456789ABCDEF"[byte & 0xF]
    return ch + ("." if byte & 0x80 else "")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_seven_segment(dut):
    b = Bench(dut)
    await b.start()
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data={0x00: HOLD >> 8, 0x01: HOLD & 0xFF})
    await ClockCycles(dut.clk, 200)
    t_from = now_clk()
    lines = [Edges(b, p) for p in range(8)]
    assert all(e.init == 0 for e in lines), "not blank after start"
    host = Host(b)
    host.out += TEXT
    await host.wait_sent(timeout_us=50_000)
    await Timer((HOLD * 40 + 20_000) * 4, unit="ns")
    await host.stop()
    assert (await late(b))[0] == 0

    # model: the patterns on the pins, in time
    changes = sorted({c for e in lines for c, _ in e.ev})
    seq = [(t_from, 0)]
    for c in changes:
        seq.append((c, sum(e.level_at(c) << i for i, e in enumerate(lines))))
    for (c0, p0), (c1, p1) in zip(seq, seq[1:]):
        assert c1 - c0 > 2, f"pins changed in two clocks {c0}, {c1}: {p0:02X} -> {p1:02X}"
    for (c0, _), (c1, _) in zip(seq[1:], seq[2:]):
        assert (c1 - c0) * CLK_NS >= HOLD * 40, f"pattern at {c0} held {(c1 - c0) * CLK_NS} ns"
    got = []
    for _, p in seq:
        assert p & 0x7F in PAT, f"pattern {p:02X} is not a character of the font"
        got.append(PAT[p & 0x7F] + ("." if p & 0x80 else ""))
    want = [" "] + [shown(x) for x in TEXT]
    # equal neighbours show as one stretch (no pin moves)
    want = [w for i, w in enumerate(want) if i == 0 or w != want[i - 1]]
    assert got == want, (got, want)
    dut._log.info(f"seven_segment: {''.join(got)!r}")

    # the decoder prints each stretch between changes; the last has no end
    out = os.environ["ROW_OUT"]
    k = got.index("3.")  # flip segment b in the middle of the '3.': not a digit
    mid = (seq[k][0] + seq[k + 1][0]) // 2 * CLK_NS
    pd = "seven_segment:" + ":".join(f"{c}=p{i}" for i, c in enumerate("abcdefg")) + ":dp=p7"
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": pd, "ann": "seven_segment", "expect": got[:-1],
                   "flip": {"ch": "p1", "t_ns": mid, "dur_ns": 1000},
                   "t_from_ns": t_from * CLK_NS, "speed": "규격"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
