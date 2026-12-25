# HX711 읽기 펌웨어를 Avia 데이터시트로 쓴 장치 모형(hx711_model.py)으로 판정하는 cocotb 시험: 24 bit 읽기, 펄스 수로 고르는 입력·gain, DOUT 대기, 60 us 전원 차단, T1~T4
# SPDX-License-Identifier: Apache-2.0
"""Tests of the HX711 host of the hx711 firmware (blind round 3, pick 7): the chip reads the
ADC, the test is the HX711. Run from a private run directory with COCOTB_TEST_MODULES=
test_hx711; HX711_FW selects another firmware file (controls).

The judge is hx711_model.py, written from the Avia Semiconductor HX711 data sheet (sections
cited there), not from the firmware. Device time is shortened: one conversion period is
300 us (docs/flexibility.md 4).

Pins: P0 = PD_SCK (the chip drives it; low when idle), P1 = DOUT (the test drives it).

Host contract (bytes through the host FIFO of Bench.send and Bench.recv):

  READ   01 G   G = 25, 26 or 27. Wait until DOUT is low, then give exactly G pulses on
                PD_SCK (Table 3: the input and gain of the next conversion), reading the 24
                data bits MSB first. Answer A0 D2 D1 D0, the 24-bit code as read (2's
                complement, D2 the most significant byte). G outside 25..27: answer E1, no
                pulse.
  SLEEP  02     PD_SCK high and kept high (power down, Fig. 3); answer A0 once it has been
                high for more than 60 us.
  WAKE   03     PD_SCK low (the device resets, input A gain 128); answer A0.
  other first byte: answer E0.

Rules judged in every test (Fig. 2 table): first rising edge at least T1 = 0.1 us after DOUT
falls; PD_SCK high 0.2 .. 50 us and low at least 0.2 us between pulses of a read; no pulse
while DOUT is high; 25..27 pulses in each conversion period. The model changes DOUT T2 = 0.1
us after each rising edge, so a host that samples earlier reads the previous bit.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, load, now_clk  # noqa: E402
from test import Bench  # noqa: E402
import hx711_model as hm  # noqa: E402

FW = os.environ.get("HX711_FW", os.path.join(HERE, "..", "firmware", "hx711.pe"))
SCK, DOUT = 0, 1
OK, E_CMD, E_ARG = 0xA0, 0xE0, 0xE1


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def setup(dut, **kw):
    b = Bench(dut)
    await b.start()
    d = hm.Hx711(b, SCK, DOUT, **kw)
    await load(b, fw(), 1)
    return b, d


async def read(b, g, timeout_ms=3):
    await b.send([0x01, g])
    r = await b.recv(4, timeout_ms=timeout_ms)
    assert r[0] == OK, (g, r)
    return r[1] << 16 | r[2] << 8 | r[3]


def clean(d):
    assert not d.errors, d.errors


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_read(dut):
    """Four reads with 25 pulses return the codes of four successive conversions of input A,
    gain 128, including a negative value and both saturation codes (800000h, 7FFFFFh); each
    read uses exactly 25 pulses."""
    vals = [0x123456, -0x0ABCDE, 9_000_000, -9_000_000]
    b, d = await setup(dut, value=lambda n, ch, g: vals[n % 4])
    got = [await read(b, 25) for _ in range(4)]
    assert got == [hm.code(v) for v in vals], [hex(x) for x in got]
    assert [(ch, g, k) for _, ch, g, k in d.reads[:3]] == [("A", 128, 25)] * 3, d.reads
    clean(d)
    dut._log.info(f"HX711 reads {[hex(x) for x in got]}, PD_SCK high {d.min_high_ps / 1e3:.0f}..{d.max_high_ps / 1e3:.0f} ns, low >= {d.min_low_ps / 1e3:.0f} ns")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_gain_select(dut):
    """Table 3: the pulse count of one read selects the input and gain of the next
    conversion. Reads with 26, 27, 25, 26 pulses: the conversion after the 26 comes from
    B/32, after the 27 from A/64, after the 25 from A/128."""
    b, d = await setup(dut)
    gs = [26, 27, 25, 26, 25]
    got = [await read(b, g) for g in gs]
    sels = [(ch, g) for _, ch, g, _ in d.reads]
    exp = [hm.DEFAULT] + [hm.SEL[g] for g in gs[:-1]]
    assert sels[:4] == exp[:4], (sels, exp)
    for i in range(4):
        assert got[i] == d.reads[i][0], (i, hex(got[i]), d.reads[i])
    assert [k for _, _, _, k in d.reads[:4]] == gs[:4]
    clean(d)
    dut._log.info(f"HX711 gain select: {sels}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_wait_ready(dut):
    """DOUT stays high for 2 ms after reset: the host sends no pulse before DOUT falls, and
    its first rising edge comes at least T1 = 0.1 us after the fall; a READ sent while a
    read is not possible still answers once data is ready."""
    b, d = await setup(dut, first_ready_us=2000)
    e = Edges(b, SCK)
    await b.send([0x01, 25])
    r = await b.recv(4, timeout_ms=5)
    assert r[0] == OK
    rises = [c for c, v in e.ev if v == 1]
    assert rises, "no PD_SCK pulse"
    t_first_us = rises[0] * 0.02
    assert t_first_us * 1e6 >= d.t_ready + hm.T1_PS, (t_first_us, d.t_ready)
    assert (r[1] << 16 | r[2] << 8 | r[3]) == hm.code(hm.default_value(0, "A", 128))
    clean(d)
    dut._log.info(f"HX711 first pulse {t_first_us * 1e6 - d.t_ready:.0f} ps after DOUT fell")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_power_down(dut):
    """Fig. 3: after a read with 26 pulses (next: B/32), SLEEP holds PD_SCK high and answers
    A0 only after more than 60 us; WAKE returns it low and the device resets, so the next
    read comes from A/128, not B/32."""
    b, d = await setup(dut)
    await read(b, 26)
    e = Edges(b, SCK)
    await b.send([0x02])
    assert await b.recv(1, timeout_ms=2) == [OK]
    t_ans = now_clk()
    rises = [c for c, v in e.ev if v == 1]
    assert int(b.line(SCK).value) == 1 and rises, "PD_SCK not high after SLEEP"
    high_us = (t_ans - rises[-1]) * 0.02
    assert high_us > 60, f"A0 after {high_us:.1f} us of PD_SCK high"
    await Timer(100, unit="us")
    assert not d.powered and int(b.line(SCK).value) == 1
    await b.send([0x03])
    assert await b.recv(1, timeout_ms=2) == [OK]
    assert int(b.line(SCK).value) == 0 and d.power_downs == 1
    n_before = len(d.reads)
    v = await read(b, 25)
    # the model records a read when its conversion period closes (the next DOUT fall)
    t_end = get_sim_time("us") + 2 * d.period_ps / 1e6
    while len(d.reads) <= n_before and get_sim_time("us") < t_end:
        await Timer(10, unit="us")
    assert len(d.reads) > n_before, "no read recorded after WAKE"
    assert d.reads[n_before][1:3] == hm.DEFAULT, d.reads[n_before:]
    assert v == d.reads[n_before][0]
    clean(d)
    dut._log.info(f"HX711 power down: A0 after {high_us:.1f} us high, read after reset {d.reads[n_before][1:3]}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_hx711_errors(dut):
    """READ with 24 or 28 pulses and READ with 0 answer E1 and give no pulse; an unknown
    command answers E0; a good read follows."""
    b, d = await setup(dut)
    e = Edges(b, SCK)
    for g in (24, 28, 0):
        await b.send([0x01, g])
        assert await b.recv(1, timeout_ms=2) == [E_ARG], g
    await b.send([0x7F])
    assert await b.recv(1, timeout_ms=2) == [E_CMD]
    assert not [c for c, v in e.ev if v == 1], "PD_SCK pulsed for a refused READ"
    v = await read(b, 25)
    await read(b, 25)
    assert d.reads[0][3] == 25 and v == d.reads[0][0], (hex(v), d.reads)
    clean(d)
