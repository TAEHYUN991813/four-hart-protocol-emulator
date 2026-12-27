#!/bin/bash
# 다섯째 변이 캠페인이 "equivalent" 로 적은 변이 19개를 더 엄한 등가 검사로 다시 보고 equiv_recheck.tsv 와 견주는 스크립트
# usage: run_recheck.sh <copy of the repository> <work dir> [cores, default 0,1,2,3]
#
# Needs Yosys and yosys-abc (OSS: the folder of the OSS CAD Suite, with bin/yosys and bin/yosys-abc).
# MUTANTS: the list of the campaign, if it is not in evidence/ of the repository copy.
# TESTS=1: also run, in Icarus, the tests of the repository that show the three wrong labels, on the
# original and on the mutant (needs iverilog, make and cocotb 2.0.1; VENV: the folder with cocotb-config).
# ONLY="id id ..": only these mutants. Nothing is written into the repository copy.
# All 19 take about 20 minutes on four cores (four of them are proofs of the whole chip); the short sample
# ONLY="pe_progmem_001 pe_dly_000 pe_dly_line_003 pe_core_099" takes less than a minute.
#
# 1. seq_equiv.py on 18 mutants: the module alone with free inputs, a mutant of project.v in the whole chip.
#    A pe_pblock mutant counts as equivalent only when both configurations of the chip (ADV 1 and 0) are.
# 2. pe_core_099 connects the tick outputs of two generators to one net. Nothing reads that net (the
#    script checks it), and an output port only drives outwards (IEEE 1364-2005, 12.3.9), so inside each generator
#    tick stays its own. Yosys makes one net of both sides of a port, and there the other generator would
#    drive the inside too. So in this check both copies get a one-way buffer at that output.
# Result: <work dir>/recheck.tsv (mutant, now, detail, seconds). Last line: RECHECK PASS or RECHECK FAIL.
set -eu
[ $# -ge 2 ] || { sed -n '3,22p' "$0"; exit 2; }
H=$(cd "$(dirname "$0")" && pwd); R=$(realpath "$1"); mkdir -p "$2"; W=$(realpath "$2"); C=${3:-0,1,2,3}
M=${MUTANTS:-$R/evidence/mutation_v4_042dc351_20261227/data/mutants.json}
export PYTHONDONTWRITEBYTECODE=1
ALL="project_004 project_072 project_082 project_098 pe_pblock_067 pe_pblock_291 pe_pblock_403 pe_pblock_267 pe_pblock_388 pe_ffmem_003
 pe_sym_008 pe_sym_111 pe_dly_000 pe_dly_line_003 pe_sym_027 pe_dly_003 pe_sym_145 pe_progmem_001 pe_core_099"
ALL=${ONLY:-$ALL}
echo "start $(date '+%F %T')  src $(cat "$R"/src/*.v | sha256sum | cut -c1-16)  $("$OSS/bin/yosys" -V | cut -d' ' -f1,2)"
rm -f "$W/a.tsv" "$W/b.tsv"
tr ' ' '\n' <<< "$ALL" | grep . | grep -v '^pe_core_099$' > "$W/a.ids" || true
python3 "$H/seq_equiv.py" --src "$R/src" --mutants "$M" --ids "$W/a.ids" --work "$W/a" --out "$W/a.tsv" --cores "$C" --time 900
if grep -qw pe_core_099 <<< "$ALL"; then
  rm -rf "$W/src_one_way"; cp -r "$R/src" "$W/src_one_way"
  python3 - "$W/src_one_way" <<'PY'
import glob
import re
import sys
d = sys.argv[1]
use = [(f.split("/")[-1], n, l.strip()) for f in sorted(glob.glob(d + "/*.v")) for n, l in enumerate(open(f, encoding="utf-8"), 1) if re.search(r"\btg_tick_h\b", l)]
print("tg_tick_h is used at", use)
kinds = [bool(re.match(r"wire |\.tick +\(|assign tg_tick_h ", l)) for _, _, l in use]
assert len(use) == 4 and all(kinds), "a reader of tg_tick_h"
p = d + "/pe_tickgen.v"
t = open(p, encoding="utf-8").read()
for a, b in (("  assign tick  = on && run && last && !xc;", "  wire tick_i = on && run && last && !xc;\n  one_way u_ow (.a(tick_i), .y(tick));"),
             ("pend <= tick;", "pend <= tick_i;"), ("else if (tick) begin", "else if (tick_i) begin")):
    assert t.count(a) == 1, a
    t = t.replace(a, b)
open(p, "w", encoding="utf-8").write(t + "\nmodule one_way (input wire a, output wire y);\n  assign y = a;\nendmodule\n")
PY
  echo pe_core_099 > "$W/b.ids"
  python3 "$H/seq_equiv.py" --src "$W/src_one_way" --mutants "$M" --ids "$W/b.ids" --work "$W/b" --out "$W/b.tsv" --cores "$C" --time 900
fi
python3 - "$W" "$H/equiv_recheck.tsv" "$ALL" <<'PY'
import collections
import os
import sys
w, table, ids = sys.argv[1], sys.argv[2], sys.argv[3].split()
rows = collections.defaultdict(list)
for f in ("a.tsv", "b.tsv"):
    if os.path.exists(f"{w}/{f}"):
        for l in open(f"{w}/{f}"):
            i, mod, par, v, det, sec = l.rstrip("\n").split("\t")
            rows[i].append((v, (par + " " if par != "{}" else "") + v + " " + det, float(sec)))
want = {}
if os.path.exists(table):
    want = {l.split("\t")[0]: l.split("\t")[2] for l in open(table, encoding="utf-8").read().split("\n")[1:] if l}
bad = 0
with open(w + "/recheck.tsv", "w") as fh:
    fh.write("mutant\tnow\tdetail\tseconds\n")
    for i in ids:
        vs = [v for v, _, _ in rows[i]]
        now = "equivalent" if vs and set(vs) == {"EQUAL"} else "different" if "DIFFER" in vs else "open"
        line = f"{i}\t{now}\t{'; '.join(d for _, d, _ in rows[i])}\t{sum(s for _, _, s in rows[i]):.0f}"
        ok = want.get(i) == now
        bad += not ok
        fh.write(line + "\n")
        print(line + ("" if ok else f"\t<- the table says {want.get(i)}"))
open(w + "/bad", "w").write(str(bad))
PY
bad=$(cat "$W/bad")
if [ "${TESTS:-0}" = 1 ]; then
  export PATH=${VENV:+$VENV:}$PATH
  # mutant, test module, test: the original passes, the mutant fails in an assertion of the test
  while read -r i m t; do
    for v in original "$i"; do
      d=$W/run/$i.$v; log=$W/log/$i.$v.log; rm -rf "$d"; mkdir -p "$d" "$W/log"; cp -r "$R/test" "$R/src" "$d/"
      for x in macro tools firmware info.yaml; do ln -sfn "$R/$x" "$d/$x"; done
      [ "$v" = original ] || python3 - "$M" "$i" "$d/src" <<'PY'
import json
import sys
m = next(x for x in json.load(open(sys.argv[1], encoding="utf-8"))["mutants"] if x["id"] == sys.argv[2])
p = sys.argv[3] + "/" + m["file"]
t = open(p, encoding="utf-8", newline="").read()
for (a, b, new), old in sorted(zip(m["edits"], m["olds"]), reverse=True):
    assert t[a:b] == old
    t = t[:a] + new + t[b:]
open(p, "w", encoding="utf-8", newline="").write(t)
PY
      (cd "$d/test" && taskset -c "${C%%,*}" nice -n 19 make NODUMP=1 COCOTB_TEST_MODULES="$m" COCOTB_TEST_FILTER="$t\$") > "$log" 2>&1 || true
      res=$(grep -a "\*\* $m\.$t " "$log" | grep -ao 'PASS\|FAIL' | head -1)
      echo "$i $m.$t on ${v/$i/the mutant}: ${res:-no result}"
      [ "$res" = "$([ "$v" = original ] && echo PASS || echo FAIL)" ] || bad=$((bad + 1))
      rm -rf "$d"
    done
  done <<'PLAN'
pe_progmem_001 test_mbist_chip test_all_macros_pass
pe_dly_000 test_su_chip test_su_chip_fine_edges
pe_dly_003 test_usb_pb_fw test_pbfw_tx_pb
PLAN
fi
echo "end $(date '+%F %T')"
if [ "$bad" = 0 ]; then echo "RECHECK PASS"; else echo "RECHECK FAIL"; exit 1; fi
