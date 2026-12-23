#!/usr/bin/env bash
# 하드닝이 끝난 run 에서 corner 마다 출처 장치별 출력 포트 도착 시각(최대/최소, 상승/하강)을 재 RUN/pair_skew.rpt 로 남기는 실행 스크립트
#   tools/pair_skew.sh RUN [OUTDIR]
# Runs tools/pair_skew.tcl in the LibreLane image once per corner of the last post-PnR STA
# step, with the libraries the run itself resolved (resolved.json CELL_LIBS and MACROS lib).
# The header of the report binds it to the run: sha256 of final/odb, final/spef/nom and the
# signoff SDC, and the STA step folder; hard_gate.py compares all four. The full OpenROAD
# output goes to RUN/pair_skew.log; an error line, a missing corner or a missing SRC line
# leaves no report. OUTDIR (default RUN) takes the two files instead, for controls with
# other sources: PAIR_SKEW_SOURCES and PAIR_SKEW_PORTS replace the default lists below.
# hard_gate.py item 7 reads RUN/pair_skew.rpt only.
set -euo pipefail
RUN=$(readlink -f "$1")
HERE=$(dirname "$(readlink -f "$0")")
TOP=$(readlink -f "$RUN/../../../..")
OUTD=$(readlink -f "${2:-$RUN}")
OUT="$OUTD/pair_skew.rpt"
LOG="$OUTD/pair_skew.log"
# the pair sources as name=Q net prefix[,prefix...][@file of a module instantiated once], the
# same text as hard_gate.py PAIR_SOURCES (item 7 compares the SOURCES header), and the ports
SOURCES=${PAIR_SKEW_SOURCES:-"u_pblock=u_pblock.@pe_pblock.v u_pblock1=u_pblock1.@pe_pblock.v pad_uio=core_pin_out[0],core_pin_out[1],core_pin_x[0],core_pin_x[1],core_pin_oe[0],core_pin_oe[1] pad_p45=core_pin_out[4],core_pin_out[5],core_pin_x[4],core_pin_x[5],core_pin_oe[4],core_pin_oe[5]"}
PORTS=${PAIR_SKEW_PORTS:-"uio_out[0] uio_out[1] uio_out[4] uio_out[5]"}
rm -f "$OUT" "$LOG"
TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
die() { echo "pair_skew: $*" >&2; exit 1; }

# the LibreLane image the run was made with, and the OpenROAD and scripts paths inside it
VER=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["meta"]["librelane_version"])' "$RUN/resolved.json")
case "$VER" in
  3.1.0.dev3)
    ENVD=/nix/store/q7ak4p9bzn0vpk4gd97iwqgrqklacbyg-openroad-2026-02-17-python3-3.13.13-env/bin/openroad
    SCR=/nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts ;;
  3.1.0.dev4)
    ENVD=/nix/store/hwpn9njs9l4ymgm41gc7gr46m8q9yk5v-openroad-2026-02-17-python3-3.13.13-env/bin/openroad
    SCR=/nix/store/qs4izsy8n6gxz4zr31bjpwcq83nq2422-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts ;;
  3.1.0rc1)
    ENVD=/nix/store/5ksvpjf6v893xnylrr4z127qxwbl6mg9-openroad-26.4.post5-python3-3.14.10-env/bin/openroad
    SCR=/nix/store/c71pi327p8z322294z4kv2bj3pcrdaj2-python3-3.14.10-env/lib/python3.14/site-packages/librelane/scripts ;;
  *) die "no OpenROAD path known for LibreLane $VER" ;;
esac
IMG=${LIBRELANE_IMAGE:-ghcr.io/librelane/librelane:$VER}
PDK=${PDK_ROOT:-$TOP/04_LOCAL_FLOW/pdk}

ODB=$(ls "$RUN"/final/odb/*.odb)
SPEF=$(ls "$RUN"/final/spef/nom/*.spef)
SDC=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["SIGNOFF_SDC_FILE"])' "$RUN/resolved.json")
# last post-PnR STA step by step number, the rule of hard_gate.py Run.steps
STA=$(for d in "$RUN"/[0-9]*-openroad-stapostpnr*; do [ -d "$d" ] && echo "$(basename "$d" | cut -d- -f1) $d"; done \
      | sort -k1,1n | tail -1 | cut -d' ' -f2-)
[ -n "$STA" ] || die "no post-PnR STA step in $RUN"
{
  echo "ODB $(sha256sum "$ODB" | cut -d' ' -f1) $(basename "$ODB")"
  echo "SPEF $(sha256sum "$SPEF" | cut -d' ' -f1) $(basename "$SPEF")"
  echo "SDC $(sha256sum "$SDC" | cut -d' ' -f1) $(basename "$SDC")"
  echo "STA $(basename "$STA")"
  echo "SOURCES ${SOURCES// /;}"
  echo "PORTS ${PORTS// /,}"
} > "$TMP"

# registers of each source that have no prefixed Q net (tools/pair_skew_src.py)
SYN=$(ls "$RUN"/*-yosys-synthesis/*.nl.v | tail -1)
PS_SRC=$(python3 "$HERE/pair_skew_src.py" "$RUN/resolved.json" "$SYN" "$SOURCES" 2>>"$TMP") \
  || die "register attribution failed: $(grep -vE '^(FILE|MULTI) ' "$TMP" | tail -1)"
PS_SRC=$(printf '%s' "$PS_SRC" | tr '\n' ' ')

n=0
for d in "$STA"/*/; do
  [ -f "$d/checks.rpt" ] || continue
  c=$(basename "$d")
  # the libraries LibreLane used for this corner: every CELL_LIBS and MACROS lib whose key matches c
  # (dev3 keys CELL_LIBS by corner name, dev4 by a pattern such as *_fast_1p32V_m40C)
  LIBS=$(python3 - "$RUN/resolved.json" "$c" <<'EOF'
import fnmatch, json, sys
r, c = json.load(open(sys.argv[1])), sys.argv[2]
libs = [f for pat, fs in r["CELL_LIBS"].items() if fnmatch.fnmatch(c, pat) for f in fs]
if not libs:
    sys.exit(f"no CELL_LIBS key matches corner {c}")
for m in r.get("MACROS", {}).values():
    for pat, fs in (m.get("lib") or {}).items():
        if fnmatch.fnmatch(c, pat):
            libs += fs
print(" ".join(libs))
EOF
)
  part=$(docker run --rm --memory 10g --user "$(id -u):$(id -g)" -v "$TOP:$TOP" \
    -e PDK_ROOT="$PDK" -e MCS_RUN="$RUN" -e MCS_STA="$STA" -e MCS_CORNER="$c" -e MCS_LIBS="$LIBS" \
    -e MCS_ODB="$ODB" -e MCS_SPEF="$SPEF" -e MCS_SDC="$SDC" -e SCRIPTS_DIR="$SCR" \
    -e PS_SOURCES="$PS_SRC" -e PS_PORTS="$PORTS" \
    --entrypoint "$ENVD" "$IMG" -exit -no_splash -threads 4 "$HERE/pair_skew.tcl" 2>&1) \
    || { printf '%s\n' "$part" >> "$LOG"; die "OpenROAD failed in corner $c (see $LOG)"; }
  printf '== %s\n%s\n' "$c" "$part" >> "$LOG"
  # net names in PS lines may contain words such as error; only the other lines are searched
  if printf '%s\n' "$part" | grep -vE '^(SRC|PS|UN) ' | grep -qiE '\berror\b'; then die "error in corner $c (see $LOG)"; fi
  # a here-string, not a pipe: grep -q stops at the first match, and with pipefail the printf of a
  # long corner output (six ports since step 4) would then fail on SIGPIPE
  grep -q '^SRC ' <<< "$part" || die "no SRC line in corner $c (see $LOG)"
  printf '%s\n' "$part" | grep -E '^(SRC|PS|UN) ' >> "$TMP"
  echo "WARN $c $(printf '%s\n' "$part" | grep -vE '^(SRC|PS|UN) ' | grep -ciE '\bwarning\b' || true)" >> "$TMP"
  n=$((n + 1))
done
[ "$n" -gt 0 ] || die "no corner with checks.rpt under $STA"
mv "$TMP" "$OUT"
trap - EXIT
cat "$OUT"
