#!/usr/bin/env python3
# 문서 그림 두 장(칩 블록도, barrel 시간표)을 SVG 로 만드는 스크립트
"""Write the figures of the documents as SVG files in docs/fig/.

    python3 tools/docfigs.py            # from the repository root

- docs/fig/block.svg       the blocks of src/project.v and their instance names
- docs/fig/barrel.svg      two harts on alternating clocks (src/pe_core.v), the SRAM fetch

Every name and number is taken from src/ and docs/ (the source is named next to it below).
Each SVG has its own white background, so it reads the same in a light and a dark theme.
Python 3 only, no other package.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "fig")

FONT = "Helvetica, Arial, 'DejaVu Sans', sans-serif"
MONO = "'DejaVu Sans Mono', Menlo, Consolas, monospace"
INK, MUTED, LINE, BG = "#1f2328", "#57606a", "#424a53", "#ffffff"
H0, H0F = "#0969da", "#ddf4ff"          # hart 0
H1, H1F = "#bc4c00", "#fff1e5"          # hart 1
SRAM, SRAMF = "#8250df", "#fbefff"      # IHP SRAM macros
PASS, PASSF = "#1a7f37", "#dafbe1"
FAIL, FAILF = "#cf222e", "#ffebe9"
BOXF = "#f6f8fa"


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h, self.parts = w, h, []
        self.head = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="{FONT}" font-size="13" fill="{INK}">\n'
            f"<title>{esc(title)}</title>\n"
            "<defs><marker id=\"ah\" viewBox=\"0 0 10 10\" refX=\"9\" refY=\"5\" markerWidth=\"7\" "
            f"markerHeight=\"7\" orient=\"auto-start-reverse\"><path d=\"M0,0 L10,5 L0,10 z\" fill=\"{LINE}\"/>"
            "</marker></defs>\n"
            f'<rect x="0" y="0" width="{w}" height="{h}" fill="{BG}"/>\n')

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, t, size=13, anchor="start", weight="normal", fill=INK, family=None, style=""):
        fam = f' font-family="{family}"' if family else ""
        st = f' font-style="{style}"' if style else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
                 f'font-weight="{weight}" fill="{fill}"{fam}{st}>{esc(t)}</text>')

    def rect(self, x, y, w, h, fill=BOXF, stroke=LINE, sw=1.2, rx=6, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def line(self, pts, stroke=LINE, sw=1.4, start=False, end=True, dash=None):
        d = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
        m = (' marker-start="url(#ah)"' if start else "") + (' marker-end="url(#ah)"' if end else "")
        ds = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw}"{m}{ds}/>')

    def box(self, x, y, w, h, title, sub=(), fill=BOXF, stroke=LINE, mono_sub=False):
        self.rect(x, y, w, h, fill, stroke)
        self.text(x + 10, y + 20, title, 13.5, weight="bold")
        for i, s in enumerate(sub):
            self.text(x + 10, y + 38 + 16 * i, s, 12, fill=MUTED, family=MONO if mono_sub else None)

    def write(self, name):
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.head + "\n".join(self.parts) + "\n</svg>\n")
        return path


def block():
    """Instances of src/project.v (u_prog, u_core, u_data, u_pel, u_in_fifo, u_out_fifo, u_capmem,
    u_capture, u_host) and, inside pe_core, u_hart0, u_hart1, u_rf and the
    per-hart pin registers out0/oe0, out1/oe1 combined as a wired AND (src/pe_core.v)."""
    s = Svg(1000, 610, "Chip block diagram")
    s.text(20, 30, "Chip blocks (src/project.v, top module tt_um_taehyun9999_protocol_emulator)", 16, weight="bold")

    # Pins on the left
    s.box(16, 60, 160, 118, "Host link pins", ("ui[0] SCK", "ui[1] CS_N", "ui[2] MOSI", "uo[0] MISO",
                                              "uo[1] data ready"), mono_sub=True)
    s.box(16, 470, 160, 70, "General I/O", ("ui[3:7] inputs", "uo[2:7] outputs"), mono_sub=True)

    # Host side
    s.box(208, 60, 196, 118, "Host SPI  u_host", ("PROG_W/R  DATA_W/R", "FIFO_W/R  CTRL  START1", "STATUS  CAP_*  PEL_R",
                                                "ETH_*  (pe_hostif.v)"), mono_sub=True)
    s.box(232, 200, 172, 70, "Host FIFOs", ("u_in_fifo, u_out_fifo,", "4 bytes each way"))
    s.box(232, 288, 172, 70, "Data memory  u_data", ("128 bytes, flip-flops,", "shared by both harts"))

    # Program memory and core
    s.box(440, 60, 264, 64, "Program memory  u_prog", ("512 x 16, IHP SRAM macro", ), fill=SRAMF, stroke=SRAM)
    s.text(450, 113, "RM_IHPSG13_1P_512x16_c2_bm_bist", 11, fill=SRAM, family=MONO)
    s.rect(440, 150, 264, 252, fill=BOXF)
    s.text(450, 170, "Barrel core  u_core (pe_core.v)", 13.5, weight="bold")
    s.box(452, 182, 118, 76, "hart 0", ("u_hart0: PC, Z, C,", "timer, CRC"), fill=H0F, stroke=H0)
    s.box(576, 182, 118, 76, "hart 1", ("u_hart1: PC, Z, C,", "timer, CRC"), fill=H1F, stroke=H1)
    s.text(452, 278, "u_rf: 8 registers per hart", 12, fill=MUTED)
    s.text(452, 294, "one datapath, slot <= !slot every clock", 12, fill=MUTED)
    s.rect(452, 304, 118, 30, fill=H0F, stroke=H0)
    s.text(511, 324, "out0 / oe0", 12, anchor="middle", family=MONO)
    s.rect(576, 304, 118, 30, fill=H1F, stroke=H1)
    s.text(635, 324, "out1 / oe1", 12, anchor="middle", family=MONO)
    s.rect(452, 352, 242, 38, fill="#ffffff")
    s.text(573, 367, "wired AND + pad rule", 12.5, anchor="middle", weight="bold")
    s.text(573, 383, "low if either hart drives low", 11.5, anchor="middle", fill=MUTED)
    s.line([(511, 334), (511, 352)])
    s.line([(635, 334), (635, 352)])

    # Right column
    s.box(752, 60, 228, 64, "Deep capture memory  u_capmem", ("512 x 16, second SRAM macro", ), fill=SRAMF, stroke=SRAM)
    s.box(752, 150, 228, 66, "Capture  u_capture", ("pin changes with time deltas;", "128-byte frame buffer"))
    s.box(752, 236, 228, 66, "Predictive launcher  u_pel", ("learns the period of one pin,", "fires at predicted edge + offset"))

    # Protocol pins
    s.box(440, 470, 264, 70, "Protocol pins  uio[0:7] = P0 to P7", ("outputs: pin_out, pin_oe",
                                                                    "inputs: two-flip-flop synchronizer"))

    # Connections
    s.line([(176, 119), (208, 119)], start=True)
    s.line([(404, 92), (440, 92)], start=True)
    s.line([(306, 178), (306, 200)])
    s.line([(220, 178), (220, 323), (232, 323)])
    s.line([(404, 235), (440, 235)], start=True)
    s.line([(404, 323), (440, 323)], start=True)
    s.line([(572, 124), (572, 150)])
    s.text(580, 141, "fetch", 11, fill=MUTED)
    s.line([(704, 183), (752, 183)], start=True)
    s.text(728, 176, "ld/st", 10.5, anchor="middle", fill=MUTED)
    s.line([(866, 150), (866, 124)])
    s.line([(704, 269), (752, 269)], start=True)
    s.text(728, 262, "plaunch", 10.5, anchor="middle", fill=MUTED)
    s.line([(573, 390), (573, 470)])
    s.text(581, 440, "pin_out, pin_oe", 11, fill=MUTED)
    s.line([(470, 470), (470, 402)])
    s.text(478, 440, "pins", 11, fill=MUTED)
    s.line([(704, 505), (990, 505), (990, 183), (980, 183)])
    s.line([(990, 269), (980, 269)])
    s.text(846, 498, "synchronized pins", 11, anchor="middle", fill=MUTED)
    s.line([(176, 505), (420, 505), (420, 380), (440, 380)], start=True)
    s.text(298, 498, "gpi, gpo", 11, anchor="middle", fill=MUTED)

    # Legend
    y = 572
    for i, (f, st, label) in enumerate([(H0F, H0, "hart 0"), (H1F, H1, "hart 1"), (SRAMF, SRAM, "IHP SRAM macro")]):
        x = 20 + i * 150
        s.rect(x, y - 12, 18, 14, fill=f, stroke=st, rx=3)
        s.text(x + 26, y, label, 12.5)
    s.text(480, y, "Names are instance names in src/project.v and src/pe_core.v.", 12.5, fill=MUTED)
    s.text(20, 598, "Host commands: src/pe_hostif.v and docs/architecture.md, Host SPI. Pin rules: docs/dual_role.md.",
           12.5, fill=MUTED)
    return s.write("block.svg")


def barrel():
    """src/pe_core.v: slot <= !slot every clock; a hart executes only in its own slot; the fetch
    address of a hart is its next PC while it executes, the SRAM word comes out in the other
    hart's clock and is registered for the hart's next turn (docs/architecture.md, Memory choice)."""
    s = Svg(960, 400, "Barrel schedule of the two harts")
    s.text(20, 30, "Two harts on alternating clocks (src/pe_core.v)", 16, weight="bold")
    x0, cw, n = 210, 88, 8
    rows = {"clk": 92, "slot": 136, "h0": 180, "h1": 224, "addr": 268, "word": 312}
    labels = [("clk", "clock, 50 MHz"), ("slot", "slot (whose clock)"), ("h0", "hart 0 executes"),
              ("h1", "hart 1 executes"), ("addr", "SRAM address in"), ("word", "SRAM word out")]
    for key, lab in labels:
        s.text(20, rows[key] + 5, lab, 13)

    # brackets: one clock, one tick
    s.line([(x0, 54), (x0 + cw, 54)], start=True)
    s.text(x0 + cw / 2, 48, "20 ns", 12, anchor="middle", fill=MUTED)
    s.line([(x0 + 2 * cw, 54), (x0 + 4 * cw, 54)], start=True)
    s.text(x0 + 3 * cw, 48, "one tick = 2 clocks = 40 ns", 12, anchor="middle", fill=MUTED)

    # clock wave: high in the first half of each cycle
    y_hi, y_lo = rows["clk"] - 13, rows["clk"] + 13
    pts = []
    for k in range(n):
        xa = x0 + k * cw
        pts += [(xa, y_lo), (xa, y_hi), (xa + cw / 2, y_hi), (xa + cw / 2, y_lo)]
    pts.append((x0 + n * cw, y_lo))
    s.line(pts, end=False, sw=1.6)

    h1_seq = ["waitp", "waitp", "waitp", "next"]
    for k in range(n):
        x = x0 + k * cw
        hart = k % 2
        fill, st = (H0F, H0) if hart == 0 else (H1F, H1)
        s.rect(x + 2, rows["slot"] - 14, cw - 4, 28, fill=fill, stroke=st, rx=4)
        s.text(x + cw / 2, rows["slot"] + 5, f"hart {hart}", 12.5, anchor="middle")
        if hart == 0:
            s.rect(x + 2, rows["h0"] - 14, cw - 4, 28, fill=H0F, stroke=H0, rx=4)
            s.text(x + cw / 2, rows["h0"] + 5, f"i{k // 2}", 12.5, anchor="middle", family=MONO)
        else:
            s.rect(x + 2, rows["h1"] - 14, cw - 4, 28, fill=H1F, stroke=H1, rx=4)
            s.text(x + cw / 2, rows["h1"] + 5, h1_seq[k // 2], 12.5, anchor="middle", family=MONO)
        s.rect(x + 2, rows["addr"] - 14, cw - 4, 28, fill=fill, stroke=st, rx=4)
        s.text(x + cw / 2, rows["addr"] + 5, f"next PC{hart}", 12, anchor="middle", family=MONO)
        prev = 1 - hart
        pf, ps = (H0F, H0) if prev == 0 else (H1F, H1)
        s.rect(x + 2, rows["word"] - 14, cw - 4, 28, fill=pf, stroke=ps, rx=4)
        s.text(x + cw / 2, rows["word"] + 5, f"for hart {prev}", 12, anchor="middle")

    # the path of one fetch: address in clock 0, word in clock 1, executed in clock 2
    s.line([(x0 + cw / 2 + 30, rows["addr"] + 14), (x0 + cw + 20, rows["word"] - 14)], sw=1.2)
    s.line([(x0 + 1.5 * cw + 30, rows["word"] - 14), (x0 + 2.5 * cw - 10, rows["h0"] + 14)], sw=1.2)

    s.text(20, 352, "Hart 0 runs i0, i1, i2, i3 one per tick while hart 1 waits on a pin: a hart that stalls uses only its own clocks.",
           12.5, fill=MUTED)
    s.text(20, 372, "The SRAM takes a hart's next PC while that hart executes, gives the word in the other hart's clock, and the word",
           12.5, fill=MUTED)
    s.text(20, 390, "is registered for the hart's next turn (docs/architecture.md, Timing and Memory choice).", 12.5, fill=MUTED)
    return s.write("barrel.svg")


if __name__ == "__main__":
    for f in (block, barrel):
        print(f())
