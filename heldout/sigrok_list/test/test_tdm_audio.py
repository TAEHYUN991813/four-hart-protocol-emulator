# 칩이 TDM 오디오 송신기일 때, TI PCM3168A 데이터시트의 24 비트 I2S 모드 TDM 형식과 slave 시간 조건으로 쓴 코덱(수신) 모델로 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row tdm_audio (heldout/sigrok_list, batch D).

Model (the codec's DAC input, TI PCM3168A datasheet SBAS452A, Figure 52 24-bit TDM format
in I2S mode, and 8.10 timing requirements in slave mode): DIN and LRCK are sampled on
rising BCK; the BCK at which LRCK is first sampled high marks the frame start, and the MSB
of Ch 1 is sampled on the next rising BCK (one-BCK delay of the I2S mode); eight slots of
32 BCKs follow, each with a 24-bit word MSB first (the codec ignores the 8 bits after it;
this transmitter sends 0 there and the test requires it). Timing: BCK high and low
>= 15 ns (BCKDA), LRCK/DIN set-up and hold to rising BCK >= 10 ns, LRCK high at least one
BCK cycle; this test adds a constant BCK period inside the burst."""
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

BCLK, FS, DATA = 0, 1, 2
CLK_NS = 20
SLOTS, BITS = 8, 32
FRAMES = [[0x123456, 0xABCDEF, 0x800001, 0x7FFFFE, 0x000000, 0xFFFFFF, 0x0A0B0C, 0x5A5A5A],
          [0x0F0F0F, 0xF00F00, 0xC3A55A, 0x010203, 0x7F8001, 0xDEADBE, 0x246813, 0xFEDCBA]]


def stable(e, c, ns):
    return all(abs(x - c) * CLK_NS >= ns for x, _ in e.ev)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_tdm_audio(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(3)]
    data, a = {}, 0xA0
    for fr in FRAMES:
        for s in fr:
            data[a], data[a + 1], data[a + 2] = s >> 16, (s >> 8) & 0xFF, s & 0xFF
            a += 3
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1, data=data)
    await Timer(400, unit="us")
    assert (await late(b))[0] == 0

    clk, fs, dat = lines
    rises = [c for c, v in clk.ev if v == 1]
    falls = [c for c, v in clk.ev if v == 0]
    assert len(rises) == 1 + 2 * SLOTS * BITS, f"{len(rises)} rising BCLK edges"
    per = {r2 - r1 for r1, r2 in zip(rises, rises[1:])}
    assert len(per) == 1, f"BCLK period not constant: {per}"
    for c, v in clk.ev[1:]:
        i = [x for x, _ in clk.ev].index(c)
        assert (c - clk.ev[i - 1][0]) * CLK_NS >= 15, f"BCK pulse < 15 ns at {c}"
    samples = []
    for r in rises:
        assert stable(dat, r, 10) and stable(fs, r, 10), f"DATA/FSYNC set-up or hold < 10 ns at {r}"
        samples.append((fs.level_at(r), dat.level_at(r), r))
    # receiver: frame starts where FSYNC is first sampled high, slot 1 MSB on the next edge
    got, i, slot_bits = [], 0, []
    prev_fs = 0
    frames = []
    cur = None
    for k, (f_, d_, r) in enumerate(samples):
        if cur is not None:
            cur.append((d_, r))
        if f_ and not prev_fs:
            if cur is not None:
                frames.append(cur[:-0 or None])
            cur = []
        prev_fs = f_
    frames.append(cur)
    words = []
    for fr in frames:
        assert len(fr) >= SLOTS * BITS, f"frame of {len(fr)} bits"
        w = []
        for s in range(SLOTS):
            bits = fr[s * BITS:(s + 1) * BITS]
            v = int("".join(str(x) for x, _ in bits), 2)
            assert v & 0xFF == 0, f"bits after the 24-bit word not 0: {v:#010x}"
            w.append((v >> 8, bits[0][1], bits[-1][1]))
        words.append(w)
    assert [[x for x, _, _ in w] for w in words] == FRAMES, ([[hex(x) for x, _, _ in w] for w in words])
    dut._log.info(f"tdm_audio: frames {[[hex(x) for x, _, _ in w] for w in words]}, BCLK period {per.pop() * CLK_NS} ns")

    expect = []
    for w in words:
        for s, (x, _, _) in enumerate(w):
            expect.append("Channel %d: %08x" % (s + 1, x << 8))
    # LRCK high at least one BCK cycle (it is exactly one here)
    for a_, z_ in fs.pulses(1):
        assert (z_ - a_) * CLK_NS >= 640, f"LRCK pulse {(z_ - a_) * CLK_NS} ns"
    msb = words[0][0][1]     # first rising edge of slot 1, frame 1 (MSB of 0x123456 = 0)
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "tdm_audio:clock=p0:frame=p1:data=p2:bps=32:edge=rising",
                   "ann": "tdm_audio",
                   "expect": expect,
                   "flip": {"ch": "p2", "t_ns": msb * CLK_NS - 100, "dur_ns": 200},
                   "speed": "느리게"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
