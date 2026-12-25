#!/bin/bash
# r5_full 의 run(과 블라인드 규칙이 남긴 블라인드 시험)을 slots.conf 의 코어 자리에 긴 것부터 taskset 으로 묶어 띄우고 끝·사망·FAIL·자리 비우기를 기록하는 분배기 (r3_dispatch2.sh 를 고쳐 씀; 12-24 지휘 검토 B1-B5, M4-M9 반영)
# usage: r5_dispatch.sh prepare | check | dry | run | status | fetch | stop <run> requeue|keep [reason]     (README.md 에 손잡이와 절차)
#   prepare  각 PC 에 git archive $COMMIT 트리를 풂(있으면 건드리지 않음)
#   check    각 PC 트리의 파일 md5 목록 해시를 $COMMIT 과 대조, 실행기·상태 도우미·env 를 실행 폴더에 씀, 시뮬레이터·cocotb 판을 적음
#   dry      ssh 없이 job 표(긴 것부터)와 자리 해석, (COMMIT 이 있으면) 표·트리·q 의 커밋 대조를 보임
#   run      분배 루프(끝나면 q/ALL_DONE 을 쓰고 0 으로 끝남). 하나만 돌 수 있음(q/dispatch.lock)
#   status   한 번 세고 끝남;  fetch  각 PC 의 logs/results/summary 를 fetched/<host>/ 로 rsync
#   stop     q/stopreq/<run> 에 요청을 씀; 도는 분배기가 다음 바퀴에 그 run 의 세션 전체를 멈추고 requeue(결과 없음, 처음부터 다시) 또는 keep(다시 넣지 않음)
set -u
R=$(cd "$(dirname "$0")" && pwd); Q=$R/q
# ---- knobs (environment overrides) -------------------------------------------------------------
COMMIT=${COMMIT:-__COMMIT__}                # 등록 때 채움. 자리표시자이면 prepare, check, run 이 거부함
REPO=${REPO:-/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/01_DESIGN_REPO}
LOCAL=${LOCAL:-fpga-work}                   # 이 분배기가 도는 PC 의 이름(ssh 없이 바로 실행)
DISP_CPUS=${DISP_CPUS-7,8,9}                # 분배기 자신과 그 로컬 자식(check, finish, fetch)을 묶을 코어(빈 값이면 묶지 않음)
NICE=${NICE:-19}
TO=${TO:-90000}                             # make 한 번의 timeout(s); 넘으면 rc 124 = FAIL(다시 돌리지 않음)
SLEEP=${SLEEP:-30}                          # 한 바퀴 간격(s)
DIE_ROUNDS=${DIE_ROUNDS:-3}                 # 프로세스도 끝 표지도 없는 바퀴가 이만큼이면 사망(다시 넣음)
START_PER_ROUND=${START_PER_ROUND:-2}       # PC 마다 한 바퀴에 새로 띄우는 최대 수
LOAD_MAX=${LOAD_MAX:-40}                    # 부하 평균이 이 이상인 PC 에는 새 run 을 띄우지 않음(HOLD 줄을 남김)
MEM_PER_RUN=${MEM_PER_RUN:-400}             # mem 한도 계산에 쓰는 run 하나의 MiB(실측 vvp+cocotb 약 180)
YOUNG_S=${YOUNG_S:-300}                     # 이보다 최근에 띄운 run 은 RSS 대신 MEM_PER_RUN 으로 셈
UNTIL_FAC=${UNTIL_FAC:-16}                  # until 자리에 걸 때 쓰는 배율(x10)의 아래 한계: max(hosts.conf 배율, 이 값)
UNTIL_MARGIN=${UNTIL_MARGIN:-600}           # until 자리에 걸 때 남겨 두는 여유(s)
STALL_S=${STALL_S:-7200}                    # 로그가 이만큼 자라지 않은 run 은 STALL 로 적음(멈추지는 않음)
UNREACH_ROUNDS=${UNREACH_ROUNDS:-20}        # 이만큼 바퀴 연속 불통인 PC 는 UNREACHABLE 로 적음
NORESULT_MAX=${NORESULT_MAX:-1}             # 결과 없이 끝난 시도(NORESULT: rc 137/143 또는 rc 124 가 아닌데 results.xml 없음·빈 파일, 그리고 DIED)를 run 마다 함께 세어 다시 넣는 횟수
BLIND=${BLIND:-auto}                        # auto: blind_jobs_r5.tsv 에 행이 있으면 넣음, 0: 넣지 않음
SSH=${SSH:-ssh -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=6}   # tests/ 는 가짜 ssh 로 바꿈
# --------------------------------------------------------------------------------------------------
# B1: 분배기 자신(과 로컬 자식 전부)을 DISP_CPUS 와 nice 에 묶음
if [ -n "$DISP_CPUS" ] && [ -z "${R5_PINNED:-}" ]; then exec env R5_PINNED=1 taskset -c "$DISP_CPUS" nice -n "$NICE" bash "$0" "$@"; fi
log() { echo "$(date '+%F %T') $*" >> $Q/dispatch.log; }
hcol() { awk -F'\t' -v h="$1" -v c="$2" '!/^#/ && $1==h {print $c; exit}' $R/hosts.conf; }   # 2 tree 3 runs 4 env 5 factor
# B5: 잠금 fd 8 을 자식(로컬 시뮬레이션 포함)에 물려주지 않음
hx() { local h=$1; shift; if [ "$h" = "$LOCAL" ]; then bash -c "$*" 8>&-; else timeout 600 $SSH "$h" "$*" 8>&-; fi; }
host_cpus() { slots_read; local i out="" now=$(date +%s); for i in "${!SL_H[@]}"; do [ "${SL_H[$i]}" = "$1" ] && { [ "${SL_U[$i]}" = 0 ] || [ "${SL_U[$i]}" -gt $now ]; } && out="$out,${SL_C[$i]}"; done; [ -n "$out" ] || out=$(cat $Q/run/$1/* 2>/dev/null | awk '{printf ",%s", $2}'); echo "${out#,}"; }   # Y2; N7: no open line -> the cores of its running runs
# B1: 원격 도우미(상태, check, 가져오기, 멈춤)도 그 PC 의 자리 코어와 nice 에 묶음
hxp() { local h=$1 cp; shift; [ "$h" = "$LOCAL" ] && { hx $h "$*"; return; }; cp=$(host_cpus $h); if [ -n "$cp" ]; then hx $h "taskset -c $cp nice -n $NICE bash -c $(printf %q "$*")"; else log "WARN $h has no core to pin a helper to; not run (N7)"; return 255; fi; }   # local: inherits DISP_CPUS and nice (B1)

slots_read() {  # -> arrays SL_H SL_C SL_U (epoch or 0), assoc MEM; a bad until date drops the line (N1)
  SL_H=(); SL_C=(); SL_U=(); unset MEM; declare -gA MEM
  local k a b c d u
  while read -r k a b c d; do
    case "$k" in
      slot) u=0
            if [ "${c:-}" = until ]; then u=$(date -d "${d/T/ }" +%s 2>/dev/null) || { [ -d $Q ] && log "WARN slots.conf: bad until '$d' for $a $b; line ignored"; continue; }; fi
            SL_H+=("$a"); SL_C+=("$b"); SL_U+=("$u") ;;
      mem) MEM[$a]=$b ;;
    esac
  done < <(sed 's/#.*//' $R/slots.conf)
}

table_commit() { head -1 "$1" 2>/dev/null | awk '$1=="#" && $2=="commit" {print $3}'; }

identity() {  # B4: every table, the local tree's ci_shards runs and q/ belong to COMMIT; refuse otherwise
  local bad=0 f c tmp
  for f in expected_runs_r5.tsv expected_tests_r5.tsv runtimes.tsv blind_decision_r5.tsv blind_jobs_r5.tsv RULE2B_words_r5.tsv; do   # N5: the word table too
    c=$(table_commit $R/$f); [ "$c" = "$COMMIT" ] || { echo "IDENTITY $f: commit '${c:-none}' is not $COMMIT"; bad=1; }
  done
  [ "$(grep -vc '^#' $R/expected_runs_r5.tsv)" -gt 0 ] || { echo "IDENTITY expected_runs_r5.tsv has no run"; bad=1; }
  tmp=$(mktemp)
  ( cd "$(hcol $LOCAL 2)" && python3 tools/ci_shards.py runs ) 2>/dev/null | sed 's/\tmake -B NODUMP=1 /\t/' | sort > $tmp
  if [ ! -s $tmp ] || ! diff -q $tmp <(grep -v '^#' $R/expected_runs_r5.tsv | cut -f1,2 | sort) > /dev/null; then
    echo "IDENTITY the runs of $(hcol $LOCAL 2)/tools/ci_shards.py differ from expected_runs_r5.tsv (names or make args), or the tree is missing"; bad=1; fi
  rm -f $tmp
  if [ -e $Q/COMMIT ] && [ "$(cat $Q/COMMIT)" != "$COMMIT" ]; then echo "IDENTITY q/ belongs to $(cat $Q/COMMIT), not $COMMIT (move q/ away)"; bad=1; fi
  return $bad
}

jobs_build() {  # $1 = output file: run est hosts margs, longest first (est in fpga-work seconds)
  python3 - "$R" "$BLIND" > "$1" <<'PY'
import sys, os
R, blind = sys.argv[1], sys.argv[2]
def rows(p):
    return [l.rstrip("\n").split("\t") for l in open(p) if l.strip() and not l.startswith("#")] if os.path.exists(p) else []
rt = {r[0]: (int(r[1]), r[2]) for r in rows(R + "/runtimes.tsv")}
jobs, miss = [], []
for r in rows(R + "/expected_runs_r5.tsv"):
    est, hosts = rt.get(r[0], (3600, "any"))
    if r[0] not in rt: miss.append(r[0])
    jobs.append((est, r[0], hosts, r[1]))
b = rows(R + "/blind_jobs_r5.tsv")
if blind != "0":
    jobs += [(int(x[2]), x[0], x[3], x[1]) for x in b]
for est, n, h, a in sorted(jobs, key=lambda j: (-j[0], j[1])):
    print(f"{n}\t{est}\t{h}\t{a}")
if miss: print("no runtime (3600 used): " + " ".join(miss), file=sys.stderr)
PY
}

launch_text() { cat <<'EOS'
#!/bin/bash
# r5_full 의 run 하나를 돌리고 done/<run> 에 종료 코드를 남기는 실행기 (r5_dispatch.sh check 가 씀). 분배기가 setsid taskset nice 로 이 껍데기째 띄우므로 cp 와 집계도 그 코어에서 돎
RR=$1; T=$2; n=$3; cores=$4; nicev=$5; to=$6; t0a=$7; shift 7         # t0a: 이 시도의 표지(X1)
ps -o sid= -p $$ | tr -d ' ' > $RR/pid/$n                      # B3: 세션 ID(timeout 이 새 프로세스 그룹을 만들어도 세션은 같음)
rm -f $RR/done/$n $RR/results/$n.xml                            # M5: 옛 끝 표지와 결과를 지움
[ -e $RR/logs/$n.log ] && mv $RR/logs/$n.log $RR/logs/$n.log.$(date +%s)
. $RR/env.sh
t0=$(date +%s); D=$RR/mods/$n; mkdir -p "$D"
for x in $T/*; do b=$(basename "$x"); [ "$b" = test ] || ln -sfn "$x" "$D/$b"; done
rm -rf "$D/test"; cp -r $T/test "$D/test"; rm -rf "$D/test/sim_build" "$D/test/results.xml"
( cd "$D/test" && exec taskset -c "$cores" nice -n "$nicev" timeout "$to" make -B NODUMP=1 "$@" ) > $RR/logs/$n.log 2>&1; rc=$?
cp "$D/test/results.xml" $RR/results/$n.xml 2>/dev/null
N=0; F=0; S=0
if [ -s $RR/results/$n.xml ]; then N=$(grep -o "<testcase" $RR/results/$n.xml | wc -l); F=$(grep -o "<failure\|<error" $RR/results/$n.xml | wc -l); S=$(grep -o "<skipped" $RR/results/$n.xml | wc -l); fi
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$n" $N $((N-F-S)) $F $S $rc $(( $(date +%s)-t0 )) "$(hostname)" "$cores" >> $RR/summary.tsv
rm -rf "$D"
echo "$rc $t0a" > $RR/done/$n
EOS
}

state_text() { cat <<'EOS'
#!/bin/bash
# r5_full 분배기가 한 PC 의 끝 표지, 살아 있는 run(과 로그가 자라지 않은 초), Jane run 의 RSS 합(MiB, 세션 단위), 부하 평균을 한 번에 읽는 도우미 (r5_dispatch.sh check 가 씀)
RR=$1; cd $RR || exit 1
for f in done/*; do [ -e "$f" ] && echo "DONE ${f#done/} $(cat "$f")"; done
P=$(ps -eo sid=,rss=); rss=0; now=$(date +%s)
for f in pid/*; do
  [ -e "$f" ] || continue; n=${f#pid/}; [ -e "done/$n" ] && continue
  case "$n" in *.stopped.*) continue ;; esac
  s=$(echo "$P" | awk -v g="$(cat "$f")" '$1==g{s+=$2; k++} END{print k ? s : -1}')
  if [ "$s" -ge 0 ]; then age=$(( now - $(stat -c %Y logs/$n.log 2>/dev/null || echo $now) )); echo "ALIVE $n $age"; rss=$((rss + s)); fi
done
echo "RSS $((rss / 1024))"; echo "LOAD $(cut -d' ' -f1 /proc/loadavg)"
EOS
}

manifest() { echo "cd $1 && find src test firmware tools host macro spec -type f -not -path '*/__pycache__/*' 2>/dev/null | LC_ALL=C sort | xargs -d '\n' md5sum | md5sum | cut -c1-12"; }
need_commit() { [ "$COMMIT" != __COMMIT__ ] || { echo "COMMIT is the placeholder: export COMMIT=<r5 commit> (PREREG)"; exit 2; }; COMMIT=$(git -C $REPO rev-parse "$COMMIT") || exit 2; }
hosts_all() { slots_read; { printf '%s\n' "${SL_H[@]}"; ls $Q/run 2>/dev/null; } | sort -u | grep -v '^$'; }

fetch_one() {  # host run -> 0 when the log is here (the xml may be missing: no result)
  local h=$1 n=$2 RR; RR=$(hcol $h 3); mkdir -p $R/fetched/$h/logs $R/fetched/$h/results
  hxp $h "cat $RR/logs/$n.log" > $R/fetched/$h/logs/$n.log.part && mv $R/fetched/$h/logs/$n.log.part $R/fetched/$h/logs/$n.log || return 1
  hxp $h "[ -e $RR/results/$n.xml ] && cat $RR/results/$n.xml || true" > $R/fetched/$h/results/$n.xml.part || return 1
  if [ -s $R/fetched/$h/results/$n.xml.part ]; then mv $R/fetched/$h/results/$n.xml.part $R/fetched/$h/results/$n.xml; else rm -f $R/fetched/$h/results/$n.xml.part $R/fetched/$h/results/$n.xml; fi
}

finish() {  # host run rc -> 0 when recorded; 1 = try again next round (M6)
  local h=$1 n=$2 rc=$3 RR f=$Q/run/$1/$2 sl bad t0 cpus u
  RR=$(hcol $h 3); read t0 cpus u < $f
  sl=$(hxp $h "awk -F'\t' -v n=$n '\$1==n' $RR/summary.tsv | tail -1")
  if [ -z "$sl" ] || ! fetch_one $h $n; then
    FT[$h.$n]=$(( ${FT[$h.$n]:-0} + 1 )); [ $(( FT[$h.$n] % 20 )) = 1 ] && log "WARN END $h $n rc $rc seen but summary or log not fetched (try ${FT[$h.$n]}); kept"
    return 1
  fi
  rm $f
  # M9: stopped from outside (rc 137/143) or no results file while rc is not 124 = no result; run again from the start, at most NORESULT_MAX times.
  # X3: never when this attempt's xml or log has a failed test. X2: a no-result attempt goes to noresult.txt only (not summary_all.tsv), its files renamed
  if { [ "$rc" = 137 ] || [ "$rc" = 143 ] || { [ ! -s $R/fetched/$h/results/$n.xml ] && [ "$rc" != 124 ]; }; } \
     && ! grep -qE '<failure|<error' $R/fetched/$h/results/$n.xml 2>/dev/null && ! grep -qE 'cocotb\.regression +[^ ]+ failed *$' $R/fetched/$h/logs/$n.log \
     && [ "$(noresult_count $n)" -lt $NORESULT_MAX ]; then
    echo -e "$(date '+%F %T')\t$n\t$h\trc $rc\t$sl" >> $Q/noresult.txt; log "NORESULT $h $n rc $rc; requeued from the start"; rm -rf $Q/claim/$n
    mv $R/fetched/$h/logs/$n.log $R/fetched/$h/logs/$n.log.noresult.$t0; [ -e $R/fetched/$h/results/$n.xml ] && mv $R/fetched/$h/results/$n.xml $R/fetched/$h/results/$n.xml.noresult.$t0; return 0
  fi
  log "END $h $n rc $rc cpus $cpus"
  echo -e "$h\t$n\t$rc\t$(( $(date +%s) - t0 ))\t$cpus" >> $Q/finished.tsv
  echo -e "$h\t$sl" >> $Q/summary_all.tsv
  # summary: name tests pass fail skip rc wall host cores; a run fails on rc, a failure, or no passing test
  bad=$(echo "$sl" | awk -F'\t' '{print ($6!=0 || $4!=0 || $3==0) ? 1 : 0}')
  [ "$rc" = 0 ] && [ "$bad" = 0 ] || echo "$(date '+%F %T') $h $n rc $rc summary: $sl" >> $Q/FAIL.txt
}

noresult_count() { { cut -f2 $Q/noresult.txt 2>/dev/null; awk '{print $4}' $Q/died.txt 2>/dev/null; } | grep -cx "$1"; }   # N4: NORESULT and DIED together

attempt_check() {  # host run -> 0 CLEAN (this attempt's log and xml saved as fetched/<host>/*/<run>.*.attempt.<t0>), 1 FAILED, 2 not confirmed (N1)
  local h=$1 n=$2 RR t0 st; RR=$(hcol $h 3); read t0 _ < $Q/run/$h/$n
  st=$(hxp $h "a=1; b=1; [ -e $RR/results/$n.xml ] && { grep -qE '<failure|<error' $RR/results/$n.xml; a=\$?; }; [ -e $RR/logs/$n.log ] && { grep -qE 'cocotb\.regression +[^ ]+ failed *\$' $RR/logs/$n.log; b=\$?; }
               if [ \$a = 0 ] || [ \$b = 0 ]; then echo FAILED; elif [ \$a = 1 ] && [ \$b = 1 ]; then echo CLEAN; fi" 2>/dev/null | grep -xE 'FAILED|CLEAN')   # F2: a read error (grep rc 2) answers nothing
  [ "$st" = FAILED ] && return 1
  [ "$st" = CLEAN ] || return 2
  mkdir -p $R/fetched/$h/logs $R/fetched/$h/results
  hxp $h "cat $RR/logs/$n.log 2>/dev/null; true" > $R/fetched/$h/logs/$n.log.attempt.$t0 || return 2
  hxp $h "cat $RR/results/$n.xml 2>/dev/null; true" > $R/fetched/$h/results/$n.xml.attempt.$t0 || return 2
  [ -s $R/fetched/$h/results/$n.xml.attempt.$t0 ] || rm -f $R/fetched/$h/results/$n.xml.attempt.$t0
}

mark_failed() {  # host run why: a run with a failed test is FAIL and never requeued (director decision 1)
  local h=$1 n=$2 why=$3 t0 cpus u
  read t0 cpus u < $Q/run/$h/$n; fetch_one $h $n || true
  echo -e "$h\t$n\t-\t-\t-\t-\tFAILED_$why\t-\t-\t$cpus" >> $Q/summary_all.tsv
  echo -e "$h\t$n\tFAILED_$why\t$(( $(date +%s) - t0 ))\t$cpus" >> $Q/finished.tsv
  echo "$(date '+%F %T') $h $n failed test seen before $why; FAIL, not requeued" >> $Q/FAIL.txt
  log "FAIL $h $n: a failed test was seen before $why; not requeued"; rm -f $Q/run/$h/$n
}

stop_run() {  # host run mode(requeue|keep) reason: stop the whole session of the run (B3), then requeue or keep out (M8)
  local h=$1 n=$2 mode=$3 why=$4 RR rc; RR=$(hcol $h 3)
  hxp $h "cd $RR || exit 1; [ -e done/$n ] || [ -e results/$n.xml ] && exit 3; s=\$(cat pid/$n 2>/dev/null); [[ \"\$s\" =~ ^[0-9]+\$ ]] && [ \$s -gt 1 ] || exit 1
          pkill -KILL -s \$s   # N2: KILL only (a TERMed vvp makes cocotb write the running test as failed)
          for i in \$(seq 30); do sleep 1; ps -eo sid= | awk -v s=\"\$s\" '\$1==s{f=1} END{exit f ? 1 : 0}' && break; done   # F1: wait up to 30 s for the session to empty
          ps -eo sid= | awk -v s=\"\$s\" '\$1==s{f=1} END{exit f ? 1 : 0}' || exit 1
          mv pid/$n pid/$n.stopped.\$(date +%s); rm -f done/$n"
  rc=$?
  if [ $rc = 3 ]; then log "STOP $h $n skipped: it has just ended (done marker); recorded as ended"; return 0; fi
  [ $rc = 0 ] || { log "WARN stop of $n on $h not confirmed (rc $rc: unreachable or still alive); tried again next round"; return 1; }
  after_stop $h $n "$mode" "$why"
}

after_stop() {  # host run mode why: the session is gone; FAIL if a failed test shows, else release or keep; not confirmed -> q/pending/<run>, looked at next round (N1)
  local h=$1 n=$2 mode=$3 why=$4 st; mkdir -p $Q/pending
  attempt_check $h $n; st=$?
  if [ $st = 2 ]; then echo "$h $mode $why" > $Q/pending/$n; log "WARN $n on $h stopped but its log/xml not read; not requeued, looked at again next round"; return 0; fi
  rm -f $Q/pending/$n
  if [ $st = 1 ]; then mark_failed $h $n stop; return 0; fi
  rm -f $Q/run/$h/$n
  if [ "$mode" = requeue ]; then rm -rf $Q/claim/$n; echo -e "$(date '+%F %T')\t$n\t$h\t$why" >> $Q/released.txt; log "RELEASED $h $n ($why); no result, requeued from the start"
  else touch $Q/claim/$n/stopped; echo -e "$(date '+%F %T')\t$n\t$h\t$why" >> $Q/stopped.txt; log "STOPPED $h $n ($why); not requeued"; fi
}

claim_next() {  # host maxwall(s, 0 = none) -> run name
  local h=$1 maxw=$2 fac n est hs a
  fac=$(hcol $h 5); fac=${fac:-10}; [ "$maxw" -gt 0 ] && [ "$fac" -lt "$UNTIL_FAC" ] && fac=$UNTIL_FAC
  while IFS=$'\t' read -r n est hs a; do
    [ -d $Q/claim/$n ] && continue
    [ "$hs" = any ] || [[ ",$hs," == *",$h,"* ]] || continue
    [ "$maxw" -gt 0 ] && [ $(( est * fac / 10 + UNTIL_MARGIN )) -ge "$maxw" ] && continue
    mkdir $Q/claim/$n 2>/dev/null && { echo $n; return; }
  done < $Q/jobs.tsv
}

start() {  # host run cpus until
  local h=$1 n=$2 c=$3 u=$4 T RR a est
  T=$(hcol $h 2); RR=$(hcol $h 3)
  a=$(awk -F'\t' -v n=$n '$1==n{print $4}' $Q/jobs.tsv); est=$(awk -F'\t' -v n=$n '$1==n{print $2}' $Q/jobs.tsv)
  local t0; t0=$(date +%s); unset "MISS[$h.$n]"                          # Y4
  echo "$h $c" > $Q/claim/$n/host; mkdir -p $Q/run/$h; echo "$t0 $c $u" > $Q/run/$h/$n
  # B1: the whole launcher (cp, counting) runs on the slot's cores at nice; B5: hx closes fd 8; X1/Z3: old done, results, pid go first, t0 marks this attempt; N3: ';' (with '&&' the '&' covers the list and ssh waits for the run)
  if hx $h "rm -f $RR/done/$n $RR/results/$n.xml $RR/pid/$n; setsid nohup taskset -c $c nice -n $NICE bash $RR/r5_launch.sh $RR $T $n $c $NICE $TO $t0 $a > /dev/null 2>&1 < /dev/null &"; then
    log "START $h $n cpus $c est_fw_s $est"
  else  # M4: keep the claim and the run record; ALIVE, DONE or DIE_ROUNDS decide in the next rounds
    log "WARN start of $n on $h: ssh failed; kept as started, the next rounds decide (ALIVE/DONE/DIED)"
  fi
}

cpuset() { echo "$1" | tr ',' '\n' | awk -F- 'NF==2{for(i=$1;i<=$2;i++) print i; next} NF{print}' | sort -n | tr '\n' ' '; }
free_slots() {  # host -> free slot indices; a slot line is busy when the running runs overlapping its cpus are as many as the lines with the same cpus (N3)
  local h=$1 i j f k cs busy same
  for i in "${!SL_H[@]}"; do
    [ "${SL_H[$i]}" = "$h" ] || continue
    cs=" $(cpuset ${SL_C[$i]})"; busy=0; same=0
    for j in "${!SL_H[@]}"; do [ "${SL_H[$j]}" = "$h" ] && [ "${SL_C[$j]}" = "${SL_C[$i]}" ] && same=$((same + 1)); done
    for f in $Q/run/$h/*; do
      [ -e "$f" ] || continue
      for k in $(cpuset $(awk '{print $2}' $f)); do [[ "$cs" == *" $k "* ]] && { busy=$((busy + 1)); break; }; done
    done
    [ $busy -lt $same ] && echo $i
  done
}

cmd_check() {
  need_commit; mkdir -p $Q/claim $Q/run $R/fetched
  exec 9>$Q/dispatch.lock; flock -n 9 || { echo "check refused: the dispatcher is running (it would overwrite r5_launch.sh under live runs; N9)"; exit 2; }   # F3: held until check ends
  local ref=$(mktemp -d) h want got RR T tools r
  git -C $REPO archive $COMMIT -- . ':(exclude)evidence' ':(exclude)gds' | tar -x -C $ref
  want=$(bash -c "$(manifest $ref)"); rm -rf $ref
  for h in $(hosts_all); do
    T=$(hcol $h 2); RR=$(hcol $h 3)
    [ -n "$T" ] || { echo "$h: not in hosts.conf"; continue; }
    got=$(hxp $h "$(manifest $T)") || got=unreachable
    hx $h "mkdir -p $RR/logs $RR/results $RR/done $RR/pid $RR/mods && cat > $RR/r5_launch.sh.tmp && mv $RR/r5_launch.sh.tmp $RR/r5_launch.sh" < <(launch_text)   # F3: new file, then mv
    hx $h "cat > $RR/r5_state.sh.tmp && mv $RR/r5_state.sh.tmp $RR/r5_state.sh" < <(state_text)
    hcol $h 4 | hx $h "cat > $RR/env.sh"
    tools=$(hxp $h ". $RR/env.sh; iverilog -V 2>&1 | head -1; python3 -c 'import cocotb; print(\"cocotb\", cocotb.__version__)' 2>&1 | tail -1; python3 -c 'import cocotbext' 2>/dev/null && echo cocotbext yes || echo cocotbext no" | tr '\n' ';')
    if [ "$got" = "$want" ]; then echo "$COMMIT $want" > $Q/check_$h.ok; r=OK; else rm -f $Q/check_$h.ok; r="MISMATCH (want $want got $got)"; fi
    if [ ! -e $Q/COMMIT ] && [ -n "$(hx $h "ls $RR/done 2>/dev/null")" ]; then rm -f $Q/check_$h.ok; r="REFUSED: $RR/done holds markers but q/ is new (an old run folder: move it away first)"; fi   # X1
    echo "$h: tree $T $r; $tools"; log "CHECK $h $r; $tools"
  done
}

cmd_prepare() {
  need_commit
  for h in $(hosts_all); do
    T=$(hcol $h 2)
    if hx $h "[ -e $T ]"; then echo "$h: $T exists, left alone"; continue; fi
    git -C $REPO archive $COMMIT -- . ':(exclude)evidence' ':(exclude)gds' | hxp $h "mkdir -p $T && tar -x -C $T" && echo "$h: $T from $COMMIT"
    [ -d $Q ] && log "PREPARE $h $T from $COMMIT"
  done
}

cmd_dry() {
  local tmp=$(mktemp) i n est hs
  jobs_build $tmp; slots_read
  echo "jobs $(wc -l < $tmp), work $(awk -F'\t' '{s+=$2} END{printf "%.1f", s/3600}' $tmp) h (fpga-work seconds); longest 12:"
  head -12 $tmp | awk -F'\t' '{printf "  %-28s %6d s  hosts %s\n", $1, $2, $3}'
  echo "slots:"; for i in "${!SL_H[@]}"; do echo "  ${SL_H[$i]} cpus ${SL_C[$i]} until ${SL_U[$i]}"; done
  for h in "${!MEM[@]}"; do echo "  mem $h ${MEM[$h]} MiB"; done
  echo "first assignment (one job per slot, ignoring remote state):"
  i=0; while IFS=$'\t' read -r n est hs _; do
    [ $i -lt ${#SL_H[@]} ] || break
    [ "$hs" = any ] || [[ ",$hs," == *",${SL_H[$i]},"* ]] || continue
    echo "  ${SL_H[$i]}:${SL_C[$i]} <- $n ($est s)"; i=$((i+1))
  done < $tmp
  rm -f $tmp
  if [ "$COMMIT" = __COMMIT__ ]; then echo "identity: not checked (COMMIT is the placeholder)"; else need_commit; identity && echo "identity: OK for $COMMIT"; fi
}

cmd_status() {
  local tot cl
  [ -s $Q/jobs.tsv ] || { echo "no q/jobs.tsv yet"; return; }
  tot=$(wc -l < $Q/jobs.tsv); cl=$(cut -f1 $Q/jobs.tsv | while read n; do [ -d $Q/claim/$n ] && echo; done | wc -l)
  echo "commit $(cat $Q/COMMIT 2>/dev/null); jobs $tot, claimed $cl, finished $(cat $Q/finished.tsv 2>/dev/null | wc -l), FAIL $(cat $Q/FAIL.txt 2>/dev/null | wc -l), died $(cat $Q/died.txt 2>/dev/null | wc -l), released $(cat $Q/released.txt 2>/dev/null | wc -l), stopped $(cat $Q/stopped.txt 2>/dev/null | wc -l), noresult $(cat $Q/noresult.txt 2>/dev/null | wc -l)"
  echo "  unclaimed: $(cut -f1 $Q/jobs.tsv | while read n; do [ -d $Q/claim/$n ] || echo -n "$n "; done)"
  for d in $Q/run/*; do [ -d $d ] && echo "  running on $(basename $d): $(ls $d | wc -l) ($(ls $d | tr '\n' ' '))"; done
  echo "  unclaimed work $(cut -f1,2 $Q/jobs.tsv | while IFS=$'\t' read n e; do [ -d $Q/claim/$n ] || echo $e; done | awk '{s+=$1} END{printf "%.1f", s/3600}') h (fpga-work seconds)"
}

cmd_fetch() {
  for h in $(hosts_all); do
    RR=$(hcol $h 3); mkdir -p $R/fetched/$h
    if [ "$h" = "$LOCAL" ]; then rsync -a --exclude mods --exclude pid $RR/ $R/fetched/$h/; else timeout 1800 rsync -a --rsync-path="taskset -c $(host_cpus $h) nice -n $NICE rsync" --exclude mods --exclude pid "$h:$RR/" $R/fetched/$h/; fi && echo "$h fetched" || echo "$h fetch FAILED (rc $?)"   # Y6, N7
  done
}

cmd_stop() {  # run mode reason
  local n=${1:?run} mode=${2:?requeue or keep} why=${3:-by hand}
  [ "$mode" = requeue ] || [ "$mode" = keep ] || { echo "mode is requeue or keep"; exit 2; }
  mkdir -p $Q/stopreq; echo "$mode $why" > $Q/stopreq/$n; echo "stop request written: q/stopreq/$n ($mode $why); the running dispatcher acts on it next round"
}

cmd_run() {
  need_commit; mkdir -p $Q/claim $Q/run $Q/stopreq $R/fetched
  exec 8>$Q/dispatch.lock; flock -n 8 || { echo "another dispatcher holds q/dispatch.lock"; exit 1; }
  identity || { echo "refused: tables, tree or q/ do not belong to $COMMIT (B4)"; exit 2; }
  if [ ! -s $Q/jobs.tsv ]; then
    jobs_build $Q/jobs.tsv 2>>$Q/dispatch.log; echo "$COMMIT" > $Q/COMMIT; log "JOBS $(wc -l < $Q/jobs.tsv) built (blind=$BLIND) for $COMMIT, longest first"
  fi
  [ "$(cut -f1 $Q/jobs.tsv | sort | md5sum)" = "$(jobs_build /dev/stdout 2>/dev/null | cut -f1 | sort | md5sum)" ] || { echo "refused: q/jobs.tsv does not hold the runs of the tables (B4)"; exit 2; }
  declare -A MISS UNR HOLD STALLED; declare -gA FT
  local slots_md5="" h s n f d load rss now i maxw young started a u r mode why m left run
  log "DISPATCH begin pid $$ commit $COMMIT (pinned ${DISP_CPUS:-no})"
  while :; do
    slots_read
    m=$(md5sum < $R/slots.conf | cut -c1-8); [ "$m" = "$slots_md5" ] || { log "SLOTS $m: $(sed 's/#.*//' $R/slots.conf | grep -v '^\s*$' | tr '\n' ';')"; slots_md5=$m; }
    for h in $(hosts_all); do
      RR=$(hcol $h 3); [ -n "$RR" ] || { log "WARN $h not in hosts.conf"; continue; }
      s=$(hxp $h "bash $RR/r5_state.sh $RR" 2>/dev/null)
      if [ -z "$s" ]; then   # M7
        UNR[$h]=$(( ${UNR[$h]:-0} + 1 )); log "WARN $h unreachable or no answer (${UNR[$h]})"
        [ ${UNR[$h]} = $UNREACH_ROUNDS ] && log "UNREACHABLE $h for $UNREACH_ROUNDS rounds; its runs: $(ls $Q/run/$h 2>/dev/null | tr '\n' ' ')"
        continue
      fi
      UNR[$h]=0
      for f in $Q/run/$h/*; do
        [ -e "$f" ] || continue; n=$(basename $f)
        if [ -e $Q/pending/$n ]; then read _ mode why < $Q/pending/$n; after_stop $h $n "$mode" "$why"; continue; fi   # N1
        d=$(echo "$s" | grep "^DONE $n "); read _ _ drc dt0 <<< "$d"; read ft0 _ < $f
        if [ -n "$d" ] && [ "${dt0:-}" != "$ft0" ]; then log "STALE DONE $h $n (marker of attempt ${dt0:-none}, this attempt $ft0): ignored"; d=""; fi   # X1
        if [ -n "$d" ]; then finish $h $n $drc || true
        elif a=$(echo "$s" | grep "^ALIVE $n "); then
          MISS[$h.$n]=0; a=${a##* }
          if [ "$a" -ge $STALL_S ]; then [ -n "${STALLED[$h.$n]:-}" ] || log "STALL $h $n log not grown for $a s (not stopped; decide by hand)"; STALLED[$h.$n]=1; else unset "STALLED[$h.$n]"; fi
          read _ _ u < $f; now=$(date +%s)
          if [ "${u:-0}" -gt 0 ] && [ $now -ge "$u" ]; then stop_run $h $n requeue "seat until $(date -d @$u '+%F %T')" || true; fi   # B2
        else
          MISS[$h.$n]=$(( ${MISS[$h.$n]:-0} + 1 ))
          if [ ${MISS[$h.$n]} -ge $DIE_ROUNDS ]; then
            read _ _ u < $f
            if [ "${u:-0}" -gt 0 ] && [ $(date +%s) -ge "$u" ]; then unset "MISS[$h.$n]"; after_stop $h $n requeue "seat until $(date -d @$u '+%F %T') (session found gone)"; continue; fi   # F1: an until stop, not counted as DIED
            if [ -e $Q/stopreq/$n ]; then read mode why < $Q/stopreq/$n; unset "MISS[$h.$n]"; after_stop $h $n "$mode" "$why (found dead)"; rm -f $Q/stopreq/$n; continue; fi   # N8, F4: the mode of the request
            attempt_check $h $n; st=$?
            if [ $st = 1 ]; then unset "MISS[$h.$n]"; mark_failed $h $n died                         # X3
            elif [ $st = 2 ]; then log "WARN DIED $h $n: log/xml not read; not requeued, looked at again next round"   # N1
            else
              unset "MISS[$h.$n]"; echo "$(date '+%F %T') $h $n" >> $Q/died.txt; rm $f                 # Y4
              if [ "$(noresult_count $n)" -le $NORESULT_MAX ]; then log "DIED $h $n (no process, no done marker); requeued"; rm -rf $Q/claim/$n
              else log "DIED $h $n; attempts without a result over NORESULT_MAX: not requeued (N4)"; fi
            fi
          fi
        fi
      done
      for r in $Q/stopreq/*; do   # M8: stop requests for runs on this host
        [ -e "$r" ] || continue; n=$(basename $r)
        if [ -e $Q/run/$h/$n ]; then read mode why < $r; stop_run $h $n "$mode" "$why" && rm -f $r; fi
      done
      [ -e $R/PAUSE_$h ] || [ -e $R/PAUSE_ALL ] && continue
      [ -e $Q/check_$h.ok ] && [ "$(cut -d' ' -f1 $Q/check_$h.ok)" = "$COMMIT" ] || { log "WARN $h has no check for $COMMIT; nothing started there"; continue; }
      load=$(echo "$s" | awk '/^LOAD/{print $2}'); rss=$(echo "$s" | awk '/^RSS/{print $2}')
      if ! python3 -c "import sys; sys.exit(0 if ${load:-99} < $LOAD_MAX else 1)"; then
        [ -n "${HOLD[$h]:-}" ] || log "HOLD $h load $load >= $LOAD_MAX: no new run"; HOLD[$h]=1; continue
      fi
      [ -n "${HOLD[$h]:-}" ] && { log "RESUME $h load $load"; unset "HOLD[$h]"; }
      started=0; now=$(date +%s)
      for i in $(free_slots $h); do
        [ $started -lt $START_PER_ROUND ] || break
        if [ -n "${MEM[$h]:-}" ]; then
          young=$(cat $Q/run/$h/* 2>/dev/null | awk -v t=$now -v y=$YOUNG_S '$1 > t - y' | wc -l)
          [ $(( ${rss:-0} + (young + 1) * MEM_PER_RUN )) -le ${MEM[$h]} ] || break
        fi
        maxw=0; if [ ${SL_U[$i]} -gt 0 ]; then maxw=$(( SL_U[$i] - now )); [ $maxw -gt 0 ] || continue; fi
        n=$(claim_next $h $maxw); [ -n "$n" ] || continue
        start $h $n "${SL_C[$i]}" "${SL_U[$i]}"; started=$((started + 1))
      done
    done
    for r in $Q/stopreq/*; do [ -e "$r" ] || continue; n=$(basename $r); ls $Q/run/*/$n > /dev/null 2>&1 || { log "WARN stop request for $n, which is not running; removed"; rm -f $r; }; done
    left=$(cut -f1 $Q/jobs.tsv | while read n; do [ -d $Q/claim/$n ] || echo; done | wc -l); run=$(find $Q/run -type f | wc -l)
    [ $left = 0 ] && [ $run = 0 ] && { log "ALL_DONE"; echo ALL_DONE > $Q/ALL_DONE; exit 0; }
    sleep $SLEEP 8>&-   # Z1
  done
}

case "${1:-}" in
  prepare) cmd_prepare ;; check) cmd_check ;; dry) cmd_dry ;; run) cmd_run ;; status) cmd_status ;; fetch) cmd_fetch ;;
  stop) shift; cmd_stop "$@" ;;
  *) sed -n '2,10p' "$0"; exit 2 ;;
esac
