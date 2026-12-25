#!/usr/bin/env python3
# PMOD 핀마다 설정이 들어 있는 구성 워드와, 이 FPGA 에서 0 을 쓰고 되읽었을 때 1 로 나온 비트를 대조하는 도구
"""usage: python3 -I pin_config.py            (reads drive/ beside it)
   drive/pin_words.tsv       which word of the configuration holds the settings of each pin
   drive/readback_r4c192.tsv what this FPGA read back from those words after a bit with nothing in it (three times, 2026-12-22)
   drive/drive_bits.tsv      which bits change when only DRIVE or SLEW of one pin changes (drive/run.tcl, drive/drive_bits.py)"""
import csv, os
D = os.path.dirname(os.path.abspath(__file__)) + "/drive/"
rows = lambda f: list(csv.DictReader((l for l in open(D + f, encoding="utf8") if l[0] != "#"), delimiter="\t"))
rb = {(int(r["minor"]), int(r["word"])): int(r["read_1_in_all_three"], 16) for r in rows("readback_r4c192.tsv")}
print("pin     word  bits of the word that read 1 after 0 was written (minor 0, minor 1), of 32")
for r in rows("pin_words.tsv"):
    w = int(r["word"]); n = [bin(rb.get((m, w), 0)).count("1") for m in (0, 1)]
    print("%-7s %4d  %2d %2d%s" % (r["pin"], w, *n, {"J55-6": "   USB D-", "J87-6": "   USB D+"}.get(r["pin"], "")))
bits = {}
for r in rows("drive_bits.tsv"):
    if r["word"] not in ("45", "46"):
        bits.setdefault(r["pin"], {})[int(r["minor"]), int(r["word"]), int(r["bit"])] = int(r["base"])
for pin, name in (("J6", "J55-6, USB D-"), ("M8", "J87-6, USB D+")):
    b = bits.get(pin, {}); one = [k for k in b if rb.get(k[:2], 0) >> k[2] & 1]; wrong = [k for k in one if b[k] == 0]
    print("%s: DRIVE and SLEW are set by %d bits in words %s; %d of them read 1 after 0 was written, and %d of these should be 0 with DRIVE 8, SLEW SLOW"
          % (name, len(b), " ".join(sorted({str(k[1]) for k in b}, key=int)), len(one), len(wrong)))
