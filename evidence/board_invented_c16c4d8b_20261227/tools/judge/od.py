# inv_od 판정기: 상대편 기록과 컴퓨터 기록을 명세 문장대로 맞춰 교환마다 맞고 틀림을 셈
"""python3 -I judge/od.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/od/spec.md. notes/od.md says why the limits are widened.
"""
import json
import sys

US = 144.0                          # ticks
LOOK = 14 / US                      # us: a change is noted 0 to 14 ticks after it
SLOW = 18 / US                      # us: the same for the rise after our own hold
PLAY = 4 / US                       # us: our own changes are within 4 ticks of their time
RISE = 0.2                          # us: a wire that is let go is high after 0.1 to 0.2 us (INTERFACE 3), "at once" in the text
OURS = 0.1                          # us: our own rise may be so much later than the 0.1 us that the partner counts with
LOW, REST = 2, 5                    # ways to send a request, as in inv_od.c
NAMES = ("flags", "verdict", "bits", "bytes", "pause", "slack", "delay", "first", "fall0", "fall1", "rise0", "rise1", "low0", "low1",
         "high0", "high1", "held0", "held1", "off", "pull", "up", "giveup", "longbit", "long", "strays", "idle")
VERDICTS = ("right", "wrong check", "missing end", "wrong length", "aborted", "rejected", "nothing came", "node not ready")
ABORTED, REJECTED = 4, 5
FLAG = {1: "DATA low too early", 2: "a wire pulled during the request", 4: "DATA moved while CLK was high", 8: "DATA moved twice in one bit",
        16: "too many changes", 128: "CLK not pulled after the exchange before", 512: "DATA not let go after an abort",
        1024: "the node was not busy before the first command", 2048: "DATA low between two frames"}
CLK_HIGH = 256
NO_PULL, BY_HAND = 32, 64


def unhex(s):
    return bytes.fromhex(s.replace("-", ""))


def read_partner(path):
    """Lines "r k ..." of the microcontroller; other lines are not looked at."""
    out, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        try:
            if len(w) == len(NAMES) + 2 and w[0] == "r":
                r = {}
                for name, x in zip(NAMES, w[2:]):
                    r[name] = int(x, 16) if name == "flags" else unhex(x) if name == "bytes" else int(x)
                out[int(w[1])] = r
            elif len(w) == 2 and w[0] == "end":
                end = int(w[1])
        except ValueError:
            pass
    return out, end


def read_computer(path):
    """All report bytes, cut into reports (7.3) as hex digits; the times (us) of the steps S and of the steps R (None: time was over)."""
    data, given, got = b"", [], []
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 3 and w[0] in "RTZ" and w[1].isdigit():
            data += unhex(w[2])
            got.append(int(w[1]) if w[0] == "R" else None)
        elif len(w) >= 3 and w[0] == "S" and w[1].isdigit():
            given.append(int(w[1]))
    return cut(data), given, got


def ready_after(ex, partner, given, got):
    """(5.2, 7.3) The partner's time from the last rise of an exchange to the next ready bus, less the computer's time from the report
    of that exchange to the last byte of the next load: what the report and the release of CLK took together, at most 500 + 300 us.
    The two clocks have no common zero, so the two cannot be told apart. The middle value of all: the computer can be held for some ms."""
    out = []
    for k in range(1, len(ex)):
        step, before, r = ex[k]["given"], ex[k - 1], partner.get(k)
        if step is None or before["abort"] or r is None or step >= len(given) or k > len(got) or got[k - 1] is None:
            continue
        out.append(r["idle"] / US - (given[step] - got[k - 1]))
    return sorted(out)[len(out) // 2] if out else None


def cut(data):
    out, i = [], 0
    while i < len(data):
        size = 2 + data[i + 1] if data[i] == 0x81 and i + 1 < len(data) else 2 if data[i] in (0x82, 0xE0, 0xE1) else 1
        out.append(data[i:i + size].hex())
        i += size
    return out


def resync(want, k, seen, at):
    """Where the reports of exchange k begin after a wrong one before it: at the nearest place where the next ones fit."""
    size = len(want[k - 1])
    for depth in (3, 2, 1):
        for p in sorted(range(at, len(seen) + 1), key=lambda p: abs(p - at - size)):
            rest = [t for g in want[k:k + depth] for t in g]
            if rest and seen[p:p + len(rest)] == rest:
                return p
    return min(at + size, len(seen))


def limits(e, r):
    """The node's times that this exchange shows (5): list of (name, value in us, low, high)."""
    out = []

    def add(name, value, low, high):
        out.append((name, value / US, low, high))

    held = set(range(1, 129)) if 0 in e["holds"] else set(e["holds"])
    if e["code"]:                                  # rejected (6); `up` counts from the last rise if the pull was not seen
        if r["flags"] & NO_PULL:
            add("CLK let go after a rejection, from the last rise", r["up"], 40 - PLAY, 55 + RISE + LOOK + PLAY + OURS)
        else:
            add("CLK pulled after a rejection", r["pull"], 20 - PLAY, 25 + LOOK + PLAY + OURS)
            add("CLK let go after a rejection", r["up"], 20 - LOOK, 30 + RISE + LOOK)
        return out
    add("answer after the request", r["delay"], 5 - PLAY, 10 + LOOK + PLAY + OURS)
    if r["bits"] or e["abort"] == 1:
        add("start mark to first fall", r["first"], 1.15 - LOOK, 1.35 + LOOK)
    if r["fall0"] <= r["fall1"]:
        add("fall of DATA", r["fall0"], 0.5 - LOOK, 0.75 + LOOK)
        add("fall of DATA", r["fall1"], 0.5 - LOOK, 0.75 + LOOK)
    if r["rise0"] <= r["rise1"]:
        add("rise of DATA", r["rise0"], 0.5 - LOOK, 0.75 + RISE + LOOK)
        add("rise of DATA", r["rise1"], 0.5 - LOOK, 0.75 + RISE + LOOK)
    if r["low0"] <= r["low1"]:
        add("low time", r["low0"], 1.19 - LOOK, 1.31 + RISE + LOOK)
        add("low time", r["low1"], 1.19 - LOOK, 1.31 + RISE + LOOK)
    if r["high0"] <= r["high1"]:
        add("high time", r["high0"], 1.19 - RISE - LOOK, 1.31 + LOOK)
        add("high time", r["high1"], 1.19 - RISE - LOOK, 1.31 + LOOK)
    if r["held0"] <= r["held1"]:
        add("high time after a hold", r["held0"], 1.19 - SLOW, 1.75 + LOOK)
        add("high time after a hold", r["held1"], 1.19 - SLOW, 1.75 + LOOK)
    if r["longbit"]:
        add("long high time", r["long"], 3.65 - (SLOW if r["longbit"] in held else RISE + LOOK), 3.85 + LOOK)
    if e["abort"]:
        if r["giveup"]:
            add("DATA let go after a long hold", r["giveup"], 100 - LOOK, 120 + RISE + LOOK)
        return out
    if r["off"]:
        add("DATA let go at the end", r["off"], 1.15 - (SLOW if e["bits"] in held else LOOK),
            (1.75 if e["bits"] in held else 1.35) + RISE + LOOK)
    add("CLK pulled after the answer", r["pull"], 20 - RISE - LOOK, 25 + LOOK)
    if r["up"]:
        add("CLK let go after the answer", r["up"], 10 - LOOK, 1e9)
    return out


def count(e, r):
    """How many times of the node were looked at in this exchange."""
    if e["code"]:
        return 1 if r["flags"] & NO_PULL else 2
    frame, bits = unhex(e["frame"]), []
    for i, b in enumerate(frame):
        bits += [b >> (j if 0 < i < 15 else 7 - j) & 1 for j in range(8)]
    n = min(r["bits"], len(bits))
    moves = 0 if r["flags"] & BY_HAND else sum(a != b for a, b in zip([0] + bits[:n], bits[:n]))
    held = n if 0 in e["holds"] else len([b for b in e["holds"] if b <= n])
    return 2 + 2 * n - held + moves + (r["off"] > 0) + (r["up"] > 0) + (r["giveup"] > 0)


def partner_side(e, r):
    """What the partner saw against what the text says; list of faults."""
    bad = [text for f, text in sorted(FLAG.items()) if r["flags"] & f]
    if r["strays"]:
        bad.append("%d changes while the node must leave the wires alone" % r["strays"])
    if r["flags"] & CLK_HIGH and e["low_after"]:
        bad.append("CLK not pulled after an abort")
    want = REJECTED if e["code"] else ABORTED if e["abort"] else e["fault"]
    if r["verdict"] != want:
        bad.append("the partner says %s, not %s" % (VERDICTS[r["verdict"]], VERDICTS[want]))
    bits = 0 if e["code"] else e["abort"] - 1 if e["abort"] else e["bits"]
    if r["bits"] != bits:
        bad.append("%d bits, not %d" % (r["bits"], bits))
    frame, full = unhex(e["frame"]), min(bits, r["bits"]) // 8
    if r["bytes"][:full] != frame[:full] or (bits % 8 and r["bits"] == bits and r["bytes"][full] != part(frame[full], full, bits % 8)):
        bad.append("answer %s, not %s" % (r["bytes"].hex(), frame[:(bits + 7) // 8].hex()))
    if (r["longbit"] == 12) != (e["fault"] == 3 and (bits >= 13 or e["abort"] == 13)):
        bad.append("long high time at bit %d" % r["longbit"])
    if bool(r["flags"] & NO_PULL) and not (e["abort"] or (e["code"] and e["how"] in (LOW, REST))):
        bad.append("CLK low too early")
    if e["code"] == 0 and not e["abort"] and frame[(bits - 1) // 8] >> ((bits - 1) % 8 if bits == 120 else 0) & 1 == 0 \
            and not r["off"] and not r["flags"] & BY_HAND:
        bad.append("DATA not let go at the end")
    if r["slack"] < 20:
        bad.append("the partner itself was late")
    if r["verdict"] != 7 and r["pause"] < 5 * US:
        bad.append("the partner itself started %.2f us after CLK rose" % (r["pause"] / US))
    return bad


def part(byte, place, n):
    """The first n bits of a byte on the wire, as the partner keeps them (3)."""
    keep = [j if 0 < place < 15 else 7 - j for j in range(n)]
    return sum(byte & 1 << j for j in keep)


def faulty(ex, wrong):
    """Field for the kind "faults": exchanges with a wanted mistake of the partner or the computer, and how many of them went as
    the text says."""
    those = [k for k, e in enumerate(ex) if e["cat"] != "good" or e["bad_commands"]]
    return " faulty=%d/%d" % (len([k for k in those if k not in wrong]), len(those))


def main():
    truth = json.load(open(sys.argv[1]))
    ex, n = truth["ex"], truth["n"]
    partner, end = read_partner(sys.argv[2])
    seen, given, got = read_computer(sys.argv[3])
    want = [cut(unhex(e["reports"])) for e in ex]
    wrong, checked, outside, answers, at, spread = {}, 0, 0, 0, 0, {}

    for k, e in enumerate(ex):                     # the reports come in one fixed order (7.3)
        size = len(want[k])
        if seen[at:at + size] == want[k]:
            at += size
        else:
            wrong.setdefault(k, []).append("reports %s, not %s" % (" ".join(seen[at:at + size]) or "none", " ".join(want[k])))
            at = resync(want, k + 1, seen, at) if k + 1 < n else at + size
    if at < len(seen):
        wrong.setdefault(n - 1, []).append("reports left over: " + " ".join(seen[at:at + 10]))

    for k, e in enumerate(ex):
        r = partner.get(k)
        if r is None:
            wrong.setdefault(k, []).append("the partner did not do it")
            continue
        bad = partner_side(e, r)
        if r["verdict"] == (REJECTED if e["code"] else ABORTED if e["abort"] else e["fault"]):
            answers += not e["code"]
            checked += count(e, r)
            for name, v, low, high in limits(e, r):
                a, b = spread.get(name, (v, v))
                spread[name] = (min(a, v), max(b, v))
                if not low <= v <= high:
                    outside += 1
                    bad.append("%s %.2f us" % (name, v))
        if bad:
            wrong.setdefault(k, []).extend(bad)

    late = ready_after(ex, partner, given, got)
    if late is not None and late > 800:
        wrong.setdefault(n - 1, []).append("report and release of CLK take %.0f us together, in the middle of all" % late)
    ok = not wrong and len(partner) == n and end == n and seen
    info = " answers=%d" % answers
    for name, short in (("answer after the request", "answer_us"), ("low time", "low_us"), ("high time", "high_us"),
                        ("high time after a hold", "after_hold_us"), ("long high time", "long_us"), ("CLK pulled after the answer", "busy_us"),
                        ("CLK let go after the answer", "ready_us"), ("CLK pulled after a rejection", "reject_us"),
                        ("CLK let go after a rejection", "reject_ready_us"), ("DATA let go after a long hold", "giveup_us")):
        if name in spread:
            info += " %s=%.2f..%.2f" % ((short,) + spread[name])
    pauses = [r["pause"] / US for r in partner.values() if r["verdict"] != 7]
    if pauses:
        info += " own_pause_us=%.2f.." % min(pauses)
    if late is not None:
        info += " report_and_ready_us=%.0f" % late
    print("INV od %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d%s" % (
        truth["kind"], "PASS" if ok else "FAIL", n, n - len(wrong), faulty(ex, wrong) if truth["kind"] == "faults" else "",
        checked, outside, info))
    for k in sorted(wrong)[:5]:
        e = ex[k]
        print("  %d %s how=%d stop=%d F=%d holds=%s abort=%d: %s" % (k, e["cat"], e["how"], e["stop"], e["fault"], e["holds"], e["abort"],
                                                                     "; ".join(wrong[k])[:400]))


main()
