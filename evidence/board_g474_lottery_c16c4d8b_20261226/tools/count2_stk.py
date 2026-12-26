#!/usr/bin/env python3
# SeaTalk 1 시험의 둘째 세기: 시드에서 datagram 열을 판정기·보드·G474 와 코드를 나누지 않고 다시 만들어 FNV-1a 32 를 셈하고, G474(S_RECV fnv) 또는 칩 보고(STK_HEARD fnv)의 값과 같은지 적음
"""usage: python3 -B count2_stk.py <PC record> <board log> <seed hex> <n>
Written apart from g474_stk_unit.c, board/stk_board.py and judge_lottery5.py: its own xorshift32 and datagram rule (SeaTalk
Technical Reference Part 1: the attribute's low 4 bits give the length 3 + n) and its own hash: FNV-1a 32 over every
character, the 8 data bits then the command bit (1 for the first character of each datagram). Prints COUNT2 lines and
COUNT2_AGREE yes|no for the record that carries a fnv field; no verdict on the chip."""
import re, sys


def chars(seed, n):
    out, x = [], seed
    def step(v):
        v = (v ^ (v << 13)) % 2 ** 32
        v ^= v >> 17
        return (v ^ (v << 5)) % 2 ** 32
    for _ in range(n):
        x = step(x)
        length = 3 + x % 16
        out += [((x >> 8) % 256, 1), (((x >> 16) & 0xF0) + length - 3, 0)]
        for _ in range(length - 2):
            x = step(x)
            out.append((x % 256, 0))
    return out


def fnv(cs):
    h = 0x811C9DC5
    for b, c in cs:
        h = ((h ^ b) * 0x01000193) % 2 ** 32
        h = ((h ^ c) * 0x01000193) % 2 ** 32
    return h


def main(a):
    pc = open(a[0], encoding="utf8", errors="replace").read()
    bd = open(a[1], encoding="utf8", errors="replace").read()
    seed, n = int(a[2], 16), int(a[3])
    want = fnv(chars(seed, n))
    print("COUNT2 seed %08x datagrams %d characters %d fnv 0x%08X" % (seed, n, len(chars(seed, n)), want))
    got = re.findall(r"S_RECV .*?fnv=0x([0-9A-Fa-f]{8})", pc) or re.findall(r"STK_HEARD .*?fnv=0x([0-9A-Fa-f]{8})", bd)
    src = "G474 S_RECV" if re.search(r"S_RECV .*?fnv=", pc) else "chip STK_HEARD"
    if not got:
        print("COUNT2 no fnv in the records")
        print("COUNT2_AGREE no")
        return
    g = int(got[-1], 16)
    print("COUNT2 %s fnv 0x%08X" % (src, g))
    print("COUNT2_AGREE %s" % ("yes" if g == want else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
