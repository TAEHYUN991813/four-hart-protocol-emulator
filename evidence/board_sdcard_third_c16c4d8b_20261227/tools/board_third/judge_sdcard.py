# SD 카드 보드 시험의 판정기: 셸 기록(<row>.txt)과 칩 기록(<row>_board.txt)을 견주어 줄마다 PASS 나 FAIL 을 내고 마지막에 SDCARD_JUDGE 를 냄
"""usage: python3 -B judge_sdcard.py <plan.tsv> <folder with <row>.txt, .raw and _board.txt> [<folder with the captures <row>.csv>]
Rules, the same for every row of a card
  log        every step of the plan is there with its echo and its end, no lost log message; the boot banner stands in the reset step and nowhere
             else (two are allowed there: the debug probe may reset once when it connects and once more by command)
  record     the loader read the program back, the two dumps of the chip's memory are the same, and the program has a planted offset (PLANT) only in
             the role "refused"
  witnesses  lines "Bad data CRC" of the host = wrong blocks that the card counted (launched ones and ordinary ones); both numbers are only printed
             for the role "fails", because there the host refuses the register SCR, and the card counts blocks of the volume only
  errors     the log of the host has no other line "<err>" than "Bad data CRC" (for example "Failed to read from SDMMC"), except in the role "fails"
Rules of the roles
  truth      (our host program, chip program spi_device_selftune) both searches: 48 rounds, the host's own view gives the ends that the chip
             has in its record; 500 pairs without a wrong read; no pause between bytes; bit length within 0.15 clocks of 85 MHz / 2^(BR+1)
  find       mount, listing, both files right in every byte that was printed; the card ends in the middle of a range with two ends, and its last
             launched block went out there; both ends within 2 clocks of the truth row at the same clock, and that row passed; from the end of
             the search on at least 256 blocks were launched and none was asked again: by the card's counts, and by the host the last three
             commands have no "Bad data CRC"
  works      mount, listing, both files right, no "Bad data CRC", nothing launched
  fails      the driver reads the registers of the card at the slow clock (its line "Maximum SD clock"), says "Bad data CRC" at the fast one,
             and the mount, the listing or a file fails
  refused    the files are right (every repeat is sent the ordinary way), at least 2 blocks were launched and the driver refused every one
  once       files right, exactly one "Bad data CRC", counted by the card as one
Roles of plan_compare.tsv (the search runs in the first "fs read", so the bytes of its blocks are printed and compared)
  found      as "find", but only the last command has to be quiet
  right      mount, listing, HELLO.TXT and every printed byte of DATA.BIN right, no other error line, nothing wrong that was sent the ordinary way;
             the range that the card found, or that it found none, is only printed. New in plan_third.tsv: if the last command is "fs read_test", the
             host refused at most MOST = 65 of its 253 blocks there (3 of 8 refused makes the card fall back, so more are not possible)
  fault      the program before (plan_compare.tsv: the registered one) with a host that pauses: the rules of "right" are looked at and what is not kept is printed, but the row is not
             judged by them. It fails only if it was not carried out to its end: a step of the plan is missing in the log or has no end there, the record of the chip is missing or not complete, or its two dumps differ.
             Lost lines of the log ("messages dropped") are told and are no FAIL here: the card's own count is the number of refused blocks, and the log is a lower bound
Wrong blocks that were passed on: sectors of the printed DATA.BIN with at least one wrong byte. The shell prints only what the driver gave back as
good, so each of them went to the user without an error.
Pause between bytes (step "ila:.."): from the capture of P2 and P3, 16384 samples of 20 ns that end behind a block. The rises of SCK while CS is low; a distance of up to one bit
+ 2.5 samples is a bit, up to 2.5 us more is a pause, a longer one lies between two transfers. Pause = mean of the long distances - mean of the
bits. If the beat of the timer was set (devmem 0x4000102C), the pause has to be the set one within 10 ns in at least 30 places; if it is not, or
if there is no capture, the row says "pause NOT MEASURED": its data are judged all the same, but its result is not used together with a pause.
Step "long:..": a second capture, <row>_long.csv, 8192 samples on each side of the moment at which the meter has seen a long pause inside a block. It
is counted like the first; the longest distance that ends in the last 100 samples in front of the trigger is that pause.
Meter (images whose key ends in _m): the numbers that hart 3 has counted in the last command (it starts anew behind 0.5 s without a transfer);
card_layout.tsv says what they mean, and all words about them here are made from that table.
Last lines: SDCARD_PAUSE (one for each beat), SDCARD_FAULT (did the registered program pass wrong blocks on, as expected), SDCARD_CURE (the
corrected one with the same host), SDCARD_REFUSED (blocks refused in the last command of the rows nodma_*), SDCARD_CAUSE, SDCARD_JUDGE (all judged rows).
SDCARD_CAUSE looks whether the numbers fit the inference that an interrupt every 20 ms (Zephyr's time slice) holds the host up. It is never part of
PASS or FAIL. Two things are looked at, with limits that were set before the run:
  log times  at least 20 blocks were refused in the last command: the times of their log lines, modulo 20 ms, lie within 8 ms (the interrupt has to fall
             into the 6.4 ms of the data of the block, at 0.664 MHz); 20 times without order would do so once in two million tries
  meter      long pauses inside the blocks of the last command, for every 20 ms of it: 0.6 to 1.1 (0.75 to 0.80 are expected: the rest of the interrupts
             falls between two blocks or into the first 32 or the last 32 bytes)
A row fails if a rule cannot be checked. Lines "COUNT ..." are compared with recount_sdcard.pl. Exit code 0: SDCARD_JUDGE PASS."""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT = "uart:~$ "
KHZ = {"truth_664": 85000 / 128, "truth_1328": 85000 / 64, "truth_2656": 85000 / 32}
PAT = [0xA5, 0x5A, 0xC3, 0x3C]
LAY = [x.rstrip("\n").split("\t") for x in open(os.path.join(HERE, "card_layout.tsv"), encoding="utf8") if x.strip() and not x.startswith("#")]
FIELD = [(r[1], int(r[2]), int(r[3], 0), r[4]) for r in LAY if r[0] == "field"]
STATE = {int(r[1], 0): r[2] for r in LAY if r[0] == "state"}
DUMP = [(int(r[1]), int(r[2], 0), int(r[3])) for r in LAY if r[0] == "dump"]
HELLO = [r[1] for r in LAY if r[0] == "hello"]
FIRST, SECTORS, START, POLY = [int(v, 0) for r in LAY if r[0] == "data" for v in r[1:]]
SIZE = SECTORS * 512
MOST = 2 * -(-SECTORS // 8) + 1                             # two of any eight launched blocks without a fall-back, and the one that makes it
METER = {r[1]: (int(r[2]), int(r[3], 0), int(r[4]), int(r[5])) for r in LAY if r[0] == "meter"}
CLASS = [(int(r[2]), int(r[3])) for r in LAY if r[0] == "class"]
TICK = [int(r[1]) for r in LAY if r[0] == "metertick"][0]
LONG = 48                                                   # ticks, card_layout.tsv


def s8(v):
    return v - 256 if v > 127 else v


def data_byte():
    """DATA.BIN by its rule (fw/volume.py): for sector n of the card a 16-bit register starts at {START ^ n >> 8, n & 255}, 8 shifts for each byte."""
    for n in range(FIRST, FIRST + SECTORS):
        s = (START ^ n >> 8) << 8 | n & 255
        for _ in range(512):
            for _ in range(8):
                s = (s << 1 & 0xFFFF) ^ (POLY if s & 0x8000 else 0)
            yield s & 255


DATA = bytes(data_byte())


def steps_of(path):
    """[[command, lines, ended]]; the reset is the command "reset"."""
    r, last = [], ""
    for line in open(path, encoding="utf8", errors="replace"):
        line = line.rstrip("\n")
        m = re.match(r"# [\d.]+ (send (.*)|reset)$", line)
        if m:
            r.append([m[2] or "reset", [], False])
        elif line.startswith("# "):
            last = line.split(" ", 2)[2]
            if r and (last.startswith("end %s (" % r[-1][0]) or (r[-1][0] == "reset" and last == "reset end rc 0, prompt seen")):
                r[-1][2] = True
        elif r and "\t" in line:
            r[-1][1].append(line.split("\t", 1)[1])
    return r, last


def follows(done, plan):
    """The commands of the log are those of the plan, in their order; until:<n>:<cmd> stands for 2 to n times <cmd>, the last two quiet."""
    k = 0
    for st in plan:
        m = re.match(r"until:(\d+):(.*)", st)
        if not m:
            if k >= len(done) or done[k][0] != st:
                return "step %d is not \"%s\"" % (k + 1, st)
            k += 1
            continue
        a = k
        while k < len(done) and done[k][0] == m[2]:
            k += 1
        quiet = [crc_lines(x[1]) == 0 for x in done[a:k]]
        if not 2 <= k - a <= int(m[1]) or quiet[-2:] != [True, True]:
            return "\"%s\" did not come to two quiet answers in a row (%d tries)" % (m[2], k - a)
    return None if k == len(done) else "more steps than in the plan"


def crc_lines(lines):
    return sum("Bad data CRC" in x for x in lines)


def answer(st):
    """The answer without the echo, without log lines and without prompts."""
    r = []
    for x in st[1][1:]:
        while x.startswith(PROMPT):
            x = x[len(PROMPT):]
        if x and not re.match(r"\[\d\d:\d\d:\d\d\.\d{3},\d{3}\] <\w+> ", x):
            r.append(x)
    return r


def user_view(st):
    """(right or wrong, text, bytes compared, bytes that differ, sectors that differ) of one command of the shell."""
    c, a = st[0], answer(st)
    if c.startswith("fs mount"):
        ok = a == ["Successfully mounted FAT fs at /SD:"]
    elif c.startswith("fs ls"):
        ok = sorted(x.split() for x in a) == sorted([[str(sum(len(x) + 2 for x in HELLO)), "HELLO.TXT"], [str(SIZE), "DATA.BIN"]])
    elif c.startswith("fs cat"):
        ok = [x.rstrip("\r") for x in a] == HELLO
    elif c.startswith("fs read_test"):
        n = int(c.split()[-1])
        ok = len(a) == n + 2 and a[0] == "File size: 126.5KiB" and all(re.fullmatch(r"Loop #%d done in \d+ms\." % (k + 1), a[k + 1]) for k in range(n)) and bool(re.match(r"Total: \d+ms, Per loop: ~\d+ms", a[-1]))
    elif c.startswith("fs read "):
        w = c.split()
        n = min(int(w[3]), SIZE) if len(w) > 3 else SIZE
        got, k = bytearray(), 0
        for x in a[1:]:
            m = re.match(r"([0-9A-F]{8})  ((?:[0-9A-F]{2} ){1,16})", x)
            if not m or int(m[1], 16) != 16 * k:
                return False, c + ": line %d of the dump is not one" % (k + 1), len(got), n, 0
            got += bytes.fromhex(m[2].replace(" ", ""))
            k += 1
        diff = sum(p != q for p, q in zip(got, DATA[:n])) + abs(len(got) - n)
        sectors = sum(got[i:i + 512] != DATA[i:i + len(got[i:i + 512])] for i in range(0, len(got), 512))
        return bool(a) and a[0] == "File size: %d" % SIZE and not diff, "%s: %d bytes, %d not as the rule" % (c, len(got), diff), len(got), diff, sectors
    elif c.startswith("devmem "):
        w = c.split()
        ok = a == ["Using data width 32", "Writing value " + w[3].lower()] if len(w) > 3 else len(a) == 2 and bool(re.fullmatch(r"Read value 0x[0-9a-f]+", a[1]))
    else:
        ok = False
    return ok, c + (" ok" if ok else " NOT as expected: " + " | ".join(a)[:120]), 0, 0, 0


def record(path):
    """(fields, text of a trouble) out of the board log. The field "meter": {name: numbers}, only of use for an image with the meter."""
    if not os.path.exists(path):
        return None, "no board log"
    text = open(path, encoding="utf8", errors="replace").read()
    text = text[text.rfind(" LOADED core 0 "):] if " LOADED core 0 " in text else ""                                       # a second try writes behind the first
    if not re.search(r" READY \w+ settings ", text) or not re.search(r" END after [\d.]+ s \(END file\)", text):
        return None, "the board log is not complete"
    mem = []
    for k in "12":
        m = {}
        for core, addr, n in DUMP:
            f = re.search(r" DUMP %s core %d addr 0x%02x((?: [0-9a-f]{2}){%d})\s*$" % (k, core, addr, n), text, re.M)
            if not f:
                return None, "dump %s of the record is missing" % k
            m.update(((core, addr + i), int(v, 16)) for i, v in enumerate(f[1].split()))
        mem.append(m)
    if mem[0] != mem[1]:
        return None, "the two dumps of the record differ"
    v = {}
    for name, core, addr, kind in FIELD:
        a, b = mem[0][core, addr], mem[0].get((core, addr + 1), 0)
        v[name] = {"u8": a, "s8": s8(a), "u16": a << 8 | b, "q8": a + b / 256}[kind]
    v["state"] = STATE.get(v["state"], "0x%02x" % v["state"])
    v["meter"] = {name: [int.from_bytes(bytes(mem[0][core, addr + n * k + i] for i in range(n)), "big") for k in range(many)] for name, (core, addr, n, many) in METER.items()}
    return v, None


def folded(lines):
    """(number of lines "Bad data CRC", length in us of the shortest part of a circle of 20 ms that holds the times of all of them)."""
    t = []
    for x in lines:
        m = re.search(r"\[(\d\d):(\d\d):(\d\d)\.(\d{3}),(\d{3})\] <err> sdhc_spi: Bad data CRC", x)
        if m:
            t.append((((int(m[1]) * 60 + int(m[2])) * 60 + int(m[3])) * 1000000 + int(m[4]) * 1000 + int(m[5])) % 20000)
    t.sort()
    return len(t), 20000 - max(b - a for a, b in zip(t, t[1:] + [t[0] + 20000])) if t else 0


def meter_text(m, half):
    """The table of the meter in words; half: the low half of a bit in ns, which belongs to every length."""
    r = ["%s %d" % ("%.2f to %.2f us" % ((TICK * a - half) / 1000, (TICK * (b + 1) - half) / 1000) if b < 4121 else "%.1f us or more" % ((TICK * a - half) / 1000), n) for (a, b), n in zip(CLASS, m["class"]) if n]
    last = sorted((x >> 8) for x in m["last"] if x)
    return "meter, pauses between two clocks inside a transfer: %s; %d of them long, inside a block, the longest %s; the last ones %s; %d long ones between two transfers" % (
        ", ".join(r) or "none", sum(n for (a, _), n in zip(CLASS, m["class"]) if a >= LONG), "%.2f us" % ((TICK * m["longest"][0] - half) / 1000) if m["longest"][0] else "-",
        " ".join("%.1f" % ((TICK * v - half) / 1000) for v in last) + " us" if last else "-", m["between"][0])


def captures(folder, name, bit):
    """[captures, bits, sum of their lengths, pauses, sum of the long distances, shortest, longest, pauses 8 bits behind the one before,
    longest distance that ends in the last 100 samples in front of the trigger] in samples."""
    n = [0, 0, 0, 0, 0, 999, 0, 0, 0]
    path = os.path.join(folder, name + ".csv")
    if not os.path.exists(path):
        return n
    n[0] = 1
    rows = list(csv.reader(open(path)))
    col = [i for i, h in enumerate(rows[0]) if h.startswith("pad_in")][0]
    rows = rows[2:]                                         # without the line "Radix"
    trig = [t for t, r in enumerate(rows) if r[2] == "1"][0]
    # pad_in are the wires of the board: SCK is S2 = bit 7 and CS is S3 = bit 4 (the chip's own pin numbers are 2 and 3)
    low, edge, since = 1, None, 99                          # SCK in the sample before was not low; sample of the last rise; bits since the last pause
    for t, r in enumerate(rows):
        v = int(r[col], 16)
        if v & 128 and not low and not v & 16:
            d = t - edge if edge is not None else 9999
            edge, since = t, since + 1
            if trig - 100 <= t < trig and d != 9999:
                n[8] = max(n[8], d)
            if d <= int(bit + 2.5):
                n[1], n[2] = n[1] + 1, n[2] + d
            elif d <= int(bit + 2.5) + 125:
                n[3], n[4], n[5], n[6], n[7] = n[3] + 1, n[4] + d, min(n[5], d), max(n[6], d), n[7] + (since == 8)
                since = 0
            else:
                since = 99
        low = v & 128
    return n


def card_row(name, key, role, steps, ref, folder, truth, shots, out):
    bad, text = [], []
    plan = [re.sub(r"^(ila|long):", "", x) for x in steps]
    path = os.path.join(folder, name + ".txt")
    if not os.path.exists(path):
        return ["no log"], []
    done, last = steps_of(path)
    if not done or not all(d[2] for d in done) or not re.match(r"finished \d+ steps", last):
        return ["the log does not hold every step with its end"], []
    why = follows(done, plan)
    if why:
        return [why], []
    if any(not d[1] or not d[1][0].startswith(PROMPT) or d[1][0].replace(PROMPT, "") != d[0] for d in done[1:]):     # after a log line the shell writes its prompt once more
        bad.append("an echo of the shell is not what was sent")
    banner = [sum("*** Booting Zephyr OS build" in x for x in d[1]) for d in done]
    if not banner[0] or any(banner[1:]):
        bad.append("no boot banner in the reset step, or one after it")
    if any("messages dropped" in x for d in done for x in d[1]):
        bad.append("the shell lost log messages")
    crc = [crc_lines(d[1]) for d in done]
    other = [x[x.index("<err> "):] for d in done for x in d[1] if "<err> " in x and not x.endswith("<err> sdhc_spi: Bad data CRC")]
    rec, why = record(os.path.join(folder, name + "_board.txt"))
    if why:
        return bad + [why], text
    view = [user_view(d) for d in done[1:]]
    right = all(v[0] for v in view)
    seen, differ, passed = (sum(v[k] for v in view) for k in (2, 3, 4))
    text.append("files %s, %d bytes compared, %d differ" % ("right" if right else "NOT right", seen, differ))
    text.append("\"Bad data CRC\" %d (by command %s), card: %d of %d launched blocks wrong, %d ordinary ones wrong" % (sum(crc), " ".join(map(str, crc[1:])), rec["wrong"], rec["tried"], rec["plain_wrong"]))
    text.append("state %s, range %d..%d, last block at %d, bit %.2f, search %d blocks, %d wrong" % (rec["state"], rec["first"], rec["last"], rec["place"], rec["bit"], rec["blocks"], rec["again"]))
    print("COUNT %s crc %d by %s" % (name, sum(crc), " ".join(map(str, crc[1:]))))
    print("COUNT %s other_errors %d" % (name, len(other)))
    print("COUNT %s bytes %d differ %d sectors %d" % (name, seen, differ, passed))
    print("COUNT %s card %s" % (name, " ".join("%s %s" % (f[0], ("%.2f" if f[3] == "q8" else "%s") % rec[f[0]]) for f in FIELD)))
    beat = [int(c.split()[3], 16) + 1 for c in plan if c.startswith("devmem 0x4000102C ")]
    out[name] = {"role": role, "passed": passed, "beat": beat[-1] if beat else 0, "bus": 170 if any(c.startswith("devmem 0x42420134 ") for c in plan) else 85, "pause": None}
    half = 5e8 / KHZ["truth_" + name.split("_")[1]] / 1000                                   # ns, the low half of a bit
    if name.startswith("nodma") and plan[-1].startswith("fs read_test"):
        n, w = folded(done[-1][1])
        ms = [int(m[1]) for m in (re.fullmatch(r"Loop #1 done in (\d+)ms\.", x) for x in done[-1][1]) if m]
        print("COUNT %s refused %d folded %d ms %d" % (name, n, w, ms[0] if ms else 0))
        out[name].update(refused=n, window=w, ms=ms[0] if ms else 0, state=rec["state"], behind=rec["wrong"] - rec["again"], long=None)
        text.append("in the last command %d of %d blocks refused, %d ms" % (n, SECTORS, ms[0] if ms else 0))
        if role == "right" and n > MOST:
            bad.append("%d blocks refused in the last command, more than %d" % (n, MOST))
    if key.endswith("_m"):
        m = rec["meter"]
        print("COUNT %s meter %s" % (name, " ".join("%s %s" % (k, " ".join(map(str, v))) for k, v in m.items())))
        text.append(meter_text(m, half))
        if "long" in out[name]:
            out[name]["long"] = sum(n for (a, _), n in zip(CLASS, m["class"]) if a >= LONG)
    if shots and any(x.startswith("long:") for x in steps):
        bit = 50000 / KHZ["truth_" + name.split("_")[1]]
        c = captures(shots, name + "_long", bit)
        print("COUNT %s_long captures %d bits %d %d pauses %d %d %d %d regular %d held %d" % tuple([name] + c))
        text.append("second capture: %s" % ("no long pause came, or no capture" if not c[0] else ("held up for %.2f us" % ((c[8] - bit) / 50) if c[8] else "no long pause in front of the trigger") + (
            "; around it pause %.0f ns (%.0f to %.0f) at %d places" % (20 * (c[4] / c[3] - c[2] / c[1]), 20 * (c[5] - bit), 20 * (c[6] - bit), c[3]) if c[1] and c[3] else "")))
    if shots and any(x.startswith("ila:") for x in steps):
        bit = 50000 / KHZ["truth_" + name.split("_")[1]]
        c = captures(shots, name, bit)
        print("COUNT %s captures %d bits %d %d pauses %d %d %d %d regular %d" % tuple([name] + c[:8]))
        pause = 20 * (c[4] / c[3] - c[2] / c[1]) if c[1] and c[3] else 0
        if beat:
            want = max(0.0, beat[-1] / 0.17 - 8 * 20 * bit)
            ok = c[0] and (c[3] >= 30 and abs(pause - want) <= 10 or want < 1 and c[1] >= 200 and c[3] <= 2)
            out[name]["pause"] = pause if ok else None
            text.append("pause %s, set %.1f ns, %d places, %d of them 8 bits behind the one before" % ("%.1f ns" % pause if ok else "NOT MEASURED (%s)" % ("%.1f ns" % pause if c[0] else "no capture"), want, c[3], c[7]))
        else:
            text.append("pause %.0f ns (%.0f to %.0f) at %d places, %d bits without one" % (pause, 20 * (c[5] - bit), 20 * (c[6] - bit), c[3], c[1]) if c[3] else "no pause in %d bits" % c[1] if c[0] else "pause NOT MEASURED (no capture)")
    text += ["%s: %s" % (d[0], d[1][-2 if d[1][-1].startswith(PROMPT.strip()) else -1].split()[-1]) for d in done if re.fullmatch(r"devmem 0x\w+", d[0])]
    if passed:
        text.append("%d WRONG BLOCKS PASSED ON without an error" % passed)
    if role != "fails" and sum(crc) != rec["wrong"] + rec["plain_wrong"]:
        bad.append("the two witnesses do not agree: host %d, card %d" % (sum(crc), rec["wrong"] + rec["plain_wrong"]))
    if role != "fails" and other:
        bad.append("%d other error lines of the host, the first: %s" % (len(other), other[0]))
    if role != "fails" and not right:
        bad += [v[1] for v in view if not v[0]]
    if (rec["plant"] != 0) != (role == "refused"):
        bad.append("the program in the chip has the planted offset %d" % rec["plant"])
    if role != "once" and rec["plain_wrong"] and role != "fails":
        bad.append("blocks that were sent the ordinary way were wrong")
    if role in ("find", "found"):
        after = rec["tried"] - rec["blocks"]
        if rec["state"] != "middle" or rec["searches"] != 1:
            bad.append("the card is not in the middle after one search")
        elif rec["place"] != (rec["first"] + rec["last"]) >> 1:
            bad.append("the last block did not go out in the middle")
        if after < 256 or rec["wrong"] != rec["again"]:
            bad.append("after the search: %d blocks launched, %d asked again" % (after, rec["wrong"] - rec["again"]))
        if role == "find" and (len(crc) < 4 or any(crc[-3:])):
            bad.append("the last three commands are not quiet")
        if role == "found" and crc[-1]:
            bad.append("the last command is not quiet")
        t = truth.get(ref)
        if t is None:
            bad.append("no truth row to compare with")
        else:
            text.append("truth %d..%d" % t[:2])
            if abs(rec["first"] - t[0]) > 2 or abs(rec["last"] - t[1]) > 2:
                bad.append("an end is more than 2 clocks away from the truth row")
            if abs(rec["bit"] - 50000 / t[2]) > 0.15:
                bad.append("bit length %.2f instead of %.2f" % (rec["bit"], 50000 / t[2]))
    elif role == "works":
        if sum(crc) or rec["tried"]:
            bad.append("a block was refused or launched")
    elif role == "fails":
        if not any("Maximum SD clock is under 25MHz" in x for d in done for x in d[1]):
            bad.append("the card did not answer at the slow clock")
        if right or not sum(crc):
            bad.append("the card works" if right else "no \"Bad data CRC\"")
        text += [v[1] for v in view if not v[0]][:1]
    elif role == "refused":
        if rec["tried"] < 2 or rec["wrong"] != rec["tried"]:
            bad.append("%d of %d launched blocks refused" % (rec["wrong"], rec["tried"]))
    elif role == "once":
        if sum(crc) != 1 or rec["tried"]:
            bad.append("not exactly one \"Bad data CRC\"")
    elif role == "fault":
        return [], text + (["NOT JUDGED, not kept: " + "; ".join(bad)] if bad else ["NOT JUDGED, all rules of \"right\" kept"])
    elif role != "right":
        bad.append("unknown role " + role)
    return bad, text


# ---- truth rows: the rules of judge_tune.py of the template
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


def tune_record(lines):
    b = {}
    for x in lines:
        m = re.fullmatch(r"TUNE RECORD ([123])((?: [0-9a-f]{2}){4})", x)
        if m:
            b[int(m[1])] = [int(v, 16) for v in m[2].split()]
    return b[1] + b[2] + b[3] if sorted(b) == [1, 2, 3] else None


def truth_row(name, plan, folder, truth):
    bad, text = [], []
    path = os.path.join(folder, name + ".txt")
    if not os.path.exists(path):
        return ["no log"], []
    got = blocks(path)
    if [g[0] for g in got] != plan or not all(g[2] for g in got):
        return ["the log does not hold every command with its end"], []
    bit = len1 = rec = wrong = None
    khz = KHZ[name]

    def gapless(line, what):
        m = re.search(r"len5=(\d+)\.\.(\d+)$", line)
        if not m or not all(abs(int(v) - w - 32 * bit) <= max(bit // 4, 16) for v, w in zip(m.groups(), len1)):
            bad.append("%s: a pause between bytes, or no duration" % what)

    for c, lines, _ in got:
        w = c.split()
        if w[0] == "speed":
            m = re.search(r"TUNE SPEED sys_mhz=85 br=(\d+) khz=(\d+) bit=(\d+) len1=(\d+)\.\.(\d+)", "\n".join(lines))
            k = re.search(r"TUNE CLOCK cr=(\w+) cfgr=(\w+) pllcfgr=(\w+) cr1=(\w+) ", "\n".join(lines))
            if not m or m[1] != w[1] or int(m[3]) != 2 << int(w[1]) or abs(85000 / int(m[3]) - khz) > 0.01:
                return ["speed line"], text
            if not k or int(k[3], 16) & 0x07007FF3 != 0x03005553 or int(k[2], 16) & 0xF != 0xF or int(k[4], 16) >> 3 & 7 != int(w[1]):
                return ["clock registers are not HSE 24 MHz / 6 * 85 / 4 with the wanted divider"], text
            bit, len1 = int(m[3]), (int(m[4]), int(m[5]))
        elif w[0] == "search":
            rd, wr = {}, {}
            for x in lines:
                m = re.fullmatch(r"TUNE K (\d+) R((?: [0-9a-f]{2}){5}) W((?: [0-9a-f]{2}){5})", x)
                if m:
                    rd[int(m[1])], wr[int(m[1])] = ([int(v, 16) for v in m[q].split()] for q in (2, 3))
            r = tune_record(lines)
            if sorted(rd) != list(range(48)) or r is None:
                return ["search: rounds or record missing"], text
            if any(wr[k] != [0] + rd[k][1:] for k in range(48)):
                bad.append("the host did not send back what it read")
            host = sum((rd[k][1:] == PAT) << k for k in range(48))
            chip = sum(v << (8 * i) for i, v in enumerate(r[:6]))
            lo, hi, off, step, t = s8(r[6]), s8(r[7]), s8(r[8]), r[9], r[10] + r[11] / 256
            if chip != host:
                bad.append("the chip's record %012x is not what the host read %012x" % (chip, host))
            if step not in (2, 4) or (lo, hi, off) != ends(host, step):
                bad.append("ends %d %d %d, by the rule %s" % (lo, hi, off, ends(host, step)))
            if abs(t - 50000 / khz) > 0.15:
                bad.append("bit length %.2f instead of %.2f" % (t, 50000 / khz))
            rec = r
            text.append("right from %d to %d, set to %d, bit %.2f" % (lo, hi, off, t))
            print("COUNT %s search %d %d %d" % (name, lo, hi, off))
            gapless(lines[-1], "search")
        elif w[0] == "record":
            if tune_record(lines) != rec:
                bad.append("the record changed during the pairs")
        elif w[0] == "pairs":
            m = re.search(r"TUNE PAIRS n=(\d+) seed=(\d+) wrong=(\d+) bits=(\d+) late1=(\d+) cmd=(\d+) crcw=(\w+) crcr=(\w+)", "\n".join(lines))
            d = [x.split() for x in lines if x.startswith("TUNE D ")]
            x = [int(v[3], 16) ^ int(v[4], 16) for v in d if len(v) == 5]
            if not m or [m[1], m[2]] != w[1:] or [int(v[2]) for v in d] != list(range(int(w[1]))) or len(x) != int(w[1]):
                return bad + ["pairs line or printed pairs missing"], text
            wrong = sum(v != 0 for v in x)
            if (wrong, sum(bin(v).count("1") for v in x)) != (int(m[3]), int(m[4])) or (wrong == 0) != (m[7] == m[8]):
                bad.append("counts, check sums and printed pairs do not fit together")
            text.append("%d of %s reads wrong" % (wrong, m[1]))
            print("COUNT %s pairs %s %s %d %s" % (name, m[1], m[2], wrong, m[4]))
            gapless(lines[-1], "pairs")
    if wrong != 0 or rec is None:
        bad.append("wrong reads, or no search and pairs")
    if not bad:
        truth[name] = (s8(rec[6]), s8(rec[7]), khz)
    return bad, text


def summary(out):
    """The pauses, the fault of the registered program and the cure, over all rows whose beat was set to more than 8 bits."""
    rows = [v for v in out.values() if v["beat"] and v["beat"] / 0.17 > 8 * 1e6 / KHZ["truth_2656"] + 1]
    for k in sorted({(v["bus"], v["beat"]) for v in rows}):
        same = [v for v in rows if (v["bus"], v["beat"]) == k]
        p = [v["pause"] for v in same if v["pause"] is not None]
        print("SDCARD_PAUSE beat %d cycles of 170 MHz, set %.1f ns, SPI bus %d MHz: measured %s in %d of %d rows" % (k[1], k[1] / 0.17 - 8e6 / KHZ["truth_2656"], k[0], "%.1f to %.1f ns" % (min(p), max(p)) if p else "nothing", len(p), len(same)))
    for role, tag, words in (("fault", "FAULT registered", ("SEEN on the board, as expected", "NOT REPRODUCED on the board")), ("right", "CURE corrected", ("NOT CURED", "none, as expected"))):
        r = [v for v in rows if v["role"] == role]
        if r:
            print("SDCARD_%s program, host with a pause: %d wrong blocks passed on without an error, in %d of %d rows; pause measured in %d of %d rows -> %s" % (
                tag, sum(v["passed"] for v in r), sum(v["passed"] > 0 for v in r), len(r), sum(v["pause"] is not None for v in r), len(r), words[not sum(v["passed"] for v in r)]))


def cause(out):
    """Observed only: the refused blocks, and whether the numbers fit an interrupt every 20 ms."""
    rows = {k: v for k, v in out.items() if "refused" in v}
    for k, v in rows.items():
        print("SDCARD_REFUSED %s: %d of %d blocks in the last command by the log, %d behind the search by the card, %d ms, card at the end: %s" % (k, v["refused"], SECTORS, v["behind"], v["ms"], v["state"]))
    seen = []
    for k, v in rows.items():
        if v["refused"] >= 20:
            seen.append(v["window"] <= 8000)
            print("SDCARD_CAUSE %s, log times: %d refused blocks, modulo 20 ms within %.1f ms -> %s" % (k, v["refused"], v["window"] / 1000, "FITS" if seen[-1] else "DOES NOT FIT"))
        if v["long"] is not None and v["ms"]:
            r = 20.0 * v["long"] / v["ms"]
            seen.append(0.6 <= r <= 1.1)
            print("SDCARD_CAUSE %s, meter: %d long pauses inside blocks, %.2f for every 20 ms of the last command -> %s" % (k, v["long"], r, "FITS" if seen[-1] else "DOES NOT FIT"))
    if rows:
        print("SDCARD_CAUSE an interrupt every 20 ms (inference): %s; observed only, no part of PASS or FAIL" % ("%d of %d observations fit" % (sum(seen), len(seen)) if seen else "nothing to look at"))


def main(plan, folder, shots=None):
    fail, truth, n, out = 0, {}, 0, {}
    for line in open(plan, encoding="utf8"):
        if line.startswith("#") or not line.strip():
            continue
        name, _, key, role, _, steps, ref = line.rstrip("\n").split("\t")
        if role == "truth":
            bad, text = truth_row(name, steps.split(";"), folder, truth)
        else:
            bad, text = card_row(name, key, role, steps.split(";"), ref, folder, truth, shots, out)
        fail += bool(bad)
        n += 1
        print("ROW %s [%s] %s: %s" % (name, role, "FAIL" if bad else "PASS", "; ".join(text + ["** " + b for b in bad])))
    summary(out)
    cause(out)
    print("SDCARD_JUDGE " + ("FAIL" if fail or not n else "PASS"))
    return 1 if fail or not n else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
