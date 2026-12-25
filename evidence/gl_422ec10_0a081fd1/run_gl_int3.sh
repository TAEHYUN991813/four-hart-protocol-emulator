#!/bin/bash
# int3 하드닝 netlist(07_WT/int3_gds, 422ec10)로 pad 규칙, waitp2, 핀 관련 cocotb 모듈을 컨테이너 GL 로 돌리는 스크립트
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; M=$J/07_WT/int3_gds; G=$(dirname "$(realpath "$0")")
NL=$M/tt_submission/tt_um_taehyun9999_protocol_emulator.v; md5sum $NL | tee $G/netlist_int3.md5
mods="test_dual_role test_eeprom93 test_isa2 test_uart test_usb_fs test_capture_deep test_outputs test_mem512 test_eth test_eth_rx test_spi"
one() { m=$1; d=$G/w3/$m; rm -rf $d; mkdir -p $d/test; ln -s $M/src $d/src; ln -s $M/macro $d/macro; ln -s $M/tools $d/tools; cp -r $M/firmware $d/firmware
  (cd $M/test && cp *.py tb.v Makefile requirements.txt $d/test/ 2>/dev/null); cp $NL $d/test/gate_level_netlist.v
  s=$(date +%s)
  timeout 21600 docker run --rm --user "$(id -u):$(id -g)" -v $J:$J:ro -v $d:/work -v $J/04_LOCAL_FLOW/pdk:/pdk:ro -e PDK_ROOT=/pdk -e PDK=ihp-sg13cmos5l \
    --entrypoint bash tt-local-check:1 -c "export HOME=/tmp PATH=\$(cat /opt/nix_path):\$PATH; . /opt/venv-test/bin/activate; cd /work/test && GATES=yes make COCOTB_TEST_MODULES=$m" > $d/run.log 2>&1; rc=$?
  t=$(grep -oE 'TESTS=[0-9]+ PASS=[0-9]+ FAIL=[0-9]+ SKIP=[0-9]+' $d/run.log | tail -1)
  echo "$m rc=$rc ${t:-NO_SUMMARY} elapsed_s=$(( $(date +%s)-s ))" | tee -a $G/summary_int3.txt; }
export -f one; export G M NL J
: > $G/summary_int3.txt
printf '%s\n' $mods | xargs -P 4 -I{} bash -c 'one {}'
echo "GL_INT3_DONE $(grep -c 'FAIL=0 ' $G/summary_int3.txt)/$(wc -l < $G/summary_int3.txt) modules with FAIL=0"
