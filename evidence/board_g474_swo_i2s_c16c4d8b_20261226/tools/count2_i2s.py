#!/usr/bin/env python3
# I2S 시험의 둘째 세기: 보드 기록의 I2S_SNAP 원자료(열 번째마다의 ring 조각)를 판정기·i2s_ring.py 와 코드를 나누지 않고 다시 검사해 세고, G474 W_SERVE 줄과 맞대는 스크립트(판정 없음)
"""usage: python3 -B count2_i2s.py <plan.tsv> <evidence folder>
For each row: COUNT2 <name> shown= kept= frames= wrong= steps= span= sent= span_ratio= board_wrong= board_frames= agree=yes|no
  shown   I2S_SNAP lines in 03_logs/board_<name>.txt (the board prints every tenth snapshot that was not idle)
  kept    of them, after RCNT first reached 2k + 2 and read within the row's cap= ms, those whose frames the receiver cannot have reached during the read (rule written again here from
          docs/i2s.md: it stores a word during bits 1 and 2 of the next one and counts it at bit 3)
  wrong   kept frames whose right word is not the one the G474 makes from the left word (g474_i2s_unit.c, word_r)
  steps   neighbouring kept frames whose left words do not follow
  span    sum over neighbouring kept snapshots of the newest left word's move (mod 65536), sent = frames of W_SERVE
  agree   'yes' when this count and the board's own I2S_BOARD_COUNTS say the same: both no wrong frame, or both some"""
import os, sys


def lines(p):
    return open(p, encoding="utf8", errors="replace").read().splitlines() if os.path.exists(p) else []


def right_word(seed, left):
    v = (seed + (left * 2654435761)) % (1 << 32)
    v = (v ^ (v << 13)) % (1 << 32)
    v = v ^ (v >> 17)
    v = (v ^ (v << 5)) % (1 << 32)
    return v % 65536


def kv(text):
    out = {}
    for tok in text.split():
        if "=" in tok:
            key, val = tok.split("=", 1)
            out[key] = val
    return out


def row(name, ba, pa, pc, board):
    seed = int(pa.split()[1], 16)
    k = [int(x[2:]) for x in ba.split() if x.startswith("k=")][0]
    cap_us = [1000 * float(x[4:]) for x in ba.split() if x.startswith("cap=")][0]
    ws = [l[l.index("W_SERVE ms="):] for l in pc if "W_SERVE ms=" in l]
    bc = [l[l.index("I2S_BOARD_COUNTS "):] for l in board if "I2S_BOARD_COUNTS " in l]
    sent = int(kv(ws[-1])["frames"]) if ws else -1
    shown = kept = frames = wrong = steps = span = 0
    prev_new, started = None, False
    for l in board:
        if "I2S_SNAP " not in l:
            continue
        p = l[l.index("I2S_SNAP "):].split()
        shown += 1
        r1, c1, hx, r2, c2, us = int(p[1], 16), int(p[2], 16), p[3], int(p[4], 16), int(p[5], 16), int(p[7])
        # the ring holds frames only after the receiver has counted k of them (RCNT starts at 0)
        started = started or c1 >= 2 * k + 2
        # a snapshot not kept leaves the chain of newest left words as it was (they move less than 65536 between kept ones)
        if not started or hx == "-" or len(hx) != 8 * k or not (0xA0 <= r1 <= 0xFF) or us > cap_us:
            continue
        below = (r1 - 0xA0) % 4
        if (c2 - c1) % 256 + 2 >= (96 - 4 * k - below) // 2:
            continue
        kept += 1
        raw = bytes.fromhex(hx)
        ok, last = True, None
        for j in range(k):
            left, rt = int.from_bytes(raw[4 * j:4 * j + 2], "big"), int.from_bytes(raw[4 * j + 2:4 * j + 4], "big")
            frames += 1
            if rt != right_word(seed, left):
                wrong += 1
                ok = False
            if last is not None and left != (last + 1) % 65536:
                steps += 1
                ok = False
            last = left
        if ok and prev_new is not None:
            span += (last - prev_new) % 65536
        prev_new = last if ok else None
    bf = kv(bc[-1]) if bc else {}
    bw, bfr = int(bf.get("bad", -1)), int(bf.get("frames", -1))
    agree = "yes" if bc and (wrong == 0) == (bw == 0) else "no"
    return "COUNT2 %s shown=%d kept=%d frames=%d wrong=%d steps=%d span=%d sent=%d span_ratio=%.4f board_wrong=%d board_frames=%d agree=%s" % (
        name, shown, kept, frames, wrong, steps, span, sent, span / float(sent) if sent > 0 else 0.0, bw, bfr, agree)


def main(plan, ev):
    for l in open(plan, encoding="utf8"):
        if not l.strip() or l.startswith("#"):
            continue
        c = l.rstrip("\n").split("\t")
        print(row(c[0], c[6], c[8], lines("%s/run_main/%s.txt" % (ev, c[0])), lines("%s/03_logs/board_%s.txt" % (ev, c[0]))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
