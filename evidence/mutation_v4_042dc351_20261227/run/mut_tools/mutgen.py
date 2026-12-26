#!/usr/bin/env python3
# src/*.v 에서 소스 수준 연산자 변이 후보를 뽑고 모듈별 상한으로 표본을 골라 목록을 쓰는 생성기
"""Generate source-level mutants of the RTL in src/.

Every mutant is one small text edit of one file (see docs/mutation.md for the operator
list and the rules). The generator never writes into src/: it writes a JSON list of
edits, and the runner applies one edit to a private copy of src/ per mutant.

Usage:
    mutgen.py [--src DIR] [--out FILE] [--seed N] [--cap MODULE=N ...] [--count-only]
              [--lines FILE]
"""

import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vparse import Parser  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))

# Files simulated by test/Makefile (PROJECT_SOURCES). The SRAM blackbox stub in src/ is
# not simulated (the PDK model is) and has no logic.
FILES = ["project.v", "pe_core.v", "pe_hart_regs.v", "pe_ffmem.v", "pe_rf.v", "pe_shm.v",
         "pe_progmem.v", "pe_progmem1k.v", "pe_fifo.v", "pe_capture.v", "pe_hostif.v",
         "pe_pel.v",
         "pe_tickgen.v", "pe_dly.v", "pe_dbg.v", "pe_mbist.v", "pe_mbist_col.v", "pe_pblock.v", "pe_pad.v",
         "pe_pulse.v", "pe_frule.v", "pe_sym.v"]

# Code that exists only in the RTL simulation model or only in the hardened design: the
# delay cells of pe_dly.v (`ifdef PE_DLY_CELLS) and their RTL model (`else, `ifndef
# SYNTHESIS: a delay and its test-written tap time). It is parsed with SYNTHESIS defined
# so the model's initial block and delayed assignment are left out, and no candidate may
# edit a line inside such a conditional: the chip and its simulation share only the rest.
DEFINES = {"pe_dly.v": ("SYNTHESIS",)}
MODEL_MACROS = {"PE_DLY_CELLS", "SYNTHESIS"}


def file_candidates(path, text):
    """Every candidate of one source file (DEFINES, without the MODEL_MACROS lines)."""
    f = os.path.basename(path)
    cands = Gen(path, text, Parser(text, DEFINES.get(f, ()))).run()
    model = model_lines(text)
    return [c for c in cands if not any(text.count("\n", 0, e[0]) + 1 in model for e in c["edits"])]


def model_lines(text):
    """Line numbers inside a conditional block that tests one of MODEL_MACROS."""
    out, stack = set(), []
    for n, ln in enumerate(text.splitlines(), 1):
        w = ln.split()
        d = w[0] if w else ""
        if d in ("`ifdef", "`ifndef"):
            stack.append(len(w) > 1 and w[1] in MODEL_MACROS)
        elif d == "`elsif" and len(w) > 1 and w[1] in MODEL_MACROS:
            stack[-1] = True
        if any(stack):
            out.add(n)
        if d == "`endif":
            stack.pop()
    return out

SHORT = {"tt_um_taehyun9999_protocol_emulator": "project"}

# Default sample size per module (all candidates when there are fewer).
DEFAULT_CAPS = {
    "pe_core": 90, "pe_hostif": 70, "project": 50, "pe_eth_rx": 60, "pe_pel": 60,
    "pe_eth_tx": 50, "pe_capture": 40, "pe_fifo": 30, "pe_hart_regs": 20,
    "pe_ffmem": 10, "pe_progmem": 10,
}

BINARY_REPL = {
    "&&": ("||", "LOR"), "||": ("&&", "LOR"),
    "&": ("|", "BOR"), "|": ("&", "BOR"), "^": ("|", "BOR"),
    "+": ("-", "AOR"), "-": ("+", "AOR"),
    "==": ("!=", "ROR"), "!=": ("==", "ROR"),
    "<": ("<=", "ROR"), "<=": ("<", "ROR"), ">": (">=", "ROR"), ">=": (">", "ROR"),
    "<<": (">>", "SOR"), ">>": ("<<", "SOR"), ">>>": (">>", "SOR"),
}


def parse_num(text):
    """(width or None, signed, base letter, value, digits text) of a literal."""
    if "'" not in text:
        return None, False, None, int(text.replace("_", "")), text
    w, rest = text.split("'", 1)
    signed = rest[0] in "sS"
    if signed:
        rest = rest[1:]
    base = rest[0]
    digits = rest[1:].replace("_", "")
    radix = {"b": 2, "o": 8, "d": 10, "h": 16}[base.lower()]
    if any(c in digits for c in "xXzZ?"):
        return None, signed, base, None, digits
    return (int(w) if w else None), signed, base, int(digits, radix), digits


def fmt_num(text, value):
    w, rest = text.split("'", 1)
    signed = rest[0] in "sS"
    pre = w + "'" + (rest[0] if signed else "")
    base = rest[1] if signed else rest[0]
    digits = (rest[2:] if signed else rest[1:]).replace("_", "")
    radix = {"b": 2, "o": 8, "d": 10, "h": 16}[base.lower()]
    if radix == 10:
        body = str(value)
    else:
        body = format(value, {2: "b", 8: "o", 16: "x"}[radix]).rjust(len(digits), "0")
        if any(c.isupper() for c in digits):
            body = body.upper()
    return pre + base + body


def strip_paren(node):
    while node.kind == "paren":
        node = node.kids[0]
    return node


class Gen:
    def __init__(self, path, text, parser):
        self.path, self.text, self.p = path, text, parser
        self.cands = []

    def span(self, node):
        return self.p.t[node.start].start, self.p.t[node.end - 1].end

    def add(self, mod, op, edits, where, desc):
        first = min(e[0] for e in edits)
        line = self.text.count("\n", 0, first) + 1
        self.cands.append({"module": mod, "file": os.path.basename(self.path), "line": line,
                           "op": op, "edits": edits, "where": where, "desc": desc,
                           "reset": self.in_reset,
                           # the text each edit replaces: mutrun.apply_mutant refuses a mutant
                           # whose file no longer has it there
                           "olds": [self.text[s:e] for s, e, _ in edits]})

    def const(self, mod, node, where, index_ctx):
        tok = node.tok
        width, signed, base, value, _ = parse_num(tok.text)
        if value is None:
            return
        s, e = tok.start, tok.end
        if base is None:
            # unsized decimal: a bit index, part-select width or replication count
            new = value - 1 if value > 0 else value + 1
            self.add(mod, "IDX", [(s, e, str(new))], where, f"{tok.text} -> {new}")
            return
        if width is None:
            return
        if width == 1:
            new = fmt_num(tok.text, value ^ 1)
            self.add(mod, "CONST", [(s, e, new)], where, f"{tok.text} -> {new}")
            return
        mask = (1 << width) - 1
        for delta in (+1, -1):
            new = fmt_num(tok.text, (value + delta) & mask)
            self.add(mod, "CONST", [(s, e, new)], where, f"{tok.text} -> {new}")

    def cond_neg(self, mod, node, where):
        core = strip_paren(node)
        # Negating !x is the UOD mutant of the same !, negating a == b the ROR mutant.
        if core.kind == "unary" and core.op == "!":
            return
        if core.kind == "binary" and core.op in ("==", "!="):
            return
        s, e = self.span(node)
        self.add(mod, "COND", [(s, s, "!("), (e, e, ")")], where,
                 f"({self.text[s:e]}) -> !({self.text[s:e]})")

    def expr(self, mod, root, where):
        stack = [(root, False)]
        while stack:
            node, in_index = stack.pop()
            if node.kind == "binary" and node.op in BINARY_REPL:
                new, op = BINARY_REPL[node.op]
                t = node.tok
                self.add(mod, op, [(t.start, t.end, new)], where, f"{node.op} -> {new}")
            elif node.kind == "unary" and node.op in ("!", "~"):
                t = node.tok
                self.add(mod, "UOD", [(t.start, t.end, "")], where, f"drop {node.op}")
            elif node.kind == "unary" and node.op in ("|", "&"):
                t = node.tok
                new = "&" if node.op == "|" else "|"
                self.add(mod, "BOR", [(t.start, t.end, new)], where, f"reduction {node.op} -> {new}")
            elif node.kind == "ternary":
                self.cond_neg(mod, node.kids[0], where + " ?:")
            elif node.kind == "num":
                self.const(mod, node, where, in_index)
            for k_i, k in enumerate(node.kids):
                idx = in_index or (node.kind in ("select",) and k_i > 0) or (node.kind == "repl" and k_i == 0)
                stack.append((k, idx))

    def run(self):
        for m in self.p.parse():
            mod = SHORT.get(m["name"], m["name"])
            for s in m["sites"]:
                ctx = s["ctx"]
                self.in_reset = s["reset"]  # inside the rst_n branch: acts only during reset
                if ctx == "expr":
                    self.expr(mod, s["node"], s["where"])
                elif ctx == "cond":
                    self.cond_neg(mod, s["node"], s["where"])
                    self.expr(mod, s["node"], s["where"])
                elif ctx in ("label", "param"):
                    if s["node"].kind == "num":
                        self.const(mod, s["node"], s["where"], False)
                elif ctx == "stmt":
                    a = self.p.t[s["first"]].start
                    b = self.p.t[s["last"] - 1].end
                    self.add(mod, "SDL", [(a, b, ";")], s["where"],
                             f"delete '{' '.join(self.text[a:b].split())}'")
        return self.cands


def sample(cands, cap, rng):
    """Spread the sample over source lines and operators: shuffle the lines, then visit
    them round-robin and take from each line the candidate whose operator has been
    taken least often so far in this module (ties at random), until the cap."""
    by_line = {}
    for c in cands:
        by_line.setdefault(c["line"], []).append(c)
    lines = sorted(by_line)
    rng.shuffle(lines)
    for ln in lines:
        rng.shuffle(by_line[ln])
    used = {}
    out = []
    while len(out) < cap and any(by_line[ln] for ln in lines):
        for ln in lines:
            if by_line[ln] and len(out) < cap:
                pool = by_line[ln]
                best = min(range(len(pool)), key=lambda k: used.get(pool[k]["op"], 0))
                c = pool.pop(best)
                used[c["op"]] = used.get(c["op"], 0) + 1
                out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=os.path.join(REPO, "src"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cap", action="append", default=[], help="MODULE=N, overrides the default cap")
    ap.add_argument("--count-only", action="store_true")
    ap.add_argument("--lines", default=None,
                    help="JSON {file: [line, ...]}: keep only the candidates whose edits all lie "
                         "on these lines of these files (a sample of the lines a revision changed)")
    a = ap.parse_args()

    caps = dict(DEFAULT_CAPS)
    for c in a.cap:
        k, v = c.split("=")
        caps[k] = int(v)

    keep = None
    if a.lines:
        with open(a.lines, encoding="utf8") as fh:
            keep = json.load(fh)
    all_cands = []
    for f in FILES:
        path = os.path.join(a.src, f)
        if not os.path.exists(path):  # an older RTL (a sample carried over) lacks the int4/int5 files
            continue
        with open(path, encoding="utf8") as fh:
            text = fh.read()
        cands = file_candidates(path, text)
        if keep is not None:
            lines = set(keep.get(f, ()))
            cands = [c for c in cands
                     if all(text.count("\n", 0, e[0]) + 1 in lines for e in c["edits"])]
        all_cands += cands

    # Ties broken by name: a set's order changes with Python's hash seed.
    mods = sorted({c["module"] for c in all_cands},
                  key=lambda m: (-sum(c["module"] == m for c in all_cands), m))
    rng = random.Random(a.seed)
    chosen = []
    print(f"{'module':<14}{'candidates':>11}{'cap':>6}{'sampled':>9}")
    for m in mods:
        cm = [c for c in all_cands if c["module"] == m]
        pick = sample(cm, caps.get(m, 30), rng)
        # Ids follow the pick order, so a smaller cap gives a prefix of the same mutants.
        for n, c in enumerate(pick):
            c["id"] = f"{m}_{n:03d}"
            c["rank"] = (n + 0.5) / len(pick)
        chosen += pick
        print(f"{m:<14}{len(cm):>11}{caps.get(m, 30):>6}{len(pick):>9}")
    print(f"{'total':<14}{len(all_cands):>11}{'':>6}{len(chosen):>9}")
    ops = {}
    for c in chosen:
        ops[c["op"]] = ops.get(c["op"], 0) + 1
    print("operators:", ", ".join(f"{k} {v}" for k, v in sorted(ops.items())))
    if a.count_only or not a.out:
        return
    # Interleave the modules, so any prefix of the list is a proportional sample.
    chosen.sort(key=lambda c: (c["rank"], c["id"]))
    with open(a.out, "w", encoding="utf8") as fh:
        json.dump({"seed": a.seed, "caps": caps, "mutants": chosen}, fh, indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
