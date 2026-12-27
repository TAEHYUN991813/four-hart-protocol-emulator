# 판정기와 두 번째 집계의 책상 시험: 예행 기록(좋은 것)과 한 군데씩 일부러 망친 사본을 넣어, 좋은 것만 PASS 이고 나머지는 모두 FAIL 인지 봄
"""usage: python3 -B test_judge.py <plan> <folder with the logs of a rehearsal> <work folder>
The verdict of a set is that of run_sdcard.sh: the judge says PASS, the second count has no trouble, and the COUNT lines of both are the same.
The first set is the whole rehearsal. Every other set holds the damaged row and the truth row that it is compared with.
"both" files of a row are the lines with times (.txt, read by the judge) and the bytes as they came (.raw, read by the second count).
The captures of the rehearsal lie in its folder shots/, and a case can also ask for words that the judge has to print."""
import os
import re
import subprocess
import sys

PLAN, GOOD, WORK = sys.argv[1:4]
HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = {x.split("\t")[0]: x.rstrip("\n").split("\t") for x in open(PLAN, encoding="utf8") if x.strip() and not x.startswith("#")}
LINE = b"[00:01:00.000,000] <err> sdhc_spi: Bad data CRC"
FIELD = {r[1]: int(r[3], 0) for r in (x.rstrip("\n").split("\t") for x in open(os.path.join(HERE, "card_layout.tsv"), encoding="utf8")) if r[0] == "field"}


def one(name, pattern, repl, n=1):
    """n replacements in one file; a pattern that is not found is an error of this test."""
    def f(s):
        s[name], k = re.subn(pattern, repl, s[name], count=n, flags=re.M)
        assert k == (n or k) and k, (name, pattern)
    return f


def both(row, pattern, repl):
    return lambda s: (one(row + ".txt", pattern, repl)(s), one(row + ".raw", pattern, repl)(s))


def add(row, command, line=LINE):
    """One more line in the answer of the last <command>, in both files."""
    def f(s):
        t = s[row + ".txt"]
        i = t.rindex(b" send " + command + b"\n")
        i = t.index(b"\n", t.index(b"\n", i) + 1) + 1                              # behind the echo
        s[row + ".txt"] = t[:i] + b"1.000\t" + line + b"\n" + t[i:]
        r = s[row + ".raw"]
        i = r.index(b"\n", r.rindex(command + b"\r")) + 1
        s[row + ".raw"] = r[:i] + line + b"\r\n" + r[i:]
    return f


def drop(row, k=0):
    """One line "Bad data CRC" less, in both files: the first one, or the last one (k = -1)."""
    def f(s):
        for e, line in ((".txt", rb"^[\d.]+\t.*Bad data CRC\n"), (".raw", rb"^.*Bad data CRC.*\n")):
            m = list(re.finditer(line, s[row + e], re.M))[k]
            s[row + e] = s[row + e][:m.start()] + s[row + e][m.end():]
    return f


def mem(row, change, dumps=b"12", core=b"0"):
    """Other bytes in the record of the chip. change: {field name or address: new value, or a function of the old one}; a 16-bit field by its low byte + 1.
    Core 1 holds the numbers of the meter."""
    def f(s):
        done = []

        def line(m):
            a, v = int(m[3], 16), m[4].split()
            for k, new in change.items():
                i = (FIELD[k] if isinstance(k, str) else k) - a
                if 0 <= i < len(v) and m[1] in dumps and m[2] == core:
                    v[i] = b"%02x" % ((new(int(v[i], 16)) if callable(new) else new) & 255)
                    done.append(k)
            return b"DUMP %s core %s addr 0x%s %s" % (m[1], m[2], m[3], b" ".join(v))
        s[row + "_board.txt"] = re.sub(rb"DUMP (\d) core (\d) addr 0x(\w\w)((?: [0-9a-f]{2})+)", line, s[row + "_board.txt"])
        assert len(done) == len(change) * len(dumps), done
    return f


def all_of(*fs):
    return lambda s: [f(s) for f in fs] and None


def take(row, other):
    """The files of another row under this name."""
    def f(s):
        for e in (".txt", ".raw", "_board.txt"):
            s[row + e] = s["*" + other + e]
    return f


def without_last_command(row, command):
    """The last command and its answer are taken out of both files, as if it had not been in the plan."""
    def f(s):
        t = s[row + ".txt"]
        a = t.rindex(b"\n# ", 0, t.rindex(b" send " + command + b"\n")) + 1
        b = t.index(b"\n", t.index(b" end " + command, a)) + 1
        s[row + ".txt"] = t[:a] + t[b:]
        s[row + ".raw"] = s[row + ".raw"][:s[row + ".raw"].rindex(command + b"\r")]
    return f


def gone(name):
    return lambda s: s.pop(name) and None


def cut(name, mark):
    return lambda s: s.update({name: s[name][:s[name].index(mark)]})


def times(row, ms):
    """Other times in the lines "Bad data CRC" of the last command, in both files: the n-th comes ms(n) after the first."""
    def f(s):
        for e, mark in ((".txt", b" send " + TEST + b"\n"), (".raw", TEST + b"\r")):
            t = s[row + e]
            i, n = t.rindex(mark), [0]

            def line(m):
                n[0] += 1
                return b"[00:01:%02d.%03d,000]" % divmod(ms(n[0]), 1000)
            s[row + e] = t[:i] + re.sub(rb"\[\d\d:\d\d:\d\d\.\d{3},\d{3}\](?= (?:\x1b\[[\d;]*m)?<err> sdhc_spi: Bad data CRC)", line, t[i:])
    return f


LOW = lambda k: FIELD[k] + 1                                                       # address of the low byte of a 16-bit field
READ, TEST = b"fs read /SD:/DATA.BIN 20480", b"fs read_test /SD:/DATA.BIN 1"
F, D, N, Q, V, C, OTHER, T = "dma_1328_new", "dma_2656_new", "nodma_664_new", "nodma_1328_new", "nodma_664_prev", "paced_2656_t529_new_1", "paced_2656_t536_new_1", "truth_1328"
NOT = r"ROW paced_2656_t529_new_1 \[right\] PASS.*pause NOT MEASURED"
SHOTS = os.path.join(GOOD, "shots")
LATE = len(re.findall(rb"Bad data CRC$", open(os.path.join(GOOD, V + ".txt"), "rb").read().split(b" send " + TEST + b"\n")[1], re.M))      # refused in the last command
shot = lambda row, src: lambda s: s.update({row + ".csv": s["*" + src + ".csv"]})
more = lambda row, n: all_of(*[add(row, TEST) for _ in range(n)], mem(row, {LOW("wrong"): lambda v: v + n}))      # n more blocks refused in the last command, counted by both
CASES = [                                                    # what is damaged, row, change, expected verdict, words that the judge has to print
    ("found: allowed: an end 2 clocks away from the truth row", F, mem(F, {"first": lambda v: v - 2, "place": lambda v: v - 1}), True),
    ("found: allowed: two boot banners in the reset step", F, all_of(one(F + ".txt", rb"^([\d.]+\t\*\*\* Booting .*\n)", rb"\1\1"), one(F + ".raw", rb"([^\n]*\*\*\* Booting [^\n]*\n)", rb"\1\1")), True),
    ("found: the first end is 3 clocks away from the truth row", F, mem(F, {"first": lambda v: v - 3, "place": lambda v: v - 1}), False),
    ("found: the last end is 3 clocks away from the truth row", F, mem(F, {"last": lambda v: v + 3, "place": lambda v: v + 2}), False),
    ("found: the last block did not go out in the middle", F, mem(F, {"place": lambda v: v + 1}), False),
    ("found: the bit length is one clock too long", F, mem(F, {"bit": lambda v: v + 1}), False),
    ("found: the card is still searching", F, mem(F, {"state": 1}), False),
    ("found: the card fell back", F, mem(F, {"state": 6}), False, r"not in the middle"),
    ("found: a block is asked again in the last command, counted by both", F, more(F, 1), False),
    ("found: a block is asked again, seen by the card alone", F, mem(F, {LOW("wrong"): lambda v: v + 1}), False),
    ("found: fewer than 256 blocks after the search", F, mem(F, {"tried": 0, LOW("tried"): 200}), False),
    ("found: the truth row has a wrong read, so there is no true range", F, one(T + ".txt", rb"^(TUNE D 7 \w{8} )\w{8}", rb"\g<1>00000000"), False),
    ("one byte of DATA.BIN differs, both files", F, both(F, rb"(00001230  )..", rb"\g<1>00"), False),
    ("one byte of DATA.BIN differs, only the lines with times", F, one(F + ".txt", rb"(00001230  )..", rb"\g<1>00"), False),
    ("one byte of DATA.BIN differs, only the raw bytes", F, one(F + ".raw", rb"(00001230  )..", rb"\g<1>00"), False),
    ("one line of the dump is missing", F, both(F, rb"[^\n]*00001230  [^\n]*\n", b""), False),
    ("HELLO.TXT has another word", F, both(F, rb"protocol chip that", b"protocol ship that"), False),
    ("the listing shows another size", F, both(F, rb"  129536 DATA", b"  129024 DATA"), False),
    ("the mount fails", F, both(F, rb"Successfully mounted FAT fs at /SD:", b"Error mounting FAT fs: -5"), False),
    ("the two dumps of the record differ", F, mem(F, {"last": lambda v: v + 1}, b"2"), False),
    ("the program in the chip has a planted offset", F, mem(F, {"plant": 16}), False),
    ("the record is missing (the row ended by the time limit)", F, one(F + "_board.txt", rb"\(END file\)", b"(time limit)"), False),
    ("no board log", F, gone(F + "_board.txt"), False),
    ("the host started again during a command", F, add(F, TEST, b"*** Booting Zephyr OS build v4.5.1 ***"), False),
    ("no boot banner", F, both(F, rb"\*\*\* Booting Zephyr OS build", b"*** Something else"), False),
    ("another error line of the driver, the user sees nothing", F, add(F, READ, b"[00:01:00.000,000] <err> sd: Failed to read from SDMMC -84"), False),
    ("the echo is not what was sent", F, both(F, rb"(uart:~\$ (?:\x1b\[m)?)fs ls /SD:", rb"\1fs lz /SD:"), False),
    ("the log ends in the middle of a read", F, all_of(cut(F + ".txt", b"00001230  "), cut(F + ".raw", b"00001230  ")), False),
    ("a command of the plan is missing", F, one(F + ".txt", rb"^# [\d.]+ send fs ls /SD:\n(?:.*\n)*?# [\d.]+ end fs ls /SD:.*\n", b""), False),
    ("no log of a row", F, gone(F + ".txt"), False),
    ("no raw bytes of a row", F, gone(F + ".raw"), False),
    ("right: no window at all is allowed", N, mem(N, {"state": 4}), True),
    ("right: a card that did not fall back is allowed", N, mem(N, {"state": 3}), True, r"SDCARD_REFUSED nodma_664_new: 3 of 253 blocks in the last command by the log, 3 behind the search by the card, \d+ ms, card at the end: middle"),
    ("right: 65 blocks refused in the last command", N, more(N, 62), True, r"SDCARD_REFUSED nodma_664_new: 65 of 253"),
    ("right: 66 blocks refused in the last command", N, more(N, 63), False, r"66 blocks refused in the last command, more than 65"),
    ("right: the data of the version before under the name of the third", N, take(N, V), False, r"blocks refused in the last command, more than 65"),
    ("right: one byte differs, both files", N, both(N, rb"(00001230  )..", rb"\g<1>00"), False, r"1 WRONG BLOCKS PASSED ON"),
    ("right: a line \"Bad data CRC\" is lost", N, drop(N), False),
    ("right: the shell lost log messages", N, add(N, TEST, b"--- 7 messages dropped ---"), False),
    ("right: an ordinary block was wrong, counted by both", N, all_of(add(N, READ), mem(N, {"plain_wrong": 1})), False),
    ("right: no second capture: nothing else changes", N, gone(N + "_long.csv"), True, r"second capture: no long pause came, or no capture"),
    ("right: a card that fell back is allowed at the other clock too", Q, mem(Q, {"state": 6}), True),
    ("meter: no long pause at all: observed, not judged", N, mem(N, {0xA0 + 26: 0}, core=b"1"), True, r"SDCARD_CAUSE nodma_664_new, meter: 0 long pauses .* -> DOES NOT FIT"),
    ("meter: the two dumps differ", N, mem(N, {0xA0 + 26: 0}, b"2", b"1"), False),
    ("paced: one byte differs, both files", C, both(C, rb"(00001230  )..", rb"\g<1>00"), False, r"SDCARD_CURE .* 1 wrong blocks .* -> NOT CURED"),
    ("paced: the timer got another beat than the plan says", C, both(C, rb"Writing value 0x210", b"Writing value 0x213"), False),
    ("paced: a command for the timer is missing", C, one(C + ".txt", rb"^# [\d.]+ send devmem 0x4000100C 32 0x100\n(?:.*\n)*?# [\d.]+ end devmem 0x4000100C.*\n", b""), False),
    ("paced: no capture: the data are judged, the pause is not claimed", C, gone(C + ".csv"), True, NOT),
    ("paced: the captures show another pause than the one that was set", C, shot(C, OTHER), True, NOT),
    ("paced: the captures show no pause", C, shot(C, D), True, NOT),
    ("fault: the version before is refused often: told, not judged", V, one(V + ".txt", rb"^(# [\d.]+ finished .*)", rb"\1"), True, r"ROW nodma_664_prev \[fault\] PASS.*NOT JUDGED"),
    ("fault: the version before is hardly refused", V, take(V, N), True, r"SDCARD_REFUSED nodma_664_prev: 3 of 253"),
    ("fault: the shell lost a log message: told, not judged, and the card has the right number", V, all_of(drop(V, -1), add(V, TEST, b"--- 1 messages dropped ---")), True,
     r"NOT JUDGED, not kept: the shell lost log messages; the two witnesses do not agree", r"SDCARD_REFUSED nodma_664_prev: %d of 253 blocks in the last command by the log, %d behind" % (LATE - 1, LATE)),
    ("fault: the refused blocks come every 20 ms", V, times(V, lambda n: 20 * n + n % 5), True, r"SDCARD_CAUSE nodma_664_prev, log times: .* within 4\.0 ms -> FITS"),
    ("fault: the refused blocks come without order: observed, not judged", V, times(V, lambda n: 7 * n), True, r"SDCARD_CAUSE nodma_664_prev, log times: .* -> DOES NOT FIT"),
    ("fault: the record is missing", V, gone(V + "_board.txt"), False),
    ("fault: the log ends in the middle of the read", V, all_of(cut(V + ".txt", b"00001230  "), cut(V + ".raw", b"00001230  ")), False),
    ("truth: one read wrong, not counted by the host", T, one(T + ".txt", rb"^(TUNE D 7 \w{8} )\w{8}", rb"\g<1>00000000"), False),
    ("truth: another seed", T, one(T + ".txt", rb"^(TUNE PAIRS n=500 seed=)\d+", rb"\g<1>7"), False),
    ("truth: the record is not what the host read", T, one(T + ".txt", rb"^(TUNE RECORD 1 \w\w) (\w)(\w)", lambda m: m[1] + b" " + m[2] + (b"0" if m[3] != b"0" else b"f")), False),
    ("truth: an end in the record is moved", T, one(T + ".txt", rb"^(TUNE RECORD 2 \w\w \w\w) \w\w", rb"\1 70", 0), False),
    ("truth: another divider in the clock register", T, one(T + ".txt", rb"^(TUNE CLOCK cr=\w+ cfgr=\w+ pllcfgr=\w+ cr1=03)6c", rb"\g<1>64"), False),
    ("truth: a pause between bytes", T, one(T + ".txt", rb"^(TUNE PAIRS n=500 .* len5=\d+\.\.)\d+", rb"\g<1>9999"), False),
    ("truth: the log ends in the middle", T, cut(T + ".txt", b"TUNE D 300 "), False),
]


def verdict(folder, plan):
    shots = [SHOTS if folder.endswith("case00") else folder]
    j = subprocess.run([sys.executable, "-B", os.path.join(HERE, "judge_sdcard.py"), plan, folder] + shots, capture_output=True, text=True).stdout
    r = subprocess.run(["perl", os.path.join(HERE, "recount_sdcard.pl"), plan, folder] + shots, capture_output=True, text=True).stdout
    jl, rl = ([x for x in t.splitlines() if x.startswith("COUNT ")] for t in (j, r))
    judge, second = "SDCARD_JUDGE PASS" in j.splitlines(), "RECOUNT_END trouble 0" in r.splitlines()
    why = [x.split("** ", 1)[1] for x in j.splitlines() if x.startswith("ROW") and "] FAIL" in x]
    return judge and second and jl == rl, judge, second, jl == rl, why, j + r


def write(folder, files):
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        os.remove(os.path.join(folder, f))                                       # files of an earlier run of this test
    for f, t in files.items():
        if not f.startswith("*"):
            open(os.path.join(folder, f), "wb").write(t)


good = {}
for row, r in ROWS.items():
    for e in (".txt",) if r[3] == "truth" else (".txt", ".raw", "_board.txt"):
        good[row + e] = open(os.path.join(GOOD, row + e), "rb").read()
write(os.path.join(WORK, "case00"), good)
ok, _, _, same, why, text = verdict(os.path.join(WORK, "case00"), PLAN)
print(text + "CASE %s: the rehearsal as it is: %s" % ("as expected" if ok else "NOT AS EXPECTED", "PASS" if ok else "FAIL " + " | ".join(why)), flush=True)
n_bad = int(not ok)
for i, (name, row, change, want, *words) in enumerate(CASES, 1):
    rows = [ROWS[row]] if ROWS[row][6] == "-" else [ROWS[ROWS[row][6]], ROWS[row]]
    files = {f: t for f, t in good.items() if re.sub(r"(_board)?\.\w+$", "", f) in [r[0] for r in rows]}
    files.update({"*" + f: t for f, t in good.items()})
    for r in sorted({D, C, OTHER, row}):
        for e in (".csv", "_long.csv"):
            if os.path.exists(os.path.join(SHOTS, r + e)):
                files.update({x + r + e: open(os.path.join(SHOTS, r + e), "rb").read() for x in ("*",) + ("",) * (r == row)})
    before = dict(files)
    change(files)
    assert files != before or words, name
    folder, plan = os.path.join(WORK, "case%02d" % i), os.path.join(WORK, "case%02d.tsv" % i)
    write(folder, files)
    open(plan, "w").write("".join("\t".join(r) + "\n" for r in rows))
    ok, judge, second, same, why, text = verdict(folder, plan)
    said = all(re.search(w, text) for w in words)
    n_bad += ok != want or not said
    print("CASE %s: %s (%s): %s (judge %s, second count %s, counts %s)%s" % (
        "as expected" if ok == want and said else "NOT AS EXPECTED", name, row, "PASS" if ok else "FAIL", "PASS" if judge else "FAIL", "ok" if second else "trouble",
        "agree" if same else "differ", "; " + why[0][:150] if why else ""), flush=True)
print("TEST_JUDGE", "PASS" if n_bad == 0 else "FAIL", len(CASES) + 1, "sets")
sys.exit(n_bad != 0)
