#!/bin/bash
# 면적판 final netlist 하나로 GL 등가(기본, CUT_DLY, tap 대조군) -> XSim hold(fast +0.10) -> SDF test.py 3 corner + fine USB 3 을 차례로 돌리는 사슬 스크립트 (sub2 원본 사본, 진행 로그만 sub3 scratchpad)
# usage: chain_nl.sh <runs/wokwi 경로> <꼬리표> <검증 worktree(그 HEAD:src 가 netlist stamp 와 같아야 함)> <src 커밋(대조군 SRC_REV)>
set -u
FLOW=$1; TAG=$2; W=$3; REV=$4
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
S=/tmp/claude-1000/-home-th/137aae7e-94c7-4b48-893c-65f0eda64cce/scratchpad/simv
P=$S/chain_${TAG}_progress.log
N=$FLOW/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v
log() { echo "$(date +%T) $*" >> $P; }
[ -f "$N" ] || { log "no netlist $N"; exit 1; }
log "start: netlist sha $(sha256sum $N | cut -c1-8), stamp $(head -1 $FLOW/src_tree.txt 2>/dev/null | cut -c1-120), worktree src $(git -C $W rev-parse HEAD:src | cut -c1-8)"

# 1. tap control: swap the two inputs of the first tap mux of g_pin[0] (the a4861cf/d66 control)
C=$S/ctrl_$TAG; mkdir -p $C
python3 - "$N" "$C/tt_um_taehyun9999_protocol_emulator.nl.v" <<'EOF'
import re, sys
src, dst = sys.argv[1:3]
s = open(src).read()
a = r"\.A1\(\\u_dly\.g_pin\[0\]\.u_out\.u_chain\.g_t\[1\]\.g_first\.u_t\.dlyo \),\n(\s*)\.A2\(\\u_dly\.g_pin\[0\]\.u_out\.u_chain\.g_t\[2\]\.g_next\.u_t\.dlyo \),"
b = r".A1(\\u_dly.g_pin[0].u_out.u_chain.g_t[2].g_next.u_t.dlyo ),\n\1.A2(\\u_dly.g_pin[0].u_out.u_chain.g_t[1].g_first.u_t.dlyo ),"
t, n = re.subn(a, b, s)
assert n == 1, f"tap mux of g_pin[0] found {n} times"
open(dst, "w").write(t)
EOF
[ $? -eq 0 ] || { log "control netlist not made"; exit 1; }
log "control: $(diff $N $C/tt_um_taehyun9999_protocol_emulator.nl.v | grep -c '^>') lines swapped"

# 2. GL equivalence, one at a time, 8G each
export YOSYS=$J/04_LOCAL_FLOW/venv/bin/yowasp-yosys ABC=/usr/bin/yosys-abc PDK_ROOT=$J/04_LOCAL_FLOW/pdk
B=$W/formal/equiv_gl_build; mkdir -p $B
( cd $W
  for c in "default 0 $N" "cutdly 1 $N" "ctrl_cutdly 1 $C/tt_um_taehyun9999_protocol_emulator.nl.v"; do
    set -- $c; t=$SECONDS; extra=""; [ $1 = ctrl_cutdly ] && extra="SRC_REV=$REV"
    env PATH=$J/06_SKEW_WORK/fvenv/bin:$PATH $extra CUT_DLY=$2 systemd-run --user --scope -q -p MemoryMax=8G \
      bash formal/run_equiv_gl.sh $3 $B/${TAG}_$1 > $B/${TAG}_$1.out 2>&1
    log "equiv $1 rc=$? $((SECONDS-t)) s: $(tail -1 $B/${TAG}_$1.out | cut -c1-140)"
  done ) &
EQ=$!

# 3. XSim hold, fast corner, margin 0.10 (beside the equivalence; 4G)
X=$J/07_WT/int6_xsimgl_simv
( cd $X && STA_RPT=$FLOW/$(ls $FLOW | grep -m1 'openroad-stapostpnr')/nom_fast_1p32V_m40C/violator_list.rpt \
    BUILD=$X/verif_sv/build_gl/${TAG}_m0.10 systemd-run --user --scope -q -p MemoryMax=4G timeout 14400 \
    verif_sv/run_xsim_gl_sdf.sh $N $FLOW/final/sdf fast > $S/xsimhold_${TAG}.out 2>&1
  log "xsim hold rc=$? $(tail -1 $X/verif_sv/build_gl/${TAG}_m0.10/summary.txt 2>/dev/null)" ) &
XS=$!

# 4. SDF GL: test.py and the fine USB test, three corners, at most 3 at a time, 1G each
running() { pgrep -fc "^/bin/bash [^ ]*${W##*/}/test/run_sdf_gl.sh (slow|typ|fast) "; }
pids=()
for it in "fast test" "typ test" "slow test" "fast test_usb_fs test_usb_fs_fine_sdf" "typ test_usb_fs test_usb_fs_fine_sdf" "slow test_usb_fs test_usb_fs_fine_sdf"; do
  read -r a b c <<< "$it"
  # at most $(cat $S/chain_${TAG}_sdfmax) SDF runs at a time (default 3); the file may change while this runs
  while [ "$(running)" -ge "$(cat $S/chain_${TAG}_sdfmax 2>/dev/null || echo 3)" ]; do sleep 30; done
  FLOW=$FLOW PDK_DIR=$J/04_LOCAL_FLOW/pdk timeout 43200 systemd-run --user --scope -q -p MemoryMax=1G \
    $W/test/run_sdf_gl.sh "$a" "$b" "$c" > $W/test/sdf_${TAG}_${a}_${b}.out 2>&1 &
  pids+=($!); log "sdf start $it"
  sleep 20
done
for p in "${pids[@]}"; do wait $p; log "sdf pid $p rc=$?"; done
wait $EQ $XS
log "sdf summary: $(tail -8 $W/test/sim_build/sdf/summary.txt | tr '\n' ' ' | cut -c1-400)"
log "done"
cat $P
