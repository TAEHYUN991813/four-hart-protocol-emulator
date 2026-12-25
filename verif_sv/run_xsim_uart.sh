#!/bin/bash
# uart.pe 의 UVM 형태 SystemVerilog Test-bench(tb_uart)를 XSim 2023.1 로 컴파일하고 돌려 PASS/FAIL 을 판정하는 스크립트
# Usage: [SRC=<rtl dir>] [FW=<firmware .pe>] [BUILD=<dir>] run_xsim_uart.sh [TEST=all] [SEED=2026]
#   (log: verif_sv/<BUILD, default build_uart>/xsim_<TEST>_<SEED>.log; FW for the controls)
set -uo pipefail
cd "$(dirname "$(realpath "$0")")"
TEST=${1:-all}; SEED=${2:-2026}
source /tools/Xilinx/Vivado/2023.1/settings64.sh > /dev/null
B=${BUILD:-build_uart}; mkdir -p "$B" && cd "$B"
export FW=$(realpath "${FW:-../../firmware/uart.pe}")  # FW: an absolute path
# The firmware words and the start of hart 1, from the repository's assembler.
python3 - <<'EOF' || { echo "SV_ALL FAIL (assembler)"; exit 1; }
import sys
sys.path.insert(0, "../../tools")
from peasm import assemble
import os
words, labels = assemble(open(os.environ["FW"]).read())
open("uart_fw.memh", "w").write("".join(f"{w:04x}\n" for w in words))
open("uart_fw.svh", "w").write(f"localparam int FW_WORDS = {len(words)};\nlocalparam int FW_HART1 = {labels['hart1']};\n")
print(f"{os.path.basename(os.environ['FW'])}: {len(words)} words, hart1 at {labels['hart1']}")
EOF
xvlog $(ls ${SRC:-../../src}/*.v | grep -v RM_IHPSG13_) ../../fpga/common/RM_IHPSG13_1P_512x16_c2_bm_bist_fpga.v ../../fpga/common/RM_IHPSG13_1P_1024x16_c2_bm_bist_fpga.v > xvlog_rtl.log 2>&1 || { grep -E "ERROR|WARNING" xvlog_rtl.log; echo "SV_ALL FAIL (xvlog rtl)"; exit 1; }
SV="../tt_if.sv ../pe_tb_pkg.sv ../uart_env_pkg.sv ../tb_uart.sv"
# Control: a build with an always-failing assertion must report SVA fails, else the
# assertions are not being evaluated and a PASS below would mean nothing.
xvlog -sv -i . -d SVA_CONTROL $SV > xvlog_ctl.log 2>&1 \
  && xelab tb_uart -timescale 1ns/1ps -s tb_ctl_sim > xelab_ctl.log 2>&1 \
  && xsim tb_ctl_sim -R --testplusarg TEST=tx_bytes > xsim_control.log 2>&1
n=$(grep -c "SVA control: fired" xsim_control.log); echo "SVA control fired $n times (must be > 0)"
[ "$n" -gt 0 ] || { echo "SV_ALL FAIL (assertions not evaluated)"; grep -E "ERROR" xvlog_ctl.log xelab_ctl.log | head; exit 1; }
xvlog -sv -i . $SV > xvlog_tb.log 2>&1 || { grep -E "ERROR" xvlog_tb.log; echo "SV_ALL FAIL (xvlog tb)"; exit 1; }
xelab tb_uart -timescale 1ns/1ps -s tb_uart_sim > xelab.log 2>&1 || { grep -E "ERROR" xelab.log; echo "SV_ALL FAIL (xelab)"; exit 1; }
LOG=xsim_${TEST}_${SEED}.log
xsim tb_uart_sim -R --testplusarg "TEST=$TEST" --testplusarg "SEED=$SEED" > "$LOG" 2>&1
grep -E "^TEST |^TESTS=|^SV_ALL|Error:|^  (TX|RX|duplex)" "$LOG"
echo "log: $(pwd)/$LOG"
grep -q "^SV_ALL PASS" "$LOG"
