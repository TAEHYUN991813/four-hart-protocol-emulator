# 레벨표 생성기(pegen.py)가 만든 WS2812B, NEC IR, DALI 송신 펌웨어를 각 프로토콜 정의로 쓴 독립 수신 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/pegen.md), COCOTB_TEST_MODULES=test_pegen.

Each test generates the firmware from firmware/gen/<name>.json with tools/pegen.py at
run time, so the generator itself is under test, then checks the pin with a receiver
written from the protocol definition, not from the generator:
- WS2812B: the datasheet receiver and LED chain of test_ws2812.py
- NEC IR (envelope, mark = 1): 9 ms mark, 4.5 ms space, 32 bits LSB first, each a
  562.5 us mark then a 562.5 us (0) or 1687.5 us (1) space, a final 562.5 us mark.
  Every width must be within 2 % of nominal (receivers accept about 20 %).
- DALI forward frame: idle high, Te = 416.67 us, every half bit within 10 % of Te,
  Manchester with 1 = low then high, a start bit 1, 16 bits MSB first, at least 4 Te
  high (two stop bits), and at least 22 Te from the end of the stop bits to the next
  start bit.
Each test also generates a wrong variant (bit order, slot width or symbol table) and
checks that the same model rejects it. Results are printed as 'PEGEN ...' lines.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from pegen import generate  # noqa: E402
from test import Bench  # noqa: E402
from test_ws2812 import Ws2812Line, chain  # noqa: E402

GEN = os.path.join(HERE, "..", "firmware", "gen")
PIN = 0
US = 1_000_000  # ps


def spec(name, **change):
    with open(os.path.join(GEN, name + ".json"), encoding="utf8") as f:
        s = json.load(f)
    s.update(change)
    return s


async def load(b, s):
    words, _ = assemble(generate(s))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(b.dut.clk, 40)
    return len(words)


async def frame(b, data, timeout_ms):
    await b.send([len(data)] + list(data))
    return await b.recv(1, timeout_ms)


async def late0(b):
    return ((await b.status())[3] >> 3) & 1


class Edges:
    def __init__(self, b):
        self.line = b.line(PIN)
        self.ev = [(get_sim_time("ps"), int(self.line.value))]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.ev.append((get_sim_time("ps"), int(self.line.value)))

    def runs(self):
        """(level, start, length in us) of every level run, the last one open."""
        out = []
        for (t0, lv), (t1, _) in zip(self.ev, self.ev[1:]):
            out.append((lv, t0, (t1 - t0) / US))
        t0, lv = self.ev[-1]
        out.append((lv, t0, (get_sim_time("ps") - t0) / US))
        return out


# ---------------------------------------------------------------- NEC model
NEC_U = 562.5


def nec_decode(runs, tol=0.02):
    """Frames from mark/space runs. Returns (frames, errors)."""
    def near(x, units):
        return abs(x - units * NEC_U) <= tol * units * NEC_U
    frames, errors, i = [], [], 0
    while i < len(runs):
        lv, t, w = runs[i]
        if lv != 1:
            i += 1
            continue
        if not near(w, 16):
            errors.append(f"mark {w:.1f} us at {t / US:.0f} us is not a 9 ms leader")
            i += 1
            continue
        if i + 1 >= len(runs) or not near(runs[i + 1][2], 8):
            errors.append("no 4.5 ms space after the leader")
            break
        bits, j = [], i + 2
        for _ in range(32):
            if j + 1 >= len(runs):
                errors.append("frame cut short")
                return frames, errors
            mark, space = runs[j][2], runs[j + 1][2]
            if not near(mark, 1):
                errors.append(f"bit mark {mark:.1f} us")
            if near(space, 1):
                bits.append(0)
            elif near(space, 3):
                bits.append(1)
            else:
                errors.append(f"bit space {space:.1f} us")
                bits.append(None)
            j += 2
        if j >= len(runs) or runs[j][0] != 1 or not near(runs[j][2], 1):
            errors.append("no 562.5 us end burst")
        data = [sum((bits[8 * k + n] or 0) << n for n in range(8)) for k in range(4)]
        frames.append(data)
        i = j + 1
    return frames, errors


# ---------------------------------------------------------------- DALI model
TE = 1e6 / 2400  # us


def dali_decode(runs, tol=0.10):
    """Forward frames from level runs (idle high). Returns (frames, errors)."""
    frames, errors = [], []
    halves, gaps = [], []  # half-bit levels of the frame being read
    i = 0
    while i < len(runs) and runs[i][0] == 1:
        i += 1
    while i < len(runs):
        # a frame starts with the low half of the start bit
        seq = []
        while i < len(runs):
            lv, t, w = runs[i]
            n = round(w / TE)
            if lv == 1 and n >= 4:
                break  # stop bits reached
            if n < 1 or abs(w - n * TE) > tol * TE * n:
                errors.append(f"run {w:.1f} us is not a whole number of Te")
            seq += [lv] * max(n, 1)
            i += 1
        if len(seq) % 2:
            seq.append(1)  # the high half of the last bit ran into the stop bits
        bits = []
        for k in range(0, len(seq), 2):
            a, b2 = seq[k], seq[k + 1]
            if a == b2:
                errors.append(f"no mid-bit edge in bit {k // 2}")
            bits.append(1 if (a, b2) == (0, 1) else 0)
        if not bits or bits[0] != 1:
            errors.append("start bit is not 1")
        if len(bits) != 17:
            errors.append(f"{len(bits)} bits instead of start + 16")
        value = sum(bit << (15 - n) for n, bit in enumerate(bits[1:17]))
        frames.append(value)
        if i < len(runs):
            lv, t, w = runs[i]
            gaps.append(w)
            i += 1
    return frames, errors, gaps


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_pegen_ws2812(dut):
    """Generated WS2812B firmware against the datasheet receiver; slot 10 must fail it."""
    b = Bench(dut)
    await b.start()
    words = await load(b, spec("ws2812"))
    mon = Ws2812Line(b)
    sent = [[0x12, 0x34, 0x56, 0xA5, 0x5A, 0xFF], list(range(128))]
    for data in sent:
        assert await frame(b, data, 10) == [len(data)]
    mon.stop()
    frames = mon.frames()
    assert len(frames) == 2
    for (bits, errors, _), data in zip(frames, sent):
        assert not errors, errors[:3]
        n = len(data) // 3
        assert chain(bits, n) == [tuple(data[3 * k:3 * k + 3]) for k in range(n)]
    assert await late0(b) == 0
    await load(b, spec("ws2812", slot_ticks=10))
    mon = Ws2812Line(b)
    await frame(b, [0x0F, 0xA5, 0xFF], 5)
    mon.stop()
    (bits, errors, _), = mon.frames()
    dut._log.info(f"PEGEN ws2812: {words} words, 2 frames inside the datasheet windows, late 0; "
                  f"slot 10 variant: {len(errors)} datasheet errors")
    assert errors


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pegen_nec(dut):
    """Generated NEC IR firmware: address, ~address, command, ~command decode right; the
    MSB-first variant decodes to other bytes."""
    b = Bench(dut)
    await b.start()
    words = await load(b, spec("nec_ir"))
    mon = Edges(b)
    data = [0x04, 0xFB, 0x08, 0xF7]
    assert await frame(b, data, 200) == [4]
    mon.task.cancel()
    frames, errors = nec_decode(mon.runs())
    marks = sorted({round(w, 1) for lv, _, w in mon.runs() if lv == 1})
    assert not errors, errors[:3]
    assert frames == [data], frames
    assert await late0(b) == 0
    await load(b, spec("nec_ir", order="msb"))
    mon = Edges(b)
    assert await frame(b, data, 200) == [4]
    mon.task.cancel()
    bad, _ = nec_decode(mon.runs())
    dut._log.info(f"PEGEN nec_ir: {words} words, frame {bytes(frames[0]).hex()}, marks {marks} us; "
                  f"MSB-first variant decodes as {bytes(bad[0]).hex() if bad else None}")
    assert bad and bad[0] != data


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pegen_dali(dut):
    """Generated DALI forward frames, two in a row: values, half-bit widths, stop bits and
    the 22 Te gap; the variant with 0 and 1 swapped decodes to the inverse."""
    b = Bench(dut)
    await b.start()
    words = await load(b, spec("dali_tx"))
    await ClockCycles(dut.clk, 100)
    mon = Edges(b)
    sent = [0xFE80, 0x01A5]
    for v in sent:
        assert await frame(b, [v >> 8, v & 0xFF], 100) == [2]
    mon.task.cancel()
    frames, errors, gaps = dali_decode(mon.runs())
    assert not errors, errors[:3]
    assert frames == sent, [hex(f) for f in frames]
    assert gaps and gaps[0] >= 4 * TE + 22 * TE * 0.999, gaps
    assert await late0(b) == 0
    await load(b, spec("dali_tx", zero=[0, 1], one=[1, 0]))
    mon = Edges(b)
    assert await frame(b, [0xFE, 0x80], 100) == [2]
    mon.task.cancel()
    bad, berr, _ = dali_decode(mon.runs())
    dut._log.info(f"PEGEN dali_tx: {words} words, frames {[hex(f) for f in frames]}, gap after stop "
                  f"{gaps[0] - 4 * TE:.0f} us; swapped variant: {[hex(f) for f in bad]} errors {len(berr)}")
    assert bad == [0xFE80 ^ 0xFFFF], [hex(f) for f in bad]      # the inverse, not just another value or nothing
