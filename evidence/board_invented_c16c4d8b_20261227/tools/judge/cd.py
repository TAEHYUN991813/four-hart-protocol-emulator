# inv_cd 시험의 판정: 파트너가 받은 요청, 노드의 시간, 컴퓨터가 받은 보고를 정답과 한 교환씩 비교하는 프로그램
"""python3 -I judge/cd.py <truth.json> <partner log> <computer log>

An exchange is right when the partner read exactly the request of the text, the node clocked exactly the answer pulses of the text,
every time of the node lies in its limits and the computer got exactly the report of the text.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). A wire that is let go rises through a resistor and is seen high 0.1 to 0.2 us
later; where such a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).

A request whose command waited has to start at the latest 500 us after the line is free and the report before it has reached the
computer (section 9). The computer is held for a few ms now and then, and nobody sees that on the wires. So a later start is counted
(late_starts), and it is wrong only when more than four and more than a quarter of the waiting requests are late, or when all requests
after the same report are late, three at least.
"""
import json
import sys

TICKS = 144.0
LOOK, RISE = 0.10, 0.15
WHY = ("HDR bit 7", "LEN", "pulse count", "parity", "CHK", "fall to fall", "CLK low 5 us")

# limits of the text in us, then the widening below and above
LIMITS = {
    "low": (1.15, 1.35, LOOK, LOOK),                    # section 2
    "period": (2.4, 2.6, LOOK, LOOK),                   # section 2
    "low fault 03": (2.4, 2.6, LOOK, LOOK),             # section 8
    "period fault 03": (3.65, 3.85, LOOK, LOOK),        # section 8
    "low fault 02": (39.0, 41.0, LOOK, LOOK),           # section 8
    "set 0": (0.525, 0.725, LOOK, LOOK),                # section 5: DATA goes low before the fall
    "set 1": (0.525, 0.725, RISE, LOOK),                # section 5: DATA is let go before the fall; seen later, so the time is shorter
    "release": (0.525, 0.725, LOOK, RISE),              # section 5: after R
    "turn": (5.0, 20.0, LOOK, LOOK),                    # section 6
    "after rise": (200.0, None, LOOK, 0),               # section 9
    "after high": (50.0, None, RISE, 0),                # section 9
}


def parity(b):
    return bin(b).count("1") & 1


def mix(data, start):
    """Section 4; the same step mixes and unmixes."""
    s = [(start >> i) & 1 for i in range(7)]            # s[0] is stage 1
    out = []
    for byte in data:
        r = 0
        for i in range(8):
            r |= (((byte >> i) & 1) ^ s[6]) << i
            s = [s[6] ^ s[3]] + s[:6]
        out.append(r)
    return out


def read_partner(path):
    """{k: fields} and the number of the end line"""
    rows, end = {}, None
    names = {"l": 4, "p": 3, "s": 9, "w": 3, "a": 9}
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 2 and w[0] == "end":
            end = int(w[1])
        if len(w) < 3 or w[0] != "r":
            continue
        try:
            e = {"state": int(w[2])}
            if e["state"]:
                e["why"], e["pulses"] = int(w[3], 16), int(w[4])
                e["bytes"] = [] if w[5] == "-" else list(bytes.fromhex(w[5]))
                bits = bytes.fromhex(w[6])
                e["parity"] = [(bits[i >> 3] >> (i & 7)) & 1 for i in range(len(e["bytes"]))]
                i = 7
                while i < len(w):
                    n = names[w[i]]
                    e[w[i]] = [int(v) for v in w[i + 1:i + 1 + n]]
                    if len(e[w[i]]) != n:
                        raise ValueError
                    i += n + 1
                if any(x not in e for x in names):
                    raise ValueError
            rows[int(w[1])] = e
        except (ValueError, KeyError, IndexError):
            continue
    return rows, end


def read_computer(path):
    """All report bytes, in order"""
    out = []
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 3 and w[0] in ("R", "T", "Z") and w[2] != "-":
            try:
                out += list(bytes.fromhex("".join(w[2:])))
            except ValueError:
                pass
    return out


def split_reports(stream):
    out, i = [], 0
    while i < len(stream):
        n = 1
        if stream[i] == 0:
            n = 2 + (stream[i + 1] if i + 1 < len(stream) else 0)
        out.append(bytes(stream[i:i + n]).hex())
        i += n
    return out


class Times:
    def __init__(self):
        self.checked = self.outside = 0
        self.starts = {}                                # the report before the pause: [the late starts, how many starts]
        self.seen = {}

    def check(self, name, ticks, count, wrong):
        """ticks: the smallest and the largest of `count` times"""
        lo, hi, wlo, whi = LIMITS[name]
        self.checked += count
        for t in sorted(set(ticks)):
            us = t / TICKS
            a, b = self.seen.get(name, (us, us))
            self.seen[name] = (min(a, us), max(b, us))
            if us < lo - wlo or (hi is not None and us > hi + whi):
                self.outside += 1
                wrong.append("%s %.3f us" % (name, us))

    def late(self):
        """The late starts, how many starts were waiting, and the late ones that are wrong"""
        late = [t for some, _ in self.starts.values() for t in some]
        n = sum(n for _, n in self.starts.values())
        if len(late) > 4 and 4 * len(late) > n:
            return late, n, late
        return late, n, [t for some, m in self.starts.values() if len(some) == m > 2 for t in some]


def latest(ex, rows, k):
    """The latest time in us, from the last rise before it, at which the report before request k has reached the computer (section 10), and
    the first byte of this report; None if we cannot know it, because the command came later."""
    bad = 0
    while ex[k]["early"] and ex[k - 1]["x"] is None:    # each bad command between them: 300 us more
        bad += 300
        k -= 1
    if not ex[k]["early"]:
        return None
    before = ex[k - 1]
    code, r = before["report"][:2], rows.get(before["x"])
    if code == "00":
        return 300 + 5000 + bad, code                   # the first byte, then the whole report
    if code == "08":
        return (r["a"][0] / TICKS if r and r["state"] else 100) + 300 + bad, code
    return (400 if code in ("01", "07") else 300) + bad, code


def judge_wires(e, r, times, known):
    wrong = []
    if r is None or not r["state"]:
        return ["no request came"]
    # the request, bit for bit
    want = list(bytes.fromhex(e["req"]))
    got = r["bytes"]
    raw = got[:2] + mix(got[2:-1], got[0] & 0x7F) + got[-1:] if len(got) > 3 else got
    if raw != want:
        wrong.append("request %s, not %s" % (bytes(raw).hex(), e["req"]))
    if r["pulses"] != 9 * len(want):
        wrong.append("%d request pulses, not %d" % (r["pulses"], 9 * len(want)))
    if r["parity"] != [parity(b) for b in raw]:
        wrong.append("parity bits %s" % "".join(map(str, r["parity"])))
    fault = e["fault"]
    if r["why"] != {0: 0, 1: 16, 2: 64, 3: 32}[fault]:
        wrong.append("the partner found: " + (", ".join(n for i, n in enumerate(WHY) if r["why"] >> i & 1) or "nothing"))
    # its times
    first, lmin, lmax, last = r["l"]
    n = r["pulses"]
    times.check("low fault 03" if fault == 3 else "low", [first], 1, wrong)
    times.check("low", [lmin, lmax], n - 2, wrong)
    times.check("low fault 02" if fault == 2 else "low", [last], 1, wrong)
    first, pmin, pmax = r["p"]
    times.check("period fault 03" if fault == 3 else "period", [first], 1, wrong)
    times.check("period", [pmin, pmax], n - 2, wrong)
    falls, fmin, fmax, rises, rmin, rmax, after, release, odd = r["s"]
    if falls:
        times.check("set 0", [fmin, fmax], falls, wrong)
    if rises:
        times.check("set 1", [rmin, rmax], rises, wrong)
    levels = [1] + [(b >> k) & 1 if k < 8 else parity(b) for b in want for k in range(9)]
    if (falls, rises) != (sum(a > b for a, b in zip(levels, levels[1:])), sum(a < b for a, b in zip(levels, levels[1:]))):
        wrong.append("%d falls and %d rises of DATA" % (falls, rises))
    if after != (levels[-1] == 0):
        wrong.append("%d changes of DATA after R" % after)
    elif after:
        times.check("release", [release], 1, wrong)
    if odd:
        wrong.append("%d changes of DATA where it must be steady" % odd)
    if known:
        times.check("after rise", [r["w"][1]], 1, wrong)
        times.check("after high", [r["w"][2]], 1, wrong)
    # the answer
    ready, turn, pulses, lmin, lmax, pmin, pmax, fights, strays = r["a"]
    if bool(ready) != bool(e["ready"] or e["kind"] == "late ready"):
        wrong.append("the partner's ready is wrong")
    if pulses != e["pulses"]:
        wrong.append("%d answer pulses, not %d" % (pulses, e["pulses"]))
    if pulses:
        times.check("turn", [turn], 1, wrong)
        times.check("low", [lmin, lmax], pulses, wrong)
        if pulses > 1:
            times.check("period", [pmin, pmax], pulses - 1, wrong)
    if fights:
        wrong.append("DATA was not what the partner sent at %d falls" % fights)
    if strays:
        wrong.append("%d changes in the pause or before the ready" % strays)
    return wrong


def wanted_fault(e):
    """The partner or the computer makes a mistake on purpose. A faulty request that the computer orders from the node is none."""
    return e["kind"] != "exchange" and not e["kind"].startswith("fault ")


def main():
    truth = json.load(open(sys.argv[1]))
    rows, end = read_partner(sys.argv[2])
    reports = split_reports(read_computer(sys.argv[3]))
    times, bad, right, known, handled = Times(), [], 0, False, 0
    ex = truth["exchanges"]
    for k, e in enumerate(ex):
        wrong = []
        if e["x"] is not None:
            r = rows.get(e["x"])
            wrong = judge_wires(e, r, times, known)
            if r and r["state"]:
                most = latest(ex, rows, k) if known else None
                if most:
                    rise, high = r["w"][1] / TICKS, r["w"][2] / TICKS
                    some = times.starts.setdefault(most[1], [[], 0])
                    some[1] += 1
                    if rise > max(most[0], rise - min(rise - 200, high - 50)) + 500 + LOOK:
                        some[0].append("  late start: exchange %d, %.1f us after the last rise, %.1f us after both wires are high" % (
                            k, rise, high))
                known = True
        got = reports[k] if k < len(reports) else "nothing"
        if got != e["report"]:
            wrong.append("report %s, not %s" % (got, e["report"]))
        if wrong:
            bad.append("  exchange %d (%s, x line %s): %s" % (k, e["kind"], e["x"], "; ".join(wrong)[:400]))
        else:
            right += 1
            handled += wanted_fault(e)
    lines = sum(e["x"] is not None for e in ex)
    other = []
    if len(reports) > len(ex):
        other.append("  %d reports more than commands, the first is %s" % (len(reports) - len(ex), reports[len(ex)]))
    if end != lines:
        other.append("  the partner's last line is `end %s`, not `end %d`" % (end, lines))
    late, waiting, too_late = times.late()
    times.outside += len(too_late)
    other += too_late[:2]
    ok = bool(ex) and right == len(ex) and not other and times.checked and not times.outside
    spans = " ".join("%s=%.3f..%.3f" % (n.replace(" ", "_"), a, b) for n, (a, b) in times.seen.items() if LIMITS[n][1] is not None)
    lows = " ".join("%s=%.1f.." % (n.replace(" ", "_"), a) for n, (a, b) in times.seen.items() if LIMITS[n][1] is None)
    faulty = " faulty=%d/%d" % (handled, sum(map(wanted_fault, ex))) if truth["kind"] == "faults" else ""
    print("INV cd %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d on_the_wires=%d late_starts=%d/%d %s %s" % (
        truth["kind"], "PASS" if ok else "FAIL", len(ex), right, faulty, times.checked, times.outside, lines,
        len(late), waiting, spans, lows))
    for line in (other + bad)[:5]:
        print(line)


if __name__ == "__main__":
    main()
