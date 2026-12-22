#!/usr/bin/env python3
# 살아남은 변이 모듈을 원본 칩 옆에 그림자 instance 로 붙여 출력이 원본과 갈라지는 시험 케이스를 찾는 생성기
"""Shadow instances: which test cases can a mutant possibly fail?

For a mutant of module M, every instance P of M in the chip gets a shadow: an instance
of the mutated copy of M (renamed M__<id>) whose inputs are the nets of P (by
hierarchical reference) and whose outputs are compared with the outputs of P. The
chip itself is the unmodified design, so the test runs exactly as on the original.

If the outputs of every shadow of a mutant equal those of the original instances for
the whole of a test case, the mutant cannot fail that case: replacing P by the mutated
copy hands the rest of the chip the same values at every time, so the test bench sees
the same chip and does the same thing (the tests are deterministic, their random
generators are seeded). Every compared signal is a function of flip-flops only, so it
changes only at clock edges; the comparison is made 5 ns after every rising and falling
edge, which sees every settled value and none of the event ordering inside a time step.

Two levels: "module" shadows one mutated module per instance (cheap); "chip" shadows
the whole chip with the mutant inside and compares the chip's pins (precise: exactly
what the test bench sees). A case where the chip shadow differs is then run for real
with the mutant in place.

Signals that tests read by hierarchical name are compared too (u_core.slot).

Many mutants share one simulation: the shadows are independent of one another, so one
run of a case answers for all of them.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vparse import Parser  # noqa: E402

FILES = ["project.v", "pe_core.v", "pe_hart_regs.v", "pe_ffmem.v", "pe_progmem.v", "pe_fifo.v",
         "pe_capture.v", "pe_hostif.v", "pe_pel.v"]
TOP = "tt_um_taehyun9999_protocol_emulator"
SHORT = {TOP: "project"}
ROOT = "tb.user_project"
# Internal signals read by tests through hierarchical names, per module: relative path
# from an instance of the module.
READ_BY_TESTS = {"pe_core": ["slot"], TOP: ["u_core.slot"]}


def design(src_dir):
    """{module: {"ports": [...], "instances": [...], "file": f}}"""
    mods = {}
    for f in FILES:
        with open(os.path.join(src_dir, f), encoding="utf8") as fh:
            for m in Parser(fh.read()).parse():
                m["file"] = f
                mods[m["name"]] = m
    return mods


def parse_params(text):
    return {k: int(v) for k, v in re.findall(r"\.(\w+)\s*\(\s*(\d+)\s*\)", text)}


def instances(mods):
    """{module: [(hierarchical path, params dict)]} for every instance below tb."""
    out = {}

    def walk(name, path, params):
        out.setdefault(name, []).append((path, params))
        for mtype, inst, ptext in mods[name]["instances"]:
            if mtype in mods:
                walk(mtype, f"{path}.{inst}", parse_params(ptext))

    walk(TOP, ROOT, {})
    return out


def width(rng, params):
    """Bit width of a range text such as [ABITS-1:0] under the given parameters."""
    if not rng:
        return 1
    expr = rng.strip()[1:-1]
    for k, v in params.items():
        expr = re.sub(rf"\b{k}\b", str(v), expr)
    hi, lo = expr.split(":")
    if not re.fullmatch(r"[\d\s+\-*()]+", hi + lo):
        raise ValueError(f"cannot size {rng} with {params}")
    return abs(eval(hi) - eval(lo)) + 1  # noqa: S307 - digits and + - * only


def module_name(mod_short):
    return TOP if mod_short == "project" else mod_short


def renamed_copy(text, mod, new):
    out, n = re.subn(rf"\bmodule\s+{mod}\b", f"module {new}", text, count=1)
    if n != 1:
        raise ValueError(f"module {mod} not found")
    return out


# Behavioural SRAM models (program memory, deep capture memory): their arrays are not
# flip-flops, so the convergence check compares them word by word.
SRAM_STATE = ["u_prog.u_sram.i_SRAM_1P_behavioral_bm_bist",
              "u_capmem.u_sram.i_SRAM_1P_behavioral_bm_bist"]


def chip_state(src_dir, work):
    """Hierarchical names (below the chip) of every flip-flop of the chip, from Yosys."""
    import shutil
    import subprocess
    d = os.path.join(work, "ffs")
    os.makedirs(d, exist_ok=True)
    for f in FILES + ["RM_IHPSG13_1P_512x16_c2_bm_bist.v"]:
        shutil.copy2(os.path.join(src_dir, f), d)
    yosys = os.environ.get("MUT_YOSYS", os.path.join(HERE, "..", "..", "..", "..", "04_LOCAL_FLOW",
                                                     "venv", "bin", "yowasp-yosys"))
    files = " ".join(FILES + ["RM_IHPSG13_1P_512x16_c2_bm_bist.v"])
    subprocess.run([yosys, "-q", "-p", f"read_verilog -sv {files}; hierarchy -top {TOP}; proc; flatten; "
                    "tee -q -o ffs.txt select -list t:$*ff* %co:+[Q] w:* %i"], cwd=d, check=True)
    with open(os.path.join(d, "ffs.txt"), encoding="utf8") as fh:
        names = [ln.strip().split("/", 1)[1] for ln in fh if "/" in ln]
    return [n for n in names if "$" not in n]


def suffix_all(text, names, k):
    """Rename the module defined in text and every instance of a design module."""
    for n in names:
        text = re.sub(rf"\bmodule\s+{n}\b", f"module {n}__{k}", text)
        text = re.sub(rf"(?m)^(\s*){n}(\s+(?:#|\w+\s*\())", rf"\g<1>{n}__{k}\2", text)
    return text


def chip_level(m, level, chip_ids=()):
    """Level of one mutant's shadow: "mixed" gives a chip shadow to a top-level mutant
    (its module is the chip; one in the rst_n branch converges) and a module shadow to
    the others, reset-branch mutants included: a module copy is cheap even when it never
    converges, and outputs that never differ are all the argument needs. chip_ids also get
    chip shadows in "mixed": reset values that the design rewrites soon after the reset,
    whose module outputs differ during the reset but whose chip copy converges at once."""
    if level == "mixed":
        return m["module"] == "project" or m["id"] in chip_ids
    return level == "chip"


def build(mutants, mut_texts, src_dir, out_dir, level="module", chip_ids=()):
    """Write the shadow sources for the mutants to out_dir; return the file list.

    level "module": a shadow of each instance of the mutated module, compared at the
    module's outputs. level "chip": a shadow of the whole chip with the mutant inside,
    compared at the chip's outputs. level "mixed": per mutant, see chip_level(). A shadow is
    frozen (inputs held at 0) once it has differed, so it costs nothing for the rest of the
    test case. A copy with a mutant inside the rst_n branch is also frozen once its whole
    state equals the original's (converged), at either level.

    mut_texts: {mutant id: mutated text of the mutant's file}."""
    mods = design(src_dir)
    insts = instances(mods)
    os.makedirs(out_dir, exist_ok=True)
    files = []
    state = chip_state(src_dir, out_dir) if any(m.get("reset") for m in mutants) else []
    conv = []      # chip copies that may converge: (k, id, shadow name)
    conv_mod = []  # module copies that may converge: (k, id, [(shadow name, instance path)])
    lines = ["`timescale 1ns / 1ps", "`default_nettype none", "module mutshadow;"]
    checks = []
    for m in mutants:
        mod = module_name(m["module"])
        k = re.sub(r"\W", "_", m["id"])
        if chip_level(m, level, chip_ids):
            for f in FILES:
                if f == m["file"]:
                    text = mut_texts[m["id"]]
                else:
                    with open(os.path.join(src_dir, f), encoding="utf8") as fh:
                        text = fh.read()
                path = os.path.join(out_dir, f"{k}__{f}")
                with open(path, "w", encoding="utf8") as fh:
                    fh.write(suffix_all(text, list(mods), k))
                files.append(path)
            targets = [(TOP, ROOT, {})]
        else:
            path = os.path.join(out_dir, f"{mod}__{k}.v")
            with open(path, "w", encoding="utf8") as fh:
                fh.write(renamed_copy(mut_texts[m["id"]], mod, f"{mod}__{k}"))
            files.append(path)
            targets = [(mod, ipath, params) for ipath, params in insts[mod]]
        lines.append(f"  reg f_{k} = 1'b0;")
        diffs = []
        for n, (tmod, ipath, params) in enumerate(targets):
            sname = f"s_{k}_{n}"
            conns = []
            for direction, _signed, rng, port in mods[tmod]["ports"]:
                w = width(rng, params)
                if direction == "input":
                    conns.append(f".{port}(f_{k} ? {w}'d0 : {ipath}.{port})")
                else:
                    lines.append(f"  wire [{w - 1}:0] {sname}_{port};")
                    conns.append(f".{port}({sname}_{port})")
                    diffs.append(f"({sname}_{port} !== {ipath}.{port})")
            ptext = ", ".join(f".{a}({b})" for a, b in params.items())
            lines.append(f"  {tmod}__{k} {'#(' + ptext + ') ' if ptext else ''}{sname} ({', '.join(conns)});")
            for sig in READ_BY_TESTS.get(tmod, []):
                diffs.append(f"({sname}.{sig} !== {ipath}.{sig})")
        checks.append((k, m["id"], diffs))
        if chip_level(m, level, chip_ids) and m.get("reset"):
            conv.append((k, m["id"], f"s_{k}_0"))
        elif m.get("reset") and mod != "pe_progmem":
            conv_mod.append((k, m["id"], [(f"s_{k}_{n}", ipath) for n, (_t, ipath, _p) in enumerate(targets)]))
    # Every module output and every compared signal is a function of flip-flops only (all
    # chip inputs pass a register first, and rst_n moves on a rising clock edge), so they
    # change only at clock edges. Comparing 5 ns after each edge sees every value.
    lines.append(f"  always @(posedge {ROOT}.clk or negedge {ROOT}.clk) begin")
    lines.append("    #5;")
    for k, mid, diffs in checks:
        lines += [
            f"    if (!f_{k} && ({' || '.join(diffs)})) begin",
            f"      f_{k} = 1'b1;",
            f"      $display(\"MUTINF {mid} %0t\", $time);",
            "      $fflush;",
            "    end",
        ]
    lines.append("  end")
    if conv or conv_mod:
        # A mutant inside the rst_n branch has the original's logic once reset is
        # released. When the whole state of its chip copy (every flip-flop and the
        # SRAM) equals the original's and no pin has differed, the rest of the case is
        # identical, so the copy is frozen as "converged". A later reset assertion
        # counts as a difference (the mutated branch would act again).
        lines += ["  integer cj;", "  reg ceq;", "  reg [3:0] ccnt = 4'd0;",
                  f"  always @(posedge {ROOT}.clk) begin", "    #5;", "    ccnt = ccnt + 4'd1;",
                  f"    if (ccnt == 4'd0 && {ROOT}.rst_n === 1'b1) begin"]
        for k, mid, sname in conv:
            terms = " && ".join(f"({sname}.{n} === {ROOT}.{n})" for n in state)
            terms += "".join(f" && ({sname}.{s}.dr_r === {ROOT}.{s}.dr_r)" for s in SRAM_STATE)
            lines += [
                f"      if (!f_{k}) begin",
                f"        ceq = {terms};",
                "        for (cj = 0; cj < 512; cj = cj + 1)",
            ]
            lines += [f"          if ({sname}.{s}.memory[cj] !== {ROOT}.{s}.memory[cj]) ceq = 1'b0;"
                      for s in SRAM_STATE]
            lines += [
                "        if (ceq) begin",
                f"          f_{k} = 1'b1;",
                f"          c_{k} = 1'b1;",
                f"          $display(\"MUTCONV {mid} %0t\", $time);",
                "          $fflush;",
                "        end",
                "      end",
            ]
        # The same for a module copy: every flip-flop of each instance equal, outputs
        # never different so far.
        for k, mid, pairs in conv_mod:
            terms = []
            for sname, ipath in pairs:
                pre = ipath[len(ROOT) + 1:] + "."
                terms += [f"({sname}.{n[len(pre):]} === {ipath}.{n[len(pre):]})"
                          for n in state if n.startswith(pre)]
            lines += [
                f"      if (!f_{k} && {' && '.join(terms) or '1'}) begin",
                f"        f_{k} = 1'b1;",
                f"        c_{k} = 1'b1;",
                f"        $display(\"MUTCONV {mid} %0t\", $time);",
                "        $fflush;",
                "      end",
            ]
        lines += ["    end", "  end"]
        for k, mid, _ in conv + conv_mod:
            lines.insert(3, f"  reg c_{k} = 1'b0;")
            lines += [f"  always @(negedge {ROOT}.rst_n) if (c_{k}) begin",
                      f"    $display(\"MUTINF {mid} %0t\", $time);",
                      "    $fflush;",
                      "  end"]
    lines.append("endmodule")
    top = os.path.join(out_dir, "mutshadow.v")
    with open(top, "w", encoding="utf8") as fh:
        fh.write("\n".join(lines) + "\n")
    return files + [top]


def diverged(log_text):
    return set(re.findall(r"^\s*MUTINF (\S+) ", log_text, re.M))


def converged(log_text):
    return set(re.findall(r"^\s*MUTCONV (\S+) ", log_text, re.M))
