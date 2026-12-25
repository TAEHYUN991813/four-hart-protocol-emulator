#!/bin/bash
# 정정 자료의 표 파일을 실행 출력에서 모두 다시 만드는 스크립트 (시뮬레이션은 하지 않음)
# usage: make_tables.sh <evidence/sim_without_launcher_20261225> <its raw.tar.xz unpacked: the folder raw> <the raw folder of this run> <folder for the tables>
set -eu; B=$(cd "$(dirname "$0")" && pwd); E=$1; P=$2; R=$3; T=$4; py="python3 -B"; mkdir -p "$T"
A="$P/fast_1.txt $P/fast_2.txt $P/fast_3.txt"; M="$R/short_edge2_1.txt $R/short_edge2_2.txt $R/short_edge2_3.txt $R/short_edge1_1.txt $R/short_edge1_2.txt $R/short_edge1_3.txt"
X="$T/clock_change_expected.txt"; C="$R/change_launcher.txt $R/change_launcher_cs.txt $R/change_program.txt"
{ echo "Shortest bit: both ends within 3 clocks, read in the middle of the bit, three phases. launcher_fast and edge_fast: the published runs (raw/fast_1..3.txt), edge2 and edge1: spi_device_edge_fast6.pe on two harts and on one"
  $py $E/bench/table_speed.py $A $M; echo; $py $B/table_largest.py 41 80 $A $M; echo; echo "Errors (answer minus true end, in clocks) by length of the bit"; $py $E/bench/table_fast.py $A $M
  [ -f $R/short_new_edge1_9.txt ] && { echo; echo "Three new phases, not used while the program was written (prediction: shortest_bit_new_phases_expected.txt); bits of 56 down to 38 ticks"; { $py $E/bench/table_speed.py $R/short_new_*.txt; $py $B/table_largest.py 41 56 $R/short_new_*.txt; } | sed "s/^/new phases: /"; }; } > $T/shortest_bit_two_harts.txt
{ echo "The host changes its bit length without a restart (settings, right answers and prediction for the launcher: clock_change_expected.txt; prediction for the program: clock_change_expected_3.txt)"
  echo "launcher: spi_device_pel_fast.pe; launcher_cs: the same with repaired waits; program: spi_device_edge_fast6.pe on two harts"
  $py $B/clock_change.py table $C | grep ^SUM; echo; echo "Each change (A, B: ends found, C: 8 reads after the search, 1 = right)"; $py $B/clock_change.py table $C | grep -v ^SUM; echo; echo "Against the predictions"
  $py $B/clock_change_check.py $X launcher=launcher $R/change_launcher.txt; $py $B/clock_change_check.py $X launcher_cs=launcher $R/change_launcher_cs.txt; $py $B/clock_change_check.py $X program=third $R/change_program.txt; } > $T/clock_change.txt
{ echo "Uneven host clock: launcher and edge2_self are the published runs (raw/uneven_jitter.txt, raw/uneven_pause.txt), program is spi_device_edge_fast6.pe on two harts"
  echo "The seven rows of the published table: searches with both ends within 2 clocks of the answer for an even clock"
  $py $E/bench/table_uneven.py $P/uneven_jitter.txt $P/uneven_pause.txt $R/uneven_jitter.txt $R/uneven_pause.txt > $T/.u; $py $B/table_uneven_rows.py < $T/.u; echo; cat $T/.u; rm -f $T/.u; 
  [ -f $R/uneven_new_jitter.txt ] && { echo; echo "New random seeds 7 to 12, not looked at while the program was written (prediction: uneven_clock_new_seeds_expected.txt); launcher is spi_device_pel_auto2.pe"; $py $E/bench/table_uneven.py $R/uneven_new_jitter.txt $R/uneven_new_pause.txt > $T/.u; $py $B/table_uneven_rows.py < $T/.u; echo; cat $T/.u; rm -f $T/.u; }; } > $T/uneven_clock_two_harts.txt
{ echo "Read moments from 42 % to 80 % of the bit: launcher_fast and edge_fast are the published run (raw/grid_fast.txt), edge2 and edge1 are spi_device_edge_fast6.pe on two harts and on one"
  cat $P/grid_fast.txt $R/grid.txt > $T/.grid; $py $B/table_largest.py 46 80 $T/.grid; echo; $py $E/bench/table_grid.py $T/.grid; rm -f $T/.grid; } > $T/read_moment_grid_two_harts.txt
{ echo "Wire delays of the board in the simulation; 64 open settings for the two constants, then the hidden ones in the order of sets_464.txt (as many as are named below), judged as on the board"
  echo "launcher and launcher_same: spi_device_pel_fast2.pe, all its runs and the ones with the settings of the other two; edge2 and edge1: spi_device_edge_fast6.pe on two harts and on one"
  head -n $(grep -c "KA SIM" $R/pred_edge1.txt) $R/pred_launcher.txt | sed "s/^launcher /launcher_same /" > $T/.l; $py $B/table_pred.py $T/.l $R/pred_edge2.txt $R/pred_edge1.txt; $py $B/table_pred.py $R/pred_launcher.txt; rm -f $T/.l; } > $T/accuracy_board_delays.txt
