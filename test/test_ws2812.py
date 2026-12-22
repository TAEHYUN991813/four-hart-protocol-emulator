# WS2812B LED 체인 펌웨어(ws2812.pe)를 데이터시트 시간 표로 쓴 독립 수신 모델과 LED 체인 모델로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/ws2812.md), COCOTB_TEST_MODULES=test_ws2812.

The line model is written from the WS2812B-V5 datasheet (Worldsemi), not from the
firmware: a 0 code is high 220 to 380 ns then low 580 ns to 1 us, a 1 code is high
580 ns to 1 us then low 580 ns to 1 us, and a low of more than 280 us (RES) ends the
frame. Each LED keeps the first 24 bits it sees (G7..G0, R7..R0, B7..B0, high bit first)
and passes the rest on, so LED k shows bits 24k to 24k+23 of the frame. Only the host
interface (n, then n bytes; the chip answers n) is taken from the firmware's document.
Results are printed as 'WS2812 ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("WS2812_FW", os.path.join(HERE, "..", "firmware", "ws2812.pe"))
DIN = 0
NS = 1000  # ps per ns

# WS2812B-V5 datasheet, data transfer time (ns); RES in ns as well
T0H = (220, 380)
T1H = (580, 1000)
T0L = (580, 1000)
T1L = (580, 1000)
RES = 280_000


class Ws2812Line:
    """Records every edge of DIN; frames() decodes them as a WS2812B input would."""

    def __init__(self, b):
        self.line = b.line(DIN)
        self.edges = [(get_sim_time("ps"), int(self.line.value))]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.edges.append((get_sim_time("ps"), int(self.line.value)))

    def stop(self):
        self.task.cancel()

    def frames(self):
        """Frames that ended with RES: list of (bits, errors, widths)."""
        now = get_sim_time("ps")
        rises = [t for t, lv in self.edges if lv == 1]
        falls = [t for t, lv in self.edges if lv == 0]
        frames, bits, errors, widths = [], [], [], []
        for i, tr in enumerate(rises):
            tf = next((t for t in falls if t > tr), None)
            if tf is None:
                break
            tn = rises[i + 1] if i + 1 < len(rises) else None
            high = (tf - tr) / NS
            low = ((tn if tn is not None else now) - tf) / NS
            if tn is None and low <= RES:
                break  # the latch has not ended yet
            last = low > RES
            if T0H[0] <= high <= T0H[1]:
                bit, lw = 0, T0L
            elif T1H[0] <= high <= T1H[1]:
                bit, lw = 1, T1L
            else:
                bit, lw = None, None
                errors.append(f"high {high:.0f} ns at {tr / 1e6:.3f} us")
            if not last and not (lw and lw[0] <= low <= lw[1]):
                errors.append(f"low {low:.0f} ns after bit {len(bits)} at {tf / 1e6:.3f} us")
            bits.append(bit)
            widths.append((high, None if last else low))
            if last:
                frames.append((bits, errors, widths))
                bits, errors, widths = [], [], []
        return frames


def chain(bits, n_leds):
    """LED colours after one frame: LED k keeps bits 24k..24k+23 as (G, R, B)."""
    leds = []
    for k in range(n_leds):
        word = bits[24 * k:24 * k + 24]
        if len(word) < 24:
            leds.append(None)
            continue
        v = [sum(bit << (7 - j) for j, bit in enumerate(word[8 * c:8 * c + 8])) for c in range(3)]
        leds.append(tuple(v))
    return leds


async def start_fw(b, slot=0):
    with open(FW, encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0, slot])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(b.dut.clk, 40)


async def late0(b):
    return ((await b.status())[3] >> 3) & 1


async def send_frame(b, data, timeout_ms=5):
    await b.send([len(data)] + list(data))
    return await b.recv(1, timeout_ms)


@cocotb.test()
@no_late_at_end
async def test_ws2812_frames(dut):
    """Four LEDs, three frames, every pulse inside the datasheet windows."""
    b = Bench(dut)
    await b.start()
    await start_fw(b)
    assert b.level(DIN) == 0, "DIN must idle low"
    mon = Ws2812Line(b)
    rng = random.Random(2812)
    sent = []
    for colours in ([(0x00, 0xFF, 0x00), (0xFF, 0x00, 0x00), (0x00, 0x00, 0xFF), (0xFF, 0xFF, 0xFF)],
                    [(0, 0, 0)] * 4,
                    [tuple(rng.randrange(256) for _ in range(3)) for _ in range(4)]):
        data = [c for led in colours for c in led]
        ack = await send_frame(b, data)
        assert ack == [len(data)], ack
        sent.append(colours)
    mon.stop()
    frames = mon.frames()
    assert len(frames) == 3, f"{len(frames)} frames"
    for (bits, errors, widths), colours in zip(frames, sent):
        highs = sorted({round(h) for h, _ in widths})
        lows = sorted({round(lw) for _, lw in widths if lw is not None})
        dut._log.info(f"WS2812 frame {len(bits)} bits, high {highs} ns, low {lows} ns, "
                      f"errors {len(errors)}")
        assert not errors, errors[:5]
        assert len(bits) == 96
        assert chain(bits, 4) == colours, (chain(bits, 4), colours)
    assert await late0(b) == 0


@cocotb.test()
@no_late_at_end
async def test_ws2812_full_buffer(dut):
    """128 bytes: 42 LEDs plus 2 bytes that run off the end of the chain."""
    b = Bench(dut)
    await b.start()
    await start_fw(b)
    mon = Ws2812Line(b)
    rng = random.Random(42)
    data = [rng.randrange(256) for _ in range(128)]
    ack = await send_frame(b, data, timeout_ms=10)
    assert ack == [128]
    mon.stop()
    (bits, errors, widths), = mon.frames()
    assert not errors, errors[:5]
    assert len(bits) == 128 * 8
    want = [tuple(data[3 * k:3 * k + 3]) for k in range(42)]
    assert chain(bits, 42) == want
    rest = bits[42 * 24:]
    assert sum(bit << (15 - j) for j, bit in enumerate(rest)) == (data[126] << 8) | data[127]
    assert await late0(b) == 0
    dut._log.info("WS2812 128 bytes: 42 LEDs right, 16 bits passed on, late 0")


@cocotb.test()
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_ws2812_slot_sweep(dut):
    """SLOT 5 to 10: where the byte step keeps up (late flag) and which widths meet the
    datasheet. Only 8 ticks (320 ns) meets all four windows at the 40 ns tick."""
    b = Bench(dut)
    await b.start()
    rows = {}
    for slot in range(5, 11):
        await start_fw(b, slot)
        mon = Ws2812Line(b)
        data = [0x0F, 0xA5, 0xFF]
        ack = await send_frame(b, data)
        assert ack == [len(data)], (slot, ack)             # the chip answers n at every slot width
        mon.stop()
        (bits, errors, widths), = mon.frames()
        late = await late0(b)
        exact = all(abs(h - round(h / (slot * 40)) * slot * 40) < 1 for h, _ in widths)
        rows[slot] = (late, len(errors) == 0, bits == [(v >> (7 - j)) & 1 for v in data for j in range(8)])
        dut._log.info(f"WS2812 SLOT={slot} ({slot * 40} ns) late={late} datasheet_ok={not errors} "
                      f"bits_ok={rows[slot][2]} exact_slots={exact} ack={ack}")
    assert rows[8] == (0, True, True)
    for slot, (late, ok, _) in rows.items():
        if slot != 8:
            assert not ok, f"SLOT {slot} unexpectedly inside the datasheet windows"
    assert all(rows[s][0] == 0 for s in range(6, 11)), rows
