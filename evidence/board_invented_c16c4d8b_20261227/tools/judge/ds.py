# inv_ds 시험의 판정기: 정답 목록과 두 기록(상대, 컴퓨터)을 견주어 PASS / FAIL 한 줄과 처음 틀린 교환 다섯 줄을 출력
"""python3 -I judge/ds.py <truth.json> <partner log> <computer log>

An exchange is right when the request came bit for bit as the text says, the computer got exactly the report that the text says, and
every time of the node that can be seen lies in its limits. The partner's own answer must also be the one of the list.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 97 ns) after it happened. A difference of two noted times is
therefore wrong by up to 97 ns, and the two clocks may differ by 100 parts in a million (20 ns over a frame): WIDE = 0.12 us.
"""
import difflib
import json
import sys

TICK = 1000 / 144.0          # ns
WIDE = 120                   # ns
LOOK = 97                    # ns, the largest delay of a noted time
QUIET = 100000               # ns, 5.1
FIELDS = ["at", "request", "bits", "verdict", "low", "high", "both", "before", "stray", "quiet", "after",
          "t1", "level1", "blind1", "t2", "level2", "blind2", "start", "lead", "changes", "end", "answer"]
VERDICT = ["good", "wrong check", "wrong header", "wrong coding", "broke off"]


def read_partner(path):
    rows, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) == len(FIELDS) + 2 and w[0] == "r":
            try:
                rows[int(w[1])] = {n: v if n in ("request", "answer") else int(v) for n, v in zip(FIELDS, w[2:])}
            except ValueError:
                pass
        elif len(w) == 2 and w[0] == "end":
            end = int(w[1])
    return rows, end


def read_computer(path):
    """The S steps (time) and the R steps (kind, time, hex), in order, and what came at the end without being waited for."""
    gave, got, rest = [], [], ""
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 2 and w[0] == "S":
            gave.append(int(w[1]))
        elif len(w) >= 2 and w[0] in "RT":
            got.append((w[0], int(w[1]), w[2] if len(w) > 2 and w[2] != "-" else ""))
        elif len(w) > 2 and w[0] == "Z" and w[2] != "-":
            rest += w[2]
    return gave, got, rest


def split(text):
    """The reports in a string of bytes: 06 CODE LEN and LEN bytes, or 15 and a number. Another byte stands alone."""
    out, i = [], 0
    while i < len(text):
        n = 6 + 2 * int(text[i + 4:i + 6] or "0", 16) if text[i:i + 2] == "06" else 4 if text[i:i + 2] == "15" else 2
        out.append(text[i:i + n])
        i += n
    return out


def reports(truth, got, rest):
    """What is wrong with the reports of each exchange. A report of a wrong length shifts all later R steps, so the reports are laid
    beside the right ones in their order, not step by step."""
    wrong = {e["k"]: [] for e in truth}
    if len(got) == len(truth) and not rest and all(g[2] == e["report"] for g, e in zip(got, truth)):
        for g, e in zip(got, truth):
            if g[0] == "T":
                wrong[e["k"]].append("the report came late")
        return wrong
    right = [(p, e["k"]) for e in truth for p in split(e["report"])]
    came = split("".join(g[2] for g in got) + rest)
    match = difflib.SequenceMatcher(None, [p for p, _ in right], came, autojunk=False)
    for how, a, b, c, d in match.get_opcodes():
        if how == "equal":
            continue
        for i in range(a, b):
            wrong[right[i][1]].append("report %s, right is %s" % (came[c + i - a] if c + i - a < d else "none", right[i][0]))
        for j in range(c + b - a, d):
            wrong[right[max(b - 1, 0)][1]].append("one report too many: %s" % came[j])
    return wrong


class Times:
    """Counts the times of the node that were looked at, and those outside."""

    def __init__(self):
        self.checked = self.outside = 0

    def look(self, n, ok, wrong, text):
        self.checked += n
        if not ok:
            self.outside += 1
            wrong.append(text)


def ns(ticks):
    return ticks * TICK


def on_the_wires(e, r, times, wrong):
    """The node's request and its times; then whether the partner did what the list says."""
    if r["stray"]:
        wrong.append("%d changes of ND or NS that belong to no frame" % r["stray"])
    if r["both"]:
        wrong.append("ND and NS changed at the same time")
    if r["before"]:
        wrong.append("ND, NS were at level %d before the request" % r["before"] if e["x"] else "ND or NS still high 1 ms after the start (5.1)")
    if r["bits"] != 128:
        wrong.append("the request has %d bits" % r["bits"])
        return
    if r["request"] != e["request"]:
        wrong.append("request %s, right is %s" % (r["request"], e["request"]))
    elif r["verdict"]:
        wrong.append("the partner found the request wrong: %s" % VERDICT[r["verdict"]])
    low, high = ns(r["low"]), ns(r["high"])
    text = "bit times off by %+.0f to %+.0f ns" % (low, high)
    times.look(127, low >= -100 - WIDE and high <= 100 + WIDE and high - low <= 200 + WIDE, wrong, text)
    back = int(e["request"][-2:], 16) & 1        # an odd check leaves the pair high
    if back and r["after"] == 1 and r["level1"] == 0 and r["changes"] and ns(r["start"]) < 3000:
        t = ns(r["t1"])                          # the partner was busy with an early answer: both changes came between two of its looks
        times.look(1, t - ns(r["blind1"]) <= 204800 + 100 + WIDE and t >= 205600 - 100 - WIDE, wrong,
                   "both wires go low between %.0f and %.0f ns after the first change" % (t - ns(r["blind1"]), t))
    elif r["after"] != 2 * back:
        wrong.append("%d changes of ND or NS after bit 127 instead of %d" % (r["after"], 2 * back))
    elif back:
        for name, at, level, right, want in (("strobe", "1", 1, 204800, 1), ("data", "2", 0, 205600, 0)):
            t = ns(r["t" + at])
            oldest = t - max(0, ns(r["blind" + at]) - LOOK)       # not watched in between: the change can be that old
            times.look(1, r["level" + at] == want and oldest <= right + 100 + WIDE and t >= right - 100 - WIDE, wrong,
                       "%s goes low %.0f ns after the first change (level %d)" % (name, t, r["level" + at]))
    if e["x"]:
        times.look(1, ns(r["quiet"]) >= QUIET - WIDE, wrong, "request only %.2f us after the last change of PD or PS" % (ns(r["quiet"]) / 1000))
    if e["answer"] == "-":
        if r["changes"]:
            wrong.append("PARTNER: it answered")
    elif not r["verdict"]:
        start, plan = ns(r["start"]), e["start_ns"]
        if r["answer"] != e["answer"]:
            wrong.append("PARTNER: it sent %s, the list says %s" % (r["answer"], e["answer"]))
        if abs(start - plan) > 40 and not (plan < start < 8900):  # an early answer may come a little later than the list says
            wrong.append("PARTNER: first change %.0f ns after Z, the list says %d" % (start, plan))
        if r["end"] or (r["lead"] < 45 and start > 9000):       # after an early change the node ignores the rest
            wrong.append("PARTNER: end level %d, play() called %d ticks ahead" % (r["end"], r["lead"]))


def report_from(e, r):
    """The moment C of 6.3 in the partner's clock, us."""
    z = ns(r["at"]) / 1000 + 203.2
    start = ns(r["start"]) / 1000
    error = e["report"][:4]
    if error == "1504":
        return z + 52
    if error == "1505":
        return z + start
    if error == "1506":
        bits = e["bits"] if e["bits"] < 128 else e["pause_bit"]
        return z + start + (bits - 1) * 1.6 + 4
    return z + start + 203.2


class Clocks:
    """The clocks of the two logs have their own zeros and may differ by 100 parts in a million. shift = partner's clock - computer's
    clock. No report comes before C of 6.3, and no request before its command or before the end of the last report (5.1), so the shift is
    known from both sides (to 0.15 ms)."""

    def __init__(self, reports, requests):        # pairs: time of the computer, bound of the shift
        self.reports, self.requests = reports, requests

    def least(self, t):
        return max(v - 1e-4 * abs(t - at) for at, v in self.reports)

    def most(self, t):
        return min(v + 1e-4 * abs(t - at) for at, v in self.requests)


def both_logs(truth, rows, gave, got):
    """The times that need both logs, each with the shift that is best for the node. Returns the largest time from "5.1 allows the request" to
    its first change, how many times were looked at, what is outside, and how many reports came later than 6.3 says. Single late reports
    are only told, because a computer that was held explains them; if most reports of one kind are late, the node is slow."""
    at = {e["k"]: report_from(e, rows[e["x"]]) for e in truth if e["x"] in rows}
    if not at or len(gave) <= truth[-1]["step"] or len(got) != len(truth):
        return 0, 0, [], 0
    first = {e["k"]: ns(rows[e["x"]]["at"]) / 1000 for e in truth if e["k"] in at}
    last = {e["step"]: e["k"] for e in truth}                     # an S is noted when its last byte was given
    clocks = Clocks([(got[k][1], at[k] - got[k][1]) for k in at],
                    [(gave[e["step"]], first[e["k"]] - gave[e["step"]]) for e in truth if e["k"] in at and last[e["step"]] == e["k"]]
                    + [(got[k - 1][1], first[k] - got[k - 1][1] + 15) for k in at if k]      # 5.1: 15 us before the report's end is seen
                    or [(0, 1e12)])
    worst, n, bad, late, count = 0, 0, [], {}, {}
    gap = max(clocks.least(got[k][1]) - clocks.most(got[k][1]) for k in at)
    if gap > 20:
        bad.append("a request came before its command or before the end of the last report, or a report before its cause (by %.0f us)" % gap)
    for e in truth:
        k, kind = e["k"], e["report"][:4] if e["report"][:2] == "15" else "06"
        t, before = got[k][1], got[k - 1][1] if k else 0
        since = at[k] - clocks.least(t) if k in at else max(gave[e["step"]], before)
        count[kind] = count.get(kind, 0) + 1
        late[kind] = late.get(kind, 0) + (t - since > sum(260 + 50 * len(p) for p in split(e["report"])))   # 300 + 60, 100 for each further byte
        if k in at:
            shift = clocks.most(gave[e["step"]])
            free = max(gave[e["step"]], before) + shift
            if e["x"]:
                free = max(free, first[k] - ns(rows[e["x"]]["quiet"]) / 1000 + 100)
            worst = max(worst, first[k] - free)
            if first[k] - free > 1010:
                bad.append("exchange %d: the request starts %.0f us after 5.1 allows it" % (k, first[k] - free))
            n += 1
    for kind in sorted(late):
        if late[kind] >= 4 and 2 * late[kind] > count[kind]:
            bad.append("%d of %d reports %s came later than 6.3 says" % (late[kind], count[kind], kind))
    return worst, n, bad, sum(late.values())


def main():
    data = json.load(open(sys.argv[1]))
    truth = data["exchanges"]
    rows, end = read_partner(sys.argv[2])
    gave, got, rest = read_computer(sys.argv[3])
    times, right, bad = Times(), 0, []
    faults = handled = 0                          # exchanges with a wanted mistake, and those of them that went as the text says
    told = reports(truth, got, rest)
    for e in truth:
        wrong = []
        if e["x"] >= 0:
            if e["x"] in rows:
                on_the_wires(e, rows[e["x"]], times, wrong)
            else:
                wrong.append("the partner saw no request")
        wrong += told[e["k"]]
        if wrong:
            bad.append("  exchange %d%s: %s" % (e["k"], " (%s)" % e["mistake"] if e["mistake"] else "", "; ".join(wrong)))
        else:
            right += 1
        if e["mistake"]:
            faults += 1
            handled += not wrong
    waves = sum(e["x"] >= 0 for e in truth)
    if end != waves:
        bad.append("  the partner's log ends with %s, right is %d" % (end, waves))
    worst, seen, late_or_early, late = (0, 0, [], 0) if any(told.values()) else both_logs(truth, rows, gave, got)
    times.outside += len(late_or_early)
    bad += ["  " + text for text in late_or_early]
    times.checked += seen
    ok = right == len(truth) == data["n"] and right > 0 and not bad
    q = [ns(r["quiet"]) / 1000 for k, r in rows.items() if k]
    s = [ns(rows[e["x"]]["start"]) / 1000 for e in truth if e["x"] in rows and rows[e["x"]]["changes"]]
    faulty = " faulty=%d/%d" % (handled, faults) if data["kind"] == "faults" else ""
    print("INV ds %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d bit_times_ns=%+.0f..%+.0f quiet_min_us=%.2f "
          "start_max_us=%.0f answers_us=%.2f..%.2f partner_lead_ticks=%d reports_late=%d" % (
              data["kind"], "PASS" if ok else "FAIL", len(truth), right, faulty, times.checked, times.outside,
              ns(min([r["low"] for r in rows.values()] or [0])), ns(max([r["high"] for r in rows.values()] or [0])), min(q or [0]), worst,
              min(s or [0]), max(s or [0]), min([r["lead"] for r in rows.values() if r["start"] > 1300] or [0]), late))
    for line in bad[:5]:
        print(line[:400])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
