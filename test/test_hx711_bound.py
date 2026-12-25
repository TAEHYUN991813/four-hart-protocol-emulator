# HX711 펌웨어의 PD_SCK 타이밍을 데이터시트 한계(T4 low >= 0.2 us, T3 high <= 50 us) 양쪽에서 판정하는 경계 시험
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/hx711.pe (blind round 3, pick 7), judged by hx711_model.py.

The firmware is assembled from firmware/hx711.pe with only `.equ HALF` changed (fast_out: one
line removed). Its pulse gives PD_SCK high for HALF + 1 ticks and low for HALF - 1 ticks between
pulses (40 ns ticks, measured: 360 / 280 ns at HALF 8). Limits of the data sheet (Fig. 2 table):
T4 PD_SCK low >= 0.2 us, T3 PD_SCK high 0.2 .. 50 us.

The fast side is bounded by the firmware before the data sheet: at a byte end 7 ticks of code
run between two twaits, so HALF below 8 sets the late flag (HALF 6 measured: late flag 0x08, and
the late twait stretches the low time back to 200 ns, so HALF 5 does not go under T4 either).

- fast_in:  HALF 8, the shortest the firmware keeps without a late twait: low 280 ns, high
            360 ns; reads with 25, 26, 27 pulses are clean.
- fast_out: the twait before the rising edge removed: low only the 3 to 6 ticks of code between
            pulses (120 to 240 ns), the model reports T4.
- slow_in:  HALF 1249, high 50.00 us (= T3 max), conversion period 4 ms so 27 pulses fit in
            one period: reads with 27 and 25 pulses are clean.
- slow_out: HALF 1250, high 50.04 us: the model reports T3.

The slow tests make the first conversion come 1 ms after the firmware starts
(first_ready_us=1000): with 300 us the model has a conversion ready before the firmware first
drives PD_SCK low and restarts the conversion timing at that edge without clearing DOUT
(heldout/failures_hx711.md, entry 2), and a 2.7 ms read started then crosses it.
"""
import os
import re
import sys

import cocotb
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from test import Bench  # noqa: E402
import hx711_model as hm  # noqa: E402

FW = os.environ.get("HX711_FW", os.path.join(HERE, "..", "firmware", "hx711.pe"))
SCK, DOUT = 0, 1


def fw(half, sub=None):
    with open(FW, encoding="utf8") as f:
        text = f.read()
    text, n = re.subn(r"^\.equ HALF, \d+", f".equ HALF, {half}", text, flags=re.M)
    assert n == 1
    if sub:
        assert text.count(sub[0]) == 1, sub
        text = text.replace(*sub)
    return text


async def setup(dut, half, sub=None, **kw):
    b = Bench(dut)
    await b.start()
    d = hm.Hx711(b, SCK, DOUT, **kw)
    await load(b, fw(half, sub), 1)
    return b, d


async def read(b, g, timeout_ms):
    await b.send([0x01, g])
    r = await b.recv(4, timeout_ms=timeout_ms)
    assert r[0] == 0xA0, (g, r)
    return r[1] << 16 | r[2] << 8 | r[3]


def times(d):
    return f"high {d.min_high_ps / 1e3:.0f}..{d.max_high_ps / 1e3:.0f} ns, low >= {d.min_low_ps / 1e3:.0f} ns"


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_bound_fast_in(dut):
    """HALF 8, the shortest without a late twait: PD_SCK low 280 ns between pulses, high
    360 ns; reads with 25, 26, 27 pulses give the codes of the model and no timing error."""
    b, d = await setup(dut, 8)
    gs = [25, 26, 27, 25]
    got = [await read(b, g, 3) for g in gs]
    for i in range(3):
        assert got[i] == d.reads[i][0] and d.reads[i][3] == gs[i], (i, hex(got[i]), d.reads)
    assert d.min_low_ps >= hm.T4_MIN_PS and d.min_high_ps >= hm.T3_MIN_PS, times(d)
    assert not d.errors, d.errors
    dut._log.info(f"HX711 bound fast in: {times(d)}, reads {d.reads}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_bound_fast_out(dut):
    """The twait before each rising edge removed: PD_SCK low only for the code between
    pulses, under T4: the model reports it."""
    b, d = await setup(dut, 10, sub=("pulse:  twait\n        high SCK\n", "pulse:  high SCK\n"))
    await read(b, 25, 3)
    assert any("T4" in e for e in d.errors), (times(d), d.errors)
    dut._log.info(f"HX711 bound fast out: {times(d)}, errors {d.errors[:2]}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_hx711_bound_slow_in(dut):
    """HALF 1249: PD_SCK high 50.00 us (T3 maximum); conversion period 4 ms so 27 pulses of
    100 us fit in one period; reads with 27 and 25 pulses are clean."""
    b, d = await setup(dut, 1249, period_us=4000, first_ready_us=1000)
    gs = [27, 25, 25]
    got = [await read(b, g, 12) for g in gs]
    for i in range(2):
        assert got[i] == d.reads[i][0] and d.reads[i][3] == gs[i], (i, hex(got[i]), d.reads)
    assert d.reads[1][1:3] == hm.SEL[27], d.reads
    assert d.max_high_ps <= hm.T3_MAX_PS, times(d)
    assert not d.errors, d.errors
    dut._log.info(f"HX711 bound slow in: {times(d)}, reads {d.reads}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_hx711_bound_slow_out(dut):
    """HALF 1250: PD_SCK high 50.04 us, over T3: the model reports it."""
    b, d = await setup(dut, 1250, period_us=4000, first_ready_us=1000)
    await read(b, 25, 12)
    assert any("T3" in e for e in d.errors), (times(d), d.errors)
    dut._log.info(f"HX711 bound slow out: {times(d)}, errors {d.errors[:2]}")
