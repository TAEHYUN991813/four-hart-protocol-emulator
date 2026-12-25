#!/bin/bash
# [r2 사본 12-23, PREREG_board_newfw_ADD1.md] 입력 음성 판정을 first_mismatch_r2.py(캡처의 주기 표본 위상)로, 무장 전 재시도에 Labtoolstcl 44-199 를 더한 것만 다름
# [12-23 새 펌웨어 사본] v2 재생기 y03 비트(278a2d1c, 무변경)로 새 펌웨어 재생 행을 돌리는 실행기. run_replay_v2_y03.sh(sha256 eb1431e756814d7f)에서 make_runner_newfw.py 로 만듦. 바꾼 것: 비트·탐침 이름 기본값, 행 표·창 계획·재생표를 board_newfw 에서 읽음, kind own 행의 기대값 음성(같은 캡처), kind ownin(입력 음성) 판정. 판정기와 PASS 규칙은 같음
# [12-22 y03 사본, r14 기반] 재생기 y03 비트(strip OK)로 055/000 을 재생하는 실행기: 적재 직전 허용 목록 검사, y03 쉼·핀 관문. 재생기 y03 비트가 strip OK 를 받은 뒤에만 쓸 수 있음
# r13 12-18 sub2 (r12 는 set -u 에서 PRECHECK_ONLY 미설정 시 70 행 unbound 로 죽음 → ${PRECHECK_ONLY:-} 로 고침, 그 밖은 r12 와 같음). r12 내역: sub2 (지휘 04:1x, r10·r11 은 다른 판이라 이름 r12): r9 사본, 용량 검사를 행 표 play 열의 실제 적재표 행 수로 셈(dry_r9_v3 와 같음, 반복 압축표용) + PRECHECK_ONLY=1 이면 보드 전 검사만 하고 끝. 판정 규칙 불변
# ADD9g r3 실행기(12-17): sub2 r2(play_board_r3 보드 복사 + connect_hw_server 재시도) 와 sub3 r1(stitch_csv_r1.py + T_IN/T0 0 행 검사)을 합친 판, 판정 규칙은 같음
# r4 12-17 sub3: r3 사본, 창 i>0 트리거 값을 eq24'hXXXXXX(16 진)로 씀(r0~r3 의 eq24'dN 은 Vivado 가 거부해 무장 실패). 그 밖에는 r3 와 같음
# r5 12-17 sub3: r4 사본, ①트리거 문자열을 wtrig 함수 하나로 만들고 ②보드에 닿기 전에 모든 행·창의 트리거가 Vivado 비교값 문법 eq<폭>'<h|b|u><숫자> 인지 건식 검사(어긋나면 STOP). 그 밖에는 r4 와 같음
# r6 12-17 sub3: r5 사본, 이어 붙이기를 stitch_csv_r2.py(창 i>0 TRIGGER 표시 지움)로 바꿈. 그 밖에는 r5 와 같음
# r7 12-17 sub3: r6 사본, ①보드 복사 play_board_r3.py -> play_board_r4.py(PLA3 허용) ②시작 시 행마다 재생표 행 수가 이 비트 재생기 용량(input_player.v mem 깊이, 비트 폴더에서 읽음) 이하인지 검사. 그 밖에는 r6 와 같음
# r8 12-17 sub3: r7 사본, 이어 붙이기를 stitch_csv_r3.py(창 안 ila_ts 32 bit wrap 풀기)로 바꿈. 그 밖에는 r7 과 같음
# r9 12-17 sub3: r8 사본, sigrok/JX 경로에서 norm13 앞에 add9j/crop_prestart.py(재생 시작 T_IN 앞 표본 제외, PREREG ADD9j)를 넣음. 그 밖에는 r8 과 같음
# ADD9g 실행기(run_board_replay_add9f.sh 사본): 행마다 add9g/plan/<job>.json 의 창 수만큼 같은 표를 다시 재생하고, 창 0 은 ui_in_w 트리거, 창 i 는 play_t eq24 (B_i>>2) 트리거로 잡아 stitch_csv.py 로 이어 붙인 뒤 기존 판정기로 판정, 무효 표지 ADD9G_INVALID
# ADD9d 실행기(run_board_replay_add9c_r2.sh 사본, OWN 판정만 own_replay_judge_d.py --pre-start 1 로 바꿈; chg 저장 필수라 항상 켬). 원 설명: r2 12-17 11:1x (sub2): two fixes only, see comments on the scp line and DEPTH line
# ADD9c 재생 실행기(run_board_replay_add9b.sh 사본, 행 표만 ROWS 로 받음; 원 설명: ADD9b 재생 실행기(run_board_replay.sh 사본, sub2 12-17, PREREG_ALLPROTO_ADD9b): chg 비트 필수(저장 chg==1 OR ila_ts[12] R), 행 표 replay/add9b_rows.tsv(35 행), OWN 4 행은 own_replay_judge --watch ffff, sigrok 31 행은 norm13 --pcol uio_in -> run_allproto_v2 judge(1200 s), 대조 055·000 가 PASS 아니면 끝에 ADD9C_INVALID
# usage: [MOCK=1] [MOCK_SKEW=N] run_board_replay.sh <play bit build dir> [job ...]   (rows: ROWS=replay 안 add9c_rows_64k.tsv 또는 add9c_rows_256k.tsv; no job = all rows)
# 판정 줄: ALLPROTO <fw> BOARD_OWN_JUDGE:<PASS|PASS_PARTIAL|FAIL|SHORT> ... replay=t0 <hex> t_in <hex>  (지휘 12-17, ADD14b 6f2eb1f5 판정기)
set -u
V4=<work>/GATE/v2_20261220/board_newfw   # nf: rows, plans, tables, expectations
rp() { case $1 in nf/*) echo $V4/${1#nf/};; *) echo $G/$1;; esac; }                 # nf: a row path 'nf/...' is under board_newfw, any other under allproto
pl() { [ -f $V4/plan/$1.json ] && echo $V4/plan/$1.json || echo $G/add9g/plan/$1.json; }   # nf: window plan
Y03=<work>/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
BITF=${Y03_BITF:-zcu104_demo_y03_strip.bit}; LTXF=${Y03_LTXF:-zcu104_demo_y03.ltx}   # y03: the strip-OK bit and its probes in the build dir
R=<work>
G=$R/GATE/allproto_board_20261216; H=$G/board_run; X=$G/expect
ZE=$Y03/zcu_exec_y03.sh
PH=$R/PMOD_HEALTH_20261125
D=$G/replay; MOCK=${MOCK:-0}; PRESET=0
BIT=$(cd "${1:?bit build dir}" && pwd); shift
BITMD5=$(md5sum < $BIT/$BITF | cut -c1-8)
MAP=$(basename $BIT | sed 's/^zcu104_demo_//')
Z=${ZCU_HOST:-xilinx@<private address>}
O=${REPLAY_OUT:-$R/40_BOARD_EVIDENCE_20261119/replay_${BITMD5}_$(date +%Y%m%d_%H%M)}
mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/rows
cp -r $0 $D/*.py $V4/replay/${ROWS:=newfw_rows.tsv} $V4/tools $V4/plan $V4/rexp $G/add10/ila_cap_sq.tcl $G/add13/norm13.py $G/add14b/own_replay_judge.py $G/add14b/own_replay_judge_d.py $G/add9x/w/tools/own_replay_judge_uio.py $G/add9f/apply_scale.py $G/add9g/stitch_csv.py $G/add9g/stitch_csv_r1.py $G/add9g/stitch_csv_r2.py $G/add9g/stitch_csv_r3.py $G/add9j/crop_prestart.py $G/add9g/plan $O/05_scripts/
RES=$O/RESULT_lines.txt; : >> $RES
log() { echo "$(date +%T) $*" | tee -a $O/03_logs/run.txt; }
line() { echo "$*" | tee -a $RES; }
# ADD12b 4 절 storage condition plus the player's input (ui_in_w) so row 0 is stored for t0; heartbeat ila_ts bit 12
# trigger: ui_in_w = 0x00, the one clock between player active (UIMASK 0xFF, ui_o still 0) and row 0; the idle host holds CS_N high
# (ILA depth 32768 on this bit: a trigger_now at arm would spend the buffer on heartbeats during the ssh start)
# [09:1x] a compare value with B in every bit is an AND (all bits toggling at once), so run 0907 stored only heartbeats.
# Now: store every 2^p clocks (ila_ts bit p-1 rising), the smallest p >= 1 that keeps the row's end_clk inside depth 32768
# (2000 samples spare); the judge then checks the state of every sample (--watch 0000, no change-timing rule).
sq_for() { python3 -c "import json; e=json.load(open('$1'))['end_clk']; p=next(p for p in range(1, 9) if e / 2 ** p + 2000 <= 32700); print(p, 'ila_ts eq32\'b' + 'X' * (32 - p) + 'R' + 'X' * (p - 1))"; }
WATCH=0000
# chg bit (director 12-17 09:2x, zcu104_allproto_play_chg_*): probe 'chg' = any change of ui_in/uo_out/uio_in/uio_oe,
# storage 'chg == 1 OR heartbeat' stores every change; the judge then keeps its change-time rule on every bit (--watch ffff)
CHG=0; grep -q '"name": "chg"' $BIT/$LTXF && CHG=1
[ $CHG = 1 ] && WATCH=ffff
DEPTH=$(grep -m1 -oE "ILA_CFG depth [0-9]+" $(ls $BIT/build.log $BIT/build_orig.log 2>/dev/null | head -1) 2>/dev/null | awk '{print $3}'); DEPTH=${DEPTH:-32768}
[ $CHG = 1 ] || [ $MOCK = 1 ] || { echo "STOP: ADD9b needs the chg bit (no chg probe in $BIT/$LTXF)"; exit 2; }
[ $MOCK = 0 ] || { echo "STOP: ADD9g has no mock mode (use add9g/mock_windows.py + stitch_csv.py)"; exit 2; }
# ADD9g: the bit must carry the probes the runner and judges look up by name (ltx), play_t 24 bits, ILA depth 65536
for pn in ui_in_w uo_out uio_in uio_oe ila_ts chg pad_in play_t; do grep -q "\"name\": \"$pn\"" $BIT/$LTXF || { echo "STOP: probe $pn not in $BIT/$LTXF"; exit 2; }; done
[ "$DEPTH" = 65536 ] || { echo "STOP: ADD9g plans are for ILA depth 65536, bit has $DEPTH"; exit 2; }
wtrig() { python3 -c "import json; b=json.load(open('$1'))['windows'][$2]['B_board']; print('ui_in_w eq8\'h00' if $2 == 0 else 'play_t eq24\'h%06X' % (b >> 2))"; }   # r5: one trigger-string builder for the dry check and the arming
# r5 dry check (director 12-17, after the 'd radix arming failure): every window trigger of every row must match the
# Vivado compare-value syntax eq<width>'<h|b|u><digits> before anything touches the board
TRIG_BAD=0
while IFS=$'\t' read -r job _r; do
  [ "$job" = job ] || [ "${job:0:1}" = "#" ] && continue
  nw=$(python3 -c "import json; print(len(json.load(open('$(pl $job)'))['windows']))") || { echo "STOP: no plan for $job"; exit 2; }
  for w in $(seq 0 $((nw - 1))); do t=$(wtrig $(pl $job) $w); v=${t#* }
    [[ $v =~ ^eq[0-9]+\'[hbu][0-9A-Fa-fXx]+$ ]] && echo "TRIG_OK $job w$w $t" || { echo "TRIG_BAD $job w$w '$t'"; TRIG_BAD=1; }
  done
done < $V4/replay/$ROWS
[ $TRIG_BAD = 0 ] || { echo "STOP: trigger string fails the Vivado compare-value syntax"; exit 2; }
# r7: table rows must fit the player of this bit (input_player.v mem [0:N-1] in the bit's source copy; 65536 / 262144 /
# 327680 for the 64k / 256k / PLA3 bits); the limit is read from the bit, not written here
PCAP=$(grep -hoE "\[0:[0-9]+\]" $BIT/source_scratch/zcu104_demo/rtl/input_player.v 2>/dev/null | sed -E 's/\[0:([0-9]+)\]/\1/' | sort -n | tail -1)
[ -n "$PCAP" ] && PCAP=$((PCAP + 1)) || { echo "STOP: no input_player.v mem depth under $BIT/source_scratch"; exit 2; }
while IFS=$'\t' read -r job _fw _kind play _r; do
  [ "$job" = job ] || [ "${job:0:1}" = "#" ] && continue
  nr=$(python3 -c "import json,sys; p='$(rp $play)'; print(sum(1 for l in open(p) if l.strip() and not l.startswith('#')) if p.endswith('.tsv') else json.load(open(p))['rows'])")   # r12: count the loaded table (rows tsv play column), as dry_r9_v3
  [ "$nr" -le "$PCAP" ] && echo "ROWS_OK $job $nr of $PCAP" || { echo "STOP: $job table $nr rows, player holds $PCAP"; exit 2; }
done < $V4/replay/$ROWS
allow_local $BIT/$BITF || exit 11   # y03 allowlist
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS rows=$ROWS bit=$BITMD5 out=$O (board untouched)"; exit 0; }   # r12: stop after the pre-board checks (use with REPLAY_OUT outside the evidence folder)
log "REPLAY_RUN ADD9b bit $BITMD5 ($BIT) md5 $(md5sum < $BIT/$BITF | cut -c1-32) ila depth $DEPTH mock $MOCK chg $CHG watch $WATCH out $O"
md5sum $BIT/$BITF $BIT/$LTXF > $O/03_logs/md5.txt 2>&1
zrun() { ZCU_HOST=$Z ZE_TIMEOUT=${2:-60} bash $ZE mmio pe_ap env PE_PRESET=$PRESET PYTHONDONTWRITEBYTECODE=1 $1; }
CHIP_ON=0
restore() {
  [ $MOCK = 1 ] && { log "REPLAY_END (mock)"; return; }
  [ $CHIP_ON = 1 ] && chip_guard $Z pe_ap $BITMD5 >> $O/chip_guard.log 2>&1 && zrun "python3 -B -c \"from pe_demo import open_chip; c = open_chip(); c.stop(); print('STOPPED')\"" >> $O/03_logs/restore.txt 2>&1
  bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt
  log "REPLAY_END"
}
trap restore EXIT
if [ $MOCK = 0 ]; then
  source $R/BOARD_STAGE_PIPELINE/chip_guard.sh
  [ "${ACCEPT_SKIP:-0}" = 1 ] || [ -f $BIT/BIT_ACCEPTED_$BITMD5 ] || { log "STOP: $BIT has no BIT_ACCEPTED_$BITMD5 (run accept_bit_y03.sh first)"; exit 11; }
  cat $BIT/built_from.txt $BIT/built_from_orig.txt 2>/dev/null | grep -qE "07_WT/v2_c1c2_20261220 .*886ffd37" || { log "STOP: the bit is not built from the v2 tree 886ffd37"; exit 2; }   # y03 v2: chip source check moved from plan A (v1) to the v2 tree
  export PIN_GATE_KEY=${PIN_GATE_KEY:?key} PIN_GATE_MASK=${PIN_GATE_MASK-}
  python3 $PH/contention_check.py --fw g5b_y,f446_hold --presets $PRESET > $O/03_logs/contention.txt 2>&1 || { tail -3 $O/03_logs/contention.txt; log "STOP: CONTENTION_CHECK FAIL"; exit 10; }
  bash $R/REGRESS_b1pb_20261126/g474_state.sh hold || { log "STOP: G474 did not take HOLD"; exit 6; }
  bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before run_board_replay $BITMD5 (G474 HOLD, preset $PRESET)" || { log "STOP: pin gate before"; exit 9; }
  timeout 120 ssh $Z "mkdir -p ~/pe_ap/pehost ~/pe_ap/play" && scp -q $R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py $D/play_board.py $Z:pe_ap/ && scp -q $BIT/$BITF $Z:pe_ap/zcu104_demo.bit && scp -q $D/play_board_r4.py $Z:pe_ap/play_board.py && scp -q $R/07_WT/board_57bd080c/host/pehost/*.py $Z:pe_ap/pehost/   # r2: board copy of play_board.py is play_board_r3.py (256k ID PLA2; r1 sent the 64k-only one, 1407 all NOTRUN)
  { timeout 60 ssh $Z "md5sum ~/pe_ap/zcu104_demo.bit" && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_ap/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
  grep -q $BITMD5 $O/03_logs/load.txt && grep -q BIT_LOADED $O/03_logs/load.txt || { log "STOP: bit not loaded"; exit 4; }
  CHIP_ON=1
fi

run_row() {
  local job=$1 fw=$2 kind=$3 pj=$(rp $4) ej=$(rp $5) pos=$6 csv=$O/04_capture_data/$1.csv tag="run=$1 evidence=$O"
  [ -f $pj ] && [ -f $ej ] || { line "ALLPROTO $fw NOTRUN $tag reason=play or expect file missing"; return; }
  local plan=$(pl $job)
  [ -f $plan ] || { line "ALLPROTO $fw NOTRUN $tag reason=no ADD9g plan"; return; }
  local nw; nw=$(python3 -c "import json; print(len(json.load(open('$plan'))['windows']))")
  local sq="chg eq1'b1 ila_ts eq32'bXXXXXXXXXXXXXXXXXXXRXXXXXXXXXXXX" per=chg
  log "ROW $job $fw windows $nw sq $sq kind $kind pos $pos play $(sha256sum < $pj | cut -c1-8) ref $(sha256sum < $ej | cut -c1-8) plan $(sha256sum < $plan | cut -c1-8)"
  local wl="" w
  for w in $(seq 0 $((nw - 1))); do
    local wc=$O/04_capture_data/${job}_w$w.csv wt
    wt=$(wtrig $plan $w)   # r5: same builder as the dry check above
    scp -q $pj $Z:pe_ap/play/$job.${pj##*.}
    zrun "python3 -B play_board.py load play/$job.${pj##*.}" 120 > $O/03_logs/${job}_w$w.board.txt 2>&1
    grep -q PLAY_LOAD_OK $O/03_logs/${job}_w$w.board.txt || { line "ALLPROTO $fw NOTRUN $tag reason=table load window $w ($(grep -E 'PLAY_LOAD|PADS|Error' $O/03_logs/${job}_w$w.board.txt | tail -1))"; return; }
    local go=$O/rows/${job}_w$w.go AP try
    # r2 (12-17): retry only a connect_hw_server failure before arming, at most 3 tries, 5 s apart (same block as run_board_replay_add9f_r2.sh)
    for try in 1 2 3; do
    rm -f $go
    ( cd $O/04_capture_data && ILA_GO=$go ILA_SQ="$sq" ILA_POS=$pos ILA_WAIT_S=60 timeout 900 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $G/add10/ila_cap_sq.tcl -tclargs $BIT/$LTXF $wc trig ${wt% *} "${wt#* }" > $O/03_logs/${job}_w$w.ila.log 2>&1 ) & AP=$!
    for i in $(seq 1 120); do grep -q "ARMED\|ILA_PROBE\|SQ_PROBE\|CABLE_NOT_ONE\\|'connect_hw_server' failed\|Labtoolstcl 44-199" $O/03_logs/${job}_w$w.ila.log 2>/dev/null && break; timeout 1 tail -f /dev/null; done
    grep -q '^ARMED' $O/03_logs/${job}_w$w.ila.log && break
    grep -q "'connect_hw_server' failed\|Labtoolstcl 44-199" $O/03_logs/${job}_w$w.ila.log || break   # ADD1 r2: 44-199 before arming too
    wait $AP; cp $O/03_logs/${job}_w$w.ila.log $O/03_logs/${job}_w$w.ila.try$try.log
    [ $try = 3 ] && break
    echo "$(date +%T) RETRY ${job}_w$w connect_hw_server or 44-199 failed before arming (try $try of 3, log ${job}_w$w.ila.try$try.log), again in 5 s" | tee -a $O/03_logs/retry.log
    timeout 5 tail -f /dev/null
    done
    if ! grep -q '^ARMED' $O/03_logs/${job}_w$w.ila.log; then touch $go; kill $AP 2>/dev/null; wait $AP; line "ALLPROTO $fw NOTRUN $tag reason=ILA not armed window $w ($(grep -E 'PROBE|CABLE' $O/03_logs/${job}_w$w.ila.log | head -1))"; return; fi
    touch $go
    for i in $(seq 1 60); do grep -q "ARMED_AFTER_LOAD\|ILA_NO_GO" $O/03_logs/${job}_w$w.ila.log && break; timeout 1 tail -f /dev/null; done
    zrun "python3 -B play_board.py start" >> $O/03_logs/${job}_w$w.board.txt 2>&1
    wait $AP
    grep -q PLAY_DONE $O/03_logs/${job}_w$w.board.txt || { line "ALLPROTO $fw NOTRUN $tag reason=player not done window $w ($(tail -1 $O/03_logs/${job}_w$w.board.txt))"; return; }
    # ADD9g (director 12-17): the player finished but the window trigger never fired = the board did not reach the planned
    # play_t (or the state differs): FAIL candidate, not NOTRUN
    grep -q ILA_DONE $O/03_logs/${job}_w$w.ila.log || { line "ALLPROTO $fw FAIL $tag reason=ADD9g window $w trigger ($wt) did not fire, FAIL candidate for cause analysis ($(tail -1 $O/03_logs/${job}_w$w.ila.log))"; return; }
    wl="$wl $wc"
  done
  python3 $G/add9g/stitch_csv_r3.py $plan $(rp $(python3 -c "import json; print(json.load(open('$plan'))['play_json'])")) $csv $wl > $O/03_logs/$job.stitch.txt 2>&1
  grep -q "^STITCH $job OK" $O/03_logs/$job.stitch.txt || { line "ADD9G_INVALID row $job $(tail -1 $O/03_logs/$job.stitch.txt)"; line "ALLPROTO $fw NOTRUN $tag reason=stitch ($(tail -1 $O/03_logs/$job.stitch.txt))"; return; }
  local t; t=$(python3 $D/replay_ila.py t0 $csv $pj 2>&1 | tail -1); echo "$t" > $O/03_logs/$job.t0.txt
  [[ $t == "T0 "* ]] || { line "ALLPROTO $fw NOTRUN $tag reason=row 0 not found in the capture ($t)"; return; }
  local t0=$(echo $t | awk '{print $2}') tin=$(echo $t | awk '{print $4}')
  # stitched time base: ila_ts = t_now + 0x10000000, row 0 seen on the player outputs at t_now 1 (T_IN); T0 (chip
  # reset release) is 3 clocks later (crst_sr), r1: the check is on T_IN (r0 compared T0 with 10000001)
  [ $((16#$tin)) = $((16#10000001)) ] && [ $((16#$t0)) = $((16#10000004)) ] || { line "ADD9G_INVALID row $job row 0 T_IN $tin T0 $t0, 10000001/10000004 expected"; line "ALLPROTO $fw NOTRUN $tag reason=row 0 time"; return; }
  local j
  if [ $kind = own ]; then
    j=$(timeout 600 python3 $G/add14b/own_replay_judge_d.py $fw $csv $ej --t0-ts $t0 --watch $WATCH --run $job --pre-start 1 2> $O/03_logs/$job.judge.err | tee $O/03_logs/$job.judge.txt | grep '^ALLPROTO' | tail -1)
    # nf: a row with <ref>_neg.json is also judged against it on the same capture, which must say FAIL
    local en=${ej%.json}_neg.json n
    if [ -f $en ]; then
      n=$(timeout 600 python3 $G/add14b/own_replay_judge_d.py $fw $csv $en --t0-ts $t0 --watch $WATCH --run ${job}_neg --pre-start 1 2> $O/03_logs/$job.neg.err | tee $O/03_logs/$job.neg.txt | grep '^ALLPROTO' | tail -1)
      line "OWN_NEG $job $(echo "$n" | awk '{print $3}') (expected value changed in one place, must be BOARD_OWN_JUDGE:FAIL) $tag"
      echo "$n" | grep -q ' BOARD_OWN_JUDGE:FAIL ' || line "NEWFW_INVALID expected-value control $job not FAIL ($n)"
    fi
  elif [ $kind = ownin ]; then
    # nf: input control: one place of the table is changed, the expectation is that of the unchanged row, so the judge must say FAIL
    # and its first mismatch must lie within 4 clocks of the one the simulation of the changed table gives (<job>.predict)
    j=$(timeout 600 python3 $G/add14b/own_replay_judge_d.py $fw $csv $ej --t0-ts $t0 --watch $WATCH --run $job --pre-start 1 2> $O/03_logs/$job.judge.err | tee $O/03_logs/$job.judge.txt | grep '^ALLPROTO' | tail -1)
    if [ -f $V4/rexp/$job.phase.json ]; then   # ADD1 r2: prediction at the capture's heartbeat phase; a row without a scan keeps the registered rule
      line "OWN_IN $job $(python3 -B $V4/tools/first_mismatch_r2.py $O/03_logs/$job.judge.txt $V4/rexp/$job.phase.json $csv $t0) $tag"
    else
      line "OWN_IN $job $(python3 -B $V4/tools/first_mismatch.py $O/03_logs/$job.judge.txt $V4/rexp/$job.predict) $tag"
    fi
    grep -q "^OWN_IN $job CONTROL_OK " $RES || line "NEWFW_INVALID input control $job ($(echo "$j" | awk '{print $3}'))"
    return
  elif [ $kind = ownuio ]; then
    # ADD9x: the low byte is the chip's uio_out probe (bit 010e5ee1 has it in the capture), not the bus
    head -1 $csv | grep -q 'uio_out' || { line "ALLPROTO $fw NOTRUN $tag reason=no uio_out probe in the capture"; return; }
    local ju=$G/add9x/w/tools/own_replay_judge_uio.py en=${ej%.json}_neg.json n
    [ -f $en ] || { line "ALLPROTO $fw NOTRUN $tag reason=ADD9x negative expectation missing"; return; }
    j=$(timeout 600 python3 $ju $fw $csv $ej --t0-ts $t0 --watch $WATCH --run $job --pre-start 1 --low-col uio_out 2> $O/03_logs/$job.judge.err | tee $O/03_logs/$job.judge.txt | grep '^ALLPROTO' | tail -1)
    n=$(timeout 600 python3 $ju $fw $csv $en --t0-ts $t0 --watch $WATCH --run ${job}_neg --pre-start 1 --low-col uio_out 2> $O/03_logs/$job.neg.err | tee $O/03_logs/$job.neg.txt | grep '^ALLPROTO' | tail -1)
    line "OWNUIO_NEG $job $(echo "$n" | awk '{print $3}') (negative control on the same capture, must be BOARD_OWN_JUDGE:FAIL) $tag"
    echo "$n" | grep -q ' BOARD_OWN_JUDGE:FAIL ' || line "ADD9X_INVALID negative control $job not FAIL ($n)"
  else
    local nv=$O/04_capture_data/${job}_ila.vcd
    # r9 ADD9j: samples before the replay start (T_IN) are dropped, the last one kept as the state at T_IN - 1
    python3 $G/add9j/crop_prestart.py $csv $O/04_capture_data/${job}_9j.csv $tin > $O/03_logs/$job.norm.txt 2>&1 || { line "ALLPROTO $fw NOTRUN $tag reason=crop9j ($(tail -1 $O/03_logs/$job.norm.txt))"; return; }
    python3 $G/add13/norm13.py $O/04_capture_data/${job}_9j.csv $nv --pcol uio_in >> $O/03_logs/$job.norm.txt 2>&1 || { line "ALLPROTO $fw NOTRUN $tag reason=norm-ila ($(tail -1 $O/03_logs/$job.norm.txt))"; return; }
    # ADD9f: time scale fixed before the run: json tscale (generator rows) or ADD4/5/6 pdmap scale + 20 ms idle (expect_fix rows), see add9f/apply_scale.py
    python3 $G/add9f/apply_scale.py $ej $nv >> $O/03_logs/$job.norm.txt 2>&1 || { line "ALLPROTO $fw NOTRUN $tag reason=scale ($(tail -1 $O/03_logs/$job.norm.txt))"; return; }
    python3 -c "import csv,json,sys; d=json.load(open('$ej')); pl={r['firmware']:r for r in csv.DictReader(open('$G/plan.tsv'),delimiter='\t')}; ss=pl.get('$fw',{}).get('sample_short','no') or 'no'; open('$O/rows/$job.tsv','w').write('firmware\tpd_spec\tcompare_ann\tsample_short\n%s\t%s\t%s\t%s\n' % ('$fw', d['spec'], d['ann'] or '', ss))"
    j=$(SIGROKDECODE_DIR=$G/decoders timeout 1200 python3 $G/run_allproto_v2.py judge $fw $nv $O/rows/$job.tsv $ej --run $job --evidence $O 2> $O/03_logs/$job.judge.err | tee $O/03_logs/$job.judge.txt | grep '^ALLPROTO' | tail -1)
  fi
  [ -n "$j" ] || j="ALLPROTO $fw NOJUDGE $tag reason=judge error or time limit ($(tail -1 $O/03_logs/$job.judge.err))"
  line "$j replay=t0 $t0 t_in $tin period $per $( [ $MOCK = 1 ] && echo "mock skew ${MOCK_SKEW:-0}") $tag"
}

while IFS=$'\t' read -r -u 3 job fw kind pj ej pos; do   # fd 3: ssh/scp in a row must not eat the row table
  [ "$job" = job ] || [ "${job:0:1}" = "#" ] && continue
  [ $# -gt 0 ] && ! printf '%s\n' "$@" | grep -qx "$job" && continue
  run_row "$job" "$fw" "$kind" "$pj" "$ej" "$pos"
done 3< $V4/replay/${ROWS:=newfw_rows.tsv}
for c in 055_jtag_idcode 000_abz; do grep -q "run=$c " $RES || continue; grep "run=$c " $RES | tail -1 | grep -qE "^ALLPROTO [^ ]* (BOARD_OWN_JUDGE:)?PASS " || line "ADD9G_INVALID control $c not PASS ($(grep "run=$c " $RES | tail -1 | cut -c1-80))"; done
log "SUMMARY $(grep -o '^ALLPROTO [^ ]* [A-Z_:]*' $RES | awk '{print $3}' | sort | uniq -c | tr '\n' ' ')"
