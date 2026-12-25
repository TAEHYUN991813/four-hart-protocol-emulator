#!/usr/bin/env python3
# (judge_claims_B_sub2.py 사본) v4 합친 커밋의 claims B runs.tsv 를 그 커밋의 claims.md 기대와 등록문이 직접 적은 doc_controls 한 행으로 판정하는 도구 (sub2): usage judge_claims_B_sub2.py <claims.md> <runs.tsv>
import re, sys
REG = {  # DRAFT_PREREG_claims_B2_v4.md: the one row whose expected last line the registration states itself
    "doc_controls": "DOC_CONTROLS PASS (28 of 28 planted errors caught; 2 need the development history, not run)",
}
A = {"equiv_gl", "shard_usb_fs", "shard_dly", "shard_mbist", "shard_pel", "shard_su", "test_py", "fw_controls"}
exp, row = {}, {}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c = [x.strip() for x in re.split(r"(?<!\\)\|", l)[1:-1]]
    exp[c[0].strip("`")] = c[1]; row[c[0].strip("`")] = l
seen, bad = set(), 0
for l in open(sys.argv[2]):
    i, rc, t, cmd, last = l.rstrip("\n").split("\t"); seen.add(i)
    want_rc = "1" if "exit code 1" in row[i] else "0"
    if i in REG:
        ok = rc == "0" and last.strip() == REG[i]; src = "registration"
    else:
        e = exp[i]; m = re.match(r"`(.*)`(.*)", e); el = m.group(1) if m else e
        ok = re.match("^" + re.escape(el.strip()).replace("…", ".*") + "$", last.strip()) is not None and rc == want_rc; src = "claims.md"
    if not ok: bad += 1
    print(f"{'ok  ' if ok else 'DIFF'} {i}\trc {rc} (want {'0' if i in REG else want_rc})\t{t} s\tagainst {src}" + ("" if ok else f"\n\tgot: {last.strip()[:160]}"))
missing = sorted(set(exp) - A - seen)
for i in missing: print(f"MISSING {i}"); bad += 1
print(f"CLAIMS_B {'PASS' if bad == 0 and len(seen) == 23 else 'FAIL'}: {len(seen)} rows, {bad} not as expected")
