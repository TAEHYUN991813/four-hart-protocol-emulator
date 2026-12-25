# 1743 F446 dpidr_again 값을 "대상 1->0 자리 여분 edge" 모형으로 적합하는 판정기
import itertools
def bits(v, n=32): return [(v >> i) & 1 for i in range(n)]
def par(v): return bin(v).count("1") & 1
good, got = 0x2BA01477, 0x17A01477
t = bits(good) + [par(good)] + [1, 1, 1]          # 대상 출력 뒤는 풀업 1
r = bits(got) + [par(got) ^ 1]                     # perr 표식 -> 받은 parity 는 계산값과 다름
fall = {i for i in range(1, 33) if t[i-1] == 1 and t[i] == 0}   # 자리 i: t[i-1]->t[i] 가 1->0
def recv(S):
    return [t[j + sum(1 for s in S if s <= j)] for j in range(33)]
for k in (1, 2):
    hits = [S for S in itertools.combinations(range(1, 33), k) if recv(S) == r]
    for S in hits:
        print(f"k={k} S={S} fall={all(s in fall for s in S)}")
    print(f"k={k} hits={len(hits)}")
print("fall_positions", sorted(fall))
print("diff_bits", [i for i in range(33) if recv(()) [i] != r[i]])
