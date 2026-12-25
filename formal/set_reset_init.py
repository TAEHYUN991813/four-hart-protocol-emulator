# RTLIL 의 비동기 리셋 FF 마다 리셋값을 초기값(init)으로 적어 넣어, 증명이 리셋 직후 상태에서 출발하게 하는 도구
#
# Usage: python3 set_reset_init.py IN.il OUT.il
# For every $adff / $adffe / $_DFF_?N0_ / $_DFF_?P1_ ... cell, the bits it drives get an
# init attribute equal to the reset value. The miter still holds rst_n low for the first
# steps, so this changes nothing after step 0; it only makes the step-0 state the reset
# state in both designs, so that a register stored inverted in the netlist (reset-to-1 in
# the RTL, built from a reset-to-0 flip-flop and inverters) is already the complement of
# its RTL twin at step 0. ABC's signal correspondence checks its base case from step 0.
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
lines = open(src).read().split("\n")

width = {}        # (module, wire) -> width
init = {}         # (module, wire) -> {bit: '0'/'1'}
mod = None


def parse_sig(text, m):
    """Return the bits of an RTLIL SigSpec, LSB first, as (wire, bit) or const chars."""
    text = text.strip()
    if text.startswith("{"):
        parts = re.findall(r"\\\S+(?: \[\d+(?::\d+)?\])?|\d+'[01xz]+", text[1:-1])
        bits = []
        for p in reversed(parts):            # concatenation is MSB first
            bits += parse_sig(p, m)
        return bits
    c = re.fullmatch(r"(\d+)'([01xz]+)", text)
    if c:
        return list(reversed(c.group(2)))
    w = re.fullmatch(r"(\\\S+)(?: \[(\d+)(?::(\d+))?\])?", text)
    name = w.group(1)
    if w.group(2) is None:
        return [(name, i) for i in range(width[(m, name)])]
    hi = int(w.group(2))
    lo = int(w.group(3)) if w.group(3) is not None else hi
    return [(name, i) for i in range(lo, hi + 1)]


# Pass 1: wire widths.
for ln in lines:
    s = ln.strip()
    if s.startswith("module "):
        mod = s.split()[1]
    m = re.match(r"wire (?:width (\d+) )?(?:(?:input|output|inout) \d+ |offset \d+ |upto |signed )*(\\\S+)$", s)
    if m:
        width[(mod, m.group(2))] = int(m.group(1) or 1)

# Pass 2: reset values of async-reset flip-flops.
cell = None
for ln in lines:
    s = ln.strip()
    if s.startswith("module "):
        mod = s.split()[1]
    if s.startswith("cell "):
        cell = {"type": s.split()[1], "param": {}, "conn": {}}
    elif s == "end" and cell is not None:
        t = cell["type"]
        val = None
        if t in ("$adff", "$adffe"):
            v = cell["param"]["\\ARST_VALUE"]
            c = re.fullmatch(r"(\d+)'([01]+)", v)
            val = list(reversed(c.group(2))) if c else None
        elif re.fullmatch(r"\$_DFFE?_[PN][PN][01][PN]?_", t):
            val = [t.split("_")[2][2]]
        if val is not None and "\\Q" in cell["conn"]:
            for b, v in zip(parse_sig(cell["conn"]["\\Q"], mod), val):
                if isinstance(b, tuple):
                    init.setdefault((mod, b[0]), {})[b[1]] = v
        cell = None
    elif cell is not None and s.startswith("parameter "):
        _, k, v = s.split(" ", 2)
        cell["param"][k] = v
    elif cell is not None and s.startswith("connect "):
        _, k, v = s.split(" ", 2)
        cell["conn"][k] = v

# Pass 3: write init attributes in front of the wire declarations.
out = []
n = 0
for ln in lines:
    s = ln.strip()
    if s.startswith("module "):
        mod = s.split()[1]
    m = re.match(r"wire (?:width (\d+) )?(?:(?:input|output|inout) \d+ |offset \d+ |upto |signed )*(\\\S+)$", s)
    if m and (mod, m.group(2)) in init:
        w = width[(mod, m.group(2))]
        bits = init[(mod, m.group(2))]
        val = "".join(bits.get(i, "x") for i in reversed(range(w)))
        if out and out[-1].strip().startswith("attribute \\init "):
            out.pop()
        out.append(ln[: len(ln) - len(ln.lstrip())] + f"attribute \\init {w}'{val}")
        n += 1
    out.append(ln)
open(dst, "w").write("\n".join(out))
print(f"set_reset_init: init attribute on {n} wires of {src}")
