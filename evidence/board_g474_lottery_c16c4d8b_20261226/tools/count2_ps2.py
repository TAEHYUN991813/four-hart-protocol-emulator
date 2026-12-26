#!/usr/bin/env python3
# PS/2 시험의 둘째 세기: 시드에서 scan code 열(rx) 또는 명령과 상태 열(tx)을 판정기·보드·G474 와 코드를 나누지 않고 다시 만들어 FNV-1a 32 를 셈하고, G474(P_RX fnv) 또는 칩 보고(PS2_HEARD fnv)의 값과 같은지 적음
"""usage: python3 -B count2_ps2.py <PC record> <board log> <rx|tx> <seed hex> <n> [<badpar_every>]
Written apart from g474_ps2_unit.c, board/ps2_board.py and judge_lottery5.py: its own xorshift32, its own command rule (from the
comment of g474_ps2_unit.c ptx) and hash. rx: FNV-1a 32 over the n bytes, against P_RX fnv. tx: over (status, byte) of each
command, status 1 for a planted wrong parity, against PS2_HEARD fnv. Prints COUNT2 lines and COUNT2_AGREE yes|no."""
import re, sys


def stream(seed, n):
    x = seed
    for _ in range(n):
        x = (x ^ (x << 13)) % 2 ** 32
        x ^= x >> 17
        x = (x ^ (x << 5)) % 2 ** 32
        yield x % 256


def fnv(bs):
    h = 0x811C9DC5
    for b in bs:
        h = ((h ^ b) * 0x01000193) % 2 ** 32
    return h


def main(a):
    pc = open(a[0], encoding="utf8", errors="replace").read()
    bd = open(a[1], encoding="utf8", errors="replace").read()
    mode, seed, n = a[2], int(a[3], 16), int(a[4])
    if mode == "rx":
        want, got = fnv(stream(seed, n)), re.findall(r"P_RX .*?fnv=0x([0-9A-Fa-f]{8})", pc)
    else:
        bp, seq = int(a[5]) if len(a) > 5 else 0, []
        for k, v in enumerate(stream(seed, n)):
            v = v % 128 if v >= 238 else v
            v = 238 if k % 50 == 10 else 255 if k % 50 == 20 else 254 if k % 50 == 40 else v
            seq += [1 if bp and k % bp == bp - 1 else 0, v]
        want, got = fnv(seq), re.findall(r"PS2_HEARD .*?fnv=0x([0-9A-Fa-f]{8})", bd)
    print("COUNT2 %s seed %08x n %d fnv 0x%08X" % (mode, seed, n, want))
    if not got:
        print("COUNT2 no fnv in the records")
        print("COUNT2_AGREE no")
        return
    print("COUNT2 recorded fnv 0x%s" % got[-1].upper())
    print("COUNT2_AGREE %s" % ("yes" if int(got[-1], 16) == want else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
