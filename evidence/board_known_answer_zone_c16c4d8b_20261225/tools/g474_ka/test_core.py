# test_core 가 찍은 추첨 결과를 읽어, 같은 난수열로 PC(파이썬)가 고른 설정·봉투와 한 줄씩 같은지, 해시(hashlib 과 대조), 범위(쓴 설정은 SCK 상승 근처 자리, 가짜 봉투는 바깥 범위 전체), 가짜 봉투의 비율과 거리, 자리의 모든 설정이 나오는지를 셈. 사용: test_core 200000 | test_core.py
import hashlib, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K

x = 2463534242                                    # test_core.c 의 xorshift32 시작값


def rnd():
    global x
    x ^= (x << 13) & 0xFFFFFFFF; x ^= x >> 17; x ^= (x << 5) & 0xFFFFFFFF
    return x


def below(n):                                     # ka_core.h below()
    lim = 0xFFFFFFFF - 0xFFFFFFFF % n
    while True:
        r = rnd()
        if r < lim: return r % n


def draw(zone_only):                              # ka_core.h draw(): T 를 고르게, 그 T 의 S 범위에서 S 를 고르게(자리 밖이면 S 만 다시)
    t = K.T_MIN + below(K.T_MAX - K.T_MIN + 1); a, b = K.s_range(t)
    while True:
        s = a + below(b - a + 1)
        if not zone_only or K.near_rise(t, s): return t, s


def trial():                                      # ka_core.h draw_trial() 와 envelope()
    used = sealed = draw(1)
    if below(16) == 0:
        while True:
            sealed = draw(0)
            if abs(sealed[1] - used[1]) >= 24: break
    e = b"".join(rnd().to_bytes(4, "big") for _ in range(3)) + sealed[0].to_bytes(2, "big") + sealed[1].to_bytes(2, "big")
    return used, sealed, e


n = bad = sham = diff = sham_in_zone = 0; seen = {}
for l in sys.stdin:
    ut, us, st, ss, e, h = l.split(); ut, us, st, ss = map(int, (ut, us, st, ss)); b = bytes.fromhex(e); n += 1
    pu, ps, pe = trial()
    diff += (pu, ps, pe) != ((ut, us), (st, ss), b)
    ok = hashlib.sha256(b).hexdigest() == h and (b[12] << 8 | b[13], b[14] << 8 | b[15]) == (st, ss) and K.allowed(ut, us) and K.outer(st, ss)
    if (ut, us) != (st, ss): sham += 1; sham_in_zone += K.near_rise(st, ss); ok = ok and abs(us - ss) >= 24
    bad += not ok; seen[ut, us] = seen.get((ut, us), 0) + 1
every = {(t, s) for t in range(K.T_MIN, K.T_MAX + 1) for s in range(K.s_range(t)[0], K.s_range(t)[1] + 1) if K.allowed(t, s)}
print("trials %d, differ from the PC's own draw %d, bad %d, false envelopes %.4f (of them in the zone %d), settings drawn %d of %d, outside %d" % (
    n, diff, bad, sham / n, sham_in_zone, len(seen), len(every), len(set(seen) - every)))
print("TEST_CORE", "PASS" if n and not diff and not bad and set(seen) == every and abs(sham / n - 1 / 16) < 0.005 else "FAIL")
