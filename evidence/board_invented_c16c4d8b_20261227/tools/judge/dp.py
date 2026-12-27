# inv_dp 판정기: 상대편 기록과 컴퓨터 기록을 명세 문장대로 맞춰 교환마다 맞고 틀림을 셈
"""python3 -I judge/dp.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/dp/spec.md. notes/dp.md says why the limits are widened.
"""
import json
import sys

US = 144.0                          # ticks
LOOK = 14                           # ticks: a change is noted 0 to 14 ticks after it
PUT = 8                             # ticks: our own changes are within 8 ticks of their time
RISE = 21                           # ticks: a released wire is high after 0.15 us
OFFS = 2000                         # what the partner adds to signed numbers
FLAG = {2: "a character with A = B, a start bit 1 or a stop bit 0", 4: "wrong shape before the first character",
        8: "no next start edge", 16: "wires not released", 32: "two changes in one bit"}
GOOD, CHAINED, ANSWER, LATE = 1, 64, 128, 512


def crc(head, payload):
    r = 0
    for v, n in [(head, 12)] + [(b, 8) for b in payload]:
        for i in range(n):
            f = (r >> 11) ^ ((v >> i) & 1)
            r = (r << 1) & 0xFFF
            if f:
                r ^= 0xE09
    return r


def unhex(s):
    return bytes.fromhex(s.replace("-", ""))


def read_partner(path):
    names = ("flags", "start", "gap", "mark", "dmin", "dmax", "smin", "smax", "rel", "fights", "strays", "act")
    out, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        try:
            if len(w) >= 15 and w[0] == "r":
                r = dict(zip(names, [int(x) for x in w[2:14]]))
                c = w[14].replace("-", "")
                r["chars"] = [int(c[i:i + 4], 16) for i in range(0, len(c), 4)]
                out[int(w[1])] = r
            elif len(w) == 2 and w[0] == "end":
                end = int(w[1])
        except ValueError:
            pass
    return out, end


def read_computer(path):
    """All report bytes, cut into tokens: one report each, as hex digits (7)."""
    data = b""
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 3 and w[0] in "RTZ" and w[1].isdigit():
            data += unhex(w[2])
    out, i = [], 0
    while i < len(data):
        size = 2 if data[i] in (0x57, 0x44, 0x55, 0x45) else 1
        out.append(data[i:i + size].hex())
        i += size
    return out


# ---------------------------------------------------------------- the reports

def alternatives(e):
    """Every list of tokens that the text allows for this group: (tokens, answers of its exchanges or None)."""
    if e["alts"]:
        return [(e["before"] + t, a) for t, a in e["alts"]]
    t = e["tokens"]
    out = [t]
    if e["opt"]:
        out.append(t[:-1] + e["opt"] + t[-1:])
    if e["other"]:
        out += [x[:-1] + [e["other"]] for x in list(out)]
    return [(x, None) for x in out]


def fits(e, tokens, seen, at):
    """Do these tokens stand in the stream from `at` on? Floats (reports of commands given meanwhile) may stand anywhere."""
    part = list(seen[at:at + len(tokens) + len(e["floats"])])
    for f in e["floats"]:
        if f not in part:
            return False
        part.remove(f)
    return part == tokens


def resync(groups, g, seen, at, size):
    """Where the reports of group g begin after a wrong one of `size` tokens at `at`: near the planned place if one or two
    groups fit there, else at the first place where four or three fit."""
    for depth, near in ((4, None), (3, None), (2, 3), (1, 1)):
        places = range(at, len(seen) + 1)
        for p in sorted(places, key=lambda p: abs(p - at - size)):
            if near is not None and abs(p - at - size) > near:
                break
            if follows(groups, g, seen, p, depth):
                return p
    return min(at + size, len(seen))


def follows(groups, g, seen, at, depth):
    """Do the next `depth` groups fit one after the other?"""
    if depth == 0 or g == len(groups):
        return True
    e = groups[g]
    for tokens, _ in alternatives(e):
        if fits(e, tokens, seen, at) and follows(groups, g + 1, seen, at + len(tokens) + len(e["floats"]), depth - 1):
            return True
    return False


# ---------------------------------------------------------------- the node's frame

def frame_text(chars):
    return " ".join("%03x" % c for c in chars) or "nothing"


def check_answer(want, r):
    """Compares the frame that the partner got with what must come; returns a list of faults (2, 3, 5, 6)."""
    if want[0] == "nothing":
        return ["an answer (%s) to a wrong frame" % frame_text(r["chars"])] if r["flags"] & ANSWER else []
    if not r["flags"] & ANSWER:
        return ["no answer, %s expected" % want[0]]
    out = [text for f, text in sorted(FLAG.items()) if r["flags"] & f]
    payload = unhex(want[1]) if want[0] == "data" else b""
    head = {"ack": 3 << 7, "none": 5 << 7, "data": 4 << 7 | len(payload)}[want[0]]
    c = r["chars"]
    got, urgents = [], []
    for v in c[1:-1]:
        if v >> 8 == 15:
            urgents.append([len(got), v & 255])
        else:
            got.append(v)
    if not c or c[0] != head or got != list(payload) or c[-1] != crc(head, payload):
        out.append("frame %s, not %03x %s %03x" % (frame_text(c), head, payload.hex(), crc(head, payload)))
    must = want[2] if want[0] == "data" else []
    if [u for _, u in urgents] != [u for _, u in must] or any(m[0] not in (-1, u[0]) for m, u in zip(must, urgents)):
        out.append("urgent bytes %s, not %s" % (urgents, must))
    if any(u[0] >= len(payload) for u in urgents) or any(a[0] == b[0] for a, b in zip(urgents, urgents[1:])):
        out.append("an urgent byte at a place that is not allowed")
    if not r["flags"] & GOOD and not out:
        out.append("the partner did not take the frame")
    return out


def check_times(r):
    """The node's times (4): list of (name, value in us, low, high)."""
    wide = LOOK / US
    out = [("low gap after E", r["start"] / US, 200 - 3 - PUT / US, 600 + (LOOK + PUT) / US),
           ("low gap", r["gap"] / US, 51 - wide, 53 + wide),
           ("mark", r["mark"] / US, 25 - wide, 27 + wide),
           ("release after E", (r["rel"] - OFFS) / US, 26 - wide, 100 + RISE / US),
           ("change off its place", (r["dmin"] - OFFS) / US, -1 - wide, 1 + wide),
           ("change off its place", (r["dmax"] - OFFS) / US, -1 - wide, 1 + wide)]
    if len(r["chars"]) > 1:
        out += [("start edge to start edge", r["smin"] / US, 363 - wide, 390 + wide),
                ("start edge to start edge", r["smax"] / US, 363 - wide, 390 + wide)]
    return out


def changes(chars):
    """How many times of a right frame were looked at."""
    n = 5 + 8
    for i, v in enumerate(chars):
        bits = [0] + [v >> k & 1 for k in (range(11, -1, -1) if i == 0 else range(12))] + [1]
        n += (i > 0) + sum(a != b for a, b in zip(bits, bits[1:]))
    return n


def faulty(ex, wrong):
    """Field for the kind "faults": exchanges with a wanted mistake of the partner or the computer, and how many of them went as
    the text says."""
    those = [k for k, e in enumerate(ex) if e["cat"] != "good" or "4506" in e["before"]]
    return " faulty=%d/%d" % (len([k for k in those if k not in wrong]), len(those))


def main():
    truth = json.load(open(sys.argv[1]))
    ex, n = truth["ex"], truth["n"]
    partner, end = read_partner(sys.argv[2])
    seen = read_computer(sys.argv[3])
    first = [k for k, e in enumerate(ex) if e["group"]]
    groups = [ex[k] for k in first]
    wrong, checked, outside, answers, at = {}, 0, 0, 0, 0
    spread = {}

    for g, e in enumerate(groups):
        k0, bad = first[g], []
        members = [k0 + i for i in range(e["group"])]
        # ---------------- reports and answers must fit the same alternative
        alts = [(t, a or [e["answer"]]) for t, a in alternatives(e)]
        fit = [(t, a) for t, a in alts if fits(e, t, seen, at)]
        best = None
        for t, a in fit or alts:
            faults = [(k, x) for k, want in zip(members, a) if k in partner for x in check_answer(want, partner[k])]
            if best is None or len(faults) < len(best[1]):
                best = (t, faults)
        for k, x in best[1]:
            wrong.setdefault(k, []).append(x)
        if fit:
            at += len(best[0]) + len(e["floats"])
        else:
            want = alts[0][0] + e["floats"]
            wrong.setdefault(k0, []).append("reports %s, not %s" % (" ".join(seen[at:at + len(want)]) or "none", " ".join(want)))
            at = resync(groups, g + 1, seen, at, len(want))
    if at < len(seen):
        wrong.setdefault(n - 1, []).append("reports left over: " + " ".join(seen[at:at + 20]))

    for k, e in enumerate(ex):
        r = partner.get(k)
        if r is None:
            wrong.setdefault(k, []).append("the partner did not do it")
            continue
        bad = []
        if bool(r["flags"] & CHAINED) != bool(e["chain"]):
            bad.append("the partner itself did not break off as asked")
        if r["flags"] & LATE:
            bad.append("the partner itself was late")
        if r["fights"]:
            bad.append("the wires were not what the partner drove, %d times" % r["fights"])
        if r["strays"]:
            bad.append("%d changes while both sides had let go" % r["strays"])
        if r["act"] > 300 * US:
            bad.append("the partner itself used an urgent byte %.0f us after its stop bit" % (r["act"] / US))
        if r["flags"] & ANSWER and not r["flags"] & (4 | 8):
            answers += 1
            checked += changes(r["chars"])
            for name, v, low, high in check_times(r):
                a, b = spread.get(name, (v, v))
                spread[name] = (min(a, v), max(b, v))
                if not low <= v <= high:
                    outside += 1
                    bad.append("%s %.2f us" % (name, v))
        if bad:
            wrong.setdefault(k, []).extend(bad)

    ok = not wrong and len(partner) == n and end == n and seen
    info = " answers=%d" % answers
    for name, short in (("low gap after E", "gap_after_E_us"), ("change off its place", "change_us"),
                        ("start edge to start edge", "start_to_start_us"), ("release after E", "release_us")):
        if name in spread:
            info += " %s=%.2f..%.2f" % ((short,) + spread[name])
    print("INV dp %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d%s" % (
        truth["kind"], "PASS" if ok else "FAIL", n, n - len(wrong), faulty(ex, wrong) if truth["kind"] == "faults" else "",
        checked, outside, info))
    for k in sorted(wrong)[:5]:
        print("  %d %s T=%.1f [%s]: %s" % (k, ex[k]["cat"], ex[k]["T"] / US, ex[k]["frame"][:60], "; ".join(wrong[k])[:400]))


main()
