#!/bin/bash
# v2 claims 표의 명령을 linux-mini 의 단일 커밋 사본에서 하나씩 돌려 rc·초·끝 줄을 runs.tsv 에 남기는 실행기 (claims_20261210/tools/qrun.sh 와 같은 꼴, 코어 8-23)
# usage: qrun_v2.sh <cmds.tsv: id TAB command> <tree> <outdir>
set -u
C=$(realpath "$1"); T=$(realpath "$2"); O=$(mkdir -p "$3" && realpath "$3"); mkdir -p "$O/logs"; : > "$O/runs.tsv"
. $HOME/jane_sim/env.sh
export PATH=$PATH:$HOME/jane_formal/venv/bin:$HOME/jane_claims_v2/ots_venv/bin:$HOME/jane_claims_v2/abcbin   # abcbin: a link to OSS CAD Suite 20261106 yosys-abc only (12-23 11:41, the first equiv_gl rerun had no yosys-abc on PATH)
{ echo "start $(date '+%F %T')"; iverilog -V 2>&1 | head -1; python3 -c "import cocotb;print('cocotb',cocotb.__version__)"; yowasp-yosys -V 2>&1 | head -1; yosys-abc -q version 2>&1 | head -1; ots --version 2>&1 | head -1; git -C "$T" log --oneline -1; } > "$O/env.txt"
while IFS=$'\t' read -r id cmd; do
  [ -z "$id" ] && continue; case $id in \#*) continue;; esac
  s=$(date +%s.%N)
  ( cd "$T" && taskset -c ${B_CORES:-8-23} nice -n ${B_NICE:-5} bash -c "$cmd" ) < /dev/null > "$O/logs/$id.log" 2>&1; rc=$?
  e=$(python3 -c "print(round($(date +%s.%N)-$s,1))")
  last=$(grep -v '^\s*$' "$O/logs/$id.log" | tail -1 | tr '\t' ' ' | cut -c1-200)
  printf '%s\t%s\t%s\t%s\t%s\n' "$id" "$rc" "$e" "$cmd" "$last" >> "$O/runs.tsv"
  echo "$id rc=$rc ${e}s $last"
done < "$C"
echo "CLAIMS_V2_DONE $(date '+%F %T')" >> "$O/env.txt"
