#!/bin/bash
# 보드에서 틀린 fp 행 하나를 RTL 모의 캡처로 재현하고, 내림 규칙 기대값으로 보드 캡처를 다시 견주는 분석 (sub2 12-27, 등록 판정은 바꾸지 않음)
B=<work>/GATE/v3v4_20261222/board_rest_v4_20261225; A=<work>/GATE/allproto_board_20261216
E=<board evidence>/board_inv5_v4_8ead8296_20261227_1806/run1/04_capture_data
X=$B/par/$1; job=$3; cd $X; P="taskset -c $2 nice -n 19 python3 -B"; V=$X/sim/$job/test/tb.vcd; W=$B/board_inv6f; mkdir -p rexp an
sed 's/^    k = round(q) if .*$/    k = round(q) if abs(q - round(q)) <= 1e-6 else int(q \/\/ 1)/' $B/tools/own_replay_expect_e.py > an/expect_floor.py; diff $B/tools/own_replay_expect_e.py an/expect_floor.py | grep -c '^>' 
$P $B/tools/own_replay_expect_e.py $V $job rexp/reg.json > /dev/null; $P an/expect_floor.py $V $job rexp/floor.json > /dev/null
$P -c "
import json,random
r,w,f=(json.load(open(p))['steps'] for p in ('rexp/reg.json','$W/rexp/$job.json','rexp/floor.json')); print('expectation made again = registered:', r==w, '| steps registered',len(r),'floor',len(f))
g=json.load(open('rexp/floor.json')); k=len(f)//2; g['steps']=[[c+(3 if i==k else 0),s] for i,(c,s) in enumerate(f)]; json.dump(g,open('rexp/floor_neg.json','w'))"
j(){ $P $A/add14b/own_replay_judge_d.py x $1 $2 --t0-ts $3 --watch ffff --run $4 --pre-start 1 | grep -oE "JUDGE:[A-Z_]+|states=[0-9/]+|mismatch=[0-9]+" | tr '\n' ' '; }
echo "board  vs registered: $(j $E/$job.csv $W/rexp/$job.json 10000004 b)"; echo "board  vs floor     : $(j $E/$job.csv rexp/floor.json 10000004 b)"; echo "board  vs floor, one step moved 3 clocks (must FAIL): $(j $E/$job.csv rexp/floor_neg.json 10000004 b)"
python3 - $W/plan/$job.json an/plan.json $W/play/$job.json <<'P'
import json,sys
d=json.load(open(sys.argv[1])); d["play_json"]=sys.argv[3]; json.dump(d,open(sys.argv[2],"w"))
P
echo "chip outputs, rising-edge replay: $($P tools/replay_check_board_t.py $W/play/$job.json $V $X/tree_e2efae78 rwork rcheck/r.json | cut -d" " -f1-8 | cut -c1-120)"
$P tools/mock_capture.py $W/play/$job.json an/plan.json $X/tree_e2efae78 rwork rwork/m | tail -n1 | cut -c1-120
n=$(ls rwork/m_w*.csv | sort -V | tr '\n' ' '); $P $A/add9g/stitch_csv_r3.py an/plan.json $W/play/$job.json rwork/m.csv $n | tail -n1 | cut -c1-120
t0=$($P $A/replay/replay_ila.py t0 rwork/m.csv $W/boardtab/$job.tsv | tail -n1 | awk '{print $2}'); echo "RTL mock vs registered: $(j rwork/m.csv $W/rexp/$job.json $t0 m)"
$P - $E/$job.csv rwork/m.csv $t0 $W/rexp/$job.json <<'P'
import sys,importlib.util,json,bisect
sp=importlib.util.spec_from_file_location("j","<work>/GATE/allproto_board_20261216/add14b/own_replay_judge_d.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
E=json.load(open(sys.argv[4])); b=m.read_csv(sys.argv[1],0x10000004,None); r=m.read_csv(sys.argv[2],int(sys.argv[3],16),None)
f=lambda s:{c:v for c,v in s if 0<=c<=E["end_clk"]}
b,r=f(b),f(r)
def ch(d):
    o=[];p=None
    for c in sorted(d):
        if d[c]!=p:o.append((c,d[c]));p=d[c]
    return o
cb,cr=ch(b),ch(r); print("change lists board",len(cb),"RTL mock",len(cr),"identical:",cb==cr, "" if cb==cr else next(((x,y) for x,y in zip(cb,cr) if x!=y),"length"))
P
echo "chip outputs, half-clock replay: $($P half/replay_check_board_t.py $W/play/$job.json $V $X/tree_e2efae78 rwork rcheck/h.json | cut -d' ' -f1-8 | cut -c1-120)"
