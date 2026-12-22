# 칩 top 의 입력 핀 동기화(CDC)와 비동기 reset 연결(RDC)을 Yosys JSON 넷리스트로 검사하는 구조 검사
"""Clock- and reset-domain structure of the chip top (plan 28.14 (b), G7 end gate).

    python3 tools/cdc_check.py [--tree <repo>] [--rev <git rev>] [--json out.json]
    python3 tools/cdc_check.py --selftest

The chip has one clock (clk, both edges) and one reset input (rst_n) with a synchronizer
(rst_m, rst_s). Every other input (ui_in, uio_in) is asynchronous to clk. Read from the flattened
netlist of info.yaml (Yosys 0.55: proc, flatten, opt_clean, write_json; no techmap):

  CDC-1  an input bit reaches a flip-flop or memory port other than its D input (clock, reset,
         enable, address), through any logic                                   FAIL
  CDC-2  an input bit reaches a flip-flop D input through logic (anything but wires)  FAIL
  CDC-3  the flip-flop an input bit reaches directly (the first synchronizer stage) drives
         anything but flip-flop D inputs (logic, a port) before a second stage   FAIL
  RDC-1  a flip-flop's asynchronous reset is not rst_s (or rst_n for rst_m and rst_s, the
         synchronizer), or is driven through logic                              FAIL
An item is allowed only by a line of tools/cdc_exceptions.txt: item, a regex on the flip-flop
or path name, a tab, the reason (the director approves each line in the commit body).
CDC_CHECK PASS / FAIL; exit 1 on FAIL, 2 on a tool error. --selftest plants one bug per item.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from struct_check import Tree, sources, yosys_bin  # noqa: E402

ASYNC_IN = ("ui_in", "uio_in")


def netlist(tree, edit=None):
    top, files = sources(tree, "asic")
    with tempfile.TemporaryDirectory() as d:
        names = []
        for p in files:
            t = tree.read(p)
            if edit:
                t = edit(p, t)
            n = os.path.basename(p)
            open(os.path.join(d, n), "w").write(t)
            names.append(n)
        script = (f"read_verilog -sv {' '.join(names)}; hierarchy -top {top}; proc; flatten; "
                  "opt_clean; write_json net.json")
        r = subprocess.run([yosys_bin(), "-q", "-p", script], cwd=d, capture_output=True, text=True)
        if r.returncode != 0:
            print("\n".join((r.stdout + r.stderr).splitlines()[-6:]))
            return None, None
        return top, json.load(open(os.path.join(d, "net.json")))["modules"][top]


def is_seq(t):
    return "dff" in t or "dlatch" in t or t.startswith("$mem") or t in ("$sr", "$aldff") or not t.startswith("$")


def analyse(mod):
    cells, ports = mod["cells"], mod["ports"]
    names = {}
    for n, v in mod["netnames"].items():
        for b in v["bits"]:
            if isinstance(b, int) and (b not in names or n.count(".") < names[b].count(".")):
                names[b] = n
    def qname(cn, k=None):
        q = cells[cn]["connections"].get("Q", [])
        if k is not None:
            q = q[k:k + 1]
        nm = sorted({names.get(b, "?") for b in q if isinstance(b, int)})
        return f"{cn}[{','.join(nm)}]"
    readers = defaultdict(list)          # bit -> [(cell, port)]
    drivers = {}                         # bit -> (cell, port)
    for cn, c in cells.items():
        for p, bits in c["connections"].items():
            d = c.get("port_directions", {}).get(p, "input")
            for b in bits:
                if not isinstance(b, int):
                    continue
                if d == "output":
                    drivers[b] = (cn, p)
                else:
                    readers[b].append((cn, p))
    out_bits = {b for pn, p in ports.items() if p["direction"] == "output" for b in p["bits"]}
    res = {"CDC-1": [], "CDC-2": [], "CDC-3": [], "RDC-1": []}
    first = set()
    for pn in ASYNC_IN:
        for i, b0 in enumerate(ports[pn]["bits"]):
            seen, stack = set(), [(b0, False)]
            while stack:
                b, logic = stack.pop()
                if (b, logic) in seen:
                    continue
                seen.add((b, logic))
                for cn, p in readers[b]:
                    t = cells[cn]["type"]
                    if is_seq(t):
                        what = f"{pn}[{i}] -> {qname(cn)} ({t}) port {p}"
                        if p not in ("D", "DATA", "WR_DATA") or t.startswith("$mem") and p != "WR_DATA":
                            res["CDC-1"].append(what)
                        elif logic:
                            res["CDC-2"].append(what)
                        else:
                            k = cells[cn]["connections"][p].index(b)
                            first.add((cn, k))
                    else:
                        for q, bits in cells[cn]["connections"].items():
                            if cells[cn].get("port_directions", {}).get(q) == "output":
                                for ob in bits:
                                    if isinstance(ob, int):
                                        stack.append((ob, True))
    for cn, k in sorted(first):
        c = cells[cn]
        for q in ("Q",):
            qb = c["connections"].get(q, [])
            for b in qb[k:k + 1]:          # the Q bit of the D bit the input reached
                if not isinstance(b, int):
                    continue
                if b in out_bits:
                    res["CDC-3"].append(f"{qname(cn, k)} Q -> output port")
                for rn, rp in readers[b]:
                    rt = cells[rn]["type"]
                    if not (is_seq(rt) and rp == "D"):
                        res["CDC-3"].append(f"{qname(cn, k)} Q -> {rn} ({rt}) port {rp}")
    sync = {"rst_m", "rst_s"}
    for cn, c in cells.items():
        t = c["type"]
        if "adff" not in t and "dffsr" not in t:
            continue
        for p in ("ARST", "CLR", "SET"):
            for b in c["connections"].get(p, []):
                if not isinstance(b, int):
                    continue
                dn = drivers.get(b)
                src = names.get(b, "?")
                q = names.get(c["connections"]["Q"][0], cn) if c["connections"].get("Q") else cn
                ok = (dn is not None and cells[dn[0]]["type"].find("dff") >= 0 and names.get(b) == "rst_s")
                if not ok and dn is None and src == "rst_n" and q.split(".")[-1] in sync:
                    ok = True
                if not ok:
                    res["RDC-1"].append(f"{q} {p} <- {src}" + (f" ({cells[dn[0]]['type']})" if dn else " (input)"))
    return res


def allowed(tree):
    try:
        text = tree.read("tools/cdc_exceptions.txt")
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            item, rx = line.split("\t", 1)[0].split(None, 1)
            out.append((item, re.compile(rx)))
    return out


def judge(res, allow):
    bad = {}
    res = {item: [x.replace("$flatten\\", "") for x in lst] for item, lst in res.items()}
    for item, lst in res.items():
        bad[item] = [x for x in sorted(set(lst)) if not any(a == item and r.search(x) for a, r in allow)]
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default=os.path.join(HERE, ".."))
    ap.add_argument("--rev")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    tree = Tree(os.path.abspath(a.tree), a.rev)
    allow = allowed(tree)
    if a.selftest:
        return selftest(tree, allow)
    top, mod = netlist(tree)
    if mod is None:
        print("CDC_CHECK ERROR")
        return 2
    res = analyse(mod)
    bad = judge(res, allow)
    for item in res:
        print(f"  {item} {'FAIL' if bad[item] else 'PASS'} ({len(bad[item])} not allowed, {len(set(res[item]))} found)")
        for x in bad[item][:12]:
            print(f"      {x}")
    nbad = sum(bool(v) for v in bad.values())
    print(f"CDC_CHECK {'PASS' if not nbad else f'FAIL ({nbad} items)'} ({a.rev or 'work tree'}, top {top})")
    return 1 if nbad else 0


def selftest(tree, allow):
    def sub(path_end, old, new):
        def edit(p, t):
            if p.endswith(path_end):
                assert t.count(old) == 1, (path_end, old)
                return t.replace(old, new)
            return t
        return edit
    cases = [
        ("CDC-1", sub("src/project.v", "  always @(negedge clk or negedge rst_s) begin\n    if (!rst_s) begin\n      pins_fm <= 8'd0;",
                      "  always @(negedge clk or negedge ui_in[3]) begin\n    if (!ui_in[3]) begin\n      pins_fm <= 8'd0;")),
        ("CDC-2", sub("src/project.v", "      gpi_m  <= ui_in[7:3];", "      gpi_m  <= ui_in[7:3] ^ {4'd0, ui_in[3]};")),
        ("CDC-3", sub("src/project.v", "      gpi_s  <= gpi_m;", "      gpi_s  <= gpi_m ^ {4'd0, gpi_m[1]};")),
        ("CDC-3", sub("src/pe_dly.v", "{in_s ^ in_t, ochg[3:2]", "{in_m ^ in_s, ochg[3:2]")),   # the pe_dly fix of 2026-11-26 undone
        ("RDC-1", sub("src/project.v", "  always @(posedge clk or negedge rst_s) begin\n    if (!rst_s) begin\n      pins_m <= 8'd0;",
                      "  always @(posedge clk or negedge rst_n) begin\n    if (!rst_n) begin\n      pins_m <= 8'd0;")),
    ]
    ok = True
    for item, edit in cases:
        top, mod = netlist(tree, edit)
        hit = mod is not None and bool(judge(analyse(mod), allow)[item])
        ok &= hit
        print(f"SELFTEST {item}: {'caught' if hit else 'MISSED'}")
    print(f"CDC_SELFTEST {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
