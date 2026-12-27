#!/usr/bin/env python3
# Slowtail(w2)의 두 선 녹화(ILA csv)를 규격의 규칙만으로 읽어 프레임의 필드와 표본 위치를 내는 해독기와, 그림 길을 시험할 가짜 녹화를 만드는 함수
# SPDX-License-Identifier: Apache-2.0
"""w2_frames.py <recording.csv>             one line for each field: <wire> <first sample> <last sample> <field> <text>
w2_frames.py fake <out.csv>              a made recording (request "Jane", answer "Street"), to test the way to the picture

The rules (sections 2 and 3 of the specification): Manchester, the bit is the level after the middle change; the start bit is 0;
the first 25 cells last 800 ns, all later ones 1600 ns; least significant bit first; kind, count (2 bytes), payload, check."""
import csv, gzip, sys
NS = 20                                                                      # one sample
WIRES = {"P2N": (2, 0), "N2P": (3, 1)}                                        # bit of pad_in, samples late (S1 passes one flip-flop more)


def level(path, bit, late):
    rows = list(csv.reader(gzip.open(path, "rt") if path.endswith(".gz") else open(path))); col = [k for k, n in enumerate(rows[0]) if "pad_in" in n][0]
    v = [int(r[col], 16) >> bit & 1 for r in rows[2:] if len(r) > col]
    return v[late:] + v[-1:] * late


def frames(v):
    """the frames of one wire: lists of (first sample, last sample, bit); the start bit is left out"""
    ch = [(k, v[k]) for k in range(1, len(v)) if v[k] != v[k - 1]]; out = []; cells = []; last = None; start = None
    for k, lev in ch + [(10 ** 9, 1)]:
        if last is not None and (k - last_change) * NS > 4000:                # 4 us without a change: the frame has ended
            out.append((start, cells)); last = None; cells = []
        if last is None:
            if lev == 0 and k < 10 ** 9: last = k; start = k; n = 0
        else:
            limit = 600 if n < 24 else 800 if n == 24 else 1200               # sooner than this: a border change
            if (k - last) * NS >= limit:
                half = 20 if n < 24 else 40; cells.append((k - half, k + half, lev)); last = k; n += 1
        last_change = k
    return out


def fields(cells):
    by = [(cells[i][0], cells[i + 7][1], sum(cells[i + j][2] << j for j in range(8))) for i in range(0, len(cells) - 7, 8)]
    if len(by) < 4: return [(cells[0][0], cells[-1][1], "bits", "%d bits" % len(cells))] if cells else []
    want = 0
    for i, (_, _, b) in enumerate(by[:-1]): r = i % 8; want ^= (b << r | b >> (8 - r)) & 255 if r else b
    count = by[1][2] | by[2][2] << 8
    out = [(by[0][0], by[0][1], "kind", "%02X" % by[0][2]), (by[1][0], by[2][1], "time", "none yet" if count == 0xFFFF else "%.1f s" % (count / 10000))]
    out += [(a, b, "data", chr(c) if 32 < c < 127 else "%02X" % c) for a, b, c in by[3:-1]]
    return out + [(by[-1][0], by[-1][1], "check", "check" if by[-1][2] == want else "WRONG")]


def fake(path):
    def wave(kind, count, text):
        by = [kind, count & 255, count >> 8] + list(text); c = 0
        for i, b in enumerate(by): r = i % 8; c ^= (b << r | b >> (8 - r)) & 255
        bits = [0] + [b >> j & 1 for b in by + [c] for j in range(8)]; s = []
        for n, b in enumerate(bits): h = 20 if n < 25 else 40; s += [1 - b] * h + [b] * h
        return s[20:]                                                       # the first half of the start cell is the rest level
    a, b = wave(1, 30093, b"Jane"), wave(0x81, 30093, b"Street"); gap = 740
    p = ([1] * 256 + a + [1] * 20000)[:16384]; n = ([1] * (256 + len(a) + gap) + b + [1] * 20000)[:16384]; n = [1] + n[:-1]
    with open(path, "w") as f:
        f.write("Sample in Buffer,Sample in Window,TRIGGER,u_ila/pad_in[7:0]\nRadix - UNSIGNED,UNSIGNED,UNSIGNED,HEX\n")
        for k in range(16384): f.write("%d,%d,%d,%02x\n" % (k, k, k == 256, p[k] << 2 | n[k] << 3 | 0x10))


if __name__ == "__main__":
    if sys.argv[1] == "fake": fake(sys.argv[2]); sys.exit(0)
    for w, (bit, late) in WIRES.items():
        for start, cells in frames(level(sys.argv[1], bit, late)):
            for a, b, name, text in fields(cells): print(w, a, b, name, text)
