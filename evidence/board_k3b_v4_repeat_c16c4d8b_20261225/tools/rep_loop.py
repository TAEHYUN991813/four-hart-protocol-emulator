# G474 의 VCP 로 탐색 명령을 되풀이해 보내고 원문을 gz 로 남기며, 탐색마다 판정한 줄을 searches.tsv 에 쓰는 도구(시간 한도, STOP 파일, 전류 한도에서 멈춤. 시간 한도로 끝나면 rc 0, 그 밖은 3)
# 사용: rep_loop.py <VCP 장치> <출력 폴더> <초> [전류 기록 파일]
import gzip, os, select, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rep_common import Search, plan, command

dev, out, limit = sys.argv[1], sys.argv[2], float(sys.argv[3])
cur = sys.argv[4] if len(sys.argv) > 4 else None
STOP, I33_MAX = os.path.join(out, "..", "STOP"), 1100      # mA. 카메라 카드가 꽂힌 3.3 V 의 평소 값은 750 ~ 875
subprocess.run(["stty", "-F", dev, "115200", "raw", "-echo"], check=True)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
buf = b""


def lines(until):
    """새 줄을 하나씩 내놓음. until 이 지나면 끝"""
    global buf
    while True:
        while b"\n" in buf:
            l, buf = buf.split(b"\n", 1)
            yield l.decode(errors="replace").replace("\r", "")
        left = until - time.time()
        if left <= 0:
            return
        if select.select([fd], [], [], min(left, 0.2))[0]:
            buf += os.read(fd, 65536)


def drain(sec):
    global buf
    for _ in lines(time.time() + sec):
        pass
    buf = b""


def over_current():
    try:
        v = [int(l.split("\t")[3]) for l in open(cur).read().splitlines()[-2:]]
        return len(v) == 2 and min(v) > I33_MAX
    except (OSError, ValueError, IndexError, TypeError):
        return False


drain(1.0)
t0, last, bad, n, cnt, why_stop = time.time(), 0.0, 0, 0, {"ok": 0, "wrong": 0, "unreadable": 0}, "time limit"
raw = gzip.open(os.path.join(out, "vcp.txt.gz"), "at", compresslevel=6)
tsv = open(os.path.join(out, "searches.tsv"), "a")
while time.time() - t0 < limit:
    if os.path.exists(STOP):
        why_stop = "STOP file"; break
    if n % 20 == 0 and cur and over_current():
        why_stop = "3.3 V current above %d mA twice" % I33_MAX; break
    br, flip, armed = plan(n)
    s, t = Search(br, flip, armed), time.time()
    raw.write("# %.3f %d send %s\n" % (t, n, command(br, flip, armed)))
    os.write(fd, command(br, flip, armed).encode())
    for l in lines(t + float(os.environ.get("REP_T", "15"))):
        raw.write(l + "\n"); s.feed(l)
        if s.complete():
            break
    st, why, lo, hi, off = s.verdict()
    cnt[st] += 1; n += 1
    tsv.write("%d\t%.3f\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" % (n - 1, t, br, "" if flip is None else flip, st, lo, hi, off, s.rep[1] if s.rep else "", "; ".join(why)[:300]))
    if st == "unreadable":
        bad += 1; drain(2.0)
        if bad >= 5:
            why_stop = "5 unreadable searches in a row"; break
    else:
        bad = 0
    if time.time() - last > 600:
        last = time.time(); tsv.flush(); raw.flush()
        print("REP %s searches %d ok %d wrong %d unreadable %d, %.2f s each" % (time.strftime("%F %T"), n, cnt["ok"], cnt["wrong"], cnt["unreadable"], (last - t0) / n), flush=True)
raw.close(); tsv.close(); os.close(fd)
print("REP_LOOP_END %s searches %d ok %d wrong %d unreadable %d in %.0f s (%s)" % (time.strftime("%F %T"), n, cnt["ok"], cnt["wrong"], cnt["unreadable"], time.time() - t0, why_stop), flush=True)
sys.exit(0 if why_stop == "time limit" else 3)
