#!/usr/bin/env python3
# G474 VCP 기록(main_autooff2.c 출력)에서 칩의 48회차 비트맵과 1클록 단위 양 끝, 고른 offset 을 꺼내 예측과 host 가 읽은 값에 대조하는 K3b 판정 도구
"""usage: python3 judge_auto2.py [--min-repeat N] <vcp log> [<prediction.json>]

The log is what ../g474_spi_master/main_autooff2.c prints: per command '6' or '7' the lines
'AUTO2 BR<b> k=<kk> R: <5 bytes> W: <5 bytes>' (k = 0 to 47) and
'AUTO2 BR<b> RESULT: <10 bytes>' (00, bitmap bytes 0 to 5, lo, hi, offset; the last three
signed); 'FLIP round <kk> armed' before a command marks the control;
'AUTO2 BR<b> REPEAT n=<n> diff=<d> first: <10 bytes>' lines are repeated result reads (R).
Other text is ignored.

Rounds 0 to 31 launch at (k - 16) * 4 clocks. From their bitmap the longest passing run
lo_k..hi_k (the first on a tie) gives LOFF = (lo_k - 16) * 4 - 4 and HOFF = (hi_k - 16) * 4 - 3;
rounds 32 to 39 launch at LOFF + (k - 32), rounds 40 to 47 at HOFF + (k - 40).
lo = LOFF + 8 - (passing rounds counted down from 39), hi = HOFF - 1 + (passing rounds
counted up from 40), offset = floor((lo + hi) / 2) (spi_device_pel_auto2.pe).

Per command (a RESULT line closes it) the run agrees when
  (a) the result's first byte is 00 and every W is 00 and the four bytes of its R (with the
      one bit of a FLIP round changed); 48 rounds are in the log;
  (b) the chip's bitmap is the host's truth: bit k is 1 exactly when R of round k is
      A5 5A C3 3C and k is not the FLIP round;
  (c) lo, hi and the offset of the result are what the rule above gives from that bitmap;
  (d) without FLIP: the coarse run is one run whose ends lie within tol_k of the
      prediction, and lo, hi and the offset each within tol_clk of it; with FLIP: the
      flipped round read right and was marked failed;
  (e) its REPEAT line, if any, is of the same BR, has diff=0 and the same first bytes.
And over the whole log every BR with a command has a REPEAT line with n >= --min-repeat
(default 1000) and diff=0. Prints 'AUTO2_JUDGE AGREES' or 'AUTO2_JUDGE DIFFERS'; for each
BR it also prints the G6 board window beside the chip's, for comparison (not judged).
"""
import json
import os
import re
import sys

REGS = [0xA5, 0x5A, 0xC3, 0x3C]
ROUND = re.compile(r"AUTO2 BR(\d) k=(\d\d) R: ((?:[0-9a-f]{2} ?){5}) W: ((?:[0-9a-f]{2} ?){5})")
RESULT = re.compile(r"AUTO2 BR(\d) RESULT: ((?:[0-9a-f]{2} ?){10})")
FLIP = re.compile(r"FLIP round (\d\d) armed")
REPEAT = re.compile(r"AUTO2 BR(\d) REPEAT n=(\d+) diff=(\d+) first: ((?:[0-9a-f]{2} ?){10})")


def hexes(s):
    return [int(x, 16) for x in s.split()]


def s8(v):
    return v - 256 if v > 127 else v


def runs_of(bm, n):
    out, cur = [], []
    for k in range(n + 1):
        if k < n and bm >> k & 1:
            cur.append(k)
        elif cur:
            out.append(cur)
            cur = []
    return out


def rule(bm):
    runs = runs_of(bm, 32)
    best = max(runs, key=len) if runs else [16]
    lo_k, hi_k = best[0], best[-1]
    loff, hoff = (lo_k - 16) * 4 - 4, (hi_k - 16) * 4 - 3
    offs = [(k - 16) * 4 for k in range(32)] + [loff + i for i in range(8)] + [hoff + i for i in range(8)]
    c = 0
    for k in range(39, 31, -1):
        if not bm >> k & 1:
            break
        c += 1
    d = 0
    for k in range(40, 48):
        if not bm >> k & 1:
            break
        d += 1
    lo, hi = loff + 8 - c, hoff - 1 + d
    return runs, lo_k, hi_k, offs, lo, hi, (lo + hi) // 2


def judge(br, rounds, res, flip, pred):
    why = []
    if res[0] != 0:
        why.append(f"result byte 0 is {res[0]:02x}")
    if sorted(rounds) != list(range(48)):
        why.append(f"{len(rounds)} rounds in the log, not 48")
    bm = sum(res[1 + i] << (8 * i) for i in range(6))
    for k, (r, w) in sorted(rounds.items()):
        want = [0] + r[1:]
        if k == flip:
            want[1] ^= 1
        if w != want:
            why.append(f"round {k}: wrote {w}, not the bytes read")
        truth = r[1:] == REGS and k != flip
        if bool(bm >> k & 1) != truth:
            why.append(f"round {k}: chip bit {bm >> k & 1}, host read {'right' if r[1:] == REGS else 'wrong'}")
    runs, lo_k, hi_k, offs, lo, hi, off = rule(bm)
    got = (s8(res[7]), s8(res[8]), s8(res[9]))
    if got != (lo, hi, off):
        why.append(f"result lo, hi, offset {got}, the rule gives {(lo, hi, off)}")
    p = pred.get(br)
    if flip is None:
        if len(runs) != 1:
            why.append(f"{len(runs)} passing coarse runs")
        elif p is None:
            why.append(f"no prediction for BR {br}")
        else:
            if abs(lo_k - p["coarse_lo_k"]) > p["tol_k"] or abs(hi_k - p["coarse_hi_k"]) > p["tol_k"]:
                why.append(f"coarse run k {lo_k}..{hi_k}, predicted {p['coarse_lo_k']}..{p['coarse_hi_k']} (+-{p['tol_k']})")
            for name, v in (("lo", got[0]), ("hi", got[1]), ("offset", got[2])):
                if abs(v - p[name]) > p["tol_clk"]:
                    why.append(f"{name} {v:+d}, predicted {p[name]:+d} (+-{p['tol_clk']})")
    else:
        if not (flip in rounds and rounds[flip][0][1:] == REGS and not bm >> flip & 1):
            why.append(f"FLIP round {flip} not caught")
    bits = "".join("1" if bm >> k & 1 else "0" for k in range(48))
    g6 = f"; G6 board window {p['g6_lo']:+d} to {p['g6_hi']:+d}" if p and "g6_lo" in p else ""
    desc = (f"BR {br}{' FLIP ' + str(flip) if flip is not None else ''}: bitmap {bits[:32]} {bits[32:40]} {bits[40:]}, "
            f"coarse k {lo_k}..{hi_k}, lo {got[0]:+d}, hi {got[1]:+d}, offset {got[2]:+d} clocks{g6}")
    return why, desc


def main():
    args = sys.argv[1:]
    min_rep = 1000
    if args[:1] == ["--min-repeat"]:
        min_rep, args = int(args[1]), args[2:]
    if not args or len(args) > 2 or any(a.startswith("-") for a in args):
        print(__doc__)      # an option must come first; nothing is ignored silently
        return 2
    pred = json.load(open(args[1] if len(args) > 1 else
                          os.path.join(os.path.dirname(os.path.abspath(__file__)), "prediction_k3b_20261123.json")))
    rounds, flip, runs = {}, None, 0
    ok = True
    last, last_res, last_br = None, None, None
    seen_br, repeated = set(), set()
    for line in open(args[0], encoding="utf-8", errors="replace"):
        if m := FLIP.search(line):
            flip = int(m.group(1))
        elif m := ROUND.search(line):
            rounds[int(m.group(2))] = (hexes(m.group(3)), hexes(m.group(4)))
        elif m := RESULT.search(line):
            br = m.group(1)
            why, desc = judge(br, rounds, hexes(m.group(2)), flip, pred)
            print(("ok    " if not why else "WRONG ") + desc)
            for w in why:
                print("      " + w)
            ok &= not why
            runs += 1
            rounds, flip, last, last_res, last_br = {}, None, desc, hexes(m.group(2)), br
            seen_br.add(br)
        elif m := REPEAT.search(line):
            same = last is not None and m.group(1) == last_br and hexes(m.group(4)) == last_res
            good = m.group(3) == "0" and same
            print(("ok    " if good else "WRONG ") + f"BR {m.group(1)} repeat: {m.group(2)} result reads, "
                  f"{m.group(3)} different" + ("" if same else " (no RESULT of this BR before it, or other first bytes)"))
            ok &= good
            if good and int(m.group(2)) >= min_rep:
                repeated.add(m.group(1))
    if runs == 0:
        print("no RESULT line")
        ok = False
    for br in sorted(seen_br - repeated):
        print(f"WRONG BR {br}: no REPEAT line with n >= {min_rep} and diff=0")
        ok = False
    print("AUTO2_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
