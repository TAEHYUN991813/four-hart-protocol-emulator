# inv_w1 시험의 판정: 파트너가 읽은 노드 프레임, 겨룬 결과, 노드의 시간, 컴퓨터가 받은 보고를 정답과 한 교환씩 비교하는 프로그램
"""python3 -I judge/w1.py <truth.json> <partner log> <computer log>

An exchange is right when every start of the node came and ended as the text says, the partner read exactly the characters of the
text, every time of the node lies in its limits, nobody drove W where it must be quiet, and the computer got exactly the reports
of the text.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). W is let go, not driven high, and is seen high 0.1 to 0.2 us later; where such
a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).

A frame that waits for the free wire has to start 1500 to 1600 us after the last rise (section 8), if the computer has given its
command and has taken the report before. "An absent computer may thus delay the start": the computer is held for a few ms now and
then, and nobody sees that on the wire. So a later start is counted (late_starts), and it is wrong only when more than four and more
than a quarter of the waiting frames are late, or when all frames after the same report are late, three at least.
"""
import json
import sys

TICKS = 144.0
LOOK, RISE = 0.10, 0.15

# limits of the text in us, then the widening below and above
LIMITS = {
    "fall": (-0.1, 0.1, LOOK, LOOK),                    # section 5: from 26 x k after the start edge
    "rise": (-0.1, 0.1, LOOK, RISE),                    # section 5
    "step": (285.9, 286.1, LOOK, LOOK),                 # section 5: start edge to start edge
    "pause": (1500.0, None, RISE, 0),                   # section 8: W high before a start
}
WAITING = 1600.0                                        # section 8: the latest start if B lies before A (see `latest`)


def read_partner(path):
    """{k: fields} and the number of the end line"""
    rows, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 2 and w[0] == "end":
            end = int(w[1])
        if len(w) < 3 or w[0] != "r":
            continue
        try:
            e = {"state": int(w[2])}
            if e["state"]:
                part = {}
                for v in w[3:]:
                    if v in ("n", "p", "c", "t", "e") and v not in part:
                        part[v] = now = []
                    elif part:
                        now.append(v)
                e["starts"], e["won"], e["lost"], e["why"] = map(int, part["n"])
                e["pauses"] = list(map(int, part["p"]))
                c = part["c"][0]
                e["seen"] = [] if c == "-" else [c[i:i + 3] for i in range(0, len(c), 3)]
                e["t"], e["e"] = list(map(int, part["t"])), list(map(int, part["e"]))
                if len(e["t"]) != 9 or len(e["e"]) != 2 or len(e["pauses"]) != e["starts"]:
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
    """Section 10"""
    out, i = [], 0
    while i < len(stream):
        n = 1
        if stream[i] in (0x10, 0x11):
            n = 3 + (stream[i + 2] if i + 2 < len(stream) else 0)
        elif stream[i] in (0x20, 0x21):
            n = 2
        out.append(bytes(stream[i:i + n]).hex())
        i += n
    return out


class Times:
    def __init__(self):
        self.checked = self.outside = 0
        self.starts = {}                                # the report before the pause: [the late starts, how many starts]
        self.seen = {}

    def check(self, name, values, count, wrong):
        """values in us: the smallest and the largest of `count` times"""
        lo, hi, wlo, whi = LIMITS[name]
        self.checked += count
        for us in sorted(set(values)):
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


def latest(ex, k, s):
    """The longest pause before start s of exchange k in us, or None. The latest start is 100 us after A and B. The partner sees A (W
    high for 1500 us). B is before A when the frame is a repeat, or when its command waited in the queue: the final report before it
    is given at most 500 us after its cause. For the two cases in which this is later than A the truth has a longer pause."""
    if s:
        return WAITING
    return ex[k - 1]["after"] if ex[k]["early"] else None


def judge_wires(ex, k, r, times, first):
    e, wrong = ex[k], []
    if r is None or r["state"] != 2:
        return ["the partner did not come to the end of this exchange"]
    starts = e["starts"]
    won = sum(s == "won" for s in starts)
    lost = starts[-1] if starts and isinstance(starts[-1], int) else 0
    if (r["starts"], r["won"], r["lost"]) != (len(starts), won, lost):
        wrong.append("starts %d, won %d, lost at bit %d, not %d, %d, %d" % (r["starts"], r["won"], r["lost"], len(starts), won, lost))
    if r["seen"] != e["seen"]:
        at = next((i for i, (a, b) in enumerate(zip(r["seen"], e["seen"])) if a != b), min(len(r["seen"]), len(e["seen"])))
        wrong.append("node frame of %d characters, not %d; at character %d: %s, not %s" % (
            len(r["seen"]), len(e["seen"]), at, "".join(r["seen"][at:at + 3]) or "-", "".join(e["seen"][at:at + 3]) or "-"))
    if r["why"]:
        wrong.append("the partner found error %02d in the node's frame" % r["why"])
    for s, p in enumerate(r["pauses"]):
        if s or not first:
            times.check("pause", [p / TICKS], 1, wrong)
            most = latest(ex, k, s)
            if most is not None:
                before = e["reports"][s - 1] if s else ex[k - 1]["reports"][-1]
                some = times.starts.setdefault(before[:4] if before[0] == "2" else before[:2], [[], 0])
                some[1] += 1
                if p / TICKS > most + LOOK:
                    some[0].append("  late start: exchange %d, start %d, %.1f us after the last rise" % (k, s, p / TICKS))
    falls, fmin, fmax, rises, rmin, rmax, steps, smin, smax = r["t"]
    if falls:
        times.check("fall", [(fmin - 1000) / TICKS, (fmax - 1000) / TICKS], falls, wrong)
    if rises:
        times.check("rise", [(rmin - 1000) / TICKS, (rmax - 1000) / TICKS], rises, wrong)
    if steps:
        times.check("step", [smin / TICKS, smax / TICKS], steps, wrong)
    fights, strays = r["e"]
    if fights:
        wrong.append("the node drove W %d times while only the partner may" % fights)
    if strays:
        wrong.append("W fell %d times where it must be quiet" % strays)
    return wrong


def wanted_fault(e):
    """The partner or the computer makes a mistake on purpose."""
    return e["kind"] not in ("answer", "win", "lose", "four")


def main():
    truth = json.load(open(sys.argv[1]))
    rows, end = read_partner(sys.argv[2])
    reports = split_reports(read_computer(sys.argv[3]))
    times, bad, right, first, at, handled = Times(), [], 0, True, 0, 0
    ex = truth["exchanges"]
    for k, e in enumerate(ex):
        wrong = []
        if e["x"] is not None:
            wrong = judge_wires(ex, k, rows.get(e["x"]), times, first)
            first = False
        got = reports[at:at + len(e["reports"])]
        at += len(e["reports"])
        if got != e["reports"]:
            wrong.append("reports %s, not %s" % (" ".join(got) or "nothing", " ".join(e["reports"])))
        if wrong:
            bad.append("  exchange %d (%s, x line %s): %s" % (k, e["kind"], e["x"], "; ".join(wrong)[:400]))
        else:
            right += 1
            handled += wanted_fault(e)
    lines = sum(e["x"] is not None for e in ex)
    other = []
    if len(reports) > at:
        other.append("  %d reports too many, the first is %s" % (len(reports) - at, reports[at]))
    if end != lines:
        other.append("  the partner's last line is `end %s`, not `end %d`" % (end, lines))
    late, waiting, too_late = times.late()
    times.outside += len(too_late)
    other += too_late[:2]
    ok = bool(ex) and right == len(ex) and not other and times.checked and not times.outside
    spans = " ".join("%s=%.3f..%.3f" % (n.replace(" ", "_"), a, b) for n, (a, b) in times.seen.items())
    faulty = " faulty=%d/%d" % (handled, sum(map(wanted_fault, ex))) if truth["kind"] == "faults" else ""
    print("INV w1 %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d on_the_wires=%d starts=%d late_starts=%d/%d %s" % (
        truth["kind"], "PASS" if ok else "FAIL", len(ex), right, faulty, times.checked, times.outside, lines,
        sum(r.get("starts", 0) for r in rows.values()), len(late), waiting, spans))
    for line in (other + bad)[:5]:
        print(line)


if __name__ == "__main__":
    main()
