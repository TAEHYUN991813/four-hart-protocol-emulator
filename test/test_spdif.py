# S/PDIF 출력을 TI DIX4192 데이터시트의 AES3 frame, biphase-mark, preamble, parity 정의로 쓴 독립 decoder 로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/spdif.md), COCOTB_TEST_MODULES=test_spdif.

IEC 60958-3 (consumer digital audio interface) and AES3 are sold, not public. The decoder
follows the description of the same format in
- [DIX] Texas Instruments, DIX4192 datasheet, SBFS031F (February 2006, revised September
  2016), section 9.3.4: Figure 9 (frame of two subframes, block of 192 frames, Z preamble
  at frame 0, subframe slots: 0..3 preamble, 4..7 aux, 8..27 audio LSB first, 28 V,
  29 U, 30 C, 31 P), the parity rule (bits 4 to 31 carry an even number of ones), the V
  rule (0 = valid), and Figure 10 (biphase mark: a change at every slot boundary and one
  more in the middle of a 1; preambles X 11100010 / 00011101, Y 11100100 / 00011011,
  Z 11101000 / 00010111 after a preceding cell of 0 / 1).
The decoder takes only the recorded edges of P0: it finds the unit interval as the
shortest interval between edges, requires every interval to be 1, 2 or 3 of them in whole
clocks, finds the first preamble (a pattern of Figure 10 after a change) and then requires
one every 64 cells, decodes the slots and checks the coding rule at every boundary, the
parity, the X/Z-Y order and the 192-frame block. The sample memory
layout and the channel status byte order come from spdif.pe's document. Results are
printed as 'SPDIF ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("SPDIF_FW", os.path.join(HERE, "..", "firmware", "spdif.pe"))
TICK = 2

# [DIX] Figure 10, preceding state 0 and 1
PREAMBLES = {
    (1, 1, 1, 0, 0, 0, 1, 0): "X", (0, 0, 0, 1, 1, 1, 0, 1): "X",
    (1, 1, 1, 0, 0, 1, 0, 0): "Y", (0, 0, 0, 1, 1, 0, 1, 1): "Y",
    (1, 1, 1, 0, 1, 0, 0, 0): "Z", (0, 0, 0, 1, 0, 1, 1, 1): "Z",
}
BLOCK = 192

# Host interface of spdif.pe (docs/spdif.md)
CELL, NFR, VAL, FRM, BLOCKS = 0x00, 0x01, 0x02, 0x04, 0x08
SAMP, CS = 0x20, 0xA0

MUTANTS = {
    "m1_parity_without_v_c": ("        xor r5, r6        ; P\n", "        nop\n"),
    "m2_y_sent_as_x": ("sub:    ldi r0, PY", "sub:    ldi r0, PX"),
    "m3_no_block_start": ("        ldi r0, PZ\n", "        ldi r0, PX\n"),
    "m4_sample_bytes_swapped": ("        ld r3, [r6]\n        addi r6, 1\n        ld r2, [r6]\n",
                                "        ld r2, [r6]\n        addi r6, 1\n        ld r3, [r6]\n"),
    "m5_mid_change_on_0": ("        and r6, r2\n        xor r7, r6\n", "        and r6, r2\n        xor r7, r2\n        xor r7, r6\n"),
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("SPDIF_MUTANT")
    if m:
        old, new = MUTANTS[m]
        assert text.count(old) == 1, m
        text = text.replace(old, new)
    return text


def clk_now():
    return get_sim_time("ps") / CLK_PS


class Recorder:
    def __init__(self, sig):
        self.sig = sig
        self.ev = [(clk_now(), int(sig.value))]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.sig)
            v = int(self.sig.value)
            if v != self.ev[-1][1]:
                self.ev.append((clk_now(), v))


def decode(ev):
    """Edges -> (ui in clocks, list of subframes). Each subframe: dict with the preamble,
    the 28 slot values 4..31 and the clock of its first edge."""
    t = [x for x, _ in ev[1:]]
    lv = [v for _, v in ev[1:]]
    assert len(t) > 100, f"only {len(t)} edges"
    iv = [b - a for a, b in zip(t, t[1:])]
    for x in iv:
        assert abs(x - round(x)) < 1e-6, f"edge interval {x} is not whole clocks"
    iv = [round(x) for x in iv]
    ui = min(iv)
    for x in iv:
        assert x % ui == 0 and 1 <= x // ui <= 3, f"interval {x} clocks is not 1, 2 or 3 UI of {ui}"
    # cells: level lv[i] for iv[i] // ui cells
    cells, start = [], []
    for i, x in enumerate(iv):
        for k in range(x // ui):
            cells.append(lv[i])
            start.append(t[i] + k * ui)
    # the first whole preamble, then one subframe every 64 cells
    p = next(i for i in range(1, len(cells) - 8)
             if tuple(cells[i:i + 8]) in PREAMBLES and cells[i] != cells[i - 1])
    sub = []
    while p + 64 <= len(cells):
        pre = tuple(cells[p:p + 8])
        assert pre in PREAMBLES, f"no preamble 64 cells after the last one: {pre} at clock {start[p]}"
        assert cells[p] != cells[p - 1], f"no change at the preamble at clock {start[p]}"
        slots = []
        prev = cells[p + 7]
        for s in range(28):
            c1, c2 = cells[p + 8 + 2 * s], cells[p + 9 + 2 * s]
            assert c1 != prev, f"no change at the start of slot {4 + s}, clock {start[p + 8 + 2 * s]}"
            slots.append(1 if c2 != c1 else 0)
            prev = c2
        sub.append({"pre": PREAMBLES[pre], "slots": slots, "t": start[p]})
        p += 64
    return ui, sub


def check(sub, label):
    """Parity, preamble order and block; returns the frames as (subframe 1, subframe 2)."""
    for s in sub:
        assert sum(s["slots"]) % 2 == 0, f"{label}: odd parity in a {s['pre']} subframe at clock {s['t']}"
    # pair them up from the first X or Z
    i = next(k for k, s in enumerate(sub) if s["pre"] in "XZ")
    frames = []
    while i + 1 < len(sub):
        a, b = sub[i], sub[i + 1]
        assert a["pre"] in "XZ" and b["pre"] == "Y", f"{label}: preambles {a['pre']}{b['pre']} at clock {a['t']}"
        frames.append((a, b))
        i += 2
    zs = [k for k, (a, _) in enumerate(frames) if a["pre"] == "Z"]
    assert zs, f"{label}: no Z preamble in {len(frames)} frames"
    for p, q in zip(zs, zs[1:]):
        assert q - p == BLOCK, f"{label}: Z preambles {q - p} frames apart"
    return frames, zs


def sample(s):
    """16-bit sample from slots 12..27 (LSB first); slots 4..11 must be 0 here."""
    assert s["slots"][0:8] == [0] * 8, f"aux and low audio slots {s['slots'][0:8]}"
    return sum(b << k for k, b in enumerate(s["slots"][8:24]))


def vucp(s):
    return s["slots"][24:28]


async def start(b, settings, samples, cs, text=None, defines=None):
    words, labels = assemble(text or fw_text(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    mem = [0] * 0x20
    for a, v in settings.items():
        mem[a] = v
    await b.xfer([0x12, 0x00] + mem)
    await b.xfer([0x12, CS] + list(cs))
    fb = []
    for l, r in samples:
        fb += [l >> 8, l & 0xFF, r >> 8, r & 0xFF]
    fb += [0] * (128 - len(fb))
    await b.xfer([0x40, 0] + fb)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])


async def data_r(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


def check_stream(frames, samples, nfr, v, label):
    """Samples in the loop order of the memory, V as set, U 0."""
    first = [sample(a) for a, _ in frames[:nfr]]
    k0 = next((k for k in range(nfr) if [samples[(k + j) % nfr][0] for j in range(nfr)] == first), None)
    assert k0 is not None, f"{label}: channel 1 samples {first} are not the memory's in any rotation"
    for n, (a, bb) in enumerate(frames):
        want = samples[(k0 + n) % nfr]
        got = (sample(a), sample(bb))
        assert got == want, f"{label}: frame {n} samples {got}, want {want}"
        for s in (a, bb):
            assert vucp(s)[0] == v and vucp(s)[1] == 0, f"{label}: V U {vucp(s)[:2]}"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spdif_block(dut):
    """Default cell (6 ticks): two whole blocks of 192 frames. Biphase mark and preambles
    at every edge, parity, X/Z then Y, Z every 192 frames, the channel status block as
    written, the samples in order, V 0 and U 0."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(60958)
    nfr = 7
    samples = [(rnd.randrange(65536), rnd.randrange(65536)) for _ in range(nfr)]
    samples[0] = (0x0000, 0xFFFF)
    samples[1] = (0x8001, 0x7FFE)
    cs = [rnd.randrange(256) for _ in range(24)]
    cs[0] = 0x04  # consumer (bit 0 = 0), copying permitted (bit 2)
    await start(b, {NFR: nfr}, samples, cs)
    rec = Recorder(dut.p0)
    await Timer(13_000, unit="us")
    rec.task.cancel()
    mem = await data_r(b, 0x00, 0x10)
    assert mem[CELL] == 6 and mem[NFR] == nfr, mem[:3]
    ui, sub = decode(rec.ev)
    assert ui == 6 * TICK, f"UI {ui} clocks, want 12"
    frames, zs = check(sub, "block")
    assert len(zs) >= 2, f"only {len(zs)} block starts"
    for k, (a, _) in enumerate(frames[1:], 1):
        assert round(a["t"] - frames[k - 1][0]["t"]) == 128 * ui, "frame length"
    # channel status: C of frame 8k + j is bit j of byte k, in both channels
    for ch in (0, 1):
        bits = [vucp(f[ch])[2] for f in frames[zs[0]:zs[0] + BLOCK]]
        got = [sum(bits[8 * k + j] << j for j in range(8)) for k in range(24)]
        assert got == cs, f"channel {ch + 1} status {got}, want {cs}"
    check_stream(frames, samples, nfr, 0, "block")
    assert await late_flags(b) == (0, 0)
    fs = 1e12 / (128 * ui * CLK_PS)
    cocotb.log.info(f"SPDIF block: UI {ui} clocks, frame 128 UI, fs {fs:.1f} Hz "
                    f"({(fs / 32000 - 1) * 100:+.2f} % from 32 kHz), {len(frames)} frames, "
                    f"{len(zs)} block starts, channel status, samples, parity right, late flags clear")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spdif_cells(dut):
    """Other cells and the clamps of the setting; V set; one sample (NFR 1) and 32."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(3)
    for cell, used, nfr, nfr_used, val in ((8, 8, 1, 1, 1), (31, 31, 40, 32, 0), (3, 5, 32, 32, 0),
                                           (7, 7, 0, 32, 1)):
        samples = [(rnd.randrange(65536), rnd.randrange(65536)) for _ in range(nfr_used)]
        cs = [rnd.randrange(256) for _ in range(24)]
        await start(b, {CELL: cell, NFR: nfr, VAL: val}, samples, cs)
        rec = Recorder(dut.p0)
        ui_us = used * TICK * CLK_PS / 1e6
        await Timer(round(ui_us * 128 * 40 + 16 * 8 * ui_us + 100), unit="us")
        rec.task.cancel()
        mem = await data_r(b, 0x00, 0x10)
        assert (mem[CELL], mem[NFR]) == (used, nfr_used), mem[:3]
        ui, sub = decode(rec.ev)
        assert ui == used * TICK, f"cell {cell}: UI {ui}"
        # without a Z in the window, pair from the first X
        i = next(k for k, s in enumerate(sub) if s["pre"] in "XZ")
        for s in sub:
            assert sum(s["slots"]) % 2 == 0, f"cell {cell}: odd parity"
        frames = [(sub[k], sub[k + 1]) for k in range(i, len(sub) - 1, 2)]
        for a, bb in frames:
            assert a["pre"] in "XZ" and bb["pre"] == "Y"
        check_stream(frames, samples, nfr_used, val & 1, f"cell {cell}")
        assert await late_flags(b) == (0, 0)
        fs = 1e12 / (128 * ui * CLK_PS)
        cocotb.log.info(f"SPDIF cell {cell} -> {used} ticks: UI {ui} clocks, fs {fs:.1f} Hz, "
                        f"{len(frames)} frames right, V {val & 1}, NFR {nfr} -> {nfr_used}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_spdif_fastest_cell(dut):
    """The shortest cell the firmware keeps up with (CMIN lowered to 4 for the run): a cell
    is right when 210 frames, a block start among them, decode and both late flags stay
    clear. 6 and 5 must be right; 4 is reported."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(5)
    res = {}
    for cell in (6, 5, 4):
        samples = [(rnd.randrange(65536), rnd.randrange(65536)) for _ in range(32)]
        cs = [rnd.randrange(256) for _ in range(24)]
        await start(b, {CELL: cell, NFR: 32}, samples, cs, defines={"CMIN": 4})
        rec = Recorder(dut.p0)
        ui_us = cell * TICK * CLK_PS / 1e6
        await Timer(round(ui_us * 128 * 210 + 16 * 8 * ui_us + 100), unit="us")
        rec.task.cancel()
        ok = True
        why = ""
        try:
            ui, sub = decode(rec.ev)
            frames, zs = check(sub, f"cell {cell}")
            assert ui == cell * TICK
            check_stream(frames, samples, 32, 0, f"cell {cell}")
            lf = await late_flags(b)
            assert lf == (0, 0), f"late flags {lf}"
        except AssertionError as e:
            ok, why = False, str(e)[:120]
        res[cell] = ok
        fs = 1e12 / (128 * cell * TICK * CLK_PS)
        cocotb.log.info(f"SPDIF fastest: cell {cell} ticks (fs {fs:.0f} Hz): {'right' if ok else 'WRONG: ' + why}")
    assert res[6] and res[5], f"cells 6 and 5 must work: {res}"


# ---------------------------------------------------------------- spdif_frac.pe
FRAC_FW = os.path.join(HERE, "..", "firmware", "spdif_frac.pe")
CN, BN = 0x09, 0x0F


def frac_settings(fs):
    """spdif_frac.pe settings for the sample rate fs: the cell (128 fs) and the byte (16 fs)
    as N + k/M clocks (tools/tickgen_model.best_nkm). Returns them and the cell in clocks."""
    from tickgen_model import best_nkm
    mem = {}
    for base, f in ((CN, 128 * fs), (BN, 16 * fs)):
        n, k, m, _ = best_nkm(f)
        for i, v in enumerate((n, k, m)):
            mem[base + 2 * i], mem[base + 2 * i + 1] = v >> 8, v & 0xFF
    n, k, m, _ = best_nkm(128 * fs)
    return mem, n + k / m


def decode_frac(ev, u, tol=2.0):
    """decode() for a cell of u clocks that is not whole: every interval between edges must
    be 1, 2 or 3 cells within tol clocks. The edges are renumbered in cells and handed to
    decode(); the subframe times come back in clocks. Also returns the edges as
    (clock, cells since the first edge) for the timing."""
    grid = [(ev[1][0], 0)]
    for (a, _), (b, _) in zip(ev[1:], ev[2:]):
        n = round((b - a) / u)
        assert 1 <= n <= 3 and abs(b - a - n * u) <= tol, \
            f"interval {b - a:.1f} clocks is not 1, 2 or 3 cells of {u:.3f} at clock {a:.0f}"
        grid.append((b, grid[-1][1] + n))
    at = {m: t for t, m in grid}
    ui, sub = decode([(-1, ev[0][1])] + [(m, v) for (t, m), (_, v) in zip(grid, ev[1:])])
    assert ui == 1
    for s in sub:
        s["t"] = at[s["t"]]
    return sub, grid


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_spdif_frac(dut):
    """spdif_frac.pe, cells from the tick generators (docs/spdif.md, Exact rates). 32 kHz,
    cell 12 + 53/256 clocks, must decode like test_spdif_block: two block starts 192 frames
    apart, channel status, samples in order, parity, X/Z then Y, V 0, U 0, both late flags
    clear; the sample rate from a fit of every edge within 5 ppm (edges are whole clocks);
    every edge within 2 clocks peak to peak of the ideal grid
    (docs/tickgen.md, Precision). 44.1 and 48 kHz (8.86 and 8.14 clocks per cell; a byte of
    8 cells is 35.4 and 32.6 ticks, spdif.pe's 4-tick cell of 32 a byte is late) must decode
    the same way over 6 ms, one block start, with both late flags clear."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(44100)
    with open(FRAC_FW, encoding="utf8") as f:
        text = f.read()
    res = {}
    for fs, ms in ((32000, 13_000), (44100, 6_000), (48000, 6_000)):
        nfr = 7
        samples = [(rnd.randrange(65536), rnd.randrange(65536)) for _ in range(nfr)]
        cs = [rnd.randrange(256) for _ in range(24)]
        cs[0] = 0x04
        mem, u = frac_settings(fs)
        await start(b, {**mem, NFR: nfr}, samples, cs, text=text)
        rec = Recorder(dut.p0)
        await Timer(ms, unit="us")
        rec.task.cancel()
        lf = await late_flags(b)
        try:
            sub, grid = decode_frac(rec.ev, u)
            frames, zs = check(sub, f"{fs} Hz")
            check_stream(frames, samples, nfr, 0, f"{fs} Hz")
            if fs == 32000:
                assert len(zs) >= 2, f"only {len(zs)} block starts"
                for ch in (0, 1):
                    bits = [vucp(fr[ch])[2] for fr in frames[zs[0]:zs[0] + BLOCK]]
                    got = [sum(bits[8 * k + j] << j for j in range(8)) for k in range(24)]
                    assert got == cs, f"channel {ch + 1} status {got}, want {cs}"
            # least squares t = a + m u_fit over every edge
            n = len(grid)
            mm = sum(m for _, m in grid) / n
            tm = sum(t for t, _ in grid) / n
            u_fit = (sum((m - mm) * (t - tm) for t, m in grid) /
                     sum((m - mm) ** 2 for _, m in grid))
            dev = [t - m * u for t, m in grid]
            pp = max(dev) - min(dev)
            fs_fit = 1e12 / (128 * u_fit * CLK_PS)
            ppm = (fs_fit / fs - 1) * 1e6
            ok = lf == (0, 0)
            why = "" if ok else f"late flags {lf}"
            cocotb.log.info(f"SPDIF frac {fs} Hz: cell {u:.5f} clocks, {len(frames)} frames, "
                            f"{len(zs)} block starts, {n} edges; fit {fs_fit:.3f} Hz ({ppm:+.2f} ppm), "
                            f"edges {min(dev) - dev[0]:+.1f}..{max(dev) - dev[0]:+.1f} clocks from the "
                            f"first one's line ({pp:.0f} clocks = {pp * CLK_PS / 1000:.0f} ns peak to peak, "
                            f"{pp / u:.3f} UI); late flags {lf}")
            assert abs(ppm) < 5, f"{fs} Hz: {ppm:+.2f} ppm"
            assert pp <= 2, f"{fs} Hz: edges {pp} clocks peak to peak"
        except AssertionError as e:
            ok, why = False, f"{str(e)[:160]}; late flags {lf}"
        res[fs] = ok
        cocotb.log.info(f"SPDIF frac {fs} Hz: {'right' if ok else 'WRONG: ' + why}")
    assert all(res.values()), f"every rate must be right: {res}"
