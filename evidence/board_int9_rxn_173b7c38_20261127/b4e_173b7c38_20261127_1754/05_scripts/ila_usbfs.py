#!/usr/bin/env python3
# 묶음 4e ILA CSV(50 MHz 표본, preset 1: pad 5 = J55-4 D+, pad 6 = J55-6 D-)에서 칩이 모는 구간의 J/K/SE0 를 읽어 SYNC(KJKJKJKK), bit 길이(4.17 표본), EOP SE0 길이(170 ns = 8~9 표본), 칩 구동 중 SE1 0 을 판정하는 도구
"""usage: ila_usbfs.py <csv> <dir with ila_csv.py>
Full speed: J = D+ 1 D- 0, K = D+ 0 D- 1, SE0 = both 0, SE1 = both 1 (never valid).
A run of n equal bits lasts n x 83.33 ns = n x 4.167 samples; the chip sends on a 3.33 ns grid (docs/usb_fs.md 1.),
so a run is n x 4.167 +- 1 sample. The ILA samples on one edge of 50 MHz: it sees runs, not the 3.33 ns grid.
11-27 run 1 뒤 수정(sub2, 지휘 요청), 원 판정 DIFFERS 보존(40_BOARD_EVIDENCE_20261119/b4e_03b12aa0_20261127_1254/03_logs/ila_run1.txt):
pe_usb_fs enables the pins with J one clock before the first K (docs/usb_fs.md, src/pe_usb_fs.v; scratch sim 11-27:
J for 2 half clocks = 20 ns = 1 ILA sample). The old SYNC took the first 7 runs including that J run of 0 bits and lost
the final KK. Now the lead before the first K must be J of at most 2 samples, and SYNC is the first 8 bits from the first K.
The turnaround is measured to the first K, as the prediction (test_usb_fs: host SE0-to-J to the chip's first K); the old
value (to the first driven sample) is printed beside it."""
import sys
sys.path.insert(0, sys.argv[2])
from ila_csv import load, column  # noqa: E402
h, rows = load(sys.argv[1])
pin = [int(r[column(h, "pad_in", 8)], 16) for r in rows]
poe = [int(r[column(h, "pad_oe", 8)], 16) for r in rows]
st = ["SE0" if not (v >> 5) & 1 and not (v >> 6) & 1 else "J" if (v >> 5) & 1 and not (v >> 6) & 1 else
      "K" if not (v >> 5) & 1 else "SE1" for v in pin]
drv = [(o >> 5) & 1 and (o >> 6) & 1 for o in poe]
# overlap (director 11-27): while the chip drives D+/D- (pad_oe 5/6), the pads must read what it drives (uio_out bit 0 -> pad 5,
# bit 1 -> pad 6 in preset 1); a pad that reads otherwise is a second driver (the host) on the line. The sample where uio_out
# changes and the one after are skipped (the pad input is up to one sample behind)
uo = [int(r[column(h, "uio_out", 8)], 16) for r in rows]
overlap = 0
for k in range(1, len(rows)):
    if not drv[k] or uo[k] != uo[k - 1] or (k + 1 < len(rows) and uo[k + 1] != uo[k]) or not drv[k - 1]:
        continue
    if ((pin[k] >> 5) & 1) != (uo[k] & 1) or ((pin[k] >> 6) & 1) != ((uo[k] >> 1) & 1):
        overlap += 1
ok = True
spans, i = [], 0
while i < len(drv):                               # spans where the chip drives both lines
    if drv[i]:
        j = i
        while j < len(drv) and drv[j]:
            j += 1
        spans.append((i, j)); i = j
    else:
        i += 1
print("ILA %d samples, chip-driven spans %d" % (len(rows), len(spans)))
if not spans:
    print("ILA_USBFS NO_CHIP_PACKET"); sys.exit(1)
se1 = sum(1 for k in range(len(st)) if drv[k] and st[k] == "SE1")
for n, (a, b) in enumerate(spans[:4]):
    runs, k = [], a
    while k < b:
        m = k
        while m < b and st[m] == st[k]:
            m += 1
        runs.append((st[k], m - k)); k = m
    bits = [(s, round(L / 4.1667)) for s, L in runs]
    fk = next((i for i, (s, _) in enumerate(runs) if s == "K"), len(runs))
    lead = runs[:fk]                                   # the J the unit drives one clock before the first K
    good_lead = all(s == "J" for s, _ in lead) and sum(L for _, L in lead) <= 2
    sync = "".join(s for s, nb in bits[fk:] for _ in range(nb))[:8]  # KJKJKJKK = K J K J K J KK
    good_sync = good_lead and sync == "KJKJKJKK"
    se0 = [L for s, L in runs if s == "SE0"]
    good_eop = bool(se0) and 8 <= se0[-1] <= 9 and runs[-1][0] in ("J", "SE0")
    good_len = all(abs(L - nb * 4.1667) <= 1.01 for (s, L), (_, nb) in zip(runs, bits) if s != "SE0" and nb)
    ok &= good_sync and good_eop and good_len
    print("%s packet %d: samples %d..%d, lead %s, sync %s, EOP SE0 %s samples (want 8..9), runs within n x 4.17 +- 1: %s, first runs %s" % (
        "ok   " if good_sync and good_eop and good_len else "WRONG", n, a, b, lead, sync, se0[-1] if se0 else None, good_len, runs[:10]))
# turnaround before the first chip packet: the host packet's EOP (SE0 then J, not driven by the chip) to the chip's first
# sample, in bit times; prediction (test_usb_fs 10a3853f, usb_fs.pe with FINE_PRE; in the simulation the fine edges are on, on the FPGA dlyr.cal is out of range and they stay off) 4.24..6.12, USB 2.0 TIPD 2 .. TRSPIPD1 6.5
a0 = spans[0][0]
k0 = next((k for k in range(a0, spans[0][1]) if st[k] == "K"), a0)   # the chip's first K
e = a0 - 1
while e >= 0 and st[e] != "SE0":
    e -= 1
if e >= 0:
    turn = (k0 - (e + 1)) / 4.1667
    turn_old = (a0 - (e + 1)) / 4.1667
    good_t = 2.0 - 0.25 <= turn <= 6.5 + 0.25          # +-1 sample at 50 MHz
    ok &= good_t
    if turn < 2.0:
        print("ILA_USBFS_STOP turnaround below 2 bit times (director 11-27)")
    print("%s turnaround host EOP end -> chip first K %.2f bit times (prediction 4.24..6.12, limits 2..6.5, +-0.25 sampling; to the first driven sample %.2f)" % ("ok   " if good_t else "WRONG", turn, turn_old))
else:
    print("note  no host EOP in the pre-trigger window: turnaround not measured")
ok &= se1 == 0 and overlap == 0
print("OVERLAP samples (chip driving, pad not at the chip's value, steady uio_out): %d (want 0)" % overlap)
if overlap:
    print("ILA_USBFS_STOP overlap")
print("SE1 samples while the chip drives: %d (want 0)" % se1)
print("ILA_USBFS", "AGREES" if ok else "DIFFERS")
sys.exit(0 if ok else 1)
