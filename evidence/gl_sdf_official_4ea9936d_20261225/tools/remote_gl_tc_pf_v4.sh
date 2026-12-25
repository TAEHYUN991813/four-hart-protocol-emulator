#!/bin/bash
# v4(4ea9936d) 판: sdf_v2/remote_gl_tc_pf.sh 사본에 STAGE_ONLY=1 이면 준비(이름 바꾸기, SDF 변환)만 하고 끝나는 한 줄과, portfix 대신 assign 0 개 확인을 둠 (sub3, 2026-12-23)
# remote_gl_tc.sh 무수정 사본에 PREREG_sdf_v2_ADD1 의 portfix_nl.py 한 단계(annot.sdf 변환 앞)만 더한 판
#
# Usage: remote_gl.sh <slow|typ|fast|none> <test module> [test filter]
#   REPO    env: 넷리스트를 만든 커밋의 작업 트리(test/, src/, macro/, tools/, firmware/, spec/ 를 씀)
#   FLOW    env: final/ 을 가진 run 폴더(예: $REPO/runs/wokwi). NETLIST, SDF_DIR 기본값은 그 안
#   SRC_REV env: 넷리스트에 src_tree.txt 가 없을 때 넘길 커밋(run_sdf_gl.sh 와 같은 출처 검사)
#   TAG     env: 원격 폴더 이름(기본 gl_<HEAD 8자>), CPUS env: taskset 코어(기본 8-23, ISPD 는 0-7)
#   CLK_PS  env: test.py 의 clock 주기 ps(기본 20000)
# 준비(이름 바꾸기, sdf_for_icarus.py 변환)는 run_sdf_gl.sh 40~84 행과 같은 명령입니다.
# 원격: ~/jane_sim/gl/<TAG>/<run>/ 에 트리 사본을 두고 setsid 로 띄운 뒤 REMOTE_DONE 표지와 PID 생존을 봅니다.
# 끝 줄: REMOTE_GL <run> rc=.. TESTS=.. PASS=.. FAIL=.. SKIP=.. sdf_errors=.. elapsed_s=..
set -u
corner=$1; mod=$2; filt=${3:-}
R=$(cd "${REPO:?set REPO}" && pwd); T=$R/test; FLOW=${FLOW:-$R/runs/wokwi}
NETLIST=${NETLIST:-$FLOW/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v}
SDF_DIR=${SDF_DIR:-$FLOW/final/sdf}
H=<account>@<address>; CPUS=${CPUS:-8-23}; CLK_PS=${CLK_PS:-20000}
TAG=${TAG:-gl_$(git -C "$R" rev-parse --short=8 HEAD)}
case $corner in
  slow) sdf=$(ls "$SDF_DIR"/nom_slow_*/*.sdf) ;;
  typ)  sdf=$(ls "$SDF_DIR"/nom_typ_*/*.sdf) ;;
  fast) sdf=$(ls "$SDF_DIR"/nom_fast_*/*.sdf) ;;
  none) sdf= ;;
  *) echo "corner must be slow, typ, fast or none"; exit 2 ;;
esac
NETLIST=$(realpath "$NETLIST")
python3 "$R/tools/hard_gate.py" verify-src "$NETLIST" --tree "$R" ${SRC_REV:+--src-rev "$SRC_REV"} || exit 2
run=${corner}_${mod}_${CLK_PS}${filt:+_$(printf %s "$filt" | tr -c "A-Za-z0-9_" "_")}
L=$(dirname "$0")/gl_stage/$TAG/$run; rm -rf "$L"; mkdir -p "$L/test"
cp "$T"/*.py "$T"/tb.v "$T"/Makefile "$L/test/"
# NL_NAMES_FILE env: a test/nl_names.py with the table of this netlist, used in place of the tree's one
[ -n "${NL_NAMES_FILE:-}" ] && cp "$NL_NAMES_FILE" "$L/test/nl_names.py"
cp "$NETLIST" "$L/orig_netlist.nl.v"
sed -e 's/\\\([A-Za-z0-9_]*\)\.u_sram\.u_sram\([A-Za-z0-9_]*\) /\1__u_sram__u_sram\2 /g' \
    -e 's/\\\([A-Za-z0-9_]*\)\.u_sram\([A-Za-z0-9_]*\) /\1__u_sram\2 /g' "$NETLIST" |
  perl -pe 's/\\(u_dly\.[^ ]*) /($x = $1) =~ s#\.#__#g; $x =~ s#[\[\]]#_#g; "$x "/ge' > "$L/test/gate_level_netlist.v"
python3 - "$L/test/gate_level_netlist.v" > "$L/netlist_rename.txt" <<'PY' || exit 3
import re, sys
p = sys.argv[1]
s = open(p).read()
names = {n for n in re.findall(r"^\s*[A-Za-z_]\w*\s+\\([\w.\[\]]+)\s+\(", s, re.M) if re.search(r"[.\[\]]", n)}
fix = lambda n: n.replace(".", "__").replace("[", "_").replace("]", "_")
s = re.sub(r"\\([\w.\[\]]+) ", lambda m: fix(m.group(1)) + " " if m.group(1) in names else m.group(0), s)
open(p, "w").write(s)
print(f"other escaped instance names renamed: {len(names)}")
PY
# v4: 4ea9936d has no assign statement (v2 a00336ae had two, which ADD1 portfix_nl.py replaced); a netlist with any assign stops here
n_as=$(grep -c "^\s*assign " "$L/test/gate_level_netlist.v"); echo "PORTFIX not needed: $n_as assign statements" > "$L/portfix.txt"; [ "$n_as" = 0 ] || { echo "netlist has $n_as assign statements: portfix needed" >&2; exit 3; }
if [ -n "$sdf" ]; then python3 "$T/sdf_for_icarus.py" "$sdf" "$L/annot.sdf" > "$L/convert.txt" || exit 3; fi
md5sum "$NETLIST" > "$L/netlist.md5"
[ -n "${STAGE_ONLY:-}" ] && { echo "STAGED $L"; exit 0; }
RD=jane_sim/gl/$TAG/$run
ssh -o BatchMode=yes $H "mkdir -p $RD" || exit 4
for x in src macro tools firmware spec; do rsync -a --delete "$R/$x/" "$H:$RD/$x/" || exit 4; done
rsync -a "$L/" "$H:$RD/" || exit 4
rsdf=; [ -n "$sdf" ] && rsdf=<home>/$RD/annot.sdf
s=$(date +%s)
ssh -o BatchMode=yes $H "cd $RD/test || exit 1; rm -f ../REMOTE_DONE ../REMOTE_PID; setsid nohup bash -c '
  export PATH=<home>/jane_sim/iverilog13/bin:<home>/jane_sim/venv/bin:\$PATH PDK_ROOT=<home>/jane_sim/pdk_rc1 PDK=ihp-sg13cmos5l CLK_PS=$CLK_PS SDF_CORNER=$corner SDF_FILE=$rsdf NETLIST=<home>/$RD/orig_netlist.nl.v
  ulimit -t 90000; taskset -c $CPUS make -B GATES=yes ${rsdf:+SDF=$rsdf} NODUMP=1 COCOTB_TEST_MODULES=$mod ${filt:+COCOTB_TESTCASE=$filt} COCOTB_RESULTS_FILE=<home>/$RD/results.xml > ../run.log 2>&1
  echo \$? > ../REMOTE_DONE' > /dev/null 2>&1 < /dev/null & echo \$! > ../REMOTE_PID" || exit 4
pid=$(ssh -o BatchMode=yes $H "cat $RD/REMOTE_PID"); echo "REMOTE_GL started $run on linux-mini pid=$pid dir=~/$RD"
while :; do
  sleep 60
  st=$(ssh -o BatchMode=yes -o ConnectTimeout=20 $H "if [ -f $RD/REMOTE_DONE ]; then echo DONE \$(cat $RD/REMOTE_DONE); elif kill -0 $pid 2>/dev/null; then echo RUN; else echo DEAD; fi" 2>/dev/null) || continue
  case $st in DONE*|DEAD) break ;; esac
done
rsync -a "$H:$RD/run.log" "$H:$RD/results.xml" "$L/" 2>/dev/null
rc=${st#DONE }; [ "$st" = DEAD ] && rc=DEAD
sum=$(grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+' "$L/run.log" 2>/dev/null | tail -1)
sdfe=$(grep -c 'SDF ERROR' "$L/run.log" 2>/dev/null)
echo "REMOTE_GL $run rc=$rc ${sum:-NO_SUMMARY} sdf_errors=${sdfe:-?} elapsed_s=$(( $(date +%s) - s ))" | tee -a "$(dirname "$0")/gl_stage/$TAG/summary.txt"
