#!/bin/bash
# 가짜 pe_demo 로 beside_board.py 의 네 방식을 돌리고, 그 기록과 고친 기록으로 판정기와 둘째 세기를 시험하는 책상 시험 스크립트(보드 쓰지 않음)
# usage: bash desk/run_desk.sh <prediction json>   (from the folder search_beside_board)
set -u
O=$(cd "$(dirname "$0")/.." && pwd); P=$1
KAE=<work>/40_BOARD_EVIDENCE_20261119/known_answer_c16c4d8b_20261225_0025/run_main
SEALED=<work>/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json
W=$O/desk/work; rm -rf $W; mkdir -p $W/board $W/logs
cp $O/beside_board.py $O/beside_seq.py $O/desk/pe_demo.py $O/images_beside.json $W/board/
export FAKE_PRED=$P
B="python3 -B $W/board/beside_board.py"
echo "== board script, fake chip"
for r in joint solo_uart solo_i2c ctl_nop; do $B $W/board/images_beside.json cap $r $W/logs/cap_$r.jsonl | tail -1; done
( sleep 2; touch $W/board/K3B_END ) & SP=$!
$B $W/board/images_beside.json together beside 30 $W/logs/together.jsonl 1 | tail -2; wait $SP
( sleep 1; touch $W/board/K3B_END ) & SP=$!
$B $SEALED solo pel_auto2 30 $W/logs/solo.jsonl | tail -1; wait $SP
FAKE_FAULT=pads $B $W/board/images_beside.json cap joint $W/logs/pads_fault.jsonl > $W/logs/pads_fault.out 2>&1; echo "pads fault: exit $? ($(tail -1 $W/logs/pads_fault.out))"
( sleep 2; touch $W/board/K3B_END ) & SP=$!
FAKE_FAULT=i2c $B $W/board/images_beside.json together beside 30 $W/logs/together_i2cbad.jsonl 1 | tail -1; wait $SP
( sleep 1; touch $W/board/K3B_END ) & SP=$!
FAKE_FAULT=late $B $W/board/images_beside.json together beside 30 $W/logs/together_late.jsonl 1 | tail -1; wait $SP
( sleep 1; touch $W/board/K3B_END ) & SP=$!
FAKE_FAULT=stall $B $W/board/images_beside.json together beside 30 $W/logs/together_stall.jsonl 1 | tail -1; wait $SP

echo "== fixtures"
python3 - "$KAE" "$W/logs" <<'EOF'
import gzip, json, os, sys
src, out = sys.argv[1], sys.argv[2]
lines = []
for l in gzip.open(os.path.join(src, "vcp.txt.gz"), "rt"):
    lines.append(l)
    if " PC CONST " in l:
        break
def put(name, ls):
    with gzip.open(os.path.join(out, name), "wt") as f:
        f.writelines(ls)
put("vcp_solo.txt.gz", lines)
put("vcp_joint.txt.gz", lines)
# one open setting whose upper end is 2 clocks higher in the joint run (the CHIP line of trial 20)
bent, done = [], False
for l in lines:
    p = l.split()
    if not done and len(p) == 8 and p[0] == "KA" and p[1] == "20" and p[2] == "CHIP":
        b = bytearray.fromhex(p[3]); b[8] = (b[8] + 2) & 0xFF; p[3] = b.hex(); l = " ".join(p) + "\n"; done = True
    bent.append(l)
assert done
put("vcp_joint_hi2.txt.gz", bent)
open(os.path.join(out, "judge_ok.txt"), "w").write(open(os.path.join(src, "judge.txt")).read())
open(os.path.join(out, "judge_differs.txt"), "w").write("KA_JUDGE DIFFERS true envelopes matched 9387 of 9388\n")
# one edge of the together start capture moved by one clock (dt of entry 40 + 1)
t = [json.loads(l) for l in open(os.path.join(out, "together.jsonl"))]
for r in t:
    if r.get("kind") == "capture" and r.get("name") == "start":
        r["entries"][40][1] += 1
        break
open(os.path.join(out, "together_edge1.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in t))
# one UART edge of the end capture moved by one clock (dt of entry 1, the first frame's second edge)
t = [json.loads(l) for l in open(os.path.join(out, "together.jsonl"))]
for r in t:
    if r.get("kind") == "capture" and r.get("name") == "end":
        r["entries"][1][1] += 1
        break
open(os.path.join(out, "together_uart1.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in t))
# the control's entries replaced by the joint ones
c = json.loads(open(os.path.join(out, "cap_joint.jsonl")).read().splitlines()[-1]); c["run"] = "ctl_nop"
p0 = json.loads(open(os.path.join(out, "cap_ctl_nop.jsonl")).read().splitlines()[0])
open(os.path.join(out, "cap_ctl_as_joint.jsonl"), "w").write(json.dumps(p0) + "\n" + json.dumps(c) + "\n")
print("fixtures written")
EOF
L=$W/logs
J="python3 -B $O/judge_search_beside.py --pred $P --images $O/images_beside.json"
C="python3 -B $O/count2_beside.py $P"
caps() { echo "--cap $L/cap_joint.jsonl --cap $L/cap_solo_uart.jsonl --cap $L/cap_solo_i2c.jsonl --cap $1"; }
capl() { echo "$L/cap_joint.jsonl $L/cap_solo_uart.jsonl $L/cap_solo_i2c.jsonl $1"; }
one() {   # name, expect, together log, ka joint vcp, ka judge, control log
  local j c jo co
  jo=$($J --together $3 $(caps $6) --ka-solo $L/vcp_solo.txt.gz --ka-joint $4 --ka-judge $5)
  co=$($C $3 $L/vcp_solo.txt.gz $4 $5 $(capl $6))
  j=$(echo "$jo" | tail -1 | awk '{print $2}'); c=$(echo "$co" | tail -1 | awk '{print $2}')
  local ok=no; [ "$j" = "$2" ] && [ "$c" = "$2" ] && ok=yes
  echo "DESK $1: judge $j, count2 $c, expected $2 -> $ok (judge FAIL: $(echo "$jo" | awk '/^FAIL/{printf "%s %s %s; ", $2, $3, $4}')count2 WRONG: $(echo "$co" | awk '/WRONG/{printf "%s %s; ", $3, $4}'))"
}
echo "== judge and second count"
one unchanged        AGREES  $L/together.jsonl          $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one edge_moved_1clk  DIFFERS $L/together_edge1.jsonl    $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one uart_edge_1clk   DIFFERS $L/together_uart1.jsonl    $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one open_hi_plus2    DIFFERS $L/together.jsonl          $L/vcp_joint_hi2.txt.gz $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one ka_judge_differs DIFFERS $L/together.jsonl          $L/vcp_joint.txt.gz     $L/judge_differs.txt $L/cap_ctl_nop.jsonl
one control_as_joint DIFFERS $L/together.jsonl          $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_as_joint.jsonl
one i2c_reply_wrong  DIFFERS $L/together_i2cbad.jsonl   $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one late_flag        DIFFERS $L/together_late.jsonl     $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
one host_stall       DIFFERS $L/together_stall.jsonl    $L/vcp_joint.txt.gz     $L/judge_ok.txt      $L/cap_ctl_nop.jsonl
echo "== full judge output, unchanged"
$J --together $L/together.jsonl $(caps $L/cap_ctl_nop.jsonl) --ka-solo $L/vcp_solo.txt.gz --ka-joint $L/vcp_joint.txt.gz --ka-judge $L/judge_ok.txt
echo "== full judge output, one edge moved"
$J --together $L/together_edge1.jsonl $(caps $L/cap_ctl_nop.jsonl) --ka-solo $L/vcp_solo.txt.gz --ka-joint $L/vcp_joint.txt.gz --ka-judge $L/judge_ok.txt | awk '/FAIL|JUDGE/'
