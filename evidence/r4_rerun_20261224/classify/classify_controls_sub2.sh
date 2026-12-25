#!/bin/bash
# 재실행 분류 도구의 대조 둘: (가)에 없는 run 이 읽는 펌웨어 하나, host/pehost/images.py 하나를 바꾼 임시 커밋에서 그 파일을 읽는 run 만 (가)로 옮겨 가는지 보는 스크립트 (sub2)
set -eu; G=$(cd "$(dirname "$0")" && pwd); N=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_r4_bundle_sub2; FW=${1:?firmware file read by a B run}
T=$G/ctl_wt; B=$G/classify_real/bundle_class.tsv
for c in fw images; do
  rm -rf "${T:?}"; git -C $N worktree add -q --detach $T HEAD
  f=$([ $c = fw ] && echo "$FW" || echo host/pehost/images.py)
  echo "# control: one changed line" >> $T/$f
  git -C $T -c user.name=ctl -c user.email=ctl@local commit -qam "control: $f changed" 
  python3 $G/classify_rerun_sub2.py $T $G/classify_real/ctl_$c > /dev/null
  python3 - $B $G/classify_real/ctl_${c}_class.tsv $G/classify_real/ctl_${c}_inputs.tsv "$f" <<'PY'
import sys
b, c, inp, f = sys.argv[1:5]
cls = lambda p: {l.split("\t")[0]: l.split("\t")[1] for l in list(open(p))[1:]}
B, C = cls(b), cls(c)
reads = {l.split("\t")[0] for l in list(open(inp))[1:] if l.split("\t")[2] in (f, "FWLOAD " + f)}
moved = sorted(r for r in C if B.get(r) == "B" and C[r] == "A")
wrong = sorted(r for r in moved if r not in reads) + sorted(r for r in reads if B.get(r) == "B" and C[r] != "A")
print(f"CONTROL {f}: {len(moved)} runs moved B->A, {len(reads)} runs read it, wrong {len(wrong)}: {' '.join(moved)[:300]}")
print("CONTROL", "PASS" if moved and not wrong else "FAIL", f)
PY
  git -C $N worktree remove --force $T
done
