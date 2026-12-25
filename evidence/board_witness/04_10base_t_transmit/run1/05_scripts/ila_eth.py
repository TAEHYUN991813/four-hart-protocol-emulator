#!/usr/bin/env python3
# PB 10BASE-T 송신 내부 ILA 판정기: ILA CSV(50 MHz 표본)의 uio_out[4] TD+, [5] TD- 를 Manchester 로 풀어 예상 선 바이트(eth_image.json)와 대조하고, TD- = not TD+, TP_IDL 길이, 링크 펄스 폭을 보는 도구
"""usage: ila_eth.py <csv> <dir with ila_csv.py> <eth_image.json> frames <frame name> | pulses
A bit cell is 100 ns = 5 samples, a half 2.5 samples; the chip's edges are on a 50 ns grid, sampled at 20 ns, so an
interval is 2 or 3 samples (half) or 5 (whole, +-1). Bits are read at the middle edges (IEEE 802.3 7.3.1.1: the second
half is the bit); the polarity is taken from the preamble (0x55, LSB first: 1, 0, 1, ...)."""
import json, sys
sys.path.insert(0, sys.argv[2])
from ila_csv import load, column  # noqa: E402
h, rows = load(sys.argv[1])
uo = [int(r[column(h, "uio_out", 8)], 16) for r in rows]
tp = [(v >> 4) & 1 for v in uo]; tn = [(v >> 5) & 1 for v in uo]
im = json.load(open(sys.argv[3])); mode = sys.argv[4]
edges = [k for k in range(1, len(tp)) if tp[k] != tp[k - 1]]
ok = True
if mode == "pulses":
    runs, k = [], 0
    while k < len(tp):
        if tp[k]:
            j = k
            while j < len(tp) and tp[j]:
                j += 1
            runs.append((k, j - k)); k = j
        else:
            k += 1
    neg = sum(1 for a, b in zip(tp, tn) if a and b)
    good = len(runs) >= 1 and all(4 <= w <= 6 for _, w in runs) and neg == 0
    print("%s link pulses in the window: %d, widths (samples) %s (want 5 +-1 = 100 ns), TD- high while TD+ high %d" % (
        "ok   " if good else "WRONG", len(runs), [w for _, w in runs][:8], neg))
    print("ILA_ETH", "AGREES" if good else "DIFFERS"); sys.exit(0 if good else 1)
want = bytes.fromhex(next(f["wire"] for f in im["frames"] if f["name"] == sys.argv[5]))
if not edges:
    print("WRONG no edge on TD+"); print("ILA_ETH DIFFERS"); sys.exit(1)
# decode from a start edge taken as the middle of the first bit; the first edge is a middle edge when the line idles
# at the first half's level, otherwise it is the frame start and the second edge is the first middle edge
def decode(start):
    mids, k = [edges[start]], start
    while k + 1 < len(edges):
        gap = edges[k + 1] - edges[k]
        if gap <= 3:                    # a half: a boundary edge, then the next middle edge
            if k + 2 < len(edges) and edges[k + 2] - edges[k + 1] <= 3:
                mids.append(edges[k + 2]); k += 2
            else:
                break
        elif gap <= 6:                  # a whole cell: the next middle edge
            mids.append(edges[k + 1]); k += 1
        else:
            break
    return mids
def to_bytes(b):
    return bytes(sum(b[i + j] << j for j in range(8)) for i in range(0, len(b) - len(b) % 8, 8))
best = None
for start in (0, 1):
    if start >= len(edges):
        continue
    m = decode(start)
    for inv in (False, True):
        bt = [(1 - tp[x]) if inv else tp[x] for x in m]
        g = to_bytes(bt)
        score = (g[:1] == b"\x55", len(g))
        if best is None or score > best[0]:
            best = (score, m, bt, g, "inverted" if inv else "as read", start)
_, mids, bits, got, pol, start = best
pol = "%s, start edge %d" % (pol, start)
# 802.3 7.3.1.1: the second half of a cell is the bit on TD+, so only the "as read" reading is correct; an inverted
# reading decodes to the right bytes only by flipping every bit, which a NIC would not do
match = got[:len(want)] == want and pol.startswith("as read")
first_bad = next((i for i in range(min(len(got), len(want))) if got[i] != want[i]), None)
# TD- = not TD+ inside the frame, skipping the sample of each TD+ edge and the one after
a = next((i for i in range(len(tp)) if tp[i] or tn[i]), 0); b = mids[-1] + 3
skip = {e for e in edges} | {e + 1 for e in edges}
comp_bad = sum(1 for i in range(max(a, 0), min(b, len(tp))) if i not in skip and tn[i] == tp[i])
# TP_IDL: the frame ends with TD+ high for the tail (300 ns = 15 samples; 17.5 when the last bit's second half is
# high too), then both 0. Measured as the last high run of TD+ that starts at or after the last middle edge's cell.
last_rise = max([e for e in edges if tp[e] == 1 and e >= mids[-1] - 3] or [mids[-1]])
j = last_rise
while j < len(tp) and tp[j] == 1:
    j += 1
hold = j - last_rise
idle_after = all(tp[i] == 0 and tn[i] == 0 for i in range(j, min(j + 50, len(tp))))
good_tail = 14 <= hold <= 19 and idle_after
ok = match and comp_bad == 0 and good_tail
print("%s frame %s: %d bits decoded (%s polarity), %d bytes, want %d bytes: %s%s" % (
    "ok   " if match else "WRONG", sys.argv[5], len(bits), pol, len(got), len(want), "match" if match else "DIFFER",
    "" if match else " (first differing byte %s: got %s want %s)" % (first_bad, got[first_bad:first_bad + 4].hex() if first_bad is not None else "-", want[first_bad:first_bad + 4].hex() if first_bad is not None else "-")))
print("%s TD- = not TD+ in the frame (edge samples skipped): %d differing samples (want 0)" % ("ok   " if comp_bad == 0 else "WRONG", comp_bad))
print("%s TP_IDL: last TD+ high run %d samples (want 14..19: 300 ns, 350 ns with the last half high), then both 0 for 1 us: %s" % (
    "ok   " if good_tail else "WRONG", hold, idle_after))
print("ILA_ETH", "AGREES" if ok else "DIFFERS"); sys.exit(0 if ok else 1)
