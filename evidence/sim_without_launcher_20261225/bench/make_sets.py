# 보드 시험의 범위(ka_common.allowed)에서 숨긴 시험과 같은 방식으로 고른 (T, S) 를 씨앗 하나로 만들어 찍는 도구 (보드 예측용)
# usage: make_sets.py <count> [seed]
import random, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_known_answer_20261225")
import ka_common as K
r, out = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 20261225), []
while len(out) < int(sys.argv[1]):
    t = r.randint(K.T_MIN, K.T_MAX); s = r.randint(*K.s_range(t))
    if K.allowed(t, s): out.append(f"{t},{s}")
print(";".join(out))
