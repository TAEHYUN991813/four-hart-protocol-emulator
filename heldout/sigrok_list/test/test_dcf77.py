# DCF77 송신 펌웨어(fw/dcf77.pe)를 PTB 의 DCF77 시각 부호 설명으로 쓴 수신 모델로 판정하고(시간축 25000 배로 줄임) sigrok 기대값을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row dcf77 (heldout/sigrok_list/PLAN_sigrok_list.md, row 47). The chip sends;
the test receives. The model is written from the PTB description of the DCF77 time code
(seconds 0 to 58, second 59 without reduction; reduction 0.1 s = 0, 0.2 s = 1; bit 0 = 0,
bit 20 = 1; minute, hour, day, weekday, month, year in BCD LSB first; even parities P1
over 21-28, P2 over 29-35, P3 over 36-58). The firmware's time base is 25000 times faster
than real time (a second is 40 us of simulation, 2000 clocks); the model scales the
clocks back to real milliseconds, and expect.json carries samplerate_scale = 25000 so that
judge_row.py writes the VCD with time units 25000 times longer for sigrok."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ROW_FW", os.path.join(HERE, "..", "heldout", "sigrok_list", "fw", "dcf77.pe"))
OUT = os.environ.get("ROW_OUT")
DCF = 0
CLK_NS = 20
SCALE = 25000
MS_PER_CLK = CLK_NS * SCALE / 1e6       # 0.5 ms of real time per clock
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def bcd(bits):
    w = (1, 2, 4, 8, 10, 20, 40, 80)
    return sum(w[i] for i, b in enumerate(bits) if b)


def even(bits):
    return sum(bits) % 2 == 0


def frames(ev):
    """59-bit frames from the line: every second starts with a rise; a rise 2 s after the
    one before starts a minute. Lengths checked to 1 ms of real time."""
    pul = []
    up = None
    for c, v in ev:
        if v == 1:
            up = c
        elif up is not None:
            pul.append((up, c))
            up = None
    out, cur, starts = [], None, []
    for i, (r, f) in enumerate(pul):
        hi = (f - r) * MS_PER_CLK
        if abs(hi - 100) <= 1:
            bit = 0
        else:
            assert abs(hi - 200) <= 1, f"reduction of {hi} ms at {r}"
            bit = 1
        if i:
            gap = (r - pul[i - 1][0]) * MS_PER_CLK
            if abs(gap - 2000) <= 1:
                if cur is not None:
                    out.append(cur)
                cur, s = [], []
                starts.append(s)
            else:
                assert abs(gap - 1000) <= 1, f"second of {gap} ms at {r}"
        if cur is not None:
            cur.append(bit)
            starts[-1].append((r, f))
    if cur is not None:
        out.append(cur)
    return out, starts


def decode(b):
    assert len(b) == 59, f"frame of {len(b)} bits"
    assert b[0] == 0 and b[20] == 1, "bit 0 must be 0, bit 20 must be 1"
    assert even(b[21:29]) and even(b[29:36]) and even(b[36:59]), "parity"
    return {"flags": b[15:20], "min": bcd(b[21:28]), "hour": bcd(b[29:35]), "day": bcd(b[36:42]),
            "dow": bcd(b[42:45]), "mon": bcd(b[45:50]), "year": bcd(b[50:58])}


def texts(t):
    """sigrok annotation texts of one whole frame, in time order."""
    yn = lambda x, a, b: a if x else b  # noqa: E731
    f = t["flags"]
    return ["Start of minute (always 0)", "Special bits: " + "0" * 14,
            "Call bit: %sset" % yn(f[0], "", "not "),
            "Summer time announcement: %sactive" % yn(f[1], "", "not "),
            "CEST: %sin effect" % yn(f[2], "", "not "), "CET: %sin effect" % yn(f[3], "", "not "),
            "Leap second announcement: %sactive" % yn(f[4], "", "not "),
            "Start of encoded time (always 1)", "Minutes: %d" % t["min"], "Minute parity: OK",
            "Hours: %d" % t["hour"], "Hour parity: OK", "Day: %d" % t["day"],
            "Day of week: %d (%s)" % (t["dow"], DAYS[t["dow"] - 1]),
            "Month: %d (%s)" % (t["mon"], MONTHS[t["mon"]]), "Year: %d" % t["year"], "Date parity: OK"]


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_dcf77(dut):
    """Saturday 2026-12-26 13:59 CET: the minute mark, the frame of 13:59, the minute mark,
    the frame of 14:00 (minute carry into the hour), each length to 1 ms."""
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        await load(b, f.read(), 3, data={0: 0x59, 1: 0x13, 2: 0x26, 3: 0x06, 4: 0x12, 5: 0x26,
                                         6: 0x08, 7: 0, 8: 0})
    line = Edges(b, DCF)
    # 2 s of lead-in and two minutes, up to just after second 58 of the second: 121 s
    await Timer(int(121_000 / MS_PER_CLK * CLK_NS), unit="ns")
    fr, starts = frames(line.ev)
    assert len(fr) >= 2, f"{len(fr)} frames"
    got = [decode(x) for x in fr[:2]]
    want = [dict(flags=[0, 0, 0, 1, 0], min=59, hour=13, day=26, dow=6, mon=12, year=26),
            dict(flags=[0, 0, 0, 1, 0], min=0, hour=14, day=26, dow=6, mon=12, year=26)]
    assert got == want, (got, want)
    dut._log.info(f"DCF77 frames: {got}")
    # frame 1, bit 21 (minute 1, a 1 of 0.2 s): its second half inverted -> a 0
    r, f = starts[0][21]
    assert fr[0][21] == 1
    flip = {"ch": "p0", "t_ns": (r + (f - r) // 2) * CLK_NS, "dur_ns": ((f - r) // 2) * CLK_NS}
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as fo:
            json.dump({"pd": "dcf77:data=p0",
                       "ann": "dcf77=start-of-minute:special-bits:call-bit:summer-time:cest:cet:leap-second:"
                              "start-of-time:minute:minute-parity:hour:hour-parity:day:day-of-week:month:year:"
                              "date-parity:warnings",
                       "expect": texts(got[0]) + texts(got[1]), "flip": flip,
                       "speed": "시간축을 줄여 (×25000): 1 초 = 40 us",
                       "samplerate_scale": SCALE}, fo, ensure_ascii=False, indent=1)
