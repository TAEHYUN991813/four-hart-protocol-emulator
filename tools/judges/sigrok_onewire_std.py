#!/usr/bin/env python3
# onewire_std: tools/specgen.py 가 사양표 spec/onewire_std.json 에서 생성한 sigrok 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/onewire_std.json (sha256 e999e91bcb18181c) by tools/specgen.py; docs/spec_tables.md.
1-Wire standard speed, link layer: reset, presence and time slots on DQ. Source: Maxim DS18B20 data sheet, AC Electrical Characteristics and 1-Wire signaling (Initialization Procedure: Reset and Presence Pulses; Read/Write Time Slots); Maxim application note 126, 1-Wire Communication Through Software (standard speed timing A to J). Editions not recorded, as in docs/onewire.md and docs/ds18b20.md.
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

TABLE = 'onewire_std'
TABLE_SHA256 = 'e999e91bcb18181cfe2b85e4b50b2cee1c069c72ec3898647046044f049af37c'
PIN = 0   # dq
SLOT_LOW_MAX = 120000       # ns: a longer master low is a reset pulse
PRESENCE_WINDOW = 480000   # ns after a reset pulse's rise
TIME_RULES = [
    (1, 'tRSTL', 'min', 480000, ('SLOT_FALL',), 'RST_RISE', None, (), ()),   # DS18B20 AC table, tRSTL (reset time low, 480 us minimum); Initialization Procedure
    (2, 'tPDHIGH_min', 'min', 15000, ('RST_RISE',), 'PD_FALL', None, (), ()),   # DS18B20 AC table, tPDHIGH (presence-detect high, 15 us minimum); Initialization Procedure
    (3, 'tPDHIGH_max', 'max', 60000, ('RST_RISE',), 'PD_FALL', None, (), ()),   # DS18B20 AC table, tPDHIGH (presence-detect high, 60 us maximum); Initialization Procedure
    (4, 'tPDLOW_min', 'min', 60000, ('PD_FALL',), 'PD_RISE', None, (), ()),   # DS18B20 AC table, tPDLOW (presence-detect low, 60 us minimum); Initialization Procedure
    (5, 'tPDLOW_max', 'max', 240000, ('PD_FALL',), 'PD_RISE', None, (), ()),   # DS18B20 AC table, tPDLOW (presence-detect low, 240 us maximum); Initialization Procedure
    (6, 'tRSTH', 'min', 480000, ('RST_RISE',), 'SLOT_FALL', None, (), ()),   # DS18B20 AC table, tRSTH (reset time high, 480 us minimum: the master's receive time after a reset); Initialization Procedure
    (7, 'tSLOT', 'min', 60000, ('SLOT_FALL',), 'SLOT_FALL', None, ('RST_RISE',), ()),   # DS18B20 AC table, tSLOT (time slot, 60 us minimum); Read/Write Time Slots (every slot at least 60 us). Measured fall to fall: the table's choice (see source_note)
    (8, 'tLOW1', 'min', 1000, ('SLOT_FALL',), 'SLOT_RISE', None, (), ()),   # DS18B20 AC table, tLOW1 and tLOWR (write-1 and read low time, 1 us minimum; a write 0, tLOW0, is longer); Read/Write Time Slots
    (9, 'tREC', 'min', 1000, ('RISE',), 'SLOT_FALL', None, ('RST_RISE',), ()),   # DS18B20 AC table, tREC (recovery time, 1 us minimum); Read/Write Time Slots (at least 1 us of recovery between slots)
]
ORDER_RULES = [
]
COUNT_RULES = [
]
MUT_AFTER = False
MUT_MAX = False

def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of DQ. The reset
    and presence pulses are those of sigrok's onewire_link decoder ("Reset", matched by the
    fall at the start of its annotation; "Presence: true", or "Slave presence detected" when
    a low comes before the end of the decoder's presence window, by the reset pulse's rise at
    the start of its annotation, or the presence pulse's own rise when that pulse outlasts
    the decoder's RSTH minimum: onewire_link's pd.py starts it at its "rise" mark), plus
    those the decoder does not report, found in the VCD with the table's
    classification (every master low longer than SLOT_LOW_MAX is a reset pulse, the first
    low that starts within PRESENCE_WINDOW of its rise the presence pulse): the decoder
    works with fixed standard-speed windows of its own, which need not be the table's, for
    example for a reset pulse too short or a presence pulse too late. Every fall and rise
    and every time comes from the VCD. The counts say how many pulses the decoder gave and
    how many were added; "decoder_only" counts decoder resets and presence pulses that the
    table classifies otherwise, "decoder_bits" the decoder's "Bit: 0" and "Bit: 1". The
    annotation texts are those tools/sigrok_judge.py reads from the same decoder
    (docs/sigrok.md, 1-Wire case); where the presence annotation starts was read from the
    decoder's source after the first run with sigrok-cli 0.7.2 (docs/spec_tables.md)."""
    unit, ch, end = read_vcd(vcd)
    seq = ch.get(PIN, [(0, 1)])
    ann = decode(vcd, f"onewire_link:owr=p{PIN}", "onewire_link")
    d_rst = [s for s, _, x in ann if x == "Reset"]
    d_pd = [s for s, _, x in ann
            if x.startswith("Presence: true") or x.startswith("Slave presence detected")]

    def near(s, xs):
        return any(abs(s - x) <= 1 for x in xs)

    smax, win = SLOT_LOW_MAX / unit, PRESENCE_WINDOW / unit
    # ranks within one sample: the edge, then its kind
    RANK = {"FALL": 0, "RISE": 0, "SLOT_FALL": 1, "PD_FALL": 1, "SLOT_RISE": 1, "RST_RISE": 1, "PD_RISE": 1}
    keys = {k: [] for k in RANK}
    c = {"resets": 0, "presence": 0, "slots": 0, "decoder_resets": 0, "added_resets": 0,
         "decoder_presence": 0, "added_presence": 0, "decoder_only": 0,
         "decoder_bits": sum(1 for _, _, x in ann if x.startswith("Bit: "))}
    rst, window, low, fall = None, False, None, None
    rst_falls, pd_marks = [], []
    for s, v in seq[1:]:
        if v == 0:
            keys["FALL"].append((s, 0))
            if window and (near(rst, d_pd) or s - rst < win):
                keys["PD_FALL"].append((s, 1))
                low = "pd"
                c["presence"] += 1
            else:
                keys["SLOT_FALL"].append((s, 1))
                low = "slot"
            window, fall = False, s
        else:
            keys["RISE"].append((s, 0))
            if low == "pd":
                keys["PD_RISE"].append((s, 1))
                pd_marks += [rst, s]
                c["decoder_presence" if near(rst, d_pd) or near(s, d_pd) else "added_presence"] += 1
            elif low == "slot" and (near(fall, d_rst) or s - fall > smax):
                keys["RST_RISE"].append((s, 1))
                rst, window = s, True
                rst_falls.append(fall)
                c["resets"] += 1
                c["decoder_resets" if near(fall, d_rst) else "added_resets"] += 1
            elif low == "slot":
                keys["SLOT_RISE"].append((s, 1))
                c["slots"] += 1
            low = None
    c["decoder_only"] = (sum(1 for x in d_rst if not near(x, rst_falls))
                         + sum(1 for x in d_pd if not near(x, pd_marks)))
    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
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
    return [list(x[:4]) for x in out], c


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} file.vcd")
    v, c = judge(sys.argv[1])
    print(json.dumps({"table": TABLE, "violations": v, "counts": c}))


if __name__ == "__main__":
    main()
