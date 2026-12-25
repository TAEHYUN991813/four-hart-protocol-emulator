#!/bin/bash
# (replay_all_sub2.sh 를 고친 사본: 입력 수도 비교하고, 재생 step 이 300000 이 아니면 INVALID) 만들어지는 miter.aig 마다(swap_gpo, swap_shmaddr0, and_or_shm1we, swap_shmwe) 같은 입력 열을 재생해 결과를 replay_results.txt 에 적는 실행기 (sub2, ADD5)
X=$(cd "$(dirname "$0")" && pwd); B=$X/../mutants/fw_pack_sub2/mutants_replay; OUT=$X/replay_results.txt
grep -q "^identity " $OUT 2>/dev/null || echo "identity miter $(md5sum < $B/identity/build/miter.aig | cut -c1-8) $($X/aigrun2 $B/identity/build/miter.aig $X/dummy_no_steal_300k.stim)" >> $OUT
for m in swap_gpo swap_shmaddr0 and_or_shm1we swap_shmwe; do
  until [ -s $B/$m/build/miter.aig ] && [ -s $B/$m/build/miter.map ] && grep -q "AIG_BUILD_ONLY\|rc " $B/$m/run.log 2>/dev/null; do sleep 60; done
  stim=$X/dummy_no_steal_300k.stim
  I=$(head -1 $B/$m/build/miter.aig | awk '{print $3}'); I0=$(head -1 $B/identity/build/miter.aig | awk '{print $3}')
  if [ "$I" != "$I0" ] || ! diff -q <(grep '^input' $B/identity/build/miter.map) <(grep '^input' $B/$m/build/miter.map) > /dev/null; then
    stim=$X/stim_$m.stim
    fst2vcd $X/tree/test/tb.fst 2>/dev/null | python3 $X/vcd2stim.py $B/$m/build/miter.map $I $stim 300000 > $X/stim_$m.txt
  fi
  r=$(nice -n 19 $X/aigrun2 $B/$m/build/miter.aig $stim); case "$r" in "steps 300000 "*) ;; *) r="INVALID $r";; esac
  echo "$m miter $(md5sum < $B/$m/build/miter.aig | cut -c1-8) netlist $(awk '/^md5/{print substr($2,1,8)}' $B/$m/mutation.txt) stim $(basename $stim) $r" >> $OUT
  [ "$stim" != "$X/dummy_no_steal_300k.stim" ] && rm -f "$stim"
done
echo REPLAY_DONE >> $OUT
