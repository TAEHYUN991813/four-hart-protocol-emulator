# APA102(clock 있는 LED, apa102.pe)와 SK6812 RGBW(32 bit, ws2812.pe)를 데이터시트 모델로 판정하는 cocotb 시험: frame 구조, LED 별 값, clock 폭, setup, 펄스 폭
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/apa102.pe and for firmware/ws2812.pe driving SK6812 RGBW LEDs
(docs/led.md). Run from a private run directory with COCOTB_TEST_MODULES=test_led;
APA_FW and WS_FW select other firmware files (controls).

The models are written from the data sheets, not from the firmware:
- APA102C (APA ELECTRONIC, 2018-10-11), communication protocol: a start frame of 32 bits 0
  taken at the rising edges of CIN; each LED frame is 111, 5 bits of brightness (D4
  first), blue, green, red, MSB first; recommended working parameters: data clock 0 to
  5 MHz, clock high and low width above 30 ns, data setup above 10 ns. End frame 32 bits 1
  (secondary sources, docs/led.md). Each LED keeps the first LED frame that follows the
  start frame and passes the rest on, so LED k gets frame k.
- SK6812RGBW (OPSCO, spec. Rev. 01): T0H 0.3 us, T1H 0.6 us, T0L 0.9 us, T1L 0.6 us, all
  +-0.15 us; Trst (reset, low) 80 us or more; section 13: 32 bits per LED, R7 first, in
  the order R, G, B, W; each LED keeps the first 32 bits and passes the rest on.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

APA_FW = os.environ.get("APA_FW", os.path.join(HERE, "..", "firmware", "apa102.pe"))
WS_FW = os.environ.get("WS_FW", os.path.join(HERE, "..", "firmware", "ws2812.pe"))
CKI, SDI, DIN = 0, 1, 0
CLK_NS = 20


async def run_fw(b, fw, setting):
    with open(fw, encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0, setting])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(b.dut.clk, 40)
    return len(words)


# ============================================================== APA102

def apa_decode(ck, sd, t_from=0):
    """Bits taken at the CKI rises after clock t_from, and per bit (rise clock)."""
    rises = [c for c, v in ck.ev if v == 1 and c > t_from]
    return [sd.level_at(c - 1) for c in rises], rises


def apa_chain(bits, n):
    """Data sheet model: start frame of 32 zeros, then LED k keeps LED frame k:
    (flag, brightness, blue, green, red); and the bits after the n frames."""
    assert len(bits) >= 32 and bits[:32] == [0] * 32, f"start frame {bits[:32]}"
    leds = []
    for k in range(n):
        w = bits[32 + 32 * k:64 + 32 * k]
        v = sum(bit << (31 - j) for j, bit in enumerate(w))
        leds.append((v >> 29, (v >> 24) & 0x1F, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF))
    return leds, bits[32 + 32 * n:]


def apa_timing(ck, sd, t_from):
    """Clock high and low widths and SDI setup/hold around the rises, in clocks (min)."""
    ev = [(c, v) for c, v in ck.ev if c > t_from]
    highs = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 1 and b[1] == 0]
    lows = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 0 and b[1] == 1]
    rises = [c for c, v in ev if v == 1]
    sch = [c for c, _ in sd.ev if c > t_from]
    setup = min(r - max([s for s in sch if s <= r], default=t_from) for r in rises)
    hold = min((min([s for s in sch if s > r], default=r + 10 ** 6) - r) for r in rises[:-1])
    period = [b - a for a, b in zip(rises, rises[1:])]
    return min(highs), min(lows), setup, hold, min(period), max(period)


async def apa_frame(b, ck, sd, leds):
    """Send n LEDs (brightness, B, G, R) and wait for the chip's answer n."""
    t0 = round(get_sim_time("ps") / (CLK_NS * 1000))
    data = [len(leds)] + [x for led in leds for x in led]
    await b.send(data)
    assert await b.recv(1, timeout_ms=20) == [len(leds)]
    return t0


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_apa102_frames(dut):
    """Three LEDs, then 32 (the end frame in the data memory after the frame buffer), at
    the default 2.5 MHz: start frame, every LED frame (flag 111, brightness masked to 5
    bits, blue, green, red) against the data sheet chain, the end frame, nothing else;
    clock widths, period and SDI setup and hold in clocks; a count of 0 and of 33
    ignored."""
    b = Bench(dut)
    await b.start()
    ck, sd = Edges(b, CKI), Edges(b, SDI)
    words = await run_fw(b, APA_FW, 0)
    log = []
    cases = [[(31, 0x10, 0x20, 0x30), (0xE5, 0xFF, 0x00, 0x81), (0, 1, 2, 3)],
             [((7 * k) & 0xFF, k, 255 - k, (k * 37) & 0xFF) for k in range(32)]]
    for leds in cases:
        t0 = await apa_frame(b, ck, sd, leds)
        bits, rises = apa_decode(ck, sd, t0)
        got, rest = apa_chain(bits, len(leds))
        want = [(7, br & 0x1F, bl, g, r) for br, bl, g, r in leds]
        assert got == want, f"LEDs {got[:4]} model {want[:4]}"
        assert rest == [1] * 32, f"end frame {rest}"
        assert len(bits) == 64 + 32 * len(leds)
        tim = apa_timing(ck, sd, t0)
        log.append((len(leds), tim))
    hi, lo, su, ho, pmin, pmax = log[-1][1]
    assert hi * CLK_NS > 30 and lo * CLK_NS > 30 and su * CLK_NS > 10, log
    assert 1e3 / (pmin * CLK_NS) <= 5.0, "above the recommended 5 MHz"
    assert pmin == pmax, "clock period not constant"
    n0 = len(ck.ev)
    await b.send([0])
    await b.send([33])
    await Timer(50, unit="us")
    assert len(ck.ev) == n0, "a count of 0 or 33 sent something"
    t0 = await apa_frame(b, ck, sd, [(3, 4, 5, 6)])
    assert apa_chain(apa_decode(ck, sd, t0)[0], 1)[0] == [(7, 3, 4, 5, 6)]
    assert await late(b) == (0, 0)
    dut._log.info(f"APA102: {words} words; per frame (n, (high, low, setup, hold, period min, "
                  f"max) in clocks): {log}; clock {1e3 / (pmin * CLK_NS):.2f} MHz")


@cocotb.test(timeout_time=300, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_apa102_half_sweep(dut):
    """HALF = 4 to 12 ticks by DATA_W: 5 and up keep the late flag 0 and a constant clock;
    4 runs late (the byte step does not fit); every rate up to 5 MHz decodes right."""
    rows = []
    for half in (12, 8, 6, 5, 4):
        b = Bench(dut)
        await b.start()
        ck, sd = Edges(b, CKI), Edges(b, SDI)
        await run_fw(b, APA_FW, half)
        leds = [(9, 0xA5, 0x5A, 0xC3), (30, 0x00, 0xFF, 0x0F)]
        t0 = await apa_frame(b, ck, sd, leds)
        got, rest = apa_chain(apa_decode(ck, sd, t0)[0], 2)
        ok = got == [(7, br & 0x1F, bl, g, r) for br, bl, g, r in leds] and rest == [1] * 32
        hi, lo, su, ho, pmin, pmax = apa_timing(ck, sd, t0)
        lt = (await late(b))[0]
        rows.append((half, round(1e3 / (2 * half * 40), 2), ok, lt, pmin, pmax))
        assert ok, rows
        if half >= 5:
            assert lt == 0 and pmin == pmax == 4 * half, rows
        else:
            assert lt == 1 and pmax > pmin, rows
    dut._log.info(f"APA102 HALF sweep (ticks, MHz, decoded, late, period min/max clocks): {rows}")


# ============================================================== SK6812 RGBW (ws2812.pe)

SK = dict(T0H=(150, 450), T1H=(450, 750), T0L=(750, 1050), T1L=(450, 750), RST=80_000)


def sk_decode(edges, now_ps):
    """Frames ended by a low of Trst or more: (bits, errors, (highs, lows))."""
    rises = [t for t, v in edges if v == 1]
    falls = [t for t, v in edges if v == 0]
    frames, bits, errs, hs, ls = [], [], [], set(), set()
    for i, tr in enumerate(rises):
        tf = next((t for t in falls if t > tr), None)
        if tf is None:
            break
        tn = rises[i + 1] if i + 1 < len(rises) else now_ps
        high, low = (tf - tr) / 1000, (tn - tf) / 1000
        end = low >= SK["RST"]
        if SK["T0H"][0] <= high <= SK["T0H"][1] and high < SK["T1H"][0]:
            bit, lw = 0, SK["T0L"]
        elif SK["T1H"][0] <= high <= SK["T1H"][1]:
            bit, lw = 1, SK["T1L"]
        else:
            bit, lw = None, None
            errs.append(f"high {high:.0f} ns")
        if not end and not (lw and lw[0] <= low <= lw[1]):
            errs.append(f"low {low:.0f} ns after a {bit}")
        bits.append(bit)
        hs.add(round(high))
        if not end:
            ls.add(round(low))
        if end:
            frames.append((bits, errs, (sorted(hs), sorted(ls))))
            bits, errs, hs, ls = [], [], set(), set()
    return frames


def sk_chain(bits, n):
    """Section 13: LED k keeps bits 32k..32k+31 as R, G, B, W."""
    return [tuple(sum(bit << (7 - j) for j, bit in enumerate(bits[32 * k + 8 * c:32 * k + 8 * c + 8]))
                  for c in range(4)) for k in range(n)]


class Line:
    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.ev = [(get_sim_time("ps"), int(self.line.value))]
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.ev.append((get_sim_time("ps"), int(self.line.value)))


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_sk6812_rgbw(dut):
    """ws2812.pe unchanged, the host sending 4 bytes per LED: three SK6812 RGBW LEDs, two
    frames; every high and low inside the SK6812RGBW windows, the reset low at least
    80 us, each LED's R, G, B, W as the data sheet chain takes them."""
    b = Bench(dut)
    await b.start()
    line = Line(b, DIN)
    words = await run_fw(b, WS_FW, 0)
    frames_sent = [[0xFF, 0x00, 0x80, 0x01, 0x12, 0x34, 0x56, 0x78, 0xAA, 0x55, 0xF0, 0x0F],
                   [0x00, 0x00, 0x00, 0xFF, 0x7F, 0x80, 0x01, 0xFE, 0x10, 0x20, 0x30, 0x40]]
    for data in frames_sent:
        await b.send([len(data)] + data)
        assert await b.recv(1, timeout_ms=5) == [len(data)]
    await Timer(100, unit="us")
    fr = sk_decode(line.ev[1:], get_sim_time("ps"))   # [0]: the level before the run
    assert len(fr) == 2, len(fr)
    for (bits, errs, (hs, ls)), data in zip(fr, frames_sent):
        assert not errs, errs
        assert len(bits) == 96
        got = sk_chain(bits, 3)
        want = [tuple(data[4 * k:4 * k + 4]) for k in range(3)]
        assert got == want, (got, want)
    rst = min((t1 - t0) / 1000 for (t0, v0), (t1, v1) in zip(line.ev, line.ev[1:]) if v0 == 0 and v1 == 1
              and (t1 - t0) / 1000 > 5000)
    assert rst >= SK["RST"], rst
    dut._log.info(f"SK6812 RGBW on ws2812.pe ({words} words): highs {fr[0][2][0]} ns, lows "
                  f"{fr[0][2][1]} ns, reset low between frames {rst / 1e3:.1f} us")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sk6812_slot_sweep(dut):
    """ws2812.pe SLOT = 6 to 10 ticks: which slot widths keep every SK6812RGBW window."""
    rows = []
    for slot in (6, 7, 8, 9, 10):
        b = Bench(dut)
        await b.start()
        line = Line(b, DIN)
        await run_fw(b, WS_FW, slot)
        data = [0xA5, 0x0F, 0xF0, 0x3C]
        await b.send([4] + data)
        assert await b.recv(1, timeout_ms=5) == [4], slot      # the chip answers n at every slot width
        await Timer(100, unit="us")
        fr = sk_decode(line.ev[1:], get_sim_time("ps"))   # [0]: the level before the run
        ok = len(fr) == 1 and not fr[0][1] and sk_chain(fr[0][0], 1) == [tuple(data)]
        rows.append((slot, slot * 40, ok))
    assert [ok for _, _, ok in rows] == [False, True, True, False, False], rows
    dut._log.info(f"SK6812 RGBW slot sweep (ticks, ns, all windows met): {rows}")
