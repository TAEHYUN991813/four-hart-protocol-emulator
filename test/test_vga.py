# VESA DMT 640x480 60 Hz 항목으로 쓴 모니터 모델로 vga.pe 의 동기 폭, 주기, 극성, 줄 수, 컬러바와 프레임 버퍼 화면을 클록 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/vga.pe. Run from a private run directory (docs/vga.md),
COCOTB_TEST_MODULES=test_vga; VGA_MUTANT=<name> runs a control from MUTANTS.

The monitor model is written from VESA "Computer Display Monitor Timing (DMT)",
Version 1.0, Rev. 13, February 8, 2013, not from the firmware:
- Section 4, page 21, "640 x 480 at 60 Hz": pixel clock 25.175 MHz +-0.5 %; horizontal
  total 800 px = addressable 640, right border 8, front porch 8, sync 96, back porch 40,
  left border 8 (Hor Sync Start 656 px, Hor Blank Time 144 px); vertical total 525
  lines = addressable 480, bottom border 8, front porch 2, sync 2, back porch 25, top
  border 8 (Ver Sync Start 490 lines); Hor and Ver Sync Polarity NEGATIVE.
- Section 3.3, page 14 (negative H and V syncs): the order within a line and within a
  frame is sync, back porch, top/left border, addressable video, bottom/right border,
  front porch; a negative sync is low during the sync time.
- Section 3.5, page 16, "Vertical Retrace Interval": the VSYNC edges coincide with HSYNC
  leading edges.
A monitor locks its pixel clock to the line: one pixel is the measured line period / 800.
Lines are counted from the HSYNC leading edge in which VSYNC starts (line 0 of the frame):
sync 2 + back porch 25 + top border 8 = line 35 holds addressable line 0, and in every line
the addressable pixel x starts 96 + 40 + 8 = 144 px after the HSYNC leading edge. The
monitor samples the colour in the middle of every addressable pixel and also checks every
colour edge: it must lie within EDGE_TOL_PX of the cell boundary it belongs to, which is
exactly the condition for every pixel centre to show the right colour. Outside the
addressable area the colour must stay 0 (the firmware draws the borders black).
Tolerances that DMT does not give are the test's own: line period within the DMT pixel
clock tolerance (+-0.5 %); HSYNC width within one pixel (the chip's 40 ns tick is
1.007 px, so a width can only be a whole number of ticks); VSYNC edges within one pixel
of an HSYNC leading edge.
Only the firmware's host interface is taken from docs/vga.md: pins (P0 HSYNC, P1 VSYNC,
colour 00RRGGBB on uo[7:2]), data memory MODE 0x00, FRAMES 0x01, the bar order, and the
frame buffer layout (16 rows of 30 lines, 8 cells of 80 px, byte 0x20 + 8 * row + cell).
Lines start with 'VGA'.
"""
import bisect
import os
import random
import sys
from collections import Counter

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("VGA_FW", os.path.join(HERE, "..", "firmware", "vga.pe"))
HS, VS = 0, 1

# VESA DMT v1.0 r13, page 21, 640 x 480 at 60 Hz
PIXEL_HZ, PIXEL_TOL = 25.175e6, 0.005
H_ADDR, H_RB, H_FP, H_SYNC, H_BP, H_LB = 640, 8, 8, 96, 40, 8
V_ADDR, V_BB, V_FP, V_SYNC, V_BP, V_TB = 480, 8, 2, 2, 25, 8
H_TOTAL = H_ADDR + H_RB + H_FP + H_SYNC + H_BP + H_LB          # 800
V_TOTAL = V_ADDR + V_BB + V_FP + V_SYNC + V_BP + V_TB          # 525
H_START = H_SYNC + H_BP + H_LB                                 # 144 px after HSYNC lead
V_START = V_SYNC + V_BP + V_TB                                 # line 35 = addressable 0
LINE_CLK = H_TOTAL / PIXEL_HZ * 1e12 / CLK_PS                   # 1588.88 clocks
SYNC_TOL_PX, VS_TOL_PX, EDGE_TOL_PX = 1.0, 1.0, 0.5

# Firmware host interface (docs/vga.md)
MODE, FRAMES, BARS = 0x00, 0x01, 0x08
BAR_COLOURS = [0x3F, 0x3C, 0x0F, 0x0C, 0x33, 0x30, 0x03, 0x00]  # W Y C G M R B K
CELL_PX, ROW_LINES = 80, 30
ANY = object()

# Controls: each one is a text change of the firmware, picked with VGA_MUTANT=name.
MUTANTS = {
    "v1_hsync_one_tick_short": (".equ HSD, 93 ", ".equ HSD, 92 "),
    "v2_vsync_positive": ("frame:  ldi r4, 0             ; VSYNC low\n        ldi r5, 1\n"
                          "        ldi r3, VSL\n        call lines\n"
                          "        ldi r4, 2             ; VSYNC high\n        ldi r5, 3\n",
                          "frame:  ldi r4, 2\n        ldi r5, 3\n"
                          "        ldi r3, VSL\n        call lines\n"
                          "        ldi r4, 0\n        ldi r5, 1\n"),
    "v3_one_line_missing": (".equ VFP, 10 ", ".equ VFP, 9 "),
    "v4_cyan_bar_wrong": ("ldi r0, 0x0F          ; cyan", "ldi r0, 0x0E          ; cyan"),
    "v5_bar2_one_tick_wide": (".equ T2, 76", ".equ T2, 77"),
    "v6_row_step_7": ("p_fb:   ldi r7, FB\n        ldi r5, 8\n", "p_fb:   ldi r7, FB\n        ldi r5, 7\n"),
    "v7_picture_one_line_early": (".equ VBPS, 32 ", ".equ VBPS, 31 "),
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("VGA_MUTANT")
    if m:
        old, new = MUTANTS[m]
        assert text.count(old) == 1, m
        text = text.replace(old, new)
        cocotb.log.info(f"VGA mutant {m}")
    return text


def clock_now():
    """Simulation time in clocks; pins change just after a rising edge, at whole clocks."""
    return round(get_sim_time("ps") / CLK_PS)


async def start(b, mode, harts=3, fb=None):
    words, labels = assemble(fw_text())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, labels["hart1"]])
    await b.xfer([0x12, MODE, mode, 0])          # MODE, FRAMES = 0
    if fb is not None:
        await eth_write(b, fb)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return len(words)


async def eth_write(b, fb):
    """Frame buffer bytes 0..127 (load/store 0x20..0x9F) with FRAME_W: byte 2k is the high
    byte of word k."""
    await b.xfer([0x40, 0] + list(fb))


async def read_data(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late_flags(b):
    st = await b.status()
    return (st[3] >> 3) & 1, (st[3] >> 7) & 1


# ---------------------------------------------------------------- monitor model
class Monitor:
    """Records every change of HSYNC, VSYNC and the colour pins as (clock, level) and
    judges whole frames against the DMT entry."""

    def __init__(self, b):
        self.b = b
        dut = b.dut
        t = clock_now()
        self.hs = [(t, b.level(HS))]
        self.vs = [(t, b.level(VS))]
        self.col = [(t, (int(dut.uo_out.value) >> 2) & 0x3F)]
        self.tasks = [cocotb.start_soon(self._pin(b.line(HS), self.hs)),
                      cocotb.start_soon(self._pin(b.line(VS), self.vs)),
                      cocotb.start_soon(self._colour())]

    @staticmethod
    def _add(hist, v):
        """uo_out is put together from several signals, so the simulator can show one
        change of the colour bits as several steps in the same clock (delta cycles).
        Changes within one clock are merged; one that ends where it began is dropped."""
        t = clock_now()
        if len(hist) > 1 and hist[-1][0] == t:
            hist.pop()
        if v != hist[-1][1]:
            hist.append((t, v))

    async def _pin(self, line, hist):
        while True:
            await Edge(line)
            self._add(hist, int(line.value))

    async def _colour(self):
        uo = self.b.dut.uo_out
        while True:
            await Edge(uo)
            self._add(self.col, (int(uo.value) >> 2) & 0x3F)

    def stop(self):
        for t in self.tasks:
            t.cancel()

    @staticmethod
    def edges_to(hist, level):
        return [t for t, v in hist[1:] if v == level]

    def vs_leads(self):
        return self.edges_to(self.vs, 0)

    async def wait_frames(self, n, timeout_ms=60):
        """Wait until n whole frames (n + 1 VSYNC leading edges) are recorded."""
        deadline = get_sim_time("us") + timeout_ms * 1000
        while len(self.vs_leads()) < n + 1:
            assert get_sim_time("us") < deadline, f"VSYNC leading edges: {self.vs_leads()}"
            await Timer(50, unit="us")
        await ClockCycles(self.b.dut.clk, 4)

    def colour_at(self, t):
        i = bisect.bisect_right(self._ct, t) - 1
        return self.col[i][1]

    def check_frame(self, k, expect, stats):
        """Judge frame k (VSYNC leading edge k to k + 1). expect(n) gives the 8 cell
        colours of addressable line n, None for a black line or ANY to skip its picture
        (sync still judged). Returns a list of errors and adds the measurements to stats."""
        errs = []
        self._ct = [t for t, _ in self.col]
        hs_lead, hs_trail = self.edges_to(self.hs, 0), self.edges_to(self.hs, 1)
        vs_lead, vs_trail = self.vs_leads(), self.edges_to(self.vs, 1)
        v0, v1 = vs_lead[k], vs_lead[k + 1]
        stats["frame_clk"][v1 - v0] += 1

        def nearest(lst, t):
            i = bisect.bisect_left(lst, t)
            cand = [x for x in lst[max(i - 1, 0):i + 1]]
            return min(cand, key=lambda x: abs(x - t)) if cand else None

        a = bisect.bisect_left(hs_lead, nearest(hs_lead, v0))
        z = bisect.bisect_left(hs_lead, nearest(hs_lead, v1))
        line_px = LINE_CLK / H_TOTAL
        for v, what in ((v0, "VSYNC lead"), (v1, "next VSYNC lead")):
            d = v - nearest(hs_lead, v)
            stats["vs_lead_vs_hs_clk"][d] += 1
            if abs(d) > VS_TOL_PX * line_px:
                errs.append(f"{what} at {v} is {d} clocks from an HSYNC leading edge")
        nlines = z - a
        stats["lines"][nlines] += 1
        if nlines != V_TOTAL:
            errs.append(f"{nlines} lines, DMT {V_TOTAL}")
        vt = [t for t in vs_trail if v0 < t < v1]
        if len(vt) != 1:
            errs.append(f"{len(vt)} VSYNC trailing edges")
        else:
            stats["vs_width_clk"][vt[0] - v0] += 1
            d = vt[0] - hs_lead[a + V_SYNC]
            if abs(d) > VS_TOL_PX * line_px:
                errs.append(f"VSYNC trailing edge {vt[0]} is {d} clocks from the leading edge of line {V_SYNC}")
            low = (vt[0] - v0) / ((v1 - v0) / max(nlines, 1))
            if abs(low - V_SYNC) > 0.01:
                errs.append(f"VSYNC low for {low:.3f} lines, DMT {V_SYNC} (negative polarity)")
        for j in range(nlines):
            L, N = hs_lead[a + j], hs_lead[a + j + 1]
            per = N - L
            stats["period_clk"][per] += 1
            if abs(per / LINE_CLK - 1) > PIXEL_TOL:
                errs.append(f"line {j}: period {per} clocks, DMT {LINE_CLK:.2f} +-0.5 %")
            px = per / H_TOTAL
            i = bisect.bisect_right(hs_trail, L)
            if i == len(hs_trail) or hs_trail[i] >= N:
                errs.append(f"line {j}: no HSYNC trailing edge")
                continue
            stats["hsync_clk"][hs_trail[i] - L] += 1
            w = (hs_trail[i] - L) / px
            if abs(w - H_SYNC) > SYNC_TOL_PX:
                errs.append(f"line {j}: HSYNC low {hs_trail[i] - L} clocks = {w:.2f} px, DMT {H_SYNC} px")
            i0, i1 = bisect.bisect_left(self._ct, L), bisect.bisect_left(self._ct, N)
            edges = self.col[i0:i1]
            if self.colour_at(L) != 0:
                errs.append(f"line {j}: colour {self.colour_at(L):#x} at the HSYNC leading edge")
            n = j - V_START
            cells = expect(n) if 0 <= n < V_ADDR else None
            if cells is ANY:
                continue
            if cells is None:
                if edges:
                    errs.append(f"line {j} (blank): colour edges {edges[:3]}")
                continue
            stats["picture_lines"] += 1
            # every pixel centre
            bad = 0
            for x in range(H_ADDR):
                if self.colour_at(L + (H_START + x + 0.5) * px) != cells[x // CELL_PX]:
                    bad += 1
            stats["pixels"] += H_ADDR
            stats["bad_pixels"] += bad
            if bad:
                errs.append(f"line {j} (addressable {n}): {bad} pixels wrong")
            # every edge at a cell boundary, the new colour that of the next cell
            want = []
            for c in range(9):
                left = cells[c - 1] if c > 0 else 0
                right = cells[c] if c < 8 else 0
                if left != right:
                    want.append((c, right))
            if len(edges) != len(want):
                errs.append(f"line {j}: {len(edges)} colour edges, expected {len(want)}: "
                            f"{[(t - L, v) for t, v in edges]}")
                continue
            for (t, v), (c, right) in zip(edges, want):
                pos = (t - L) / px - H_START
                err = pos - c * CELL_PX
                stats["edge_clk"][c][t - L] += 1
                stats["edge_err_px"] = max(stats["edge_err_px"], abs(err))
                if abs(err) >= EDGE_TOL_PX or v != right:
                    errs.append(f"line {j}: edge {c} at {t - L} clocks = {err:+.3f} px from "
                                f"{H_START + c * CELL_PX} px, colour {v:#x} (expected {right:#x})")
        return errs


def new_stats():
    return {"frame_clk": Counter(), "vs_lead_vs_hs_clk": Counter(), "lines": Counter(),
            "vs_width_clk": Counter(), "period_clk": Counter(), "hsync_clk": Counter(),
            "edge_clk": [Counter() for _ in range(9)], "edge_err_px": 0.0,
            "picture_lines": 0, "pixels": 0, "bad_pixels": 0}


def report(name, s):
    log = cocotb.log.info
    log(f"VGA {name}: frames (clocks) {dict(s['frame_clk'])}, lines {dict(s['lines'])}, "
        f"line period (clocks) {dict(s['period_clk'])}, HSYNC low {dict(s['hsync_clk'])}, "
        f"VSYNC low {dict(s['vs_width_clk'])}, VSYNC lead - HSYNC lead {dict(s['vs_lead_vs_hs_clk'])}")
    log(f"VGA {name}: picture lines {s['picture_lines']}, pixels {s['pixels']}, wrong "
        f"{s['bad_pixels']}, edge positions from HSYNC lead (clocks) "
        f"{[dict(c) for c in s['edge_clk']]}, largest edge error {s['edge_err_px']:.3f} px")
    for per in s["period_clk"]:
        us = per * CLK_PS / 1e6
        log(f"VGA {name}: line {per} clocks = {us:.3f} us = {1e6 / us:.1f} Hz "
            f"({(1e6 / us) / (PIXEL_HZ / H_TOTAL) * 1e6 - 1e6:+.0f} ppm from DMT)")
    for fr in s["frame_clk"]:
        ms = fr * CLK_PS / 1e9
        log(f"VGA {name}: frame {fr} clocks = {ms:.4f} ms = {1e3 / ms:.4f} Hz "
            f"(DMT {PIXEL_HZ / H_TOTAL / V_TOTAL:.4f} Hz)")


def judge(mon, frames, expect, name, stats=None):
    s = stats if stats is not None else new_stats()
    errs = []
    for k in frames:
        e = mon.check_frame(k, expect, s)
        errs += [f"frame {k}: {x}" for x in e]
    report(name, s)
    for e in errs[:12]:
        cocotb.log.error(f"VGA {e}")
    assert not errs, f"{len(errs)} errors, first: {errs[0]}"
    return s


def bars(n):
    return BAR_COLOURS


def fb_picture(fb):
    return lambda n: [fb[(n // ROW_LINES) * 8 + c] & 0x3F for c in range(8)]


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_vga_bars(dut):
    """Mode 0 (colour bars): sync timing, line count and picture over two whole frames."""
    b = Bench(dut)
    await b.start()
    mon = Monitor(b)
    words = await start(b, 0)
    cocotb.log.info(f"VGA firmware {words} words")
    s = new_stats()
    for k in range(2):                            # judged as each frame ends
        await mon.wait_frames(k + 1)
        judge(mon, [k], bars, f"bars frame {k}", s)
    assert s["picture_lines"] == 2 * V_ADDR
    mon.stop()
    assert await late_flags(b) == (0, 0), "late flag"
    got = await read_data(b, BARS, 8)
    assert got == BAR_COLOURS, got
    frames = (await read_data(b, FRAMES, 1))[0]
    cocotb.log.info(f"VGA bars: FRAMES {frames}, late flags clear, bar table {got}")
    assert frames >= 2


@cocotb.test(timeout_time=160, timeout_unit="ms")
@no_late_at_end
async def test_vga_framebuffer(dut):
    """Mode 1: a random frame buffer (bits 7..6 set at random too, they must not show),
    then a second one written with FRAME_W while the picture runs, from addressable line
    200 of frame 1 on: frame 1 shows the old rows above the write and the new rows below
    it (lines drawn during the write are not judged), frame 2 the new buffer."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(1918)
    fb1 = [rnd.randrange(256) for _ in range(128)]
    fb2 = [rnd.randrange(256) for _ in range(128)]
    mon = Monitor(b)
    await start(b, 1, fb=fb1)
    await mon.wait_frames(1)
    judge(mon, [0], fb_picture(fb1), "fb first")
    v1 = mon.vs_leads()[1]
    while clock_now() < v1 + (V_START + 200) * LINE_CLK:
        await Timer(20, unit="us")
    t0 = clock_now()
    await eth_write(b, fb2)                       # live, during frame 1
    t1 = clock_now()
    await mon.wait_frames(3)
    hs = mon.edges_to(mon.hs, 0)
    a = bisect.bisect_left(hs, v1)

    def mixed(n):
        lead, nxt = hs[a + V_START + n], hs[a + V_START + n + 1]
        return fb_picture(fb1)(n) if nxt <= t0 else fb_picture(fb2)(n) if lead >= t1 else ANY

    old = sum(1 for n in range(V_ADDR) if hs[a + V_START + n + 1] <= t0)
    new = sum(1 for n in range(V_ADDR) if hs[a + V_START + n] >= t1)
    cocotb.log.info(f"VGA fb: second frame buffer written in clocks {t0}..{t1}, frame 1 began at "
                    f"{v1}: lines 0..{old - 1} judged old, {V_ADDR - new}..479 new, "
                    f"{V_ADDR - old - new} not judged")
    assert old >= 190 and new >= 250 and V_ADDR - old - new <= 15
    judge(mon, [1], mixed, "fb frame written while drawn")
    judge(mon, [2], fb_picture(fb2), "fb second")
    mon.stop()
    assert await late_flags(b) == (0, 0), "late flag"
    frames = (await read_data(b, FRAMES, 1))[0]
    cocotb.log.info(f"VGA fb: FRAMES {frames}")
    assert frames >= 3


@cocotb.test(timeout_time=160, timeout_unit="ms")
@no_late_at_end
async def test_vga_hart1_joins_late(dut):
    """Hart 0 alone (CTRL 1): valid sync and a black screen. Hart 1 started in the middle
    of a frame (MODE 0xA5: frame buffer) must leave that frame black and draw the next."""
    b = Bench(dut)
    await b.start()
    rnd = random.Random(640)
    fb = [rnd.randrange(64) for _ in range(128)]
    mon = Monitor(b)
    await start(b, 0xA5, harts=1, fb=fb)
    await mon.wait_frames(1)
    s = judge(mon, [0], lambda n: None, "sync only")
    assert s["picture_lines"] == 0
    # into frame 1: line 300 of it
    v = mon.vs_leads()[1]
    while clock_now() < v + 300 * LINE_CLK:
        await Timer(100, unit="us")
    await b.xfer([0x01, 3])
    cocotb.log.info(f"VGA join: hart 1 started at clock {clock_now()}, frame 1 began at {v}")
    await mon.wait_frames(3)
    judge(mon, [1], lambda n: None, "join frame stays black")
    judge(mon, [2], fb_picture(fb), "join next frame")
    mon.stop()
    assert await late_flags(b) == (0, 0), "late flag"
