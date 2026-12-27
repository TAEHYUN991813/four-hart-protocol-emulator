# 판정기와 두 번째 집계의 책상 시험: 예행 기록(좋은 것)과 한 군데씩 일부러 망친 사본을 넣어, 좋은 것만 PASS 이고 나머지는 모두 FAIL 인지 봄
"""usage: python3 -B test_judge.py <plan> <folder with the logs of a rehearsal> <work folder>
The verdict of a set is that of run_sdcard.sh: the judge says PASS, the second count has no trouble, and the COUNT lines of both are the same.
The first set is the whole rehearsal. Every other set holds the damaged row and the truth row that it is compared with.
"both" files of a row are the lines with times (.txt, read by the judge) and the bytes as they came (.raw, read by the second count).
For plan_compare.tsv the captures of the rehearsal lie in its folder shots/, and a case can also ask for words that the judge has to print."""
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


def drop(row):
    """One line "Bad data CRC" less, in both files."""
    return lambda s: (one(row + ".txt", rb"^[\d.]+\t.*Bad data CRC\n", b"")(s), one(row + ".raw", rb"[^\n]*Bad data CRC[^\n]*\n", b"")(s))


def mem(row, change, dumps=b"12"):
    """Other bytes in the record of the chip. change: {field name or address: new value, or a function of the old one}; a 16-bit field by its low byte + 1."""
    def f(s):
        done = []

        def line(m):
            a, v = int(m[3], 16), m[4].split()
            for k, new in change.items():
                i = (FIELD[k] if isinstance(k, str) else k) - a
                if 0 <= i < len(v) and m[1] in dumps:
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


LOW = lambda k: FIELD[k] + 1                                                       # address of the low byte of a 16-bit field
READ, TEST = b"fs read /SD:/DATA.BIN", b"fs read_test /SD:/DATA.BIN 1"
F, P, X, O, L, T = "find_1328", "plain_1328", "forced_1328", "once_1328", "plain_2656", "truth_1328"
CASES = [                                                    # what is damaged, row, change, expected verdict
    ("allowed: an end 2 clocks away from the truth row", F, mem(F, {"first": lambda v: v - 2, "place": lambda v: v - 1}), True),
    ("allowed: two boot banners in the reset step", F, all_of(one(F + ".txt", rb"^([\d.]+\t\*\*\* Booting .*\n)", rb"\1\1"), one(F + ".raw", rb"([^\n]*\*\*\* Booting [^\n]*\n)", rb"\1\1")), True),
    ("one byte of DATA.BIN differs, both files", F, both(F, rb"(00001230  )..", rb"\g<1>00"), False),
    ("one byte of DATA.BIN differs, only the lines with times", F, one(F + ".txt", rb"(00001230  )..", rb"\g<1>00"), False),
    ("one byte of DATA.BIN differs, only the raw bytes", F, one(F + ".raw", rb"(00001230  )..", rb"\g<1>00"), False),
    ("one line of the dump is missing", F, both(F, rb"[^\n]*00001230  [^\n]*\n", b""), False),
    ("HELLO.TXT has another word", F, both(F, rb"protocol chip that", b"protocol ship that"), False),
    ("the listing shows another size", F, both(F, rb"  129536 DATA", b"  129024 DATA"), False),
    ("the mount fails", P, both(P, rb"Successfully mounted FAT fs at /SD:", b"Error mounting FAT fs: -5"), False),
    ("a line \"Bad data CRC\" is lost", F, drop(F), False),
    ("a line \"Bad data CRC\" too many in the last read", F, add(F, READ), False),
    ("a block is asked again after the search, the card counted it", F, all_of(add(F, READ), mem(F, {LOW("wrong"): lambda v: v + 1})), False),
    ("a block is asked again after the search, seen by the card alone", F, mem(F, {LOW("wrong"): lambda v: v + 1}), False),
    ("the first end is 3 clocks away from the truth row", F, mem(F, {"first": lambda v: v - 3, "place": lambda v: v - 1}), False),
    ("the last end is 3 clocks away from the truth row", F, mem(F, {"last": lambda v: v + 3, "place": lambda v: v + 2}), False),
    ("the last block did not go out in the middle", F, mem(F, {"place": lambda v: v + 1}), False),
    ("the bit length is one clock too long", F, mem(F, {"bit": lambda v: v + 1}), False),
    ("the card is still searching", F, mem(F, {"state": 1}), False),
    ("the card found no early end", F, mem(F, {"state": 0x16}), False),
    ("fewer than 256 blocks after the search", F, mem(F, {"tried": 0, LOW("tried"): 200}), False),
    ("the two dumps of the record differ", F, mem(F, {"last": lambda v: v + 1}, b"2"), False),
    ("the program in the chip was the control with the planted offset", F, mem(F, {"plant": 16}), False),
    ("the record is missing (the row ended by the time limit)", F, one(F + "_board.txt", rb"\(END file\)", b"(time limit)"), False),
    ("no board log", F, gone(F + "_board.txt"), False),
    ("the host started again during a command", F, add(F, TEST, b"*** Booting Zephyr OS build v4.5.1 ***"), False),
    ("no boot banner", F, both(F, rb"\*\*\* Booting Zephyr OS build", b"*** Something else"), False),
    ("another error line of the driver, the user sees nothing", F, add(F, READ, b"[00:01:00.000,000] <err> sd: Failed to read from SDMMC -84"), False),
    ("the shell lost log messages", F, add(F, TEST, b"--- 7 messages dropped ---"), False),
    ("the echo is not what was sent", F, both(F, rb"(uart:~\$ (?:\x1b\[m)?)fs ls /SD:", rb"\1fs lz /SD:"), False),
    ("the log ends in the middle of a read", F, all_of(cut(F + ".txt", b"00001230  "), cut(F + ".raw", b"00001230  ")), False),
    ("a command of the plan is missing", P, one(P + ".txt", rb"^# [\d.]+ send fs ls /SD:\n(?:.*\n)*?# [\d.]+ end fs ls /SD:.*\n", b""), False),
    ("no log of a row", F, gone(F + ".txt"), False),
    ("no raw bytes of a row", F, gone(F + ".raw"), False),
    ("the truth row has a wrong read, so there is no true range", F, one(T + ".txt", rb"^(TUNE D 7 \w{8} )\w{8}", rb"\g<1>00000000"), False),
    ("the ordinary card: one block refused, counted by both", P, all_of(add(P, READ), mem(P, {"plain_wrong": 1})), False),
    ("the ordinary card launched blocks", P, mem(P, {LOW("tried"): 9}), False),
    ("the ordinary card works at the highest clock", L, all_of(take(L, P), without_last_command(L, READ)), False),
    ("the ordinary card is dead: no answer at the slow clock either", L, both(L, rb"[^\n]*Maximum SD clock[^\n]*\n", b""), False),
    ("the mount fails without \"Bad data CRC\"", L, drop(L), False),
    ("forced offset: the host took one of the launched blocks", X, all_of(drop(X), mem(X, {LOW("wrong"): lambda v: v - 1})), False),
    ("forced offset: nothing was launched and nothing refused", X, all_of(drop(X), drop(X), mem(X, {LOW("tried"): 0, LOW("wrong"): 0})), False),
    ("forced offset: the program in the chip had no planted offset", X, mem(X, {"plant": 0}), False),
    ("one spoiled block: two refused", O, all_of(add(O, READ), mem(O, {"plain_wrong": 2})), False),
    ("one spoiled block: none refused", O, all_of(drop(O), mem(O, {"plain_wrong": 0})), False),
    ("one spoiled block: the card did not count it", O, mem(O, {"plain_wrong": 0}), False),
    ("truth: one read wrong, not counted by the host", T, one(T + ".txt", rb"^(TUNE D 7 \w{8} )\w{8}", rb"\g<1>00000000"), False),
    ("truth: another seed", T, one(T + ".txt", rb"^(TUNE PAIRS n=500 seed=)\d+", rb"\g<1>7"), False),
    ("truth: the record is not what the host read", T, one(T + ".txt", rb"^(TUNE RECORD 1 \w\w) (\w)(\w)", lambda m: m[1] + b" " + m[2] + (b"0" if m[3] != b"0" else b"f")), False),
    ("truth: an end in the record is moved", T, one(T + ".txt", rb"^(TUNE RECORD 2 \w\w \w\w) \w\w", rb"\1 70", 0), False),
    ("truth: another divider in the clock register", T, one(T + ".txt", rb"^(TUNE CLOCK cr=\w+ cfgr=\w+ pllcfgr=\w+ cr1=03)6c", rb"\g<1>64"), False),
    ("truth: a pause between bytes", T, one(T + ".txt", rb"^(TUNE PAIRS n=500 .* len5=\d+\.\.)\d+", rb"\g<1>9999"), False),
    ("truth: the log ends in the middle", T, cut(T + ".txt", b"TUNE D 300 "), False),
]


SHOTS = os.path.join(GOOD, "shots")
if "paced_2656_t529_reg_1" in ROWS:                          # plan_compare.tsv
    F, D, N, C, G, READ = "dma_1328_new", "dma_2656_new", "nodma_664_new", "paced_2656_t529_new_1", "paced_2656_t529_reg_1", b"fs read /SD:/DATA.BIN 20480"
    OTHER, NOT = "paced_2656_t536_new_1", r"ROW paced_2656_t529_new_1 \[right\] PASS.*pause NOT MEASURED"
    shot = lambda row, src: lambda s: s.update({row + ".csv": s["*" + src + ".csv"]})
    CASES = [
        ("found: an end 3 clocks away from the truth row", F, mem(F, {"first": lambda v: v - 3, "place": lambda v: v - 1}), False),
        ("found: a block is asked again in the last command, counted by both", F, all_of(add(F, TEST), mem(F, {LOW("wrong"): lambda v: v + 1})), False),
        ("found: one byte of the search blocks differs", F, both(F, rb"(00001230  )..", rb"\g<1>00"), False),
        ("right: no window at all is allowed", N, mem(N, {"state": 4}), True),
        ("right: one byte differs, both files", C, both(C, rb"(00001230  )..", rb"\g<1>00"), False, r"SDCARD_CURE .* 1 wrong blocks .* -> NOT CURED"),
        ("right: one byte differs, only the raw bytes", C, one(C + ".raw", rb"(00001230  )..", rb"\g<1>00"), False),
        ("right: HELLO.TXT has another word", C, both(C, rb"protocol chip that", b"protocol ship that"), False),
        ("right: another error line of the driver", C, add(C, READ, b"[00:01:00.000,000] <err> sd: Failed to read from SDMMC -84"), False),
        ("right: a line \"Bad data CRC\" is lost", C, drop(C), False),
        ("right: an ordinary block was wrong, counted by both", C, all_of(add(C, READ), mem(C, {"plain_wrong": 1})), False),
        ("right: the program in the chip had a planted offset", C, mem(C, {"plant": 16}), False),
        ("right: the timer got another beat than the plan says", C, both(C, rb"Writing value 0x210", b"Writing value 0x213"), False),
        ("right: a command for the timer is missing", C, one(C + ".txt", rb"^# [\d.]+ send devmem 0x4000100C 32 0x100\n(?:.*\n)*?# [\d.]+ end devmem 0x4000100C.*\n", b""), False),
        ("right: no capture: the data are judged, the pause is not claimed", C, gone(C + ".csv"), True, NOT),
        ("right: the captures show another pause than the one that was set", C, shot(C, OTHER), True, NOT),
        ("right: the captures show no pause", C, shot(C, D), True, NOT),
        ("right: the data of the registered program under the name of the corrected one", C, take(C, G), False, r"-> NOT CURED"),
        ("fault: the registered program passes no wrong block on", G, take(G, C), True, r"SDCARD_FAULT .* 0 wrong blocks .* -> NOT REPRODUCED on the board"),
        ("fault: wrong blocks are reported and do not fail the run", G, one(G + ".txt", rb"^(# [\d.]+ finished .*)", rb"\1"), True, r"SDCARD_FAULT .* 2 wrong blocks .* -> SEEN on the board"),
        ("fault: the record is missing", G, gone(G + "_board.txt"), False),
        ("fault: the log ends in the middle of the read", G, all_of(cut(G + ".txt", b"00001230  "), cut(G + ".raw", b"00001230  ")), False),
    ]


def verdict(folder, plan):
    shots = [SHOTS if folder.endswith("case00") else folder] if os.path.isdir(SHOTS) else []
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
    for r in (F, D, C, G, OTHER) if words or "paced" in row else ():
        if os.path.exists(os.path.join(SHOTS, r + ".csv")):
            files.update({x + r + ".csv": open(os.path.join(SHOTS, r + ".csv"), "rb").read() for x in ("*",) + ("",) * (r == row)})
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
