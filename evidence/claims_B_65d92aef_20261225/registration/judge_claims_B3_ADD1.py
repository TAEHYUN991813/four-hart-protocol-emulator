#!/usr/bin/env python3
# (judge_claims_B3.py 사본, claims B3 ADD1: 여섯 행만 셈) r5 증거 커밋의 claims B runs.tsv 를 그 커밋의 claims.md 기대로만 판정하는 도구; 등록문 예외 없음(claims.md 의 doc_controls 가 이미 28 of 28), 지문이 달라 A 행이 더해지면 31 행 (r5_prep): usage judge_claims_B3.py <claims.md> <runs.tsv>
import re, sys
REG = {}  # PREREG_claims_B3: no row whose expected last line the registration states itself (B2's doc_controls exception is in claims.md since fb566984)
A = {"equiv_gl", "shard_usb_fs", "shard_dly", "shard_mbist", "shard_pel", "shard_su", "test_py", "fw_controls"}
exp, row = {}, {}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c = [x.strip() for x in re.split(r"(?<!\\)\|", l)[1:-1]]
    exp[c[0].strip("`")] = c[1]; row[c[0].strip("`")] = l
seen, bad = set(), 0
for l in open(sys.argv[2]):
    if l.startswith("id\t"): continue
    i, rc, t, cmd, last = l.rstrip("\n").split("\t"); seen.add(i)
    want_rc = "1" if "exit code 1" in row[i] else "0"
    if i in REG:
        ok = rc == "0" and last.strip() == REG[i]; src = "registration"
    else:
        e = exp[i]; m = re.match(r"`(.*)`(.*)", e); el = m.group(1) if m else e
        ok = re.match("^" + re.escape(el.strip()).replace("…", ".*") + "$", last.strip()) is not None and rc == want_rc; src = "claims.md"
    if not ok: bad += 1
    print(f"{'ok  ' if ok else 'DIFF'} {i}\trc {rc} (want {'0' if i in REG else want_rc})\t{t} s\tagainst {src}" + ("" if ok else f"\n\tgot: {last.strip()[:160]}"))
SIX = {"evidence", "ledger", "readme_numbers", "doclinks", "doc_controls", "phmap"}
missing = sorted(SIX - seen) + sorted(seen - SIX)   # ADD1: exactly the six rows
for i in missing: print(f"MISSING {i}"); bad += 1
want_n = 6   # ADD1: evidence ledger readme_numbers doclinks doc_controls phmap
print(f"CLAIMS_B {'PASS' if bad == 0 and len(seen) == want_n else 'FAIL'}: {len(seen)} rows (want {want_n}), {bad} not as expected")
