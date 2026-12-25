# 서명 STA 경로 보고서에서 출발/도착 clock edge 별 최악 slack 을 뽑는 일회용 분석 스크립트
import re, sys, collections
def scan(path):
    best = {}; cnt = collections.Counter()
    blk = []
    def flush(blk):
        if not blk: return
        t = "\n".join(blk)
        sp = re.search(r"Startpoint: (\S+)(.*)", t); ep = re.search(r"Endpoint: (\S+)(.*)", t)
        sl = re.search(r"(-?\d+\.\d+)\s+slack", t)
        grp = re.search(r"Path Group: (\S+)", t)
        if not (sp and ep and sl): return
        edges = re.findall(r"clock (clk'?) \((rise|fall) edge\)", t)
        if len(edges) < 2: return
        launch, capture = edges[0][1], edges[1][1]
        times = re.findall(r"(\d+\.\d+)\s+(\d+\.\d+)\s+clock clk'? \((?:rise|fall) edge\)", t)
        key = (grp.group(1) if grp else "?", launch, capture, "port" if "port" in sp.group(2) else "reg", "port" if "port" in ep.group(2) else "reg", times[0][1] if times else "", times[1][1] if len(times) > 1 else "")
        cnt[key] += 1
        s = float(sl.group(1))
        if key not in best or s < best[key][0]: best[key] = (s, sp.group(1), ep.group(1))
    for line in open(path, errors="replace"):
        if line.startswith("Startpoint:"):
            flush(blk); blk = []
        blk.append(line.rstrip("\n"))
    flush(blk)
    for k in sorted(best, key=lambda k: best[k][0]):
        print(f"{best[k][0]:8.3f}  n={cnt[k]:5d}  group={k[0]} launch={k[1]}@{k[5]} capture={k[2]}@{k[6]} {k[3]}->{k[4]}  {best[k][1]} -> {best[k][2]}")
for p in sys.argv[1:]:
    print("==", p.split("/")[-2], p.split("/")[-1]); scan(p)
