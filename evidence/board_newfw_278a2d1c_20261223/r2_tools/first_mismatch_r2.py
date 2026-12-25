#!/usr/bin/env python3
# 입력 음성 행의 첫 불일치를, 캡처에서 읽은 주기 표본(ila_ts bit 12) 위상으로 계산한 시뮬 예측과 4 clock 안에서 비교하는 도구 (ADD1, r2)
"""usage: first_mismatch_r2.py <judge.txt> <rexp/<job>.phase.json> <stitched capture .csv> <t0 hex> [--phase N]
The phase is the board clock mod 8192 of the stored samples that repeat the sample before them (the heartbeat samples
of the storage rule), read in the 65,536 clocks up to the judge's first mismatch; all of them must agree and there must
be at least 3. The prediction is the table entry for that phase (phase_scan.py: same simulation, storage rule and judge
as mock_capture.py, each of the 8192 phases). --phase forces a phase (negative test). Prints CONTROL_OK or CONTROL_BAD."""
import collections, csv, json, re, sys
a = sys.argv[1:]
force = int(a[a.index("--phase") + 1]) if "--phase" in a else None
jt, tabf, src, t0 = a[0], a[1], a[2], int(a[3], 16)
info = next((json.loads(l[9:]) for l in open(jt) if l.startswith("OWN_INFO ")), None)
ver = next((l.split()[2] for l in open(jt) if l.startswith("ALLPROTO ")), "none")
got = info["first_mismatch"][0][0] if info and info["first_mismatch"] else None
table = json.load(open(tabf))["first_mismatch_by_phase"]
rows = list(csv.reader(open(src))); h = [x.strip() for x in rows[0]]
col = lambda k: next(i for i, x in enumerate(h) if re.search(r"(^|/)%s(\[|$)" % re.escape(k), x))
ks = [col(k) for k in ("ui_in_w", "uo_out", "uio_oe", "uio_in")]; ct = col("ila_ts")
ph, prev = collections.Counter(), None
for r in rows[1:]:
    if not (r and re.match(r"^\d+$", r[0].strip())):
        continue
    v = tuple(r[k] for k in ks); c = ((int(r[ct], 16) - t0) & 0xFFFFFFFF)
    c = c - (1 << 32) if c >= 1 << 31 else c
    if v == prev and got is not None and got - 65536 <= c <= got:
        ph[c % 8192] += 1
    prev = v
seen = sorted(ph.items())
phase = force if force is not None else (seen[0][0] if len(seen) == 1 and seen[0][1] >= 3 else None)
want = table[phase] if phase is not None else None
ok = ver == "BOARD_OWN_JUDGE:FAIL" and got is not None and want is not None and abs(got - want) <= 4
print("CONTROL_%s judge %s first mismatch at clock %s, simulation %s at heartbeat phase %s (capture phases %s%s)" % (
    "OK" if ok else "BAD", ver, got, want, phase, seen[:4], ", forced" if force is not None else ""))
