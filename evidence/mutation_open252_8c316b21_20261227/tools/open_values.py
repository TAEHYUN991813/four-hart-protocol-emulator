#!/usr/bin/env python3
# 소스가 값을 정하지 않은 자리(x)가 레지스터나 핀에 닿는 일이 없음을 증명하는 도구 (step_equiv.py 의 두 검사를 같은 칩의 두 벌에 씀)
"""usage: open_values.py --src DIR --mutants FILE --work DIR --out TSV --core N [--time S] original|MUTANT ..      env OSS
One chip, two copies with the same inputs. Copy A is the netlist as step_equiv.py makes it: Yosys fills a value that the source leaves
open (x: a variable that a branch does not assign, a position beyond the end of a variable select) as it likes. In copy B every such bit
is a new free input, put in before any optimization (setundef -anyseq right after proc and flatten), so it may be anything in every
clock. The two checks of step_equiv.py, with no mask and no fact, then show that all registers, all words in the SRAM macros and all pins
of the two copies stay equal: an open value never matters.
EQUAL: proved. The row also gives the number of free bits and how many of them are left in the netlist of copy B."""
import argparse
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import step_equiv as T    # noqa: E402


def netlist(w, c, top, core, free):
    """The flow of step_equiv.flat; free: the open bits become $anyseq cells first."""
    bb = "".join(f"blackbox {x}\n" for x in T.BUFS if any(re.search(rf"^module {x}\b", open(f"{w}/{c}/{f}", encoding="utf-8").read(), re.M)
                                                         for f in os.listdir(f"{w}/{c}")))
    t = "b" if free else "a"
    T.yosys(f"read_verilog -sv -I{c} {c}/*.v\n{bb}hierarchy -top {top}\nproc\nflatten\n"
            + ("setundef -undriven -anyseq\ntee -q -o free.txt select -count t:$anyseq\n" if free else "")
            + "opt -full\nmemory -nomap\nmemory_map\nopt -full\n"
            + ("setundef -undriven -anyseq\n" if free else "setundef -undriven -zero\n")
            + "techmap\nopt -nodffe -nosdff\ndfflegalize -cell $_DFF_?_ x -cell $_DFF_???_ x -cell $_DLATCH_?_ x\nopt -nodffe -nosdff\n"
            f"opt_clean\nrename -top {top}\nwrite_json {t}.json\n", w, core, "flat_" + t)
    return json.load(open(f"{w}/{t}.json"))["modules"][top]


def expose(M):
    """Every bit of an $anyseq cell, and every x that is still a constant, becomes a bit of a new input port."""
    bits, n = [], 1 + max(b for v in M["netnames"].values() for b in v["bits"] if isinstance(b, int))
    n = max([n] + [b + 1 for v in M["cells"].values() for x in v["connections"].values() for b in x if isinstance(b, int)])
    for c in [c for c, v in M["cells"].items() if v["type"] == "$anyseq"]:
        bits += M["cells"].pop(c)["connections"]["Y"]
    for v in M["cells"].values():
        for p, x in v["connections"].items():
            for j, b in enumerate(x):
                if b in ("x", "z") and v["port_directions"][p] != "output":
                    x[j] = n
                    bits.append(n)
                    n += 1
    M["ports"]["open_value"] = {"direction": "input", "bits": bits}
    return len(bits)


def main():
    ap = argparse.ArgumentParser()
    for a in ("src", "mutants", "work", "out", "core"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--time", type=int, default=600)
    ap.add_argument("chips", nargs="+")
    a = ap.parse_args()
    muts = {m["id"]: m for m in json.load(open(a.mutants, encoding="utf-8"))["mutants"]}
    for name in a.chips:
        t0, w = time.time(), os.path.abspath(f"{a.work}/{name}")
        shutil.rmtree(w, ignore_errors=True)
        T.prep(os.path.abspath(a.src), None if name == "original" else muts[name], w, "v", {})
        try:
            top = re.search(r"^module (tt_um_\w+)", open(w + "/v/project.v", encoding="utf-8").read(), re.M).group(1)
            A, MB = T.Net(netlist(w, "v", top, a.core, False)), netlist(w, "v", top, a.core, True)
            left = expose(MB)
            det = [f"open values at the start: {open(w + '/free.txt').read().split()[0]} cells, left: {left} bits"]
            verdict = "EQUAL"
            for tag, base in (("base", True), ("step", False)):
                pos, n, _, _ = T.build(w, tag, A, T.Net(MB), base)
                ok, how = T.solve(w, tag, pos, a.core, a.time)
                det.append(f"{tag}: {len(pos)} differences, {how}")
                if not ok:
                    verdict = "NOT PROVED" if ok is False else "OPEN"
                    break
        except Exception as e:
            verdict, det = "ERROR", [f"{type(e).__name__}: {e}"[:300].replace("\n", " ")]
        l = f"{name}\t{verdict}\t{'; '.join(det)}\t{time.time() - t0:.0f}"
        print(l, flush=True)
        open(a.out, "a").write(l + "\n")


if __name__ == "__main__":
    main()
