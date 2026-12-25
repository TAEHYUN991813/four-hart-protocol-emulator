#!/bin/bash
# 기호층(pe_sym.v)을 기능마다 일부러 약하게 만든 임시 사본으로 test_pe_sym 의 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_sym.sh [jobs] [name-regex]   (default 3 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list: name @ sed script on src/pe_sym.v @ test name in test_pe_sym.py (one name:
# make passes the filter to a shell unquoted, so no '|').
# A control is "caught" when the sed changed the file and a selected test fails; it "SURVIVED"
# when the weakened RTL still passes, and is NOT_APPLIED when the sed did nothing. The
# weakened copies live only in the log folder.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-3}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t sym_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name script filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  mkdir "$T/src" "$T/test"
  if ! sed -e "$script" "$ROOT/src/pe_sym.v" > "$T/src/pe_sym.v" 2> "$LOG/$name.sed"; then
    echo "CONTROL $name SED_ERROR ($(head -1 "$LOG/$name.sed"))"; return; fi
  if cmp -s "$ROOT/src/pe_sym.v" "$T/src/pe_sym.v"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  cp "$ROOT"/test/test_pe_sym.py "$ROOT"/test/tb_pe_sym.v "$ROOT"/test/Makefile.sym "$T/test/"
  ( cd "$T/test" && timeout 1200 make -f Makefile.sym -B NODUMP=1 SYM_SRC="$T/src" COCOTB_TEST_FILTER="$filter" \
      > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif ! compgen -G "$T/test/sim_build/*/sim.vvp" > /dev/null; then echo "CONTROL $name BUILD_ERROR (no sim.vvp; see $LOG/$name.log)"
  elif [ "$n" -eq 0 ]; then echo "CONTROL $name NO_TESTS (no selected test ran: $filter; see $LOG/$name.log)"
  elif [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# s_sync ignored by the receiver state (held symbol, history and the stop stay)
sync_ignored@s/end else if (clear || !rx_on || s_sync) begin/end else if (clear || !rx_on) begin/@test_spw_parity_error
# previous-symbol range one bit short (i > pf instead of i >= pf)
tail_off_by_one@s/tail_par = ^(v \& ~lowm(f));/tail_par = ^(v \& ~lowm(f + 4'd1));/@test_generic_g1
# parity history never kept (previous symbol always counted as zeros)
no_history@s/rtail <= tail_par(r_n, pf);/rtail <= 1'b0;/@test_spw_parity_error
# polarity ignored on transmit
tx_polarity@s/wire       t_p   = par_odd ^ ttail/wire       t_p   = ttail/@test_spw_roundtrip
# second marker bit read at the first marker bit's place
marker_two@s/two ? {v\[{1'b0, p} + 4'd1\], v\[p\]}/two ? {v[p], v[p]}/@test_generic_g4
# length condition of the drop compare removed
drop_no_len@s/wire       m_da   = (r_len == da_len) \&\& /wire       m_da   = 1'b1 \&\& /@test_drop_pair_and_single
# pair drop without the first symbol's match (any held symbol before DB)
pair_no_first@s/rhv \&\& rhm \&\& m_db/rhv \&\& m_db/@test_drop_pair_and_single
# a queued symbol may split a fill unit (FB waits behind the queue)
fill_split@s/wire ld_nx = ld \&\& nx_v;/wire ld_nx = ld \&\& nx_v \&\& tqn == 2'd0;/;s/wire ld_q  = ld \&\& !nx_v \&\& s_n;/wire ld_q  = ld \&\& s_n;/@test_fill_repeat
# st_fill not set for the second fill symbol
fill_flag_fb@s/st_fill <= ld_fb || ld_fa;/st_fill <= ld_fa;/@test_fill_repeat
# hold whenever parity is on, also when the previous symbol is out of range (pf >= 10)
hold_always@s/wire hold = (drop_on \&\& drop_two) || (par_on \&\& pf < 4'd10);/wire hold = (drop_on \&\& drop_two) || par_on;/@test_generic_g2
# a queue write while full is taken and overwrites the last entry
queue_overwrite@s/(tqn != 2'd2 || ld_q)/(1'b1)/@test_registers_and_all_off
# TXPRI v2: class ranks ignored (H only when M and N are empty)
class_rank_off@s/wire       s_h = h_v \&\& !(m_v \&\& k_m < k_h) \&\& !(n_v \&\& k_n < k_h);/wire       s_h = h_v \&\& !m_v \&\& !n_v;/;s/wire       s_m = m_v \&\& !(h_v \&\& k_h < k_m) \&\& !(n_v \&\& k_n < k_m);/wire       s_m = m_v \&\& !(n_v \&\& k_n < k_m);/@test_class_units
# TXPRI v2: a unit's second symbol not locked (another unit goes between)
class_pair_unlocked@s/wire ld_nx = ld \&\& nx_v;/wire ld_nx = ld \&\& nx_v \&\& !h_v \&\& tqn == 2'd0;/;s/wire ld_h  = ld \&\& !nx_v \&\& s_h;/wire ld_h  = ld \&\& s_h;/;s/wire ld_q  = ld \&\& !nx_v \&\& s_n;/wire ld_q  = ld \&\& !(nx_v \&\& !h_v \&\& tqn == 2'd0) \&\& s_n;/@test_class_units
# TXPRI v2: an assembling H unit (first symbol only) is ready
class_asm_ready@s/if (u_more) begin hu0 <= u_val; h_asm <= 1'b1; h_v <= 1'b0; end/if (u_more) begin hu0 <= u_val; h_asm <= 1'b1; h_v <= 1'b1; end/@test_class_units
# TXPRI v2: M takes a two-symbol write
class_m_pair@s/wire       m_wok = upush \&\& tx_on \&\& u_m \&\& !u_more \&\&/wire       m_wok = upush \&\& tx_on \&\& u_m \&\&/@test_class_units
LIST
# every control must be caught; NOT_APPLIED, SED_ERROR, NO_TESTS and SURVIVED fail the run
total=$(grep -c "^CONTROL " "$LOG/summary.txt"); caught=$(grep -c "^CONTROL .* caught " "$LOG/summary.txt")
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_SYM_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_SYM_ALL FAIL ($caught of $total caught)"; exit 1; }
