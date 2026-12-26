#!/usr/bin/env python3
# SWO 시험의 둘째 세기: 보드 기록의 SWO_RAW(칩이 host 로 보낸 byte 전부)와 계수기 줄을 판정기·보드 스크립트와 코드를 나누지 않고 다시 풀어 세고 보드의 SWO_LIST·SWO_DELTA 와 같은지 적음
"""usage: python3 -B count2_swo.py <board log> <seed hex> <sizes> [<PC record>]
Written apart from swo_itm.py and judge_swo.py: its own xorshift and size rule (from the comment of g474_swo_unit.c wsend), its
own split of the host bytes (docs/swo.md, Host interface: header, then 1, 2 or 4 payload bytes LSB first), packets compared at
their own index (no resynchronisation). Prints COUNT2 lines and COUNT2_AGREE yes|no; no verdict on the chip."""
import re, sys


def gen(seed, sizes):
    """Yields (port, size, value) of the G474's sequence, k = 0, 1, 2, ..."""
    menu = [n for bit, n in ((1, 1), (2, 2), (4, 4)) if sizes & bit]
    k = 0
    while True:
        a = (seed + k) % (1 << 32)
        if a == 0:
            a = 1
        vals = []
        for _ in range(2):
            a = (a ^ (a << 13)) % (1 << 32)
            a = a ^ (a >> 17)
            a = (a ^ (a << 5)) % (1 << 32)
            vals.append(a)
        n = menu[(vals[0] >> 8) % len(menu)]
        yield vals[0] % 8, n, vals[1] % (1 << (8 * n))
        k += 1


def split(raw):
    """Packets of the host bytes from the first start marker on: list of (port, size, value), and whether one was cut."""
    pos = -1
    for i in range(len(raw) - 2):
        if raw[i:i + 3] == [0xFA, 0x57, 0x53]:
            pos = i + 3
            break
    if pos < 0:
        return None, False
    out, i = [], pos
    while i < len(raw):
        h = raw[i]
        n = [0, 1, 2, 4][h & 3]
        if n == 0 or i + 1 + n > len(raw):
            return out, True
        v = 0
        for j in range(n):
            v |= raw[i + 1 + j] << (8 * j)
        out.append((h >> 3, n, v))
        i += 1 + n
        if (h >> 3) == 30 and n == 2:
            break
    return out, False


def main(a):
    log = open(a[0], encoding="utf8", errors="replace").read().splitlines()
    seed, sizes = int(a[1], 16), int(a[2])
    raw_l = [l for l in log if "SWO_RAW " in l]
    if not raw_l:
        print("COUNT2 no SWO_RAW line")
        print("COUNT2_AGREE no")
        return 1
    hx = raw_l[-1].split("SWO_RAW ")[1].strip()
    raw = [] if hx == "-" else list(bytes.fromhex(hx))
    pk, cut = split(raw)
    if pk is None:
        print("COUNT2 host bytes %d, no start marker" % len(raw))
        print("COUNT2_AGREE no")
        return 1
    ended = bool(pk) and pk[-1][0] == 30 and pk[-1][1] == 2
    body = pk[:-1] if ended else pk
    g = gen(seed, sizes)
    same = sum(1 for p in body if p == next(g))
    kend = pk[-1][2] if ended else -1
    print("COUNT2 host bytes %d, packets in the window %d, equal at their index %d, different %d, ended %d, end k %d, cut %d" % (
        len(raw), len(body), same, len(body) - same, ended, kend, cut))
    # chip counters at the two markers (the board added them up), recomputed here
    c = {}
    for tag in ("SWO_CNT0", "SWO_CNT1"):
        ls = [l for l in log if tag + " " in l and "none" not in l]
        if ls:
            c[tag] = dict((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)", ls[-1]))
    d = {k: c["SWO_CNT1"][k] - c["SWO_CNT0"][k] for k in c["SWO_CNT0"]} if len(c) == 2 else {}
    print("COUNT2 counters from the markers " + (" ".join("%s=%d" % (k, d[k]) for k in sorted(d)) if d else "none"))
    lst = [l for l in log if "SWO_LIST " in l]
    dl = [l for l in log if "SWO_DELTA " in l]
    agree = False
    if lst and dl:
        L = dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", lst[-1].split("SWO_LIST ")[1]))
        D = dict((k, int(v)) for k, v in re.findall(r"(\w+)=(-?\d+)", dl[-1].split("SWO_DELTA ")[1]))
        # without a missing packet the board's ok equals the packets equal at their index
        agree = L["ended"] == int(ended) and L["kend"] == kend and (L["miss"] or (L["ok"] == same and L["bad"] == len(body) - same)) and D == d
    if len(a) > 3:
        pc = open(a[3], encoding="utf8", errors="replace").read()
        sent = sum(int(x) for x in re.findall(r"W_SEND n=\d+ sent=(\d+)", pc))
        print("COUNT2 G474 wrote %d, end k %s, chip counted stimulus %s (written + 1 = %d)" % (sent, kend, d.get("stim"), sent + 1))
    print("COUNT2_AGREE %s" % ("yes" if agree else "no"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
