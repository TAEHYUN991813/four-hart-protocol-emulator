#!/bin/bash
# run_formal_coreiso.sh 의 miter 전처리를 그대로 써서 본 BMC 만 더 깊게(기본 48 frame, 9 h) 돌리는 감싸개(도달성 대조와 심은 버그는 돌리지 않음)
# Usage: run_coreiso_bmc_deep.sh [frames] [seconds]
set -u
cd "$(dirname "$(realpath "$0")")"
YOSYS=${YOSYS:-yowasp-yosys}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
DEPTH=${1:-48}; TMO=${2:-32400}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/coreiso_bmc${DEPTH}_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_coreiso_props.sv run_formal_coreiso.sh run_coreiso_bmc_deep.sh | tee "$L/src_stamp.txt" > "$L/summary.txt"
M=$(mktemp -d -p . .ciso.XXXX)
trap 'rm -rf "$M"' EXIT
# probes, front and aig exactly as in run_formal_coreiso.sh
eval "$(sed -n '/^probes() {/,/^}/p; /^front() {/,/^}/p; /^aig() {/,/^}/p' run_formal_coreiso.sh)"
t=$SECONDS
aig ../src main || { echo "CORE_ISO_DEEP YOSYS_ERR"; tail -5 "$L/main.aig.yosys.log"; exit 1; }
echo "aig built in $((SECONDS - t)) s" | tee -a "$L/summary.txt"
/usr/bin/time -v "$ABC" -c "read_aiger $M/main.aig; fold; strash; print_stats; bmc3 -F $DEPTH -T $TMO -v;" > "$L/main.bmc3.log" 2> "$L/main.time.txt"
f=$(grep -o "was asserted in frame [0-9]*" "$L/main.bmc3.log" | head -1 | grep -o "[0-9]*$")
d=$(grep -o "No output asserted in [0-9]* frames" "$L/main.bmc3.log" | tail -1 | grep -o "[0-9][0-9]*")
last=$(grep -oE '^ *[0-9]+ \+ :' "$L/main.bmc3.log" | tail -1 | grep -oE '[0-9]+')
mem=$(grep "Maximum resident" "$L/main.time.txt" | grep -o "[0-9]*$")
if [ -n "$f" ]; then r="FAIL (frame $f)"; elif [ -n "$d" ]; then r="PASS ($d clocks from reset$(grep -q "Resource limit reached (timeout" "$L/main.bmc3.log" && echo "; -F $DEPTH asked, stopped by the $TMO s limit"))"; else r="ERROR (last frame done $last)"; fi
echo "CORE_ISO_DEEP $r, $((SECONDS - t)) s, max RSS ${mem:-?} kB" | tee -a "$L/summary.txt"
echo "logs: $L" | tee -a "$L/summary.txt"
