#!/usr/bin/env python3
# G474 VCP 기록(main_autooff.c 출력)에서 칩이 쌓은 비트맵과 고른 N 을 꺼내 예측과 host 가 실제로 읽은 값에 대조하는 K3 판정 도구(누구나 다시 계산 가능)
"""usage: python3 judge_auto.py [--min-repeat N] <vcp log> [<prediction.json>]

The log is what ../g474_spi_master/main_autooff.c prints: per command '6' or '7' the lines
'AUTO BR<b> k=<kk> R: <5 bytes> W: <5 bytes>' (what the G474 read in round k and wrote
back) and 'AUTO BR<b> RESULT: <6 bytes>' (the result read: command-byte answer, bitmap
bytes 0 to 3, N); a 'FLIP round <kk> armed' line before a command marks the control;
'AUTO BR<b> REPEAT n=<n> diff=<d> first: <6 bytes>' lines, when present (command 'R'), are
repeated result reads of the command before them. Other text is
ignored, so a log with a prefix per line (the simulation's) reads the same.

Per command (a RESULT line closes it) the run agrees when
  (a) the result's first byte is 00 and every W is 00 and the four bytes of its R (with the
      one bit of a FLIP round changed);
  (b) the chip's bitmap is the host's truth: bit k is 1 exactly when R of round k is
      A5 5A C3 3C and k is not the FLIP round;
  (c) the passing rounds are one run, and N is its middle, start + (length - 1) // 2;
  (d) without FLIP: each end of the run lies within tol_k of the prediction, and N within
      tol_n; with FLIP: the FLIP round is a passing read that the chip marked failed;
  (e) its REPEAT line, if any, is of the same BR, has diff=0 and the same first bytes as its
      RESULT.
And over the whole log: every BR with a command has at least one REPEAT line with
n >= --min-repeat (default 1000, the plan's judgement; the simulation's log has n=20).
Prints one line per command and 'AUTO_JUDGE AGREES' or 'AUTO_JUDGE DIFFERS'.
"""
import json
import os
import re
import sys

REGS = [0xA5, 0x5A, 0xC3, 0x3C]
ROUND = re.compile(r"AUTO BR(\d) k=(\d\d) R: ((?:[0-9a-f]{2} ?){5}) W: ((?:[0-9a-f]{2} ?){5})")
RESULT = re.compile(r"AUTO BR(\d) RESULT: ((?:[0-9a-f]{2} ?){6})")
FLIP = re.compile(r"FLIP round (\d\d) armed")
REPEAT = re.compile(r"AUTO BR(\d) REPEAT n=(\d+) diff=(\d+) first: ((?:[0-9a-f]{2} ?){6})")


def hexes(s):
    return [int(x, 16) for x in s.split()]


def judge(br, rounds, res, flip, pred):
    why = []
    if res[0] != 0:
        why.append(f"result byte 0 is {res[0]:02x}")
    if sorted(rounds) != list(range(32)):
        why.append(f"{len(rounds)} rounds in the log, not 32")
    bm = res[1] | res[2] << 8 | res[3] << 16 | res[4] << 24
    n = res[5]
    for k, (r, w) in sorted(rounds.items()):
        want = [0] + r[1:]
        if k == flip:
            want[1] ^= 1
        if w != want:
            why.append(f"round {k}: wrote {w}, not the bytes read")
        truth = r[1:] == REGS and k != flip
        if bool(bm >> k & 1) != truth:
            why.append(f"round {k}: chip bit {bm >> k & 1}, host read {'right' if r[1:] == REGS else 'wrong'}")
    ks = [k for k in range(32) if bm >> k & 1]
    runs, cur = [], []
    for k in range(33):
        if k < 32 and bm >> k & 1:
            cur.append(k)
        elif cur:
            runs.append(cur)
            cur = []
    best = max(runs, key=len) if runs else []      # max keeps the first of equal runs
    mid = best[0] + (len(best) - 1) // 2 if best else 16
    if n != mid:
        why.append(f"N {n} is not the middle {mid} of the longest run")
    p = pred.get(br)
    if flip is None:
        if len(runs) != 1:
            why.append(f"{len(runs)} passing runs")
        elif p is None:
            why.append(f"no prediction for BR {br}")
        else:
            if abs(best[0] - p["pass_lo_k"]) > p["tol_k"] or abs(best[-1] - p["pass_hi_k"]) > p["tol_k"]:
                why.append(f"run k {best[0]}..{best[-1]}, predicted {p['pass_lo_k']}..{p['pass_hi_k']} "
                           f"(+-{p['tol_k']})")
            if abs(n - p["n"]) > p["tol_n"]:
                why.append(f"N {n}, predicted {p['n']} (+-{p['tol_n']})")
    else:
        if not (flip in rounds and rounds[flip][0][1:] == REGS and not bm >> flip & 1):
            why.append(f"FLIP round {flip} not caught")
    span = f"k {best[0]}..{best[-1]} (off {(best[0] - 16) * 4:+d} to {(best[-1] - 16) * 4:+d})" if best else "none"
    return why, f"BR {br}{' FLIP ' + str(flip) if flip is not None else ''}: bitmap " \
        f"{''.join('1' if bm >> k & 1 else '0' for k in range(32))}, pass {span}, {len(ks)} rounds, N {n} " \
        f"(off {(n - 16) * 4:+d})"


def main():
    args = sys.argv[1:]
    min_rep = 1000
    if args[:1] == ["--min-repeat"]:
        min_rep, args = int(args[1]), args[2:]
    if not args or len(args) > 2 or any(a.startswith("-") for a in args):
        print(__doc__)      # an option must come first; nothing is ignored silently
        return 2
    pred = json.load(open(args[1] if len(args) > 1 else
                          os.path.join(os.path.dirname(os.path.abspath(__file__)), "prediction_k3_20261123.json")))
    seen_br, repeated = set(), set()
    last_br = None
    rounds, flip, runs = {}, None, 0
    ok = True
    last, last_res = None, None
    for line in open(args[0], encoding="utf-8", errors="replace"):
        if m := FLIP.search(line):
            flip = int(m.group(1))
        elif m := ROUND.search(line):
            rounds[int(m.group(2))] = (hexes(m.group(3)), hexes(m.group(4)))
        elif m := RESULT.search(line):
            br = m.group(1)
            rr = {k: v[0] for k, v in rounds.items()}
            ww = {k: v[1] for k, v in rounds.items()}
            why, desc = judge(br, {k: (rr[k], ww[k]) for k in rr}, hexes(m.group(2)), flip, pred)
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
    print("AUTO_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
