#!/bin/bash
# 병합 뒤 HEAD 사본에서 대조군 스크립트 네 개를 차례로(동시 시뮬레이션 3개 이하) 실행하는 스크립트
S=/tmp/claude-1000/-home-th/c85835c7-0b76-43fe-85c3-c3330bbdf064/scratchpad/int5d
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:$PATH
cd $S/tree/test
echo "START controls $(date '+%F %T')" >> $S/ctl/progress.log
CTRL_LOG=$S/ctl/controls bash controls.sh 3 > $S/ctl/controls.txt 2>&1
echo "END controls rc=$? $(date '+%F %T')" >> $S/ctl/progress.log
echo "START controls_symmetry $(date '+%F %T')" >> $S/ctl/progress.log
CTRL_LOG=$S/ctl/controls_symmetry bash controls_symmetry.sh 3 > $S/ctl/controls_symmetry.txt 2>&1
echo "END controls_symmetry rc=$? $(date '+%F %T')" >> $S/ctl/progress.log
echo "START controls_host $(date '+%F %T')" >> $S/ctl/progress.log
CTRL_LOG=$S/ctl/controls_host bash controls_host.sh 3 > $S/ctl/controls_host.txt 2>&1
echo "END controls_host rc=$? $(date '+%F %T')" >> $S/ctl/progress.log
echo "START iss_mutants $(date '+%F %T')" >> $S/ctl/progress.log
mkdir -p $S/ctl/iss_tmp
python3 iss_mutants.py --tmp $S/ctl/iss_tmp --jobs 3 > $S/ctl/iss_mutants.txt 2>&1
echo "END iss_mutants rc=$? $(date '+%F %T')" >> $S/ctl/progress.log
echo ALL_DONE >> $S/ctl/progress.log
