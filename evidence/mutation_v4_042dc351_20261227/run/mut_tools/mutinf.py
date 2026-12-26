#!/usr/bin/env python3
# 원본 설계에 변이마다 감염 감시를 넣어, 시험 케이스마다 그 변이가 원본과 다른 값을 만들 수 있었는지 기록하는 계측기
"""Weak mutation: in which test cases can a mutant change anything at all?

A mutant can fail a test case only if its edit changes some value during that case
("infection"). If the mutated code never computes anything different from the original,
the mutant's simulation is the original's, event for event (the tests are
deterministic), so it passes that case, whatever the case reads, internal signals
included. One run of each case on the original design, instrumented with a monitor per
mutant, gives the cases in which each mutant is infected; only those need a shadow or a
real run.

Monitors, all in an instrumented copy of src/ (the design's own logic is unchanged):
- Procedural code (inside an always block): the innermost statement containing the edit
  is wrapped as `begin <mark> <statement> end`, and the mark fires when the statement
  runs. A statement that never runs cannot act differently. This over-approximates
  infection (running is not computing a different value), which is the safe side.
- Continuous assignments to a plain name (`assign x = e;`, `wire [..] x = e;`): a twin
  wire with the same declared range and signedness carries the mutated expression, and
  the mark fires when x and the twin differ (`!==`), at any change of either and at the
  first clock edge. The twin gets exactly the value the mutant would assign to x.
- Port connection expressions: two wires of the port's width, one with the original
  expression and one with the mutated one, compared the same way.
- Anything else (localparam values, assignments to part of a vector): no monitor,
  infected in every case. v4: the same for an expression that uses a name declared inside
  a generate region (the twin sits at the end of the module, outside it) and for a module
  without a signal clk (the check at the first clock edge needs it).

A mark prints `MUTWEAK <id>` the first time it fires in each instance.

Usage: mutinf.py --mutants FILE --out DIR [--src DIR]   (writes the instrumented sources)
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vparse import Parser  # noqa: E402
from mutgen import DEFINES, FILES  # noqa: E402  (the files and defines the generator parses)

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
STUBS = ["RM_IHPSG13_1P_512x16_c2_bm_bist.v", "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"]


def apply(text, edits):
    for s, e, new in sorted(edits, key=lambda x: -x[0]):
        text = text[:s] + new + text[e:]
    return text


def port_width(ports, mod, inst, port):
    """Width of port `port` of the module instantiated as `inst` in mod, or None."""
    from mutshadow import parse_params, width
    for mtype, iname, ptext in mod["instances"]:
        if iname == inst and mtype in ports:
            for _d, _s, rng, name in ports[mtype]:
                if name == port:
                    return width(rng, parse_params(ptext))
    return None


def generate_names(mod):
    """Names declared inside the generate regions of a module, and its genvars: code at the
    end of the module cannot see them."""
    t = [k for k in mod["tok"] if mod["span"][0] <= k.start < mod["span"][1]]
    out, gen, i = set(), False, 0
    while i < len(t):
        w = t[i].text
        if w in ("generate", "endgenerate"):
            gen = w == "generate"
        elif w == "genvar" or (gen and w in ("wire", "reg", "integer", "localparam")):
            depth, want = 0, True
            while t[i + 1].text != ";":
                i += 1
                w = t[i].text
                if w in "([{":
                    depth += 1
                elif w in ")]}":
                    depth -= 1
                elif depth == 0 and w == ",":
                    want = True
                elif depth == 0 and want and t[i].kind == "id" and w not in ("wire", "reg", "signed"):
                    out.add(w)
                    want = False
        i += 1
    return out


def classify(text, mods, m, ports=None):
    """("proc", module, (a, b)) | ("cont", module, name, decl, (a, b)) |
    ("port", module, width, (a, b)) | ("always", ...)"""
    first = min(e[0] for e in m["edits"])
    last = max(e[1] for e in m["edits"])
    for mod in mods:
        if mod["span"][0] <= first < mod["span"][1]:
            break
    else:
        raise ValueError(f"{m['id']}: no module around character {first}")
    t = mod["tok"]
    best = None
    for s, e in mod["stmts"]:
        a, b = t[s].start, t[e - 1].end
        if a <= first and last <= b and (best is None or b - a < best[1] - best[0]):
            best = (a, b)
    if best:
        return ("proc", mod, best)
    for site in mod["sites"]:
        if site["ctx"] != "expr":
            continue
        node = site["node"]
        a, b = t[node.start].start, t[node.end - 1].end
        if not (a <= first and last <= b):
            continue
        used = {k.text for k in t[node.start:node.end]} | {site["where"][5:]}
        if "clk" not in mod["decls"]:
            return ("always", mod, "no clk in the module")
        if used & generate_names(mod):
            return ("always", mod, "a name of a generate region")
        name = None
        if site["where"] == "assign" and site["lhs"].kind == "id":
            name = site["lhs"].tok.text
        elif site["where"].startswith("wire ") and " " not in site["where"][5:]:
            name = site["where"][5:]
        if name and name in mod["decls"]:
            return ("cont", mod, name, mod["decls"][name], (a, b))
        if "." in site["where"] and ports:
            w = port_width(ports, mod, *site["where"].split(".", 1))
            if w:
                return ("port", mod, w, (a, b))
        return ("always", mod, "assignment target is not a plain declared name")
    return ("always", mod, "not in a statement or a continuous assignment")


def instrument(src_dir, out_dir, mutants):
    """Write instrumented copies of FILES to out_dir. Returns {id: kind} where kind is
    "proc", "cont" or "always" (no monitor: infected in every case)."""
    os.makedirs(out_dir, exist_ok=True)
    kinds = {}
    by_file = {}
    ports = {}  # module -> port list, for the width of a port connection expression
    for f in FILES + STUBS:
        with open(os.path.join(src_dir, f), encoding="utf8") as fh:
            for mod in Parser(fh.read(), DEFINES.get(f, ())).parse():
                ports[mod["name"]] = mod["ports"]
    for m in mutants:
        by_file.setdefault(m["file"], []).append(m)
    for f in FILES:
        with open(os.path.join(src_dir, f), encoding="utf8") as fh:
            text = fh.read()
        p = Parser(text, DEFINES.get(f, ()))
        mods = p.parse()
        for mod in mods:
            mod["tok"] = p.t
        wraps = {}      # statement (a, b) -> marks
        decl = {}       # module name -> declarations after the header
        tail = {}       # module name -> code before endmodule
        hdr = {mod["name"]: mod["header_end"] for mod in mods}
        end = {mod["name"]: mod["span"][1] for mod in mods}
        for m in by_file.get(f, []):
            k = re.sub(r"\W", "_", m["id"])
            c = classify(text, mods, m, ports)
            kinds[m["id"]] = c[0]
            if c[0] == "always":
                continue
            mname = c[1]["name"]
            flag = f"__mw_{k}"
            mark = f"if (!{flag}) begin {flag} = 1'b1; $display(\"MUTWEAK {m['id']}\"); end"
            decl.setdefault(mname, []).append(f"  reg {flag} = 1'b0;")
            if c[0] == "proc":
                wraps.setdefault(c[2], []).append(mark)
            elif c[0] == "port":
                # a port connection: the original and the edited expression as two wires
                # of the port's width (the bits a port gets do not depend on its sign)
                _, _, w, (a, b) = c
                expr = apply(text[a:b], [(s - a, e - a, n) for s, e, n in m["edits"]])
                orig, twin = f"__mo_{k}", f"__mt_{k}"
                chk = f"if (!{flag} && ({orig} !== {twin})) begin {flag} = 1'b1; $display(\"MUTWEAK {m['id']}\"); end"
                tail.setdefault(mname, []).extend([
                    f"  wire [{w - 1}:0] {orig} = {text[a:b]};",
                    f"  wire [{w - 1}:0] {twin} = {expr};",
                    f"  always @({orig} or {twin}) {chk}",
                    f"  initial begin @(posedge clk); {chk} end",
                ])
            else:
                _, _, name, (signed, rng), (a, b) = c
                expr = apply(text[a:b], [(s - a, e - a, n) for s, e, n in m["edits"]])
                twin = f"__mt_{k}"
                chk = f"if (!{flag} && ({name} !== {twin})) begin {flag} = 1'b1; $display(\"MUTWEAK {m['id']}\"); end"
                tail.setdefault(mname, []).extend([
                    f"  wire {'signed ' if signed else ''}{rng + ' ' if rng else ''}{twin} = {expr};",
                    f"  always @({name} or {twin}) {chk}",
                    # a constant difference from time 0 shows no change event: check once
                    # at the first clock edge too (the source files have no timescale,
                    # so a delay would be in seconds)
                    f"  initial begin @(posedge clk); {chk} end",
                ])
        opens, closes = {}, {}
        for (a, b), marks in wraps.items():
            opens.setdefault(a, []).append(" begin " + " ".join(marks) + " ")
            closes[b] = closes.get(b, 0) + 1
        for mname, lines in decl.items():
            opens.setdefault(hdr[mname], []).append("\n" + "\n".join(lines) + "\n")
        for mname, lines in tail.items():
            opens.setdefault(end[mname], []).append("\n" + "\n".join(lines) + "\n")
        out = []
        prev = 0
        for pos in sorted(set(opens) | set(closes)):
            out.append(text[prev:pos])
            out.append(" end" * closes.get(pos, 0))  # inner statements close first
            out += opens.get(pos, [])
            prev = pos
        out.append(text[prev:])
        with open(os.path.join(out_dir, f), "w", encoding="utf8") as fh:
            fh.write("".join(out))
    return kinds


def infected(log_text):
    return set(re.findall(r"^\s*MUTWEAK (\S+)\s*$", log_text, re.M))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--src", default=os.path.join(REPO, "src"))
    a = ap.parse_args()
    with open(a.mutants, encoding="utf8") as fh:
        muts = json.load(fh)["mutants"]
    kinds = instrument(a.src, a.out, muts)
    n = {}
    for v in kinds.values():
        n[v] = n.get(v, 0) + 1
    print(f"{len(kinds)} mutants: {n}")


if __name__ == "__main__":
    main()
