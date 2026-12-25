#!/bin/bash
# r3_full 의 tmp102 가 끝나고 자리가 나면 355c3ec1 tmp102 모듈을 셋으로 나눠 돌리고 results.xml 로 판정
D=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/midread_full_355c3ec1
cd "$D" || exit 9
t0=$(date +%s)
while :; do
  busy=0; n=0
  for p in $(pgrep -x vvp); do n=$((n+1)); case "$(readlink /proc/$p/cwd)" in *r3_full/*/test_tmp102/test) busy=1;; esac; done
  load=$(cut -d' ' -f1 /proc/loadavg)
  if [ $busy = 0 ] && [ $n -le 6 ] && awk "BEGIN{exit !($load <= 40)}"; then break; fi
  [ $(( $(date +%s) - t0 )) -gt 28800 ] && { echo "WAIT_GIVEUP $(date '+%F %T') vvp=$n busy=$busy load=$load"; exit 3; }
  sleep 60
done
echo "START $(date '+%F %T') vvp=$n load=$load" | tee start.txt
for s in A B C; do
  ( cd tree_$s/test && list=$(paste -sd, ../../shard_$s.txt) && s0=$(date +%s) && taskset -c 0-9 nice -n 10 make -B NODUMP=1 COCOTB_TEST_MODULES=test_tmp102 COCOTB_TESTCASE="$list" > ../../run_$s.log 2>&1; echo "$s rc=$? elapsed_s=$(( $(date +%s) - s0 )) end=$(date '+%F %T')" >> ../../done.txt ) &
done
wait
python3 - <<'PY'
import xml.etree.ElementTree as ET, os
ok=True; tot=0
for s in "ABC":
    want=[l.strip() for l in open(f"shard_{s}.txt") if l.strip()]
    f=f"tree_{s}/test/results.xml"
    if not os.path.exists(f): print(s,"NO_RESULTS_XML"); ok=False; continue
    tcs=ET.parse(f).getroot().iter("testcase"); got=[]; bad=[]
    for tc in tcs:
        got.append(tc.get("name"))
        for k in ("failure","error","skipped"):
            if tc.find(k) is not None: bad.append((tc.get("name"),k))
    same=sorted(got)==sorted(want); tot+=len(got)
    print(s,"tests",len(got),"want",len(want),"names_same",same,"bad",bad)
    ok = ok and same and not bad
print("MIDREAD_FULL", "PASS" if ok and tot==9 else "NOT_PASS", "total", tot)
PY
