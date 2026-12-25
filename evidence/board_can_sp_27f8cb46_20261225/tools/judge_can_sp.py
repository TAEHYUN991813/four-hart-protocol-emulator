# CAN 시험의 판정기: 칩이 찾은 다섯 값을 제어기의 레지스터에서 계산한 값과 견줌(등록 PREREG_can_sp.md 의 3절). --selftest 는 만든 자료와 심은 오류로 판정기 자신을 시험함
"""usage: judge_can_sp.py <plan.tsv> <searches> <C1 file> <C1 searches> <C2 file> <raw file> [...]   |   judge_can_sp.py --selftest"""
import collections, sys
XB, SHIFT, CONST = 5, 4, (-2, -3, -3, 0, -3)     # ticks of 40 ns: offsets of LO, HI, SL, JW, TQ seen in development
FRAC = (1, 2, 1, 0, 1)                           # how often the part of the bit time that is not a whole tick enters each of them
TOL, WIDE, AVE = 2.5, 4, 1                       # ticks: 99 of 100 searches, every search, the mean of a setting
NAMES = ("LO", "HI", "SL", "JW", "TQ")
def true(s):
    brp, ts1, ts2, sjw = s; tq = brp * 8 / 15; sp = (1 + ts1) * tq
    return (1 + ts1 + ts2) * tq, (sp, sp, sp, sjw * tq, tq)
def shift(bit):
    """What the chip's answer adds to the read point, the jump width and the quantum: a constant, and the bit time less the whole ticks that the chip rounds it to."""
    return [CONST[i] + FRAC[i] * (bit - round(bit)) for i in range(5)]
def expect(s):
    bit, v = true(s); return [a + b for a, b in zip(v, shift(bit))]
def settings(s, xb=XB):
    """What the chip may be told: the bit time and nothing else."""
    n, k = divmod(16 * s[0] * (1 + s[1] + s[2]), 15); t = round(16 * s[0] * (1 + s[1] + s[2]) / 30)
    return bytes([n >> 8, n & 255, 0, k, 0, 15, t, t - 3, t // 2 - 10, t - xb]).hex()
def decode(bit, m):
    """The nearest (quanta a bit, ts1, ts2, sjw) to five means, from the bit time and the constants only."""
    best = None; m = [a - b for a, b in zip(m, shift(bit))]
    for nq in range(8, 26):
        tq = bit / nq
        for ts2 in range(1, 9):
            ts1 = nq - 1 - ts2
            if not 1 <= ts1 <= 16: continue
            sp = (1 + ts1) * tq; a = sum((m[i] - sp) ** 2 for i in range(3)) + 2 * (m[4] - tq) ** 2
            for sjw in range(1, min(4, ts2) + 1):
                c = a + 2 * (m[3] - sjw * tq) ** 2
                if best is None or c < best[0]: best = (c, nq, ts1, ts2, sjw)
    return best[1:]
def parse(files):
    d = {k: collections.defaultdict(list) for k in ("SP", "CFG", "SET", "STOP", "CHIP")}; bad = []
    for f in files:
        done = 0
        for l in open(f, errors="replace"):
            w = l.split()
            if not w: continue
            if w[0] in d: d[w[0]][tuple(int(x) for x in w[1].split(":"))].append(w[2:])
            elif w[0] == "DONE": done += 1
            elif w[0] not in ("INIT", "LOG", "TIME"): bad.append(l.strip()[:120])
        if done != 1: bad.append("%s: %d DONE lines" % (f.split("/")[-1], done))
    return d, bad
def clean(d, s, n, xb=XB):
    """J1 for one setting: every search ended, no error outside the probes, the registers read back as planned, only the bit time told to the chip."""
    e = []; g = lambda k: d[k].get(s, [])
    if len(g("SP")) != n or [int(x[0]) for x in g("SP")] != list(range(n)): e.append("searches %d of %d" % (len(g("SP")), n))
    if any(x[7] != "0" or x[8] != "0" for x in g("SP")): e.append("an error flag after an ordinary acknowledge, or a bad frame")
    if g("SET") != [[settings(s, xb)]]: e.append("settings of the chip %s" % g("SET"))
    want = "CF_CFG ok brpr=0x%02X btr=0x%03X" % (s[0] - 1, (s[3] - 1) << 7 | (s[2] - 1) << 4 | (s[1] - 1))
    if [" ".join(x) for x in g("CFG")] != [want]: e.append("registers %s, not %s" % (g("CFG"), want))
    st = [dict(x.split("=") for x in y[1:]) for y in g("STOP")]
    if len(st) != 1 or st[0].get("passive") != "0" or st[0].get("busoff") != "0" or st[0].get("fifo_empty") != "1": e.append("controller at the end %s" % st)
    ch = g("CHIP")
    if len(ch) != 1 or ch[0][0][:2] != "10" or ch[0][0][6:8] != "00": e.append("chip status %s" % ch)
    elif len(st) == 1 and (int(st[0]["queued"]) < 1 or int(st[0]["queued"]) % 65536 != int(ch[0][1])): e.append("frames sent %s, read by the chip %s" % (st[0]["queued"], ch[0][1]))
    return e
def judge(plan, n, c1f, n1, c2f, files, out=print):
    sets = [tuple(int(x) for x in l.split("\t")[1:5]) for l in open(plan) if l.strip() and l[0] != "#"]; d, bad = parse(files); ok = {}
    j1 = list(bad)
    for s in sets: j1 += ["%d:%d:%d:%d " % s + x for x in clean(d, s, n)]
    if set(d["SP"]) - set(sets): j1.append("settings outside the plan")
    ok["J1"] = not j1; out("J1 %s settings %d searches %d%s" % ("ok" if not j1 else "NOT_OK", len(sets), sum(len(d["SP"][s]) for s in sets), "".join("\n   " + x for x in j1[:12])))
    for name, idx in (("J2", (0, 1, 2)), ("J3", (3,)), ("J4", (4,))):
        good = not j1 or all(len(d["SP"][s]) for s in sets); lines = []
        for i in idx:
            hist, worst, over, ave = collections.Counter(), 0, 0, 0
            for s in sets:
                t = expect(s)[i]; e = [float(x[1 + i]) - t for x in d["SP"][s]]; mean = abs(sum(e)) / max(len(e), 1)
                far = sum(abs(x) > TOL for x in e); over += far; worst = max([worst] + [abs(x) for x in e]); ave = max(ave, mean); hist.update(round(x) for x in e)
                if far * 100 > max(len(e), 1) or any(abs(x) > WIDE for x in e) or mean > AVE: good = False
            lines.append("%s largest %.2f ticks, over %.1f ticks %d, mean of a setting at most %.2f, rounded %s" % (NAMES[i], worst, TOL, over, ave, dict(sorted(hist.items()))))
        ok[name] = good; out("%s %s %s" % (name, "ok" if good else "NOT_OK", " | ".join(lines)))
    right = one = tot = 0; wrong = []
    for s in sets:
        r = [[float(y) for y in x[1:6]] for x in d["SP"][s]]
        if not r: continue
        bit = true(s)[0]; want = (1 + s[1] + s[2],) + s[1:]; got = decode(bit, [sum(x[i] for x in r) / len(r) for i in range(5)])
        right += got == want; one += sum(decode(bit, x) == want for x in r); tot += len(r)
        if got != want: wrong.append("%s for %s" % (got, want))
    ok["J5"] = right * 72 >= 70 * len(sets); out("J5 %s settings whose quanta a bit, ts1, ts2 and sjw follow from the means: %d of %d; from a single search (not judged): %d of %d%s" % ("ok" if ok["J5"] else "NOT_OK", right, len(sets), one, tot, "".join("\n   " + x for x in wrong)))
    d1, b1 = parse([c1f]); s = next(iter(d1["SP"]), None); e1 = list(b1)
    if s is None: e1.append("no data")
    else:
        e1 += clean(d1, s, n1, XB - SHIFT)
        for x in d1["SP"][s]:
            if abs(float(x[1]) - expect(s)[0]) <= TOL or abs(float(x[1]) - expect(s)[0] + SHIFT) > TOL: e1.append("search %s: LO %s" % (x[0], x[1]))
    ok["C1"] = not e1; out("C1 %s acknowledge %d ticks later than the chip was told: %d searches, all outside the limit of J2 and %d lower%s" % ("ok" if not e1 else "NOT_OK", SHIFT, n1, SHIFT, "".join("\n   " + x for x in e1[:6])))
    d2, b2 = parse([c2f]); e2 = list(b2); fr = 0
    for s, y in d2["STOP"].items():
        st = dict(x.split("=") for x in y[0][1:]); fr += int(st["queued"]); ch = d2["CHIP"].get(s, [["", "-1"]])[0][1]
        if any(st[k] != "0" for k in ("tec_max", "acker", "other_err", "isr_error", "passive", "busoff")) or int(st["queued"]) < 1000 or int(st["queued"]) % 65536 != int(ch): e2.append("%s %s chip %s" % (s, st, ch))
    if len(d2["STOP"]) != 3 or d2["SP"]: e2.append("%d settings" % len(d2["STOP"]))
    ok["C2"] = not e2; out("C2 %s no search under way: %d frames, no error of any kind%s" % ("ok" if not e2 else "NOT_OK", fr, "".join("\n   " + x for x in e2[:6])))
    v = all(ok.values()); out("CAN_SP_JUDGE %s %s" % ("PASS" if v else "NOT_PASS", " ".join("%s=%s" % (k, "ok" if x else "NOT_OK") for k, x in ok.items()))); return v
def selftest():
    import os, random, tempfile
    r = random.Random(1); sets = [(17, 9, 5, 3), (30, 7, 4, 2), (12, 13, 8, 4)]; t = tempfile.mkdtemp()
    def raw(ss, n, xb=XB, late=0, noise=.9):
        L = ["INIT CF_INIT ok"]
        for s in ss:
            q = ":".join(map(str, s)); v = expect(s); L += ["SET %s %s" % (q, settings(s, xb)), "CFG %s CF_CFG ok brpr=0x%02X btr=0x%03X" % (q, s[0] - 1, (s[3] - 1) << 7 | (s[2] - 1) << 4 | (s[1] - 1))]
            for i in range(n): L.append("SP %s %d %s 12 0 0 80.0" % (q, i, " ".join("%d" % round(v[k] - late * (k in (0, 1, 2, 4)) + r.uniform(-noise, noise)) for k in range(5))))
            L += ["STOP %s CF_STOP queued=2000 left=0 tec=0 rec=0 tec_max=8 rec_max=0 passive=0 busoff=0 acker=90 other_err=30 txok=1990 isr_error=100 arblst=0 fifo_empty=1" % q, "CHIP %s 101b0000005000000000001050505050 2000" % q]
        return L + ["DONE %d" % len(ss)]
    p = lambda n: os.path.join(t, n); w = lambda n, L: open(p(n), "w").write("\n".join(L) + "\n")
    w("plan", ["# h"] + ["%d\t%d\t%d\t%d\t%d" % ((i,) + s) for i, s in enumerate(sets)]); base, c1 = raw(sets, 100), raw([(43, 6, 3, 3)], 100, XB - SHIFT, SHIFT)
    c2 = ["INIT x"] + ["STOP %d:9:5:3 CF_STOP queued=3000 left=0 tec=0 rec=0 tec_max=0 rec_max=0 passive=0 busoff=0 acker=0 other_err=0 txok=3000 isr_error=0 arblst=0 fifo_empty=1" % b for b in (17, 18, 19)] + ["CHIP %d:9:5:3 101b0000005000000000001050505050 3000" % b for b in (17, 18, 19)] + ["DONE 3"]
    def go(b=base, a1=c1, a2=c2):
        w("raw", b); w("c1", a1); w("c2", a2); L = []; v = judge(p("plan"), 100, p("c1"), 100, p("c2"), [p("raw")], L.append); return v, L[-1]
    sub = lambda L, i, f: L[:i] + [f(L[i])] + L[i + 1:]
    def fld(k, dv): return lambda l: " ".join(x if j != k else str(int(x) + dv) for j, x in enumerate(l.split()))
    first = next(i for i, l in enumerate(base) if l.startswith("SP")); stop = next(i for i, l in enumerate(base) if l.startswith("STOP")); chip = stop + 1; cs = next(i for i, l in enumerate(base) if l.startswith("SET"))
    two = lambda k, dv: sub(sub(base, first + 3, fld(k, dv)), first + 9, fld(k, dv)); T = [("clean", go(), True)]
    faults = {"LO 4 off in 2 of 100": two(3, 4), "HI 4 off in 2 of 100": two(4, 4), "SL -4 in 2 of 100": two(5, -4), "JW 4 off in 2 of 100": two(6, 4), "TQ 4 off in 2 of 100": two(7, 4), "LO 9 off once": sub(base, first, fld(3, 9)), "a search missing": base[:first + 5] + base[first + 6:],
              "error flag after an ordinary acknowledge": sub(base, first + 1, fld(9, 1)), "bad frame": sub(base, first + 1, fld(10, 1)), "register read back": [l.replace("btr=0x", "btr=0x1") if l.startswith("CFG 30") else l for l in base], "chip told more than the bit time": sub(base, cs, lambda l: l[:-2] + "ff"),
              "a frame lost": sub(base, chip, lambda l: l.replace(" 2000", " 1999")), "a frame twice": sub(base, chip, lambda l: l.replace(" 2000", " 2001")), "FIFO not empty": sub(base, stop, lambda l: l.replace("fifo_empty=1", "fifo_empty=0")), "error passive": sub(base, stop, lambda l: l.replace("passive=0", "passive=1")), "bus off": sub(base, stop, lambda l: l.replace("busoff=0", "busoff=1")), "late flag": sub(base, chip, lambda l: l.replace("101b0000", "101b0008")),
              "no end line": base[:-1], "a BAD line": base + ["BAD no end"], "a setting missing": [l for l in base if " 30:" not in l], "read points one quantum off": [fld(3, 9)(fld(4, 9)(fld(5, 9)(l))) if l.startswith("SP 17") else l for l in base]}
    flat = raw(sets, 100, noise=0); n17 = [i for i, l in enumerate(flat) if l.startswith("SP 17")][:70]; faults["mean 1.4 off, every search near"] = [fld(3, 2)(l) if i in n17 else l for i, l in enumerate(flat)]
    T.append(("clean without noise", go(flat), True))
    T += [(k, go(v), False) for k, v in faults.items()]
    T += [("C1 not shifted", go(a1=raw([(43, 6, 3, 3)], 100, XB - SHIFT, 0)), False), ("C1 told the ordinary value", go(a1=raw([(43, 6, 3, 3)], 100, XB, SHIFT)), False), ("C2 with an error", go(a2=[l.replace("acker=0", "acker=1") for l in c2]), False), ("C2 empty", go(a2=["DONE 3"]), False), ("C2 a frame lost", go(a2=[l.replace(" 3000", " 2999") if l.startswith("CHIP 18") else l for l in c2]), False)]
    bad = [k for k, (v, _), want in T if v != want]; print("JUDGE_SELFTEST %s %d cases%s" % ("PASS" if not bad else "FAIL", len(T), " " + "; ".join(bad) if bad else "")); return not bad
if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]: sys.exit(not selftest())
    a = sys.argv[1:]; sys.exit(not judge(a[0], int(a[1]), a[2], int(a[3]), a[4], a[5:]))
