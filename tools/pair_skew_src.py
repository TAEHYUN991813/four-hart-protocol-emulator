#!/usr/bin/env python3
# 합성 netlist 와 그 JSON 의 src 속성으로 pair_skew 출처 장치의 레지스터 이름을 모으는 도우미
"""Called by tools/pair_skew.sh:  pair_skew_src.py RESOLVED_JSON SYNTH_NL_V "SOURCES"

SOURCES is the space separated list name=prefix[,prefix...][@file]. Prints one line
  name=prefixes=inst,inst,...
per source on stdout (the Tcl reads them), and `MULTI count` (registers whose src names more
than one file; they go to no source by file) and `FILE name file instances count` on stderr
(the report header). The instances are the cells of the synthesis netlist whose src attribute (in the
JSON Yosys writes next to it) names the file and that have a Q pin.

Why: a flip-flop with reset value 1 is mapped with inverted storage (Yosys flip_bits) and its
Q net becomes _NNNNN_ (u_usb.a[0] of PRESCR is _60131_ .Q(_01115_)); an output register of a
unit takes the parent's net name (u_spw.dout is .Q(spw_dout)). Neither is found by its Q net
prefix. The netlist and the JSON list the same cells in the same order (the netlist only
renames them); the order is checked by cell type and by every named single-bit Q net before
the src attributes are used. A file names registers only if its module has one instance and
that instance is the source (none: the source is not in this RTL; two or more: the file cannot tell them apart, and the
registers that lost their name show as UN lines of pair_skew.tcl).
"""
import json
import os
import re
import sys


def main(resolved, syn, spec):
    r = json.load(open(resolved))
    txt = open(syn).read()
    # SYNTH_KEEP_HIERARCHY_MODULES leaves other modules in the netlist; keep only the top module
    m = re.search(r"^module\s+" + re.escape(r["DESIGN_NAME"]) + r"\b.*?^endmodule", txt, re.M | re.S)
    if m:
        txt = m.group(0)
    cells = [c for c in re.findall(r"^\s+(\w+)\s+(\\\S+|\w+)\s*\((.*?)\);", txt, re.M | re.S)
             if c[0] not in ("module", "input", "output", "inout", "wire", "assign")]
    d = json.load(open(syn + ".json"))
    jc = list(d["modules"][r["DESIGN_NAME"]]["cells"].values())
    if [c[0] for c in cells] != [v["type"] for v in jc]:
        sys.exit(f"cell order of {syn} and its JSON differ")
    names = {}
    for n, v in d["modules"][r["DESIGN_NAME"]]["netnames"].items():
        if not v.get("hide_name"):
            for i, b in enumerate(v["bits"]):
                names.setdefault(b, set()).add(n if len(v["bits"]) == 1 else f"{n}[{i + v.get('offset', 0)}]")
    bad = checked = 0
    for (_, _, body), v in zip(cells, jc):
        q = re.search(r"\.Q\(\s*(\\\S+|\w+)\s*\)", body)
        if q and not re.fullmatch(r"_\d+_", q.group(1)) and v["connections"].get("Q"):
            got = names.get(v["connections"]["Q"][0])
            if got:
                checked += 1
                bad += q.group(1).lstrip("\\") not in got
    if bad or not checked:
        sys.exit(f"{bad} of {checked} named Q nets of {syn} differ from its JSON")
    src = "".join(open(f).read() for f in r["VERILOG_FILES"])
    # a register whose src names more than one file ('|', merged by synthesis) goes to no source
    # by file; unnamed, it shows as a UN line of pair_skew.tcl
    multi = sum(1 for v in jc if "Q" in v["connections"] and "|" in v.get("attributes", {}).get("src", ""))
    print(f"MULTI {multi}", file=sys.stderr)
    for e in spec.split():
        name, _, rest = e.partition("=")
        pres, _, fn = rest.partition("@")
        insts, k = [], 0
        if fn:
            mod = fn[:-2] if fn.endswith(".v") else fn
            inst_names = re.findall(r"^\s*" + re.escape(mod) + r"\s+(?:#\s*\(.*?\)\s*)?(\w+)\s*\(", src, re.M | re.S)
            # the file names the source's registers only if its one instance is this source
            k = len(inst_names) if name in inst_names else 0
            # cells with a Q pin only (registers and latches), to keep the list short; with
            # two instances of the module the file cannot tell them apart and names none
            insts = [c[1].lstrip("\\") for c, v in zip(cells, jc) if k == 1 and "Q" in v["connections"]
                     and "|" not in v.get("attributes", {}).get("src", "")
                     and os.path.basename(v.get("attributes", {}).get("src", "").split(":")[0]) == fn]
        print(f"{name}={pres}={','.join(insts)}")
        print(f"FILE {name} {fn or '-'} {k} {len(insts)}", file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:4])
