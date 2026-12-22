# 칩 top 과 보드 wrapper 를 하드닝 없이 Yosys 로 펼쳐 미해결 셀, latch, 조합 루프, 다중 구동, 미구동을 FAIL 하는 구조 검사
"""Structural check of the chip top and the board wrappers, without hardening.

    python3 tools/struct_check.py [--tree <repo>] [--rev <git rev>] [--config asic,zcu104,zcu104_ext]
    python3 tools/struct_check.py --selftest      # each item's planted failure must FAIL

Configurations (the sources each build reads):
  asic        info.yaml source_files from src/, top_module of info.yaml (the SRAM macros are
              the port-only models of src/, as in the layout flow)
  zcu104      fpga/zcu104/build.tcl: src/*.v without RM_IHPSG13_*, fpga/common RM_*_fpga.v and
              pe_fpga_host.v, fpga/zcu104/zcu104_pe_top.v
  zcu104_ext  fpga/zcu104/build_ext.tcl: the same without pe_fpga_host.v, zcu104_pe_ext_top.v
The board configurations add tools/struct_stubs.v (UNISIM primitives and the generated VIO and
ILA cores, ports only: the approved blackboxes).

Items, each FAIL on its own:
  unresolved  hierarchy -check: a cell whose module is not in the sources (or a Yosys error)
  elab        Yosys stops on the design (for example a constant driving a cell output)
  latch       proc reports "Latch inferred", or a latch cell remains after proc
  check       every warning of the Yosys check pass after flatten and opt_clean: logic loops,
              multiple conflicting drivers, wires used without a driver; a warning is allowed
              only when a line of tools/struct_exceptions.txt (a regex, then the reason) matches it
STRUCT_CHECK PASS when every item of every configuration passes; exit 1 on FAIL, 2 on a tool
error. Yosys: YOSYS, default yowasp-yosys of 04_LOCAL_FLOW/venv (0.55).
Added 2026-11-26 after the review of 5cf765ee (Hermes msg_dd8e8763164c): tools/loop_check.py
read loops only, so a second driver or an undriven wire would have passed.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VENV_YOSYS = os.path.join(HERE, "..", "..", "..", "04_LOCAL_FLOW", "venv", "bin", "yowasp-yosys")
CONFIGS = ("asic", "zcu104", "zcu104_ext")


def yosys_bin():
    return os.environ.get("YOSYS") or (VENV_YOSYS if os.path.exists(VENV_YOSYS) else "yowasp-yosys")


def info(text):
    top = re.search(r'top_module:\s*"([^"]+)"', text).group(1)
    files = []
    for line in text.split("source_files:", 1)[1].splitlines()[1:]:
        m = re.match(r'\s*-\s*"([^"]+)"', line)
        if not m:
            if line.strip():
                break
            continue
        files.append(m.group(1))
    return top, files


class Tree:
    """Files of the work tree, or of one commit (git show)."""

    def __init__(self, root, rev=None):
        self.root, self.rev = root, rev

    def read(self, path):
        if self.rev:
            return subprocess.run(["git", "-C", self.root, "show", f"{self.rev}:{path}"], check=True,
                                  capture_output=True, text=True).stdout
        with open(os.path.join(self.root, path)) as f:
            return f.read()

    def ls(self, folder, pattern):
        if self.rev:
            out = subprocess.run(["git", "-C", self.root, "ls-tree", "--name-only", f"{self.rev}:{folder}"],
                                 check=True, capture_output=True, text=True).stdout.split()
        else:
            out = os.listdir(os.path.join(self.root, folder))
        return sorted(f"{folder}/{n}" for n in out if re.fullmatch(pattern, n))


def sources(tree, cfg):
    if cfg == "asic":
        top, files = info(tree.read("info.yaml"))
        return top, [f"src/{f}" for f in files]
    src = [p for p in tree.ls("src", r".*\.v") if "RM_IHPSG13_" not in p]
    common = ["fpga/common/RM_IHPSG13_1P_512x16_c2_bm_bist_fpga.v", "fpga/common/RM_IHPSG13_1P_1024x16_c2_bm_bist_fpga.v"]
    if cfg == "zcu104":
        return "zcu104_pe_top", src + common + ["fpga/common/pe_fpga_host.v", "fpga/zcu104/zcu104_pe_top.v"]
    return "zcu104_pe_ext_top", src + common + ["fpga/zcu104/zcu104_pe_ext_top.v"]


def exceptions(tree):
    try:
        text = tree.read("tools/struct_exceptions.txt")
    except (OSError, subprocess.CalledProcessError):
        return []
    out = []
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            out.append(re.compile(line.split("\t", 1)[0]))
    return out


def run_config(tree, cfg, edit=None):
    """Result {item: [problems]} or None on a tool error; edit(path, text) -> text plants a bug."""
    top, files = sources(tree, cfg)
    with tempfile.TemporaryDirectory() as d:
        names = []
        for p in files:
            text = tree.read(p)
            if edit:
                text = edit(p, text)
            n = os.path.basename(p)
            with open(os.path.join(d, n), "w") as f:
                f.write(text)
            names.append(n)
        if cfg != "asic":
            shutil.copy(os.path.join(HERE, "struct_stubs.v"), os.path.join(d, "struct_stubs.v"))
            with open(os.path.join(d, "host_script.hex"), "w") as f:   # made by the build (gen_script.py); content does not matter here
                f.write("00\n")
            names.append("struct_stubs.v")
        script = (f"read_verilog -sv {' '.join(names)}; hierarchy -check -top {top}; proc; "
                  "tee -o latches.txt select -list t:$dlatch t:$adlatch t:$dlatchsr t:$sr; "
                  "flatten; opt_clean; tee -o check.txt check")
        r = subprocess.run([yosys_bin(), "-p", script], cwd=d, capture_output=True, text=True)
        out = r.stdout + r.stderr
        res = {"unresolved": [], "elab": [], "latch": [], "check": []}
        if r.returncode != 0:
            err = [ln.strip() for ln in out.splitlines() if "ERROR" in ln]
            if not err:                      # the tool itself failed (not found, crashed)
                print("\n".join(out.splitlines()[-6:]))
                return None
            if any("is not part of the design" in ln or "not found" in ln.lower() for ln in err):
                res["unresolved"] = err[:5]
            else:                            # Yosys stops on the design: a driver conflict, a bad port
                res["elab"] = err[:5]
            return res
        res["latch"] = [ln.strip() for ln in out.splitlines() if re.match(r"\s*Latch inferred for signal", ln)]
        res["latch"] += [ln.strip() for ln in open(os.path.join(d, "latches.txt")) if ln.strip()]
        allow = exceptions(tree)
        for ln in open(os.path.join(d, "check.txt")):
            if ln.startswith("Warning:") and not any(a.search(ln) for a in allow):
                res["check"].append(ln.strip())
        return res


def show(cfg, res):
    bad = 0
    for item in ("unresolved", "elab", "latch", "check"):
        probs = res[item]
        bad += bool(probs)
        print(f"  {cfg:10s} {item:10s} {'FAIL' if probs else 'PASS'} ({len(probs)})")
        for p in probs[:6]:
            print(f"      {p[:200]}")
    return bad


def selftest(tree):
    """Each planted bug must make its item FAIL (asic configuration; the board ones share src)."""
    def sub(path_end, old, new):
        def edit(p, t):
            if p.endswith(path_end):
                assert t.count(old) == 1, (path_end, old)
                return t.replace(old, new)
            return t
        return edit
    cases = [
        ("loop", "check", sub("src/pe_pblock.v", "|| fr_rq || (eend && fr_lev)", "|| fr_rearm || (eend && fr_lev)")),
        ("constant driver", "elab", sub("src/project.v", "  assign su_xrd = ", "  assign su_xwe = 1'b0;\n  assign su_xrd = ")),
        ("second driver", "check", sub("src/project.v", "  assign su_xrd = ", "  assign su_xwe = su_frv;\n  assign su_xrd = ")),
        ("no driver", "check", sub("src/pe_pblock.v", "  assign st_req = s_push;", "")),
        ("latch", "latch", sub("src/pe_pblock.v", "  assign st_req = s_push;",
                               "  assign st_req = s_push;\n  reg lt_q;\n  always @* if (wr) lt_q = wdata[0];")),
        ("unresolved cell", "unresolved", sub("src/project.v", "  pe_sym u_sym (", "  pe_symx u_sym (")),
    ]
    ok = True
    for name, item, edit in cases:
        res = run_config(tree, "asic", edit)
        hit = res is not None and bool(res[item])
        ok &= hit
        print(f"SELFTEST {name:16s} -> {item}: {'caught' if hit else 'MISSED'}")
    res = run_config(tree, "zcu104", lambda p, t: t.replace("  BUFG u_bufg", "  BUFGX u_bufg") if p.endswith("zcu104_pe_top.v") else t)
    hit = res is not None and bool(res["unresolved"])
    ok &= hit
    print(f"SELFTEST {'board primitive':16s} -> unresolved: {'caught' if hit else 'MISSED'}")
    print(f"STRUCT_SELFTEST {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default=os.path.join(HERE, ".."))
    ap.add_argument("--rev")
    ap.add_argument("--config", default=",".join(CONFIGS))
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.rev and subprocess.run(["git", "-C", os.path.abspath(a.tree), "cat-file", "-e", f"{a.rev}^{{commit}}"],
                                capture_output=True).returncode:
        sys.exit(f"HISTORY_NEEDED: commit {a.rev} is not in this clone; the development history is in a private repository (docs/private_history_map.tsv gives its trees), so --rev works only on commits of this repository")
    tree = Tree(os.path.abspath(a.tree), a.rev)
    if a.selftest:
        return selftest(tree)
    bad, err = 0, False
    for cfg in a.config.split(","):
        res = run_config(tree, cfg)
        if res is None:
            print(f"  {cfg:10s} Yosys error")
            err = True
            continue
        bad += show(cfg, res)
    what = f"{a.rev or 'work tree'}, configurations {a.config}"
    if err:
        print(f"STRUCT_CHECK ERROR ({what})")
        return 2
    print(f"STRUCT_CHECK {'PASS' if not bad else f'FAIL ({bad} items)'} ({what})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
