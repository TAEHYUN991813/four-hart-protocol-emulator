#!/bin/bash
# 반례 탐색의 시작 상태를 원래 RTL 의 시뮬레이션과 레지스터마다 견주는 스크립트
# usage: run_start_state.sh <RTL folder> <its copy, from half_clock.py> <log folder>
#   SYNTHESIS is defined because Yosys defines it too: it leaves out the delay that the simulation model gives to a tap of the delay lines.
#   YOSYS, STUB as in run_chip.sh. MACRO: the repository's folder macro/ (simulation models of the memories). IVERILOG, VVP: Icarus Verilog.
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$(realpath "$1"); C=$(realpath "$2"); O=$3; T=tt_um_taehyun9999_protocol_emulator; mkdir -p "$O"
"$YOSYS" -q -p "read_verilog $(ls "$R"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$' | tr '\n' ' ') $STUB; hierarchy -check -top $T; proc; flatten; tee -o $O/chip.list select -list t:\$adff %co1:+[Q] w:* %i w:*\$* %d" > "$O/list.out" 2>&1
(set -f; bash "$H/export_chip.sh" "$C" "$STUB" "$O/copy" -- $( (sed 's|^[^/]*/||' "$O/chip.list"; echo rst_s; echo u_prog.u_sram.A_ADDR) | sort -u)) || { echo "EXPORT_ERROR $(grep -m1 ERROR "$O/copy.out")"; exit 2; }
python3 -I "$H/start_state.py" "$O/copy.aig" "$O/copy.map" "$O/chip.list" "$O/start_tb.v" || { echo "START_STATE ERROR"; exit 2; }
"${IVERILOG:-iverilog}" -g2012 -DFUNCTIONAL -DSYNTHESIS -o "$O/start.vvp" "$O/start_tb.v" $(ls "$R"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$') "$MACRO"/RM_IHPSG13_1P_512x16_c2_bm_bist/*.v "$MACRO"/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v > "$O/iverilog.out" 2>&1 || { echo "ICARUS ERROR $(head -n 1 "$O/iverilog.out")"; exit 2; }
"${VVP:-vvp}" -n "$O/start.vvp" > "$O/start.out" 2>&1; grep -E '^DIFFERENT' "$O/start.out" | head -n 8; grep -E '^START_STATE' "$O/start.out" || echo "START_STATE ERROR $(tail -n 1 "$O/start.out")"; rm -f "$O"/*.aig "$O"/*.map "$O/start.vvp"
