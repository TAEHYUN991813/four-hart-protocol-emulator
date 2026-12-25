#!/bin/bash
# (start_claims_B3.sh 사본, claims B3 ADD1) 마지막 문서 커밋에서 여섯 행 확인·A 지문 SAME 확인 뒤 등록문을 채우고 도장을 찍은 다음 실행: usage B_CORES=<코어> start_claims_B3_ADD1.sh <commit>
set -u
C=$(cd "$(dirname "$0")" && pwd); S=$(dirname "$C"); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; W=$J/07_WT/v4_docs_wip_20261223
[ -n "${B_CORES:-}" ] || { echo "STOP: set B_CORES"; exit 2; }
export B_CORES B_NICE=${B_NICE:-10}
K=$(git -C $W rev-parse --verify "${1:?commit}^{commit}") || exit 2; K8=${K:0:8}
[ -s $C/GO_B3_ADD1 ] && { echo "STOP: GO_B3_ADD1 exists already"; exit 2; }
python3 $C/b_rows_inputs.py $J/01_DESIGN_REPO be162494 $K > $C/b_rows_inputs_be162494_$K8.txt 2>&1
L=$(tail -1 $C/b_rows_inputs_be162494_$K8.txt); echo "$L"
[ "$(echo "$L" | sed 's/.*read a changed path: //')" = "evidence ledger readme_numbers doclinks doc_controls phmap" ] || { echo "STOP: the changed rows are not the six of the registration"; exit 2; }
python3 $S/claims_fp.py compare $J/01_DESIGN_REPO $S/fp_A_ADD8.txt $K > $C/fp_compare_ADD8_$K8.txt || { cat $C/fp_compare_ADD8_$K8.txt; echo "STOP: the A fingerprint is not SAME"; exit 2; }
sed -e "s/COMMIT8/$K8/g" -e "s/COMMIT/$K/g" -e "s/CORES/$B_CORES/g" -e '1s/.*/<!-- v4 claims B3 의 덧붙임 ADD1: 마지막 문서 커밋에서 여섯 행 (r5_prep, '"$(date '+%F %T %Z')"') -->/' $C/PREREG_claims_B3_ADD1_DRAFT.md > $C/PREREG_claims_B3_ADD1.md
grep -q -e COMMIT -e CORES $C/PREREG_claims_B3_ADD1.md && { echo "STOP: COMMIT or CORES left in the text"; exit 2; }
{ cd $C && sha256sum PREREG_claims_B3_ADD1.md run_claims_B3_ADD1.sh judge_claims_B3_ADD1.py b_rows_inputs.py b_rows_inputs_be162494_$K8.txt fp_compare_ADD8_$K8.txt; cd $S && sha256sum qrun_B_v4.sh claims_fp.py fp_A_ADD8.txt; } > $C/SHA256SUMS_claims_B3_ADD1.txt || exit 4
cd $C && timeout 120 $J/99_KEPT_20261122/venv_ots/bin/ots stamp SHA256SUMS_claims_B3_ADD1.txt || exit 4
[ -s $C/SHA256SUMS_claims_B3_ADD1.txt.ots ] || { echo "STOP: no .ots after stamping"; exit 4; }
ls -l --time-style=full-iso $C/PREREG_claims_B3_ADD1.md $C/SHA256SUMS_claims_B3_ADD1.txt.ots
echo $K > $C/GO_B3_ADD1
exec bash $C/run_claims_B3_ADD1.sh 7>&-
