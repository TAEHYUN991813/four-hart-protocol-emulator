# clkfollow 전 주기 훑기(ADD2)의 주기 목록: 107 ~ 10079 tick 의 정수 주기를 모두 한 번씩, 바퀴마다 다른 순서로 다섯 묶음에 나누어 내보냄
"""usage: sweep_lists.py main <sweep 1..SWEEPS> <block 1..BLOCKS> | ctl | shell
The order is random.Random("clkfollow ADD2 sweep <n>").shuffle, so it is fixed by this file."""
import random, sys
LO, HI, SWEEPS, BLOCKS, CTL_N = 107, 10079, 3, 5, 1000
ALL = list(range(LO, HI + 1))


def main_list(sweep):
    v = list(ALL); random.Random(f"clkfollow ADD2 sweep {sweep}").shuffle(v); return v


def block(sweep, b):
    return main_list(sweep)[b - 1::BLOCKS]


def ctl_list():
    return random.Random("clkfollow ADD2 control").sample(ALL, CTL_N)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "main": print(*block(int(a[1]), int(a[2])))
    elif a[0] == "ctl": print(*ctl_list())
    else: print(f"SWEEPS={SWEEPS}; BLOCKS={BLOCKS}")
