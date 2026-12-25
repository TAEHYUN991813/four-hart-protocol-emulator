# clkfollow 가까운 주기 짝 시험(ADD3)의 주기 목록: 바탕 주기 60 개마다 2 ~ 26 tick(0.7 ~ 9.0 clock) 옮겼다가 되돌아오기를 되풀이
"""usage: near_lists.py list | shell
One list, sent to one load of an image: for every base (log-spaced, fixed shuffled order) base, base + s, base, base + s2,
base, ... for s in STEPS, so every step comes with both signs. An estimate kept over the pause between two bursts is
within the launcher's -8..+7 clock window of the new period for steps up to about 22 ticks."""
import math, random, sys
STEPS = [2, 5, 9, 13, 17, 20, 22, 24, 26]
JUDGED_OLD = (9, 13, 17)        # steps (either sign) where the first firmware must leave the bound: 3.1, 4.5, 5.9 clocks
NB, LO, HI = 60, 130, 9900


def bases():
    v = [round(LO * (HI / LO) ** (k / (NB - 1))) for k in range(NB)]; random.Random("clkfollow ADD3 near").shuffle(v); return v


def near():
    out = []
    for b in bases():
        out.append(b)
        for s in STEPS: out += [b + s, b]
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["list"]: print(*near())
    else: print(f"NEAR_N={len(near())}")
