# 펄스 재기 프로그램의 기록(REC 8 바이트씩)을 풀고, 칩이 찾은 구간을 생 계수에서 다시 계산하고, 구간의 시작과 폭을 추정하는 모듈
"""read(path)     one run: settings, bursts, bursts thrown away, results of the chip, status, and what the log says about itself
check(run)     a list of what is wrong with a run by itself (empty: nothing). It takes nothing from the receiver for granted
zones(run)     for each bit: S, E of the chip; start and width of the gray zone from all counts (maximum likelihood)
line(points)   slope and offset of the straight line through the eight zones

A length L gives an answer with one more zero with the probability (L - start) / width, not below 0 and not above 1.
"""
from math import log, sqrt

STEP = ("search", "down", "up")


def read(path):
    run = {"path": path, "bursts": [], "thrown": [], "results": {}, "end": None, "order": [], "status": None, "set": None, "model": None, "lines": [], "raw": 0}
    for ln in open(path, encoding="utf-8", errors="replace"):
        w = ln.split()
        if not w:
            continue
        if w[0] == "REC" and len(w) == 2 and len(w[1]) == 16:
            b = bytes.fromhex(w[1])
            run["raw"] += 1
            run["order"].append(b[7])
            kind, bit = b[0] & 0xF0, b[0] & 0x0F
            if kind == 0xB0:
                run["bursts"].append({"bit": bit, "L": b[1] << 8 | b[2], "small": b[3], "large": b[4], "other": b[5], "step": b[6]})
            elif kind == 0xD0:
                run["thrown"].append({"bit": bit, "L": b[1] << 8 | b[2], "answers": b[5], "step": b[6]})
            elif kind == 0xE0:
                run["results"][bit] = {"S": b[1] << 8 | b[2], "E": b[3] << 8 | b[4], "thrown": b[5] << 8 | b[6]}
            elif b[0] == 0xF0:
                run["end"] = {"error": b[1], "thrown": b[5] << 8 | b[6]}
            else:
                run["lines"].append("unknown record " + w[1])
        elif w[0] == "SETTING":
            run["set"] = bytes.fromhex(w[1])
        elif w[0] == "STATUS":
            run["status"] = bytes.fromhex(w[1])
        elif w[0] == "MODEL":
            run["model"] = {k: v for k, v in (x.split("=", 1) for x in w[1:])}
        elif w[0] == "REC":
            run["lines"].append("broken record " + ln.strip())
    return run


def setting(run):
    s = run["set"]
    return {"tb": (s[0] << 16 | s[1] << 8 | s[2]) / 256.0, "burst": s[13], "bmin": s[14], "bmax": s[15], "keep": s[16], "tout": s[17]}


def counts(run, bit):
    """{length: [answers with fewer zeros, with one more, others, bursts]} of one bit, all three steps together."""
    d = {}
    for b in run["bursts"]:
        if b["bit"] == bit:
            c = d.setdefault(b["L"], [0, 0, 0, 0])
            c[0] += b["small"]; c[1] += b["large"]; c[2] += b["other"]; c[3] += 1
    return d


def fine(run, bit):
    """As counts(), but only the steps down and up, on which the chip decides."""
    return counts({"bursts": [b for b in run["bursts"] if b["step"] in (1, 2)]}, bit)


def check(run):
    bad = list(run["lines"])
    if run["set"] is None or len(run["set"]) != 20:
        return bad + ["no settings in the log"]
    s = setting(run)
    if run["end"] is None:
        return bad + ["the run did not end"]
    if run["end"]["error"]:
        bad.append("the chip ended with error %d" % run["end"]["error"])
    if [n for n in run["order"]] != [k & 255 for k in range(len(run["order"]))]:
        bad.append("records are missing or in another order")
    st = run["status"]
    if st is None or len(st) < 12:
        bad.append("no status of the chip")
    else:
        if st[5] != 0x50 or st[11] != 0x10:
            bad.append("the status does not come from this version of the chip")
        if st[3] & 0x88:
            bad.append("a late flag is set")
        if st[6] & 0x30:
            bad.append("a memory access was refused or a write was dropped")
    if run["end"]["thrown"] != len(run["thrown"]):
        bad.append("the chip counts %d bursts thrown away, the log has %d" % (run["end"]["thrown"], len(run["thrown"])))
    for t in run["thrown"]:
        if t["answers"] == s["burst"]:
            bad.append("a full burst was thrown away")
    for b in run["bursts"]:
        if b["small"] + b["large"] + b["other"] != s["burst"]:
            bad.append("the counts of a burst do not add up to %d" % s["burst"])
            break
    for j in range(8):
        r, f = run["results"].get(j), fine(run, j)
        if r is None or not f:
            bad.append("no result for bit %d" % j)
            continue
        ns = [L for L, c in f.items() if c[1] or c[2]]          # an answer other than "fewer zeros"
        nl = [L for L, c in f.items() if c[0] or c[2]]          # an answer other than "one more"
        S, E = min(ns) - 1 if ns else 0xFFFE, max(nl) + 1 if nl else 1
        if (S, E) != (r["S"], r["E"]):
            bad.append("bit %d: the chip says %d and %d, its counts say %d and %d" % (j, r["S"], r["E"], S, E))
        lens = sorted(f)
        if lens != list(range(lens[0], lens[-1] + 1)):
            bad.append("bit %d: a length was left out" % j)
        low, high = [L for L in lens if L <= S], [L for L in lens if L >= E]
        if len(low) < s["keep"] or len(high) < s["keep"]:
            bad.append("bit %d: %d lengths below and %d above the zone, fewer than %d" % (j, len(low), len(high), s["keep"]))
        few = [L for L, c in f.items() if c[3] < (s["bmax"] if L <= S or L >= E else s["bmin"])]
        if few:
            bad.append("bit %d: too few bursts at the lengths %s" % (j, few))
    return bad


def likelihood(d, start, width):
    v = 0.0
    for L, (few, more, _, _) in d.items():
        p = (L - start) / width
        if p <= 0:
            if more:
                return -1e300
        elif p >= 1:
            if few:
                return -1e300
        else:
            v += more * log(p) + few * log(1 - p)
    return v


def fit(d):
    """Start and width of one zone from its counts: the pair with the largest likelihood, found on a grid that gets finer."""
    more = [L for L, c in d.items() if c[1]]
    few = [L for L, c in d.items() if c[0]]
    if not more or not few:
        return None
    first, last = min(more), max(few)                            # the start is below `first`, the end above `last`
    if last < first:                                             # no length with both kinds of answers
        return {"start": (first + last) / 2.0, "width": 0.0, "sharp": True}
    a, b, h = first - 0.5, last + 0.5, max(1.0, (last - first) / 8.0)
    best = likelihood(d, a, b - a)
    while h > 0.004:
        moved = False
        for da, db in ((-h, 0), (h, 0), (0, -h), (0, h), (-h, -h), (h, h), (-h, h), (h, -h)):
            x, y = a + da, b + db
            if x >= first or y <= last or y - x < 0.05:
                continue
            v = likelihood(d, x, y - x)
            if v > best:
                best, a, b, moved = v, x, y, True
        if not moved:
            h /= 2
    return {"start": a, "width": b - a, "sharp": False}


def zones(run):
    out = []
    for j in range(8):
        r = run["results"].get(j)
        d = counts(run, j)
        f = fit(d) if d else None
        if r is None or f is None:
            return None
        out.append({"bit": j, "S": r["S"], "E": r["E"], "start": f["start"], "width": f["width"], "sharp": f["sharp"],
                    "other": sum(c[2] for c in d.values()), "answers": sum(c[0] + c[1] + c[2] for c in d.values())})
    return out


def line(points):
    """Straight line through (0, y0), (1, y1), ...: slope, value at 0, largest distance of a point from it."""
    n = len(points); mx = (n - 1) / 2.0; my = sum(points) / n
    k = sum((i - mx) * (y - my) for i, y in enumerate(points)) / sum((i - mx) ** 2 for i in range(n))
    c = my - k * mx
    return k, c, max(abs(y - c - k * i) for i, y in enumerate(points))


def summary(z):
    """From the eight zones: bit time (slope through the middles), where in a bit the zone starts, its width in bits."""
    mid = [x["start"] + x["width"] / 2 for x in z]
    k, c, far = line(mid)
    w = sum(x["width"] for x in z) / len(z)
    return {"bit": k, "start": (c - w / 2) / k - 1, "width": w / k, "looks": k / w if w > 0 else 0.0, "far": far,
            "spread": sqrt(sum((x["width"] - w) ** 2 for x in z) / len(z))}
