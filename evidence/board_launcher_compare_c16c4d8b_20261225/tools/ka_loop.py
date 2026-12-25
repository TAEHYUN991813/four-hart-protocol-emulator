# G474 에 명령을 보내 열린 설정 64 개로 상수 두 개를 정한 뒤, 숨긴 설정의 시험을 정한 수만큼 되풀이하고 원문을 gz 로 남기는 도구 (추정값을 적은 뒤에야 봉투를 엶)
# 사용: ka_loop.py <VCP 장치> <출력 폴더> <숨긴 시험 수> [전류 기록 파일]     끝 상태: 0 정한 수를 채움, 3 도중에 멈춤
import gzip, os, select, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ka_common as K

dev, out, want = sys.argv[1], sys.argv[2], int(sys.argv[3])
cur = sys.argv[4] if len(sys.argv) > 4 else None
STOP, I33_MAX = os.path.join(out, "STOP"), 1100      # mA. 3.3 V 의 평소 값은 750 ~ 875
subprocess.run(["stty", "-F", dev, "115200", "raw", "-echo"], check=True)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
raw = gzip.open(os.path.join(out, "vcp.txt.gz"), "at", compresslevel=6)
buf = b""


def note(text):
    raw.write("# %.4f %s\n" % (time.time(), text))


def line(until):
    global buf
    while b"\n" not in buf:
        left = until - time.time()
        if left <= 0:
            return None
        if select.select([fd], [], [], min(left, 0.2))[0]:
            buf += os.read(fd, 65536)
    l, buf = buf.split(b"\n", 1)
    l = l.decode(errors="replace").replace("\r", "")
    raw.write(l + "\n")
    return l


def ask(cmd, pats, sec=2.0):
    """명령을 보내고 pats 의 줄이 차례로 올 때까지 기다림. 못 받으면 None"""
    note("send " + cmd)
    os.write(fd, cmd.encode())
    got, until = [], time.time() + sec
    while len(got) < len(pats):
        l = line(until)
        if l is None:
            return None
        if m := pats[len(got)].match(l):
            got.append(m)
    return got


def drain(sec):
    until = time.time() + sec
    while line(until) is not None:
        pass


def over_current():
    try:
        v = [int(l.split("\t")[3]) for l in open(cur).read().splitlines()[-2:]]
        return len(v) == 2 and min(v) > I33_MAX
    except (OSError, ValueError, IndexError, TypeError):
        return False


def end(rc, why, n=0, bad=0):
    note("PC END " + why)
    raw.close(); os.close(fd)
    print("KA_LOOP_END %s hidden trials %d, unreadable %d (%s)" % (time.strftime("%F %T"), n, bad, why), flush=True)
    sys.exit(rc)


drain(1.0)
m = ask("I", [K.ID])
if not m or m[0].group(1) != "HSE24" or int(m[0].group(2)) != K.SCK_SPEED:
    end(3, "no identity line, the crystal did not start, or another SCK speed")
for t in (128, 192, 256):
    if not ask("E%03d" % t, [K.EDGE]):
        end(3, "no EDGE line")
rows = []
for t, s in K.open_settings():
    m = ask("O%03d%03d" % (t, s), [K.SET, K.CHIP])
    if not m or m[1].group(4) != "0":
        end(3, "an open trial failed")
    lo, hi, off, same = K.chip_answer(m[1])
    rows.append((t, s, lo, hi))
c = K.constants(rows)
note("PC CONST c_lo %.2f c_hi %.2f from %d open settings" % (*c, len(rows)))
print("KA_CONST c_lo %.2f c_hi %.2f, open trials that match %d of %d" % (*c, sum(K.matches((t, s), lo, hi, c) for t, s, lo, hi in rows), len(rows)), flush=True)
if os.environ.get("KA_DEV_SPEED"):
    import dev_speed
    dev_speed.run(ask, drain, note, int(os.environ["KA_DEV_SPEED"]))
    if not ask("D%d" % K.SCK_SPEED, [K.SPEED]): end(3, "no SPEED line")
if os.environ.get("KA_DEV"):                          # 개발용: 봉투 없이 PC 가 고른 열린 설정만 재고 거리의 분포를 찍음
    import collections, random
    r, h, k = random.Random(int(time.time())), collections.Counter(), 0
    for i in range(int(os.environ["KA_DEV"])):
        t = s = 0
        while not K.allowed(t, s): t = r.randint(K.T_MIN, K.T_MAX); s = r.randint(*K.s_range(t))
        m = ask("O%03d%03d" % (t, s), [K.SET, K.CHIP])
        if not m or m[1].group(4) != "0":
            k += 1; print("DEV unreadable %d %d %s" % (t, s, m and m[1].group(0)), flush=True); drain(0.5); continue
        lo, hi, off, same = K.chip_answer(m[1]); e = K.errors((t, s), lo, hi, c)
        for name, v in zip(("lo", "hi"), e): h[name, round(v * 4) / 4] += 1
        if not same or max(map(abs, e)) > 1.3: print("DEV far %d %d lo %d hi %d errors %.2f %.2f maps equal %s" % (t, s, lo, hi, *e, same), flush=True)
    for name in ("lo", "hi"): print("DEV", name, " ".join("%+.2f:%d" % (q, h[name, q]) for q in sorted(q for n_, q in h if n_ == name)), flush=True)
    end(0, "development run, open settings only, %d unreadable" % k)
n = bad = row_bad = 0
last = time.time()
while n < want:
    if os.path.exists(STOP):
        end(3, "STOP file", n, bad)
    if n % 200 == 0 and cur and over_current():
        end(3, "3.3 V current above %d mA twice" % I33_MAX, n, bad)
    m = ask("H", [K.SEAL, K.CHIP])
    if m and m[0].group(1) == m[1].group(1):
        lo, hi, off, same = K.chip_answer(m[1])
        note("PC GUESS %s T %.1f S %.1f" % (m[1].group(1), *K.guess(lo, hi, c)))
        m = ask("V", [K.ENV])
    if m:
        row_bad = 0
    else:
        bad += 1; row_bad += 1; drain(0.5)
        if row_bad >= 5:
            end(3, "5 unreadable trials in a row", n, bad)
    n += 1
    if time.time() - last > 60:
        last = time.time(); raw.flush()
        print("KA %s hidden trials %d, unreadable %d" % (time.strftime("%F %T"), n, bad), flush=True)
end(0, "all trials done", n, bad)
