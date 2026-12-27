# clock phase 보드 시험의 판정기: G474 가 찍은 줄에서 탐색 기록과 쓰기·읽기 짝을 검사하고 줄마다 PASS, FAIL 을 내고 마지막에 PHASE_JUDGE 를 냄
"""usage: python3 -B judge_phase.py <plan_phase.tsv> <folder with <row>.txt>
From judge_tune.py of the run of 2026-12-26. Rules. A row whose log is not complete, or whose bytes did not follow each other without a pause, fails.
  every speed      the host's SPI unit has the clock and the clock phase of the plan (the phase is read back from its register)
  every search     48 rounds in the log; the host sent back what it had read, except the bit that a control turns
     of "tuned"    the 48 bits of the chip's record are the rounds in which the four bytes that it got back were right; first and last right
                   offset and the chosen one follow from these bits by the rule of the program; the bit length is within 0.15 clocks of the
                   true one; the record is the same after the pairs
     of the others the range comes from what the host read. The chip's record is not judged: it is read at the forced offset too
  every pairs run  for up to 2,000 pairs the counts of the G474 are those of its printed pairs
  right            no wrong read in any run
  wrong            at least half of the 2,000 reads wrong
  control_flip     the chip's record differs from what the host read in exactly the round in which one bit was turned
  hidden           the settings and seeds are those of the hash rule; every search as above; no wrong read in any round
  no gap           five bytes take 32 bits longer than one byte: the shortest transfers of both kinds are compared and the longest ones, each
                   within a quarter of a bit or 16 system clocks of the host (the resolution of its measurement), whichever is more
Told, not deciding (lines "TOLD"): the predicted ends (inside: both within 2 clocks), the two ranges at each clock, and whether one offset lies in all
ranges. Lines "COUNT ..." are for the comparison with recount_phase.pl. Exit code 0: PHASE_JUDGE PASS."""
import hashlib
import os
import re
import sys

PAT = [0xA5, 0x5A, 0xC3, 0x3C]
SETTINGS = [f"speed {s} {ph}" for s in ("72 6", "72 5", "48 4", "72 4", "40 3", "44 3") for ph in (0, 1)]      # numbers 0 to 11 of the row "hidden"
FIXED = -4                                                   # the offset of the program "fixed"
RANGES = []                                                  # every search of "tuned": (row, kHz, phase, first, last)


def s8(v):
    return v - 256 if v > 127 else v


def ends(bits, step):
    """The rule of the program: longest run of right rounds on the coarse grid (the first of two equal ones), then the two ends in single steps."""
    best, cur = (0, 16), 0
    for k in range(32):
        cur = cur + 1 if bits >> k & 1 else 0
        if cur > best[0]:
            best = (cur, k - cur + 1)
    n, first = best if best[0] else (1, 16)
    lo0, hi0 = (first - 16) * step - 4, (first + n - 1 - 16) * step - 3
    k = 39
    while k >= 32 and not bits >> k & 1:
        k -= 1
    if k < 32:
        lo = lo0 + 4
    else:
        while k > 32 and bits >> (k - 1) & 1:
            k -= 1
        lo = lo0 + k - 32
    k = 40
    while k < 48 and not bits >> k & 1:
        k += 1
    if k == 48:
        hi = hi0 + 3
    else:
        while k < 47 and bits >> (k + 1) & 1:
            k += 1
        hi = hi0 + k - 40
    return lo, hi, (lo + hi) >> 1


def blocks(path):
    """[(command, lines)] in the order of the log; a command counts only with its TUNE OK line."""
    r = []
    for line in open(path, encoding="utf8", errors="replace"):
        line = line.strip()
        m = re.match(r"# (?:[\d.]+ )?send (.*)", line)
        if m:
            r.append([m[1], [], False])
        elif r and line == "TUNE OK " + r[-1][0]:
            r[-1][2] = True
        elif r and line and not line.startswith("#"):
            r[-1][1].append(line)
    return r


def record(lines):
    b = {}
    for x in lines:
        m = re.fullmatch(r"TUNE RECORD ([123])((?: [0-9a-f]{2}){4})", x)
        if m:
            b[int(m[1])] = [int(v, 16) for v in m[2].split()]
    return b[1] + b[2] + b[3] if sorted(b) == [1, 2, 3] else None


def hidden_plan(rounds):
    """The commands that the hash rule gives: SHA-256 of "spi phase hidden <round>", its remainder by 12 is the setting, its first 32 bits the seed."""
    c = []
    for r in range(rounds):
        h = hashlib.sha256(f"spi phase hidden {r}".encode()).hexdigest()
        c += [SETTINGS[int(h, 16) % 12], "search", f"pairs 200 {int(h[:8], 16) or 1}"]
    return c


def judge(name, key, role, commands, window, folder):
    bad, text, wrongs, flip_ok, rec = [], [], [], None, None
    path = os.path.join(folder, name + ".txt")
    if not os.path.exists(path):
        return ["no log"], [], wrongs, None
    got = blocks(path)
    if [g[0] for g in got] != commands or not all(g[2] for g in got):
        return ["the log does not hold every command with its end"], [], wrongs, None
    if role == "hidden" and commands != hidden_plan(len(commands) // 3):
        bad.append("the commands are not those of the hash rule")
    bit = khz = len1 = phase = None
    host_says = ""

    def gapless(line, what):
        m = re.search(r"len5=(\d+)\.\.(\d+)$", line)
        if not m or not all(abs(int(v) - w - 32 * bit) <= max(bit // 4, 16) for v, w in zip(m.groups(), len1)):
            bad.append(f"{what}: a pause between bytes, or no duration")

    for c, lines, _ in got:
        w = c.split()
        if w[0] == "speed":
            m = re.search(r"TUNE SPEED sys_mhz=(\d+) br=(\d+) khz=(\d+) bit=(\d+) phase=(\d+) len1=(\d+)\.\.(\d+)", "\n".join(lines))
            if not m or int(m[1]) != 2 * int(w[1]) or int(m[4]) != 2 << int(w[2]) or m[5] != w[3]:
                bad.append("speed line: not the clock and phase of the plan")
                break
            khz, bit, phase, len1 = int(m[1]) * 1000 / int(m[4]), int(m[4]), int(m[5]), (int(m[6]), int(m[7]))
            host_says = f"{khz:.0f} kHz phase {phase}"
        elif w[0] == "search":
            flip = int(w[1]) if len(w) > 1 else None
            rd, wr = {}, {}
            for x in lines:
                m = re.fullmatch(r"TUNE K (\d+) R((?: [0-9a-f]{2}){5}) W((?: [0-9a-f]{2}){5})", x)
                if m:
                    rd[int(m[1])], wr[int(m[1])] = ([int(v, 16) for v in m[q].split()] for q in (2, 3))
            r = record(lines)
            if sorted(rd) != list(range(48)) or r is None:
                bad.append("search: rounds or record missing")
                continue
            for k in range(48):
                want = [0] + rd[k][1:]
                if k == flip:
                    want[1] ^= 1
                if wr[k] != want:
                    bad.append(f"round {k}: the host did not send back what it read")
            host = sum((rd[k][1:] == PAT) << k for k in range(48))
            back = sum((wr[k][1:] == PAT) << k for k in range(48))
            gapless(lines[-1], "search")
            if key != "tuned":
                lo, hi, off = ends(host, 2 if 50000 / khz < 32 else 4)
                used = FIXED if key == "fixed" else off + 12
                text.append(f"{host_says}: right from {lo} to {hi} as the host saw it, reply always at {used}" if key == "fixed" else
                            f"{host_says}: right from {lo} to {hi} as the host saw it, offset forced to {used}")
            else:
                chip = sum(v << (8 * i) for i, v in enumerate(r[:6]))
                lo, hi, off, step, bits = s8(r[6]), s8(r[7]), s8(r[8]), r[9], r[10] + r[11] / 256
                if chip != back:
                    bad.append(f"{host_says}: the chip's record {chip:012x} is not what came back {back:012x}")
                want = ends(chip, step)
                if step not in (2, 4) or (lo, hi, off) != want:
                    bad.append(f"{host_says}: ends {lo} {hi} {off}, by the rule {want}")
                if abs(bits - 50000 / khz) > 0.15:
                    bad.append(f"{host_says}: bit length {bits:.2f} instead of {50000 / khz:.2f}")
                flip_ok = flip is not None and chip ^ host == 1 << flip
                rec = r
                if flip is None:
                    RANGES.append((name, khz, phase, lo, hi))
                text.append(f"{host_says}: right from {lo} to {hi}, set to {off}, bit {bits:.2f} clocks")
            print(f"COUNT {name} search {lo} {hi} {off}" if flip is None else f"COUNT {name} search flipped {flip}")
            if window != "-":
                a, b = map(int, window.split(".."))
                text.append(f"predicted {a} to {b}: " + ("inside" if abs(lo - a) <= 2 and abs(hi - b) <= 2 else "OUTSIDE"))
        elif w[0] == "record":
            if key == "tuned" and record(lines) != rec:
                bad.append("the record changed during the pairs")
        elif w[0] == "pairs":
            m = re.search(r"TUNE PAIRS n=(\d+) seed=(\d+) wrong=(\d+) bits=(\d+) late1=(\d+) cmd=(\d+) crcw=(\w+) crcr=(\w+)", "\n".join(lines))
            if not m or [m[1], m[2]] != w[1:]:
                bad.append("pairs line")
                continue
            n, wrong, bits = int(m[1]), int(m[3]), int(m[4])
            if n <= 2000:
                d = [x.split() for x in lines if x.startswith("TUNE D ")]
                x = [int(v[3], 16) ^ int(v[4], 16) for v in d if len(v) == 5]
                if len(x) != n or [int(v[2]) for v in d] != list(range(n)):
                    bad.append("printed pairs missing")
                elif (sum(v != 0 for v in x), sum(bin(v).count("1") for v in x)) != (wrong, bits):
                    bad.append("the counts of the G474 are not those of its printed pairs")
            if (wrong == 0) != (m[7] == m[8]):
                bad.append("check sums and count disagree")
            wrongs.append((n, wrong))
            text.append(f"{wrong} of {n} reads wrong")
            print(f"COUNT {name} pairs {n} {w[2]} {wrong} {bits}")
            gapless(lines[-1], "pairs")
            if role == "hidden":
                print(f"ROUND {len(wrongs) - 1} " + "; ".join(text[-2:]))
    if not wrongs:
        bad.append("no pairs")
    if role == "hidden" and not bad:
        used = {(k, p) for r, k, p, _, _ in RANGES if r == name}
        text = [f"{len(wrongs)} rounds with {len(used)} different settings, {sum(v for _, v in wrongs)} of {sum(n for n, _ in wrongs)} reads wrong"]
    return bad, text, wrongs, flip_ok


def told():
    """The ranges that the chip found, clock by clock, and the offsets that lie in all of them."""
    rows = [r for r in RANGES if r[0] != "hidden"]
    for khz in sorted({r[1] for r in rows}):
        two = {r[2]: r[3:] for r in rows if r[1] == khz}
        for ph, (lo, hi) in sorted(two.items()):
            miss = max(lo - FIXED, FIXED - hi, 0)
            print(f"TOLD {khz / 1000:g} MHz phase {ph}: the chip found {lo} to {hi}; the fixed {FIXED} lies " + (f"{miss} clocks outside" if miss else "inside"))
    for what, some in (("the rows of tuned", rows), ("every search of tuned, hidden rounds too", RANGES)):
        if not some:
            continue
        first, last = max(r[3] for r in some), min(r[4] for r in some)
        print(f"COUNT common {'rows' if some is rows else 'every'} {len(some)} {first} {last}")
        print(f"TOLD {what}, {len(some)} ranges: the latest begins at {first}, the earliest ends at {last}: " +
              (f"{last - first + 1} offsets lie in all of them" if last >= first else f"no offset lies in all of them, it misses by {first - last} clocks"))


def main(plan, folder):
    fail = 0
    for line in open(plan, encoding="utf8"):
        if line.startswith("#") or not line.strip():
            continue
        name, key, role, _, commands, window = line.rstrip("\n").split("\t")
        bad, text, wrongs, flip_ok = judge(name, key, role, commands.split(";"), window, folder)
        if role in ("right", "hidden") and any(w for _, w in wrongs):
            bad.append(f"{sum(w for _, w in wrongs)} wrong reads")
        if role == "wrong" and wrongs and wrongs[0][1] * 2 < wrongs[0][0]:
            bad.append("fewer than half of the reads are wrong")
        if role == "control_flip" and not flip_ok:
            bad.append("the turned bit did not show in exactly its round")
        if role not in ("right", "wrong", "hidden", "control_flip"):
            bad.append(f"unknown role {role}")
        fail += bool(bad)
        print(f"ROW {name} [{role}] {'FAIL' if bad else 'PASS'}: " + "; ".join(text + bad))
    told()
    print("PHASE_JUDGE " + ("FAIL" if fail else "PASS"))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
