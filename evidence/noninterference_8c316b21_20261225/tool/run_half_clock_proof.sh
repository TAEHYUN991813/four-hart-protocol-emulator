#!/bin/bash
# rising edge 만 쓴 사본이 원래 칩과 같음을 증명하고, 틀린 사본은 걸러지는지 보이는 스크립트
# usage: run_half_clock_proof.sh <RTL folder> <its copy, from half_clock.py> <log folder>        (YOSYS, ABC, STUB as in run_chip.sh)
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$(realpath "$1"); C=$(realpath "$2"); O=$3; export ABC=${ABC:-yosys-abc} YOSYS=${YOSYS:-yosys}; T=tt_um_taehyun9999_protocol_emulator; mkdir -p "$O"; fail=0; CL="$H/claims_core0.txt $H/claims_core1.txt"
WIRES="pins_fm pins_fs u_core.u_pad.pin_x u_core1.u_pad.pin_x u_pblock.pin_x u_pblock1.pin_x"; PORTS=$(cat $CL | sed 's/#.*//' | tr ' ' '\n' | grep -F '.u_sram.A_' | sort -u)
circuit() (  # $1 RTL folder, $2 name: the circuit, with a name for every register (some names have brackets: no file patterns here)
  set -f
  "$YOSYS" -q -p "read_verilog $(ls "$1" | grep '\.v$' | grep -v '^RM_IHPSG13_' | sed "s|^|$1/|" | tr '\n' ' ') $STUB; hierarchy -check -top $T; proc; flatten; tee -o $O/$2.list select -list t:\$adff %co1:+[Q] w:* %i w:*\$* %d" > "$O/$2.list.out" 2>&1
  bash "$H/export_chip.sh" "$1" "$STUB" "$O/$2" -- $( (sed 's|^[^/]*/||' "$O/$2.list"; echo $WIRES $PORTS rst_s | tr ' ' '\n') | sort -u) || { echo "EXPORT_ERROR $2 $(grep -m1 ERROR "$O/$2.out")"; exit 1; } )
undef() {  # $1 name: no undefined bit matters
  python3 -I "$H/core_iso.py" undef "$O/$1.aig" "$O/$1.map" "$O/sram.txt" "$O/$1.undef.aig" > "$O/$1.undef.txt" && timeout 600 "$ABC" -c "read_aiger $O/$1.undef.aig; iprove" 2>&1 | grep -q '^UNSATISFIABLE' \
    && echo "UNDEF PASS $1: $(cut -d: -f1 "$O/$1.undef.txt" | cut -c7-)" || { echo "UNDEF FAIL $1"; fail=1; }; }
proof() { python3 -I "$H/half_clock_proof.py" "$O/chip.aig" "$O/chip.map" "$O/$1.aig" "$O/$1.map" "$O/$1.ask.aig"; }
cat $CL | sed 's/#.*//' | grep -oE '[a-z0-9_.]+\.u_sram\.d( |$)' | sort -u | sed 's/^/same /' > "$O/sram.txt"
circuit "$R" chip & circuit "$C" copy & wait; undef chip; undef copy
proof copy | tee "$O/proof.txt"; grep -q '^HALF_CLOCK_PROOF PASS' "$O/proof.txt" || fail=1
echo "== wrong copies: each must differ"; i=0; caught=0
while IFS='|' read -r file from to; do
  i=$((i + 1)); m=$O/wrong$i.src; mkdir -p "$m"; cp "$C"/*.v "$m/"; sed "s/$from/$to/" "$C/$file" > "$m/$file"; cmp -s "$C/$file" "$m/$file" && { echo "wrong copy $i NOT APPLIED"; continue; }
  circuit "$m" wrong$i || continue; w=$(proof wrong$i | tail -n 1); rm -f "$m"/*.v; rmdir "$m"; case $w in *FAIL*) caught=$((caught + 1)) ;; esac
  echo "wrong copy $i ($file: $(echo "$to" | tr -d '\\' | cut -c1-70)): $w"
done <<'LIST'
project.v|wire \[7:0\] pins_fm = rst_s ? uio_fall|wire [7:0] pins_fm = rst_s ? uio_in
project.v|else pins_fs <= pins_fm;|else pins_fs <= {pins_fm[6:0], pins_fm[7]};
pe_pad.v|assign pin_x = pin_x_q ^ xpend;|assign pin_x = pin_x_q;
pe_pblock.v|else pin_x_q <= pin_x;|else pin_x_q <= pin_x_q;
pe_core.v|gpo_we   = exec && (op == OP_PIN)|gpo_we   = (op == OP_PIN)
LIST
echo "WRONG_COPIES $caught of $i differ"; [ $i = 5 ] && [ $caught = 5 ] || fail=1; rm -f "$O"/*.aig "$O"/*.map
echo "HALF_CLOCK_ALL $([ $fail = 0 ] && echo PASS || echo FAIL)"
