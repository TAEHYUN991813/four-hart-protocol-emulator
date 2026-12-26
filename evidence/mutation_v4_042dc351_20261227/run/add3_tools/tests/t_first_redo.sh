#!/bin/bash
# first_redo.py 의 시험: 사본에서 합치기가 통과하는 경우 하나와 거부해야 하는 경우 넷을 봄(진짜 기록은 읽기만 함, 다시 돌린 줄은 지어냄)
set -u; KIT=$(realpath "$(dirname "$0")/../.."); T=$(mktemp -d /dev/shm/jane_tmp/t_redo.XXXX); FW=$KIT/mut_v4_042dc351_fw; PY="python3 -B"; R=$KIT/add3_tools/first_redo.py
$PY $R list $KIT/pool_first $KIT/pool_first_out $T/redo.tsv
main() { rm -rf "${T:?}/m"; mkdir -p $T/m/tree/tools $T/m/work; cp -r $FW/tree/tools/mutation $T/m/tree/tools/; cp $FW/COMMIT $T/m/; cp $FW/mut/work/{records.jsonl,baseline.json} $T/m/work/; [ "$1" = old ] || cp $KIT/mut_tools/mutrun.py $T/m/tree/tools/mutation/; }
fake() { $PY - "$KIT/pool_first_out/rows.jsonl" "$T/redo.tsv" "$T/$1" "$2" <<'P'
import json, os, sys
src, tsv, d, how = sys.argv[1:]; os.makedirs(d + "/stamps"); drop = {tuple(l.split("\t")[:2]) for l in open(tsv)}; out = []
for l in open(src):
    x = json.loads(l); i, s = x["row"]["id"], x["seat"]
    if i == "pe_core_147":
        if s.startswith("window-mini"): out.append(dict(x, seat="local:1"))
    elif (i, s) in drop: out.append(dict(x, seat="local:2"))
if how == "differ": out = [x for x in out if not (x["row"]["id"] == "pe_core_147" and x["row"]["kind"] == "parked")] + [{"seat": "local:1", "unit": "x", "row": {"id": "pe_core_147", "kind": "final", "verdict": "killed", "killer": "test.test_uart_full_duplex"}}]
if how == "short": out = [x for x in out if x["row"]["id"] != sorted(i for i, _ in drop)[-1]]
open(d + "/rows.jsonl", "w").writelines(json.dumps(x) + "\n" for x in out)
P
}
merge() { $PY $KIT/add2_tools/mut_split.py merge-mut --pool $KIT/pool_first --out "$1" --work $T/m/work --tree $T/m/tree --mutants $FW/mut/mutants.json 2>&1 | tail -n 3 | cut -c1-260; }
ok=0; say() { echo "--- $1"; }
want() { local o; o=$(cat); echo "$o"; echo "$o" | /usr/bin/grep -qE "$1" && ok=$((ok + 1)) || echo "UNEXPECTED, wanted: $1"; }
say "a: the first run as it is, main tree as it is: refused for both reasons"; main old; want "MERGE REFUSED: 2 problems" < <(merge $KIT/pool_first_out)
say "b: joined, registered mutrun.py: merged"; main new; fake b good; $PY $R join $KIT/pool_first_out $T/redo.tsv $T/jb $T/b; want "MERGE_MUT first: 700 mutants, .*overlap 10 agree" < <(merge $T/jb)
say "c: joined, but the patched mutrun.py stays: refused"; main old; want "MERGE REFUSED: 1 problems" < <(merge $T/jb)
say "d: the new run of pe_core_147 differs from window-mini: refused"; main new; fake d differ; $PY $R join $KIT/pool_first_out $T/redo.tsv $T/jd $T/d; want "MERGE REFUSED: 1 problems" < <(merge $T/jd)
say "e: one mutant was not run again: refused"; main new; fake e short; $PY $R join $KIT/pool_first_out $T/redo.tsv $T/je $T/e; want "MERGE REFUSED: 1 problems" < <(merge $T/je)
rm -rf "${T:?}"; [ $ok = 5 ] && echo "T_FIRST_REDO PASS 5 of 5" || { echo "T_FIRST_REDO FAIL $ok of 5"; exit 1; }
