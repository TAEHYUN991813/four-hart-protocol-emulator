#!/bin/bash
# 252개 변이의 판정 가운데 작은 표본(시험이 잡은 다섯, 증명 둘, 증명이 되면 안 되는 대조 하나, 원본의 열린 값)을 저장소 사본 하나로 다시 확인하는 스크립트
# usage: run_check.sh <the repository, or a copy of it> [work dir]
#
# Needs python3, iverilog, make and cocotb 2.0.1 (VENV: the folder with cocotb-config, if it is not in PATH), and Yosys
# with yosys-abc (OSS: the folder of the OSS CAD Suite, with bin/yosys and bin/yosys-abc).
# CORES (default 0,1,2,3): the processor cores to use. Nothing is written into the repository. The work folder (default:
# a new one under TMPDIR) needs 500 MB; after a PASS only its logs and tables stay.
# Without more settings it checks a sample:
#   - five mutants that a test catches: the test passes on the original and fails in an assertion on the mutant;
#   - two mutants without effect: one proof of the module, one of the whole chip, both EQUAL;
#   - one control, a mutant that shows at a pin, with the masks of a proof: it must not come out EQUAL;
#   - the open values of the original: EQUAL.
# ONLY="id id ..": other mutants of results.tsv. ONLY=all: all 252 (some hours). For a mutant without effect this also
# runs its second proof on the whole chip, if it has one, and the proof about its open values; for an open one it runs
# the test that shows the difference.
# Last line: OPEN252 PASS or OPEN252 FAIL.
set -eu
[ $# -ge 1 ] || { sed -n '3,17p' "$0"; exit 2; }
H=$(cd "$(dirname "$0")" && pwd); R=$(realpath "$1"); W=${2:-$(mktemp -d "${TMPDIR:-/tmp}/open252.XXXX")}; mkdir -p "$W"; W=$(realpath "$W")
export PYTHONDONTWRITEBYTECODE=1
: "${OSS:?set OSS to the folder of the OSS CAD Suite}"
[ -n "${VENV:-}" ] || command -v cocotb-config > /dev/null || { echo "cocotb-config is not in PATH: set VENV to its folder"; exit 2; }
[ -n "${VENV:-}" ] || VENV=$(dirname "$(command -v cocotb-config)")
export VENV OSS PATH=$VENV:$PATH
SAMPLE="pe_core_109 pe_pblock_225 pe_sym_001 pe_dly_018 pe_shm_037 pe_shm_023 pe_capture_010"
CONTROL=; [ -n "${ONLY:-}" ] || CONTROL=pe_capture_000
IFS=, read -ra C <<< "${CORES:-0,1,2,3}"; n=${#C[@]}
E=$R/evidence/mutation_v4_042dc351_20261227; M=$E/data/mutants.json
[ -f "$M" ] && [ -d "$R/macro" ] || { echo "$R is not the whole repository: $M or macro/ is missing"; exit 2; }
echo "start $(date '+%F %T')  src $(cat "$R"/src/*.v | sha256sum | cut -c1-16)  $("$OSS/bin/yosys" -V | cut -d' ' -f1,2)  work $W"

# the stamped files are the ones that ran
(cd "$H" && grep -hoE '^ *[0-9a-f]{64}  [a-z0-9_./]+$' SHA256SUMS_open252.txt RULES_ADD*.md | sed 's/^ *//' | while read -r s f; do
  [ ! -f "$f" ] || echo "$s  $f"; done | sha256sum -c --quiet) && echo "PASS stamped files unchanged" || { echo "FAIL a stamped file has changed"; echo "OPEN252 FAIL"; exit 1; }

# the folder in which the campaign's own runner builds its copies: links to the repository, the tests, the tools
rm -rf "$W/home" "$W/fin" "$W/proof" "$W"/*.tsv "$W"/*.ids; mkdir -p "$W/home/base/tools" "$W/proof"
for f in "$R"/*; do [ "$(basename "$f")" = tools ] || ln -s "$f" "$W/home/base/"; done
for f in "$R"/tools/*; do ln -s "$f" "$W/home/base/tools/"; done
ln -s "$E/run/mut_tools" "$W/home/base/tools/mutation_campaign"
ln -s "$M" "$W/home/mutants.json"; ln -s "$H/tools" "$W/home/tools"
ln -s "$H/tests" "$W/home/tests_new"; ln -s "$H/tests/wand" "$W/home/tests_wand"; ln -s "$H/tests/icarus" "$W/home/tests_icarus"

# what to do: pairs.tsv for the tests, <tool>.ids for the proofs
python3 - "$H" "$W" "${ONLY:-$SAMPLE}" <<'PY'
import csv
import sys
h, w, only = sys.argv[1], sys.argv[2], sys.argv[3].split()
rows = {r["mutant"]: r for r in csv.DictReader(open(h + "/results.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)}
test = {r["mutant"]: r["test"] for r in csv.DictReader(open(h + "/tests/reasons.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)}
tool = {r["mutant"]: r["tool"] for r in csv.DictReader(open(h + "/proofs.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)}
ids = list(rows) if only == ["all"] else only
unknown = [i for i in ids if i not in rows]
assert not unknown, f"not in results.tsv: {unknown}"
caught = [i for i in ids if i in test]            # the open ones too: a test shows them
with open(w + "/pairs.tsv", "w") as fh:
    for t in sorted({test[i] for i in caught}):
        fh.write(f"original\t{t}\n")
    for i in caught:
        fh.write(f"{i}\t{test[i]}\n")
for t in ("sec.py", "sec3.py", "step_equiv.py"):
    x = [i for i in ids if tool.get(i) == t]
    if x:
        open(f"{w}/{t}.ids", "w").write("\n".join(x) + "\n")
        if t != "step_equiv.py":                  # these have a second proof with step_equiv.py
            open(w + "/second.ids", "a").write("\n".join(x) + "\n")
open(w + "/expect.tsv", "w").write("".join(f"{i}\t{rows[i]['result']}\n" for i in ids))
PY

k=0; pids=()
job() { taskset -c "${C[$((k % n))]}" nice -n 19 "$@" & pids+=($!); k=$((k + 1)); }    # one core for each job, in turn
TOOL="--src $R/src --mutants $M"
if [ -z "${ONLY:-}" ]; then
  job python3 "$H/tools/open_values.py" $TOOL --work "$W/proof/ov" --out "$W/open.tsv" --core "${C[$((k % n))]}" original > "$W/open.log" 2>&1
  echo $CONTROL > "$W/control.ids"
  job python3 "$H/tools/step_equiv.py" $TOOL --spec "$H/specs/controls3.json" --ids "$W/control.ids" --work "$W/proof/control" --out "$W/control.tsv" --cores "${C[$((k % n))]}" > "$W/control.log" 2>&1
  job python3 "$H/tools/step_equiv.py" $TOOL --spec "$H/specs/spec.json" --ids "$W/step_equiv.py.ids" --work "$W/proof/step" --out "$W/step.tsv" --cores "${C[$((k % n))]}" > "$W/step.log" 2>&1
  job python3 "$H/run/final_run.py" "$W/home" "$W/pairs.tsv" "$W/fin" "${C[$((k % n))]}" > "$W/fin.log" 2>&1
  job python3 "$H/tools/sec.py" $TOOL --ids "$W/sec.py.ids" --work "$W/proof/sec" --out "$W/sec.tsv" --cores "${C[$((k % n))]}" > "$W/sec.log" 2>&1
  for p in "${pids[@]}"; do wait "$p" || true; done
else
  all=${CORES:-0,1,2,3}; P="taskset -c $all nice -n 19 python3"
  [ ! -s "$W/pairs.tsv" ] || $P "$H/run/final_run.py" "$W/home" "$W/pairs.tsv" "$W/fin" "$all" > "$W/fin.log" 2>&1 || true
  [ ! -f "$W/step_equiv.py.ids" ] || $P "$H/tools/step_equiv.py" $TOOL --spec "$H/specs/spec.json" --ids "$W/step_equiv.py.ids" --work "$W/proof/step" --out "$W/step.tsv" --cores "$all" > "$W/step.log" 2>&1 || true
  [ ! -f "$W/sec.py.ids" ] || $P "$H/tools/sec.py" $TOOL --ids "$W/sec.py.ids" --work "$W/proof/sec" --out "$W/sec.tsv" --cores "$all" > "$W/sec.log" 2>&1 || true
  [ ! -f "$W/sec3.py.ids" ] || $P "$H/tools/sec3.py" $TOOL --ids "$W/sec3.py.ids" --work "$W/proof/sec3" --out "$W/sec3.tsv" --cores "$all" --time 3000 > "$W/sec3.log" 2>&1 || true
  [ ! -f "$W/second.ids" ] || $P "$H/tools/step_equiv.py" $TOOL --spec "$H/specs/spec21.json" --ids "$W/second.ids" --work "$W/proof/second" --out "$W/second.tsv" --cores "$all" > "$W/second.log" 2>&1 || true
  # the open values of every mutant without effect, one job on each core
  cat "$W"/*.py.ids 2> /dev/null > "$W/open.ids" || true
  for c in "${C[@]}"; do
    (for i in $(awk -v n="$n" -v k="$k" 'NR % n == k' "$W/open.ids"); do
      taskset -c "$c" nice -n 19 python3 "$H/tools/open_values.py" $TOOL --work "$W/proof/ov$c" --out "$W/open.$c.tsv" --core "$c" "$i" > "$W/open.$c.log" 2>&1 || true
      rm -rf "$W/proof/ov$c/$i"; done) &
    k=$((k + 1))
  done; wait
  cat "$W"/open.*.tsv > "$W/open.tsv" 2> /dev/null || true
fi

r=0; python3 - "$W" "$CONTROL" <<'PY' || r=$?
import collections
import glob
import json
import os
import sys
w, control = sys.argv[1:]
bad = 0


def say(ok, text):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + text)


fin = collections.defaultdict(dict)
if os.path.exists(w + "/fin/results.jsonl"):
    for r in map(json.loads, open(w + "/fin/results.jsonl")):
        fin[r["mutant"]][r["case"]] = r
eq = collections.defaultdict(list)
for f, col in (("step", 2), ("sec", 3), ("sec3", 3)):
    if os.path.exists(f"{w}/{f}.tsv"):
        for l in open(f"{w}/{f}.tsv"):
            x = l.rstrip("\n").split("\t")
            eq[x[0]].append(x[col])
opened = {l.split("\t")[0]: l.split("\t")[1] for l in open(w + "/open.tsv")} if os.path.exists(w + "/open.tsv") else {}
two = {l.split("\t")[0]: l.split("\t")[2] for l in open(w + "/second.tsv")} if os.path.exists(w + "/second.tsv") else {}
want2 = set(open(w + "/second.ids").read().split()) if os.path.exists(w + "/second.ids") and not control else set()
pairs = dict(l.rstrip("\n").split("\t") for l in open(w + "/pairs.tsv") if not l.startswith("original"))
for l in open(w + "/expect.tsv"):
    i, want = l.rstrip("\n").split("\t")
    if i in pairs:
        t = pairs[i]
        o, m = fin["original"].get(t, {}), fin[i].get(t, {})
        say(o.get("verdict") == "pass" and m.get("verdict") == "fail" and "AssertionError" in m.get("why", ""),
            f"{i} ({want}): {t} on the original: {o.get('verdict')}, on the mutant: {m.get('verdict')} ({m.get('why', '')[:120]})")
    else:
        ok = bool(eq[i]) and set(eq[i]) == {"EQUAL"} and (bool(control) or opened.get(i) == "EQUAL") and (i not in want2 or two.get(i) == "EQUAL")
        say(ok, f"{i}: proof {', '.join(eq[i]) or 'no result'}" + (f", second proof {two.get(i)}" if i in want2 else "") + ("" if control else f", open values {opened.get(i)}"))
if control:
    v = [l.split("\t")[2] for l in open(w + "/control.tsv")] if os.path.exists(w + "/control.tsv") else []
    say(bool(v) and "EQUAL" not in v, f"{control}, a control that shows at a pin: {', '.join(v) or 'no result'}")
    say(opened.get("original") == "EQUAL", f"open values of the original: {opened.get('original')}")
print("OPEN252 " + ("FAIL" if bad else "PASS"))
sys.exit(bool(bad))
PY
[ $r != 0 ] || rm -rf "$W/proof" "$W"/fin/w[0-9]*
exit $r
