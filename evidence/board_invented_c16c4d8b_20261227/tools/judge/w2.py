# Slowtail(w2) 판정기: 상대편 기록과 컴퓨터 기록을 명세 문장대로 맞춰 교환마다 맞고 틀림을 셈
"""python3 -I judge/w2.py <truth.json> <partner log> <computer log>

Numbers in brackets are sections of specs/w2/spec.md. notes/w2.md says why the limits are widened.
"""
import json
import sys

TICKS = 144.0                      # per us
STEP = 14400                       # ticks in one step of the count, 100 us (4)
LOOK = 14                          # ticks: record() notes a change 0 to 14 ticks after it
PLAY = 4                           # ticks: play() sets a wire within 4 ticks of the planned time
EDGE = 60 * 0.144                  # ticks: a change may be 60 ns off (2)
TAKE = 6500                        # us of the computer: the node takes a waiting byte within 5 ms (7), an exchange lasts 0.8 ms
DELAY = (8 * TICKS - PLAY, 20 * TICKS + LOOK + PLAY)      # start change of the answer (5)
FLAGS = {2: "N2P low before the answer", 4: "too many changes", 8: "two border changes in one cell",
         16: "answer ends low", 32: "first change is a rise", 64: "N2P low outside an answer"}
NAMES = ("header border", "header middle", "later border", "later middle")


def rol(b, n):
    n %= 8
    return ((b << n) | (b >> (8 - n))) & 0xFF


def check(body):
    c = 0
    for i, b in enumerate(body):
        c ^= rol(b, i)
    return c


def unhex(s):
    return bytes.fromhex(s.replace("-", ""))


def read_partner(path):
    """Lines "r k ..." of the microcontroller; other lines are not looked at."""
    out, end = {}, None
    for line in open(path, errors="replace"):
        w = line.split()
        try:
            if len(w) >= 13 and w[0] == "r":
                dev = [b - 256 if b > 127 else b for b in unhex(w[12])]
                out[int(w[1])] = {"dt": int(w[2]), "count": int(w[3], 16), "sent": int(w[4]), "late": int(w[5]),
                                  "flags": int(w[6], 16), "strays": int(w[7]), "delay": int(w[8]), "changes": int(w[9]),
                                  "bits": int(w[10]), "bytes": unhex(w[11]), "dev": dev}
            elif len(w) == 2 and w[0] == "end":
                end = int(w[1])
        except (ValueError, IndexError):
            pass
    return out, end


def read_computer(path):
    """All report bytes in their order, cut into reports (7): list of tuples of bytes. Also the longest time from giving
    commands to the next reading, for readings of one command report and for those of anything else."""
    data, slowest, other, given = [], 0, [], None
    for line in open(path, errors="replace"):
        w = line.split()
        if len(w) >= 3 and w[0] == "S" and w[1].isdigit():
            given = int(w[1])
        elif len(w) >= 3 and w[0] in "RTZ" and w[1].isdigit():
            b = unhex(w[2])
            if w[0] == "R" and given is not None and len(b) == 2 and b[0] in (0x81, 0xE0, 0xE1):
                slowest = max(slowest, int(w[1]) - given)
            elif given is not None:
                other.append((len(data), int(w[1]) - given))
            given = None
            data += b
    out, late, i = [], {}, 0
    while i < len(data):
        for start, time in other:
            if start == i:
                late[len(out)] = time              # this report was read so long after commands had been given
        c = data[i]
        size = 2 if c in (0x81, 0xE0, 0xE1, 0xE2) else 1
        if c == 0x90:
            size = 8 + data[i + 7] if i + 7 < len(data) else 8
        out.append(tuple(data[i:i + size]))
        i += size
    return out, slowest, late


def is_exchange(r):
    return r[0] in (0x90, 0xE2)


def align(expected, seen):
    """Which seen exchange report belongs to which exchange; a lost or an added report shifts nothing."""
    n, m = len(expected), len(seen)
    if n == m:
        return list(range(n))

    def cost(e, r):
        if e[0] != r[0]:
            return 3
        return 0 if (r[:2] == e[:2] and r[8:] == e[8:]) else 1

    best = [[2 * j for j in range(m + 1)]]
    for i in range(1, n + 1):
        row = [2 * i]
        for j in range(1, m + 1):
            row.append(min(best[i - 1][j - 1] + cost(expected[i - 1], seen[j - 1]), best[i - 1][j] + 2, row[j - 1] + 2))
        best.append(row)
    out, i, j = [None] * n, n, m
    while i and j:
        if best[i][j] == best[i - 1][j - 1] + cost(expected[i - 1], seen[j - 1]):
            out[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif best[i][j] == best[i - 1][j] + 2:
            i -= 1
        else:
            j -= 1
    return out


def command_report(c):
    if c[0] == "load":
        return (0x81, len(unhex(c[1])))
    return (0xE0, c[1]) if c[0] == "E0" else (0xE1, c[1])


def faulty(ex, wrong):
    """Field for the kind "faults": exchanges with a wanted mistake of the partner or the computer, and how many of them went as
    the text says."""
    those = [k for k, e in enumerate(ex)
             if e["code"] or e["drop"] or any(c[0] != "load" for c in e["cmd"] + e["race"])]
    return " faulty=%d/%d" % (len([k for k in those if k not in wrong]), len(those))


def main():
    truth = json.load(open(sys.argv[1]))
    ex, n = truth["ex"], truth["n"]
    partner, end = read_partner(sys.argv[2])
    reports, slowest, late = read_computer(sys.argv[3])

    expected = []
    for e in ex:
        p = unhex(e["payload"])
        expected.append((0xE2, e["code"]) if e["code"] else (0x90, e["kind"], 0, 0, 0, 0, 0, len(p)) + tuple(p))
    where = [i for i, r in enumerate(reports) if is_exchange(r)]
    match = align(expected, [reports[i] for i in where])

    wrong, checked, outside, answers = [], 0, 0, 0
    delays, spread, steps_off = [], [], []
    held = {None}                              # what the node may hold now: None or the data of a load
    rest = []                                  # race commands of the exchange before that were not yet reported
    now, node_zero, partner_zero, partner_full = 0, None, None, True
    computer_late = 0                          # commands that the computer gave too late for their exchange
    at = 0                                     # the first report that was not looked at yet

    for k, e in enumerate(ex):
        bad = []
        r = partner.get(k)
        slot = where[match[k]] if match[k] is not None else None
        # ---------------- the reports of commands up to the report of this exchange (7)
        if slot is None:
            bad.append("no report of this exchange")
            seen = []
        else:
            seen = reports[at:slot]
            at = slot + 1
        need, may = rest + e["cmd"], e["race"]
        got_cmds = [x for x in seen if not is_exchange(x)]
        if e["cmd"] and slot is not None and len(rest) <= len(got_cmds) < len(need) and late.get(slot, 0) <= TAKE:
            computer_late += 1                 # the request came first: lawful if the node did not have the bytes for 5 ms (7)
            need, may = need[:len(got_cmds)], need[len(got_cmds):] + e["race"]
        if len(got_cmds) < len(seen):
            bad.append("an exchange report too many: " + " ".join(bytes(x).hex() for x in seen if is_exchange(x)))
        before = 0
        if slot is not None:
            want = [command_report(c) for c in need + may]
            if len(got_cmds) < len(need) or got_cmds != want[:len(got_cmds)]:
                bad.append("command reports %s, not %s" % ([bytes(x).hex() for x in got_cmds], [bytes(x).hex() for x in want]))
                before = 0
            else:
                before = len(got_cmds) - len(need)
        for c in need + may[:before]:
            if c[0] == "load":
                held = {unhex(c[1])}
        rest = may[before:]
        if e["part"] or any(c[0] == "load" for c in rest):
            held = held | {None}               # the node may have taken N of the next load: then the old data is gone (7)

        # ---------------- the partner's side
        if r is None:
            wrong.append((k, e["cat"], bad + ["the partner did not do it"]))
            continue
        now += r["dt"]
        if r["late"] > 0.5 * TICKS:
            bad.append("the partner itself was late by %.1f us" % (r["late"] / TICKS))
        if partner_zero is not None and now - partner_zero >= 65535 * STEP:
            partner_full = True
        own = 65535 if partner_full else (now - partner_zero) // STEP
        if r["count"] != own:
            bad.append("the partner's own count %d, not %d" % (r["count"], own))
        for f, text in sorted(FLAGS.items()):
            if r["flags"] & f:
                bad.append(text)
        if r["strays"]:
            bad.append("%d changes on N2P outside an answer" % r["strays"])
        rep = reports[slot] if slot is not None else None

        if e["code"]:                          # ---------------- a bad frame: silence and one code (6)
            if r["changes"]:
                bad.append("an answer of %d changes to a bad frame" % r["changes"])
            if rep is not None and rep != (0xE2, e["code"]):
                bad.append("report %s, not e2%02x" % (bytes(rep).hex(), e["code"]))
        else:                                  # ---------------- a good request: one answer and one report (4, 5, 7)
            payload = unhex(e["payload"])
            count = None
            if rep is not None:
                if rep[0] != 0x90 or len(rep) < 8:
                    bad.append("report %s, not 90" % bytes(rep).hex())
                else:
                    count = rep[4] | rep[5] << 8
                    if rep[1] != e["kind"] or rep[2] | rep[3] << 8 != r["count"] or bytes(rep[8:]) != payload or rep[7] != len(payload):
                        bad.append("report %s: not what was sent (count %04x)" % (bytes(rep).hex(), r["count"]))
            a = r["bytes"]
            data = None
            if not r["changes"]:
                bad.append("no answer")
            elif r["bits"] % 8 or r["bits"] < 32 or len(a) != r["bits"] // 8 or check(a[:-1]) != a[-1]:
                bad.append("answer %s of %d bits: check or length" % (a.hex(), r["bits"]))
            else:
                answers += 1
                if a[0] == 0x81:
                    data = a[3:-1]
                elif a[0] != 0x80 or len(a) != 4:
                    bad.append("answer %s: kind or layout" % a.hex())
                if data not in held:
                    bad.append("answer data %s, held %s" % ("none" if data is None else data.hex() or "empty", sorted(
                        "none" if h is None else h.hex() or "empty" for h in held)))
                if rep is not None and rep[0] == 0x90 and len(rep) > 6 and rep[6] != (0 if data is None else 1):
                    bad.append("U = %d" % rep[6])
                answer_count = a[1] | a[2] << 8
                if count is not None and count != answer_count:
                    bad.append("count %04x in the answer, %04x in the report" % (answer_count, count))
                count = answer_count
            if count is not None:              # one step and a thousandth, from the exact or the rounded time (4)
                if node_zero is None:
                    if count != 65535:
                        bad.append("count %04x before the first reset" % count)
                else:
                    t = (now - node_zero) / STEP
                    low, high = int(t) - 1 - t / 1000, t + 1 + t / 1000
                    if not min(low, 65535) <= count <= max(high, 0) or (low >= 65535 and count != 65535):
                        bad.append("count %d after %.2f steps" % (count, t))
                    if t < 65000:
                        steps_off.append(count - t)
            if r["changes"]:
                checked += r["changes"]
                delays.append(r["delay"])
                if not DELAY[0] <= r["delay"] <= DELAY[1]:
                    outside += 1
                    bad.append("answer starts after %.2f us" % (r["delay"] / TICKS))
                for i, name in enumerate(NAMES):
                    small, large = r["dev"][2 * i:2 * i + 2]
                    if small > large:
                        continue               # there was none
                    spread += [small, large]
                    for d in (small, large):
                        if abs(d) > EDGE + LOOK:
                            outside += 1
                            bad.append("%s change %+d ns off" % (name, round(d / 0.144)))
            held = {None}                      # used up, also if the answer was lost (5)
            if e["kind"] == 1:
                node_zero = now                # the zero point moves for later requests (4)
                if r["flags"] & 1 and not e["drop"]:
                    partner_zero, partner_full = now, False
        if bad:
            wrong.append((k, e["cat"], bad))

    tail = reports[at:]
    want = [command_report(c) for c in rest]
    if tail != want and n:
        text = "after the last exchange: reports %s, not %s" % ([bytes(x).hex() for x in tail], [bytes(x).hex() for x in want])
        if wrong and wrong[-1][0] == n - 1:
            wrong[-1][2].append(text)
        else:
            wrong.append((n - 1, "end", [text]))
    ok = not wrong and len(partner) == n and end == n and reports
    info = " answers=%d" % answers
    if delays:
        info += " answer_after_us=%.2f..%.2f" % (min(delays) / TICKS, max(delays) / TICKS)
        info += " change_ns=%+d..%+d" % (round(min(spread) / 0.144), round(max(spread) / 0.144)) if spread else ""
    if steps_off:
        info += " count_steps=%+.2f..%+.2f" % (min(steps_off), max(steps_off))
    info += " command_report_ms=%.2f computer_late=%d" % (slowest / 1000.0, computer_late)
    those = set(k for k, _, _ in wrong)
    print("INV w2 %s %s exchanges=%d right=%d%s node_times_checked=%d outside=%d%s" % (
        truth["kind"], "PASS" if ok else "FAIL", n, n - len(those), faulty(ex, those) if truth["kind"] == "faults" else "",
        checked, outside, info))
    for k, cat, bad in wrong[:5]:
        print("  %d %s: %s" % (k, cat, "; ".join(bad)))


main()
