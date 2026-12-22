#!/usr/bin/env python3
# 슬롯 단위 레벨표로 적은 단선 송신 프로토콜(펄스 폭, 펄스 간격, Manchester)을 칩 펌웨어(.pe)로 만드는 생성기
# SPDX-License-Identifier: Apache-2.0
"""Usage: pegen.py spec.json [-o out.pe]

A spec describes a one-line transmit protocol as levels on a slot grid:
  name        text for the header comment
  pin         protocol pin 0 to 7
  slot_ticks  slot length in ticks (1 tick = 40 ns), 2 to 65535
  idle        line level between frames, 0 or 1
  drive       "push" (high/low) or "od" (release for 1, low for 0)
  order       "msb" or "lsb": bit order inside each byte
  zero, one   the levels of one 0 bit and one 1 bit, one entry per slot
  preamble    levels sent before the first bit of a frame (may be empty)
  postamble   levels sent after the last bit (may be empty)
  gap_ticks   idle time after a frame before the chip answers (0 to 2^24)
The generated firmware runs on hart 0. The host sends n (1 to 128) and n bytes; the
bytes go to the frame buffer first, then the frame is sent with every level change on
the slot grid (twait), and the chip answers n after the gap.

Every slot is "twait; level" so each change sits one tick after a slot boundary. The
slots shared by the start of both symbols are sent before the branch on the bit; the
bit test, the loop counters and the next byte load run inside the last slot of a
symbol, so that slot must be longer than that code (checked below).
"""
import argparse
import json
import sys

# Ticks spent in the last slot of a symbol before the next twait, worst case: jmp,
# djnz, djnz, ld, addi, ldi and, when no slot is shared, shl and jc.
LAST_SLOT_CODE = 6
BRANCH_CODE = 2


def common_prefix(a, b):
    n = 0
    while n < len(a) and n < len(b) and a[n] == b[n]:
        n += 1
    return n


def level_op(level, pin, drive):
    if level:
        return f"rel {pin}" if drive == "od" else f"high {pin}"
    return f"low {pin}"


def slots(levels, pin, drive, known=None, comment=""):
    """twait + level for each slot. The op is left out when the level is already known
    to be on the line. Returns (lines, last known level)."""
    out = []
    for i, lv in enumerate(levels):
        out.append("        twait")
        if lv != known:
            out.append(f"        {level_op(lv, pin, drive)}" + (f"    ; {comment}" if comment and i == 0 else ""))
        known = lv
    return out, known


def generate(spec):
    pin, drive, s = spec["pin"], spec.get("drive", "push"), spec["slot_ticks"]
    zero, one = list(spec["zero"]), list(spec["one"])
    pre, post = list(spec.get("preamble", [])), list(spec.get("postamble", []))
    idle, gap = spec["idle"], spec.get("gap_ticks", 0)
    assert 0 <= pin <= 7 and drive in ("push", "od") and spec["order"] in ("msb", "lsb")
    assert 2 <= s <= 0xFFFF, "slot_ticks"
    assert zero and one and zero != one, "symbols"
    assert all(v in (0, 1) for v in zero + one + pre + post + [idle])
    k = common_prefix(zero, one)
    for name, sym in (("zero", zero), ("one", one)):
        need = LAST_SLOT_CODE + (BRANCH_CODE if k == 0 else 0)
        last_free = s
        if k == len(sym):  # the branch also runs in this slot
            need += BRANCH_CODE
        if last_free <= need:
            sys.exit(f"pegen: slot of {s} ticks too short for the code in the last slot of '{name}' "
                     f"({need} ticks)")
    shift = "shl r0" if spec["order"] == "msb" else "shr r0"
    L = [f"; {spec['name']}: pegen.py 로 레벨표에서 생성한 단선 송신 펌웨어",
         f"; slot {s} ticks ({s * 40} ns), idle {idle}, {spec['order']} first, drive {drive}",
         f"; zero {zero}  one {one}  preamble {len(pre)} slots  postamble {len(post)} slots  gap {gap} ticks",
         "; Host: n (1 to 128), then n bytes; the chip answers n after the frame and the gap.",
         f".equ PIN, {pin}",
         f"        {level_op(idle, pin, drive)}",
         f"        ldi r6, {s >> 8}",
         f"        ldi r7, {s & 0xFF}",
         "cmd:    rxb r3",
         "        test r3, r3",
         "        jz cmd",
         "        mov r4, r3",
         "        ldi r2, 0x20",
         "fill:   rxb r0",
         "        st r0, [r2]",
         "        addi r2, 1",
         "        djnz r3, fill",
         "        mov r3, r4",
         "        ldi r2, 0x20",
         "        tsetr r6, r7"]
    lines, known = slots(pre, pin, drive, None, "preamble")
    L += lines
    L += ["byte:   ld r0, [r2]",
          "        addi r2, 1",
          "        ldi r1, 8",
          "bit:"]
    lines, known = slots(zero[:k], pin, drive, None)
    L += lines
    L += [f"        {shift}", "        jc one"]
    lines, _ = slots(zero[k:], pin, drive, known)
    L += lines + ["        jmp nxt", "one:"]
    lines, _ = slots(one[k:], pin, drive, known)
    L += lines
    L += ["nxt:    djnz r1, bit",
          "        djnz r3, byte"]
    lines, _ = slots(post, pin, drive, None, "postamble")
    L += lines
    L += ["        twait", f"        {level_op(idle, pin, drive)}"]
    if gap:
        n = -(-gap // 0xFFFF)
        chunk = -(-gap // n)
        L += [f"        ldi r5, {chunk >> 8}", f"        ldi r1, {chunk & 0xFF}", "        tsetr r5, r1"]
        L += ["        twait"] * n
    L += ["        txb r4", "        jmp cmd"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    with open(a.spec, encoding="utf8") as f:
        text = generate(json.load(f))
    if a.output:
        with open(a.output, "w", encoding="utf8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
