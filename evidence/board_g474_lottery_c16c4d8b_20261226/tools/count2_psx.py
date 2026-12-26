#!/usr/bin/env python3
# PlayStation 패드 시험의 둘째 세기: 시드에서 콘솔이 받아야 할 byte 열(패드 답, 카드 access 의 FF)을 판정기·G474 와 코드를 나누지 않고 다시 만들어 FNV-1a 32 를 셈하고 G474 의 X_POLL fnv 와 같은지 적음
"""usage: python3 -B count2_psx.py <PC record> <n> <seed hex> <id hex> <card_every>
Written apart from g474_psx_unit.c and judge_lottery5.py, from psx-spx (Standard Digital/Analog Controllers: FF, ID, 5A, switches,
analog bytes) and the rule in board/psx_board.py for the data memory. Prints COUNT2 lines and COUNT2_AGREE yes|no (every part)."""
import re, sys


def main(a):
    pc = open(a[0], encoding="utf8", errors="replace").read()
    n, seed, pid, card = int(a[1]), int(a[2], 16), int(a[3], 16), int(a[4])
    v, x = [], seed
    for _ in range(6):
        x = (x ^ (x << 13)) % 2 ** 32
        x ^= x >> 17
        x = (x ^ (x << 5)) % 2 ** 32
        v.append(x % 256)
    halfwords = pid % 16 or 16
    nb = min(3 + 2 * halfwords, 9)
    reply = ([0xFF, pid, 0x5A] + v)[:nb]
    h = 0x811C9DC5
    for k in range(n):
        for b in ([0xFF] * nb if card and k % card == card - 1 else reply):
            h = ((h ^ b) * 0x01000193) % 2 ** 32
    got = re.findall(r"X_POLL .*?fnv=0x([0-9A-Fa-f]{8})", pc)
    print("COUNT2 n %d bytes an access %d reply %s fnv 0x%08X" % (n, nb, bytes(reply).hex(), h))
    print("COUNT2 G474 parts %d fnv %s" % (len(got), " ".join(got)))
    print("COUNT2_AGREE %s" % ("yes" if got and all(int(g, 16) == h for g in got) else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
