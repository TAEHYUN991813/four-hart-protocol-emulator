# DSI 제어기 펌웨어(fw/dsi.pe)의 선로를 비트 시간 1666.7 us 의 시작 비트 + 8 비트 Manchester 프레임 모델로 판정하고 expect.json 을 쓰는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The DSI specification (Tridonic) was not at hand. The model takes the frame from the
sigrok dsi decoder's source (bit 1666.7 us = 1/600 s in two halves, idle low, start bit low
then high, 8 bits MSB first, 1 = high then low, 0 = low then high, then low), which is the
only description used; the notes say so. The firmware is judged on its own grid: every edge
on the half-bit grid of 1/1200 s (within 2 clocks), every bit with its middle transition,
2 bit times low before and after the frame."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ["ROW_FW"]
DSI = 0
HB = 50_000_000 / 1200          # clocks per half bit: 41666.67
LEVEL = 0xA7


def frame(level):
    """Bits of one frame: the start bit (0, low then high), then the level MSB first."""
    return [0] + [(level >> (7 - i)) & 1 for i in range(8)]


def decode(ev, level_at, t_mid, n):
    """n bits from the start bit's middle edge at t_mid; bit = first-half level."""
    out = []
    for k in range(n):
        s = t_mid - HB + 2 * k * HB
        a, z = level_at(round(s + HB / 2)), level_at(round(s + 3 * HB / 2))
        assert a != z, f"bit {k}: no transition in the middle"
        out.append(a)
    return out


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_dsi_forward(dut):
    """Level 0xA7: 2 bit times low, start bit, 8 bits MSB first, 2 bit times low; every edge on
    the 1/1200 s half-bit grid; late flag 0. Judged every 2 ms while it runs."""
    b = Bench(dut)
    await b.start()
    line = Edges(b, DSI)
    await load(b, open(FW, encoding="utf8").read(), 1)
    host = Host(b)
    host.out += [LEVEL]
    await host.wait_sent(timeout_us=5_000)
    await host.stop()
    want = frame(LEVEL)

    def mid(ev):
        rises = [c for c, v in ev if v == 1]
        return rises[0] if rises else None

    t, total = 0, (2 + 9 + 2) * 2 * HB * 20 + 2_000_000
    while t < total:
        await Timer(2_000_000, unit="ns")
        t += 2_000_000
        m = mid(line.ev)
        if m is None:
            continue
        done = max(0, min(9, int((line.ev[-1][0] - m + HB) // (2 * HB))))
        got = decode(line.ev, line.level_at, m, done)
        assert got == want[:done], (got, want[:done])
    ev = line.ev
    m = mid(ev)
    assert ev[0][1] == 0, "the line is not driven low first"
    assert m - ev[0][0] >= 4 * HB - 2, "less than 2 bit times low before the start bit"
    for c, _ in ev[1:]:
        h = (c - m) / HB
        assert abs(h - round(h)) * HB <= 2, f"edge at {c}: {h:.4f} half bits from the start bit's middle"
    got = decode(ev, line.level_at, m, 9)
    assert got == want, (got, want)
    assert ev[-1][1] == 0 and line.level_at(round(m + 18 * HB)) == 0
    assert (await late(b))[0] == 0
    expect = ["Startbit: 0", "Data: %02X" % LEVEL, "Level: %d%%" % int(LEVEL / 2.55)]
    k = 3                       # data bit 3 (start bit = 0)
    flip = {"ch": "p0", "t_ns": round((m - HB + 2 * (k + 1) * HB) * 20), "dur_ns": round(2 * HB * 20)}
    out = os.environ.get("ROW_OUT")
    if out:
        json.dump({"pd": "dsi:dsi=p0", "ann": "dsi=raw:level", "expect": expect, "flip": flip,
                   "pad_clocks": round(8 * HB), "speed": "디코더의 비트 시간(1666.7 us) 그대로"},
                  open(os.path.join(out, "expect.json"), "w"), ensure_ascii=False, indent=1)
    dut._log.info(f"dsi: level {LEVEL:02X}, bits {got}, expect {expect}")
