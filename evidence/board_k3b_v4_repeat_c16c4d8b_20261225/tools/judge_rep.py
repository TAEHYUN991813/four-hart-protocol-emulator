# K3b 반복 시험의 판정 도구: 구간마다의 원문(vcp.txt.gz)만 처음부터 다시 읽어 탐색마다 판정하고, 찾은 값의 분포와 최종 판정 한 줄을 냄
# 사용: judge_rep.py [--need 탐색 수의 하한(속도마다), 기본 1000] <원문 gz> ...
import collections, gzip, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rep_common import Search

SEND = re.compile(r"^# ([0-9.]+) (\d+) send (?:F(\d\d))?(R?)([67])$")
args = sys.argv[1:]
need = 1000
if args[:1] == ["--need"]:
    need, args = int(args[1]), args[2:]
st, dist, reads, diffs, ctl, bad, t = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter(), 0, [0, 0], [], []


def close(s, idx):
    global diffs
    v, why, lo, hi, off = s.verdict()
    st[s.br, "ctl" if s.flip is not None else "run", v] += 1
    if v != "ok":
        bad.append((idx, s.br, v, "; ".join(why)[:200]))
    if s.flip is not None:
        ctl[0] += 1; ctl[1] += v == "ok"
    elif v != "unreadable":
        dist[s.br][lo, hi, off] += 1
    if s.rep:
        reads[s.br] += s.rep[0]; diffs += s.rep[1]


cut = []


def lines(path):
    """끊긴 gz 는 읽을 수 있는 데까지 읽고 표시를 남김"""
    try:
        yield from gzip.open(path, "rt", errors="replace")
    except EOFError:
        cut.append(path)


for seg, path in enumerate(args, 1):
    cur = None
    for line in lines(path):
        if m := SEND.match(line):
            if cur:
                close(cur, idx)
            idx = f"{seg}-{m.group(2)}"; t.append(float(m.group(1)))
            cur = Search(m.group(5), int(m.group(3)) if m.group(3) else None, m.group(4) == "R")
        elif cur:
            cur.feed(line)
    if cur:
        close(cur, idx)
for br in sorted(dist):
    n = sum(dist[br].values())
    print(f"BR {br}: 탐색 {n}, 반복 읽기 {reads[br]}")
    for (lo, hi, off), c in dist[br].most_common():
        print(f"    lo {lo:+d}, hi {hi:+d}, offset {off:+d}: {c} ({100 * c / n:.2f} %)")
tot = sum(st.values()); wrong = sum(c for k, c in st.items() if k[2] == "wrong"); unread = sum(c for k, c in st.items() if k[2] == "unreadable")
print(f"구간 {len(args)}, 탐색 {tot}, 틀림 {wrong}, 읽지 못함 {unread}, 반복 읽기 {sum(reads.values())} 가운데 다른 값 {diffs}, 대조 {ctl[1]}/{ctl[0]} 잡힘, 걸린 시간 {(t[-1] - t[0]) / 3600 if t else 0:.2f} h")
if cut:
    print("원문이 도중에 끊겨 있어 읽을 수 있는 데까지만 센 파일:", *cut)
for b in bad[:40]:
    print("  ", *b)
short = [br for br in ("6", "7") if sum(dist[br].values()) < need]
ok = not short and wrong == 0 and diffs == 0 and ctl[0] > 0 and ctl[0] == ctl[1] and unread * 1000 <= tot
print("REP_JUDGE", "TOO_FEW " + ",".join(short) if short else "AGREES" if ok else "DIFFERS")
sys.exit(0 if ok else 1)
