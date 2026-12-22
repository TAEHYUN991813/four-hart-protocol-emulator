#!/bin/bash
# 두 hardening 실행의 final netlist 와 세 corner SDF 를 md5 로 대조해, 같은 netlist 에 대한 시험 결과를 다시 쓸 수 있는지 판정하는 도구
#
# Usage: tools/cmp_final.sh REF_RUN NEW_RUN     compare two runs/wokwi folders
#        tools/cmp_final.sh controls REF_RUN    the three controls of the verdict, on copies of REF_RUN
#
# The netlist (final/nl/<top>.nl.v) must be byte-equal (MD5). Each SDF
# (final/sdf/<corner>/<top>__<corner>.sdf) carries a header line ` (DATE "...")`, the time
# OpenSTA wrote it, which no back-annotation reads; so an SDF counts as the same when its MD5
# without that line is equal. Both MD5s are printed, the raw one and the one without DATE.
# FINAL SAME (exit 0) or FINAL DIFFERENT (exit 1).
# controls: copies of REF_RUN's final files in a temporary folder, compared with REF_RUN:
#   1. only the DATE lines changed                 -> must be FINAL SAME
#   2. one delay value of the typical SDF changed  -> must be FINAL DIFFERENT
#   3. one comment line added to the netlist       -> must be FINAL DIFFERENT
# CONTROLS PASS (exit 0) when all three give their verdict, else CONTROLS FAIL (exit 1).
set -u
TOP=tt_um_taehyun9999_protocol_emulator
CORNERS="nom_fast_1p32V_m40C nom_typ_1p20V_25C nom_slow_1p08V_125C"

compare() {  # $1 reference run, $2 new run
  local A=$1 B=$2 ok=1 f a b a2 b2 v c
  f=final/nl/$TOP.nl.v
  a=$(md5sum < "$A/$f" | cut -c1-32); b=$(md5sum < "$B/$f" | cut -c1-32)
  if [ "$a" = "$b" ]; then v=same; else v=DIFFERENT; ok=0; fi
  echo "netlist: $a / $b $v"
  for c in $CORNERS; do
    f=final/sdf/$c/${TOP}__$c.sdf
    a=$(md5sum < "$A/$f" | cut -c1-32); b=$(md5sum < "$B/$f" | cut -c1-32)
    a2=$(grep -v '^ (DATE ' "$A/$f" | md5sum | cut -c1-32); b2=$(grep -v '^ (DATE ' "$B/$f" | md5sum | cut -c1-32)
    if [ "$a2" = "$b2" ]; then v=same; else v=DIFFERENT; ok=0; fi
    echo "sdf $c: raw $a / $b $([ "$a" = "$b" ] && echo same || echo different);" \
         "without DATE ($(grep -c '^ (DATE ' "$A/$f")/$(grep -c '^ (DATE ' "$B/$f") lines) $a2 / $b2 $v"
  done
  if [ $ok = 1 ]; then echo "FINAL SAME"; else echo "FINAL DIFFERENT"; return 1; fi
}

copy() {  # $1 reference run, $2 copy folder: the final netlist and SDF files
  local c
  mkdir -p "$2/final/nl" && cp "$1/final/nl/$TOP.nl.v" "$2/final/nl/"
  for c in $CORNERS; do
    mkdir -p "$2/final/sdf/$c" && cp "$1/final/sdf/$c/${TOP}__$c.sdf" "$2/final/sdf/$c/"
  done
}

if [ "${1:-}" = controls ]; then
  A=${2:?reference run}
  T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
  bad=0
  copy "$A" "$T/1"
  for c in $CORNERS; do
    sed -i 's/^ (DATE ".*")$/ (DATE "Thu Jan  1 00:00:00 2099")/' "$T/1/final/sdf/$c/${TOP}__$c.sdf"
  done
  copy "$A" "$T/2"
  f=$T/2/final/sdf/nom_typ_1p20V_25C/${TOP}__nom_typ_1p20V_25C.sdf
  n=$(grep -n '(IOPATH .*([0-9]' "$f" | head -n 1 | cut -d: -f1)
  sed -i "${n}s/(\([0-9]*\)\.\([0-9]\)/(\1.9\2/" "$f"
  copy "$A" "$T/3"
  sed -i '1i // control line' "$T/3/final/nl/$TOP.nl.v"
  for k in "1 0 only the DATE lines changed" "2 1 one delay of the typical SDF changed (line $n)" "3 1 one line added to the netlist"; do
    set -- $k; i=$1; want=$2; shift 2
    compare "$A" "$T/$i" > "$T/$i.txt"; rc=$?
    echo "control $i ($*): $(tail -n 1 "$T/$i.txt"), $([ $rc = "$want" ] && echo expected || echo UNEXPECTED)"
    [ $rc = "$want" ] || bad=1
  done
  if [ $bad = 0 ]; then echo "CONTROLS PASS"; else echo "CONTROLS FAIL"; exit 1; fi
  exit 0
fi
compare "${1:?reference run}" "${2:?new run}"
