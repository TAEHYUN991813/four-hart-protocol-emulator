#!/usr/bin/env python3
# uart_8e1_230400: tools/specgen.py 가 사양표 spec/uart_8e1_230400.json 에서 생성한 sigrok 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/uart_8e1_230400.json (sha256 e7d4e06f412c798f) by tools/specgen.py; docs/spec_tables.md.
UART 8E1, 230400 bit/s. Source: TI TL16C550C data sheet (SLLS177I, March 2021); NXP MC9S12XDP512 Data Sheet Rev. 2.21, chapter 11 (S12SCIV5).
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

TABLE = 'uart_8e1_230400'
TABLE_SHA256 = 'e7d4e06f412c798f3c56a14af44b75b47ecf6a97294c5de9168257ebf768d70b'
PIN = 0
BAUD = 230400
PARITY = 'even'
STOPS = 1
N1 = 10
STOP_WINDOW = 0.25
FRAMING = 1   # S12SCIV5 11.4.6.4; TL16C550C 7.7.8 (LSR bit 3, FE)
STOP_CODE = 2   # TL16C550C 7.7.7 (LCR bit 2) and Table 7-7; S12SCIV5 11.4.3 and Figure 11-15
START_GLITCH = 3   # S12SCIV5 11.4.6.3 and Table 11-16 (start bit verification); TL16C550C 1 Features (false-start bit detection)
NOISE = 3   # S12SCIV5 11.4.6.3 and Table 11-17 (noise inside a bit)
PARITY_CODE = 4   # TL16C550C 7.7.7 (LCR bits 3 and 4), 7.7.8 (LSR bit 2, PE); S12SCIV5 11.4.3, Table 11-3 (PE, PT)

def segment(vcd, ch, start, path, end):
    """The VCD from sample `start` to `end` (the levels at start, the later changes, and a
    last time stamp: without it the decoder stops before the last frame)."""
    with open(vcd) as f:
        hdr = []
        for line in f:
            hdr.append(line)
            if line.startswith("$enddefinitions"):
                break
    ids = {}
    for line in hdr:
        w = line.split()
        if w and w[0] == "$var":
            ids[int(w[4][1:])] = w[3]
    ev = sorted((s, p, v) for p, seq in ch.items() for s, v in seq if s > start)
    with open(path, "w") as f:
        f.writelines(hdr)
        f.write(f"#{start}\n")
        for p, i in ids.items():
            f.write(f"{level_at(ch, p, start)}{i}\n")
        for s, p, v in ev:
            f.write(f"#{s}\n{v}{ids[p]}\n")
        f.write(f"#{end}\n")


def judge(vcd):
    """Violations [(code, rule, time ns, bit)] and counts from a VCD of one UART line.
    The frames, their sample points (an annotation starts half a bit, rounded down, before
    the point: uart/pd.py putg), parity errors and framing errors are sigrok's uart
    decoder's; the edges between sample points and in the stop window come from the VCD.
    The decoder has no notion of noise and finishes a noisy frame; where the table's
    receiver starts over (the first fall once the line is high after the noise), the
    decoder is run again on the VCD from there (docs/spec_tables.md, found by this
    cross-check)."""
    unit, ch, end = read_vcd(vcd)
    seq = ch.get(PIN, [(0, 1)])
    edges = [s for s, _ in seq[1:]]
    falls = [s for s, v in seq[1:] if v == 0]
    rises = [s for s, v in seq[1:] if v == 1]
    bitw = 1e9 / BAUD / unit                     # samples per bit
    half = int(bitw / 2)
    pd = f"uart:rx=p{PIN}:baudrate={BAUD}:data_bits=8:parity={PARITY}:stop_bits={STOPS}"
    A = "uart=rx-start:rx-data-bits:rx-parity-ok:rx-parity-err:rx-stop:rx-warnings"

    def annotate(start):
        if start <= 0:
            a = decode(vcd, pd, A)
        else:
            tmp = vcd + f".from{start}.vcd"
            segment(vcd, ch, start, tmp, end)
            a = [(x + start, y + start, z) for x, y, z in decode(tmp, pd, A)]
            os.remove(tmp)
        a.sort(key=lambda v: (v[0], v[1]))
        pts = lambda name: sorted(v[0] + half for v in a if v[2] == name)
        stops, fe = pts("Stop bit"), pts("Frame error")
        st = sorted(pts("Start bit") + [x for x in fe if x not in stops])
        return a, stops, fe, st

    def high_then_fall(x):
        if level_at(ch, PIN, x) == 0:
            x = next((r for r in rises if r > x), None)
            if x is None:
                return None
        return next((f for f in falls if f > x), None)
    ann, stops, fe, starts = annotate(0)
    out, frames, pos, runs = [], 0, -1, 1
    while True:
        left = [s for s in starts if s > pos]
        if not left:
            break
        s0 = left[0]
        pos = s0
        nxt = left[1] if len(left) > 1 else end + 1
        f0 = latest(falls, s0 + 1)                   # the start edge
        if f0 is None:
            continue
        e0 = [e for e in edges if f0 < e <= s0]
        if e0:                                       # high again before the middle
            if START_GLITCH:
                out.append((START_GLITCH, "start_glitch", e0[0] * unit, 0))
            continue
        pt = lambda v: v[0] + half
        bits = sorted(pt(v) for v in ann if v[2] in ("0", "1") and s0 < pt(v) < nxt)
        par = sorted(pt(v) for v in ann if v[2] in ("Parity bit", "Parity error") and s0 < pt(v) < nxt)
        stp = [x for x in stops if s0 < x < nxt][:1]
        pts = [s0] + bits + par + stp
        noise = None
        for k in range(1, len(pts)):
            between = [e for e in edges if pts[k - 1] < e <= pts[k]]
            if len(between) > 1:
                noise = (k, between[1])
                break
        if noise:
            if NOISE:
                out.append((NOISE, "noise", noise[1] * unit, noise[0]))
            r = high_then_fall(noise[1])
            if r is None:
                break
            if not any(latest(falls, s + 1) == r for s in starts if s > r):
                ann, stops, fe, starts = annotate(r - 1)
                runs += 1
            pos = r - 1
            continue
        if PARITY_CODE and any(v[2] == "Parity error" and s0 < pt(v) < nxt for v in ann):
            out.append((PARITY_CODE, "parity", par[0] * unit, 9))
        if not stp:
            continue
        ts = stp[0]
        if ts in fe:
            if FRAMING:
                out.append((FRAMING, "framing", ts * unit, N1))
            continue
        f = next((x for x in falls if x > ts), None)
        if f is not None and f <= ts + STOP_WINDOW * bitw:
            if STOP_CODE:
                out.append((STOP_CODE, "stop", f * unit, N1 + STOPS - 1))
        else:
            frames += 1
    out.sort(key=lambda v: v[2])
    return out, {"frames": frames, "decoder_runs": runs}


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} file.vcd")
    v, c = judge(sys.argv[1])
    print(json.dumps({"table": TABLE, "violations": v, "counts": c}))


if __name__ == "__main__":
    main()
