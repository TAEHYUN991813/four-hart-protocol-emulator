# inv_cb 시험의 판정: 파트너가 읽은 답 프레임, 노드의 시간과 시각 카운트, 컴퓨터가 받은 보고를 정답과 한 교환씩 비교하는 프로그램
"""python3 -I judge/cb.py <truth.json> <partner log> <computer log>

An exchange is one request with the commands before it. It is right when the replies to the commands and the reports of the request
are exactly those of the text, the answer frame has exactly the bursts of the text (or there is none), its time count is right, every
time of the node lies in its limits, and ANS is quiet everywhere else.

Widening. The microcontroller notes a change 0 to 14 ticks (0 to 0.1 us) after it, so a time between two edges that somebody drives
is wrong by at most 0.1 us in each direction (LOOK). ANS is let go, not driven high, and is seen high 0.1 to 0.2 us later; where such
a rise is one of the two edges, 0.15 us are allowed in that direction (RISE).
"""
import json
import sys

TICKS = 144.0
LOOK, RISE = 0.10, 0.15

# limits of the text in us, then the widening below and above
LIMITS = {
    "period": (27.5, 28.1, LOOK, LOOK),         # section 1: fall to fall
    "low": (13.4, 14.4, LOOK, RISE),            # section 1
    "gap": (330.0, 370.0, RISE, LOOK),          # section 1: last rise to next fall
    "turn": (1200.0, 1800.0, RISE, RISE),       # section 5: the request's last fall to the answer's first one; ours is known to 0.1 us
}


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
                part, now = {}, None
                for v in w[4:]:
                    if v in ("t", "a", "p", "l", "g", "z") and v not in part:
                        part[v] = now = []
                    else:
                        now.append(v)
                t, a = part["t"], part["a"]
                since = [None if v == "-" else int(v) for v in (t[1], a[1])]
                e.update(t=int(t[0], 16), since_q=since[0], since_a=since[1], turn=int(a[0]), bursts=int(a[2]), end=int(a[3]),
                         odds=int(a[4]), odd=int(a[5]), len=int(a[6]), bits=[] if a[7] == "-" else list(bytes.fromhex(a[7])))
                for name in "plgz":
                    e[name] = list(map(int, part[name]))
                if [len(e[name]) for name in "plgz"] != [3, 3, 3, 2]:
                    raise ValueError
            rows[int(w[1])] = e
        except (ValueError, KeyError, IndexError, AttributeError):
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
    """Section 6"""
    size = {0x61: 2, 0x66: 2, 0x3F: 2, 0x4E: 1, 0x53: 4, 0x45: 2}
    out, i = [], 0
    while i < len(stream):
        n = size.get(stream[i], 1)
        if stream[i] == 0x52:
            n = 5 + (stream[i + 4] if i + 4 < len(stream) else 0)
        out.append(bytes(stream[i:i + n]).hex())
        i += n
    return out


def check(body):
    k = 0
    for i, b in enumerate(body):
        k ^= ((b << (i % 8)) | (b >> (8 - i % 8))) & 0xFF
    return k


def count_is_right(t, since, wrong):
    """Section 4: the node's T, `since` us after the reference event. It may differ by 1 plus 0.1 % of the value, counted from the true
    time in ms or from its whole number."""
    if since is None:
        ok, want = t == 0xFFFF, "ffff"
    else:
        ms = since / 1000.0
        low, high = int(ms) - 1 - 0.001 * int(ms), ms + 1 + 0.001 * ms
        ok, want = min(low, 0xFFFF) <= t <= high or (t == 0xFFFF and high >= 0xFFFF), "%.1f to %.1f" % (low, high)
    if not ok:
        wrong.append("time count %d, not %s" % (t, want))


class Times:
    def __init__(self):
        self.checked = self.outside = 0
        self.seen = {}

    def check(self, name, values, count, wrong):
        """values in us: the smallest and the largest of `count` times"""
        lo, hi, wlo, whi = LIMITS[name]
        self.checked += count
        for us in sorted(set(values)):
            a, b = self.seen.get(name, (us, us))
            self.seen[name] = (min(a, us), max(b, us))
            if us < lo - wlo or us > hi + whi:
                self.outside += 1
                wrong.append("%s %.3f us" % (name, us))


def judge_wires(e, r, times, counts):
    """What the partner saw on ANS. Returns what is wrong, and the T of the answer."""
    wrong, t = [], None
    if r is None or r["state"] != 2:
        return ["the partner did not come to the end of this exchange"], None
    if e["t"] == "own":
        want = 0xFFFF if r["since_q"] is None else min(r["since_q"] // 1000, 0xFFFF)
        if r["t"] != want:
            wrong.append("the partner sent T = %d, not %d" % (r["t"], want))
    elif e["t"] is not None and r["t"] != e["t"]:
        wrong.append("the partner sent T = %d, not %d" % (r["t"], e["t"]))
    strays, between = r["z"]
    if strays:
        wrong.append("ANS was low %d times where it must be quiet" % strays)
    if between:
        wrong.append("ANS has %d falling edges 40 to 100 us after the one before, or stays low" % between)
    a = e["answer"]
    if a is None:
        if r["turn"] or r["bursts"]:
            wrong.append("an answer of %d bursts, but none is allowed" % r["bursts"])
        return wrong, None
    if not r["turn"]:
        return wrong + ["no answer"], None
    times.check("turn", [r["turn"] / TICKS], 1, wrong)
    for name, part in (("period", "p"), ("low", "l"), ("gap", "g")):
        n, lo, hi = r[part]
        if n:
            times.check(name, [lo / TICKS, hi / TICKS], n, wrong)
    data = list(bytes.fromhex(a["data"]))
    t = r["bits"][1] << 8 | r["bits"][2] if len(r["bits"]) > 2 else None
    if t is None:
        return wrong + ["an answer of %d bursts" % r["bursts"]], None
    if a["c"] == 0x80:
        if t != 1:
            wrong.append("time count %d after a reset, not 1" % t)
    else:
        count_is_right(t, r["since_a"], wrong)
        if r["since_a"] is not None:
            counts.append(t - r["since_a"] / 1000.0)
    body = [a["c"], t >> 8, t & 0xFF] + data
    want = body + [check(body) ^ (0xFF if a["fault"] == 1 else 0)]
    got = list(r["bits"])
    odd = (1, 0, 18) if a["fault"] == 3 else (0, 0, 0)
    if a["fault"] == 3 and got:                                 # 18 periods are written as a 0; what C is, the report tells
        got[0] |= a["c"] & 0x80
    if got != want:
        wrong.append("answer %s, not %s" % (bytes(got).hex(), bytes(want).hex()))
    if (r["odds"], r["odd"], r["len"]) != odd:
        wrong.append("%d bursts of a wrong length, the first is number %d with %d periods" % (r["odds"], r["odd"], r["len"]))
    end = 0 if a["fault"] == 2 else 48
    if r["end"] != end or r["bursts"] != 8 * len(want) + (end > 0):
        wrong.append("%d bursts and an end mark of %d periods, not %d and %d" % (r["bursts"], r["end"], 8 * len(want) + (end > 0), end))
    return wrong, t


def main():
    truth = json.load(open(sys.argv[1]))
    rows, end = read_partner(sys.argv[2])
    reports = split_reports(read_computer(sys.argv[3]))
    times, bad, right, at, handled, counts, answers = Times(), [], 0, 0, 0, [], 0
    ex = truth["exchanges"]
    for k, e in enumerate(ex):
        r = rows.get(e["x"])
        wrong, t = judge_wires(e, r, times, counts)
        answers += t is not None
        want = [c["reply"] for c in e["cmds"] if c["reply"]]
        for rep in e["reports"]:
            if rep.startswith("52") and r and r["state"]:
                rep = rep.replace("TTTT", "%04x" % r["t"])
            if rep.startswith("53") and t is not None:
                rep = rep.replace("TTTT", "%04x" % t)
            want.append(rep)
        got = reports[at:at + len(want)]
        at += len(want)
        if got != want:
            wrong.append("reports %s, not %s" % (" ".join(got) or "nothing", " ".join(want)))
        if wrong:
            bad.append("  exchange %d (%s, x line %s): %s" % (k, e["kind"], e["x"], "; ".join(wrong)[:400]))
        else:
            right += 1
            handled += e["mistake"]
    other = []
    if len(reports) > at:
        other.append("  %d reports too many, the first is %s" % (len(reports) - at, reports[at]))
    if end != len(ex):
        other.append("  the partner's last line is `end %s`, not `end %d`" % (end, len(ex)))
    ok = bool(ex) and right == len(ex) and not other and times.checked and not times.outside
    faulty = " faulty=%d/%d" % (handled, sum(e["mistake"] for e in ex)) if truth["kind"] == "faults" else ""
    spans = " ".join("%s=%.3f..%.3f" % (n, a, b) for n, (a, b) in times.seen.items())
    print("INV cb %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d answers=%d %s T_minus_ms=%s" % (
        truth["kind"], "PASS" if ok else "FAIL", len(ex), right, faulty, times.checked, times.outside, answers, spans,
        "%.2f..%.2f" % (min(counts), max(counts)) if counts else "-"))
    for line in (other + bad)[:5]:
        print(line)


if __name__ == "__main__":
    main()
