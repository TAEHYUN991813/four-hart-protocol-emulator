# 펄스 재기 보드 시험의 판정기: G474 는 매뉴얼에서 계산한 구간과 견주어 PASS·FAIL 을, USB 변환기는 재기가 제대로 되었는지만 판정하고 읽는 순간·횟수를 보고함
"""usage: judge_um.py g474 <evidence folder>      last line UM_JUDGE g474 PASS | FAIL | INCOMPLETE
       judge_um.py conv <evidence folder>      last line UM_JUDGE conv PASS | FAIL | INCOMPLETE
       judge_um.py selftest                    the judge must refuse every planted fault
It reads plan.tsv, run_main/<row>.board.txt (every record of the chip) and run_main/<row>.partner.txt (what the receiver's side counted).

A step is 20 ns, one clock of the chip. A pulse of S steps was still read with j zeros every time, one of E steps with j + 1 zeros every time.

Rules for every run, both receivers:
  complete   the chip ended by itself, every record is there, every burst adds up, no late flag, no refused memory access; the chip's own S and E are
             those that its raw counts give (judge/um_rec.py check); the settings in the chip are those of the plan
  return     no character was lost or changed on the way back: the receiver's side counted as many as the chip

Rules for the microcontroller:
  timer      its timer saw every pulse of the six "width" runs, and the six mean widths lie on a straight line to 0.5 periods of 144 MHz.
             The line gives a = periods in one step and late = how many steps longer a pulse is at the pin than the chip sent it
  zones      bit time T = divisor / a. Zone of bit j: from (j + 1.5) T - late to (j + 1.5 + 1/16) T - late, with OVER8 = 1 to (j + 1.5 + 1/8) T - late.
             S is at most TOL = 2 steps from the last whole step before the zone, E at most 2 from the first whole step after it. All 16 of each run
  noise      with ONEBIT = 1 the noise flag was never set, with ONEBIT = 0 it was
  control    ctl_slow_2pct: the receiver's bit is 2 % longer than the chip is told. All 16 ends must be more than 2 steps from the zones of the told
             bit time, at most 2 from those of the real one, and the measured bit time must be 2.00 % longer than the told one, to 0.05 %

Rules for the converter (nothing is predicted about when it looks):
  line       the middles of the eight zones lie on a straight line to 2 steps
  bit time   the slope is the bit time that the driver sets, to 0.1 % and 0.15 steps
  repeats    the first zone starts at the same place in every round, to 2 steps
  control    ctl_slow_2pct: the slope is 2.04 % longer than the bit time that the chip is told, to 0.1 %
Answers for the converter: reported, they do not change the verdict. Only good runs count, and a speed counts when at most one of its rounds is not good.
T is the bit time in steps. The uncertainties are 95 % intervals: the larger one of the spread between the rounds and the misfit of the speeds.
  place, late edge   start of the zone of bit 0 = (1 + p) T - late, one line through all speeds. p is where in a bit the earliest read lies; late is how
                     much longer a low pulse is at the converter than the chip sent it. No answer: fewer than five speeds count, or the slowest of them
                     is less than eight times slower than the fastest, or a speed lies more than 1 step from the line
  looks              width of a zone = T / N + rest, one line through all speeds. No answer: a speed lies more than half a step from the
                     line, or N is more than 0.25 from a whole number, or its interval reaches 0.5 or more to one side, or the width does not grow
                     with the bit (less than T / 40; then the receiver starts its clock anew with every start edge). N and its interval are printed in
                     every case; only for a width that does not grow the judge prints the slope instead
  which look         p N + 1, counted from the look that sees the start edge as look 1. No answer: no N, or more than 0.25 from a whole number

PASS: every row of the plan is there and every rule holds. INCOMPLETE: a row is missing or was cut off, and nothing else is wrong."""
import os
import re
import shutil
import sys
import tempfile
from math import ceil, floor, sqrt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "pc")]
sys.dont_write_bytecode = True
import um_plan  # noqa: E402
import um_rec  # noqa: E402

TOL = 2                  # steps
TIMER_TOL = 0.5          # periods of 144 MHz
FLAGS = ("frame", "overrun", "parity", "brk", "buf_overrun")


def text(path):
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def fields(line):
    return dict(x.split("=", 1) for x in line.split() if "=" in x)


def last(txt, start):
    """The fields of the last line that begins with `start`, or None."""
    ls = [l for l in txt.splitlines() if l.startswith(start)]
    return fields(ls[-1]) if ls else None


T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447}        # Student's t for 95 %, by degrees of freedom


def mean95(v):
    """Mean, and half of the 95 % interval that the spread of the values gives (None for a single value)."""
    n = len(v); m = sum(v) / n
    return m, T95.get(n - 1, 2.4) * sqrt(sum((x - m) ** 2 for x in v) / (n - 1) / n) if n > 1 else None


def pm(x):
    return "%.2f" % x[0] if x[1] is None else "%.2f +- %.2f" % x


def two_errors(rounds, means):
    """The line through the means of the speeds, y = k x + c, and the 95 % half widths of k and c: the larger one of the spread of the lines of the single
    rounds and of the misfit of the means. rounds: one list of points for each round that has every speed."""
    k, c, far = regress(means)
    n = len(means); mx = sum(x for x, _ in means) / n; sxx = sum((x - mx) ** 2 for x, _ in means)
    s = sqrt(sum((y - k * x - c) ** 2 for x, y in means) / (n - 2)) if n > 2 else 0.0
    t = T95.get(n - 2, 2.4)
    uk, uc = t * s / sqrt(sxx), t * s * sqrt(1.0 / n + mx * mx / sxx)
    if len(rounds) > 1:
        each = [regress(r) for r in rounds]
        uk, uc = max(uk, mean95([e[0] for e in each])[1]), max(uc, mean95([e[1] for e in each])[1])
    return k, uk, c, uc, far


def regress(points):
    """y = k x + c by least squares: k, c, largest distance."""
    n = float(len(points)); mx = sum(p[0] for p in points) / n; my = sum(p[1] for p in points) / n
    k = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x, _ in points)
    c = my - k * mx
    return k, c, max(abs(y - k * x - c) for x, y in points)


class Row:
    """One row of the plan with what the two sides wrote."""

    def __init__(self, folder, line, truth):
        self.name, self.kind, _, self.hex, *self.partner = line
        self.row, self.t = self.name.rsplit("_r", 1)[0], truth
        self.board = text(os.path.join(folder, "run_main", self.name + ".board.txt"))
        self.other = text(os.path.join(folder, "run_main", self.name + ".partner.txt"))
        self.bad, self.run = [], None
        path = os.path.join(folder, "run_main", self.name + ".board.txt")
        end = re.search(r"^END (\S+)", self.board, re.M)
        self.missing = not end or end.group(1) != "complete" or not self.other
        if self.missing:
            return
        self.run = um_rec.read(path)
        if "first difference -1," not in self.board or not re.search(r"^LATE 0 0$", self.board, re.M):
            self.bad.append("the program was not loaded right, or a late flag is set")
        if self.run["set"] is None or "".join("%02x" % b for b in self.run["set"]) != self.hex:
            self.bad.append("the settings are not those of the plan")
        elif self.kind == "width":
            e, n = self.run["end"], len(self.run["thrown"])
            if e is None or e["error"] != 2 or n != 16 or self.run["bursts"] or len({t["L"] for t in self.run["thrown"]}) != 1 or any(t["answers"] for t in self.run["thrown"]):
                self.bad.append("not 16 bursts of one length without an answer")
        else:
            self.bad += um_rec.check(self.run)

    def answers(self):
        """Characters that the chip counted."""
        npb = self.run["set"][13]
        return npb * len(self.run["bursts"]) + sum(t["answers"] for t in self.run["thrown"])


def rows_of(part, folder, only=None):
    plan = [l.split("\t") for l in text(os.path.join(folder, "plan.tsv")).splitlines() if l and not l.startswith("#")]
    known = um_plan.G474 if part == "g474" else um_plan.CONV
    out = []
    for l in plan:
        row = l[0].rsplit("_r", 1)[0]
        if len(l) != 7 or row not in known and row not in um_plan.WIDTH:
            raise SystemExit("the plan has a row that I do not know: %s" % l[0])
        if only in (None, l[0]):
            out.append(Row(folder, l, known.get(row)))
    return out


def ends(run, tb, looks, late):
    """For the 16 ends of a run: how many steps S lies above the last whole step before the zone, how many E lies below the first one after it."""
    out = []
    for j in range(8):
        r, a = run["results"][j], (j + 1.5) * tb - late
        out += [r["S"] - floor(a), ceil(a + tb / looks) - r["E"]]
    return out


def noise(run, tb, looks, late):
    """How many characters should carry the noise flag: those whose rise lies between the first and the last one of the three looks (RM0440, table 373)."""
    s = 0.0
    for b in run["bursts"]:
        x = ((b["L"] + late) / tb - 1.5) * looks
        x -= looks * round((x - 0.5) / looks)                     # looks after the start of the nearest zone
        s += (b["small"] + b["large"] + b["other"]) * max(0.0, min(1.0, x + 1) - max(0.0, x - 1))
    return s


# ---------------------------------------------------------------- the microcontroller
def g474(folder):
    rows, out = rows_of("g474", folder), []
    width = [r for r in rows if r.kind == "width"]
    for r in rows:
        if r.missing:
            continue
        st = last(r.other, "G474 ok stat width" if r.kind == "width" else "G474 ok stat n=")
        if st is None:
            r.missing = True
            continue
        r.st = {k: v for k, v in st.items()}
        if r.kind == "width":
            h = [int(x) for x in st["h"].split(",")]
            n, base = int(st["n"]), int(st["base"])
            if n != 16 * r.run["set"][13] or int(st["lost"]) or int(st["out"]) or sum(h) != n or sum(k * (base + i) for i, k in enumerate(h)) != int(st["sum"]):
                r.bad.append("the timer did not measure every pulse: n=%d lost=%s out=%s" % (n, st["lost"], st["out"]))
            r.L, r.mean = r.run["thrown"][0]["L"] if r.run["thrown"] else 0, int(st["sum"]) / float(max(1, n))
        else:
            got = last(r.other, "G474 ok set")
            if got is None or [got.get("brr"), got.get("over8"), got.get("onebit")] != r.partner:
                r.bad.append("the receiver was not set as planned")
            if int(st["n"]) != r.answers():
                r.bad.append("the receiver sent %s characters back, the chip counted %d" % (st["n"], r.answers()))
            if any(int(st[k]) for k in ("fe", "pe", "ore")):
                r.bad.append("the receiver counts errors: fe=%s pe=%s ore=%s" % (st["fe"], st["pe"], st["ore"]))
            if (int(st["ne"]) > 0) == (r.partner[2] == "1"):
                r.bad.append("noise flag %s times with ONEBIT = %s" % (st["ne"], r.partner[2]))
    good = [r for r in width if not r.missing and not r.bad]
    if len({r.L for r in good}) < 3:
        for r in rows:
            out += ["ROW %-20s %s" % (r.name, "MISSING" if r.missing else "; ".join(r.bad))] if r.missing or r.bad else []
        out.append("TIMER fewer than three lengths measured: no zone can be judged")
        out.append("UM_JUDGE g474 " + ("FAIL" if any(r.bad for r in rows) else "INCOMPLETE"))
        return out
    a, c, far = regress([(r.L, r.mean) for r in good])
    late = c / a
    for r in good:
        out.append("TIMER %-10s %5d steps sent, %10.3f periods measured, %+.3f from the line" % (r.name, r.L, r.mean, r.mean - a * r.L - c))
    out.append("TIMER %s: %.6f periods in a step (2.88 for exact clocks, %+.1f ppm); a pulse is %.2f steps (%.1f ns) longer at the pin" % (
        "OK" if far <= TIMER_TOL else "BAD", a, (a / 2.88 - 1) * 1e6, late, late * 20))
    if far > TIMER_TOL:
        for r in good:
            r.bad.append("the widths do not lie on a line")
    table = {}
    for r in [r for r in rows if r.kind == "moment" and not r.missing]:
        periods, over8, _, told = r.t
        looks, tb, tt = 8 if over8 else 16, periods / a, told / a
        if len(r.run["results"]) == 8 and r.run["end"] and not r.run["end"]["error"]:
            e = ends(r.run, tb, looks, late)
            z = um_rec.zones(r.run)
            s = um_rec.summary(z) if z else None
            off = [v for v in e if abs(v) > TOL]
            if off:
                r.bad.append("%d of 16 ends are more than %d steps from their place (%+d to %+d)" % (len(off), TOL, min(e), max(e)))
            if s is None:
                r.bad.append("no zone could be fitted")
            elif r.row.startswith("ctl_"):
                w = [v for v in ends(r.run, tt, looks, late) if abs(v) <= TOL]
                k = (s["bit"] / tt - 1) * 100
                want = (periods / float(told) - 1) * 100
                if w or abs(k - want) > 0.05:
                    r.bad.append("the control was not noticed: %d of 16 ends fit the told bit time, bit time %+.3f %%" % (len(w), k))
                r.note = "none of the 16 ends fits the told bit time, measured %+.3f %% (planted %+.2f %%)" % (k, want) if not w else ""
            if s:
                table.setdefault(r.row, []).append((e, s, tb, looks, int(r.st["ne"]), noise(r.run, tb, looks, late), len(r.run["thrown"]), r.answers()))
    for row, v in table.items():
        e = [x for t in v for x in t[0]]
        tb, looks = v[0][2], v[0][3]
        mean = lambda i, f: sum(f(t[i]) for t in v) / len(v)
        out.append("SETTING %-15s %d runs: ends %s; start %.3f bit (manual 0.500), width 1/%.1f bit (manual 1/%d), bit time %+.0f ppm; noise flag %d, expected about %d; %d characters, %d bursts thrown away" % (
            row, len(v), ", ".join("%+d: %d" % (k, e.count(k)) for k in sorted(set(e))), mean(1, lambda s: s["start"] + late / tb), tb / mean(1, lambda s: s["width"] * s["bit"]), looks,
            mean(1, lambda s: (s["bit"] / tb - 1) * 1e6), sum(t[4] for t in v), 0 if row.endswith("_one") else round(sum(t[5] for t in v)), sum(t[7] for t in v), sum(t[6] for t in v)))
    return verdict("g474", rows, out)


# ---------------------------------------------------------------- the converter
def conv(folder):
    rows, out, table = rows_of("conv", folder), [], {}
    for r in rows:
        if r.missing:
            continue
        rd, e = last(r.other, "ECHO_READY"), last(r.other, "ECHO_END")
        if rd is None or e is None:
            r.missing = True
            continue
        if e["in"] != e["out"] or int(e["in"]) != r.answers():
            r.bad.append("the PC read %s characters and wrote %s, the chip counted %d" % (e["in"], e["out"], r.answers()))
        if any(e[k] not in ("0", "?") for k in FLAGS):
            r.bad.append("the driver counts errors: " + " ".join("%s=%s" % (k, e[k]) for k in FLAGS))
        if "?" in [e[k] for k in FLAGS] and not os.environ.get("UM_DRY"):
            r.bad.append("no counters of the driver")
        if not r.run["thrown"]:
            want = {}
            for b in r.run["bursts"]:
                for c, n in ((0xFF << b["bit"] & 0xFF, b["small"]), (0xFF << b["bit"] + 1 & 0xFF, b["large"])):
                    want[c] = want.get(c, 0) + n
            got = {int(x.split(":")[0], 16): int(x.split(":")[1]) for x in e["chars"].split(",") if ":" in x}
            others = sum(b["other"] for b in r.run["bursts"])
            if not others and got != {c: n for c, n in want.items() if n}:
                r.bad.append("the characters that the PC read are not those that the chip counted")
        z = um_rec.zones(r.run) if len(r.run["results"]) == 8 and r.run["end"] and not r.run["end"]["error"] else None
        if z is None:
            r.bad.append("no zone could be fitted")
            continue
        s = um_rec.summary(z)
        real, told = (float(um_plan.conv_bit(b)) for b in r.t)
        if s["far"] > TOL:
            r.bad.append("a zone lies %.1f steps from the straight line" % s["far"])
        if abs(s["bit"] - real) > 0.001 * real + 0.15:
            r.bad.append("bit time %.3f steps, the driver sets %.3f" % (s["bit"], real))
        if r.row.startswith("ctl_"):
            k, want = (s["bit"] / told - 1) * 100, (real / told - 1) * 100
            if abs(k - want) > 0.1:
                r.bad.append("the control was not noticed: bit time %+.3f %%, planted %+.2f %%" % (k, want))
            r.note = "measured %+.3f %% (planted %+.2f %%)" % (k, want)
        first = (s["start"] + 1) * s["bit"]                      # start of the zone of bit 0 on the fitted line, in steps
        table.setdefault(r.row, []).append((first, s, real, r, rd))
    for row, v in table.items():
        f = [t[0] for t in v]
        if max(f) - min(f) > TOL:
            for t in v:
                t[3].bad.append("the first zone moves by %.1f steps between the rounds" % (max(f) - min(f)))
        c, w = mean95([t[0] for t in v]), mean95([t[1]["width"] * t[1]["bit"] for t in v])
        out.append("SPEED %-14s %d runs: bit %.3f steps (set %.3f); zone of bit 0 starts at %s steps = %.4f bit, %s steps wide = 1/%.2f bit; latency timer %s ms; %d characters, %d bursts thrown away" % (
            row, len(v), sum(t[1]["bit"] for t in v) / len(v), v[0][2], pm(c), c[0] / v[0][2], pm(w), v[0][2] / max(1e-9, w[0]), v[0][4].get("latency_timer"),
            sum(t[3].answers() for t in v), sum(len(t[3].run["thrown"]) for t in v)))
    return verdict("conv", rows, out + answers(table))


def answers(table):
    """What the runs say about the converter: p, late edge, N, which look, or why there is no answer."""
    count = {}                                                # speed: {round: (T, start of zone 0, width)}, good runs only
    for row, v in table.items():
        good = {t[3].name.rsplit("_r", 1)[1]: (t[2], t[0], t[1]["width"] * t[1]["bit"]) for t in v if not t[3].bad}
        if not row.startswith("ctl_") and good and len(good) >= len(v) - 1:
            count[row] = good
    names = sorted(count, key=lambda r: -count[r][min(count[r])][0])
    if len(names) < 3:
        return ["NO ANSWER only %d speeds count" % len(names)]
    every = [k for k in sorted(set.union(*(set(count[r]) for r in names))) if all(k in count[r] for r in names)]
    mean = lambda r, i: sum(x[i] for x in count[r].values()) / len(count[r])
    lines = [two_errors([[(count[r][k][0], count[r][k][i]) for r in names] for k in every], [(mean(r, 0), mean(r, i)) for r in names]) for i in (1, 2)]
    (k, uk, c, uc, far), (kw, ukw, cw, ucw, fw) = lines
    out = ["LINE start of zone 0 = (%.5f +- %.5f) T %+.2f +- %.2f steps, no speed farther than %.2f steps from it (%d speeds, %d whole rounds)" % (k, uk, c, uc, far, len(names), len(every)),
           "LINE width of a zone = (%.5f +- %.5f) T %+.2f +- %.2f steps, no speed farther than %.2f steps from it" % (kw, ukw, cw, ucw, fw)]
    p, big, small = k - 1, mean(names[0], 0), mean(names[-1], 0)
    why = "only %d speeds count" % len(names) if len(names) < 5 else "the slowest speed is only %.1f times slower than the fastest" % (big / small) if big < 8 * small else \
          "a speed lies %.2f steps from the line" % far if far > 1 else ""
    if why:
        out.append("NO ANSWER place and late edge: " + why)
    else:
        out.append("ANSWER place: the earliest read of data bit j is %.4f +- %.4f + j bits after the start edge (%.1f %% of the bit)" % (k, uk, 100 * p))
        out.append("ANSWER late edge: a low pulse is %.0f +- %.0f ns longer at the converter than the chip sent it" % (-20 * c, 20 * uc))
    n = 0
    if kw < 1 / 40.0:
        out.append("NO ANSWER looks: the zones do not grow with the bit (by %.4f +- %.4f of it); the receiver starts its clock with the start edge" % (kw, ukw))
    else:
        lo, hi = 1 / (kw + ukw), 1 / (kw - ukw) if kw > ukw else float("inf")
        if fw > 0.5:
            out.append("NO ANSWER looks: the width of a speed lies %.2f steps from the line (the zones say %.2f, between %.2f and %.2f)" % (fw, 1 / kw, lo, hi))
        elif abs(1 / kw - round(1 / kw)) <= 0.25 and hi - 1 / kw < 0.5 and 1 / kw - lo < 0.5:
            n = round(1 / kw)
            out.append("ANSWER looks: %d in a bit (the zones say %.2f, between %.2f and %.2f)" % (n, 1 / kw, lo, hi))
        else:
            out.append("NO ANSWER looks: the zones say %.2f, between %.2f and %.2f: not one whole number" % (1 / kw, lo, hi))
    m = p * n + 1
    if n and not why and abs(m - round(m)) <= 0.25:
        out.append("ANSWER which look: look %d of %d decides (%.2f +- %.2f)" % (round(m), n, m, n * uk))
    else:
        out.append("NO ANSWER which look" + (": %.2f +- %.2f of %d is not a whole number" % (m, n * uk, n) if n and not why else ""))
    return out




def verdict(part, rows, out):
    head = []
    for r in rows:
        if r.missing:
            head.append("ROW %-20s MISSING" % r.name)
        elif r.bad:
            head.append("ROW %-20s FAIL %s" % (r.name, "; ".join(r.bad)))
        elif getattr(r, "note", ""):
            head.append("ROW %-20s control noticed: %s" % (r.name, r.note))
    n, fail, miss = len(rows), sum(bool(r.bad) and not r.missing for r in rows), sum(r.missing for r in rows)
    out = head + out + ["ROWS %d good, %d failed, %d missing" % (n - fail - miss, fail, miss)]
    if not n:
        miss = 1
    return out + ["UM_JUDGE %s %s" % (part, "FAIL" if fail else "INCOMPLETE" if miss else "PASS")]


def one(part, folder, name):
    """A short line for one row while the run goes on. No verdict."""
    r = rows_of(part, folder, name)[0]
    if r.missing:
        return "%s MISSING" % name
    if r.kind == "width":
        st = last(r.other, "G474 ok stat width") or {}
        return "%s %s steps, timer n=%s lost=%s min=%s max=%s %s" % (name, r.run["thrown"][0]["L"] if r.run["thrown"] else "?", st.get("n"), st.get("lost"), st.get("min"), st.get("max"), "; ".join(r.bad))
    if last(r.other, "G474 ok stat n=" if part == "g474" else "ECHO_END") is None:
        r.bad.append("THE RECEIVER'S SIDE GAVE NO COUNTS")
    z = um_rec.zones(r.run) if len(r.run["results"]) == 8 else None
    if z is None:
        return "%s no zones; %s" % (name, "; ".join(r.bad))
    s = um_rec.summary(z)
    return "%s bit %.3f steps, zone at %.4f bit, 1/%.2f bit wide, bit 0: %d to %d, bit 7: %d to %d, thrown away %d %s" % (
        name, s["bit"], s["start"], s["looks"], z[0]["S"], z[0]["E"], z[7]["S"], z[7]["E"], len(r.run["thrown"]), "; ".join(r.bad))


# ---------------------------------------------------------------- the judge judged
def fake(part, folder, plant=None):
    """A whole evidence folder from the fast model. plant(name, kind, options) may change what the model is told for one row."""
    import numpy
    import um_model
    rng = numpy.random.default_rng(5)
    os.makedirs(os.path.join(folder, "run_main"))
    a, late = 2.88 * (1 + 12e-6), 1.93
    plan = um_plan.rows(part, 2)
    with open(os.path.join(folder, "plan.tsv"), "w") as f:
        for r in plan:
            f.write("\t".join(str(x) for x in (r["name"], r["kind"], r["limit"], "".join("%02x" % b for b in r["set"])) + tuple(r["partner"])) + "\n")
    for r in plan:
        o = {"late": late, "timer": late, "lose": 0.0}
        if r["kind"] == "width":
            o.update(tb=434.0, looks=16, silent=True)
        elif part == "g474":
            periods, over8, onebit, _ = um_plan.G474[r["row"]]
            o.update(tb=periods / a, looks=8 if over8 else 16)
        else:
            o.update(tb=float(um_plan.conv_bit(um_plan.CONV[r["row"]][0])), looks=10)
        if plant:
            plant(r["name"], o)
        log = um_model.board_log(r["set"], o["tb"], o["looks"], o["late"], rng, mid=o.get("mid"), lose=o["lose"], silent=o.get("silent", False), sharp=o.get("sharp", False))
        if r["kind"] == "width":
            L = int(log[2][6:10], 16)
            w = [int(x) for x in numpy.floor(a * (L + o["timer"]) + rng.random(1600))]
            base = w[0] - 16
            other = ["G474 ok width", "G474 ok stat width n=1600 lost=0 min=%d max=%d sum=%d base=%d out=0 h=%s" % (min(w), max(w), sum(w), base, ",".join(str(w.count(base + k)) for k in range(32)))]
        else:
            path = os.path.join(folder, "tmp")
            open(path, "w").write("\n".join(log) + "\n")
            run = um_rec.read(path); os.remove(path)
            n = run["set"][13] * len(run["bursts"]) + sum(t["answers"] for t in run["thrown"])
            if part == "g474":
                ne = 0 if onebit else int(noise(run, o["tb"], o["looks"], o["late"]))
                other = ["G474 ok set brr=%s over8=%s onebit=%s cr1=0 cr2=0 cr3=0 isr=0" % tuple(r["partner"]), "G474 ok stat n=%d fe=0 ne=%d pe=0 ore=0 late=0" % (n, ne)]
            else:
                c = {}
                for b in run["bursts"]:
                    for v, k in ((0xFF << b["bit"] & 0xFF, b["small"]), (0xFF << b["bit"] + 1 & 0xFF, b["large"])):
                        c[v] = c.get(v, 0) + k
                other = ["ECHO_READY baud=%s latency_timer=1 low_latency=1" % r["partner"][0], "ECHO_END in=%d out=%d reads=9 longest=9 chars=%s frame=0 overrun=0 parity=0 brk=0 buf_overrun=0 rx=%d tx=%d" % (
                    n, n, ",".join("%02x:%d" % (v, k) for v, k in sorted(c.items()) if k), n, n)]
        open(os.path.join(folder, "run_main", r["name"] + ".board.txt"), "w").write("\n".join(log) + "\n")
        open(os.path.join(folder, "run_main", r["name"] + ".partner.txt"), "w").write("\n".join(other) + "\n")


def selftest():
    top = tempfile.mkdtemp(prefix="um_judge.", dir="/dev/shm/jane_tmp" if os.path.isdir("/dev/shm/jane_tmp") else None)
    ok, k = True, 0

    def sub(row, side, old, new, count=1):
        """Changes the text of one file."""
        def f(folder):
            p = os.path.join(folder, "run_main", "%s.%s.txt" % (row, side))
            t = open(p).read()
            n = re.sub(old, new, t, count=count, flags=re.M)
            if n == t:
                raise SystemExit("selftest: nothing to change in %s" % p)
            open(p, "w").write(n)
        return f

    def opt(row, **kw):
        return lambda name, o: o.update(kw) if name.startswith(row) else None

    late1 = lambda name, o: o.update(mid=o["looks"] // 2 + 2) if name == "921600_x16_r2" else None
    exact = 1250 / 2.88
    cases = [
        ("g474", "nothing planted", None, None, "PASS", ""),
        ("g474", "one run looks one look later, the finest setting", late1, None, "FAIL", "ends are more than"),
        ("g474", "8 looks where 16 are set", opt("921600_x16_r1", looks=8), None, "FAIL", "ends are more than"),
        ("g474", "16 looks where 8 are set", opt("115200_x8_r1", looks=16, mid=9), None, "FAIL", "ends are more than"),
        ("g474", "bit time 0.2 % off in one run", opt("115200_x16_r2", tb=exact * 1.002), None, "FAIL", "ends are more than"),
        ("g474", "the pulse 3 steps longer than the timer says", lambda n, o: o.update(late=o["timer"] + 3.0), None, "FAIL", "ends are more than"),
        ("g474", "the control is not slow", opt("ctl_slow_2pct_r1", tb=exact), None, "FAIL", "ends are more than"),
        ("g474", "one count changed", None, sub("57600_x16_r1", "board", r"^REC (b3.{4})64(00)", r"REC \g<1>63\2"), "FAIL", "do not add up"),
        ("g474", "one answer moved to the other count", None, sub("57600_x16_r1", "board", r"^REC (b3.{4})6400(0001)", r"REC \g<1>6301\2"), "FAIL", "its counts say"),
        ("g474", "one record missing", None, sub("230400_x16_r1", "board", r"^REC b2.*\n", ""), "FAIL", "records are missing"),
        ("g474", "late flag in the status", None, sub("230400_x16_r1", "board", r"^STATUS 70de8b00", "STATUS 70de8b08"), "FAIL", "late flag"),
        ("g474", "another setting in the chip", None, sub("230400_x16_r1", "board", r"^SETTING 00d904", "SETTING 00d905"), "FAIL", "not those of the plan"),
        ("g474", "the receiver was set to another speed", None, sub("230400_x16_r1", "partner", r"brr=625", "brr=624"), "FAIL", "not set as planned"),
        ("g474", "a character lost at the receiver", None, sub("230400_x16_r1", "partner", r"stat n=(\d+)", r"stat n=1\g<1>"), "FAIL", "characters back"),
        ("g474", "noise flag with ONEBIT = 1", None, sub("115200_x16_one_r1", "partner", r"ne=0", "ne=1"), "FAIL", "noise flag"),
        ("g474", "no noise flag with ONEBIT = 0", None, sub("115200_x16_r1", "partner", r"ne=\d+", "ne=0"), "FAIL", "noise flag"),
        ("g474", "the timer lost a pulse", None, sub("w651_ra", "partner", r"lost=0", "lost=1"), "FAIL", "every pulse"),
        ("g474", "a row was cut off", None, sub("57600_x16_r2", "board", r"^END complete", "END TIME_IS_UP"), "INCOMPLETE", "MISSING"),
        ("conv", "nothing planted", None, None, "PASS", ""),
        ("conv", "nothing planted: the place", None, None, "PASS", "ANSWER place: the earliest read of data bit j is 1."),
        ("conv", "nothing planted: the late edge", None, None, "PASS", "ANSWER late edge: a low pulse is 39 +- "),
        ("conv", "nothing planted: the looks", None, None, "PASS", "ANSWER looks: 10 in a bit"),
        ("conv", "nothing planted: which look", None, None, "PASS", "ANSWER which look: look 6 of 10"),
        ("conv", "16 looks, the 8th decides", lambda n, o: o.update(looks=16, mid=8), None, "PASS", "ANSWER which look: look 8 of 16"),
        ("conv", "a clock that starts with the edge", lambda n, o: o.update(sharp=True), None, "PASS", "\nNO ANSWER looks: the zones do not grow"),
        ("conv", "zones 1 % too wide, still 10 looks", lambda n, o: o.update(looks=9.9, mid=5.95), None, "PASS", "ANSWER looks: 10 in a bit"),
        ("conv", "zones of 9.6 looks", lambda n, o: o.update(looks=9.6, mid=5.8), None, "PASS", "\nNO ANSWER looks: the zones say 9."),
        ("conv", "zones between 10 and 11 looks", lambda n, o: o.update(looks=10.5, mid=6), None, "PASS", "\nNO ANSWER looks: the zones say 10."),
        ("conv", "10 looks at the slow speeds, 16 at the fast ones", lambda n, o: o.update(looks=16, mid=9) if o["tb"] < 200 else None, None, "PASS", "\nNO ANSWER looks: the width of a speed lies"),
        ("conv", "a late edge that is 3 steps longer at one speed", lambda n, o: o.update(late=o["late"] + 3) if n.startswith("460800") else None, None, "PASS", "\nNO ANSWER place and late edge: a speed lies"),
        ("conv", "answers get lost, but every loss is counted by both sides", opt("921600_r1", lose=0.0005), None, "PASS", ""),
        ("conv", "a character lost at the PC", None, sub("921600_r1", "partner", r"out=(\d+)", r"out=1\g<1>"), "FAIL", "the PC read"),
        ("conv", "a character changed on the way back", None, sub("921600_r1", "partner", r"chars=00:", "chars=01:"), "FAIL", "not those that the chip counted"),
        ("conv", "framing error in the driver", None, sub("921600_r1", "partner", r"frame=0", "frame=2"), "FAIL", "driver counts errors"),
        ("conv", "bit time 0.5 % off in one run", opt("57600_r2", tb=868.23 * 1.005), None, "FAIL", "the driver sets"),
        ("conv", "one round looks a tenth of a bit later", opt("230400_r2", mid=7), None, "FAIL", "between the rounds"),
        ("conv", "the control is not slow", opt("ctl_slow_2pct_r2", tb=433.854), None, "FAIL", "not noticed"),
        ("conv", "a row was cut off", None, sub("3000000_r2", "board", r"^END complete", "END TIME_IS_UP"), "INCOMPLETE", "MISSING"),
    ]
    try:
        for part, what, plant, edit, want, word in cases:
            k += 1
            folder = os.path.join(top, str(k))
            fake(part, folder, plant)
            if edit:
                edit(folder)
            out = (g474 if part == "g474" else conv)(folder)
            got = out[-1].split()[-1]
            good = got == want and any(l.startswith(word[1:]) if word[:1] == "\n" else word in l for l in out)
            ok &= good
            print("SELFTEST %s %s: %s -> %s" % ("ok  " if good else "BAD ", part, what, got))
            if not good:
                print("\n".join("    " + l for l in out[:12]))
            shutil.rmtree(folder)
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("UM_SELFTEST %s %d cases" % ("PASS" if ok else "FAIL", k))
    return 0 if ok else 1


def main(argv):
    if argv[1:] == ["selftest"]:
        return selftest()
    if len(argv) == 5 and argv[1] == "one":
        print(one(argv[2], argv[3], argv[4]))
        return 0
    if len(argv) != 3 or argv[1] not in ("g474", "conv"):
        raise SystemExit(__doc__)
    out = (g474 if argv[1] == "g474" else conv)(argv[2])
    print("\n".join(out))
    return 0 if out[-1].endswith("PASS") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
