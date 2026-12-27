#!/usr/bin/env python3
# 원본과 변이를 나란히 놓고 리셋 뒤의 모든 입력에 대해 출력이 같은지 Yosys 와 ABC 로 가리는 도구 (모듈 하나 또는 칩 전체)
"""usage: seq_equiv.py --src DIR --mutants FILE --ids FILE --work DIR --out TSV --cores 0,1 [--time S] [--chip]
Sequential equivalence, original against mutant (Yosys -> AIGER -> yosys-abc). The mutated module is checked
alone; a mutant of project.v, and with --chip every mutant, is checked in the whole chip.
- Both copies get the same free inputs at every clock; there is no assumption on any input.
- Start: every flip-flop has an arbitrary value, the same in both copies for flip-flops of the same
  name (a flip-flop that a mutant no longer resets keeps that arbitrary value). The reset is on in the
  first clock and a free input after it. The outputs are compared from the second clock on.
- An SRAM macro is taken out: its outputs are the same free inputs for both copies as long as its
  controls (enable, read, write, address, data and bits written, BIST pins, pins tied to constants
  too) are the same, and that is compared as well.
- A delay tap (pe_dly_tap) is taken out in the same way, so the result does not depend on any delay.
- A cell of a module named one_way (a buffer, see run_recheck.sh) is taken out in the same way.
- Every flip-flop must run on clk (checked in the netlist). A module with flip-flops on both edges is
  stepped twice a clock, rising edge and falling edge in turn, and its inputs are free at both steps.
Result per parameter set that the chip uses: EQUAL (proved for every input sequence), DIFFER <clock>
(an input sequence of the module where an output differs; the chip may still be unable to give it),
OPEN (neither within the time), ERROR."""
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

PARAMS = {"pe_pblock": [{"ADV": 1}, {"ADV": 0}], "pe_mbist_col": [{"BIG": 0, "FIRST": 0}, {"BIG": 1, "FIRST": 1}],
          "pe_shm": [{"LINE": 1}, {"LINE": 0}]}
OSS = os.environ["OSS"]
CUT = ("RM_IHPSG13", "pe_dly_tap", "one_way")
BUFS = ("pe_dly_tap", "one_way")
LOCK, GOLD = threading.Lock(), {}


def sh(cmd, cwd, core, limit):
    p = subprocess.Popen(["taskset", "-c", str(core), "nice", "-n", "19", *cmd], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, stdin=subprocess.DEVNULL)
    try:
        return p.communicate(timeout=limit)[0], p.returncode
    except subprocess.TimeoutExpired:
        p.kill()
        return p.communicate()[0], None


def yosys(script, w, core, name, limit=900):
    open(f"{w}/{name}.ys", "w").write(script)
    o, r = sh([OSS + "/bin/yosys", "-q", "-l", f"{name}.log", "-s", f"{name}.ys"], w, core, limit)
    if r != 0:
        raise RuntimeError(f"yosys {name}: " + next((l for l in o.split("\n") if "ERROR" in l), o[-200:])[:200])


def prep(src, m, w):
    for c in "ab":
        os.makedirs(f"{w}/{c}")
        for f in os.listdir(src):
            if f.endswith(".v"):
                shutil.copy(f"{src}/{f}", f"{w}/{c}")
    p = f"{w}/b/{m['file']}"
    t = open(p, encoding="utf-8", newline="").read()
    for a, b, new in sorted(m["edits"], key=lambda e: -e[0]):
        t = t[:a] + new + t[b:]
    open(p, "w", encoding="utf-8", newline="").write(t)


def flat(w, c, top, chp, core):
    """The module as one netlist, the cells of CUT as ports of it. Returns the JSON module."""
    bb = "".join(f"blackbox {x}\n" for x in BUFS if any(re.search(rf"^module {x}\b", open(f"{w}/{c}/{f}", encoding="utf-8").read(), re.M)
                                                       for f in os.listdir(f"{w}/{c}")))
    yosys(f"read_verilog -sv -I{c} {c}/*.v\n{bb}hierarchy -top {top}{chp}\nproc\nflatten\nopt -full\nmemory -nomap\nmemory_map\nopt -full\n"
          "async2sync\nopt -full\nsetundef -undriven -zero\ntechmap\nopt -nodffe -nosdff\ndfflegalize -cell $_DFF_?_ x\nopt -nodffe -nosdff\n"
          f"opt_clean\nrename -top {top}\nwrite_json {c}.json\n", w, core, "flat_" + c)
    return json.load(open(f"{w}/{c}.json"))["modules"][top]


def miter(w, A, B):
    """One module with both copies, shared inputs and shared start values, as Yosys JSON."""
    nxt = [2]

    def new():
        nxt[0] += 1
        return nxt[0]
    ports, cells, bad = {}, {}, []
    start, go = {}, new()
    clk, rst_in = new(), new()
    both = any(v["type"] == "$_DFF_N_" for v in list(A["cells"].values()) + list(B["cells"].values()))
    ports["clk"] = {"direction": "input", "bits": [clk]}
    ports["rst_in"] = {"direction": "input", "bits": [rst_in]}
    n = [0]

    def cell(t, **c):
        n[0] += 1
        o = {k: "output" if k in "QY" else "input" for k in c}
        cells[f"c{n[0]}"] = {"type": t, "port_directions": o, "connections": {k: [v] for k, v in c.items()}}
        return c.get("Y") or c.get("Q")
    if both:                                                   # rise 1: the next edge is the rising one
        fall, g1 = new(), new()
        rise = cell("$_NOT_", A=fall, Y=new())
        cell("$_DFF_P_", C=clk, D=rise, Q=fall)
        cell("$_DFF_P_", C=clk, D="1", Q=g1)
        cell("$_DFF_P_", C=clk, D=g1, Q=go)
    else:
        rise = "1"
        cell("$_DFF_P_", C=clk, D="1", Q=go)                   # 0 in the first clock, then 1
    first_done = g1 if both else go                            # 0 in the first step: the start values
    rst = cell("$_AND_", A=go, B=rst_in, Y=new())
    free, outs = {}, []

    def inp(name):
        if name not in free:
            free[name] = new()
            ports[f"i{len(free)}_" + re.sub(r"\W", "_", name)] = {"direction": "input", "bits": [free[name]]}
        return free[name]
    ffs = [0, 0]
    for k, M in enumerate((A, B)):
        mp, out = {}, {}
        rn = next((p for p in ("rst_n", "rst_s") if p in M["ports"]), None)
        for p, v in M["ports"].items():
            for j, b in enumerate(v["bits"]):
                if v["direction"] == "input":
                    mp[b] = clk if p == "clk" else rst if p == rn else inp(f"{p}[{j}]")
                else:
                    out[f"{p}[{j}]"] = b
        name = {}
        for nm, v in M["netnames"].items():
            for j, b in enumerate(v["bits"]):
                if b not in name or (v["hide_name"], len(nm), nm) < name[b][0]:
                    name[b] = ((v["hide_name"], len(nm), nm), f"{nm}[{j}]")
        srams = [(c, v) for c, v in sorted(M["cells"].items()) if v["type"].startswith(CUT)]
        for c, v in srams:
            for p, bits in v["connections"].items():
                if v["port_directions"][p] == "output":
                    for j, b in enumerate(bits):
                        mp[b] = inp(f"{c}.{p}[{j}]")

        def net(b):
            if b in ("0", "1"):
                return b
            if b in ("x", "z"):
                return "0"
            if b not in mp:
                mp[b] = new()
            return mp[b]
        for c, v in M["cells"].items():
            if v["type"].startswith(CUT) or v["type"] == "$scopeinfo":
                continue
            con = {p: x[0] for p, x in v["connections"].items()}
            if v["type"] in ("$_DFF_P_", "$_DFF_N_"):
                if net(con["C"]) != clk:
                    raise RuntimeError("a flip-flop that does not run on clk")
                ffs[k] += 1
                q, d = new(), net(con["D"])
                if both:                                       # holds at the other edge
                    d = cell("$_MUX_", A=net(con["Q"]), B=d, S=rise if v["type"] == "$_DFF_P_" else fall, Y=new())
                cell("$_DFF_P_", C=clk, D=d, Q=q)
                cell("$_MUX_", A=inp("start." + name[con["Q"]][1]), B=q, S=first_done, Y=net(con["Q"]))
            else:
                cell(v["type"], **{p: net(b) for p, b in con.items()})
        sr = {}
        for c, v in srams:
            sr[c] = {p: [net(b) for b in bits] for p, bits in v["connections"].items() if v["port_directions"][p] == "input"}
        outs.append(({p: net(b) for p, b in out.items()}, sr))
    xor = lambda a, b: cell("$_XOR_", A=a, B=b, Y=new())
    and_ = lambda a, b: cell("$_AND_", A=a, B=b, Y=new())
    or_ = lambda a, b: cell("$_OR_", A=a, B=b, Y=new())
    (oa, sa), (ob, sb) = outs
    if set(oa) != set(ob) or set(sa) != set(sb):
        raise RuntimeError("the two copies do not have the same ports")
    bad = [xor(oa[p], ob[p]) for p in oa]
    for c in sa:                                              # one macro: 1P, bist port included, all controls
        bad += [xor(x, y) if A["cells"][c]["type"] in BUFS else and_(xor(x, y), rise)
                for p in sa[c] for x, y in zip(sa[c][p], sb[c][p]) if x != y]
    acc = "0"
    for x in bad:
        acc = or_(acc, x)
    acc = and_(acc, go)
    ports["bad"] = {"direction": "output", "bits": [acc]}
    json.dump({"modules": {"mit": {"attributes": {"top": "1"}, "ports": ports, "cells": cells, "netnames": {}}}}, open(w + "/mit.json", "w"))
    return ffs


def solve(w, core, limit):
    abc = (f"read_aiger mit.aig; print_stats; strash; scleanup; dc2; scorr; scorr -F 2; scleanup; print_stats; write_aiger red.aig; pdr -T {limit}")
    o, r = sh([OSS + "/bin/yosys-abc", "-c", abc], w, core, limit + 900)
    open(w + "/abc.log", "w").write(o)
    if os.path.exists(w + "/red.aig"):
        h = open(w + "/red.aig", "rb").read(4000).split(b"\n")
        mxx, i, l, no, a = map(int, h[0].split()[1:6])
        if l == 0 and a == 0:
            return ("EQUAL", "scorr") if h[1].strip() == b"0" else ("DIFFER", "always")
    if "Property proved" in o:
        return "EQUAL", "pdr"
    x = re.search(r"was asserted in frame (\d+)", o)
    return ("DIFFER", x.group(1)) if x else ("OPEN", "")


def check(src, m, d, core, limit, chip):
    top, res = m["module"], []
    if chip or top == "project":
        top = re.search(r"^module (tt_um_\w+)", open(src + "/project.v", encoding="utf-8").read(), re.M).group(1)
    for par in PARAMS.get(top, [{}]):
        w = d + "/" + ("_".join(f"{k}{v}" for k, v in par.items()) or "m")
        shutil.rmtree(w, ignore_errors=True)
        t0 = time.time()
        try:
            prep(src, m, w)
            chp = "".join(f" -chparam {k} {v}" for k, v in par.items())
            key = (top, chp)                                   # the original's netlist is made once
            with LOCK:
                lk = GOLD.setdefault(key, [threading.Lock(), None])
            with lk[0]:
                if lk[1] is None:
                    lk[1] = flat(w, "a", top, chp, core)
            A, B = lk[1], flat(w, "b", top, chp, core)
            ffs = miter(w, A, B)
            yosys("read_json mit.json\nhierarchy -top mit\nopt -nodffe -nosdff\nsetundef -zero -init\nzinit -all\naigmap\nopt_clean\nwrite_aiger -zinit -symbols mit.aig\n", w, core, "aig")
            v, det = solve(w, core, limit)
            det = f"{det}; flip-flops {ffs[0]} and {ffs[1]}"
        except RuntimeError as e:
            v, det = "ERROR", str(e)
        if v in ("EQUAL", "DIFFER"):                           # keep the small files only
            for x in ("a", "b", "a.json", "b.json", "mit.json", "red.aig"):
                shutil.rmtree(f"{w}/{x}", ignore_errors=True) if os.path.isdir(f"{w}/{x}") else os.path.exists(f"{w}/{x}") and os.remove(f"{w}/{x}")
        res.append((par, v, det, time.time() - t0))
    return res


def main():
    ap = argparse.ArgumentParser()
    for a in ("src", "mutants", "ids", "work", "out", "cores"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--time", type=int, default=60)
    ap.add_argument("--chip", action="store_true")
    a = ap.parse_args()
    muts = {m["id"]: m for m in json.load(open(a.mutants, encoding="utf-8"))["mutants"]}
    ids = open(a.ids).read().split()
    done = {l.split("\t")[0] for l in open(a.out)} if os.path.exists(a.out) else set()
    ids = [i for i in ids if i not in done]
    free, cores = queue.Queue(), a.cores.split(",")
    for c in cores:
        free.put(c)

    def one(i):
        c = free.get()
        try:
            return i, check(os.path.abspath(a.src), muts[i], os.path.abspath(f"{a.work}/{i}"), c, a.time, a.chip)
        finally:
            free.put(c)

    with concurrent.futures.ThreadPoolExecutor(len(cores)) as ex, open(a.out, "a") as fh:
        for f in concurrent.futures.as_completed([ex.submit(one, i) for i in ids]):
            i, rs = f.result()
            for par, v, det, dt in rs:
                l = f"{i}\t{muts[i]['module']}\t{json.dumps(par)}\t{v}\t{det}\t{dt:.1f}"
                print(l, flush=True)
                fh.write(l + "\n")
                fh.flush()


main()
