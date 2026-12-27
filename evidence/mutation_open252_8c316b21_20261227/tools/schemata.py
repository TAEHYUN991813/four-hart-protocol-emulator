# 변이 여러 개를 한 소스에 함께 넣고 번호(`MUT_SEL)로 하나만 켜는 회로 사본을 만드는 생성기
"""usage: schemata.py --mutants FILE --ids FILE --src DIR --out DIR --tools DIR
Every edit is switched by the number MUT_SEL (a macro: the path of a 9-bit value that does not
change during a run; 0 = the original). The original text stays in its place, so with 0 the source
is the original. Where a mutant sits is found by mutinf.classify of the campaign's tools:
- in a statement: begin if (`MUT_SEL == k) <edited statement> else <statement> end
- in a continuous assignment to a plain name: two wires with the declared range and sign of that
  name take the original and the edited expression, and the assignment takes one of the two. So each
  expression keeps its own width (one ?: over both would widen them to a common one).
- in a connection of an input port: the same with two wires of the port's width.
- in a connection of an output or inout port: not possible in one source (the edit moves a driver);
  such a mutant is listed in not_in_one_build.txt and needs a build of its own.
Writes OUT/*.v and OUT/ids.tsv (number, mutant, kind)."""
import argparse
import json
import os
import shutil
import sys


def main():
    ap = argparse.ArgumentParser()
    for a in ("mutants", "ids", "src", "out", "tools", "base-tools"):
        ap.add_argument("--" + a, required=True)
    a = ap.parse_args()
    sys.dont_write_bytecode = True
    sys.path[:0] = [a.tools, a.base_tools]
    import mutinf
    from vparse import Parser

    muts = {m["id"]: m for m in json.load(open(a.mutants, encoding="utf-8"))["mutants"]}
    ids = open(a.ids).read().split()
    text, mods, ports = {}, {}, {}
    for f in mutinf.FILES + mutinf.STUBS:
        text[f] = open(os.path.join(a.src, f), encoding="utf-8", newline="").read()
        p = Parser(text[f], mutinf.DEFINES.get(f, ()))
        mods[f] = p.parse()
        for m in mods[f]:
            m["tok"] = p.t
            ports[m["name"]] = m["ports"]
    shutil.copytree(a.src, a.out, dirs_exist_ok=True)

    stmts, exprs, tail, rows, alone = {}, {}, {}, [], []
    for n, i in enumerate(ids, 1):
        m = muts[i]
        f, c = m["file"], mutinf.classify(text[m["file"]], mods[m["file"]], m, ports)
        kind, mod = c[0], c[1]
        for (s, e, _), old in zip(m["edits"], m.get("olds", [text[f][s:e] for s, e, _ in m["edits"]])):
            assert text[f][s:e] == old, i
        if kind == "always":
            alone.append((n, i, c[2]))
            continue
        if kind == "port":
            t = mod["tok"]
            s0, e0 = c[3]
            site = next(s for s in mod["sites"] if s["ctx"] == "expr" and "." in s["where"]
                        and (t[s["node"].start].start, t[s["node"].end - 1].end) == (s0, e0))
            inst, port = site["where"].split(".", 1)
            typ = next(x[0] for x in mod["instances"] if x[1] == inst)
            if next(x[0] for x in ports[typ] if x[3] == port) != "input":
                alone.append((n, i, f"connection of an output port of {typ}"))
                continue
        a0, b0 = c[-1] if kind != "proc" else c[2]
        new = mutinf.apply(text[f][a0:b0], [(s - a0, e - a0, x) for s, e, x in m["edits"]])
        if kind == "proc":
            stmts.setdefault((f, a0, b0), []).append((n, new))
        else:
            dim = f"[{c[2] - 1}:0] " if kind == "port" else \
                ("signed " if c[3][0] else "") + (c[3][1] + " " if c[3][1] else "")
            exprs.setdefault((f, a0, b0), (mod["name"], dim, []))[2].append((n, new))
        rows.append((n, i, kind))

    for f in {k[0] for k in list(stmts) + list(exprs)}:
        opens, closes, repl = {}, {}, {}
        for (g, a0, b0), lst in stmts.items():
            if g == f:
                opens.setdefault(a0, []).append(((b0 - a0), " begin " + "".join(
                    f"if (`MUT_SEL == 9'd{n}) begin {new} end else " for n, new in lst)))
                closes[b0] = closes.get(b0, 0) + 1
        for (g, a0, b0), (mname, dim, lst) in exprs.items():
            if g != f:
                continue
            k = lst[0][0]
            tail.setdefault((f, mname), []).append(f"  wire {dim}sch_o{k} = {text[f][a0:b0]};")
            for n, new in lst:
                tail[(f, mname)].append(f"  wire {dim}sch_m{n} = {new};")
            repl[a0] = (b0, "(" + "".join(f"`MUT_SEL == 9'd{n} ? sch_m{n} : " for n, _ in lst) + f"sch_o{k})")
        for (g, mname), lines in tail.items():
            if g == f:
                end = next(m["span"][1] for m in mods[f] if m["name"] == mname)
                opens.setdefault(end, []).append((0, "\n" + "\n".join(lines) + "\n"))
        out, prev = [], 0
        for pos in sorted(set(opens) | set(closes) | set(repl)):
            assert pos >= prev, (f, pos)
            out.append(text[f][prev:pos])
            out.append(" end" * closes.get(pos, 0))
            out += [t for _, t in sorted(opens.get(pos, []), key=lambda x: -x[0])]   # the outer statement opens first
            prev = pos
            if pos in repl:
                prev, new = repl[pos]
                out.append(new)
        out.append(text[f][prev:])
        open(os.path.join(a.out, f), "w", encoding="utf-8", newline="").write("".join(out))
    with open(os.path.join(a.out, "ids.tsv"), "w") as fh:
        fh.writelines(f"{n}\t{i}\t{k}\n" for n, i, k in rows)
    with open(os.path.join(a.out, "not_in_one_build.txt"), "w") as fh:
        fh.writelines(f"{n}\t{i}\t{w}\n" for n, i, w in alone)
    kinds = {}
    for r in rows:
        kinds[r[2]] = kinds.get(r[2], 0) + 1
    print(f"{len(rows)} mutants in one source {kinds}, {len(alone)} not: {[x[1:] for x in alone]}")


main()
