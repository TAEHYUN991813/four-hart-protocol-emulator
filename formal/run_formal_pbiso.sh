#!/bin/bash
# 두 Protocol Block(u_pblock, u_pblock1)의 hart 쪽 입력이 자기 core 의 출력에서만 오는지(다른 core 의 hart 가 쓰기, 읽기, 레지스터 선택, 쓰기 data 로 닿는 길이 없는지) project.v 의 netlist 연결로 확인하고 심은 버그가 잡히는지 보는 스크립트
# Usage: run_formal_pbiso.sh [unused] [timeout_s]   (logs: formal/logs/pbiso_<timestamp>/)
# Yosys elaborates ../src/project.v with every module of ../src (proc, no flatten) and writes the
# top module as JSON. For each hart-side input of a Protocol Block (wr, rd, sel, wdata) every bit
# is followed back through the top level's own logic (assigns and gates) to the module instances
# or top inputs that drive it. Claim (PBISO_CONN): u_pblock's come from u_core only (core 0) and
# u_pblock1's from u_core1 only (core 1), so a hart of the other core has no path to a block's
# registers or FIFOs. That a hart of the right core reaches its block only when it is the owner
# is pe_core's su_own rule (formal iso, pe_core_iso_props.sv). The pins are shared on purpose
# (the wired AND, docs/pblock.md) and are not part of this claim; clear (soft reset) is the host's.
# Prints PBISO_CONN, one MUTANT line per planted bug, then PBISO_ALL.
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; TMO=${2:-1800}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
L=${FORMAL_LOGS:-logs}/pbiso_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src run_formal_pbiso.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pbiso.XXXX)
trap 'rm -rf "$M"' EXIT
check() {  # $1 project.v, $2 tag; writes $L/$2.log with a Status line
  mkdir -p "$M/$2"; cp ../src/*.v "$M/$2/"; cp "$1" "$M/$2/project.v"
  timeout "$TMO" "$YOSYS" -q -p "read_verilog $(ls "$M/$2"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$' | tr '\n' ' ') sram_free_stub.v; hierarchy -top tt_um_taehyun9999_protocol_emulator; proc; opt_clean; write_json $M/$2.json" > "$L/$2.yosys.log" 2>&1 || { echo "yosys failed" > "$L/$2.log"; return 1; }
  python3 - "$M/$2.json" >> "$L/$2.log" 2>&1 <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
top = d["modules"]["tt_um_taehyun9999_protocol_emulator"]
mods = set(d["modules"])
drv = {}                          # bit -> (cell, kind)
for name, c in top["cells"].items():
    hier = c["type"] in mods
    for p, dirn in c.get("port_directions", {}).items():
        if dirn == "output":
            for b in c["connections"][p]:
                if isinstance(b, int):
                    drv[b] = (name, hier, c)
for n, p in top["ports"].items():
    if p["direction"] == "input":
        for b in p["bits"]:
            if isinstance(b, int):
                drv[b] = ("<input " + n + ">", True, None)
def sources(bits):
    seen, out, todo = set(), set(), [b for b in bits if isinstance(b, int)]
    while todo:
        b = todo.pop()
        if b in seen:
            continue
        seen.add(b)
        if b not in drv:
            continue
        name, hier, c = drv[b]
        if hier:
            out.add(name)
            continue
        for p, dirn in c["port_directions"].items():
            if dirn == "input":
                todo += [x for x in c["connections"][p] if isinstance(x, int)]
    return out
want = {"u_pblock": "u_core", "u_pblock1": "u_core1"}
bad = []
for inst, core in want.items():
    c = top["cells"][inst]
    for p in ("wr", "rd", "sel", "wdata"):
        s = sources(c["connections"][p])
        print(f"{inst}.{p} <- {sorted(s)}")
        if s != {core}:
            bad.append((inst, p, sorted(s)))
print("Status: PASSED" if not bad else f"Status: FAILED {bad}")
PY
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
check ../src/project.v main; r=$(status "$L/main.log"); echo "PBISO_CONN $r (hart-side inputs of u_pblock from u_core only, of u_pblock1 from u_core1 only)"; [ "$r" = PASS ] || fail=1
i=0
while IFS='#' read -r range from to; do
  i=$((i+1))
  mut_apply $i ../src/project.v "$M/p$i.v" "$range s/$from/$to/" || { fail=1; continue; }
  check "$M/p$i.v" "p$i"
  echo x > "$M/p$i.smt2"   # mut_verdict wants a non-empty model file: the netlist was built
  grep -q "yosys failed" "$L/p$i.log" && rm -f "$M/p$i.smt2"
  mut_verdict $i "$M/p$i.smt2" "$L/p$i.log" "conn" "$from" || fail=1
done <<'LIST'
/) u_pblock1 (/,/);/#\.wr      (su1_wr),#.wr      (su1_wr || su_wr),
/) u_pblock1 (/,/);/#\.wdata   (dm_wdata1),#.wdata   (dm_wdata),
/pe_pblock u_pblock (/,/);/#\.rd      (su_rd),#.rd      (su_rd || su1_rd),
/pe_pblock u_pblock (/,/);/#\.sel     (su_sel),#.sel     (su_sel | su1_sel),
LIST
[ $fail -eq 0 ] && echo "PBISO_ALL PASS" || echo "PBISO_ALL FAIL"
