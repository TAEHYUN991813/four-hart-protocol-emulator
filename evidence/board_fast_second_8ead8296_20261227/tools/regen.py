#!/usr/bin/env python3
# inv6g 준비: 첫 등록(inv6f)의 재생표·창 계획은 그대로 두고, 바뀐 규칙이 닿는 행의 기대값(내림)과 입력 대조군 예측(AND 핀 모형)만 다시 만드는 도구 (sub2 12-27)
"""usage: regen.py <job> <worker dir name>   (cwd par/g; env CORE)"""
import json,os,re,subprocess,sys,shutil,glob
job,w=sys.argv[1:3]; W="../"+w; A="<work>/GATE/allproto_board_20261216"; T="tree_e2efae78"
def run(*a,env=None,ok=True):
    r=subprocess.run(["taskset","-c",os.environ["CORE"],"nice","-n","19","python3","-B",*a],capture_output=True,text=True,env=dict(os.environ,PFX="rest",**(env or {})))
    if ok and r.returncode: sys.exit("REGEN_STOP %s %s: %s"%(job,a[0],r.stderr[-300:]))
    return r.stdout.strip().split("\n")
for d in("orig","rexp","boardtab","play","plan"):
    for f in glob.glob(f"{W}/{d}/{job}[._]*"): shutil.copy(f,d+"/")
os.makedirs("sim/"+job,exist_ok=True)
for f in("done","sim.log"):
    if not os.path.exists(f"sim/{job}/{f}"): shutil.copy(f"{W}/sim/{job}/{f}",f"sim/{job}/")
old=open(f"{W}/log/{job}.pipe.txt").read().split("\n"); k=next(i for i,l in enumerate(old) if l.startswith(f"SHIFT_PLAY {job}__in "))
own,ctl=old[:k],[l for l in old[k:] if not l.startswith("PIPE_DONE")]
g=lambda pat,ls:next((re.search(pat,l) for l in ls if re.search(pat,l)),None)
near=int(g(r"near_edge_before=(\d+)",own)[1]); conf=int(g(r"^MOCK_CAPTURE .* drive_conflicts (\d+)",ctl)[1]); m=g(r"^NEG_INPUT .*\(try (\d)\)",own); try0=int(m[1]) if m else 0
def capture(k_):
    out=[l for l in run("tools/mock_capture.py",f"play/{k_}.json",f"plan/{k_}.json",T,"rwork","rwork/"+k_) if l][-1:]
    ws=["rwork/%s_w%d.csv"%(k_,x["i"]) for x in json.load(open(f"plan/{k_}.json"))["windows"]]
    out+=run(A+"/add9g/stitch_csv_r3.py",f"plan/{k_}.json",f"play/{k_}.json",f"rwork/{k_}.csv",*ws)[-1:]
    t0=run(A+"/replay/replay_ila.py","t0",f"rwork/{k_}.csv",f"boardtab/{k_}.tsv")[-1]; return out+[k_+" "+t0],t0.split()[1]
def judge(k_,exp,t0,tag): return run(A+"/add14b/own_replay_judge_d.py",job,f"rwork/{k_}.csv",exp,"--t0-ts",t0,"--watch","ffff","--run",tag,"--pre-start","1")
if near:
    v=f"sim/{job}/test/tb.vcd"; a=run("tools/own_replay_expect_e.py",v,job,f"rexp/{job}.json"); b=run("tools/make_negs_rest.py",job,f"orig/{job}.json",f"rexp/{job}.json",f"rexp/{job}_neg.json",f"orig/{job}__in.json",env={"NEG_TRY":str(try0)})
    c,t0=capture(job); keep=[l for l in own if re.match(r"PLAY |SHIFT_PLAY|BOARDTAB|PLAYT|REPLAY|VALUES",l)]
    own=keep+a[-1:]+b+c+judge(job,f"rexp/{job}.json",t0,job)+judge(job,f"rexp/{job}_neg.json",t0,job+"_neg")
    old_sha=json.load(open(f"{W}/orig/{job}.json"))["table"]; assert run("tools/vcd2play_v2.py",v,job,"rwork/"+job+".chk.json") and json.load(open("rwork/"+job+".chk.json"))["table"]==old_sha,"the simulation made again gives another replay table"
if near or conf:
    J=job+"__in"
    for TRY in range(try0,3):
        if TRY!=try0:
            b=run("tools/make_negs_rest.py",job,f"orig/{job}.json",f"rexp/{job}.json",f"rexp/{job}_neg.json",f"orig/{J}.json",env={"NEG_TRY":str(TRY)}); own=[l for l in own if not l.startswith("NEG_INPUT")]+[l for l in b if l.startswith("NEG_INPUT")]
            run("tools/shift_play.py",f"orig/{J}.json",f"play/{J}.json"); run("tools/play2board.py",f"play/{J}.json",f"boardtab/{J}.tsv")
            p=json.load(open(f"plan/{J}.json")); run("tools/plan_playt.py",f"sim/{job}/test/tb.vcd",f"play/{J}.json",f"plan/{J}.json","--depth","65536"); d=json.load(open(f"plan/{J}.json")); d["play_json"]=p["play_json"]; d["vcd"]=p["vcd"]; json.dump(d,open(f"plan/{J}.json","w"))
        c,t0=capture(J); r=judge(J,f"rexp/{job}.json",t0,J); i=json.loads(next(l[9:] for l in r if l.startswith("OWN_INFO")))
        if i["mismatch"]>=10: break
    else: sys.exit("REGEN_STOP %s: no input control reacts"%job)
    f=i["first_mismatch"][0]; open(f"rexp/{J}.predict","w").write("FAIL %d\n"%f[0]); ctl=[l for l in ctl if re.match(r"SHIFT_PLAY|BOARDTAB|PLAYT",l)]+c+r+["PREDICT %s first mismatch %s count %d"%(J,f,i["mismatch"])]
open(f"log/{job}.pipe.txt","w").write("\n".join(["REGEN_INV6G %s near_edge %d first_conflicts %d own_again %s control_again %s"%(job,near,conf,bool(near),bool(near or conf))]+own+ctl+["PIPE_DONE %s inv6g"%job])+"\n")
if os.path.exists(f"rwork/{job}__in.csv"): os.makedirs("ctlcsv",exist_ok=True); os.replace(f"rwork/{job}__in.csv",f"ctlcsv/{job}__in.csv"); open(f"ctlcsv/{job}__in.t0","w").write(t0)
for f in glob.glob(f"rwork/{job}*"): os.remove(f)
p=g(r"^PREDICT .*",ctl); print("REGEN",job[3:],"near",near,"conf",conf,"own",(g(r"JUDGE:\w+",[l for l in own if f"run={job} " in l]) or ["?"])[0],p[0][:120] if p else "NO PREDICT",flush=True)
