# OpenSTA 가 쓴 SDF 를 Icarus 13 의 $sdf_annotate 가 끝까지 읽는 형태로 옮기는 변환기(SRAM 이름, 헤더 삼중값, 매크로 비트 단위 IOPATH)
"""Usage: python3 sdf_for_icarus.py <in.sdf> <out.sdf>

Three changes, each needed because Icarus Verilog 13.0 stops or crashes otherwise; all
other lines are copied unchanged, and the counts are printed.

1. Escaped instance names (the SRAM macros and the tie cells next to them, and on an RTL
   with src/pe_dly.v the 1,348 delay line cells under u_dly): every escaped dot becomes __
   and every escaped bracket _, so u_prog\\.u_sram* becomes u_prog__u_sram*,
   u_shm\\.u_sram\\.u_sram* becomes u_shm__u_sram__u_sram* and
   u_dly\\.g_pin\\[0\\]\\.u_in\\.u_byp\\.dlyb becomes u_dly__g_pin_0___u_in__u_byp__dlyb.
   Icarus aborts in $sdf_annotate ("NULL handle passed to vpi_scan") on an INTERCONNECT to
   an escaped name. The netlist copy gets the same rename (run_sdf_gl.sh).
2. Header triples with an empty typical value, (VOLTAGE 1.080::1.080) and (TEMPERATURE
   125.000::125.000), get the typical value filled in ("Chosen value not defined").
3. Every SRAM macro cell (RM_IHPSG13_1P_*, five on branch int5b): Icarus rejects a
   bit-select port in IOPATH ("Invalid/malformed IOPATH" at A_DOUT[0]) and then drops
   the rest of the file. The 16 per-bit entries IOPATH A_CLK A_DOUT[k] of a macro become
   one entry IOPATH A_CLK A_DOUT with, for rise and for fall, the largest of the 16 bits
   in each of min, typ and max (the bits differ by at most 0.05 ns). The macros'
   TIMINGCHECK blocks are left out; Icarus does not evaluate timing checks of any cell.

One addition, for the SRAM self test: the macro models (macro/<cell>/<cell>.v) have two
module paths to A_DOUT, (posedge A_CLK *> A_DOUT) and (posedge A_BIST_CLK *> A_DOUT), both
1.0 ns until annotated, and the liberty and so the flow's SDF time A_DOUT from A_CLK only.
Since the collars (F5t-d66 on) A_BIST_CLK is a leaf of the same SRAM clock tree, and
Icarus takes the delay of the path whose input changed last, so a macro whose BIST clock
edge arrives after its A_CLK edge gave its read data 1.0 ns after the clock instead of the
SDF delay. Every macro whose model has the A_BIST_CLK path therefore gets IOPATH
A_BIST_CLK A_DOUT with the A_CLK values: the output then follows the later of the two
edges, a few ps later than A_CLK alone, never earlier. The conversion fails if a macro has
no A_CLK -> A_DOUT entry, if a macro's model is missing, or if the count of A_BIST_CLK
entries added differs from the count of macros whose model has that path.
"""
import os
import re
import sys

MACRO = "RM_IHPSG13_1P_"  # prefix of the SRAM macro cell types
MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "macro")
BIST_PATH = re.compile(r"\(\s*posedge\s+A_BIST_CLK\s*\*>\s*\(\s*A_DOUT\b")
TRIPLE = r"\(([-\d.]+):([-\d.]+):([-\d.]+)\)"


def bist_path(ctype):
    """True when the simulation model of the macro cell type has a module path from
    A_BIST_CLK to A_DOUT (macro/<cell>/<cell>.v, the file test/Makefile compiles)."""
    path = os.path.join(MODELS, ctype, ctype + ".v")
    assert os.path.exists(path), f"no simulation model {path} for the macro cell {ctype}"
    with open(path) as f:
        return bool(BIST_PATH.search(f.read()))


def merge_macro(cell):
    """One macro CELL block with its per-bit A_DOUT IOPATHs merged into one entry, and the
    same delays on A_BIST_CLK -> A_DOUT when the model has that path."""
    ctype = re.search(r'\(CELLTYPE "([^"]+)"\)', cell).group(1)
    bits = re.findall(r"\(IOPATH A_CLK A_DOUT\[(\d+)\] " + TRIPLE + " " + TRIPLE + r"\)", cell)
    assert len(bits) == 16, f"expected 16 A_DOUT bits, found {len(bits)}"
    rise = [max(float(b[k]) for b in bits) for k in (1, 2, 3)]
    fall = [max(float(b[k]) for b in bits) for k in (4, 5, 6)]
    others = [ln for ln in re.findall(r"\(IOPATH [^\n]*", cell) if "A_DOUT[" not in ln]
    assert not any(ln.startswith("(IOPATH A_BIST_CLK A_DOUT") for ln in others), "SDF already times A_BIST_CLK"
    inst = re.search(r"\(INSTANCE [^)]*\)", cell).group(0)
    bist = bist_path(ctype)
    new = (
        '(CELL\n  (CELLTYPE "%s")\n  %s\n  (DELAY\n   (ABSOLUTE\n'
        "    (IOPATH A_CLK A_DOUT (%.3f:%.3f:%.3f) (%.3f:%.3f:%.3f))\n" % ((ctype, inst) + tuple(rise) + tuple(fall))
        + ("    (IOPATH A_BIST_CLK A_DOUT (%.3f:%.3f:%.3f) (%.3f:%.3f:%.3f))\n" % (tuple(rise) + tuple(fall))
           if bist else "")
        + "".join("    %s\n" % ln for ln in others)
        + "   )\n  )\n )"
    )
    n_tc = len(re.findall(r"\((SETUP|HOLD|SETUPHOLD|WIDTH|RECOVERY|REMOVAL)\b", cell))
    return new, bist, "%s %s rise %.3f fall %.3f typ ns%s, %d other IOPATHs kept, %d timing checks left out" % (
        ctype, inst[10:-1], rise[1], fall[1], ", the same on A_BIST_CLK" if bist else "", len(others), n_tc)


def main(src, dst):
    text = open(src).read()
    n_esc = text.count("\\.")
    text = text.replace("\\.", "__")
    n_brk = text.count("\\[") + text.count("\\]")
    text = text.replace("\\[", "_").replace("\\]", "_")

    n_head = 0
    for key in ("VOLTAGE", "TEMPERATURE"):
        m = re.search(r"\(%s ([-\d.]+)::([-\d.]+)\)" % key, text[:2000])
        if m:
            text = text.replace(m.group(0), "(%s %s:%s:%s)" % (key, m.group(1), m.group(1), m.group(2)), 1)
            n_head += 1

    out, pos, notes, n_bist, n_bist_model = [], 0, [], 0, 0
    for m in re.finditer(r'\(CELLTYPE "%s[^"]*"\)' % MACRO, text):
        start = text.rindex("(CELL", 0, m.start())
        end = text.index("\n (CELL", m.start())  # next cell
        new, bist, note = merge_macro(text[start:end])
        n_bist += new.count("(IOPATH A_BIST_CLK A_DOUT")
        n_bist_model += bist
        out += [text[pos:start], new]
        pos = end
        notes.append(note)
    out.append(text[pos:])
    assert notes, "no SRAM macro cell found"
    assert n_bist == n_bist_model, f"A_BIST_CLK -> A_DOUT entries {n_bist}, macros whose model has the path {n_bist_model}"
    open(dst, "w").write("".join(out))
    print(f"escaped dots renamed: {n_esc}; escaped brackets: {n_brk}; header triples filled: {n_head}; "
          f"{len(notes)} macros, 16 bit IOPATHs -> 1 each; A_BIST_CLK -> A_DOUT added with the A_CLK "
          f"delays: {n_bist} (models with that path: {n_bist_model}):")
    for note in notes:
        print("  " + note)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
