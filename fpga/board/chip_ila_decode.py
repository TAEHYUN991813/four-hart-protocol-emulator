#!/usr/bin/env python3
# chip_ila.tcl 이 저장한 칩 쪽 ILA CSV 에서 SPI device 거래(CS, SCK, MOSI, MISO)를 byte 로 풀고 칩이 MISO 를 언제 바꾸는지 보이는 판독기
# Usage: chip_ila_decode.py <dir with N*.csv> [sck_bit cs_bit mosi_bit miso_bit]
import csv
import glob
import os
import re
import sys

D = sys.argv[1]
SCK, CS, MOSI, MISO = (int(x) for x in sys.argv[2:6]) if len(sys.argv) > 5 else (2, 5, 3, 4)
CLK_NS = 20.0


def load(path):
    rows = list(csv.reader(open(path)))
    head = rows[0]
    ci = {name: i for i, name in enumerate(head)}
    def col(prefix):
        return next(i for name, i in ci.items() if name.startswith(prefix))
    pi, po, pe = col("pin_in"), col("pin_out"), col("pin_oe")
    out = []
    for r in rows[2:]:
        out.append((int(r[pi], 16), int(r[po], 16), int(r[pe], 16)))
    return out


def bit(v, b):
    return (v >> b) & 1


def decode(s):
    txs, cur, prev = [], None, None
    for i, (pin, pout, poe) in enumerate(s):
        cs, sck = bit(pin, CS), bit(pin, SCK)
        if prev is not None:
            pcs, psck = bit(prev[0], CS), bit(prev[0], SCK)
            if pcs == 1 and cs == 0:
                cur = {"t0": i, "mosi": [], "miso": [], "oe": [], "miso_change": []}
            if cur is not None and cs == 0 and psck == 0 and sck == 1:
                cur["mosi"].append(bit(pin, MOSI))
                cur["miso"].append(bit(pin, MISO))
                cur["oe"].append(bit(poe, MISO))
            if cur is not None and cs == 0 and bit(prev[1], MISO) != bit(pout, MISO):
                cur["miso_change"].append(i - cur["t0"])
            if cur is not None and pcs == 0 and cs == 1:
                cur["t1"] = i
                txs.append(cur)
                cur = None
        prev = (pin, pout, poe)
    return txs


def bytes_of(bits):
    return " ".join(f"{int(''.join(map(str, bits[k:k + 8])), 2):02x}" for k in range(0, len(bits) - len(bits) % 8, 8))


for path in sorted(glob.glob(os.path.join(D, "N*.csv")), key=lambda p: int(re.search(r"N(\d+)", p).group(1))):
    s = load(path)
    txs = decode(s)
    print(f"== {os.path.basename(path)}: {len(txs)} transactions in {len(s)} samples ({len(s) * CLK_NS / 1000:.1f} us)")
    last_end = None
    for k, t in enumerate(txs):
        gap = "" if last_end is None else f" gap_before={(t['t0'] - last_end) * CLK_NS / 1000:.2f}us"
        last_end = t.get("t1")
        print(f"  tx{k}: len={(t['t1'] - t['t0']) * CLK_NS / 1000:.2f}us{gap} sck_rises={len(t['mosi'])}"
              f" MOSI[{bytes_of(t['mosi'])}] MISO-pad[{bytes_of(t['miso'])}] oe_at_rise={''.join(map(str, t['oe'][:16]))}..."
              f" miso_changes={len(t['miso_change'])}")
