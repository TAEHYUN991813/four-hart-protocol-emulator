#!/usr/bin/env python3
# F446 디버그 포트 시험의 판정기: 보드 기록(보낸 명령과 받은 바이트 전부)을 시험 목록과 문서 값으로 다시 계산해 줄마다 맞은 단위와 틀린 단위를 세고 판정
"""usage: judge_f446dbg.py <plan.tsv> <record file or folder with board_*.txt> [...] [flip=<row id>]

It does not trust the record: from the seed in the plan it computes by itself every command that the chip had to be given and
every reply that is right, and compares both. flip=<row id> turns over one bit of what it expects in the middle unit of that
row, to show that one wrong bit is noticed. This tool shares no code with the board script, the target model or the second count.

Expected values and where they stand (RM0390 Rev 9):
  0x2BA01477  DPIDR of the serial wire port         33.8.3, p. 1287-1288
  0x4BA00477  IDCODE of the Cortex-M4 TAP           33.6.3, p. 1283
  0x421       DEV_ID, bits 11..0 of DBGMCU_IDCODE   33.6.1, p. 1283
  one more bit for each TAP in BYPASS               33.5,   p. 1282 ("adds 1 extra data bit in the data scan chain"), Table 243, p. 1284
  ACK 001 = OK, 100 = FAULT, sent LSB first         Table 246, p. 1287
  odd parity bits checked by the port               Tables 245 and 247, p. 1287
A written word must come back as it was written. CTRL/STAT: bits 31..28 (power-up requests and acknowledges) 1, bits 7, 5, 4, 1
(WDATAERR, STICKYERR, STICKYCMP, STICKYORUN) 0: their positions stand in the Arm debug interface document, not in RM0390.
Not known from a document, so only their constancy is judged (a unit with another value than most of its row is wrong): the
IDCODE of the boundary scan TAP and what an instruction scan captures. Only written down: REV_ID, the answer before DPIDR is read."""
import collections, glob, os, re, sys

DPIDR, DAP_ID, DEV_ID, BSC_SEEN = 0x2BA01477, 0x4BA00477, 0x421, 0x06421041
STICKY, POWER = 0x000000B2, 0xF0000000
args = [a for a in sys.argv[1:] if "=" not in a]
opt = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)


def le(v):
    return "".join("%02x" % (v >> s & 255) for s in (0, 8, 16, 24))


def word(h):
    return int.from_bytes(bytes.fromhex(h[:8]), "little")


def bits(h):
    v = int.from_bytes(bytes.fromhex(h), "little")
    return [v >> i & 1 for i in range(4 * len(h))]


def step(x):                              # xorshift32 (13, 17, 5): one new word per unit
    x ^= x << 13 & 0xFFFFFFFF
    x ^= x >> 17
    return (x ^ x << 5) & 0xFFFFFFFF


# one check: (command in hex, name of the check, value)
def script(kind, w, ntrst):
    n = le(~w & 0xFFFFFFFF)
    start = [("10", "reset", 0), ("02", "value", DPIDR)]
    end = [("06", "ctrl", 0)]
    if kind in ("jid", "jraw"):
        return [("010cff02", "none", 0), ("024800%02x" % (w & 255) + "ff" * 8, "idcode" if ntrst else "ones", w & 255), ("010201", "none", 0)]
    if kind == "jby":
        return [("010dff06", "none", 0), ("020900ff01", "ir", 0), ("010505", "none", 0), ("022200" + le(w) + "00", "bypass", w), ("010201", "none", 0)]
    if kind == "swid":
        return start
    if kind == "star":
        return start + [("05" + le(w), "ack", 1), ("07", "any", 0), ("0e", "value", w)] + end
    if kind == "sdcr":
        return start + [("05f8ed00e0", "ack", 1), ("0d" + le(w), "ack", 1), ("0f", "any", 0), ("0e", "value", w)] + end
    if kind == "smcu":
        return start + [("05002004e0", "ack", 1), ("0f", "any", 0), ("0e", "devid", 0)] + end
    if kind == "creq":
        return start + [("05" + le(w), "ack", 1), ("25" + n, "ack", 7)] + start + [("07", "any", 0), ("0e", "value", w)] + end
    if kind == "cdat":
        return start + [("05" + le(w), "ack", 1), ("45" + n, "ack", 1), ("06", "wdataerr", 0), ("07", "fault", 0), ("0008000000", "ack", 1)] + end + [("07", "any", 0), ("0e", "value", w)] + end
    if kind == "cnod":
        return [("10", "reset", 0), ("06", "seen", 0), ("02", "value", DPIDR)] + end
    raise SystemExit("unknown kind " + kind)


def check(name, want, r, seen, usual):
    """None when the reply r (hex) is right, else a short reason."""
    if r == "!":
        return "time-out"
    if name in ("none", "reset"):
        return None if r == ("00" if name == "reset" else "") else "reply"
    if name == "ack":
        return None if len(r) == 2 and int(r, 16) & 15 == want else "ACK %d instead of %d" % (int(r or "0", 16) & 15, want)
    if name in ("value", "any", "ctrl", "devid", "wdataerr", "fault", "seen"):
        if len(r) != 10:
            return "reply"
        v, st = word(r), int(r[8:], 16)
        seen["WAIT answers"] += st >> 4
        if name == "seen":
            seen["CTRL/STAT read before DPIDR: ACK %d" % (st & 7)] += 1
            return None
        if name == "fault":
            return None if st & 7 == 4 else "ACK %d instead of FAULT" % (st & 7)
        if st & 7 != 1:
            return "ACK %d" % (st & 7)
        if st & 8:
            return "read parity"
        if name == "value":
            return None if v == want else "value 0x%08X instead of 0x%08X" % (v, want)
        if name == "ctrl":
            return None if v & (POWER | STICKY) == POWER else "CTRL/STAT 0x%08X" % v
        if name == "wdataerr":
            seen["CTRL/STAT after a write with wrong parity 0x%08X" % v] += 1
            return None if v & 0x80 else "WDATAERR not set (0x%08X)" % v
        if name == "devid":
            seen["DBGMCU_IDCODE 0x%08X" % v] += 1
            return None if v & 0xFFF == DEV_ID else "DEV_ID 0x%03X" % (v & 0xFFF)
        return None
    if name == "ones":
        return None if r == "ff" * 9 else "TDO not all ones"
    if name == "ir":
        seen["IR capture 0x%03x" % int.from_bytes(bytes.fromhex(r), "little")] += 1
        return None if r == usual else "IR capture %s, others %s" % (r, usual)
    if name == "bypass":
        v = int.from_bytes(bytes.fromhex(r), "little")
        return None if len(r) == 10 and v == want << 2 else "%d of 34 bits differ" % bin(v ^ want << 2).count("1")
    if name == "idcode":
        if len(r) != 18:
            return "reply"
        dap, bsc, echo = word(r), word(r[8:]), int(r[16:], 16)
        if dap == DAP_ID and echo == want:
            seen["boundary scan IDCODE 0x%08X" % bsc] += 1
            return None if r[8:16] == usual else "boundary scan IDCODE 0x%08X, others 0x%08X" % (bsc, word(usual))
        return "IDCODE 0x%08X, boundary scan 0x%08X, echo %s" % (dap, bsc, "right" if echo == want else "wrong")


def early(r, e):
    """Fewest bits of e left out so that r is read (the target ran ahead by that many clocks) and the values of the bits left out."""
    best = {0: (0, ())}                   # offset: (skips, values)
    for i, b in enumerate(r):
        new = {}
        for off, (c, vals) in best.items():
            for extra in range(0, 4):
                k = i + off + extra
                if k < len(e) and e[k] == b and off + extra not in new or k < len(e) and e[k] == b and new[off + extra][0] > c + extra:
                    new[off + extra] = (c + extra, vals + tuple(e[i + off:k]))
        best = new
        if not best:
            return None
    return min(best.values())


def records(paths):
    out = {}
    for p in paths:
        for f in sorted(glob.glob(os.path.join(p, "board_*.txt"))) if os.path.isdir(p) else [p]:
            cur = None
            for line in open(f, errors="replace"):
                t = line.split()
                if not t:
                    continue
                if t[0] == "ROW":
                    cur = out.setdefault(t[1], {"head": [], "units": [], "end": []})
                    cur["head"].append(dict(x.split("=", 1) for x in t[2:]))
                elif t[0] == "U" and cur is not None:
                    cur["units"].append((t[1], [x.split(":", 1) for x in t[2:]]))
                elif t[0] == "END":
                    out.setdefault(t[1], {"head": [], "units": [], "end": []})["end"].append(dict(x.split("=", 1) for x in t[2:]))
    return out


plan = [l.rstrip("\n").split("\t") for l in open(args[0]) if l.strip() and not l.startswith("#")]
rec = records(args[1:])
verdicts, total = [], collections.Counter()
for rid, kind, prog, half, idle, n, seed, tries, ntrst, role in plan:
    n, tries, x, seen, why, fits = int(n), int(tries), int(seed, 16), collections.Counter(), collections.Counter(), collections.Counter()
    r = rec.get(rid)
    problems = []
    if not r or len(r["head"]) != 1 or len(r["end"]) != 1:
        problems.append("no complete record")
        r = r or {"head": [{}], "units": [], "end": [{}]}
    h = r["head"][0] if r["head"] else {}
    for k, v in (("kind", kind), ("prog", prog), ("half", half), ("idle", idle), ("n", str(n)), ("seed", seed), ("tries", str(tries)), ("ntrst", ntrst), ("role", role)):
        if h.get(k) != v:
            problems.append("%s is %s, plan %s" % (k, h.get(k), v))
    units = collections.OrderedDict()
    for tag, tr in r["units"]:
        units.setdefault(int(tag.split(".")[0]), []).append((int(tag.split(".")[1]), tr))
    if list(units) != list(range(n)):
        problems.append("%d units in the record, %d planned" % (len(units), n))
    right = first = used = wrongcmd = 0
    # the value that most units of the row show, for the two readings that no document gives: boundary scan IDCODE, IR capture
    col = {"jid": lambda t: t[1][1][8:16], "jraw": lambda t: t[1][1][8:16], "jby": lambda t: t[1][1]}.get(kind)
    usual = collections.Counter(col(tr) for v in units.values() for _, tr in v if len(tr) > 1).most_common(1)[0][0] if col and units else None
    example = None
    for k in range(n):
        x = step(x)
        if k not in units:
            continue
        want = script(kind, x, int(ntrst))
        if opt.get("flip") == rid and k == n // 2:
            want = [(c, nm, v ^ 0x10 if nm in ("value", "bypass", "idcode") and i == max(j for j, q in enumerate(want) if q[1] in ("value", "bypass", "idcode")) else v) for i, (c, nm, v) in enumerate(want)]
        used += len(units[k])
        if [t for t, _ in units[k]] != list(range(len(units[k]))) or len(units[k]) > tries:
            problems.append("unit %d: tries numbered wrongly" % k)
        for t, tr in units[k]:
            bad = None
            if [c for c, _ in tr] != [c for c, _, _ in want][:len(tr)] or (len(tr) < len(want) and tr[-1][1] != "!"):
                wrongcmd += 1
                bad = "commands differ from the plan"
            for (c, nm, v), (_, reply) in zip(want, tr):
                bad = bad or check(nm, v, reply, seen, usual)
                if bad:
                    break
            if t == 0 and not bad:
                first += 1
            if bad:
                why[re.sub(r"0x[0-9A-F]{8}", "0x..", bad)] += 1
                example = example or "unit %d.%d: %s" % (k, t, bad)
                if nm == "idcode" and len(reply) == 18:
                    f = early(bits(reply), bits("%s%s%02x" % (le(DAP_ID), le(BSC_SEEN), v)) + [1] * 12)
                    fits["explained by %d more clock edge%s, bits skipped: %d zeros, %d ones" % (f[0], "" if f[0] == 1 else "s", f[1].count(0), f[1].count(1)) if f else "not explained by up to 3 more clock edges at a place"] += 1
        right += not bad                      # a unit counts by its last try
    if wrongcmd:
        problems.append("%d units with commands that differ from the plan" % wrongcmd)
    e = r["end"][0] if r["end"] else {}
    if e.get("err", "0") != "0":
        problems.append("firmware ERR %s" % e["err"])
    good = right == n and not problems
    verdict = {"pass": "PASS" if good else "FAIL", "control": "SHOWN" if good else "NOT_SHOWN"}.get(role, "COUNTED" if not problems else "INCOMPLETE")
    verdicts.append((role, verdict))
    print("TALLY %s units=%d right=%d wrong=%d tries=%d" % (rid, len(units), right, len(units) - right, used))
    print("ROW %-13s %-4s %-22s %7.1f kHz  %4d of %d right%s  -> %s%s" % (rid, kind, prog, 12500.0 / int(half), right, n, "" if tries == 1 else " (%d at the first try, %d tries in all)" % (first, used), verdict, "" if not problems else "  [" + "; ".join(problems) + "]"))
    for title, c in (("wrong", why), ("seen", +seen), ("fit", fits)):
        for k, v in c.most_common(6):
            print("      %s: %d x %s" % (title, v, k))
    if example:
        print("      first wrong: %s" % example)
must = [v for r, v in verdicts if r in ("pass", "control")]
print("F446DBG_JUDGE %s: %d of %d rows that must pass did, %d of %d controls shown, %d rows only counted" % (
    "NONE" if all(r != "pass" for r, _ in verdicts) else "PASS" if all(v in ("PASS", "SHOWN") for v in must) else "FAIL",
    sum(v == "PASS" for r, v in verdicts), sum(r == "pass" for r, _ in verdicts), sum(v == "SHOWN" for r, v in verdicts), sum(r == "control" for r, _ in verdicts), sum(r not in ("pass", "control") for r, _ in verdicts)))
