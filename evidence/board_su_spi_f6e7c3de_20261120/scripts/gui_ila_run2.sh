#!/bin/bash
# Xvfb 위에 Vivado GUI 를 띄워 gui_ila.tcl 로 ILA 를 걸고, ARMED 뒤 보드 명령을 돌려 Waveform 창을 화면 캡처하는 공용 스크립트
# usage: gui_ila_run.sh <out_dir> <tag> "<probe value ...>" <pos> "<board command on ZCU104>"
S=/tmp/claude-1000/-home-th/c85835c7-0b76-43fe-85c3-c3330bbdf064/scratchpad/ilagui; O=$1; TAG=$2; TRIG=$3; POS=$4; CMD=$5; D=:86
L=${ILA_LTX_OVERRIDE:-/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/02_FPGA_BUILD/zcu104_demo_area_1ea8457/zcu104_demo.ltx}
Z="env -u LD_LIBRARY_PATH ssh -o BatchMode=yes xilinx@<private address>"
mkdir -p $O; rm -f $S/mark_$TAG.txt
env -u XAUTHORITY Xvfb $D -screen 0 1920x1080x24 -ac >/dev/null 2>&1 & XP=$!; timeout 3 tail -f /dev/null
( cd $S && env -u XAUTHORITY DISPLAY=$D ILA_LTX=$L ILA_MARK=$S/mark_$TAG.txt ILA_CSV=$O/ila_${TAG}_gui.csv ILA_TRIG="$TRIG" ILA_POS=$POS bash -c 'source /tools/Xilinx/Vivado/2023.1/settings64.sh; exec vivado -mode gui -nojournal -nolog -source gui_ila.tcl' > $S/vivado_$TAG.out 2>&1 ) & VP=$!
for i in $(seq 1 90); do [ -s $S/mark_$TAG.txt ] && break; timeout 2 tail -f /dev/null; done
grep -q ARMED $S/mark_$TAG.txt 2>/dev/null || { echo "NOT ARMED"; kill $XP; exit 2; }
echo "armed $(date +%T)"; timeout 120 $Z "$CMD" > $O/board_${TAG}_during_gui_ila.txt 2>&1
for i in $(seq 1 90); do grep -q DISPLAYED $S/mark_$TAG.txt && break; timeout 2 tail -f /dev/null; done
timeout 8 tail -f /dev/null
W=$(DISPLAY=$D xdotool search --name "Vivado" | head -1); DISPLAY=$D xdotool windowmove $W 0 0; DISPLAY=$D xdotool windowsize $W 1920 1080; timeout 4 tail -f /dev/null
import -display $D -window root $O/gui_vivado_hw_ila_${TAG}_first.png
echo "GUI_READY display $D window $W vivado_pid $(pgrep -f 'unwrapped/lnx64.o/vivado -mode gui -nojournal -nolog -source gui_ila.tcl' | head -1) xvfb_pid $XP"
