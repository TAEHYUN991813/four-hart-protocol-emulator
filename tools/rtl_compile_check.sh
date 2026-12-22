#!/bin/bash
# info.yaml 의 RTL 소스 전체를 Icarus 13 이상 -g2012 로 elaborate 만 해서 선언 전 사용 같은 엄격한 툴의 오류를 잡는 검사
#
# Usage: tools/rtl_compile_check.sh
#   IVERILOG  environment: the iverilog to use (default: iverilog on PATH)
#
# Icarus 11 and 12 bind a net used in a port connection before its declaration to that later
# declaration; Icarus 13, which TinyTapeout's gl_test installs (iverilog_13.0-1_amd64.deb),
# stops with "Unable to bind wire/reg/memory ... Check for declaration after use". So the
# check needs Icarus 13 or later and exits 2 with any other version. The image
# tt-local-check:1 has it:
#   docker run --rm --user $(id -u):$(id -g) -v $PWD:$PWD -w $PWD --entrypoint bash \
#     tt-local-check:1 tools/rtl_compile_check.sh
# It elaborates the top_module of info.yaml from its source_files (in src/, with the port-only
# blackboxes of the SRAM macros) without defines, as the RTL tests and the official test job
# read them; the cells that the hardening's PE_DLY_CELLS instantiates are not elaborated.
# Every line iverilog prints is shown. RTL_COMPILE PASS needs exit status 0 and no error
# line; otherwise RTL_COMPILE FAIL and exit 1.
set -u
R=$(cd "$(dirname "$0")/.." && pwd)
IV=${IVERILOG:-iverilog}
ver=$("$IV" -V 2>/dev/null | sed -n 's/^Icarus Verilog version \([0-9][0-9]*\)\..*/\1/p' | head -n 1)
if [ -z "$ver" ] || [ "$ver" -lt 13 ]; then
  echo "RTL_COMPILE SKIP: $IV is Icarus ${ver:-(not found)}, the check needs 13 or later"
  exit 2
fi
top=$(sed -n 's/^ *top_module: *"\{0,1\}\([A-Za-z0-9_]*\)"\{0,1\} *$/\1/p' "$R/info.yaml" | head -n 1)
files=$(sed -n '/^ *source_files:/,/^ *$/s/^ *- *"\{0,1\}\([^"]*\)"\{0,1\} *$/\1/p' "$R/info.yaml")
n=0
paths=()
for f in $files; do
  [ -f "$R/src/$f" ] || { echo "RTL_COMPILE FAIL: src/$f of info.yaml does not exist"; exit 1; }
  paths+=("$R/src/$f")
  n=$((n + 1))
done
[ -n "$top" ] && [ "$n" -gt 0 ] || { echo "RTL_COMPILE FAIL: no top_module or source_files in info.yaml"; exit 1; }
out=$("$IV" -g2012 -o /dev/null -s "$top" -I "$R/src" "${paths[@]}" 2>&1)
rc=$?
[ -n "$out" ] && printf '%s\n' "$out"
version=$("$IV" -V 2>/dev/null | head -n 1)
if [ "$rc" -eq 0 ] && ! printf '%s\n' "$out" | grep -qi "error"; then
  echo "RTL_COMPILE PASS: $top from $n source files of info.yaml, $version"
else
  echo "RTL_COMPILE FAIL: $top from $n source files of info.yaml, $version, exit $rc," \
       "$(printf '%s\n' "$out" | grep -ci "error") error lines"
  exit 1
fi
