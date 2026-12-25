#!/usr/bin/env python3
# G474 I2C 창 시험의 판정기(board_i2c_window 의 judge_i2c_window.py 를 옮김, 규칙 J1~J4, C1, C2 는 같음): 예측, G474 호스트가 직접 훑은 두 끝, 칩이 스스로 찾은 두 끝을 TIMINGR 설정마다 견줌
"""usage: python3 judge_i2c_g474.py <plan_i2c_g474.tsv> <searches> <C1 searches> <C2 searches> <raw file> [...]   |   --selftest
(A "divider" below is a TIMINGR setting of the plan, named by its id; the host is the G474's I2C2, not the PS controller.)
J1  the ends of the host's sweep lie within 1.5 clocks of the prediction (upper end: where the prediction is below 126)
J2  the chip's searches: each end within 2 clocks of the host's sweep in every search, and within 1 clock in 99 of 100 (an upper
    end outside the sweep: hi 125 or more)
J3  in every search the chip's bitmap is the host's own record of which rounds came back right
J4  no transfer left unacknowledged, bytes 0 to 3 right in every read, the result read twice the same, every divider there once
C1  the host spoils the bytes it writes back in rounds 16 to 31 and 44 to 47: hi = -4 in every search, lo as in the sweep
C2  the launcher unused (an ordinary target): all 48 rounds pass, so no end is found"""
import sys
def runs(s, first, full):
    """The longest run of offsets with every read right: (lo, hi)."""
    best = cur = None
    for i, ch in enumerate(s):
        if int(ch) == full: cur = (cur[0], first + i) if cur else (first + i, first + i)
        else: cur = None
        if cur and (best is None or cur[1] - cur[0] > best[1] - best[0]): best = cur
    return best
def judge(plan, n, n1, n2, lines, say=print):
    P = {}
    for l in plan:
        if not l.startswith("#") and l.strip(): c = l.split("\t"); P[int(c[1])] = tuple(float(x) for x in c[3:7])
    sw, au, init, cnt, mode, bad = {}, {}, {}, {}, None, 0; c1, c2, buf, done = {}, {}, [], {}
    for l in lines:                      # each block of lines ends with DONE <mode>
        if l.startswith("DONE "):
            m = l.split()[1]; done[m] = done.get(m, 0) + 1; dst = {"run": au, "tamper": c1, "ordinary": c2}.get(m)
            for b in buf:
                c = b.split()
                if c[0] == "INIT": init.setdefault((m, int(c[1])), []).append(b)
                elif c[0] == "SWEEP": sw.setdefault(int(c[1]), []).append((int(c[2]), int(c[3]), c[4]))
                elif c[0] == "AUTO" and dst is not None: dst.setdefault(int(c[1]), []).append(c[2:])
                elif c[0] == "BAD": bad += 1
                elif c[0] == "COUNT": cnt.setdefault((m, int(c[1])), []).append((int(c[3]), int(c[6])))
            buf = []
        else: buf.append(l)
    J = {k: True for k in ("J1", "J2", "J3", "J4", "C1", "C2")}; why = []
    def fail(k, t): J[k] = False; why.append(k + ": " + t)
    if buf: fail("J4", "%d lines after the last DONE" % len(buf))
    if set(sw) != set(P) or set(au) != set(P): fail("J4", "dividers missing or extra: sweep %s searches %s" % (sorted(set(sw) ^ set(P)), sorted(set(au) ^ set(P))))
    ends = {}; dmax = 0.0; tot = 0; worst = 0; hist = {}; far = 0
    for d in sorted(P):
        if d not in sw or d not in au: continue
        hz, per, plo, phi = P[d]
        if len(sw[d]) != 1 or len(init.get(("run", d), [])) != 1: fail("J4", "D %d measured %d times" % (d, len(sw[d]))); continue
        if not init[("run", d)][0].endswith("got %d" % hz): fail("J4", "D %d driver answer %s, plan %d" % (d, init[("run", d)][0], hz))
        full, first, s = sw[d][0]; e = runs(s, first, full)
        if e is None or first != -128 or len(s) != 255: fail("J1", "D %d no window in the sweep" % d); continue
        lo, hi = e; ends[d] = e; x = abs(lo - plo); y = abs(hi - phi) if phi < 126 else (0 if hi >= 125 else 99); dmax = max(dmax, x, y)
        if x > 1.5 or y > 1.5: fail("J1", "D %d sweep %d..%d predicted %.2f..%.2f" % (d, lo, hi, plo, phi))
        if len(au[d]) != n: fail("J4", "D %d has %d searches" % (d, len(au[d])))
        for i, mask, bm, l, h, off, pr, same, ok in au[d]:
            l, h = int(l), int(h); tot += 1; dl = l - lo; dh = 0 if (hi >= 125 and h >= 125) else h - hi; worst = max(worst, abs(dl), abs(dh)); hist[dl] = hist.get(dl, 0) + 1
            far += abs(dl) > 1 or abs(dh) > 1
            if abs(dl) > 2 or abs(dh) > 2: fail("J2", "D %d search %s: %d..%d, sweep %d..%d" % (d, i, l, h, lo, hi))
            if mask != bm: fail("J3", "D %d search %s bitmap %s host %s" % (d, i, bm, mask))
            if same != "1" or ok != "1" or int(off) != (l + h) // 2 or abs(float(pr) - per) > 0.5: fail("J4", "D %d search %s: result or bytes 0 to 3 wrong (%s %s %s %s)" % (d, i, same, ok, off, pr))
    if far * 100 > tot: fail("J2", "%d of %d searches more than 1 clock from the host's sweep" % (far, tot))
    transfers = sum(a for v in cnt.values() for a, _ in v); nak = sum(b for v in cnt.values() for _, b in v)
    if bad or nak: fail("J4", "%d transfers not acknowledged, %d BAD lines" % (nak, bad))
    if sum(map(len, c1.values())) != n1: fail("C1", "%d searches" % sum(map(len, c1.values())))
    for d, L in c1.items():
        for i, mask, bm, l, h, off, pr, same, ok in L:
            if int(h) != -4 or mask != bm or d not in ends or abs(int(l) - ends[d][0]) > 1: fail("C1", "D %d search %s: %s..%s" % (d, i, l, h))
    if sum(map(len, c2.values())) != n2: fail("C2", "%d searches" % sum(map(len, c2.values())))
    for d, L in c2.items():
        for i, mask, bm, l, h, off, pr, same, ok in L:
            if bm != "f" * 12 or mask != bm: fail("C2", "D %d search %s: bitmap %s" % (d, i, bm))
    for t in why[:20]: say("  " + t)
    if len(why) > 20: say("  ... %d more" % (len(why) - 20))
    say("dividers %d, chip searches %d, transfers %d, not acknowledged %d" % (len(ends), tot, transfers, nak))
    say("host's sweep against the prediction: largest difference %.2f clocks; chip against the host's sweep: largest difference %d, more than 1 clock in %d of %d searches, lo differences %s" % (dmax, worst, far, tot, dict(sorted(hist.items()))))
    say("  ".join("%s %s" % (k, "ok" if v else "FAIL") for k, v in J.items()))
    v = "PASS" if all(J.values()) else "FAIL"; say("I2C_WINDOW_JUDGE %s" % v); return v, J, ends
def selftest():
    """Made-up raw lines: the right ones pass, and each spoiled copy fails in the check that is there for it."""
    import make_plan_i2c_g474 as mp
    T = {36: int(mp.DEV1[1], 16), 60: int(mp.DEV1[2], 16)}           # two settings, ids 36 and 60, as in the original self-test
    class make_plan: predict = staticmethod(lambda d: mp.predict(T[d], 2.0, -76.5, -73.5))
    HZ = lambda d: mp.nominal(T[d])[3]
    plan = ["%d\t%d\t%d\t%d\t%.2f\t%.2f\t%.2f" % ((i, d, 0, HZ(d)) + make_plan.predict(d)) for i, d in enumerate((36, 60))]
    def raw(edit=None, drop=None, order=(36, 60)):
        o = []
        for d in order:
            per, lo, hi = make_plan.predict(d); lo, hi = round(lo), min(round(hi), 126); s = "".join("4" if lo <= x <= hi else "0" for x in range(-128, 127)); h = hi if hi < 125 else 127
            o += ["INIT %d BM_CFG ok timingr=0x%08X got %d" % (d, T[d], HZ(d)), "SWEEP %d 4 -128 %s" % (d, s)]
            o += ["AUTO %d %d 7f00fffff000 7f00fffff000 %d %d %d %.3f 1 1" % (d, i, lo, h, (lo + h) // 2, per) for i in range(3)] + ["COUNT %d transfers 100 not acknowledged 0" % d]
        o += ["DONE run 2"]; per, lo, hi = make_plan.predict(60); lo = round(lo)
        o += ["AUTO 60 0 0000ff00 0000ff00 %d -4 0 %.3f 1 1" % (lo, per), "DONE tamper 1", "AUTO 60 0 ffffffffffff ffffffffffff 120 -1 0 %.3f 1 1" % per, "DONE ordinary 1"]
        if edit: o = [edit(l) for l in o]
        return [l for l in o if not (drop and l.startswith(drop))]
    q = lambda *_: None; J = lambda L: judge(plan, 3, 1, 1, L, q); assert J(raw())[0] == "PASS", J(raw())
    lo36 = round(make_plan.predict(36)[1]); cases = [
        ("J1", raw(lambda l: l.replace("SWEEP 36 4 -128 ", "SWEEP 36 4 -128 00")[:271] if l.startswith("SWEEP 36") else l)),
        ("J2", raw(lambda l: l.replace(" %d " % lo36, " %d " % (lo36 + 2)) if l.startswith("AUTO 36 1 ") else l)),
        ("J2", raw(lambda l: l.replace(" %d " % lo36, " %d " % (lo36 + 3)) if l.startswith("AUTO 36 1 ") else l)),
        ("J3", raw(lambda l: l.replace("7f00fffff000 7f", "7f00ffffe000 7f") if l.startswith("AUTO 36 2 ") else l)),
        ("J4", raw(lambda l: l.replace("acknowledged 0", "acknowledged 1"))), ("J4", raw(drop="AUTO 60 2")), ("J4", raw(order=(36,))), ("J4", raw(order=(60, 36, 36))),
        ("C1", raw(lambda l: l.replace(" -4 ", " -3 "))), ("C2", raw(lambda l: l.replace("f" * 12 + " " + "f" * 12, "e" + "f" * 11 + " " + "e" + "f" * 11)))]
    for k, L in cases: v, j, _ = J(L); assert v == "FAIL" and not j[k], (k, v, j)
    print("JUDGE_SELFTEST PASS: the good record passes, %d spoiled ones fail where they should" % len(cases)); return 0
if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--selftest"]: sys.exit(selftest())
    L = [l.rstrip("\n") for p in a[4:] for l in open(p)]; sys.exit(0 if judge(open(a[0]).readlines(), int(a[1]), int(a[2]), int(a[3]), L)[0] == "PASS" else 1)
