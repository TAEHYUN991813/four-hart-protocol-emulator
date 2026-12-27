#!/usr/bin/env python3
# 다시 시뮬레이션한 VCD 가 첫 준비 때의 것과 $date 줄만 다른지, 첫 준비의 시각을 1 초씩 넣어 sha256 을 맞춰 증명하는 도구 (inv6g, sub2 12-27)
import hashlib,json,re,sys,datetime
j=sys.argv[1]; want=json.load(open(f"../../board_inv6f/play/{j}.json"))["vcd_sha256"]; b=open(f"sim/{j}/test/tb.vcd","rb").read()
m=re.match(rb"(\$date\s*\n\t)([^\n]*)(\n)",b); rest=b[m.end(2):]; w=[x for x in("f9","f5") if __import__("os").path.exists(f"../{x}/sim/{j}/done")][0]
e=re.search(r"(\d\d):(\d\d):(\d\d)\s*$",open(f"../{w}/sim/{j}/done").read()); end=datetime.datetime(2026,12,27,*map(int,e.groups()))
for s in range(0,2400):
    d=(end-datetime.timedelta(seconds=s)).strftime("%a %b %d %H:%M:%S %Y").encode()
    if hashlib.sha256(m[1]+d+rest).hexdigest()==want: print("SAME_VCD",j,"with $date",d.decode()); json.dump({"first_vcd_sha256":want,"again_vcd_sha256":hashlib.sha256(b).hexdigest(),"first_date":d.decode()},open(f"samevcd_{j}.json","w")); break
else: print("NOT_FOUND",j)
