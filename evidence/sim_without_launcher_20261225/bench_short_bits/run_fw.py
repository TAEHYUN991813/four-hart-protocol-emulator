# 여러 펌웨어를 같은 설정, 같은 위상 씨앗으로 차례로 시뮬레이션해 KA SIM 줄에 이름을 붙여 저장하는 실행기 (코어 7 하나, 한 번에 하나, git 을 부르지 않음)
# usage: run_fw.py <out.txt> <name=path.pe[:harts[:TOLD]],...> <"T,S;T,S;..." or @file> [key=value for nl_sim ...]
import os, subprocess, sys, time
sys.dont_write_bytecode = True
R = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225"
M = "/dev/shm/jane_fastbits"
SIM = os.environ.get("NL_SIM", M + "/nl_sim")
sys.path.insert(0, R + "/tools")
from peasm import assemble
out, fws, sets, extra = sys.argv[1], sys.argv[2].split(","), sys.argv[3], sys.argv[4:]
if sets.startswith("@"): sets = open(sets[1:]).read().strip()
os.makedirs(M + "/hex", exist_ok=True)
with open(out, "w") as f:
    for item in fws:
        n, spec = item.split("=", 1); p = spec.split(":"); harts = p[1] if len(p) > 1 else "1"; told = int(p[2]) if len(p) > 2 else 0
        w, lab = assemble(open(p[0], encoding="utf8").read(), {"TOLD": told})
        hx = f"{M}/hex/{n}_{os.getpid()}.hex"; open(hx, "w").write("\n".join("%04x" % x for x in w) + "\n")
        t0 = time.time()
        q = subprocess.run(["taskset", "-c", "7", "nice", "-n", "10", SIM, f"fw={hx}", f"h1={lab.get('hart1', 0)}", f"harts={harts}", "told=0", f"sets={sets}", *extra], capture_output=True, text=True)
        os.unlink(hx)
        if q.returncode: sys.exit(q.stderr)
        k = 0
        for l in q.stdout.splitlines():
            if l.startswith("KA SIM"): f.write(f"{n} {l}\n"); k += 1
        f.flush()
        print(f"{time.strftime('%T')} {os.path.basename(out)} {n}: {len(w)} words, {k} searches, {time.time() - t0:.1f} s", flush=True)
