#!/bin/bash
# can_gen_join.pe 로 저장소의 CAN 시험과 이 폴더의 세 시험(함께 시작하는 중재)을 돌리는 실행기
# usage: run_can_join.sh <repository> <module: test_can_join | test_can_join3 | test_can_b500j | test_can_gen | test_can_fc | test_can_b500 | test_can_j7> [<firmware>]
# One case each of test_can_gen (test_can_gen_sof_third_bit) and test_can_b500 (test_b500_sof_latency) fails with this program, as it should: they ask can_gen.pe to give way; test_can_join3 and test_can_b500j hold their changed copies.
set -eu
H=$(cd "$(dirname "$0")" && pwd); r=$(realpath "$1"); fw=${3:-$H/can_gen_join.pe}; [ -f "$fw" ] || fw=$H/../chip/can_gen_join.pe; fw=$(realpath "$fw")
T=$(mktemp -d); trap 'rm -rf "${T:?}"' EXIT
cp -r "$r/test" "$T/test"; cp "$H"/test_can_*.py "$T/test/"; for x in src macro tools info.yaml firmware; do ln -s "$r/$x" "$T/$x"; done
cd "$T/test"; top=; [ "$2" = test_can_j7 ] && top="TB_TOP=tb2 NODUMP=1"      # two chips on one bus, about 25 minutes
CAN_GEN_FW=$fw CAN_FC_FW=$fw CAN_J7_FW=$fw make -B $top COCOTB_TEST_MODULES="$2"
