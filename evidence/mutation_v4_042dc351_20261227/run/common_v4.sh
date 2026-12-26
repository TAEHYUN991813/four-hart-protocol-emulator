#!/bin/bash
# coverage 와 mutation 실행기가 함께 쓰는 준비 함수: 도구 찾기, 커밋 사본 꺼내기, 출력 폴더 점검 (source 로 읽음)
JANE=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
die() { echo "STOP: $*" >&2; exit 2; }

# 도구: 이 PC 와 linux-mini 에서 옛 측정과 같은 판만 받는다
find_tools() {
  local d
  VENV=; OSS=
  for d in $JANE/07_WT/static_k/.venv3p /home/th/jane_sim/venv3p; do [ -x $d/bin/cocotb-config ] && { VENV=$d; break; }; done
  for d in /mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite /home/th/ispd27/rootfs/opt/oss-cad-suite; do
    [ -x $d/bin/verilator ] && { OSS=$d; break; }; done
  [ -n "$VENV" ] || die "cocotb 2.0.1 venv(.venv3p / venv3p) 가 없습니다"
  [ "$($VENV/bin/python -c 'import cocotb; print(cocotb.__version__)')" = 2.0.1 ] || die "cocotb 가 2.0.1 이 아닙니다"
}

# Icarus 11.0: linux-mini 는 /home/th/jane_sim/bin 의 wrapper, 이 PC 는 /usr/bin
icarus_path() {
  if [ -x /home/th/jane_sim/bin/iverilog ]; then ICARUS=/home/th/jane_sim/bin; else ICARUS=/usr/bin; fi
  $ICARUS/iverilog -V 2>/dev/null | head -1 | grep -q "version 11.0" || die "Icarus 11.0 이 아닙니다"
}

# 출력 폴더는 git 작업 트리 밖의 새 폴더이거나 같은 커밋으로 만든 폴더여야 한다
prepare_out() {
  mkdir -p "$OUT" || die "$OUT 를 만들지 못했습니다"
  OUT=$(realpath "$OUT")
  git -C "$OUT" rev-parse --show-toplevel >/dev/null 2>&1 && die "$OUT 는 git 작업 트리 안입니다"
  if [ -e "$OUT/COMMIT" ]; then
    [ "$(cat "$OUT/COMMIT")" = "$COMMIT" ] || die "$OUT 는 다른 커밋으로 만든 폴더입니다"
  elif [ -n "$(ls -A "$OUT")" ]; then die "$OUT 가 비어 있지 않습니다"; fi
}

# git archive 로 커밋 사본을 $OUT/tree 에 꺼낸다. 저장소가 없는 PC 는 COVMUT_TAR(같은 커밋의 git archive tar)를 쓴다
extract_tree() {
  [ -e "$OUT/COMMIT" ] && return
  local tar=${COVMUT_TAR:-}
  if [ -z "$tar" ]; then
    git -C $JANE/01_DESIGN_REPO rev-parse -q --verify "$COMMIT^{commit}" >/dev/null || die "저장소에 커밋 $COMMIT 이 없습니다 (저장소가 없는 PC 는 COVMUT_TAR 필요)"
    tar=$OUT/tree.tar
    git -C $JANE/01_DESIGN_REPO archive --format=tar "$COMMIT" -- . ':(exclude)gds' ':(exclude)evidence/*.xz' > "$tar" || die "git archive 실패"
  fi
  [ "$(git get-tar-commit-id < "$tar")" = "$COMMIT" ] || die "$tar 의 커밋이 $COMMIT 이 아닙니다"
  mkdir -p "$OUT/tree" && tar -xf "$tar" -C "$OUT/tree" || die "사본을 풀지 못했습니다"
  echo "$COMMIT" > "$OUT/COMMIT"
}

check_args() {
  [ $# -eq 4 ] || die "사용법: $(basename "$0") <커밋 40자리> <코어 목록> <동시 실행 수> <출력 폴더>"
  COMMIT=$1; CORES=$2; JOBS=$3; OUT=$4
  [[ $COMMIT =~ ^[0-9a-f]{40}$ ]] || die "커밋은 40자리로 적어 주십시오"
  [[ $JOBS =~ ^[1-9][0-9]*$ ]] || die "동시 실행 수가 수가 아닙니다"
  taskset -c "$CORES" true || die "코어 목록 $CORES 를 쓸 수 없습니다"
}
