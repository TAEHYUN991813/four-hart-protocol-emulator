#!/usr/bin/env python3
# DS1302 시험의 둘째 세기: 시드의 마지막 round 값(RAM 31 byte 와 단일 쓰기)을 판정기·G474 와 코드를 나누지 않고 다시 만들어 G474 의 last_ram 과 칩 data memory(DS_RAM)와 같은지 적음
"""usage: python3 -B count2_ds1302.py <PC record> <board log> <seed hex> <rounds>
Written apart from g474_ds1302_unit.c and judge_lottery5.py, from the rule in the comment of g474_ds1302_unit.c: its own xorshift32 and
its own walk over the values of the round. Prints COUNT2 lines and COUNT2_AGREE yes|no; no verdict on the chip."""
import re, sys


def main(a):
    pc = open(a[0], encoding="utf8", errors="replace").read()
    bd = open(a[1], encoding="utf8", errors="replace").read()
    seed, rounds = int(a[2], 16), int(a[3])
    vals, x = [], (seed + (rounds - 1) * 2654435769) % 2 ** 32 or 1
    for _ in range(7 + 31 + 2):
        x = (x ^ (x << 13)) % 2 ** 32
        x ^= x >> 17
        x = (x ^ (x << 5)) % 2 ** 32
        vals.append(x)
    ram = [v % 256 for v in vals[7:38]]
    ram[vals[38] % 31] = vals[39] % 256
    want = "".join("%02x" % v for v in ram)
    g = re.findall(r"last_ram=([0-9a-f]{62})", pc)
    c = re.findall(r"DS_RAM a0:([0-9a-f]{62})", bd)
    print("COUNT2 seed %08x rounds %d last RAM %s" % (seed, rounds, want))
    print("COUNT2 G474 %s chip %s" % (g[-1] if g else "-", c[-1] if c else "-"))
    print("COUNT2_AGREE %s" % ("yes" if g and c and g[-1] == c[-1] == want else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
