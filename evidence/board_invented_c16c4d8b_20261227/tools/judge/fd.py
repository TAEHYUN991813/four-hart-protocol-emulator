# inv_fd 시험의 판정기: 정답 목록과 두 기록(상대, 컴퓨터)을 견주어 PASS / FAIL 한 줄과 처음 틀린 교환 다섯 줄을 출력
"""python3 -I judge/fd.py <truth.json> <partner log> <computer log>

An exchange is one transfer with what follows from it, or one mistake of the computer. It is right when ND was at the right level at every
CK fall and changed between the clocks only when the text says so, every such time lies in its limits, and the computer got exactly the
reports that the text says.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 97 ns) after it happened, never before, and its SEL edge comes 0 to 4 ticks
(28 ns) after the time that it counts from. So a noted time is up to 0.125 us too large: the upper limits are widened by WIDE = 0.13 us, the
lower ones by 0.03 us for rounding. The two clocks may differ by 100 parts in a million. ND goes high through a resistor: 0.1 to 0.2 us more
for each change from low to high.
"""
import difflib
import json
import sys

TICK = 1000 / 144.0                       # ns
LOOK, WIDE, ROUND, RISE = 97, 130, 30, 200
FIRST = 10                                # ticks: the times in <when> count from so long after the CK rise
HEAD = ["fall", "low", "before", "nd", "more", "lead", "high_min", "high_max", "low_min", "low_max", "changes"]


def ns(ticks):
    return ticks * TICK


def bits(text, n):
    b = bytes.fromhex("" if text == "-" else text)
    return [b[i >> 3] >> (i & 7) & 1 for i in range(n)]


def show(v):
    """Bits as bytes, the first bit lowest."""
    v = v + [0] * (-len(v) % 8)
    return "".join("%02x" % sum(v[i + k] << k for k in range(8)) for i in range(0, len(v), 8)) or "-"


def read_partner(path):
    rows, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        try:
            if len(w) >= 15 and w[0] == "r":
                r = {n: v if n in ("nd", "more") else int(v) for n, v in zip(HEAD, w[2:13])}
                n = min(r["changes"], 4)
                v = [int(t) for t in w[13:13 + 3 * n]]
                r["notes"] = [v[3 * i:3 * i + 3] for i in range(n)]
                if len(w) == 15 + 3 * n:
                    r["early"], r["when"] = w[-2], [] if w[-1] == "-" else list(bytes.fromhex(w[-1]))
                    rows[int(w[1])] = r
            elif len(w) == 2 and w[0] == "end":
                end = int(w[1])
        except ValueError:
            pass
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


class Times:
    """Counts the times of the node that were looked at, and those outside. Keeps the smallest and the largest of each kind."""

    def __init__(self):
        self.checked = self.outside = 0
        self.seen = {}

    def look(self, ok, wrong, text):
        self.checked += 1
        if not ok:
            self.outside += 1
            wrong.append(text)

    def keep(self, name, v):
        a, b = self.seen.get(name, (v, v))
        self.seen[name] = (min(a, v), max(b, v))

    def show(self, name, scale):
        a, b = self.seen.get(name, (0, 0))
        return "%.2f..%.2f" % (a / scale, b / scale) if scale > 1 else "%.0f..%.0f" % (a, b)


def changes_of(e, low, last):
    """The changes of ND outside the clocks that the text wants: name, level, from, to (ns after SEL fell; SEL rises at `low`)."""
    out = []
    if e["hold_ns"]:
        if not last:
            out.append(("release_e3", 1, 300000, 400000))                    # section 6, missing end
        return out
    if not last:
        out.append(("release", 1, low + 3000, low + 4500))                   # 4.2
    if e["mark"]:
        out.append(("mark", 0, low + 6000, low + 40000))
        if not e["taken"]:
            out.append(("release_e4", 1, low + 1000000, low + 1100000))      # section 5, answer not taken
    return out


def on_the_wires(e, r, up, times, wrong):
    """ND in one transfer and in the pause behind it; then whether the partner kept its own times. up = the SEL rise before this one."""
    n, low = e["clocks"], ns(r["low"])
    idle = 0 if e["pending"] else 1                                           # a waiting answer has its mark on ND
    if r["before"] != idle:
        wrong.append("ND is %s when SEL falls" % ("high, no mark" if idle == 0 else "low"))
    want = bits(e["nd"], n) if e["pending"] else [1] * n
    came = bits(r["nd"], n)
    if came != want:
        wrong.append("ND %s, right is %s%s" % (show(came), show(want), "" if e["pending"] else " (let go)"))
    if bits(r["more"], e["more"]) != [1] * e["more"]:
        wrong.append("ND low in the clocks after a missing end: %s" % r["more"])
    before = [idle] + want[:-1] if n else []
    if e["looks"] and n and came == want:
        pd = [1] + bits(e["request"], n)
        early = bits(r["early"], n)
        for k in range(n):
            if pd[k] == pd[k + 1] and (want[k] != before[k] or k == 0 and e["pending"]):
                times.look(early[k] == before[k], wrong, "ND takes bit %d less than 0.2 us after the CK rise" % k)
            if k < 65:
                t = r["when"][k]
                if want[k] < before[k]:                                       # goes low: seen by a look not later than 0.64 us
                    times.look(t > 0, wrong, "ND takes bit %d more than 0.5 us after the CK rise" % k)
                    if t:
                        times.keep("bit", ns(t + FIRST))
                elif want[k] == before[k] and t:
                    wrong.append("ND changes for a moment at bit %d" % k)
    last = want[-1] if n else idle
    right = changes_of(e, low, last)
    got = r["notes"]
    if [g[1] for g in got] != [c[1] for c in right] or r["changes"] != len(right):
        wrong.append("ND outside the clocks: %s; right is %s" % (
            ", ".join("%s at %.2f us" % ("high" if v else "low", (ns(t) - low) / 1000) for t, v, _ in got) or "no change",
            ", ".join("%s (%s)" % ("high" if c[1] else "low", c[0]) for c in right) or "no change"))
    else:
        for (t, v, blind), (name, _, a, b) in zip(got, right):
            t = ns(t)
            oldest = t - max(0, ns(blind) - LOOK)                             # not watched in between: the change can be that old
            slow = 1e-4 * b
            times.look(t >= a - ROUND - slow and oldest <= b + WIDE + slow + (RISE if v else 0), wrong,
                       "%s %.2f us after SEL %s" % (name, (t - (0 if e["hold_ns"] else low)) / 1000, "fell" if e["hold_ns"] else "rose"))
            times.keep(name, t - (0 if e["hold_ns"] else low))
    # the partner itself
    if r["lead"] < 45:
        wrong.append("PARTNER: play() called %d ticks ahead" % r["lead"])
    if e["looks"] and n and not (106 <= min(r["high_min"], r["low_min"]) and max(r["high_max"], r["low_max"]) <= 124):
        wrong.append("PARTNER: CK high %d to %d, low %d to %d ticks" % (r["high_min"], r["high_max"], r["low_min"], r["low_max"]))
    if abs(ns(r["fall"]) - up - e["gap_ns"]) > 10:
        wrong.append("PARTNER: SEL was high for %.0f ns, the list says %d" % (ns(r["fall"]) - up, e["gap_ns"]))
    if abs(low - e["hold_ns"]) > 10 if e["hold_ns"] else low > 200000:
        wrong.append("PARTNER: SEL was low for %.0f ns, the list says %s" % (low, e["hold_ns"] or "at most 200000"))


SIZE = {"90": 9, "e2": 2, "e5": 2}


def split(text):
    """The reports in a string of bytes. A byte that begins none stands alone."""
    out, i = [], 0
    while i < len(text):
        n = 2 * SIZE.get(text[i:i + 2], 1)
        out.append(text[i:i + n])
        i += n
    return out


def reports(data, got, rest):
    """What is wrong with the reports of each exchange. A lost byte shifts all later R steps, so the reports are laid beside the right
    ones in their order, not step by step. 7.2: a command report may come before or after the transfer reports of its neighbours."""
    wrong = {e["k"]: [] for e in data["exchanges"]}
    came = split("".join(g[2] for g in got) + rest)
    right = []
    for _, items in data["reads"]:
        free = [i for i in items if i[1] == "command between"]
        fixed = [i for i in items if i[1] != "command between"]
        orders = [fixed[:p] + free + fixed[p:] for p in range(len(fixed) + 1)] if free else []
        at = len(right)
        right += next((o for o in orders if [i[2] for i in o] == came[at:at + len(o)]), items)
    match = difflib.SequenceMatcher(None, [i[2] for i in right], came, autojunk=False)
    for how, a, b, c, d in match.get_opcodes():
        if how == "equal":
            continue
        for i in range(a, b):
            wrong[right[i][0]].append("report %s, right is %s" % (came[c + i - a] if c + i - a < d else "none", right[i][2]))
        for j in range(c + b - a, d):
            wrong[right[max(b - 1, 0)][0]].append("one report too many: %s" % came[j])
    if not any(wrong.values()):
        for g, (_, items) in zip(got, data["reads"]):
            if g[0] == "T":
                wrong[items[-1][0]].append("the report came late")
    return wrong


def both_logs(data, rows, gave, got):
    """The times of 7.2. The clocks of the two logs have their own zeros and may differ by 100 parts in a million; no report comes before its
    cause, so shift (partner's clock - computer's clock) is at least so large that all reports come after theirs. In truth it is up to 0.5 ms
    larger. Single late reports are only told, because a computer that was held explains them; if most reports of one kind are late, the node
    is slow. Returns what is outside, how many reports were looked at, and how many were late."""
    truth = data["exchanges"]
    fall = {e["k"]: ns(rows[e["x"]]["fall"]) / 1000 for e in truth if e["x"] in rows}
    rise = {k: v + ns(rows[truth[k]["x"]]["low"]) / 1000 for k, v in fall.items()}
    n_gave = max((g for g, _ in data["reads"]), default=0)
    if len(got) != len(data["reads"]) or len(gave) < n_gave:
        return ["the computer's log has %d S and %d R steps, right is %d and %d" % (len(gave), len(got), n_gave, len(data["reads"]))], 0, 0
    span = {"e3": (300, 900), "e4": (1000, 1600)}
    marks = []                                                               # (time in the computer's log, its cause) of transfer reports
    for (_, t, text), (_, items) in zip(got, data["reads"]):
        last = split(text)[-1][:2]
        own = [i for i in items if i[1] == "transfer" and i[2][:2] == last]
        if own and own[-1][0] in fall:
            k = own[-1][0]
            marks.append((t, last, (fall if last == "e3" else rise)[k], k))
    if not marks:
        return [], 0, 0
    least = lambda at: max(c + span.get(kind, (0, 500))[0] - t - 1e-4 * abs(at - t) for t, kind, c, _ in marks)
    bad, late, count = [], {}, {}
    for t, kind, c, k in marks:
        count[kind] = count.get(kind, 0) + 1
        late[kind] = late.get(kind, 0) + (t + least(t) > c + span.get(kind, (0, 500))[1] + 60)
    for (_, t, text), (steps, items) in zip(got, data["reads"]):
        k, why, _ = items[-1]
        if why in ("command", "command below") and split(text)[-1][:2] in ("81", "82", "e5"):
            since = gave[steps - 1]
            if why == "command below" and k in rise:                          # R21: only after SEL has risen
                up = rise[k] - least(t)                                       # in the computer's clock, at most 0.6 ms too late
                if t < up - 600:
                    bad.append("exchange %d: the command report comes %.1f ms before SEL rises (R21)" % (k, (up - t) / 1000))
                since = max(since, up)
            kind = "command" if len(items) == 1 else "commands in a row"
            count[kind] = count.get(kind, 0) + 1
            late[kind] = late.get(kind, 0) + (t > since + 500 * len(items) + 60)
    for kind in sorted(late):
        if late[kind] >= 4 and 2 * late[kind] > count[kind]:
            bad.append("%d of %d reports of the kind %s came later than 7.2 says" % (late[kind], count[kind], kind))
    return bad, sum(count.values()), sum(late.values())


def main():
    data = json.load(open(sys.argv[1]))
    truth = data["exchanges"]
    rows, end = read_partner(sys.argv[2])
    gave, got, rest = read_computer(sys.argv[3])
    times, right, bad = Times(), 0, []
    faults = handled = 0                          # exchanges with a wanted mistake, and those of them that went as the text says
    told = reports(data, got, rest)
    up = 0.0
    for e in truth:
        wrong = []
        if e["x"] >= 0:
            r = rows.get(e["x"])
            if r and up is not None:
                on_the_wires(e, r, up, times, wrong)
            else:
                wrong.append("nothing in the partner's log")
            up = ns(r["fall"] + r["low"]) if r else None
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
    outside, seen, late = ([], 0, 0) if any(told.values()) else both_logs(data, rows, gave, got)
    times.outside += len(outside)
    times.checked += seen
    bad += ["  " + text for text in outside]
    ok = right == len(truth) == data["n"] and right > 0 and not bad
    fine = [rows[e["x"]] for e in truth if e["x"] in rows and e["looks"] and e["clocks"]]
    print("INV fd %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d mark_us=%s release_us=%s release_e3_us=%s release_e4_us=%s "
          "bit_ns=%s partner_lead_ticks=%d partner_ck_ticks=%d..%d reports_late=%d" % (
              data["kind"], "PASS" if ok else "FAIL", len(truth), right,
              " faulty=%d/%d" % (handled, faults) if data["kind"] == "faults" else "", times.checked, times.outside, times.show("mark", 1000),
              times.show("release", 1000), times.show("release_e3", 1000), times.show("release_e4", 1000), times.show("bit", 1),
              min([r["lead"] for r in rows.values()] or [0]), min([min(r["high_min"], r["low_min"]) for r in fine] or [0]),
              max([max(r["high_max"], r["low_max"]) for r in fine] or [0]), late))
    for line in bad[:5]:
        print(line[:400])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
