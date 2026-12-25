#!/bin/bash
# v4 RTL 에서 발사기와 hart 격리의 증명, 새 경로의 대조 C1 을 한 코어로 차례로 돌리는 실행기
X=$(dirname "$(realpath "$0")"); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
export YOSYS=$J/04_LOCAL_FLOW/venv/bin/yowasp-yosys SMTBMC=$J/04_LOCAL_FLOW/venv/bin/yowasp-yosys-smtbmc ABC=/usr/bin/yosys-abc PATH=$J/06_SKEW_WORK/fvenv/bin:$PATH
exec < /dev/null
for i in $(seq 1 180); do [ "$(pgrep -xc vvp)" -le 8 ] && break; sleep 10; done   # 이 PC 의 Jane 몫 10 코어를 지킴
echo "START $(date '+%F %T') vvp $(pgrep -xc vvp)"
cd $X/tree/formal
FORMAL_LOGS=$X/logs nice -n 10 bash run_formal_pel.sh 24 900 > $X/pel.out 2>&1; echo "PEL_RC $? $(date +%T)"
FORMAL_LOGS=$X/logs nice -n 10 bash run_formal_iso.sh 12 7200 > $X/iso.out 2>&1; echo "ISO_RC $? $(date +%T)"
cd $X/tree_c1/formal; S="../src/pe_rf.v ../src/pe_hart_regs.v ../src/pe_tickgen.v ../src/pe_pad.v ../src/pe_core.v"
nice -n 10 $YOSYS -q -p "read_verilog -formal -DFORMAL $S pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires c1.smt2" > $X/logs_c1/c1.yosys.log 2>&1 || echo "C1_YOSYS_ERR"
nice -n 10 timeout 7200 $SMTBMC -s z3 -i -t 4 c1.smt2 > $X/logs_c1/c1.kind.log 2>&1; echo "C1 $(grep -o 'Status: [A-Z]*' $X/logs_c1/c1.kind.log | tail -1) $(date +%T)"
bad=$(cat $X/pel.out $X/iso.out | grep -cE "FAIL|SURVIVED|NOT_APPLIED|SED_ERROR|YOSYS_ERR|ERROR|MISSING")
echo "SUMMARY caught pel $(grep -c caught $X/pel.out) iso $(grep -c caught $X/iso.out) bad_lines $bad"
