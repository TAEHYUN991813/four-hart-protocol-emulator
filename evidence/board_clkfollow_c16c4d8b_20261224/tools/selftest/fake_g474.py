# 보드 없이 cf_loop.py 와 판정기를 시험하려고, pty 위에서 main_clkfollow.c 처럼 I / P<tick>; / C 에 답하는 가짜 G474(칩 응답은 모형으로 만듦)
# usage: fake_g474.py <file to write the pty path into> [drift|ctlok|echo]
#   drift: the main response is 0.2 clock per period slow; ctlok: the k = 0 control answers with the fraction;
#   echo: echo edges 80 ticks late. Without a fault the model is a correct chip (period read within 1/16 clock).
import math, os, pty, random, sys, termios, tty
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import cf_common as cc

fault = sys.argv[2] if len(sys.argv) > 2 else ""
rng = random.Random(7)
RHO = cc.RHO_NOM * (1 + 20e-6)   # chip clocks per tick of this fake bench
WIRE = 5                          # ticks of wire and capture
image = ["?"]
m, s = pty.openpty()
tty.setraw(m)
open(sys.argv[1], "w").write(os.ttyname(s))


def caps_main(p, ctl):
    pc = p * RHO
    est = pc + rng.uniform(-0.03, 0.03)
    per = math.floor(est) if ctl and fault != "ctlok" else round(est * 256) / 256
    if fault == "drift" and not ctl:
        per += 0.2
    t_last = 2 + 64 * p + WIRE
    out = []
    for j in range(cc.NCAP):
        t_clk = t_last * RHO + 10 + (j + 2) * per + rng.uniform(-1, 1)
        out.append(math.floor(t_clk / RHO))
    return out


def run(p):
    h = p // 2
    if image[0] == "echo":
        caps = [2 + (j // 2) * p + (h if j % 2 else 0) + 15 + rng.randint(0, 3) + (80 if fault == "echo" else 0)
                for j in range(cc.NCAP)]
        return cc.fmt_run(p, h, caps, 66)
    return cc.fmt_run(p, h, caps_main(p, image[0] == "ctl"), 0)


buf = b""
while True:
    try:
        d = os.read(m, 1024)
    except OSError:
        break
    buf += d
    while buf:
        c = buf[:1]
        if c == b"I":
            os.write(m, b"CF ID CLK HSE24 TIMHZ 144000000\r\nCF END\r\n"); buf = buf[1:]
        elif c == b"C":
            t0 = rng.randint(0, 50000)
            caps = [t0 + math.floor(k * cc.CAL_N / RHO + rng.uniform(-3, 3)) for k in range(cc.NCAP)]
            os.write(m, cc.fmt_cal(caps, 110).replace("\n", "\r\n").encode()); buf = buf[1:]
        elif c == b"P":
            if b";" not in buf:
                break
            p = int(buf[1:buf.index(b";")]); buf = buf[buf.index(b";") + 1:]
            os.write(m, run(p).replace("\n", "\r\n").encode())
        elif c == b"@":                       # test hook: the next image (the runner changes it on the board)
            if b"\n" not in buf:
                break
            image[0] = buf[1:buf.index(b"\n")].decode(); buf = buf[buf.index(b"\n") + 1:]
        else:
            buf = buf[1:]
