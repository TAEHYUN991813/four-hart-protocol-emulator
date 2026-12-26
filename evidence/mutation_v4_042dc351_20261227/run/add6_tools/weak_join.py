#!/usr/bin/env python3
# weak pool 의 첫 결과에서 라이브러리가 없는 자리의 겹침 줄 하나를 빼고 합칠 폴더를 만드는 도구(덧붙임 6). 첫 결과 폴더는 고치지 않음
"""usage: weak_join.py <pool_weak_out> <pool_weak_joined>
The first rows stay as they are. The new folder gets every row but the one named here, the stamps of all
seats, and rows_not_used.jsonl with the row left out. Refuses if it does not leave out exactly one row."""
import hashlib
import json
import os
import shutil
import sys

HOST, CASE = "taehyun", "test_thirdparty.test_i2c_master_cocotbext_control"
src, dst = sys.argv[1:3]
data = open(src + "/rows.jsonl", "rb").read()
assert data.endswith(b"\n")
if os.path.exists(dst):
    raise SystemExit(f"JOIN_REFUSED {dst} exists")
keep, out = [], []
for l in data.decode().splitlines(True):
    x = json.loads(l)
    (out if x["seat"].split(":")[0] == HOST and x["row"]["case"] == CASE else keep).append(l)
if len(out) != 1 or json.loads(out[0])["row"]["verdict"] != "fail" or not json.loads(out[0])["unit"].startswith("dup:"):
    raise SystemExit(f"JOIN_REFUSED {len(out)} rows to leave out")
bad = [json.loads(l)["row"]["case"] for l in keep if json.loads(l)["row"]["verdict"] != "pass"]
if bad:
    raise SystemExit(f"JOIN_REFUSED other rows are not pass: {bad[:3]}")
os.makedirs(dst)
open(dst + "/rows.jsonl", "w").writelines(keep)
open(dst + "/rows_not_used.jsonl", "w").writelines(out)
shutil.copytree(src + "/stamps", dst + "/stamps")
print(f"WEAK_JOINED first {hashlib.sha256(data).hexdigest()} rows {len(keep) + 1}, kept {len(keep)}, not used {len(out)}")
