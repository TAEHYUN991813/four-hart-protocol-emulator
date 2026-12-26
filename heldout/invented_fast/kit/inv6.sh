#!/bin/bash
# 지어낸 프로토콜 차례의 작업 폴더를 만들고 고정하고 판정하는 도구
# usage: inv6.sh base <commit>            the parts of the repository that the runner uses, once
#        inv6.sh spec <record.json>       one folder per drawn protocol with limits.md and features.txt
#        inv6.sh prompt <spec|test|review|clarify|correct|fw> <id>   writes the text for the session of that step into its folder and prints the path
#        inv6.sh stamp <name> <file...>   sha256 list and OpenTimestamps proof of files (specifications, frozen tests)
#        inv6.sh test <id>                folder of the author of the tests
#        inv6.sh freeze <id>              checks (self talk passes, the tests pass on the node model and all fail on an empty program, review there), then freezes
#        inv6.sh fw <id>                  folder of the author of the firmware
#        inv6.sh judge <id>               the coordinator's run: frozen tests, firmware as handed in, then the planted faults
set -euo pipefail
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; K=$J/GATE/v3v4_20261222/invented_fast_director_20261226/kit; W=${W:-$J/07_WT/inv6}; BASE=${BASE:-/dev/shm/inv6_base}; REPO=${REPO:-$J/07_WT/v4_demo_readme_director_20261225}
OTS=$J/99_KEPT_20261122/venv_ots/bin/ots; c=${1:?}; shift; mkdir -p /dev/shm/inv6_tmp "$W"
core() { local n; n=$(ls "$W" | /usr/bin/grep '^inv_' | /usr/bin/grep -n "^$1\$" | cut -d: -f1); set -- ${CORES:-0 1 2 3 4 5 6 7 8}; shift $(((n - 1) % $#)); echo "$1"; }
runner() { sed "s#@F@#$1#; s#@ID@#$2#g; s#@BASE@#$BASE#; s#@CORE@#$(core "$2")#" "$K/run.in" > "$1/run"; chmod +x "$1/run"; }
bench() { mkdir -p "$1"; cp "$BASE"/test/{tb.v,fw_host.py} "$K"/{BENCH.md,node.py,node_model.py,wires.py,tb_wires.v} "$1/"; sed -n '/^class Bench/,/^async def uart_send/p' "$BASE/test/test.py" | sed '$d' > "$1/Bench_of_test.py"; }
case $c in
base) chmod -R u+w "$BASE" 2>/dev/null || true; rm -rf "${BASE:?}"; mkdir -p "$BASE"; git -C "$REPO" archive "$1" src macro tools test docs/architecture.md docs/isa3.md docs/pblock.md docs/tickgen.md docs/petime.md docs/first_protocol info.yaml firmware/{edge_rx,edge_learn,eth_pb,usb_fs_pb,rmii_pb,spw_pb}.pe | tar -x -C "$BASE"
  mv "$BASE/firmware" "$BASE/examples"; cp "$BASE/test/test_su_chip.py" "$BASE/examples/"; find "$BASE/test" -maxdepth 1 -name 'test_*.py' -delete; cp "$K/node.py" "$BASE/test/"; cp -r "$K" "$BASE/kit"
  X=$(mktemp -d /dev/shm/inv6_tmp/vb.XXXX); cp -a "$BASE/test" "$X/test"; for x in src macro tools info.yaml; do ln -s "$BASE/$x" "$X/$x"; done; printf 'import cocotb\nfrom test import Bench\n@cocotb.test()\nasync def idle(dut):\n    b = Bench(dut); await b.start(); assert len(await b.status()) == 6\n' > "$X/test/idle.py"
  OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; ( cd "$X/test" && env VERILATOR_ROOT="$OSS/share/verilator" PATH="$J/07_WT/static_k/.venv3p/bin:$OSS/bin:$PATH" taskset -c "${BCORES:-4,8,9}" nice -n 10 make -j3 SIM=verilator FST= SIM_BUILD="$BASE/vbuild" COCOTB_TEST_MODULES=idle EXTRA_ARGS="--timing -O3 -Wno-fatal -Wno-lint -Wno-style" ) > "$BASE/vbuild.log" 2>&1 || { tail -n 5 "$BASE/vbuild.log"; exit 6; }
  [ -x "$BASE/vbuild/Vtop" ] && /usr/bin/grep -qE "TESTS=1 PASS=1 FAIL=0" "$BASE/vbuild.log" || { echo "ERROR the fast simulator was not built"; tail -n 5 "$BASE/vbuild.log"; exit 6; }
  rm -rf "${X:?}"; chmod -R a-w "$BASE/vbuild"; echo "src $(git -C "$REPO" rev-parse "$1:src" | cut -c1-8), $(du -sm "$BASE" | cut -f1) MB";;
spec) R=$(realpath "$1"); for id in $(python3 -c "import json,sys; print(*[p['id'] for p in json.load(open('$R'))['protocols']])"); do mkdir -p "$W/$id/spec"; cp "$REPO/heldout/invented_fast/limits.md" "$W/$id/spec/" 2>/dev/null || cp "$K/../invented/limits.md" "$W/$id/spec/"
  python3 "${TOOL:-$REPO/heldout/invented_fast/draw_features.py}" show "$R" "$id" > "$W/$id/spec/features.txt"; echo "$W/$id/spec"; done;;
prompt) case $1 in spec) p=spec/TASK.md;; clarify) p=spec/TASK_clarify.md;; test) p=t/TASK.md;; correct) p=t/TASK_correct.md; cp "$W/$2/spec/spec.md" "$W/$2/review/review.md" "$W/$2/t/";; review) p=review/TASK.md;; fw) p=f/TASK.md;; esac; mkdir -p "$(dirname "$W/$2/$p")"
  sed "s#@W@#$W#g; s#@ID@#$2#g; s#@CORE@#$(core "$2")#g" "$K/PROMPT_$1.md" > "$W/$2/$p"; echo "$W/$2/$p";;
stamp) n=$1; shift; sha256sum "$@" > "$W/SHA256SUMS_$n"; "$OTS" stamp "$W/SHA256SUMS_$n" 2>&1 | tail -n 1; date -u '+%FT%TZ';;
test) id=$1; T=$W/$id/t; mkdir -p "$T/tests" "$T/out"; bench "$T/read"; cp "$W/$id/spec/spec.md" "$T/"; runner "$T" "$id"; echo "TEST_FOLDER $T";;
freeze) id=$1; T=$W/$id/t; cd "$T"; [ -s "$W/$id/review/review.md" ] || { echo "ERROR no review"; exit 3; }
  cp "$W/$id/spec/spec.md" spec.md
  ./run selftalk selftalk_$id | tail -n 1 || { echo "ERROR the models do not talk"; exit 4; }
  ./run model test_$id | tail -n 1 || { echo "ERROR the node model does not pass the tests of the chip"; exit 6; }
  ./run null test_$id | tail -n 1 || { echo "ERROR a test passes on a chip that does nothing"; exit 5; }
  rm -rf "$W/$id/frozen"; mkdir "$W/$id/frozen"; cp tests/*.py "$W/$id/frozen/"; cp "$W/$id/spec/spec.md" "$W/$id/frozen/"; bash "$0" stamp "frozen_$id" "$W/$id"/frozen/*; chmod -R a-w "$W/$id/frozen"; echo "FROZEN $id";;
fw) id=$1; F=$W/$id/f; [ -d "$W/$id/frozen" ] || { echo "ERROR not frozen"; exit 3; }; mkdir -p "$F"/{firmware,extra,notes,out,bugs}; bench "$F/read"; cp "$BASE"/docs/{architecture,isa3,pblock,tickgen,petime}.md "$F/read/"; cp -r "$BASE/docs/first_protocol" "$BASE/examples" "$F/read/"
  python3 -c "import ast; print(ast.get_docstring(ast.parse(open('$BASE/tools/peasm.py').read())))" > "$F/read/peasm_header.txt"; cp -r "$W/$id/frozen" "$F/frozen"; runner "$F" "$id"; chmod -R a-w "$F/read" "$F/frozen"; date -u '+%FT%TZ' > "$F/START"; echo "FW_FOLDER $F";;
judge) id=$1; F=$W/$id/f; O=$W/$id/judge; mkdir -p "$O"; cd "$F"; (cd "$W" && sha256sum -c --quiet "SHA256SUMS_frozen_$id") || { echo "ERROR frozen files changed"; exit 4; }; for f in "$W/$id"/frozen/*; do cmp "$f" "frozen/$(basename "$f")"; done
  sha256sum firmware/*.pe bugs/*.pe | tee "$O/firmware.sha256" | cut -c1-90; python3 -B "$K/collect6.py" "$W" "$REPO" --files "$id"; taskset -c "$(core "$id")" env PATH="$J/07_WT/static_k/.venv3p/bin:$PATH" TMPDIR=/dev/shm/inv6_tmp KEEP_LOG="$O/check.log" "$REPO/heldout/invented_fast/check.sh" "$id" | tee "$O/result.txt" || true; for f in bugs/*.pe; do [ -e "$f" ] || continue; echo "== planted fault $f"; { FW=$f ./run sim test_$id || true; } | /usr/bin/grep -E "TESTS=| FAIL "; done | tee "$O/planted.txt"; echo "JUDGED $(tail -n 1 "$O/result.txt")";;
*) sed -n 3,11p "$0"; exit 2;;
esac
