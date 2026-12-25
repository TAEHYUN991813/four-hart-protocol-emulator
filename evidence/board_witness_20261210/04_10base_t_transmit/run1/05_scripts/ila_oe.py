#!/usr/bin/env python3
# ETH-A 비트의 J87-5/7 출력 enable(oe_j87_5, oe_j87_7)이 ILA 창 전체에서 0 인지(preset 7 이 아닐 때 입력인지) 보는 판정기
"""usage: ila_oe.py <csv> <dir with ila_csv.py> [want 0|1]   the probe columns whose name holds 'oe_j87'; with want 0 every
sample must be 0 (preset 0..6, Hermes msg_84a7927df5e5 4: the TD pins are inputs at load, reset and mode changes)."""
import sys
sys.path.insert(0, sys.argv[2])
from ila_csv import load  # noqa: E402
h, rows = load(sys.argv[1]); want = int(sys.argv[3]) if len(sys.argv) > 3 else 0
cols = [i for i, n in enumerate(h) if "oe_j87" in n]
if not cols:
    print("ILA_OE NO_PROBE (columns: %s)" % ", ".join(h)); sys.exit(2)
bad = {h[i]: sum(1 for r in rows if int(r[i], 16) != want) for i in cols}
uio4 = None
ui = [i for i, n in enumerate(h) if n.startswith("uio_out")]
if ui:
    uio4 = sum(1 for r in rows if (int(r[ui[0]], 16) >> 4) & 1)
ok = all(v == 0 for v in bad.values())
print("%s OE probes %s: samples not %d %s over %d samples; uio_out[4] high in %s samples (the chip drives P4 inside the core)" % (
    "ok   " if ok else "WRONG", [h[i] for i in cols], want, bad, len(rows), uio4))
print("ILA_OE", "AGREES" if ok else "DIFFERS"); sys.exit(0 if ok else 1)
