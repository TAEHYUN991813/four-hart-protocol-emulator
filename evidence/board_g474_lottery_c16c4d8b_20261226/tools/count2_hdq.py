#!/usr/bin/env python3
# HDQ 시험의 둘째 세기: PC 기록의 G474 답 byte(R 줄, hdq.py 가 읽은 그대로)를 hdq.py·판정기와 코드를 나누지 않고 다시 풀어(TI SLUA408A: 받은 byte 가 F8 보다 크면 1) 레지스터 값을 만들고 시드와 견줌
"""usage: python3 -B count2_hdq.py <PC record> <seed hex> <rounds>
Written apart from hdq.py and judge_lottery5.py. In every -f run the reads come in pairs (8 echoes of the command byte, then 8
bits of the answer), in the order of the CSV (registers 0 to 127); the command byte is taken from the echo (FE = 1, C0 = 0,
LSB first) and the register from the answer. Prints COUNT2 lines and COUNT2_ALL yes|no; no verdict on the chip."""
import sys


def main(a):
    lines = open(a[0], encoding="utf8", errors="replace").read().splitlines()
    seed, rounds = int(a[1], 16), int(a[2])
    want, x = [], seed
    for _ in range(128):
        x = (x ^ (x << 13)) % 2 ** 32
        x ^= x >> 17
        x = (x ^ (x << 5)) % 2 ** 32
        want.append(x % 256)
    want[0], want[1] = 1, 0
    total, good, cmd_bad = 0, 0, 0
    for k in range(1, rounds + 1):
        reads = []
        for l in lines:
            p = l.split()
            if len(p) > 3 and p[0] == "R" and p[1] == str(k) and p[2] == "8" and "data=" in l:
                d = l.split("data=")[1].split()[0]
                reads.append(bytes.fromhex(d) if d != "-" else b"")
        for i in range(0, len(reads) - 1, 2):
            echo, ans = reads[i], reads[i + 1]
            cmd = sum((1 if b == 0xFE else 0) << j for j, b in enumerate(echo))
            val = sum((1 if b > 0xF8 else 0) << j for j, b in enumerate(ans)) if len(ans) == 8 else -1
            total += 1
            cmd_bad += cmd != (i // 2) or any(b not in (0xFE, 0xC0) for b in echo)
            good += cmd == (i // 2) and val == want[cmd & 0x7F]
    print("COUNT2 rounds %d register reads %d right %d, command echo not as the CSV order %d" % (rounds, total, good, cmd_bad))
    print("COUNT2_ALL %s" % ("yes" if total == 128 * rounds and good == total else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
