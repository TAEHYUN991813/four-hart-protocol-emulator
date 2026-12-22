#!/bin/bash
# timebox.py 를 임시 git 저장소에서 가짜 시각으로 시험하는 정상 경우와 대조군 스크립트(인자 없이 저장소에서 실행)
TB=${1:-$(cd "$(dirname "$0")" && pwd)/timebox.py}; R=$(mktemp -d); cd $R; git init -q; git config user.name t; git config user.email t@x
mkdir heldout; tb() { python3 $TB --repo $R "$@"; }
c() { GIT_COMMITTER_DATE="$1" GIT_AUTHOR_DATE="$1" git commit -q --allow-empty -m "$2"; git rev-parse --short HEAD; }
pass=0; fail=0; ok() { if [ "$1" = "$2" ]; then echo "  ok   $3"; pass=$((pass+1)); else echo "  BAD  $3 (rc $1, wanted $2)"; fail=$((fail+1)); fi; }
c0=$(c 2026-12-06T03:30:00Z base)
echo "== normal: A ends after 8 h, B ends within 8 h"
tb --now 2026-12-06T04:00:00Z start lldp >/dev/null; ok $? 0 "start lldp"
c1=$(c 2026-12-06T05:00:00Z "lldp work"); c2=$(c 2026-12-06T13:00:00Z "lldp after 8 h")
tb --now 2026-12-06T11:00:00Z at8h lldp >/dev/null 2>&1; ok $? 1 "control: at8h before start + 8 h refused"
tb --now 2026-12-06T12:30:00Z start c2 >/dev/null 2>&1; ok $? 1 "control: second box while lldp is open refused"
tb --now 2026-12-06T13:30:00Z at8h lldp >/dev/null; ok $? 0 "at8h lldp"
tb --now 2026-12-06T14:00:00Z end lldp >/dev/null; ok $? 0 "end lldp"
tb --now 2026-12-06T14:05:00Z end c2 >/dev/null 2>&1; ok $? 1 "control: end without its box refused"
tb --now 2026-12-06T14:10:00Z start c2 >/dev/null; c3=$(c 2026-12-06T15:00:00Z "c2 work")
tb --now 2026-12-06T15:10:00Z end c2 >/dev/null
tb --now 2026-12-06T15:20:00Z start lldp >/dev/null 2>&1; ok $? 1 "control: a second box for lldp refused"
out=$(tb check); ok $? 0 "check PASS"
echo "$out" | sed 's/^/    /'
echo "$out" | grep -q "lldp: .*outcome HEAD $(git rev-parse $c1)"; ok $? 0 "lldp outcome = HEAD at start + 8 h ($c1, not $c2)"
echo "$out" | grep -q "c2: .*outcome HEAD $(git rev-parse $c3) (end within 8 h)"; ok $? 0 "c2 outcome = HEAD at its end ($c3)"
cp heldout/boxlog.tsv good.tsv
sed -i '2s/2026-12-06T04:00:00Z/2026-12-06T04:30:00Z/' heldout/boxlog.tsv; cmp -s good.tsv heldout/boxlog.tsv; ok $? 1 "control set-up: line 2 really changed"; tb check >/dev/null; ok $? 1 "control: the start time of lldp changed (line 2)"
cp good.tsv heldout/boxlog.tsv; sed -i '4d' heldout/boxlog.tsv; tb check >/dev/null; ok $? 1 "control: a line removed"
cp good.tsv heldout/boxlog.tsv; awk 'NR==3{l=$0;next} {print} NR==4{print l}' good.tsv > heldout/boxlog.tsv; tb check >/dev/null; ok $? 1 "control: two lines swapped"
cp good.tsv heldout/boxlog.tsv; git add heldout/boxlog.tsv; c 2026-12-06T16:00:00Z "log" >/dev/null
tb check >/dev/null; ok $? 0 "committed log, check PASS"
python3 - <<'PY'
import hashlib
L=open("heldout/boxlog.tsv").read().splitlines()
c=L[1].split("\t"); c[2]="zz"; L[1]="\t".join(c)
for i in range(2,len(L)):
    c=L[i].split("\t"); c[5]=hashlib.sha256(L[i-1].encode()).hexdigest(); L[i]="\t".join(c)
open("heldout/boxlog.tsv","w").write("\n".join(L)+"\n")
PY
tb check >/dev/null; ok $? 1 "control: committed line rewritten with a consistent new chain"
echo "TIMEBOX_CONTROLS $([ $fail = 0 ] && echo PASS || echo FAIL): $pass ok, $fail bad"; rm -rf "${R:?}"; [ $fail = 0 ]
