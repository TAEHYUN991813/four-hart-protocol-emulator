#!/usr/bin/env python3
# claims A 여덟 행의 runs.tsv 를 PREREG_claims_A_v4.md 의 기대 rc·끝 줄로 판정하고 equiv_gl 의 AIG md5 를 등록문(ADD5/ADD6)의 값과 견주는 판정 도구 (r5_prep)
"""usage: judge_claims_A_ADD6.py <PREREG_claims_A_v4.md> <runs.tsv> [--logs <dir>] [--add <PREREG_claims_A_v4_ADDn.md>] [--aig <aig_md5.txt>]

runs.tsv: id rc seconds command last_line (a header line "id ..." is skipped). Exactly the eight rows of
the registration's table, once each, else exit 2 (nothing judged).
Expected last line: the first `...` of the table cell; "…" stands for any text (wall_s).
equiv_gl: the cell also names the netlist md5 ("md5 4ea9936d"); with --logs it must appear in
logs/equiv_gl.log as the md5 of the netlist the run read.
AIG (--aig, md5sum output of miter.aig and lemma.aig; --add, the registration naming the earlier
values "miter <md5>, lemma <md5>"): SAME or DIFFER is printed; it does not change the row verdict
(ADD5: a difference is written down and its cause looked at).
Exit 0 PASS, 1 FAIL, 2 bad input.
"""
import os, re, sys

a = sys.argv[1:]
def opt(k):
    return a[a.index(k) + 1] if k in a else None
if len(a) < 2:
    print(__doc__); sys.exit(2)
prereg, runs = a[0], a[1]
logs, add, aig = opt("--logs"), opt("--add"), opt("--aig")

exp = {}
for l in open(prereg, encoding="utf8"):
    c = [x.strip() for x in l.strip().split("|")[1:-1]]
    if len(c) == 4 and c[2] in ("0", "1") and re.fullmatch(r"[a-z_]+", c[1]):
        m = re.match(r"`([^`]*)`(.*)", c[3])
        if not m:
            print("BAD_PREREG row", c[1]); sys.exit(2)
        exp[c[1]] = (c[2], m.group(1), m.group(2))
if len(exp) != 8:
    print(f"BAD_PREREG: {len(exp)} rows in the table, want 8"); sys.exit(2)

if not os.path.isfile(runs):
    print("NO_RUNS", runs); sys.exit(2)
got = {}
for l in open(runs, encoding="utf8"):
    if not l.strip() or l.startswith("id\t"): continue
    f = l.rstrip("\n").split("\t")
    if len(f) != 5 or f[0] in got:
        print("BAD_RUNS line:", l[:80].rstrip()); sys.exit(2)
    got[f[0]] = f
if sorted(got) != sorted(exp):
    print(f"BAD_RUNS: {len(got)} rows, ids {sorted(set(got) ^ set(exp))} differ from the registration"); sys.exit(2)

bad = 0
for i in exp:
    _, rc, t, cmd, last = got[i]
    want_rc, want_line, rest = exp[i]
    ok_line = re.fullmatch(re.escape(want_line.strip()).replace("…", ".*"), last.strip()) is not None
    ok = rc == want_rc and ok_line
    extra = ""
    m = re.search(r"md5 ([0-9a-f]{8})", rest)
    if m and logs:
        lg = open(os.path.join(logs, i + ".log"), encoding="utf8", errors="replace").read()
        seen = re.search(r"netlist \S+ md5 ([0-9a-f]{8})", lg)
        okm = seen is not None and seen.group(1) == m.group(1)
        ok = ok and okm
        extra = f"; netlist md5 {seen.group(1) if seen else '-'} (want {m.group(1)})"
    bad += not ok
    print(f"{'ok  ' if ok else 'DIFF'} {i}\trc {rc} (want {want_rc})\t{t} s{extra}" + ("" if ok else f"\n\tgot:  {last.strip()[:160]}\n\twant: {want_line[:160]}"))

aig_txt = "AIG not given"
if aig:
    md = {os.path.basename(p): h for h, p in (l.split() for l in open(aig) if l.strip())}
    mi, le = md.get("miter.aig"), md.get("lemma.aig")
    aig_txt = f"AIG miter.aig {mi}, lemma.aig {le}"
    if add:
        t = open(add, encoding="utf8").read()
        m = re.search(r"miter\s+([0-9a-f]{32})[^0-9a-f]+?lemma\s+([0-9a-f]{32})", t) or \
            re.search(r"miter\.aig\s+([0-9a-f]{32})[^0-9a-f]+?lemma\.aig\s+([0-9a-f]{32})", t)
        if not m:
            print("BAD_ADD: no 'miter <md5> ... lemma <md5>' in", add); sys.exit(2)
        same = (mi, le) == (m.group(1), m.group(2))
        aig_txt += f": {'SAME as' if same else 'DIFFER from'} the registered earlier run ({os.path.basename(add)}: miter {m.group(1)}, lemma {m.group(2)})"
print(aig_txt)
print(f"CLAIMS_A {'PASS' if bad == 0 else 'FAIL'}: {len(got)} rows, {bad} not as expected")
sys.exit(0 if bad == 0 else 1)
