# 호스트가 고르는 것과 같은 범위에서 설정을 만드는 도구: 먼저 열린 설정 64 개, 그 뒤에 무작위로 고른 숨긴 설정 n 개 (숨긴 설정은 T 를 고르고 S 를 고르는 ka_core.h 의 차례 그대로)
# usage: make_sets.py <n> <seed> [noopen]
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ka_common as K
r = random.Random(int(sys.argv[2])); L = [] if len(sys.argv) > 3 else list(K.open_settings()); n = len(L) + int(sys.argv[1])
while len(L) < n:
    t = r.randint(K.T_MIN, K.T_MAX); s = 0
    while not K.allowed(t, s): s = r.randint(*K.s_range(t))
    L.append((t, s))
print(";".join("%d,%d" % x for x in L))
