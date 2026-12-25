#!/bin/bash
# 대조군(test/controls*.sh)과 formal 변이(formal/run_*.sh)의 sed 가 지금 소스를 실제로 바꾸는지만 검사하는 도구
# Usage: tools/ctl_apply.sh [repo root]   (default: the repo that holds this script)
# Prints one line per planted bug whose edit no longer changes its file (NOT_APPLIED), whose sed
# fails (SED_ERROR, for example a list read with the wrong field order) or whose
# file is missing (NOFILE), and exits 1 if there is any. No simulation or proof is run.
# Each script reads its own list format; the table below copies each script's apply rule
# (field order, which file, sed or exact-text replace). A script with a list that is not in
# the table is reported as UNKNOWN_FORMAT, so a new script cannot be skipped silently.
set -u
ROOT=$(realpath "${1:-$(dirname "$(realpath "$0")")/..}")
cd "$ROOT" || exit 2
OUT=$(mktemp); trap 'rm -f "$OUT"' EXIT

# list body: the lines between the line with <<'LIST' and the line LIST
body() { awk "/<<'LIST'/{f=1;next} /^LIST\$/{f=0} f" "$1"; }

# Where a control's edit lands (r5, after rxs_end_sample_data of controls_su.sh hit a line of the
# same text in another branch once the line it meant had changed): for each changed line, the line
# before the edit and the nearest line above it with less indentation (the branch or block that
# holds it), hashed. test/controls_expect.tsv holds this for the controls a full run found caught;
# a control in it whose edit now lands elsewhere is EXPECT_MISMATCH. CTL_EXPECT_WRITE=<file> writes
# the value of every control instead (the list is then cut to the caught ones by hand).
EXPECT=test/controls_expect.tsv
where() {  # original edited -> "<hash> <first changed line>: <enclosing line>"
  python3 - "$1" "$2" <<'PY'
import difflib, hashlib, sys
a = open(sys.argv[1], encoding="utf8", errors="replace").read().splitlines()
b = open(sys.argv[2], encoding="utf8", errors="replace").read().splitlines()
def holder(i):
    ind = len(a[i]) - len(a[i].lstrip())
    for j in range(i - 1, -1, -1):
        if a[j].strip() and len(a[j]) - len(a[j].lstrip()) < ind:
            return a[j].strip()
    return ""
keys = []
for op, i1, i2, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
    for i in (range(i1, i2) if op in ("replace", "delete") else ()):
        keys.append(a[i].strip() + " @ " + holder(i))
h = hashlib.sha256("\n".join(keys).encode()).hexdigest()[:16]
print(h, (keys[0] if keys else "")[:160])
PY
}
# CTL_BUILD=1 (r5, after rxn_snap_wrong of controls_su.sh named signals src/ no longer has): an
# edited src/*.v is also elaborated with the RTL sources of test/Makefile, the test bench tb.v and
# each module of the edited file as a root (iverilog -t null); BUILD_ERROR if it does not. About 2 s
# a control; the edits of firmware/ and of the formal scripts are not built here.
build() {  # tag name file edited
  case "$3" in src/*.v) ;; *) return;; esac
  local d; d=$(mktemp -d); cp src/*.v "$d/"; cp "$4" "$d/$(basename "$3")"
  local roots; roots=$(sed -n 's/^\s*module\s\+\([A-Za-z_][A-Za-z0-9_]*\).*/-s \1/p' "$4" | tr '\n' ' ')
  local srcs; srcs=$(sed -n 's/^PROJECT_SOURCES = //p' test/Makefile)
  local macro=macro/RM_IHPSG13_1P_512x16_c2_bm_bist
  # shellcheck disable=SC2086
  if ! (cd "$d" && iverilog -g2012 -DFUNCTIONAL -t null -s tb $roots \
        "$ROOT/$macro/RM_IHPSG13_1P_core_behavioral_bm_bist.v" "$ROOT/$macro/RM_IHPSG13_1P_512x16_c2_bm_bist.v" \
        "$ROOT/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v" \
        $srcs "$ROOT/test/tb.v" > "$d/log" 2>&1); then
    echo "$1 BUILD_ERROR $2 ($3: $(grep -m1 -i error "$d/log" | cut -c1-120))" >> "$OUT"
  fi
  rm -rf "$d"
}
# sed -e SCRIPT on FILE (controls form)
sed_e() {  # tag name file script
  local tag=$1 name=$2 file=$3 script=$4
  [ -f "$file" ] || { echo "$tag NOFILE $name ($file)" >> "$OUT"; return; }
  local t; t=$(mktemp)
  if ! sed -e "$script" "$file" > "$t" 2>/dev/null; then echo "$tag SED_ERROR $name ($file)" >> "$OUT"
  elif cmp -s "$t" "$file"; then echo "$tag NOT_APPLIED $name ($file)" >> "$OUT"
  else
    [ -n "${CTL_BUILD:-}" ] && build "$tag" "$name" "$file" "$t"
    local w; w=$(where "$file" "$t")
    if [ -n "${CTL_EXPECT_WRITE:-}" ]; then printf '%s\t%s\t%s\t%s\n' "$tag" "$name" "$file" "$w" >> "$CTL_EXPECT_WRITE"
    elif [ -f "$EXPECT" ]; then
      local want; want=$(awk -F'\t' -v a="$tag" -v b="$name" -v c="$file" '$1==a && $2==b && $3==c {print $4; exit}' "$EXPECT")
      [ -n "$want" ] && [ "${want%% *}" != "${w%% *}" ] && echo "$tag EXPECT_MISMATCH $name ($file: now ${w#* })" >> "$OUT"
    fi
  fi
  rm -f "$t"
}
# sed "s<d>FROM<d>TO<d>" on FILE (formal form)
sed_s() {  # tag idx file delim from to
  local tag=$1 i=$2 file=$3 d=$4 from=$5 to=$6
  [ -f "$file" ] || { echo "$tag NOFILE mutant $i ($file)" >> "$OUT"; return; }
  local t; t=$(mktemp)
  if ! sed "s$d$from$d$to$d" "$file" > "$t" 2>/dev/null; then echo "$tag SED_ERROR mutant $i ($file: $from)" >> "$OUT"
  elif cmp -s "$t" "$file"; then echo "$tag NOT_APPLIED mutant $i ($file: $from)" >> "$OUT"; fi
  rm -f "$t"
}
# sed "RANGE s/FROM/TO/" on FILE (formal form with an address range, run_formal_pbiso.sh)
sed_r() {  # tag idx file range from to
  local tag=$1 i=$2 file=$3 r=$4 from=$5 to=$6
  [ -f "$file" ] || { echo "$tag NOFILE mutant $i ($file)" >> "$OUT"; return; }
  local t; t=$(mktemp)
  if ! sed "$r s/$from/$to/" "$file" > "$t" 2>/dev/null; then echo "$tag SED_ERROR mutant $i ($file: $r $from)" >> "$OUT"
  elif cmp -s "$t" "$file"; then echo "$tag NOT_APPLIED mutant $i ($file: $r $from)" >> "$OUT"; fi
  rm -f "$t"
}
# m = src/pe_mbist.v, c = src/pe_mbist_col.v, anything else = both (controls_mbist.sh and
# run_formal_mbist.sh: a planted bug must change every file it names)
mbist_files() { case $1 in m) echo src/pe_mbist.v;; c) echo src/pe_mbist_col.v;; *) echo src/pe_mbist.v src/pe_mbist_col.v;; esac; }
# exact text that must occur once (formal capture and shm form)
exact() {  # tag idx file from
  local tag=$1 i=$2 file=$3 from=$4
  [ -f "$file" ] || { echo "$tag NOFILE mutant $i ($file)" >> "$OUT"; return; }
  python3 -c 'import sys; sys.exit(0 if open(sys.argv[1]).read().count(sys.argv[2]) == 1 else 1)' "$file" "$from" \
    || echo "$tag NOT_APPLIED mutant $i ($file: $from)" >> "$OUT"
}

for s in test/controls*.sh formal/run_*.sh; do
  n=$(body "$s" | wc -l)
  if [ "$n" -eq 0 ]; then
    # a script that compares an edited copy with its source but has no LIST body keeps its
    # planted bugs somewhere this tool cannot read: report it instead of skipping it
    grep -q 'cmp -s' "$s" && echo "$s UNKNOWN_FORMAT (compares an edited copy, no LIST body)" >> "$OUT"
    continue
  fi
  case "$s" in
    test/controls.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name file script _; do
        for f1 in ${file//+/ }; do   # a+b.v: the same script on each file, each must change
          case "$f1" in firmware/*) f=$f1;; *) f=src/$f1;; esac
          sed_e "$s" "$name" "$f" "$script"; done; done;;
    test/controls_symmetry.sh|test/controls_host.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name file script _; do sed_e "$s" "$name" "src/$file" "$script"; done;;
    test/controls_gaps.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name file script _; do sed_e "$s" "$name" "$file" "$script"; done;;
    test/controls_inject.sh|test/controls_can_fc.sh|test/controls_inject_can.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name file script _; do sed_e "$s" "$name" "firmware/$file" "$script"; done;;
    test/controls_margin.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script; do sed_e "$s" "$name" firmware/margin_i2c.pe "$script"; done;;
    test/controls_mbist.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name files script _; do
        for f in $(mbist_files "$files"); do sed_e "$s" "$name" "$f" "$script"; done; done;;
    test/controls_can_j7.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script _; do sed_e "$s" "$name" firmware/can_gen.pe "$script"; done;;
    test/controls_can_tx.sh)
      # an empty script with an environment is a control by environment only (no edit to check)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script envs _; do
        [ -z "$script" ] && [ -n "$envs" ] && continue
        sed_e "$s" "$name" firmware/can_gen.pe "$script"; done;;
    test/controls_tickgen.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script _; do sed_e "$s" "$name" src/pe_tickgen.v "$script"; done;;
    test/controls_su.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script _; do sed_e "$s" "$name" src/pe_pblock.v "$script"; done;;
    test/controls_sym.sh)
      body "$s" | grep -v '^#' | while IFS='@' read -r name script _; do sed_e "$s" "$name" src/pe_sym.v "$script"; done;;
    formal/run_formal.sh|formal/run_formal_iso.sh|formal/run_formal_pel.sh)
      case "$s" in *run_formal.sh) f=src/pe_fifo.v;; *iso*) f=src/pe_core.v;; *) f=src/pe_pel.v;; esac
      i=0; body "$s" | while IFS='|' read -r from to; do i=$((i+1)); sed_s "$s" $i "$f" / "$from" "$to"; done;;
    formal/run_formal_por.sh|formal/run_formal_coreiso.sh)
      i=0; body "$s" | while IFS='|' read -r file from to addr; do i=$((i+1))
        if [ -n "$addr" ]; then sed_r "$s" $i "src/$file" "$addr" "$from" "$to"; else sed_s "$s" $i "src/$file" / "$from" "$to"; fi; done;;
    formal/run_formal_mbist.sh)
      # this proof uses the collar of 2a8ba839 (see the script), not the one in src/
      # (76334603 의 게시판, 같은 blob ec0046e2: 2a8ba839 is the published form of 76334603, which is in no published branch; src/pe_mbist_col.v is the same blob ec0046e2 in both)
      col=$(mktemp); cp "formal/ref/pe_mbist_col_2a8ba839.v" "$col" 2>/dev/null || echo "$s NOFILE collar formal/ref/pe_mbist_col_2a8ba839.v" >> "$OUT"
      i=0; body "$s" | while IFS='@' read -r _ where from to; do i=$((i+1))
        for f in $(mbist_files "$where"); do [ "$f" = src/pe_mbist_col.v ] && f=$col; sed_s "$s" $i "$f" / "$from" "$to"; done; done
      rm -f "$col";;
    formal/run_formal_tickgen.sh)
      i=0; body "$s" | while IFS='@' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_tickgen.v / "$from" "$to"; done;;
    formal/run_formal_mbist_col2.sh)
      i=0; body "$s" | while IFS='@' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_mbist_col.v / "$from" "$to"; done;;
    formal/run_formal_pulse.sh|formal/run_formal_sym.sh)
      case "$s" in *pulse*) f=src/pe_pulse.v;; *) f=src/pe_sym.v;; esac
      i=0; body "$s" | while IFS='@' read -r from to; do i=$((i+1)); sed_s "$s" $i "$f" / "$from" "$to"; done;;
    formal/run_formal_frule.sh)
      i=0; body "$s" | while IFS='@' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_frule.v / "$from" "$to"; done;;
    formal/run_formal_su.sh)
      i=0; body "$s" | while IFS='|' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_pblock.v / "$from" "$to"; done;;
    formal/run_formal_su_line.sh|formal/run_formal_su_pins.sh|formal/run_formal_su_hm.sh|formal/run_formal_su_pdbl.sh|formal/run_formal_su_rxgate.sh|formal/run_formal_su_rxn.sh|formal/run_formal_su_fast.sh|formal/run_formal_su_rbp.sh)
      i=0; body "$s" | while IFS='#' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_pblock.v / "$from" "$to"; done;;
    formal/run_formal_pad.sh)
      i=0; body "$s" | while IFS='#' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/pe_pad.v / "$from" "$to"; done;;
    formal/run_formal_pad_pb.sh)
      i=0; body "$s" | while IFS='#' read -r file from to; do i=$((i+1))
        sed_s "$s" $i "src/$file" / "$from" "$to"; done;;
    formal/run_formal_pad_pb_model.sh)
      i=0; body "$s" | while IFS='#' read -r file from to; do i=$((i+1))
        case "$file" in props) f=formal/pe_pad_pb_model_props.sv;; *) f=src/$file;; esac
        sed_s "$s" $i "$f" / "$from" "$to"; done;;
    formal/run_formal_pb_merge.sh)
      i=0; body "$s" | while IFS='#' read -r _ from to; do i=$((i+1)); sed_s "$s" $i src/project.v / "$from" "$to"; done;;
    formal/run_formal_pbiso.sh)
      i=0; body "$s" | while IFS='#' read -r range from to; do i=$((i+1)); sed_r "$s" $i src/project.v "$range" "$from" "$to"; done;;
    formal/run_formal_capture.sh)
      i=0; body "$s" | while IFS='|' read -r from _; do i=$((i+1)); exact "$s" $i src/pe_capture.v "$from"; done;;
    formal/run_formal_shm.sh)
      i=0; body "$s" | while IFS= read -r line; do i=$((i+1)); exact "$s" $i src/pe_shm.v "${line%%' %%% '*}"; done;;
    *) echo "$s UNKNOWN_FORMAT ($n list lines)" >> "$OUT";;
  esac
done
cat "$OUT"
[ -s "$OUT" ] && exit 1
exit 0
