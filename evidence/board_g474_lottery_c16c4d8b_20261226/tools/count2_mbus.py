#!/usr/bin/env python3
# M-Bus 시험의 둘째 세기: PC 기록의 G474 답 byte 를 libmbus·판정기와 코드를 나누지 않고 다시 풀어(68 L L 68 틀, 합, 16) 시드의 user data 와 byte 단위로 견주고 판정기와 같은 수가 나오는지 적음
"""usage: python3 -B count2_mbus.py <PC record> <seed hex> <addr> <nrec>
Written apart from libmbus, judge_lottery5.py and board/mbus_board.py: its own frame split (M-Bus documentation p.22: long frame
68 L L 68 C A CI data CS 16, CS = sum of C to the last data byte modulo 256), its own xorshift and BCD. Prints COUNT2 lines:
per request name the number of rounds with the answer as wanted ('e5', a whole RSP_UD with exactly the user data of the seed,
or nothing), and the flags; no verdict on the chip."""
import sys


def user_data(seed, nrec):
    out, x = [], seed
    def step(v):
        v ^= (v << 13) & 0xFFFFFFFF
        v ^= v >> 17
        v ^= (v << 5) & 0xFFFFFFFF
        return v
    x = step(x)
    digits = "%08d" % (x % 100000000)
    out += [int(digits[6 - 2 * k]) << 4 | int(digits[7 - 2 * k]) for k in range(4)]
    x = step(x)
    out += [0x61, 0x2A, x & 0xFF, 0x07, (x >> 8) & 0xFF, 0, 0, 0]
    for _ in range(nrec):
        x = step(x)
        v = x & 0x7FFFFFFF
        out += [0x04, 0x13, v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF, v >> 24]
    return out


def rsp(b, addr):
    """The user data of a long frame from addr with C 08, CI 72, or None."""
    if len(b) < 9 or b[0] != 0x68 or b[3] != 0x68 or b[1] != b[2] or len(b) != b[1] + 6 or b[-1] != 0x16:
        return None
    if sum(b[4:-2]) & 0xFF != b[-2] or b[4] != 0x08 or b[5] != addr or b[6] != 0x72:
        return None
    return list(b[7:-2])


def main(a):
    lines = open(a[0], encoding="utf8", errors="replace").read().splitlines()
    seed, addr, nrec = int(a[1], 16), int(a[2], 0), int(a[3])
    want = {"nke": "e5", "nke_other": "", "ud2_other": "", "ctl_cs": "", "ctl_par": "", "sndud": ""}
    ud = user_data(seed, nrec)
    good, seen, flags = {}, {}, {"pe": 0, "fe": 0, "ne": 0, "ore": 0}
    for l in lines:
        if not l.startswith("REQ ") or "MB_RESP sent=" not in l:
            continue
        name = l.split()[2]
        kv = dict(x.split("=", 1) for x in l.split(" || ")[0].split() if "=" in x)
        for k in flags:
            flags[k] += int(kv[k])
        d = "" if kv["data"] == "-" else kv["data"]
        if name in want:
            ok = d == want[name]
        else:
            ok = rsp(bytes.fromhex(d), addr) == ud
        seen[name] = seen.get(name, 0) + 1
        good[name] = good.get(name, 0) + ok
    for k in sorted(seen):
        print("COUNT2 %s %d of %d as wanted" % (k, good[k], seen[k]))
    print("COUNT2 flags %s" % " ".join("%s=%d" % kv for kv in sorted(flags.items())))
    print("COUNT2_ALL %s" % ("yes" if seen and all(good[k] == seen[k] for k in seen) and not any(flags.values()) else "no"))


if __name__ == "__main__":
    main(sys.argv[1:])
