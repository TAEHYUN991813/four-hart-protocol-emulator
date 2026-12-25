#!/bin/bash
# v4 비트(27f8cb46) 보드 자가 시험 실행기: 칩의 SRAM 자가 시험(매크로 5개 x March 둘)과 기동 점검을 세 번 돌리고 판정함(등록 PREREG_selftest_v4.md). 밖의 핀은 구동하지 않음
# usage: PRECHECK_ONLY=1 bash run_selftest.sh | PS_GO=1 bash run_selftest.sh
set -u
HERE=$(cd "$(dirname "$0")" && pwd); P2=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_ps_hosts_sub2; PREREG=$HERE/PREREG_selftest_v4.md; TEST=selftest_v4
HP0=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V0D=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_pelper_20261222/host/pehost
FILES="$HERE/run_selftest.sh $HERE/judge_selftest.py $P2/ps_common.sh $HP0/pe_demo.py $V0D/__init__.py $V0D/bringup.py $V0D/chip.py $V0D/images.py $V0D/pins.py"
BOARD_FILES=""
source $P2/ps_common.sh
python3 -B $HERE/judge_selftest.py --selftest $HERE/v1_transcript || stop "judge self-test"
ps_checks
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS $TEST (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set"
ps_board_start
ZT=300
for r in 1 2 3; do
  for cmd in mbist bringup; do
    mm timeout -k 10 240 env PYTHONDONTWRITEBYTECODE=1 python3 -B pe_demo.py $cmd > $O/03_logs/${cmd}_$r.txt 2>&1; echo "RUN $r $cmd rc $? $(date '+%F %T') $(/usr/bin/grep '^RESULT' $O/03_logs/${cmd}_$r.txt | tail -1)" | tee -a $RES
  done
  boot_check round$r
done
python3 -B $HERE/judge_selftest.py $O/03_logs | tee -a $RES $O/judge.txt
cur_line end
trap - EXIT; ps_cleanup
echo "SELFTEST_RUN_DONE $O $(/usr/bin/grep -o 'SELFTEST_JUDGE [A-Z_]*' $O/judge.txt | tail -1)" | tee -a $RES
