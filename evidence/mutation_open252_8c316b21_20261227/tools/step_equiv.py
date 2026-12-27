#!/usr/bin/env python3
# 원본 칩과 변이 칩이 늘 같은 상태에 있음을 귀납 불변식 하나로 증명하는 도구 (칩 전체, 한 걸음씩, Yosys 와 ABC)
"""usage: step_equiv.py --src DIR --mutants FILE --spec FILE --ids FILE --work DIR --out TSV --cores 0,1 [--time S]
The two chips, original and mutant, get the same free inputs. The invariant that is proved is
  "all registers of the two chips are equal, except that a register named in the spec may differ in the
   bits that its mask says are not in use; the last words read from the SRAM macros are equal too".
The masks are wires of the spec file, added to the source of BOTH copies before the `endmodule` of the
module that holds the register; they drive nothing:
  __use_<register>   same width as the register, 1 = this bit is in use, so it must be equal
  __usemac_<macro>   1 bit, 1 = the word last read from this SRAM macro is in use
  __val_<register>   same width, what the mutant's register holds instead of the original's value (in the bits in use)
  __inv<any name>    1 bit, a fact about the original chip alone, proved together with the rest
Under the key "flat" the spec may give the same as expressions over names of the flat chip in braces, e.g.
{"flat": {"use": {"u_core1.pel_ref_pin": "3'd0"}, "inv": {"x": "!({u_a.b} && {u_c.d})"}, "val": {..}, "free": [..]}}:
free = registers that only the mutant has and that are never compared.
An event is a clock edge, rising and falling in turn, or none (the inputs change between two edges); {clk} in an
expression is the level of the clock. A register with an asynchronous reset takes its reset value at every event
while its reset is active, and shows it at once. A mask for a register that one copy does not have (removed as
unused, or a wrong name) does nothing and is named in the result.
Two combinational checks, each over every state that the invariant allows (no bound on time):
  base   the reset is active and the two chips have powered up in the same state, whatever it is, except for the
         spec's registers: a rising clock edge leads into the invariant, no event before it makes another register,
         a word in a macro or an input of a delay tap differ;
  step   from every state of the invariant, for any inputs, every event leads into the invariant, and all pins of
         the chip, all inputs of the delay taps and the accesses to all SRAM macros are equal: the same writes
         (address, mask and data of the written bits), and a word in use comes from the same read.
Masks and facts are functions of the stored state and the inputs, read with the reset pin at 1.
Each check is one combinational circuit with one output, the OR of all differences; ABC shows it constant 0
(&cec). For a violation the counterexample is simulated here and the first violated signals are named.
EQUAL: both hold, so from the first rising clock edge of a reset on no input sequence can show the mutation.
NOT PROVED <check> <first signals>: a state of the invariant breaks it (a mask or a fact may be missing, or the mutation can be seen)."""
import argparse
import concurrent.futures
import json
import os
import queue
import re
import shutil
import subprocess
import threading
import time

OSS = os.environ["OSS"]
MAC, BUFS = "RM_IHPSG13", ("pe_dly_tap", "one_way")
CUT = (MAC,) + BUFS
LOCK, GOLD = threading.Lock(), {}


def sh(cmd, cwd, core, limit):
    p = subprocess.Popen(["taskset", "-c", str(core), "nice", "-n", "19", *cmd], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, stdin=subprocess.DEVNULL)
    try:
        return p.communicate(timeout=limit)[0], p.returncode
    except subprocess.TimeoutExpired:
        p.kill()
        return p.communicate()[0], None


def yosys(script, w, core, name, limit=1800):
    open(f"{w}/{name}.ys", "w").write(script)
    o, r = sh([OSS + "/bin/yosys", "-q", "-l", f"{name}.log", "-s", f"{name}.ys"], w, core, limit)
    if r != 0:
        raise RuntimeError(f"yosys {name}: " + next((l for l in o.split("\n") if "ERROR" in l), o[-200:])[:300])


def prep(src, m, w, c, extra):
    """One copy of the source: the edits of the mutant m (None: the original), then the wires of the spec."""
    os.makedirs(f"{w}/{c}")
    for f in os.listdir(src):
        if f.endswith(".v"):
            shutil.copy(f"{src}/{f}", f"{w}/{c}")
    if m:
        p = f"{w}/{c}/{m['file']}"
        t = open(p, encoding="utf-8", newline="").read()
        for a, b, new in sorted(m["edits"], key=lambda e: -e[0]):
            t = t[:a] + new + t[b:]
        open(p, "w", encoding="utf-8", newline="").write(t)
    for mod, lines in extra.items():
        p = next(f"{w}/{c}/{f}" for f in os.listdir(f"{w}/{c}") if re.search(rf"^module {mod}\b", open(f"{w}/{c}/{f}", encoding="utf-8").read(), re.M))
        t = open(p, encoding="utf-8", newline="").read()
        i = t.index("endmodule", re.search(rf"^module {mod}\b", t, re.M).start())
        t = t[:i] + "\n".join(re.sub(r"\bwire\b", "(* keep *) wire", x) for x in lines) + "\n" + t[i:]
        open(p, "w", encoding="utf-8", newline="").write(t)


def flat(w, c, top, core):
    bb = "".join(f"blackbox {x}\n" for x in BUFS if any(re.search(rf"^module {x}\b", open(f"{w}/{c}/{f}", encoding="utf-8").read(), re.M)
                                                       for f in os.listdir(f"{w}/{c}")))
    yosys(f"read_verilog -sv -I{c} {c}/*.v\n{bb}hierarchy -top {top}\nproc\nflatten\nopt -full\nmemory -nomap\nmemory_map\nopt -full\n"
          "setundef -undriven -zero\ntechmap\nopt -nodffe -nosdff\ndfflegalize -cell $_DFF_?_ x -cell $_DFF_???_ x -cell $_DLATCH_?_ x\nopt -nodffe -nosdff\n"
          f"opt_clean\nrename -top {top}\nwrite_json {c}.json\n", w, core, "flat_" + c)
    return json.load(open(f"{w}/{c}.json"))["modules"][top]


def add_flat(M, spec, w, core):
    """The spec's expressions over names of the flat chip become cells and wires of the original's netlist M."""
    size = lambda n: len(M["netnames"][n]["bits"])
    rows = [(k, r, e) for k in ("use", "usemac", "val", "inv") for r, e in spec.get(k, {}).items()]
    if not rows:
        return
    used = sorted({n for _, _, e in rows for n in re.findall(r"\{([^{}]*[A-Za-z_][^{}]*)\}", e) if n in M["netnames"]})
    name = {n: f"n{i}" for i, n in enumerate(used)}
    t = "module facts(" + ", ".join([f"input [{size(n) - 1}:0] {name[n]}" for n in used] +
                                    [f"output [{size(r) - 1 if k in ('use', 'val') else 0}:0] y{i}" for i, (k, r, _) in enumerate(rows)]) + ");\n"
    for i, (_, _, e) in enumerate(rows):
        for n in used:
            e = e.replace("{" + n + "}", name[n])
        t += f"assign y{i} = {e};\n"
    open(f"{w}/facts.v", "w").write(t + "endmodule\n")
    yosys("read_verilog -sv facts.v\nproc\nopt -full\ntechmap\nopt\nopt_clean\nwrite_json facts.json\n", w, core, "facts")
    f = json.load(open(f"{w}/facts.json"))["modules"]["facts"]
    top = 1 + max(b for v in M["netnames"].values() for b in v["bits"] if isinstance(b, int))
    top = max([top] + [b + 1 for c in M["cells"].values() for x in c["connections"].values() for b in x if isinstance(b, int)])
    mp = {b: x for n in used for b, x in zip(f["ports"][name[n]]["bits"], M["netnames"][n]["bits"])}
    net = lambda b: b if isinstance(b, str) else mp.setdefault(b, top + b)
    for c, v in f["cells"].items():
        M["cells"]["facts." + c] = dict(v, connections={p: [net(b) for b in x] for p, x in v["connections"].items()})
    for i, (k, r, _) in enumerate(rows):
        a, b = r.rpartition(".")[::2]
        M["netnames"][(a + "." if a else "") + "__" + k + ("" if k == "inv" else "_") + b] = {"hide_name": 1, "bits": [net(x) for x in f["ports"][f"y{i}"]["bits"]]}


class Net:
    """The combinational view of one flat netlist: names of its flip-flops, macros, masks and invariants."""

    def __init__(self, M):
        self.M, self.alias, self.masks, self.invs, self.val = M, {}, {}, [], {}
        public = {}
        for nm, v in M["netnames"].items():
            x = re.search(r"(?:^|(.*)\.)__(use|usemac|val)_(\w+)$", nm)
            if x and x[2] == "val":
                self.val[(x[1] + "." if x[1] else "") + x[3]] = v["bits"]
            elif x:
                self.masks[((x[1] + "." if x[1] else "") + x[3], x[2] == "usemac")] = v["bits"]
            elif re.search(r"(?:^|\.)__inv\w*$", nm):
                self.invs.append((nm, v["bits"][0]))
            if not v["hide_name"]:
                for j, b in enumerate(v["bits"]):
                    k = f"{nm}[{j + v.get('offset', 0)}]"
                    self.alias[k] = b
                    public.setdefault(b, []).append(k)
        driven = {b for v in M["ports"].values() if v["direction"] == "input" for b in v["bits"]} | {"0", "1"}
        driven |= {b for v in M["cells"].values() for p, x in v["connections"].items() if v["port_directions"][p] == "output" for b in x}
        for k, v in [*self.masks.items(), *self.invs, *self.val.items()]:
            if not set(v if isinstance(v, list) else [v]) <= driven:
                raise RuntimeError(f"the wire of the spec for {k} has no driver")
        self.ff, self.reg, self.names = {}, {}, {}             # key -> flip-flop; any name of a register bit -> key; key -> names
        for c, v in M["cells"].items():
            x = re.fullmatch(r"\$_(?:DFF|DLATCH)_([NP])(?:([NP])([01]))?_", v["type"])
            if not x:
                continue
            g = {p: b[0] for p, b in v["connections"].items()}
            nms = sorted(public.get(g["Q"], []), key=lambda n: (len(n), n))
            if not nms:
                raise RuntimeError("a flip-flop without a name: " + c)
            self.ff[nms[0]] = {"d": g["D"], "q": g["Q"], "c": g.get("C"), "rise": x[1] == "P", "r": g.get("R"), "low": x[2] == "N", "rv": x[3],
                               "e": g.get("E")}
            self.names[nms[0]] = nms
            for n in nms:
                self.reg[n] = nms[0]


def build(w, tag, A, B, base, free_regs=()):
    """The check as one combinational module: one output per compared signal, 1 = violated. Returns the names."""
    nxt, cells, ports, pos = [2], {}, {}, []

    def new():
        nxt[0] += 1
        return nxt[0]

    def cell(t, **c):
        o = {k: "output" if k in "QY" else "input" for k in c}
        cells[f"c{len(cells)}"] = {"type": t, "port_directions": o, "connections": {k: [v] for k, v in c.items()}}
        return c.get("Y")
    not_ = lambda a: cell("$_NOT_", A=a, Y=new())
    xor = lambda a, b: "0" if a == b else cell("$_XOR_", A=a, B=b, Y=new())
    and_ = lambda a, b: "0" if "0" in (a, b) else b if a == "1" else a if b == "1" else cell("$_AND_", A=a, B=b, Y=new())
    or_ = lambda a, b: "1" if "1" in (a, b) else b if a == "0" else a if b == "0" else cell("$_OR_", A=a, B=b, Y=new())
    mux = lambda s, a, b: a if a == b else cell("$_MUX_", A=a, B=b, S=s, Y=new())      # s ? b : a
    free = {}

    def inp(name):
        if name not in free:
            free[name] = new()
            ports[f"i{len(free)}_" + re.sub(r"\W", "_", name)] = {"direction": "input", "bits": [free[name]]}
        return free[name]

    def orv(x):
        a = "0"
        for b in x:
            a = or_(a, b)
        return a
    rst = "0" if base else inp("rst_n")
    level = inp("clock_level")                                 # edges alternate: a rising edge when it is 0, a falling one when it is 1
    rise, fall = and_(inp("event"), not_(level)), and_(inp("event"), level)
    CLK = "clk"

    def copy(N, state, pre, out_q, level, rst):
        """The logic of netlist N; state(name, bit) gives its flip-flop outputs, out_q(cell, port, j) its macro outputs, rst its reset pin."""
        M, mp = N.M, {}
        rn = next(p for p in ("rst_n", "rst_s") if p in M["ports"])
        for p, v in M["ports"].items():
            if v["direction"] == "input":
                for j, b in enumerate(v["bits"]):
                    mp[b] = CLK if p == "clk" else rst if p == rn else inp(f"{pre}{p}[{j}]")
        st, late = {}, []
        for nm, f in N.ff.items():
            st[nm] = state(nm)
            if f["r"] is None and f["e"] is None:
                mp[f["q"]] = st[nm]
            else:                                              # the output shows the reset value while the reset is active
                mp[f["q"]] = new()
                late.append((f, st[nm]))
        for c, v in M["cells"].items():
            if v["type"].startswith(CUT):
                for p, bits in v["connections"].items():
                    if v["port_directions"][p] == "output":
                        for j, b in enumerate(bits):
                            mp[b] = out_q(c, v["type"], p, j)

        def net(b):
            if b in ("0", "1"):
                return b
            if b in ("x", "z"):
                return "0"
            if b not in mp:
                mp[b] = new()
            return mp[b]
        for c, v in M["cells"].items():
            if v["type"].startswith(CUT + ("$_DFF_", "$_DLATCH_", "$scopeinfo")):
                continue
            cell(v["type"], **{p: level if net(x[0]) == CLK else net(x[0]) for p, x in v["connections"].items()})
        for f, v in late:
            if f["e"] is not None:                             # a latch: shows its input while it is open
                cell("$_MUX_", A=v if f["rise"] else net(f["d"]), B=net(f["d"]) if f["rise"] else v, S=net(f["e"]), Y=mp[f["q"]])
                continue
            cell("$_MUX_", A=f["rv"] if f["low"] else v, B=v if f["low"] else f["rv"], S=net(f["r"]), Y=mp[f["q"]])
        if any(net(f["c"]) != CLK for f in N.ff.values() if f["e"] is None):
            raise RuntimeError("a flip-flop that does not run on clk")
        return net, st
    # the original
    shared = lambda c, t, p, j: inp(f"mac.{c}.{p}[{j}]")
    na, sa = copy(A, lambda nm: inp("s." + nm), "", shared, level, rst)
    # masks and invariants say something about the stored state, so they are read with the reset pin at 1, now and one step later
    nm1, _ = copy(A, lambda nm: inp("s." + nm), "", shared, level, "1")

    def step(net, f, v):
        """The value that flip-flop f holds after the event, v = the one it holds now; a latch keeps what it shows."""
        if f["e"] is not None:
            return net(f["q"])
        x = mux(rise if f["rise"] else fall, v, net(f["d"]))
        return x if f["r"] is None else mux(net(f["r"]), f["rv"], x) if f["low"] else mux(net(f["r"]), x, f["rv"])
    nextA = {nm: step(na, f, sa[nm]) for nm, f in A.ff.items()}

    def access(net, x):
        """What macro cell x does at a rising edge: write, read, and its pins; it uses its test port when A_BIST_EN is 1."""
        g = lambda p: [net(b) for b in x["connections"][p]]
        if g("A_CLK") != [CLK] or g("A_BIST_CLK") != [CLK]:
            raise RuntimeError("a macro that does not run on clk")
        en = g("A_BIST_EN")[0]
        m = {p: [mux(en, s, t) for s, t in zip(g("A_" + p), g("A_BIST_" + p))] for p in ("MEN", "WEN", "REN", "ADDR", "DIN", "BM")}
        return and_(m["MEN"][0], m["WEN"][0]), and_(m["MEN"][0], m["REN"][0]), m
    acc = {c: access(na, v) for c, v in A.M["cells"].items() if v["type"].startswith(MAC)}

    def later_q(c, t, p, j):
        """A macro's output one step later: a new word after a read, else the word it shows now; other cells: any value."""
        return mux(and_(rise, acc[c][1]), shared(c, t, p, j), inp(f"later.mac.{c}.{p}[{j}]")) if c in acc else inp(f"later.mac.{c}.{p}[{j}]")
    # the original one step later: only its masks and invariants are used
    nn, _ = copy(A, lambda nm: nextA[nm], "later.", later_q, mux(inp("event"), level, not_(level)), "1")
    maskb = {}                                                 # register or macro -> (bits now, bits later)
    for (r, mac), bits in A.masks.items():
        maskb[(r, mac)] = ([nm1(b) for b in bits], [nn(b) for b in bits])
    loose = set()

    def mask_of(nm):
        x = re.fullmatch(r"(.*)\[(\d+)\]", nm)
        v = maskb.get((x[1], False)) if x else None
        if v is None:
            return None
        loose.add(x[1])
        return v[0][int(x[2])], v[1][int(x[2])]
    # the mutant: a register starts with the original's value, a bit out of use with any value
    where, fresh = {}, set()

    def stateb(nm):
        for n in B.names[nm]:
            x = re.fullmatch(r"(.*)\[(\d+)\]", n)
            if x and x[1] in A.val:                            # the value that the spec gives, in the bits in use
                j, mk = int(x[2]), mask_of(n)
                now, later = nm1(A.val[x[1]][j]), nn(A.val[x[1]][j])
                where[nm] = (later, n)
                if base:
                    fresh.add(nm)
                    return inp("other." + n)
                return mux(mk[0], inp("other." + n), now) if mk else now
        ks = [k for k in B.names[nm] if k in A.reg]
        if ks:
            k = A.reg[ks[0]]
            v = inp("s." + k)
        else:                                                  # no register in the original
            for n in B.names[nm]:
                x = re.fullmatch(r"(.*)\[(\d+)\]", n)
                if x and x[1] in free_regs:                    # any value, never compared
                    return inp("other." + n)
            k = next((k for k in B.names[nm] if A.alias.get(k) in ("0", "1")), None)
            if k is None:
                raise RuntimeError(f"the register {nm} of the mutant is not in the original")
            ks, v = [k], A.alias[k]
            if base:                                           # in the original it is a constant: any value before the first edge
                fresh.add(nm)
                v = inp("other." + k)
        where[nm] = (k if k in A.ff else A.alias[k], ks[0])
        lo = [n for n in B.names[nm] if mask_of(n)]
        if lo:
            where[nm] = (where[nm][0], lo[0])
            other = inp("other." + lo[0])
            return other if base else mux(mask_of(lo[0])[0], other, v)
        return v
    outb = lambda c, t, p, j: (inp(f"mac.{c}.{p}[{j}]") if base or (c, True) not in maskb else
                               mux(maskb[(c, True)][0][0], inp(f"othermac.{c}.{p}[{j}]"), inp(f"mac.{c}.{p}[{j}]")))
    nb, sb = copy(B, stateb, "", outb, level, rst)
    # assumed: the invariants of the original in this state
    ok = "1"
    if not base:
        for nm, b in A.invs:
            ok = and_(ok, nm1(b))

    def bad(name, bit):
        bit = and_(bit, ok)
        if bit != "0":
            pos.append((name, bit))
    for nm, b in A.invs:
        bad("inv " + nm, and_(rise, not_(nn(b))) if base else not_(nn(b)))
    for nm, f in B.ff.items():
        if nm not in where:
            continue
        ka, k = where[nm]
        v = step(nb, f, sb[nm])
        va = nextA[ka] if ka in nextA else ka
        x, mk = xor(v, va), mask_of(k)
        if mk:
            x = and_(x, and_(rise, mk[1]) if base else mk[1])
        bad("reg " + k, and_(x, rise) if nm in fresh else x)
    for p, v in A.M["ports"].items():
        if v["direction"] == "output" and not base:
            for j, (x, y) in enumerate(zip(v["bits"], B.M["ports"][p]["bits"])):
                bad(f"pin {p}[{j}]", xor(na(x), nb(y)))
    for c, v in A.M["cells"].items():
        if not v["type"].startswith(CUT):
            continue
        u = B.M["cells"][c]
        g = lambda net, x, p: [net(b) for b in x["connections"][p]]
        if v["type"].startswith(BUFS):
            for p in v["connections"]:
                if v["port_directions"][p] == "input":
                    for j, (x, y) in enumerate(zip(g(na, v, p), g(nb, u, p))):
                        bad(f"tap {c}.{p}[{j}]", xor(x, y))
            continue
        bad(f"mac {c} A_DLY", xor(g(na, v, "A_DLY")[0], g(nb, u, "A_DLY")[0]))
        (wa, ra, ma), (wb, rb, mb) = acc[c], access(nb, u)
        bad(f"mac {c} write", and_(rise, xor(wa, wb)))
        diff_addr = orv(xor(x, y) for x, y in zip(ma["ADDR"], mb["ADDR"]))
        both = and_(rise, and_(wa, wb))
        bad(f"mac {c} write address", and_(both, diff_addr))
        for j, (x, y, s, t) in enumerate(zip(ma["DIN"], mb["DIN"], ma["BM"], mb["BM"])):
            bad(f"mac {c} write mask[{j}]", and_(both, xor(s, t)))
            bad(f"mac {c} write data[{j}]", and_(both, and_(and_(s, t), xor(x, y))))
        now, later = (["1"], ["1"]) if (c, True) not in maskb else maskb[(c, True)]
        now = "1" if base else now[0]
        same = or_(and_(and_(ra, rb), not_(diff_addr)), and_(and_(not_(ra), not_(rb)), now))
        bad(f"mac {c} word in use", and_(later[0], not_(mux(rise, now, same))))
    ports["any"] = {"direction": "output", "bits": [orv(b for _, b in pos)]}
    json.dump({"modules": {"mit": {"attributes": {"top": "1"}, "ports": ports, "cells": cells, "netnames": {}}}}, open(f"{w}/{tag}.json", "w"))
    unknown = [r for (r, mac) in maskb if r not in (A.M["cells"] if mac else loose)]
    return pos, len(B.ff), unknown, (na, nb, nn)


def violated(w, tag, pos, show=()):
    """The names of the differences that ABC's counterexample shows (the circuit before any optimization, simulated).
    show: more (name, net) pairs whose values are returned as well (for looking at a counterexample by hand)."""
    m = json.load(open(f"{w}/{tag}.json"))["modules"]["mit"]
    aig, x = open(f"{w}/{tag}.aig", "rb").read(), re.search(r"INPUT: a = \d+'h([0-9A-Fa-f]+)", open(f"{w}/{tag}.abc").read())
    sym = re.findall(rb"^i(\d+) (\w+)", aig[aig.rfind(b"i0 "):], re.M)
    word = int(x[1], 16) if x else 0                           # no line: the output is constant 1, any input shows it
    cex = {n.decode(): word >> int(i) & 1 for i, n in sym}
    val = {"0": 0, "1": 1}
    for p, v in m["ports"].items():
        if v["direction"] == "input":
            val[v["bits"][0]] = int(cex.get(p, "0"))
    drv = {v["connections"]["Y"][0]: v for v in m["cells"].values()}
    F = {"$_NOT_": lambda g: 1 - g["A"], "$_BUF_": lambda g: g["A"], "$_AND_": lambda g: g["A"] & g["B"], "$_NAND_": lambda g: 1 - (g["A"] & g["B"]),
         "$_OR_": lambda g: g["A"] | g["B"], "$_NOR_": lambda g: 1 - (g["A"] | g["B"]), "$_XOR_": lambda g: g["A"] ^ g["B"],
         "$_XNOR_": lambda g: 1 - (g["A"] ^ g["B"]), "$_ANDNOT_": lambda g: g["A"] & (1 - g["B"]), "$_ORNOT_": lambda g: g["A"] | (1 - g["B"]),
         "$_MUX_": lambda g: g["B"] if g["S"] else g["A"]}
    for _, b in [*pos, *show]:
        todo = [b]
        while todo:
            x = todo[-1]
            if x in val:
                todo.pop()
                continue
            if x not in drv:                                   # a net that nothing drives, only asked for by show
                val[x] = 0
                continue
            g = drv[x]["connections"]
            miss = [g[p][0] for p in g if p != "Y" and g[p][0] not in val]
            if miss:
                todo += miss
            else:
                val[x] = F[drv[x]["type"]]({p: val[g[p][0]] for p in g if p != "Y"})
    v = [nm for nm, b in pos if val[b]]
    return (v, {nm: val[b] for nm, b in show}) if show else v


def solve(w, tag, pos, core, limit):
    if len(pos) < 1000:                                        # thousands of signals are compared, always
        raise RuntimeError(f"only {len(pos)} signals to compare")
    yosys(f"read_json {tag}.json\nhierarchy -top mit\nopt\naigmap\nopt_clean\nwrite_aiger -symbols {tag}.aig\n", w, core, tag)
    o, r = sh([OSS + "/bin/yosys-abc", "-c", f"read_aiger {tag}.aig; print_stats; strash; dc2; dc2; print_stats; "
               f"&get; &cec -m -T {limit}"], w, core, limit + 600)
    open(f"{w}/{tag}.abc", "w").write(o)
    if re.search(r"Networks are equivalent", o):
        return True, "all ruled out"
    if re.search(r"NOT EQUIVALENT", o):
        v = violated(w, tag, pos)
        return False, f"{len(v)} possible: " + ", ".join(v[:6]) if v else "a counterexample that does not repeat"
    return None, "no answer: " + o.strip().split("\n")[-1][:150]


def check(src, m, spec, d, core, limit):
    t0 = time.time()
    top = re.search(r"^module (tt_um_\w+)", open(src + "/project.v", encoding="utf-8").read(), re.M).group(1)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    mods = {k: v for k, v in spec.items() if k != "flat"}
    try:
        with LOCK:                                             # the original's netlist is made once per spec
            lk = GOLD.setdefault(json.dumps(spec, sort_keys=True), [threading.Lock(), None])
        with lk[0]:
            if lk[1] is None:
                prep(src, None, d, "a", mods)
                M = flat(d, "a", top, core)
                add_flat(M, spec.get("flat", {}), d, core)
                lk[1] = Net(M)
        prep(src, m, d, "b", mods)
        A, B = lk[1], Net(flat(d, "b", top, core))
        cut = [{(c, v["type"]) for c, v in N.M["cells"].items() if v["type"].startswith(CUT)} for N in (A, B)]
        if cut[0] != cut[1] or not any(t.startswith(MAC) for _, t in cut[0]):
            raise RuntimeError("the two copies do not have the same SRAM macros and delay taps")
        det = []
        for tag, base in (("base", True), ("step", False)):
            pos, n, unknown, _ = build(d, tag, A, B, base, spec.get("flat", {}).get("free", ()))
            ok, how = solve(d, tag, pos, core, limit)
            det.append(f"{tag}: {len(pos)} differences, {how}" + (", masks without a register: " + " ".join(unknown) if unknown and base else ""))
            if not ok:
                return "NOT PROVED" if ok is False else "OPEN", "; ".join(det) + f"; flip-flops {n}", time.time() - t0
        return "EQUAL", "; ".join(det) + f"; flip-flops {n}", time.time() - t0
    except Exception as e:                                     # one mutant must not end the run
        return "ERROR", f"{type(e).__name__}: {e}"[:300].replace("\n", " "), time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    for a in ("src", "mutants", "spec", "ids", "work", "out", "cores"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--time", type=int, default=600)
    a = ap.parse_args()
    muts = {m["id"]: m for m in json.load(open(a.mutants, encoding="utf-8"))["mutants"]}
    spec = json.load(open(a.spec, encoding="utf-8"))
    ids = open(a.ids).read().split()
    free, cores = queue.Queue(), a.cores.split(",")
    for c in cores:
        free.put(c)

    def one(i):
        c = free.get()
        try:
            return i, check(os.path.abspath(a.src), muts[i], spec.get(i, {}), os.path.abspath(f"{a.work}/{i}"), c, a.time)
        finally:
            free.put(c)
    with concurrent.futures.ThreadPoolExecutor(len(cores)) as ex, open(a.out, "a") as fh:
        for f in concurrent.futures.as_completed([ex.submit(one, i) for i in ids]):
            i, (v, det, dt) = f.result()
            l = f"{i}\t{muts[i]['module']}\t{v}\t{det}\t{dt:.0f}"
            print(l, flush=True)
            fh.write(l + "\n")
            fh.flush()


if __name__ == "__main__":
    main()
