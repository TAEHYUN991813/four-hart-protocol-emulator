# test_core 가 찍은 추첨 결과를 읽어 해시(hashlib 과 대조), 설정의 범위, 가짜 봉투의 비율과 거리, 모든 설정이 나오는지를 셈. 사용: test_core 200000 | test_core.py
import hashlib, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K
n = bad = sham = 0; seen = {}
for l in sys.stdin:
    ut, us, st, ss, e, h = l.split(); ut, us, st, ss = map(int, (ut, us, st, ss)); b = bytes.fromhex(e); n += 1
    ok = hashlib.sha256(b).hexdigest() == h and (b[12] << 8 | b[13], b[14] << 8 | b[15]) == (st, ss) and K.allowed(ut, us) and K.allowed(st, ss)
    if (ut, us) != (st, ss): sham += 1; ok = ok and abs(us - ss) >= 24
    bad += not ok; seen[ut, us] = seen.get((ut, us), 0) + 1
every = {(t, s) for t in range(K.T_MIN, K.T_MAX + 1) for s in range(K.s_range(t)[0], K.s_range(t)[1] + 1) if K.allowed(t, s)}
print("trials %d bad %d false envelopes %.4f settings drawn %d of %d, outside %d" % (n, bad, sham / n, len(seen), len(every), len(set(seen) - every)))
