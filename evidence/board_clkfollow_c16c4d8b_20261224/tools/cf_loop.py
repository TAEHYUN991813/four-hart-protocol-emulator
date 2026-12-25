# G474 VCP 로 clkfollow 시험 명령(I, P<tick>;, C)을 차례로 보내고 답을 CF END 까지 원문 그대로 남기는 호스트 도구(STOP 파일, 3.3 V 전류 한도, 끝 줄이 안 오는 명령 다섯 번 연속에서 멈춤)
# usage: cf_loop.py <VCP device> <log file (appended)> <phase> <image> <round> <command> [<command> ...]
#        environment CF_STOP (path of the STOP file), CF_CUR (current.tsv of the runner)
# exit 0: every command answered; 3: stopped (STOP file, current, 5 commands in a row without CF END)
import os, select, subprocess, sys, time

dev, log, phase, image, rnd, cmds = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6:]
STOP, CUR, I33_MAX = os.environ.get("CF_STOP", ""), os.environ.get("CF_CUR", ""), 1100   # mA, as rep_loop.py
subprocess.run(["stty", "-F", dev, "115200", "raw", "-echo"], check=True)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)


def over_current():
    try:
        v = [int(l.split("\t")[3]) for l in open(CUR).read().splitlines()[-2:]]
        return len(v) == 2 and min(v) > I33_MAX
    except (OSError, ValueError, IndexError):
        return False


def drain(sec):
    end = time.time() + sec
    while time.time() < end:
        if select.select([fd], [], [], 0.05)[0]:
            os.read(fd, 65536)


def answer(limit):
    """bytes until a line 'CF END' or the time limit; (text, ended)"""
    buf, end = b"", time.time() + limit
    while time.time() < end:
        if select.select([fd], [], [], 0.05)[0]:
            buf += os.read(fd, 65536)
            if b"CF END" in buf and buf.rstrip().endswith(b"CF END"):
                return buf.decode(errors="replace").replace("\r", ""), True
    return buf.decode(errors="replace").replace("\r", ""), False


drain(0.3)
f = open(log, "a")
f.write("# %.3f phase %s image %s round %s\n" % (time.time(), phase, image, rnd))
miss, why, n = 0, "", 0
for c in cmds:
    if STOP and os.path.exists(STOP):
        why = "STOP file"; break
    if CUR and n % 10 == 0 and over_current():
        why = "3.3 V current above %d mA twice" % I33_MAX; break
    f.write("# %.3f send %s\n" % (time.time(), c)); f.flush()
    os.write(fd, c.encode())
    text, ended = answer(5.0)
    f.write(text if text.endswith("\n") else text + "\n"); f.flush()
    n += 1
    miss = 0 if ended else miss + 1
    if not ended:
        drain(1.0)
    if miss >= 5:
        why = "5 commands in a row without CF END"; break
f.close(); os.close(fd)
print("CF_LOOP_END %s %s round %s: %d of %d commands%s" % (phase, image, rnd, n, len(cmds), (" (" + why + ")") if why else ""), flush=True)
sys.exit(3 if why else 0)
