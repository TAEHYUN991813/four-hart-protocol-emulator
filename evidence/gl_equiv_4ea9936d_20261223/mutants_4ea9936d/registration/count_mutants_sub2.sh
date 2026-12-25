#!/bin/bash
# linux-mini 와 window-mini 의 변이 요약을 새로 받아, 등록한 15 변이가 한 번씩 나오는지와 판정별 수를 세는 도구 (sub2)
M=$(cd "$(dirname "$0")" && pwd); P=$M/count_now; mkdir -p $P
ssh -o BatchMode=yes -o ConnectTimeout=20 linux-mini 'cat ~/jane_formal/eqgl_v4_sub2/mut_summary.txt; cat ~/jane_formal/eqgl_v4_sub2/rerun_shmwe.txt 2>/dev/null' > $P/lm.txt
printf '%s\n' 'cat ~/jane_formal_sub2/mut_wm_summary.txt' | timeout 120 ssh -o BatchMode=yes window-mini 'wsl -d Ubuntu-22.04 -- bash -s' 2>/dev/null | tr -d '\r' > $P/wm.txt
python3 - $P/lm.txt $P/wm.txt <<'PY'
import sys, re, collections
REG = "tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 xor_xnor_capaddr0 swap_capwe swap_shmaddr0 nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 swap_shmwe and_or_shm1we tie_rsts_d".split()
end, started = {}, {}
for tag, path in (("linux-mini", sys.argv[1]), ("window-mini", sys.argv[2])):
    for l in open(path):
        m = re.match(r"(\S+ \S+) end (\w+) .*?(KILLED-\w+|PASS|TIMEOUT|ERROR|SURVIVED\S*)\s*$", l)
        if m and m.group(2) != "identity":
            end.setdefault(m.group(2), []).append((tag, m.group(3), m.group(1)))
        m = re.match(r"(\S+ \S+) start (\w+)", l)
        if m and m.group(2) != "identity":
            started.setdefault(m.group(2), set()).add(tag)
        m = re.match(r"(\S+ \S+) end swap_shmwe rerun .*?(KILLED-\w+|PASS|TIMEOUT|ERROR)", l)
        if m: end.setdefault("swap_shmwe (rerun)", []).append(("linux-mini", m.group(2), m.group(1)))
cnt = collections.Counter()
for n in REG:
    e = end.get(n, [])
    if len(e) > 1: print(f"TWICE {n}: {e}")
    v = e[-1][1] if e else "running" if n in started else "not started"
    cnt[v] += 1
    print(f"{n:20s} {v:18s} {e[-1][0]+' '+e[-1][2] if e else ','.join(sorted(started.get(n, [])))}")
r = end.get("swap_shmwe (rerun)")
print(f"{'swap_shmwe rerun':20s} {r[-1][1] if r else 'running'}")
extra = sorted(set(end) - set(REG) - {"swap_shmwe (rerun)"})
print("names not in the table:", extra or "none")
print("COUNT " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())) + f"; total {sum(cnt.values())} of {len(REG)}")
PY
