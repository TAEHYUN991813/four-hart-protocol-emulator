#!/bin/bash
# 한 STA 코너의 SDF 지연을 gate-level 넷리스트에 주석해 cocotb 시험 모듈 하나를 tt-local-check 컨테이너(Icarus 13)에서 돌리는 스크립트
#
# Usage: test/run_sdf_gl.sh <slow|typ|fast|none> <test module> [test filter]
#   none     gate level without SDF (zero-delay cells), the reference run
#   CLK_PS   environment: clock period in ps for test.py (default 20000 = 50 MHz)
#   FLOW     environment: a hardening folder that holds tt_submission/ and runs/wokwi/final/sdf/,
#            or a copy of a flow's final/ folder as FLOW/final/ (nl/ and sdf/)
#            (default: the repository); NETLIST and SDF_DIR default to the files in it
#   NETLIST  environment: netlist (default $FLOW/tt_submission/tt_um_taehyun9999_protocol_emulator.v,
#            or $FLOW/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v); passed on to the
#            test as NETLIST (test_sdf.py takes its instance names by the file's MD5)
#   SDF_DIR  environment: the flow's sdf directory (default $FLOW/runs/wokwi/final/sdf or $FLOW/final/sdf)
#   PDK_DIR  environment: the PDK root that holds ihp-sg13cmos5l
#   IMAGE    environment: container image (default tt-local-check:1)
#   [test filter] a regular expression without | or ( ): the cocotb Makefile passes it
#            to the shell unquoted
#   DUMP     environment: 1 keeps the tb.fst dump of every net (default 0: -DNODUMP)
#   REPO     environment: the checkout whose test/, src/, macro/, tools/, firmware/ and spec/
#            are used (default: the tree of this script); the source gate and the SDF
#            converter are those of this script's tree. SRC_REV: see the gate below
# Each run gets a private copy of test/ under test/sim_build/sdf/<run>/, so runs can go in
# parallel (tb.v always writes ./tb.fst). Results: <run>/results.xml, <run>/run.log, and
# one summary line appended to test/sim_build/sdf/summary.txt.
set -u
corner=$1; mod=$2; filt=${3:-}
S=$(cd "$(dirname "$0")" && pwd)
R=$(cd "${REPO:-$(dirname "$S")}" && pwd); T=$R/test
FLOW=${FLOW:-$R}
if [ -d "$FLOW/final/nl" ]; then
  NETLIST=${NETLIST:-$FLOW/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v}
  SDF_DIR=${SDF_DIR:-$FLOW/final/sdf}
else
  NETLIST=${NETLIST:-$FLOW/tt_submission/tt_um_taehyun9999_protocol_emulator.v}
  SDF_DIR=${SDF_DIR:-$FLOW/runs/wokwi/final/sdf}
fi
PDK_DIR=${PDK_DIR:-$PDK_ROOT}
IMAGE=${IMAGE:-tt-local-check:1}
CLK_PS=${CLK_PS:-20000}
DUMP=${DUMP:-0}; nodump=; [ "$DUMP" = 1 ] || nodump=NODUMP=1
case $corner in
  slow) sdf=$(ls "$SDF_DIR"/nom_slow_*/*.sdf) ;;
  typ)  sdf=$(ls "$SDF_DIR"/nom_typ_*/*.sdf) ;;
  fast) sdf=$(ls "$SDF_DIR"/nom_fast_*/*.sdf) ;;
  none) sdf= ;;
  *) echo "corner must be slow, typ, fast or none"; exit 2 ;;
esac
NETLIST=$(realpath "$NETLIST"); [ -n "$sdf" ] && sdf=$(realpath "$sdf")
# The netlist must come from the src/ of REPO. SRC_REV only names the commit of a netlist
# without a src_tree.txt stamp; its src/ must still equal HEAD:src of REPO, so a netlist of
# another commit is checked with REPO set to a checkout of that commit, not with SRC_REV alone.
python3 "$(dirname "$S")/tools/hard_gate.py" verify-src "$NETLIST" --tree "$R" ${SRC_REV:+--src-rev "$SRC_REV"} || exit 2
run=${corner}_${mod}_${CLK_PS}${filt:+_$(printf %s "$filt" | tr -c "A-Za-z0-9_" "_")}
W=$T/sim_build/sdf/$run; mkdir -p "$W/test"
cp "$T"/*.py "$T"/tb.v "$T"/Makefile "$W/test/"
# Icarus 13 cannot take the flow's SDF as it is; sdf_for_icarus.py says why and what it
# changes (escaped SRAM instance names, two header triples, the macros' per-bit IOPATHs).
# The netlist copy gets the same instance rename, the dots of the escaped names of the
# SRAM macros and their tie cells becoming __: \u_prog.u_sram* -> u_prog__u_sram*,
# \u_shm.u_sram.u_sram* -> u_shm__u_sram__u_sram* (and u_prog1, u_capmem, u_shm1).
# The delay line cells of an RTL with src/pe_dly.v (instantiated by name, so their names stay
# escaped: \u_dly.g_pin[0].u_in.u_chain.g_t[10].g_next.u_t.dlyc0) and every other escaped
# name under u_dly get the same treatment, each dot becoming __ and each bracket _:
# u_dly__g_pin_0___u_in__u_chain__g_t_10___g_next__u_t__dlyc0.
# The reference run without SDF uses the same renamed netlist.
sed -e 's/\\\([A-Za-z0-9_]*\)\.u_sram\.u_sram\([A-Za-z0-9_]*\) /\1__u_sram__u_sram\2 /g' \
    -e 's/\\\([A-Za-z0-9_]*\)\.u_sram\([A-Za-z0-9_]*\) /\1__u_sram\2 /g' "$NETLIST" |
  perl -pe 's/\\(u_dly\.[^ ]*) /($x = $1) =~ s#\.#__#g; $x =~ s#[\[\]]#_#g; "$x "/ge' > "$W/test/gate_level_netlist.v"
# Every other escaped instance name with a dot or a bracket gets the same rename: the SDF
# converter renames all of them, and an instance left escaped makes Icarus abort in
# $sdf_annotate. The flow names such instances after a net with a dot, for example the
# buffers of the SRAM clocks in L4d (\clkbuf_0_u_capmem.sram_clk, 20 of them).
python3 - "$W/test/gate_level_netlist.v" > "$W/netlist_rename.txt" <<'PY' || exit 3
import re, sys
p = sys.argv[1]
s = open(p).read()
names = {n for n in re.findall(r"^\s*[A-Za-z_]\w*\s+\\([\w.\[\]]+)\s+\(", s, re.M) if re.search(r"[.\[\]]", n)}
fix = lambda n: n.replace(".", "__").replace("[", "_").replace("]", "_")
s = re.sub(r"\\([\w.\[\]]+) ", lambda m: fix(m.group(1)) + " " if m.group(1) in names else m.group(0), s)
open(p, "w").write(s)
print(f"other escaped instance names renamed: {len(names)}")
PY
if [ -n "$sdf" ]; then
  python3 "$S/sdf_for_icarus.py" "$sdf" "$W/annot.sdf" > "$W/convert.txt" || exit 3
  sdf=$W/annot.sdf
fi
for x in src macro tools firmware spec; do ln -sfn "$R/$x" "$W/$x"; done
# Every path the container sees is mounted at the same place as on the host.
mounts="-v $R:$R:ro -v $W:$W -v $PDK_DIR:/pdk:ro -v $(dirname "$NETLIST"):$(dirname "$NETLIST"):ro"
s=$(date +%s)
docker run --rm --user "$(id -u):$(id -g)" $mounts -e PDK_ROOT=/pdk -e PDK=ihp-sg13cmos5l \
  -e CLK_PS="$CLK_PS" -e SDF_CORNER="$corner" -e SDF_FILE="$sdf" -e NETLIST="$NETLIST" --entrypoint bash "$IMAGE" -c "
    export HOME=/tmp PATH=\$(cat /opt/nix_path):\$PATH; . /opt/venv-test/bin/activate
    cd $W/test && make -B GATES=yes SDF=$sdf $nodump COCOTB_TEST_MODULES=$mod ${filt:+COCOTB_TEST_FILTER='$filt'} \
      COCOTB_RESULTS_FILE=$W/results.xml" > "$W/run.log" 2>&1
rc=$?
sum=$(grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+' "$W/run.log" | tail -1)
sdfe=$(grep -c 'SDF ERROR' "$W/run.log"); sdfw=$(grep -c 'SDF WARNING' "$W/run.log")
echo "$run rc=$rc ${sum:-NO_SUMMARY} sdf_errors=$sdfe sdf_warnings=$sdfw elapsed_s=$(( $(date +%s) - s ))" | tee -a "$T/sim_build/sdf/summary.txt"
