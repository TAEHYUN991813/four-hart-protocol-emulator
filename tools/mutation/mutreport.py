#!/usr/bin/env python3
# 변이 캠페인 기록을 모듈별, 연산자별 점수 표와 살아남은 변이 목록으로 요약하는 보고기
"""Summarize a mutation campaign as Markdown tables.

Inputs: the campaign records (records.jsonl), the mutant list (a mutant's optional
"label" is printed instead of its id, for a list that views a shared campaign under
other names), optionally a survivor
classification file (JSON {id: {"class": ..., "note": ...}}, class one of
"equivalent", "unreached", "gap") and the records of a rerun of the survivors with the
strengthened tests ("after").

Scores:
  raw      = killed / (mutants - invalid)
  adjusted = killed / (mutants - invalid - equivalent), equivalent = proven by the
             formal check or shown equivalent in the classification file

Usage: mutreport.py --work DIR --mutants FILE [--classes FILE] [--after DIR] [--out FILE]
"""

import argparse
import json
import os

ORDER = ["pe_core", "pe_hostif", "pe_eth_rx", "pe_pel", "pe_eth_tx", "pe_usb_fs", "project",
         "pe_capture", "pe_fifo", "pe_hart_regs", "pe_progmem", "pe_ffmem"]


def finals(work):
    out = {}
    with open(os.path.join(work, "records.jsonl"), encoding="utf8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["kind"] == "final":
                out[r["id"]] = r
    return out


def cases(work):
    out = {}
    with open(os.path.join(work, "records.jsonl"), encoding="utf8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["kind"] == "case":
                out.setdefault(r["id"], []).append(r)
    return out


def coverage(work, n_cases):
    """For each mutant: (cases run, cases passed by a shadow, killed?) from the raw records,
    so a mutant whose campaign was stopped early can be reported honestly."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from mutrun import load_shadow
    with open(os.path.join(work, "records.jsonl"), encoding="utf8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    real, killed = {}, set()
    proven = {r["id"] for r in rows if r["kind"] == "equiv" and r["result"] == "equivalent"}
    for r in rows:
        if r["kind"] == "reset":
            real.pop(r["id"], None)
            killed.discard(r["id"])
        if r["kind"] == "case" and r["verdict"] != "cancelled":
            real.setdefault(r["id"], set()).add(r["case"])
            if r["verdict"] in ("fail", "timeout", "error"):
                killed.add(r["id"])
    shadow = load_shadow(rows)
    out = {}
    for i in set(real) | set(shadow):
        rc = real.get(i, set())
        # load_shadow already leaves out shadows of the cases that read internal signals
        # (the weak run counts there)
        sc = {c for c, d in shadow.get(i, {}).items() if d is False} - rc
        out[i] = (len(rc), len(sc), i in killed, n_cases - len(rc | sc), i in proven)
    return out


def pct(a, b):
    return f"{100.0 * a / b:.1f} %" if b else "-"


def report(work, mutants, out=None, classes=None, after=None):
    with open(mutants, encoding="utf8") as fh:
        muts = json.load(fh)["mutants"]
    fin = finals(work)
    cls = {}
    if classes:
        with open(classes, encoding="utf8") as fh:
            cls = json.load(fh)
    aft = finals(after) if after else {}
    per_case = cases(work)

    with open(os.path.join(work, "baseline.json"), encoding="utf8") as fh:
        n_cases = sum(1 for c in json.load(fh)["cases"] if c["verdict"] == "pass")
    cov = coverage(work, n_cases)

    def status(m, use_after):
        f = fin.get(m["id"])
        if f is None:
            c = cov.get(m["id"])
            if c and c[2]:
                return "killed"
            if use_after and aft.get(m["id"], {}).get("verdict") == "killed":
                return "killed_after"
            if c and c[4]:
                return "equivalent"
            if cls.get(m["id"], {}).get("class") == "equivalent":
                return "equiv_manual"
            return "survived" if c else "pending"
        v = f["verdict"]
        if v == "survived":
            if use_after and aft.get(m["id"], {}).get("verdict") == "killed":
                return "killed_after"
            if cls.get(m["id"], {}).get("class") == "equivalent":
                return "equiv_manual"
        return v

    lines = []
    w = lines.append

    def table(key, keys, title):
        w(f"### {title}\n")
        w("| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |")
        w("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        tot = None
        rows = []
        for k in keys + ["total"]:
            sel = [m for m in muts if (k == "total" or key(m) == k)]
            if not sel:
                continue
            for use_after in ([False, True] if aft else [False]):
                st = [status(m, use_after) for m in sel]
                n = len(sel)
                inv = st.count("invalid")
                kil = st.count("killed") + st.count("killed_after")
                tmo = sum(1 for m, s in zip(sel, st) if s == "killed"
                          and (fin[m["id"]].get("killer") or "") and any(
                              r["verdict"] == "timeout" for r in per_case.get(m["id"], [])
                              if r["case"] == fin[m["id"]]["killer"]))
                eq = st.count("equivalent") + st.count("equiv_manual")
                sur = st.count("survived")
                pend = st.count("pending")
                name = ("**total**" if k == "total" else k) + (" (after)" if use_after else "")
                rows.append(f"| {name} | {n} | {inv} | {kil} | {tmo} | {eq} | {sur}"
                            f"{f' (+{pend} pending)' if pend else ''} | {pct(kil, n - inv)} | {pct(kil, n - inv - eq)} |")
        lines.extend(rows)
        w("")

    table(lambda m: m["module"], ORDER, "By module")
    ops = sorted({m["op"] for m in muts})
    table(lambda m: m["op"], ops, "By operator")

    real = sum(c[0] for c in cov.values())
    shad = sum(c[1] for c in cov.values())
    w(f"Mutant and test case pairs: {real} simulated with the mutant in place, {shad} passed by "
      f"a shadow or the weak run (the mutant could not change that case).\n")

    surv = [m for m in muts if status(m, False) in ("survived", "equivalent", "equiv_manual")]
    w(f"### Mutants not killed ({len(surv)})\n")
    w("| id | file:line | operator | change | verdict | cases run / by shadow | class | note |")
    w("|---|---|---|---|---|---|---|---|")
    for m in sorted(surv, key=lambda m: (ORDER.index(m["module"]) if m["module"] in ORDER else 99, m["id"])):
        f = fin.get(m["id"], {})
        v = f.get("verdict", "survived")
        rc, sc, _, left, prov = cov.get(m["id"], (0, 0, False, n_cases, False))
        if prov and "verdict" not in f:
            v = "equivalent"
        if left and not prov:  # a proven mutant needs no case
            v += f", {left} cases not checked"
        if aft.get(m["id"], {}).get("verdict") == "killed":
            v += ", killed after"
        c = cls.get(m["id"], {})
        cl = c.get("class", "formal" if v.startswith("equivalent") else "")
        note = c.get("note", "").replace("|", "\\|")
        desc = m["desc"].replace("|", "\\|")
        w(f"| {m.get('label', m['id'])} | {m['file']}:{m['line']} | {m['op']} | `{desc}` | {v} | "
          f"{rc} / {sc} | {cl} | {note} |")
    w("")
    text = "\n".join(lines) + "\n"
    if out:
        with open(out, "w", encoding="utf8") as fh:
            fh.write(text)
    else:
        print(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--classes", default=None)
    ap.add_argument("--after", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    report(a.work, a.mutants, a.out, a.classes, a.after)


if __name__ == "__main__":
    main()
