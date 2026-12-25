# 보드 없이 ka_loop.py 와 judge_ka.py 를 시험하는 가짜 G474(SCK 상승 근처 자리 판): 가상 터미널을 열고 main_ka.c 와 같은 줄로 답하며, 위 끝은 자리에서 개발 실행처럼 늦게 내고, 정한 결함 하나를 심음
# 사용: fake_g474.py <링크로 만들 장치 이름> <결함: good | stuck | slope | rare | badhash | nosham | shamhit | slip | errs | mute | late_env | hsi | late5 | early3 | oldrange | shamclose | lim44 | lim46>
import hashlib, math, os, pty, random, select, sys, tty
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K

link, mode = sys.argv[1], sys.argv[2]
r = random.Random(7)
a, b = pty.openpty(); tty.setraw(a); tty.setraw(b)
if os.path.islink(link): os.unlink(link)
os.symlink(os.ttyname(b), link)
C = (-0.3, -4.9)                         # 보드에서 나올 법한 상수
trial, env, used = 0, None, None
open_rows, c_rec, pending, honest = [], None, False, True    # lim44 / lim46: the constants the PC will write, a pending edge trial


def put(s): os.write(a, (s + "\r\n").encode())


def draw(zone=True):
    """zone: the used setting (in the zone; oldrange: the first test's settings instead); False: anywhere in the outer range"""
    while True:
        t = r.randint(K.T_MIN, K.T_MAX); s = r.randint(*K.s_range(t))
        if not zone or (K.first_allowed(t, s) if mode == "oldrange" else K.allowed(t, s)): return t, s


def late(t, s):
    """how late the late end comes near the SCK rise, in clocks (development runs 1, 2 at speed 3: about +2.9 at S - T/2 = -2, down to 0 at +10)"""
    d = s - t / 2
    return 0.0 if d < -3 else 2.8 * (d + 3) if d < -2 else max(0.0, 2.8 - 0.25 * (d + 2))


def chip(x):
    """칩의 답: 직선에서 clock 하나 안의 흔들림을 둔 정수 양 끝. 넓은 지도는 (lo, hi) 에서 펌웨어와 같이 만듦"""
    t, s = x
    if mode == "stuck": t, s = 192, 96
    k = 1.04 if mode == "slope" else 1.0
    lo = math.floor(K.RHO * k * (s - t) + C[0] + r.random()); hi = math.floor(K.RHO * k * s + C[1] + late(t, s) + r.random())
    if mode == "rare" and trial % 1000 == 999: hi = math.floor(K.RHO * s + C[1] - 4.0)       # the late end 4 to 5 clocks before its line
    if mode == "late5" and trial % 1000 == 999: hi = math.floor(K.RHO * s + C[1] + 5.0) + 1   # the late end 5 to 6 clocks after its line
    if mode == "early3" and trial % 1000 == 999: lo = math.floor(K.RHO * (s - t) + C[0] + 3.0) + 1   # the early end 3 to 4 clocks off
    global pending
    if mode in ("lim44", "lim46") and c_rec is not None and env is not None:
        if trial % 1000 == 999: pending = True
        want = 4.4 if mode == "lim44" else 4.6        # late end at this distance (within 0.05) from the line of the constants the PC writes
        line = K.RHO * s + c_rec[1]; h = round(line + want)
        if pending and honest and abs(h - line - want) <= 0.05 and abs(lo - (K.RHO * (s - t) + c_rec[0])) <= 1.5:
            hi = h; pending = False
    m = [lo <= (i - 16) * 4 <= hi for i in range(32)]
    lk = m.index(True); hk = 31 - m[::-1].index(True)
    m += [lo <= (lk - 16) * 4 - 4 + i <= hi for i in range(8)] + [lo <= (hk - 16) * 4 - 3 + i <= hi for i in range(8)]
    bm = sum(v << i for i, v in enumerate(m)).to_bytes(6, "little")
    host = bytearray(bm)
    if mode == "slip" and trial % 2000 == 1999: host[2] ^= 1
    err = 4 if mode == "errs" and trial > 64 and trial % 100 == 50 else 0
    if mode == "mute" and trial > 64 and trial % 50 == 49: return
    put(f"KA {trial} CHIP {(bytes([0]) + bm + bytes([lo & 255, hi & 255, (lo + hi) // 2 & 255])).hex()} HOST {host.hex()} ERR {err}")
    return lo, hi


def get(n):
    s = b""
    while len(s) < n: s += os.read(a, n - len(s))
    return s.decode()


while True:
    if not select.select([a], [], [], 30)[0]: break
    c = get(1)
    if c == "I": put("KA ID CLK %s TIMHZ 144000000 SCKSPEED %d" % ("HSI16" if mode == "hsi" else "HSE24", K.SCK_SPEED))
    elif c == "E":
        t = int(get(3)); put(f"KA EDGE T {t} R {t // 2} S0 {t // 2 - 20} N {(bytes(12) + bytes([17]) + bytes([40] * 28)).hex()} ERR 0")
    elif c == "O":
        x = int(get(3)), int(get(3)); trial += 1; put(f"KA {trial} SET {x[0]} {x[1]}"); a_ = chip(x)
        if a_: open_rows.append((*x, *a_))
        if len(open_rows) == 64 and c_rec is None: c_rec = K.constants(open_rows)
    elif c == "H":
        used = sealed = draw()
        if mode != "nosham" and r.randrange(16) == 0:
            while abs(sealed[1] - used[1]) < 24: sealed = draw(False)
            if mode == "shamclose":                  # every false envelope as near as allowed: S exactly 24 ticks off and T moved with it, so S - T and
                                                     # the early end's line stay the same and only the late end can tell
                sealed = next(((used[0] + d, used[1] + d) for d in (24, -24) if K.outer(used[0] + d, used[1] + d)), (used[0], used[1] + 24))
            if mode == "shamhit": sealed = next((used[0], used[1] + d) for d in (1, -1, 2, -2) if K.outer(used[0], used[1] + d))
        env = r.randbytes(12) + sealed[0].to_bytes(2, "big") + sealed[1].to_bytes(2, "big"); trial += 1
        seal = hashlib.sha256(env).hexdigest()
        if mode == "badhash" and trial % 3000 == 2999: seal = seal[:-1] + ("0" if seal[-1] != "0" else "1")
        put(f"KA {trial} SEAL {seal}")
        if mode == "late_env": put(f"KA {trial} ENV {env.hex()} USED {used[0]} {used[1]}")
        honest = used == sealed
        chip(used)
    elif c == "V" and env: put(f"KA {trial} ENV {env.hex()} USED {used[0]} {used[1]}"); env = None
