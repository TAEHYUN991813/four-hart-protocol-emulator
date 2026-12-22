#!/bin/bash
# 옛 공유 bus MBIST 제어기(605dee8)와 제어기+collar 구조의 등가 시뮬레이션(tb_mbloc_equiv.v)을 여러 seed 로 돌리는 스크립트
# Usage: test/run_mbloc_equiv.sh [clocks] [seeds...]   (clocks per seed, reset once in the middle; default 2000000, seeds 1 2 3)
set -u
cd "$(dirname "$(realpath "$0")")"
CYC=${1:-2000000}; shift || true
SEEDS=${*:-1 2 3}
T=$(mktemp -d -p . .eq.XXXX)
sed 's/^module pe_mbist #(/module pe_mbist_ref #(/' ../formal/ref/pe_mbist_605dee8.v > "$T/pe_mbist_ref.v"  # 605dee8:src/pe_mbist.v (formal/ref/README.md)
grep -q "module pe_mbist_ref" "$T/pe_mbist_ref.v" || { echo "REF_RENAME_FAILED"; exit 1; }
iverilog -g2012 -o "$T/eq.vvp" -s tb_mbloc_equiv "$T/pe_mbist_ref.v" ../src/pe_mbist.v ../src/pe_mbist_col.v tb_mbloc_equiv.v || exit 1
fail=0
for s in $SEEDS; do
  vvp -n "$T/eq.vvp" +seed=$s +cycles=$CYC | grep -E "^(EQUIV|MISMATCH)" | tee -a "$T/out.txt"
done
grep -q "EQUIV FAIL" "$T/out.txt" && fail=1
grep -c "EQUIV PASS" "$T/out.txt" | grep -q "^$(echo $SEEDS | wc -w)$" || fail=1
rm -r "$T"
[ $fail -eq 0 ] && echo "MBLOC_EQUIV ALL PASS" || { echo "MBLOC_EQUIV FAIL"; exit 1; }
