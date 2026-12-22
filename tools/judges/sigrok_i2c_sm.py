#!/usr/bin/env python3
# i2c_sm: tools/specgen.py 가 사양표 spec/i2c_sm.json 에서 생성한 sigrok 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/i2c_sm.json (sha256 421e7deae2f99a29) by tools/specgen.py; docs/spec_tables.md.
I2C Standard-mode (Sm, fSCL up to 100 kHz). Source: NXP UM10204, I2C-bus specification and user manual, Rev. 7.0, 1 October 2021.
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

TABLE = 'i2c_sm'
TABLE_SHA256 = '421e7deae2f99a29a5d0d3c023b1195081bf444631b115df83d7021cc8a8e95d'
PINS = (0, 1)   # scl, sda
TIME_RULES = [
    (1, 'tLOW', 'min', 4700, ('SCL_FALL',), 'SCL_RISE', 'busy', (), ()),   # Table 11, tLOW
    (2, 'tHIGH', 'min', 4000, ('SCL_RISE',), 'SCL_FALL', 'busy', (), ('START', 'SR')),   # Table 11, tHIGH
    (3, 'tSU;DAT', 'min', 250, ('SDA_LOW',), 'SCL_RISE', 'busy', ('SCL_FALL',), ()),   # Table 11, tSU;DAT; 3.1.3
    (6, 'tHD;STA', 'min', 4000, ('START', 'SR'), 'SCL_FALL', None, ('SCL_FALL',), ()),   # Table 11, tHD;STA
    (7, 'tSU;STA', 'min', 4700, ('SCL_RISE',), 'SR', None, (), ()),   # Table 11, tSU;STA
    (8, 'tSU;STO', 'min', 4000, ('SCL_RISE',), 'STOP', 'busy', (), ()),   # Table 11, tSU;STO
    (9, 'tBUF', 'min', 4700, ('STOP',), 'START', None, (), ()),   # Table 11, tBUF
    (10, 'tVD;DAT', 'max', 3450, ('SCL_FALL',), 'SDA_LOW', 'busy', (), ()),   # Table 11, tVD;DAT and tVD;ACK, note [3]
    (11, 'fSCL', 'min', 10000, ('SCL_RISE',), 'SCL_RISE', 'busy', ('START', 'SR'), ()),   # Table 11, fSCL
]
ORDER_RULES = [
    (4, 'byte_break', ('SR', 'STOP'), 'in_byte'),   # 3.1.4, 3.1.5
]
COUNT_RULES = [
    (5, 'sda_twice', 'SDA_HIGH', 1, ('SCL_RISE', 'STOP')),   # 3.1.3, 3.1.4
]
MUT_AFTER = False
MUT_MAX = False

def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of SCL/SDA.
    START, repeated START and STOP are those of sigrok's i2c decoder, and those it does not
    look for are added from the VCD: libsigrokdecode 0.5.3 i2c/pd.py waits only for an SCL
    rise while it collects an address byte and the acknowledge bit (states FIND ADDRESS and
    FIND ACK), so a START or STOP there is not reported (docs/spec_tables.md, found by this
    cross-check). The SCL falls, the SDA changes in a LOW and the pulses of a byte come from
    the VCD; the decoder's ACK/NACK give the byte count it sees."""
    unit, ch, end = read_vcd(vcd)
    scl, sda = PINS
    ann = decode(vcd, f"i2c:scl=p{scl}:sda=p{sda}", "i2c=start:repeat-start:stop:ack:nack:bit")
    rises, falls = changes(ch, scl)
    rise_s, fall_s = set(rises), set(falls)
    sda_seq = ch.get(sda, [(0, 1)])
    dec = {s: {"Start": "START", "Start repeat": "SR", "Stop": "STOP"}[x]
           for s, _, x in ann if x in ("Start", "Start repeat", "Stop")}
    acks = sorted(s for s, _, x in ann if x in ("ACK", "NACK"))
    RANK = {"SCL_FALL": 0, "SDA_LOW": 1, "SCL_RISE": 2, "SDA_HIGH": 3, "START": 4, "SR": 4, "STOP": 4}
    keys = {k: [] for k in RANK}
    for s in rises:
        keys["SCL_RISE"].append((s, RANK["SCL_RISE"]))
    for s in falls:
        keys["SCL_FALL"].append((s, RANK["SCL_FALL"]))
    busy, added, cond = False, 0, []
    for s, lv in sda_seq[1:]:
        if s not in rise_s and s not in fall_s and level_at(ch, scl, s) == 1:
            n = "STOP" if lv else ("SR" if busy else "START")
            if s not in dec:
                added += 1
            cond.append((s, n))
            keys["SDA_HIGH"].append((s, RANK["SDA_HIGH"]))
            keys[n].append((s, RANK[n]))
            busy = not lv
        else:
            keys["SDA_LOW"].append((s, RANK["SDA_LOW"]))
    for k in keys:
        keys[k].sort()
    busy_iv, b0 = [], None
    for s, n in cond:
        if n in ("START", "SR") and b0 is None:
            b0 = s
        elif n == "STOP" and b0 is not None:
            busy_iv.append((b0, s))
            b0 = None
    if b0 is not None:
        busy_iv.append((b0, end + 1))

    def busy_at(key):
        """Between a START (or Sr) and the STOP after it, the STOP itself included."""
        return any((a, RANK["START"]) < key <= (b, RANK["STOP"]) for a, b in busy_iv)

    def pulses(key):
        """SCL falls since the byte began (the first fall after the START or Sr, then every
        ninth); None before that first fall."""
        st = latest(sorted(keys["START"] + keys["SR"]), key)
        if st is None:
            return None
        fl = [f for f in keys["SCL_FALL"] if st < f < key]
        if not fl:
            return None
        return (len(fl) - 1) % 9

    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
            if when == "busy" and not busy_at(key):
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
                p = pulses(key)
                if forbid == "in_byte" and busy_at(key) and p is not None and 1 <= p <= 8:
                    out.append((code, rid, key[0] * unit, p, key))
    for r in COUNT_RULES:
        code, rid, event, mx, reset = r
        rs = sorted(k for e in reset for k in keys[e])
        ks = keys[event]
        for i, key in enumerate(ks):
            z = latest(rs, key)
            n = sum(1 for k in ks[:i + 1] if z is None or k > z)
            if n > mx:
                out.append((code, rid, key[0] * unit, n, key))
    out.sort(key=lambda x: x[4])
    n_bytes = 0
    for a, b in busy_iv:
        st = [k for k in keys["SCL_FALL"] if (a, 0) < k < (b, RANK["STOP"])]
        n_bytes += max(0, len(st) - 1) // 9
    return [list(x[:4]) for x in out], {"bytes": n_bytes, "starts": len(keys["START"]) + len(keys["SR"]),
                                         "decoder_bytes": len(acks), "conditions_added": added}


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} file.vcd")
    v, c = judge(sys.argv[1])
    print(json.dumps({"table": TABLE, "violations": v, "counts": c}))


if __name__ == "__main__":
    main()
