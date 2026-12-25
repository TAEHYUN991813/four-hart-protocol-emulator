#!/bin/bash
# 재생용 miter.aig 다섯(identity, swap_gpo, swap_shmaddr0, and_or_shm1we, swap_shmwe)을 fpga-work 에서 만드는 실행기 (sub2): formal_replay/ 의 run_equiv_gl.sh 는 AIG 를 쓴 뒤 증명 없이 끝나는 사본, BMC_TIME=1 로 스크립트의 BMC 단계를 짧게
P=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/equiv_gl_v4/mutants/fw_pack_sub2; cd $P/tree || exit 2
export LIB=$P/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib YOSYS=$P/bin/yowasp-yosys ABC=$P/abc/bin/yosys-abc XDG_CACHE_HOME=$P/cache_mut
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$P/tree/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; O=$P/mutants_replay; mkdir -p $O
env JOBS=1 IDENTITY=1 MUT_TIMEOUT=7200 BMC_TIME=1 KEEP=1 nice -n 19 taskset -c 0-9 bash formal_replay/run_equiv_gl_mutants_4ea9936d.sh $N $O swap_gpo swap_shmaddr0 and_or_shm1we swap_shmwe > $P/mlog/replay_aigs.log 2>&1
for m in identity swap_gpo swap_shmaddr0 and_or_shm1we swap_shmwe; do echo "$m $(md5sum < $O/$m/build/miter.aig 2>/dev/null | cut -c1-8) netlist $(awk '/^md5/{print $2}' $O/$m/mutation.txt 2>/dev/null | cut -c1-8)"; done > $O/aigs.txt
echo REPLAY_AIGS_DONE >> $O/aigs.txt
