#!/usr/bin/env python3
# spi_mode1: tools/specgen.py 가 사양표 spec/spi_mode1.json 에서 생성한 sigrok 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/spi_mode1.json (sha256 7ca2ededdbfd7e0a) by tools/specgen.py; docs/spec_tables.md.
SPI mode 1 (CPOL 0, CPHA 1), SCK up to 100 kHz. Source: NXP MC9S12XDP512 Data Sheet Rev. 2.21, chapter 12, Serial Peripheral Interface (S12SPIV4).
"""

import bisect
import json
import os
import re
import subprocess
import sys

SIGROK = os.environ.get("SIGROK_CLI", "sigrok-cli")


def read_vcd(path):
    """1-bit wires p0..p7 of a VCD: (unit ns, {pin: [(sample, level), ...]}, last sample).
    A sample is one VCD time step from the first time stamp, as sigrok numbers them."""
    ids, unit, t, first, ch = {}, 1.0, 0, None, {}
    with open(path) as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "$timescale":
                m = re.search(r"(\d+)\s*(ns|us|ps)", line)
                unit = int(m.group(1)) * {"ns": 1, "us": 1000, "ps": 0.001}[m.group(2)]
            elif w[0] == "$var" and w[4].startswith("p"):
                ids[w[3]] = int(w[4][1:])
            elif w[0][0] == "#":
                t = int(w[0][1:])
                if first is None:
                    first = t
            elif w[0][0] in "01" and w[0][1:] in ids:
                p = ids[w[0][1:]]
                lv = int(w[0][0])
                s = ch.setdefault(p, [])
                if not s or s[-1][1] != lv:
                    s.append((t - first, lv))
    return unit, ch, t - (first or 0)


def changes(ch, pin):
    """(rises, falls) sample lists of one pin (the first entry is the initial level)."""
    seq = ch.get(pin, [(0, 1)])
    return [s for s, v in seq[1:] if v == 1], [s for s, v in seq[1:] if v == 0]


def level_at(ch, pin, s):
    seq = ch.get(pin, [(0, 1)])
    i = bisect.bisect_right([x for x, _ in seq], s) - 1
    return seq[max(i, 0)][1]


def decode(vcd, pd, ann):
    """sigrok-cli annotations [(start sample, end sample, text)] of decoder stack pd."""
    cmd = [SIGROK, "-i", vcd, "-I", "vcd", "-P", pd, "-A", ann, "--protocol-decoder-samplenum"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"sigrok-cli failed: {r.stderr.strip()}")
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"(\d+)-(\d+) \S+: (.*)", line)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), m.group(3).strip()))
    return out


def latest(arr, key):
    """Index into arr (sorted keys) of the last element < key, or None."""
    i = bisect.bisect_left(arr, key) - 1
    return arr[i] if i >= 0 else None

TABLE = 'spi_mode1'
TABLE_SHA256 = '7ca2ededdbfd7e0acf0a745a300540ff6d039f2ba8dec4ac1a867f2065bba6d5'
PINS = (0, 1, 2, 3)   # cs, sck, mosi, miso
CPOL, CPHA = 0, 1
EDGE_FIRST = False
TIME_RULES = [
    (1, 't_lead', 'min', 5000, ('CS_FALL',), 'SCK_EDGE', None, ('SCK_EDGE',), ()),   # 12.4.3.3, Figure 12-12 (tL, minimum 1/2 SCK)
    (2, 't_trail', 'min', 5000, ('SCK_EDGE',), 'CS_RISE', None, ('CS_FALL',), ()),   # 12.4.3.3, Figure 12-12 (tT, minimum 1/2 SCK)
    (3, 't_idle', 'min', 5000, ('CS_RISE',), 'CS_FALL', None, (), ()),   # 12.4.3.3, Figure 12-12 (tI, minimum 1/2 SCK: minimum SS high time)
    (4, 'sck_half', 'min', 5000, ('SCK_EDGE',), 'SCK_EDGE', 'frame', ('CS_FALL',), ()),   # 12.4.3.3, Figure 12-12 (one bit per SCK cycle); fSCK up to 100 kHz is this table's device class
    (5, 't_su', 'min', 2500, ('DATA',), 'LATCH', 'frame', ('SCK_EDGE', 'CS_FALL'), ()),   # 12.4.3.3 (even edges latch); the 1/4 SCK period is this table's choice (the chapter gives no number)
]
ORDER_RULES = [
    (6, 'data_hold', ('DATA',), 'latch_phase'),   # 12.4.3.3: data is latched on even numbered edges and shifted on odd numbered edges
    (7, 'cpol_idle', ('CS_FALL', 'CS_RISE'), 'sck_active'),   # 12.4.3.1; Figure 12-12 (SCK at its CPOL level outside a transfer)
    (8, 'partial_byte', ('CS_RISE',), 'partial'),   # 12.4.3.3: a transfer is 16 SCK edges
]
COUNT_RULES = [
]
MUT_AFTER = False
MUT_MAX = False

def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of SS, SCK, MOSI and
    MISO. The latching edges are where sigrok's spi decoder (told CPOL and CPHA) sampled
    a bit; SS changes, the other SCK edges and the data changes come from the VCD."""
    unit, ch, end = read_vcd(vcd)
    cs, sck, mosi, miso = PINS
    ann = decode(vcd, f"spi:cs=p{cs}:clk=p{sck}:mosi=p{mosi}:miso=p{miso}:cpol={CPOL}:cpha={CPHA}",
                 "spi=mosi-bits:mosi-data:warnings")
    latch_s = sorted({s for s, _, x in ann if x in ("0", "1")})
    cs_r, cs_f = changes(ch, cs)
    k_r, k_f = changes(ch, sck)
    sck_all = sorted(k_r + k_f)
    data = sorted({s for p in (mosi, miso) for s, _ in ch.get(p, [(0, 1)])[1:]})

    def in_frame(s):                       # SS low just after sample s
        return level_at(ch, cs, s) == 0

    # ranks within one sample: SS fall, data before a latching edge, the edge, data after
    # a shifting edge, SS rise
    RANK = {"CS_FALL": 0, "DATA_L": 1, "LATCH": 2, "SHIFT": 2, "SCK_EDGE": 3, "DATA_S": 4, "CS_RISE": 5}
    if EDGE_FIRST:
        RANK.update({"SCK_EDGE": 2, "LATCH": 3, "SHIFT": 3})
    keys = {k: [] for k in ("CS_FALL", "CS_RISE", "SCK_EDGE", "LATCH", "SHIFT", "DATA")}
    for s in cs_f:
        keys["CS_FALL"].append((s, RANK["CS_FALL"]))
    for s in cs_r:
        keys["CS_RISE"].append((s, RANK["CS_RISE"]))
    latch_set = set(latch_s)
    for s in sck_all:
        if level_at(ch, cs, s) == 0 and s not in cs_r:
            keys["SCK_EDGE"].append((s, RANK["SCK_EDGE"]))
            keys["LATCH" if s in latch_set else "SHIFT"].append((s, RANK["LATCH"]))
    sck_set = set(sck_all)
    for s in data:
        if level_at(ch, cs, s) == 0 and s not in cs_r:
            r = RANK["DATA_L"] if s in latch_set else (RANK["DATA_S"] if s in sck_set else RANK["DATA_L"])
            keys["DATA"].append((s, r))
    for k in keys:
        keys[k].sort()

    def frame_of(key):
        """(SS fall, SS rise) keys around key, or None."""
        f = latest(keys["CS_FALL"], (key[0], key[1] + 1))
        if f is None:
            return None
        r = latest(keys["CS_RISE"], key)
        if r is not None and r > f:
            return None
        return f

    def edges_in(f, key):
        return sum(1 for k in keys["SCK_EDGE"] if f < k < key)

    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
            if when == "frame" and frame_of(key) is None:
                continue
            f = latest(fr, key)
            if f is None:
                continue
            if any((latest(keys[a], key) or (-1, 0)) > f for a in after) and not MUT_AFTER:
                continue
            if any((latest(keys[u], key) or (-1, 0)) > f for u in unless):
                continue
            d = (key[0] - f[0]) * unit
            if (d < ns) if (kind == "min" or MUT_MAX) else (d > ns):
                out.append((code, rid, key[0] * unit, d, key))
    for r in ORDER_RULES:
        code, rid, events, forbid = r
        for e in events:
            for key in keys[e]:
                if forbid == "latch_phase":
                    last_edge = latest(keys["SCK_EDGE"], key)
                    f = frame_of(key)
                    if f is not None and last_edge is not None and last_edge > f and \
                            last_edge[0] in latch_set:
                        out.append((code, rid, key[0] * unit, edges_in(f, key), key))
                elif forbid == "sck_active":
                    lv = level_at(ch, sck, key[0])
                    if lv != CPOL:
                        out.append((code, rid, key[0] * unit, lv, key))
                elif forbid == "partial":
                    f = latest(keys["CS_FALL"], key)
                    n = edges_in(f, key) if f is not None else 0
                    words = sum(1 for s, _, x in ann if x not in ("0", "1") and f is not None
                                and f[0] <= s <= key[0] and re.fullmatch(r"[0-9A-F]{2}", x))
                    if n != 16 * words:
                        out.append((code, rid, key[0] * unit, n, key))
    out.sort(key=lambda x: x[4])
    return [list(x[:4]) for x in out], {"transfers": len(keys["CS_RISE"])}


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} file.vcd")
    v, c = judge(sys.argv[1])
    print(json.dumps({"table": TABLE, "violations": v, "counts": c}))


if __name__ == "__main__":
    main()
