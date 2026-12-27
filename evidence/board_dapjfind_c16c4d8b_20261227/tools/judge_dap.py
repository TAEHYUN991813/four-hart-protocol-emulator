#!/usr/bin/env python3
# 원본 기록(dap.log, openocd.txt, board.log)만 읽어 시험 줄마다 맞음/틀림을 정하는 판정기: 시드에서 목록과 기대 답을 다시 만들어 견줌
"""usage: python3 -B judge_dap.py <plan.tsv> <run folder>       a line for each clock of each row, DAP_ROW for each row, DAP_JUDGE for the run

Rules
1. A row leaves four raw records in run_main/<row>: dap.log (every command to ARM's code and its answer), openocd.txt (what OpenOCD printed, its
   exit code, the 64 bytes that it read back), board.log (what the FPGA board saw and did) and board_answers.txt. The judge reads the first three.
   What was asked and what must be answered is made again from the seed (pc/dap_lists.py), from the texts docs/swd.md and docs/jtag_tap.md.
2. A connection of OpenOCD over SWD is right when: the exit code is 0; no line has "Error", "Warn" or "error", except the known one that there is no
   processor to debug; it prints DPIDR 0x0bb11477, AP ID register 0x04770002, "MEM-AP APB2 or APB3", BASE 0x00000002 and "No ROM table present"; the
   64 random bytes that it wrote come back to it; the FPGA board finds the same 64 bytes in the memory of the chip; ARM's code got an OK for every
   transfer; and there were exactly 2 sequences on the wires that reset the line, those of a normal start.
3. A connection of OpenOCD over JTAG is right when: exit code and lines as in 2; it finds one device with IDCODE 0x4ba00477, IR length 4 and IR capture
   0x01; IDCODE, read once more by its number, is the same; a random pattern of 60 bits comes back through BYPASS one bit late; two values for USER
   arrive at the pins of the chip, and the values that the board then puts on the other pins are read; and exactly 2 resets.
4. The list of a clock is right when: the commands in the log are the ones of the list and nothing else (no reset and no repeat between them); every
   answer of ARM's code is the expected one, bit for bit; over SWD the memory of the chip, read by the FPGA board, is the expected one at the end,
   CTRL/STAT shows the power-up and no error, and the chip counted no protocol error during the list; over JTAG the pins show the last USER value.
5. The USER exchanges of a clock are right when both sides saw all values in the right order: the chip's pins the ones that were scanned in, the
   scans the ones that the board had put on the other pins.
6. A row (swd, swd_s2, jtag) passes when all its connections, lists and exchanges are right and no frame on the serial line was broken.
7. A control (ctl_*, one planted mistake in the chip) passes when OpenOCD or ARM's code reported it: OpenOCD with an exit code that is not 0 or with
   a line that rule 2 forbids, ARM's code with an answer that is not OK (WAIT, FAULT, no acknowledge, parity error, mismatch).
8. The run passes when every row passes. A row without its files fails."""
import gzip
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pc"))
sys.dont_write_bytecode = True
import dap_lists as L  # noqa: E402

RESETS = 2                                                            # DAP_SWJ_Sequence commands of one connection of OpenOCD
KNOWN = "Warn : gdb services need one or more targets defined"           # OpenOCD without a processor: no matter of the wires


def parts(path):
    """the commands of dap.log in the parts that dap_run.py marked: [(part, kHz, number, [(command, answer, clocks)])], and the broken frames"""
    out, broken = [("start", 0, 0, [])], 0
    for l in open(path) if os.path.exists(path) else gzip.open(path + ".gz", "rt"):          # packed in the evidence folder
        w = l.split()
        if w[0] == "P":
            out.append((w[2], int(w[3]), int(w[4]), []))
        elif w[0] == "Q":
            out[-1][3].append((bytes.fromhex(w[2]), bytes.fromhex(w[5]) if len(w) > 5 else b"", int(w[4])))
        elif w[0] == "X":
            broken += 1
    return out, broken


def refused(log):
    """answers of DAP_Transfer and DAP_TransferBlock whose last acknowledge is not a plain OK (ARM's code: 1 OK, 2 WAIT, 4 FAULT, 7 none, 8 parity, 16 mismatch)"""
    r = []
    for q, a, _ in log:
        if q[0] == 5 and len(a) > 2 and a[2] != 1:
            r.append(a[2])
        if q[0] == 6 and len(a) > 3 and a[3] != 1:
            r.append(a[3])
    return r


def resets(log):
    return sum(q[0] == 0x12 for q, _, _ in log)


def exact(log, commands):
    """how many answers are right, if the log holds exactly these commands"""
    if [q for q, _, _ in log] != [c[0] for c in commands]:
        return -1
    return sum(len(a) == len(w) and (a == w if m is None else all((x ^ y) & z == 0 for x, y, z in zip(a, w, m))) for (_, a, _), (_, w, m) in zip(log, commands))


def connections(path):
    out = []
    for block in re.split(r"^=== ", open(path, errors="replace").read(), flags=re.M)[1:]:
        head, _, text = block.partition("\n")
        m = re.match(r"(\d+) kHz connection (\d+), ([\d.]+) s, exit code (\S+), read back (\S+)", head)
        out.append((int(m[1]), int(m[2]), m[4], m[5], text))
    return out


def complaints(text):
    return [l for l in text.split("\n") if re.search(r"\bError\b|\bWarn\b|error", l) and l.strip() != KNOWN]


def clock(log):
    """kHz inside a run of bits: the difference between DAP_SWJ_Sequence of 256 and of 128 bits; and the average over the list"""
    t = {len(q): c for q, a, c in log if q[0] == 0x12 and len(q) in (34, 18)}
    return 128 / (t[34] - t[18]) * 144000 if len(t) == 2 else 0


def states(path):
    """what the chip's side said, in order: (what, text)"""
    return [tuple(l.split(None, 2)[1:]) for l in open(path) if len(l.split(None, 2)) == 3]


def swd_row(row, d, say):
    name, clocks, connects, amount, seed = row
    logs, broken = parts(d + "/dap.log")
    con = connections(d + "/openocd.txt")
    st = [re.match(r"\d+ mem (\w+) data0C (\w+)", t) for w, t in states(d + "/board.log") if w == "STATE"]
    st = [(m[1], m[2]) for m in st]
    good = broken == 0
    for khz in clocks:
        part, ok, bad = "%s %d" % (name, khz), 0, []
        for k in range(connects):
            c = [x for x in con if x[:2] == (khz, k)]
            log = [x for x in logs if x[:3] == ("ocd", khz, k)]
            want, mem = L.words(seed, part, k).hex(), st.pop(0)[0] if st else "-"
            text = c[0][4] if c else ""
            why = [n for n, v in (("exit code", c and c[0][2] == "0"), ("complaint", not complaints(text)), ("DPIDR", "SWD DPIDR 0x%08x" % L.DPIDR in text),
                                  ("IDR", re.search(r"AP ID register 0x04770002\s+Type is MEM-AP APB2 or APB3\s+MEM-AP BASE 0x00000002\s+No ROM table present", text)),
                                  ("read back", c and c[0][3] == want), ("memory of the chip", mem == want),
                                  ("acknowledge", len(log) == 1 and not refused(log[0][3])), ("resets", len(log) == 1 and resets(log[0][3]) == RESETS)) if not v]
            ok += not why
            bad += why
        line = "OpenOCD %d of %d connections right%s" % (ok, connects, " (%s)" % ", ".join(sorted(set(bad))) if bad else "")
        good &= ok == connects
        if amount:
            log = [x[3] for x in logs if x[:2] == ("list", khz)]
            log = log[0] if log else []
            l, mem, n = L.swd(seed, part, amount)
            head = L.start(khz, False)
            right = exact(log[len(head):-1], l) if exact(log[:len(head)], head) == len(head) and log[-1][0] == b"\x03" else -1
            got = log[len(head):-1]
            before, after = (st.pop(0) if st else ("-", "-") for _ in range(2))
            m = after[0] == b"".join(map(L.le, mem)).hex()
            p = before[1][26:28] == after[1][26:28] != "" and after[1][8:16] == "000000f0"
            took = sum(c for _, _, c in got)
            good &= right == len(l) and m and p
            line += "; ARM's code: %d transfers in %d commands, %d answers right, memory %s, protocol errors %s" % (n, len(l), right, "right" if m else "WRONG", "none" if p else "SEEN")
            line += "; clock %.0f kHz, average with the pauses %.0f kHz" % (clock(log), 46 * n / took * 144000 if took else 0)
        say("%s asked %d kHz: %s" % (name, khz, line))
    return good and broken == 0


def jtag_row(row, d, say, exchanges):
    name, clocks, connects, amount, seed = row
    logs, broken = parts(d + "/dap.log")
    con, last, good = connections(d + "/openocd.txt"), 0, broken == 0
    st = states(d + "/board.log")
    uos = [int(t.split()[-1], 16) for w, t in st if w == "UO"]
    armed, runs = [], []                                                    # what the board saw and set after each "arm" with values
    for w, t in st:
        if w == "ARM":
            armed.append([])
            runs += [armed[-1]] if not re.match(r"\d+ armed 0 ", t) else []
        elif w == "GPO" and armed:
            g = t.split()
            armed[-1].append((int(g[0], 16), int(g[2]) if len(g) > 2 else None))
    for khz in clocks:
        part, line = "%s %d" % (name, khz), ""
        if connects:
            uo, ui = L.user(seed, part + " ocd", 2 * connects, last)
            last, ok, bad = uo[-1], 0, []
            for k in range(connects):
                c = [x for x in con if x[:2] == (khz, k)]
                log = [x for x in logs if x[:3] == ("ocd", khz, k)]
                text = c[0][4] if c else ""
                x = int(L.words(seed, part, k)[:8].hex()[1:], 16)
                m = re.search(r"^BYPASS (\w+)", text, re.M)
                u = re.findall(r"^USER (\w+) (.+)", text, re.M)
                u = [(int(v, 16), int(s.split()[0], 16) & 0xEF, int(s.split()[-1], 16) & 0xEF) for v, s in u]
                why = [n for n, v in (("exit code", c and c[0][2] == "0"), ("complaint", not complaints(text)),
                                      ("chain", "chip.tap tap/device found: 0x%08x" % L.IDCODE in text and re.search(r"chip\.tap +Y +0x4ba00477 +0x4ba00477 +4 0x01  0x0f", text)),
                                      ("IDCODE", "IDCODE %08x" % L.IDCODE in text), ("BYPASS", m and int(m[1], 16) == x << 1 & (1 << 60) - 1),
                                      ("resets", len(log) == 1 and resets(log[0][3]) == RESETS), ("USER", u == [(uo[j], ui[j], ui[j + 1]) for j in (2 * k, 2 * k + 1)])) if not v]
                ok += not why
                bad += why
            b = runs.pop(0) if runs else []
            both = b == list(zip(uo, ui[1:]))
            good &= ok == connects and both
            line = "OpenOCD %d of %d connections right%s, the chip's side of USER %s" % (ok, connects, " (%s)" % ", ".join(sorted(set(bad))) if bad else "", "right" if both else "WRONG")
        if amount:
            log = ([x[3] for x in logs if x[:2] == ("list", khz)] or [[]])[0]
            l, last, n, cycles = L.jtag(seed, part, amount, L.rng(seed, part, "gpi").randrange(16))
            head = L.start(khz, True)
            got = log[len(head):] if exchanges else log[len(head):-1]          # without USER exchanges the command that ends the work is here
            right = exact(got, l) if exact(log[:len(head)], head) == len(head) and (exchanges or log[-1][0] == b"\x03") else -1
            u = uos.pop(0) == last if uos else False
            took = sum(c for _, _, c in got)
            good &= right == len(l) and u
            line += "; ARM's code: %d scans in %d commands, %d answers right, USER at the end %s" % (n, len(l), right, "right" if u else "WRONG")
            line += "; clock %.0f kHz, average with the pauses %.0f kHz" % (clock(log), cycles / took * 144000 if took else 0)
        if exchanges:
            log = ([x[3] for x in logs if x[:2] == ("user", khz)] or [[]])[0]
            uo, ui = L.user(seed, part + " list", exchanges, last)
            last, t, want = uo[-1], L.Tap(0), {}
            t.ir = 2
            for v in uo:
                t.p = []
                t.scan(False, 8, v)
                want[L.sequences(t.p)[0][0]] = v
            seen = [(want[q], a[2] & 0xEF) for q, a, _ in log if q in want and len(a) == 4]
            pairs = [x for i, x in enumerate(seen) if i == 0 or x != seen[i - 1]]
            right = pairs == [y for k, v in enumerate(uo) for y in ((v, ui[k]), (v, ui[k + 1]))]
            b = runs.pop(0) if runs else []
            both = b == list(zip(uo, ui[1:])) and (uos.pop(0) == last if uos else False)
            good &= right and both
            line += "; USER both ways: %d exchanges %s, the chip's side %s" % (exchanges, "right" if right else "WRONG", "right" if both else "WRONG")
        say("%s asked %d kHz: %s" % (name, khz, line))
    return good and broken == 0


def control(row, d, say):
    logs, broken = parts(d + "/dap.log")
    con = connections(d + "/openocd.txt")
    by = [l.strip() for x in con for l in complaints(x[4])]
    codes = [x[2] for x in con]
    r = [refused(x[3]) for x in logs if x[0] == "list"]
    r = sum(r, [])
    names = {2: "WAIT", 4: "FAULT", 7: "no acknowledge", 8: "parity error", 16: "mismatch"}
    arm = " + ".join("%d x %s" % (r.count(v), "/".join(n for b, n in names.items() if (v & 7 if b < 8 else v & b) == b) or hex(v)) for v in sorted(set(r)))
    say("%s: OpenOCD exit codes %s, first complaint: %s; ARM's code: %s; broken frames %d" % (row[0], " ".join(codes), by[0][:150] if by else "none", arm or "nothing refused", broken))
    return broken == 0 and (any(c != "0" for c in codes) or bool(by) or bool(r))


def main():
    plan, run = sys.argv[1], sys.argv[2]
    ok, n = True, 0
    say = lambda s: print("DAP " + s)
    for l in open(plan):
        if l.startswith("#") or not l.strip():
            continue
        name, key, wire, clocks, connects, amount, exchanges, seed, _ = l.rstrip("\n").split("\t")
        d, n = "%s/run_main/%s" % (run, name), n + 1
        row = (name, [int(c) for c in clocks.split(",")], int(connects), int(amount), seed)
        try:
            v = control(row, d, say) if name.startswith("ctl_") else jtag_row(row, d, say, int(exchanges)) if wire == "-" else swd_row(row, d, say)
        except (OSError, IndexError, ValueError, TypeError) as e:
            say("%s: no verdict, %s: %s" % (name, type(e).__name__, e))
            v = False
        print("DAP_ROW %s %s" % (name, "PASS" if v else "FAIL"))
        ok &= v
    print("DAP_JUDGE %s %d rows" % ("PASS" if ok else "FAIL", n))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
