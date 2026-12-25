#!/usr/bin/env python3
# 남은 펌웨어 재생 행의 음성 대조 두 가지를 행마다 같은 규칙으로 만드는 도구(make_negs_newfw.py 의 표 고치기를 그대로 씀): 기대값 한 곳을 늦춘 판과 프로그램 첫 word 한 bit 를 바꾼 재생표
"""usage: make_negs_rest.py <row> <orig play json (before shift)> <rexp json> <rexp neg out> <orig play neg out>
expected value (same capture, the judge must say FAIL): of the 16 observed bits (uo_out, bus), the one with the most changes after
  clock 200; its middle change comes 3 clocks later.
input (own run, judged against the unchanged expectation, must say FAIL): one MOSI bit of the host's first program load
  (command 0x10): the top bit of the first instruction word is inverted. Same length and clocks; the table is decoded again to check."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hostlink import Series, play_ui, transfers

row, pj, ej, en, pn = sys.argv[1:6]
P, E = json.load(open(pj)), json.load(open(ej))
st = [(c, int(s, 16)) for c, s in E["steps"]]
T = transfers(play_ui(P), Series([(c, s >> 8) for c, s in st]))

# ---- expected value
def changes(p):
    ch, last = [], None
    for c, s in st:
        v = s >> p & 1
        if last is not None and v != last and c > 200:
            ch.append(c)
        last = v
    return ch
p = max(range(16), key=lambda b: (len(changes(b)), -b)); ch = changes(p)
if len(ch) < 2: sys.exit("NEG_STOP %s: no observed bit changes after clock 200" % row)
k = len(ch) // 2; m, c0, new = 1 << p, ch[k], []
for i, (c, s) in enumerate(st):
    n = st[i + 1][0] if i + 1 < len(st) else 1 << 60
    for a, b, x in ((c, min(n, c0), 0), (max(c, c0), min(n, c0 + 3), m), (max(c, c0 + 3), n, 0)):
        if a < b and (not new or new[-1][1] != s ^ x):
            new.append((a, s ^ x))
name = "uo_out[%d]" % (p - 8) if p >= 8 else "P%d" % p
txt = "change #%d of %s at clock %d comes 3 clocks later" % (k + 1, name, c0)
json.dump(dict(E, job=E["job"] + "_neg", neg=txt, steps=[[c, "%04x" % s] for c, s in new], n_steps=len(new)), open(en, "w"))
print("NEG_EXPECT %s %s (of %d changes)" % (row, txt, len(ch)))

# ---- input
ld = [i for i, t in enumerate(T) if t["tx"][:1] == [0x10] and len(t["tx"]) >= 4]
if not ld: sys.exit("NEG_STOP %s: no program load (0x10) in the table" % row)
w = T[ld[0]]["tx"]; TRY = int(os.environ.get("NEG_TRY", "0"))   # 0: top bit of word 0; 1: words 0 to 3 inverted; 2: every word of the load inverted
if TRY == 0:
    edit = {ld[0]: w[:2] + [w[2] ^ 0x80] + w[3:]}
    itxt = "load #1 (address byte 0x%02x): top bit of the first instruction word inverted (0x%02x%02x -> 0x%02x%02x)" % (w[1], w[2], w[3], w[2] ^ 0x80, w[3])
else:
    n = 8 if TRY == 1 else len(w) - 2
    edit = {ld[0]: w[:2] + [x ^ 0xFF for x in w[2:2 + n]] + w[2 + n:]}
    itxt = "load #1 (address byte 0x%02x): %s inverted (try %d)" % (w[1], "instruction words 0 to 3" if TRY == 1 else "every word (%d)" % ((len(w) - 2) // 2), TRY)
tab, i, bits, rises, pu = [], -1, None, 0, 2
for t, ui, dv, eb in P["table"]:
    if pu & 2 and not ui & 2:
        i += 1; rises = 0
        bits = [x >> j & 1 for x in edit[i] for j in range(7, -1, -1)] if i in edit else None
    if not ui & 2:
        rises += ui & 1 and not pu & 1
        q = rises - (ui & 1)
        pu = ui
        if bits and q < len(bits):
            ui = ui & ~4 | bits[q] << 2
    else:
        bits, pu = None, ui
    tab.append([t, ui, dv, eb])
Q = dict(P, job=P["job"] + "__in", neg=itxt, table=tab)
T2 = transfers(play_ui(Q), Series([(0, 0)]))
assert [t["tx"] for t in T2] == [edit.get(j, t["tx"]) for j, t in enumerate(T)], "the changed table does not decode to the wanted bytes"
json.dump(Q, open(pn, "w"))
print("NEG_INPUT %s %s" % (row, itxt))
