#!/bin/bash
# 재생 대조용 miter.aig 둘(swap_txsr0, swap_p1addr0)을 fpga-work 에서 만드는 실행기 (sub2, ADD6, build_replay_aigs_sub2.sh 의 사본)
P=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/equiv_gl_v4/mutants/fw_pack_sub2; cd $P/tree || exit 2
export LIB=$P/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib YOSYS=$P/bin/yowasp-yosys ABC=$P/abc/bin/yosys-abc XDG_CACHE_HOME=$P/cache_mut
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$P/tree/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; O=$P/mutants_replay; mkdir -p $O
env JOBS=1 IDENTITY=0 MUT_TIMEOUT=7200 BMC_TIME=1 KEEP=1 nice -n 19 taskset -c 0-9 bash formal_replay/run_equiv_gl_mutants_4ea9936d.sh $N $O swap_txsr0 swap_p1addr0 > $P/mlog/replay_ctl_aigs.log 2>&1
for m in identity swap_txsr0 swap_p1addr0; do echo "$m $(md5sum < $O/$m/build/miter.aig 2>/dev/null | cut -c1-8) netlist $(awk '/^md5/{print $2}' $O/$m/mutation.txt 2>/dev/null | cut -c1-8)"; done > $O/aigs_ctl.txt
echo REPLAY_CTL_AIGS_DONE >> $O/aigs_ctl.txt
