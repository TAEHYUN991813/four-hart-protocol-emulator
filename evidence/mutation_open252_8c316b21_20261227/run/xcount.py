# step_equiv.py 가 견준 넷리스트마다 값이 정해지지 않은(x, z) 비트와 아무도 몰지 않는 넷의 수를 세는 스크립트 (정리 앞, setundef 바로 앞, 끝)
"""usage: OSS=.. xcount.py OUT.tsv CORE WORKDIR ..      WORKDIR = work folder of one mutant (it holds b/ = the mutant's source, b.json = its netlist;
the folder that also holds a/ and a.json gives the original). One row for each netlist and stage:
  start   after reading, proc and flatten, before any optimization
  undef   where the tool calls "setundef -undriven -zero" (after opt -full and the memories)
  end     the netlist that the proof uses
columns: x or z constants at inputs of cells, the same at output pins, nets without a driver that a cell reads, the same at output pins."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from step_equiv import BUFS    # noqa: E402


def count(f):
    M = json.load(open(f))["modules"]
    M = next((v for v in M.values() if v.get("attributes", {}).get("top")), None) or max(M.values(), key=lambda v: len(v["cells"]))
    drv = {b for v in M["ports"].values() if v["direction"] != "output" for b in v["bits"]}
    for v in M["cells"].values():
        drv |= {b for p, x in v["connections"].items() if v["port_directions"][p] != "input" for b in x}
    ci = [b for v in M["cells"].values() for p, x in v["connections"].items() if v["port_directions"][p] != "output" for b in x]
    po = [b for v in M["ports"].values() if v["direction"] == "output" for b in v["bits"]]
    bad = lambda x: sum(b in ("x", "z") for b in x)
    und = lambda x: len({b for b in x if isinstance(b, int) and b not in drv})
    return bad(ci), bad(po), und(ci), und(po), len(M["cells"])


out, core = open(sys.argv[1], "a"), sys.argv[2]
for w in sys.argv[3:]:
    for c in ("a", "b"):
        if not os.path.isdir(f"{w}/{c}"):
            continue
        v = "".join(open(f"{w}/{c}/{f}", encoding="utf-8").read() for f in sorted(os.listdir(f"{w}/{c}")) if f.endswith(".v"))
        top = re.search(r"^module (tt_um_\w+)", v, re.M).group(1)
        bb = "".join(f"blackbox {x}\n" for x in BUFS if re.search(rf"^module {x}\b", v, re.M))
        open(f"{w}/x_{c}.ys", "w").write(f"read_verilog -sv -I{c} {c}/*.v\n{bb}hierarchy -top {top}\nproc\nflatten\nwrite_json x_{c}_start.json\n"
                                         f"opt -full\nmemory -nomap\nmemory_map\nopt -full\nwrite_json x_{c}_undef.json\n")
        subprocess.run(["taskset", "-c", core, "nice", "-n", "19", os.environ["OSS"] + "/bin/yosys", "-q", "-l", f"x_{c}.log", "-s", f"x_{c}.ys"],
                       cwd=w, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for stage, f in (("start", f"{w}/x_{c}_start.json"), ("undef", f"{w}/x_{c}_undef.json"), ("end", f"{w}/{c}.json")):
            print("original" if c == "a" else os.path.basename(w.rstrip("/")), stage, *count(f), sep="\t", file=out, flush=True)
        for s in ("start", "undef"):
            os.remove(f"{w}/x_{c}_{s}.json")
