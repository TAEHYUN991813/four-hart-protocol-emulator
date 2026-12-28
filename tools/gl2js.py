#!/usr/bin/env python3
# 최종 배치의 네트리스트(gl/)를 셀 하나하나의 표로 옮기는 도구: 브라우저가 표를 읽어 게이트마다 계산함 (네 번째 시연 쪽)
"""Turn the netlist of the final layout into tables for docs/demo/src/gates/gates.js, which computes it gate by gate.

  python3 tools/gl2js.py -o tables.js                      the tables of gl/, as one JavaScript constant
  python3 tools/gl2js.py --netlist other.v -o tables.js    the same for a changed copy of the netlist
  python3 tools/gl2js.py --check-cells <folder>            every cell function against the Verilog of the PDK
                                                           (sg13cmos5l_stdcell.v, sg13cmos5l_udp.v), all inputs, in iverilog

Nothing here knows what the chip does. A cell becomes one number for its kind and one number for each input: the cell
that drives it. The cells are sorted so that each comes after the cells that it reads:

  flip-flops of the rising edge, of the falling edge, logic cells in order, constants, bits read from the memories,
  input pins, cells of the clock tree, antenna cells

The clock tree has only buffers and inverters. It is not computed: the tool follows it from the pin clk to every
flip-flop and every memory, and notes the edge that arrives there.

Where a cell stands comes from docs/demo/src/gates/die.json. Its block: a cell whose output wire kept a name from the
Verilog has the block of that name (the rule of docs/fig/src/die/die_map.py). Any other cell has the block to which
most of the inputs that it drives belong.
"""
import argparse
import base64
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "docs/fig/src/die"))
from die_map import block                                      # noqa: E402

NETLIST = "gl/tt_um_taehyun9999_protocol_emulator.v"
DIE = "docs/demo/src/gates/die.json"
# kind: output, inputs, function. The number behind the last _ of a cell name is its strength and changes nothing here.
CELLS = {
    "inv": ("Y", "A", "1-A"), "buf": ("X", "A", "A"), "dlygate4sd3": ("X", "A", "A"),
    "and2": ("X", "A B", "A&B"), "and3": ("X", "A B C", "A&B&C"), "and4": ("X", "A B C D", "A&B&C&D"),
    "or2": ("X", "A B", "A|B"), "or3": ("X", "A B C", "A|B|C"), "or4": ("X", "A B C D", "A|B|C|D"),
    "nand2": ("Y", "A B", "1-(A&B)"), "nand3": ("Y", "A B C", "1-(A&B&C)"), "nand4": ("Y", "A B C D", "1-(A&B&C&D)"),
    "nor2": ("Y", "A B", "1-(A|B)"), "nor3": ("Y", "A B C", "1-(A|B|C)"), "nor4": ("Y", "A B C D", "1-(A|B|C|D)"),
    "nand2b": ("Y", "A_N B", "1-((1-A_N)&B)"), "nand3b": ("Y", "A_N B C", "1-((1-A_N)&B&C)"), "nor2b": ("Y", "A B_N", "1-(A|(1-B_N))"),
    "xor2": ("X", "A B", "A^B"), "xnor2": ("Y", "A B", "1-(A^B)"),
    "a21o": ("X", "A1 A2 B1", "(A1&A2)|B1"), "a21oi": ("Y", "A1 A2 B1", "1-((A1&A2)|B1)"), "o21ai": ("Y", "A1 A2 B1", "1-((A1|A2)&B1)"),
    "a22oi": ("Y", "A1 A2 B1 B2", "1-((A1&A2)|(B1&B2))"), "a221oi": ("Y", "A1 A2 B1 B2 C1", "1-((A1&A2)|(B1&B2)|C1)"),
    "mux2": ("X", "A0 A1 S", "A1 if S else A0"), "mux4": ("X", "A0 A1 A2 A3 S0 S1", "(A0,A1,A2,A3)[S0+2*S1]"),
    "dfrbpq": ("Q", "D RESET_B", "D&RESET_B"),                 # the value after the next edge; RESET_B = 0 clears it at once
    "tiehi": ("L_HI", "", "1"),
}
BLOCKS = ["core0", "pblock0", "core1", "pblock1", "delay", "capture", "launcher", "rest", "clock", "none"]
MEMORY = {"u_prog": "core0", "u_shm": "core0", "u_prog1": "core1", "u_shm1": "core1", "u_capmem": "capture"}
EMPTY = 0xFFFF


def base(kind):
    return re.sub(r"_\d+$", "", kind)


def truth(kind):
    """the output for every combination of the inputs; the first input is bit 0 of the index"""
    _, pins, f = CELLS[base(kind)]
    pins, f = pins.split(), compile(f, kind, "eval")
    return "".join(str(eval(f, {p: x >> i & 1 for i, p in enumerate(pins)})) for x in range(1 << len(pins)))


def parse(text):
    """[kind, name, {pin: net or list of nets, highest first}] in the order of the file"""
    out = []
    for kind, name, ports in re.findall(r"^ (sg13cmos5l_\w+|RM_\w+) (\\\S+ |\w+)\s*\((.*?)\);$", text, re.S | re.M):
        pins = {}
        for p, net in re.findall(r"\.(\w+)\s*\(([^()]*)\)", ports):
            net = [n.strip().lstrip("\\") for n in net.strip("{} \n").split(",")] if net.startswith("{") else net.strip().lstrip("\\")
            pins[p] = net
        out.append((kind.replace("sg13cmos5l_", ""), name.strip().lstrip("\\"), pins))
    assert "assign" not in text and len(out) == len(re.findall(r"^ (?:sg13cmos5l_|RM_)", text, re.M))
    return out


def tables(root=ROOT, netlist=None):
    with open(netlist or os.path.join(root, NETLIST), encoding="utf8") as f:
        text = f.read()
    with open(os.path.join(root, DIE), encoding="utf8") as f:
        die = json.load(f)
    digest = hashlib.md5(text.encode()).hexdigest()
    assert netlist or digest == die["md5"][NETLIST], f"{DIE} was made for another netlist"
    cells = [c for c in parse(text) if c[0] not in die["fill"]]
    out_net = lambda i: cells[i][2].get(CELLS[base(cells[i][0])][0])      # None: nothing is connected there
    in_nets = lambda i: [cells[i][2][p] for p in CELLS[base(cells[i][0])][1].split()]
    logic = [i for i, c in enumerate(cells) if base(c[0]) in CELLS]
    mems = [i for i, c in enumerate(cells) if c[0].startswith("RM_")]
    assert len(logic) + len(mems) + sum(c[0] == "antennanp" for c in cells) == len(cells), "a kind of cell is not in the table"

    # the clock tree: from the pin clk through buffers and inverters; odd = 1 when an odd number of inverters was passed
    reads = collections.defaultdict(list)
    for i in logic:
        for net in in_nets(i):
            reads[net].append(i)
    odd, tree, todo = {"clk": 0}, [], ["clk"]
    for net in todo:
        for i in reads[net]:
            kind = base(cells[i][0])
            assert kind in ("buf", "inv"), "the clock is used as data"
            tree.append(i)
            if out_net(i):
                odd[out_net(i)] = odd[net] ^ (kind == "inv")
                todo.append(out_net(i))
    in_tree = set(tree)
    ffs = [i for i in logic if base(cells[i][0]) == "dfrbpq"]
    ties = [i for i in logic if base(cells[i][0]) == "tiehi"]
    skip = in_tree | set(ffs) | set(ties)
    comb = [i for i in logic if i not in skip]
    assert all(odd[cells[m][2][p]] == 0 for m in mems for p in ("A_CLK", "A_BIST_CLK"))

    # depth first from the cells that read only registers, so that a value is used soon after it is made
    driver = {out_net(i): i for i in comb if out_net(i)}
    need = {i: {driver[n] for n in in_nets(i) if n in driver} for i in comb}
    users = collections.defaultdict(list)
    for i in comb:
        for j in need[i]:
            users[j].append(i)
    left, order = {i: len(need[i]) for i in comb}, []
    stack = [i for i in reversed(comb) if not left[i]]
    while stack:
        i = stack.pop()
        order.append(i)
        for u in users[i]:
            left[u] -= 1
            if not left[u]:
                stack.append(u)
    assert len(order) == len(comb), "a loop of logic cells"

    # one number for every cell. The parts begin at a multiple of 32, because gates.js keeps one bit for each cell
    node, first = [], {}

    def part(name, items):
        node.extend([None] * (-len(node) % 32))
        first[name] = len(node)
        node.extend(items)
    part("rise", [i for i in ffs if odd[cells[i][2]["CLK"]] == 0])
    part("fall", [i for i in ffs if odd[cells[i][2]["CLK"]] == 1])
    part("comb", order)
    part("ties", ties)
    number = {}
    for m in mems:
        for net in reversed(cells[m][2]["A_DOUT"]):
            number[net] = len(node)
            node.append(None)
    pins = {}
    for p, width in (("ui_in", 8), ("uio_in", 8), ("rst_n", 0), ("ena", 0), ("clk", 0)):
        pins[p] = len(node)
        for b in range(max(width, 1)):
            number[f"{p}[{b}]" if width else p] = len(node)
            node.append(None)
    first["tree"] = len(node)
    node += tree + [i for i, c in enumerate(cells) if c[0] == "antennanp"]
    first["end"] = len(node)
    assert len(node) < EMPTY
    for n, i in enumerate(node):
        if i is not None and base(cells[i][0]) in CELLS and out_net(i):
            assert out_net(i) not in number, "a net with two drivers"
            number[out_net(i)] = n
    at = {i: n for n, i in enumerate(node) if i is not None}

    # blocks: names first, then backwards from the last logic cell
    color = {i: block(out_net(i)) for i in ffs}
    votes = collections.defaultdict(collections.Counter)         # net -> blocks of the inputs that it drives
    for i in ffs:
        for p in ("D", "RESET_B"):
            votes[cells[i][2][p]][color[i]] += 1
    for m in mems:
        b = MEMORY[cells[m][1].split(".")[0]]
        for p, nets in cells[m][2].items():
            for net in nets if isinstance(nets, list) else [nets]:
                votes[net][b] += p != "A_DOUT"
    for i in reversed(order):
        named = block(out_net(i) or "")
        v = votes[out_net(i)]
        color[i] = named if named != "rest" else max(BLOCKS, key=lambda b: (v[b], -BLOCKS.index(b))) if v else "rest"
        for net in in_nets(i):
            votes[net][color[i]] += 1
    color.update({i: "clock" for i in tree})

    kinds = ["-"] + sorted({cells[i][0] for i in node if i is not None})
    pos = [i for i, c in enumerate(cells) if not c[0].startswith("RM_")]
    xs, ys = (base64.b64decode(die[k]) for k in "xy")
    x = {i: int.from_bytes(xs[2 * k:2 * k + 2], "little") for k, i in enumerate(pos)}
    y = {i: ys[k] for k, i in enumerate(pos)}
    pack = lambda values, size: base64.b64encode(b"".join(v.to_bytes(size, "little") for v in values)).decode()
    own_name = lambda net: net if net and not re.search(r"(^|/)(_\d+_|net\d*)$", net) else ""
    one = lambda net: number[net]
    bus = lambda nets: [number[n] for n in reversed(nets)]
    signal = {"EN": "A_BIST_EN"} | {f"{k}{b}": f"A_{b and 'BIST_'}{k}" for k in ("MEN", "WEN", "REN", "ADDR", "DIN", "BM") for b in ("", "B")}
    return {
        "md5": digest, "die": die["die_nm"], "site": die["site_nm"], "row": die["row_nm"], "spans": die["spans"], "fill": [[k, die["width"][k]] for k in die["fill"]],
        "blocks": BLOCKS, "first": first, "pins": pins, "outs": {p: [number[f"{p}[{b}]"] for b in range(8)] for p in ("uo_out", "uio_out", "uio_oe")},
        "kinds": [[k, CELLS[base(k)][1] if base(k) in CELLS else "", truth(k) if base(k) in CELLS else "0", die["width"].get(k, 0)] for k in kinds],
        "mems": [{"name": cells[m][1], "at": die["macros"][cells[m][1]], "out": number[cells[m][2]["A_DOUT"][-1]], "clk": [one(cells[m][2]["A_CLK"]), one(cells[m][2]["A_BIST_CLK"])],
                  **{k: (bus if isinstance(cells[m][2][p], list) else one)(cells[m][2][p]) for k, p in signal.items()}} for m in mems],
        "kind": pack([0 if i is None else kinds.index(cells[i][0]) for i in node], 1),
        "read": pack([number[net] for n, i in enumerate(node) if i is not None and base(cells[i][0]) in CELLS for net in in_nets(i)], 2),
        "clock": pack([0 if i is None else number[cells[i][2]["CLK"]] for i in node[:first["comb"]]], 2),
        "x": pack([EMPTY if i is None else x[i] for i in node], 2), "y": pack([0 if i is None else y[i] for i in node], 1),
        "block": pack([BLOCKS.index(color.get(i, "none")) for i in node], 1),
        "names": "\n".join("" if i is None else cells[i][1] for i in node),
        "nets": "\n".join(own_name(out_net(i)) if i is not None and i in color else "" for i in node),
    }


def script(t):
    return f"// made by tools/gl2js.py from {NETLIST} (md5 {t['md5']}) and {DIE}: do not edit\nconst GATES=" + json.dumps(t, separators=(",", ":")) + ";\n"


def check_cells(folder):
    """every kind of cell that the netlist uses, against the Verilog of the PDK, for every combination of its inputs"""
    with open(os.path.join(ROOT, NETLIST), encoding="utf8") as f:
        kinds = sorted({c[0] for c in parse(f.read()) if base(c[0]) in CELLS})
    tb, want = ["`timescale 1ns/1ps", "module t; reg [5:0] i; reg clk = 0; integer k;"], []
    for n, k in enumerate(kinds):
        o, pins, _ = CELLS[base(k)]
        ports = [f".{o}(y{n})"] + [f".{p}(i[{j}])" for j, p in enumerate(pins.split())] + ([".CLK(clk)"] if o == "Q" else [])
        tb.append(f"wire y{n}; sg13cmos5l_{k} u{n} ({', '.join(ports)});")
    tb.append("initial begin")
    for n, k in enumerate(kinds):
        t = truth(k)
        for x, v in enumerate(t):
            if base(k) == "dfrbpq":                            # from both states: the edge, and before it the reset alone
                for q in (0, 1):
                    tb.append(f"i = {q} | 2; #5 clk = 1; #5 clk = 0; #5 $display(\"{k} old %b\", y{n}); i = {x}; #5 $display(\"{k} {x} from {q}, before the edge %b\", y{n}); clk = 1; #5 $display(\"{k} {x} from {q}, after it %b\", y{n}); clk = 0; #5;")
                    want += [f"{k} old {q}", f"{k} {x} from {q}, before the edge {q if x & 2 else 0}", f"{k} {x} from {q}, after it {v}"]
            else:
                tb.append(f"i = {x}; #5 $display(\"{k} {x} %b\", y{n});")
                want.append(f"{k} {x} {v}")
    tb.append("end endmodule")
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "t.v"), "w", encoding="utf8") as f:
            f.write("\n".join(tb))
        subprocess.run(["iverilog", "-g2012", "-o", os.path.join(d, "t"), os.path.join(d, "t.v"), *(os.path.join(folder, f) for f in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"))], check=True)
        got = subprocess.run(["vvp", "-n", os.path.join(d, "t")], check=True, capture_output=True, text=True).stdout.split("\n")[:-1]
    bad = [(w, g) for w, g in zip(want, got) if w != g]
    print(f"{len(kinds)} kinds of cells, {len(want)} values: {'FAIL ' + str(bad[:5]) if bad or len(got) != len(want) else 'PASS'}")
    return 1 if bad or len(got) != len(want) else 0


def main():
    ap = argparse.ArgumentParser(description="Turn the netlist of the final layout into tables for the browser.")
    ap.add_argument("-o", "--output", default="tables.js")
    ap.add_argument("--netlist", help="a changed copy of " + NETLIST)
    ap.add_argument("--check-cells", metavar="FOLDER", help="the folder verilog/ of the standard cells in the PDK")
    a = ap.parse_args()
    if a.check_cells:
        return check_cells(a.check_cells)
    t = tables(netlist=a.netlist)
    with open(a.output, "w", encoding="utf8") as f:
        f.write(script(t))
    part, blocks = t["first"], collections.Counter(base64.b64decode(t["block"])[:t["first"]["ties"]] + base64.b64decode(t["block"])[t["first"]["tree"]:])
    print(f"{a.output}: {os.path.getsize(a.output) // 1024} KB, {part}; " + ", ".join(f"{b} {blocks[n]}" for n, b in enumerate(BLOCKS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
