#!/usr/bin/env python3
# G5-a 보드 결과 판정기: 칩 결과를 G474 비트열에서 계산한 기대값(g5a_prediction.json 의 exact)과 대조(칩 예측이 아니라 외부 파형 기준), 0 % 사례로 G474 HSI 와 FPGA clock 의 비를 재서 상쇄
# usage: judge_g5a.py <g5a.jsonl> [g5a_prediction.json]
import json, os, sys
P = json.load(open(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "g5a_prediction.json")))
rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
ok = [True]


def say(good, text):
    ok[0] &= bool(good); print(("ok    " if good else "WRONG ") + text)


say(rows and "drand" in rows[0], "drand at start: %s" % (rows[0].get("drand") if rows else None))
sums = {}
byimg = {}
for r in rows[1:]:
    if r.get("test") != "sum8":
        continue
    w = r["board"].split()
    halted = w[w.index("halted") + 1] == "1"
    b = w[-2:]
    v = int(b[0], 16) | int(b[1], 16) << 8
    g474_ok = "CLK TIME 0" in r["g474"] or "UART IDLE" in r["g474"]
    img = r.get("img", "sum8")
    say(halted and g474_ok, "%s %s rep %d: chip halted %s, G474 sent %s, sum %d half clocks" % (img, r["case"], r["rep"], halted, g474_ok, v))
    sums.setdefault(r["case"], []).append(v)
    byimg.setdefault((img, r["case"]), []).append(v)
if "1M_0" in sums:
    ex0 = P["sum8"]["1M_0"]["exact_half_clocks"]
    ratio = sum(sums["1M_0"]) / len(sums["1M_0"]) / ex0
    print("G474 stream clock against the FPGA clock: %.5f (%+.3f %%; HSI, observation)" % (ratio, (ratio - 1) * 100))
    for (img, c), vs in sorted(byimg.items()):
        want = P["sum8"][c]["exact_half_clocks"] * ratio
        bad = [v for v in vs if abs(v - want) > 2]
        say(not bad, "%s %s: %s against %.2f x %.5f = %.2f (within 2 half clocks)" % (img, c, vs, P["sum8"][c]["exact_half_clocks"], ratio, want))
    for c in P["sum8"]:
        if ("sum8", c) in byimg and ("sum8_ri", c) in byimg:
            a0 = sum(byimg[("sum8", c)]) / len(byimg[("sum8", c)]); a1 = sum(byimg[("sum8_ri", c)]) / len(byimg[("sum8_ri", c)])
            say(abs(a0 - a1) <= 2, "%s: PINS 0x40 mean %.2f, 0x80 (rel_idle, txp = rxp) mean %.2f (same within 2)" % (c, a0, a1))
    if "1M_m2" in sums and "1M_p2" in sums:
        m = sum(sums["1M_m2"]) / len(sums["1M_m2"]) / (sum(sums["1M_0"]) / len(sums["1M_0"]))
        q = sum(sums["1M_p2"]) / len(sums["1M_p2"]) / (sum(sums["1M_0"]) / len(sums["1M_0"]))
        print("learned bit ratio to the 0 %% case: -2 %% case %.4f (stream %.4f), +2 %% case %.4f (stream %.4f)" % (
            m, P["sum8"]["1M_m2"]["stream_bits_8"] / P["sum8"]["1M_0"]["stream_bits_8"], q, P["sum8"]["1M_p2"]["stream_bits_8"] / P["sum8"]["1M_0"]["stream_bits_8"]))
else:
    say(False, "no 1M_0 sum recorded")
sent = P["classify"]["sent"]
for r in rows[1:]:
    if r.get("test") != "classify":
        continue
    w = r["board"].split()
    got = [int(x, 16) for x in w[-5:]]
    say(got == sent and "MAN TX 5" in r["g474"], "%s rep %d: %s (sent %s)" % (r.get("img", "classify"), r["rep"], [hex(x) for x in got], [hex(x) for x in sent]))
print("G5A_JUDGE", "AGREES" if ok[0] else "DIFFERS")
