# 원본 모듈과 변이 모듈을 나란히 두고 모든 flip-flop 과 출력이 언제나 같음(지정한 하나는 쓰이지 않는 때만 다름)을 k-induction 으로 증명하는 도구
"""usage: prove_masked.py <orig.v> <mutant.v> <module> <register>:<mask> <work dir> [--bmc N] [--outputs-only]

The two files are read as they are, without a source change. Yosys turns every flip-flop into an
output (expose; opt_clean first drops the temporaries of functions, which nothing reads), this script writes a top level with one copy of each and the same inputs, and
yosys-smtbmc with z3 proves in every clock after the first reset:
  - every output and every flip-flop is equal in the two copies, but for <register>;
  - <register> is equal, or <mask> holds. <mask> names a flip-flop that must be 0 (the same one
    in both copies): then the value of <register> is read by nothing that changes state or output.
The inputs are free in every clock; the only assumption is that the first clock is a reset.
Proved by k-induction (every k) after the base case (BMC from the reset).
--outputs-only: assert the outputs of the module alone (no flip-flop) and run only the BMC: the
search for an input sequence that shows a difference, used for the controls.
Prints one line: PROVED, COUNTEREXAMPLE <step> or a tool error; exit 0 only for the first."""
import json
import os
import re
import subprocess
import sys

args = [a for a in sys.argv[1:] if not a.startswith("--")]
orig, mut, mod, pair, work = args[:5]
bmc = int(sys.argv[sys.argv.index("--bmc") + 1]) if "--bmc" in sys.argv else 12
outputs_only = "--outputs-only" in sys.argv
if "--bmc" in sys.argv:
    args = args[:5]
reg, mask = pair.split(":")
YOSYS, SMTBMC = os.environ.get("YOSYS", "yosys"), os.environ.get("SMTBMC", "yosys-smtbmc")
os.makedirs(work, exist_ok=True)


def sh(cmd, log):
    with open(os.path.join(work, log), "w") as f:
        return subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT).returncode


def side(path, tag):
    il, js, ports = (os.path.join(work, tag + e) for e in (".il", ".json", ".ports.json"))
    if sh([YOSYS, "-p", f"read_verilog {path}; hierarchy -top {mod}; proc; opt_clean; write_json {ports}; "
                        f"expose -dff {mod}; opt_clean; rename {mod} {mod}_{tag}; write_json {js}; write_rtlil {il}"],
          tag + ".yosys.log"):
        sys.exit(f"YOSYS_ERR {tag}")
    get = lambda p, m: {n: (d["direction"], len(d["bits"])) for n, d in json.load(open(p))["modules"][m]["ports"].items()}
    return il, get(ports, mod), get(js, f"{mod}_{tag}")


ila, pa, xa = side(orig, "a")
ilb, pb, xb = side(mut, "b")
if xa != xb:
    sys.exit("PORTS_DIFFER")
outs = [n for n, (d, _) in xa.items() if d == "output"]
ports = [n for n, (d, _) in pa.items() if d == "output"]     # outputs of the module itself
regs = [n for n in outs if n not in ports]
inputs = [n for n, (d, _) in xa.items() if d == "input"]
rng = lambda n: f"[{xa[n][1] - 1}:0] "
v = ["module top (" + ", ".join(f"input wire {rng(n)}{n}" for n in inputs) + ");"]
for t in "ab":
    v += [f"  wire {rng(n)}{t}_{n};" for n in outs]
    v += [f"  {mod}_{t} {t} (" + ", ".join([f".{n}({n})" for n in inputs] + [f".{n}({t}_{n})" for n in outs]) + ");"]
v += ["  reg run = 1'b0;", "  always @(posedge clk) run <= 1'b1;",
      "  always @(*) if (!run) assume (!rst_n);", "  always @(posedge clk) if (run) begin"]
same = [n for n in (ports if outputs_only else outs) if n != reg]
v += [f"    assert (a_{n} == b_{n});" for n in same]
if not outputs_only:
    v += [f"    assert (a_{reg} == b_{reg} || a_{mask} == 0);"]
    # not vacuous: the two copies do differ in the register
    v += [f"    cover (a_{reg} != b_{reg});"]
v += ["  end", "endmodule"]
top = os.path.join(work, "top.sv")
open(top, "w").write("\n".join(v) + "\n")
smt = os.path.join(work, "top.smt2")
if sh([YOSYS, "-p", f"read_rtlil {ila}; read_rtlil {ilb}; read_verilog -formal {top}; prep -top top; flatten; "
                    f"async2sync; dffunmap; opt_clean; write_smt2 -wires {smt}"], "top.yosys.log"):
    sys.exit("YOSYS_ERR top")


def smtbmc(opts, log):
    sh([SMTBMC, "-s", "z3"] + opts + [smt], log)
    t = open(os.path.join(work, log)).read()
    step = re.findall(r"Checking (?:assertions|cover reachability) in step (\d+)", t)
    at = re.findall(r"Assert failed in \S+ (\S+)", t)
    return ("PASS" if "Status: PASSED" in t else "FAIL" if re.search(r"Status: FAILED|Status: failed", t) else "ERROR",
            step[-1] if step else "?", at, t)


what = f"{mod}: {len(ports)} outputs, {len(regs)} flip-flop signals of its own, {len(inputs)} free inputs"
base = smtbmc(["--presat", "-t", str(bmc)], "bmc.log")
if base[0] == "FAIL":
    lines = open(top).read().split("\n")
    m = re.findall(r"top\.sv:(\d+)", " ".join(base[2])) or re.findall(r"top\.sv:(\d+)", base[3])
    print(f"COUNTEREXAMPLE {what}; from reset at step {base[1]}: {lines[int(m[0]) - 1].strip() if m else base[2]}")
    sys.exit(1)
if base[0] != "PASS":
    sys.exit("TOOL_ERROR bmc")
if outputs_only:
    print(f"NO_COUNTEREXAMPLE {what}; outputs alone, {bmc} steps from reset")
    sys.exit(0)
ind = smtbmc(["-i", "-t", "3"], "induction.log")
cov = smtbmc(["-c", "-t", str(bmc)], "cover.log")
if ind[0] != "PASS":
    print(f"NOT_INDUCTIVE {what}")
    sys.exit(1)
k = re.findall(r"Trying induction in step (\d+)", ind[3])
print(f"PROVED {what}; {len(same)} signals equal, {reg} equal or {mask} = 0; k-induction (length 3, closed at step "
      f"{k[-1] if k else '?'}), base case {bmc} steps from reset; the two copies do differ in {reg} "
      f"(cover {'reached' if cov[0] == 'PASS' else 'NOT reached'} within {bmc} steps)")
sys.exit(0 if cov[0] == "PASS" else 1)
