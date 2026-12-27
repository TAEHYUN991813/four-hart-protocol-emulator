#!/usr/bin/env python3
# JTAG 찾기 시험(칩이 손대지 않은 OpenOCD 가 TDO 를 읽는 때를 스스로 찾음)의 facts.json 에서 수를 읽어 README.md 와 docs/ 의 정해진 자리에 문장·표를 넣는 도구 (찾는 구절이 하나라도 정확히 한 번이 아니면 아무것도 쓰지 않음)
"""usage: python3 -B apply_jfind_docs.py <repository> [<evidence name>; default: the newest board_dapjfind_c16c4d8b_* of the repository]

Run after build_evidence_jfind.py, before or after apply_dap_docs.py and apply_find_docs.py. The verdict and every number come from facts.json and rerun/judge.txt.
Stops without writing anything: exit 2 if the evidence is incomplete, exit 3 if an anchor is not found exactly once in its file, or if a
document names the evidence already.
Verdict PASS: README.md, docs/submission.md, writeup.md, tour.md, board/README.md, jtag_tap.md, verification.md, claims.md, ledger.yaml.
Verdict FAIL: only board/README.md, jtag_tap.md, verification.md and claims.md, and they say that the test failed.
Last line: JFIND_DOCS_DONE <n> files: ..."""
import json
import os
import re
import sys

if len(sys.argv) not in (2, 3):
    sys.exit(__doc__)
repo = os.path.abspath(sys.argv[1])
found = sorted(d for d in os.listdir(repo + "/evidence") if re.fullmatch(r"board_dapjfind_c16c4d8b_\d{8}", d))
NAME = sys.argv[2] if len(sys.argv) == 3 else found[-1] if found else ""
E = f"{repo}/evidence/{NAME}"
rd = lambda p: open(p, encoding="utf8").read()
missing = [f for f in ("summary.md", "facts.json", "jtag_search.png", "rerun/judge.txt", "registration/PREREG_dap_jfind.md.ots") if not NAME or not os.path.exists(f"{E}/{f}")]
if missing:
    print(f"STOP: evidence/{NAME} has no {missing} - nothing was written")
    sys.exit(2)
F, JUDGE = json.loads(rd(E + "/facts.json")), rd(E + "/rerun/judge.txt")
OK, DATE, P, S, CT = F["verdict"] == "PASS", F["date"], F["programs"], F["searches"], F["controls"]
FAST, SLOW = max(S, key=int), min(S, key=int)
WHY = "; ".join(F["missed"])
of = lambda x: f"{x[0]:,} of {x[1]:,}"
con = lambda kind, k: of([P[kind][k]["right"], P[kind][k]["asked"]])
ans = lambda kind, k: of([P[kind][k]["answers"], P[kind][k]["lists"]])
span = lambda v: f"{v[0]}" if v[0] == v[1] else f"{v[0]} to {v[1]}"
mhz = lambda k: f"{S[k]['real'] / 1000:.2f} MHz"
BEFORE_, AFTER_, N = con("plain", FAST), con("find", FAST), [sum(s["searches"][i] for s in S.values()) for i in (0, 1)]
LONG = [(k, v) for k, v in P.get("long", {}).items()]
link = lambda up, text="evidence": f"[{text}]({up}evidence/{NAME}/summary.md)"
ended = "" if OK else f" **The test failed** by the rules fixed before the run: {WHY}."
CTL = " and ".join(f"{of([c['right'], c['asked']])} connections right with {what}" for what, c in (("the two answers exchanged", CT.get("ctl_swap")), ("every answer taken as a refusal", CT.get("ctl_ignore"))) if c)

# 1. the sentences
README_ROW = (f"| **[OpenOCD over JTAG](evidence/{NAME}/summary.md)**, with ARM's own probe firmware, neither changed, over real wires | "
              f"at {mhz(FAST)} {BEFORE_} starts of OpenOCD right with our ordinary program, {AFTER_} after a search |\n")
SUBMISSION = (f"| **JTAG**, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | {of(N)} searches at two clocks: {mhz(SLOW)} and {mhz(FAST)} | "
              f"At {mhz(FAST)} our ordinary program is too late for the probe: {BEFORE_} starts of OpenOCD were right. The chip then moved its data 40 ns earlier at each start. "
              f"OpenOCD sends one more reset after a wrong check of the chain. From this alone the chip found both ends, and {AFTER_} starts were right ({link('../')}) |\n")
WRITEUP = (f"| Debug probe with ARM's firmware, and OpenOCD, over wires; the chip is the device on its JTAG port | {of(N)} searches | "
           f"at {mhz(FAST)} {BEFORE_} starts of OpenOCD right with our ordinary program and {AFTER_} after a search ({link('../', 'record')}) |\n")
TOUR = (f"- **A debugger that failed, and worked after the chip had searched.** At a JTAG clock of {mhz(FAST)} our ordinary program answers too late for ARM's probe firmware, and {BEFORE_} starts of OpenOCD were right. "
        f"OpenOCD sends one more reset when its check of the chain goes wrong. From this alone the chip found when the probe reads. After that {AFTER_} starts were right, with nothing changed on the PC or in the probe ({link('../')}).\n")
TOP = (f"| [A debugger that fails, and works after the chip has searched](#a-debugger-that-fails-and-works-after-the-chip-has-searched) | ARM's probe firmware on the STM32G474 and OpenOCD on the PC, both unchanged, over JTAG | "
       + (f"at {mhz(FAST)} {BEFORE_} starts right with our ordinary program, {AFTER_} after a search |\n" if OK else f"the registered test failed: {BEFORE_} starts right with our ordinary program, {AFTER_} after a search |\n"))
WHO = {"plain": "the ordinary program", "find": "the program with the search, after its search", "fixed": "the same program without a search, always as early as it can be"}
TABLE = "\n".join(f"| {WHO[kind]} | {mhz(k)} | {con(kind, k)} | {ans(kind, k)} |" for kind in WHO if kind in P for k in (FAST, SLOW) if k in P[kind])
ENDS = "\n".join(f"| {mhz(k)} | {of(s['searches'])} | {span(s['starts'])} | {span(s['truth'])} | {span(s['early'])} | {span(s['late'])} |" for k, s in S.items())
PR = F.get("printed", {})
TOLD = "" if not all(PR.get(kind, {}).get("lines") for kind in ("plain", "find")) else "\nWhat OpenOCD printed at " + mhz(FAST) + " with the ordinary program:\n\n```\n" + "\n".join(PR["plain"]["lines"]) + "\n```\n\nand after a search:\n\n```\n" + "\n".join(PR["find"]["lines"]) + "\n```\n"
BOARD = f"""## A debugger that fails, and works after the chip has searched

![The chip's data wire over two clock cycles, for six cases. The probe must read 1 at the first red line and 0 at the second. At first the wire falls after the second reading, and OpenOCD sends one more reset. At each new start the wire falls 40 ns earlier. When it falls before the second reading, OpenOCD goes on: the late end. When it falls before the first reading, the extra reset comes again: the early end was the case before. From then on the chip changes its data in the middle.](../../evidence/{NAME}/jtag_search.png)

*The chip moves the change of its data until it has seen both ends. Not to scale; a search needs more tries than the picture shows.*

On {DATE} the chip, in an FPGA, was the device on the JTAG port of a debug probe. The probe was an STM32G474 with ARM's own firmware (CMSIS-DAP 2.1.2), and OpenOCD ran on the PC; neither was changed. Our ordinary program puts each bit out after the falling edge of the clock, as the JTAG standard says. At {mhz(FAST)} that is too late on this bench: the probe reads before a 1 has arrived, and OpenOCD believes in a second device that does not exist.{ended}

| The chip's program | Clock | Starts of OpenOCD right | Commands to ARM's code answered right |
|---|---|---|---|
{TABLE}
{TOLD}
**The only sign that the chip has.** At each start OpenOCD checks the chain with a short scan. If it goes wrong, OpenOCD sends one more reset. The chip puts its data out 40 ns earlier at each new start and watches for this reset. Nobody tells it the clock or what is on the other side.

**How the true ends are known.** We set each place by hand, and ARM's code said what it read there. Places are counted in steps of 40 ns:

| Clock | Searches right | Starts of OpenOCD for a search | ARM's code reads right at the places | The chip's early end | The chip's late end |
|---|---|---|---|---|---|
{ENDS}

**The controls.** After a search with a planted mistake nothing may work: {CTL}.

**What it does not show.** That a search is needed: as the third program shows, a fixed early setting works here too, if somebody knows that it is right. Early data leave the rule of the JTAG standard on purpose. One probe firmware, one program on the PC, one set of wires. The chip is the submitted design in an FPGA, not silicon. The rows, the rules and the files were time-stamped before the run.

Evidence: [`evidence/{NAME}`](../../evidence/{NAME}/summary.md).

"""
TAP = f"""## {DATE}: the chip finds when the host reads TDO

`jtag_tap_find.pe` is `jtag_tap.pe` with a search and with loops that can change TDO before the falling edge of TCK. A host cannot see when TDO changes, as long as each bit is there when it reads it. At {mhz(FAST)} OpenOCD with ARM's probe firmware, both unchanged, had {BEFORE_} starts right with the ordinary program and {AFTER_} after the search.{ended} [Picture and tables](board/README.md#a-debugger-that-fails-and-works-after-the-chip-has-searched), {link('../')}, [program](../evidence/{NAME}/tools/jtag_search/jtag_tap_find.pe).

With this setting the chip is not a device by the rule of IEEE 1149.1 for TDO. In a chain with other devices use the ordinary program. The program with the search is also slower: with the ordinary timing it passes the speed test of `test/test_jtag_tap.py` up to 1.25 MHz, and the ordinary program passes it up to 2.44 MHz.

"""
RUNS = (f"| A debugger that fails, and works after the chip has searched, over JTAG, bit md5 `c16c4d8b`, {DATE} | an FPGA emulation, not a chip, of the v4 RTL (`src/` `8c316b21`) | "
        f"`jtag_tap_find.pe`, one hart, against the ordinary `jtag_tap.pe`. The debugger is ARM's CMSIS-DAP 2.1.2 on an STM32G474 with OpenOCD on a PC, both unchanged. A hash orders the blocks. The truth comes from ARM's code at places set by hand. Rows, amounts, rules and files time-stamped before the run | "
        f"`{re.search(r'^JFIND_JUDGE .*$', JUDGE, re.M)[0]}`{'' if OK else ': ' + WHY}. At {mhz(FAST)} {BEFORE_} starts of OpenOCD right with the ordinary program, {AFTER_} after a search; {of(N)} searches right ({link('../')}) |\n")
CLAIMS = f"# a debugger that fails, and works after the chip has searched\n(cd evidence/{NAME} && python3 tools/jtag_search/judge_jfind.py tools/jtag_search/plan_jfind.tsv run | tail -n 1)      # {JUDGE.strip().splitlines()[-1]}\n"

# 2. every change, checked in memory before anything is written
files, fails = {}, []


def text(path):
    if path not in files:
        files[path] = rd(f"{repo}/{path}")
        if NAME in files[path] and path != "evidence/README.md":
            fails.append(f"{path}: names {NAME} already (was this tool run before?)")
    return files[path]


def lit(path, old, new):
    """old, found once in path, is replaced by new"""
    t = text(path)
    if t.count(old) != 1:
        fails.append(f"{path}: {old!r} found {t.count(old)} times")
    else:
        files[path] = t.replace(old, new)


def behind(path, start, new):
    """new goes behind the one line that begins with start"""
    lines = [l for l in text(path).split("\n") if l.startswith(start)]
    if len(lines) != 1:
        fails.append(f"{path}: {len(lines)} lines begin with {start!r}")
    else:
        files[path] = files[path].replace(lines[0] + "\n", lines[0] + "\n" + new)


SD = "evidence/board_sdcard_c16c4d8b_20261226/summary.md"
if OK:
    behind("README.md", f"| **[SD card driver of Zephyr]({SD}),**", README_ROW)
    behind("docs/submission.md", "| **SD card** on SPI, for Zephyr on an STM32G474,", SUBMISSION)
    behind("docs/writeup.md", "| SD card host, Zephyr on a microcontroller, over wires;", WRITEUP)
    behind("docs/tour.md", "- **An SD card needs no program of ours on the host.**", TOUR)
behind("docs/board/README.md", "| [An SD card, with no program of ours on the host](#an-sd-card-with-no-program-of-ours-on-the-host) |", TOP)
lit("docs/board/README.md", "\n## When a UART receiver reads a bit\n", "\n" + BOARD + "## When a UART receiver reads a bit\n")
lit("docs/jtag_tap.md", "## Limits\n", TAP + "## Limits\n")
NEXT = "| The board self test, the submitted RTL (v4), bit md5 `27f8cb46`, 2026-12-25 20:42 to 20:43 |"
lit("docs/verification.md", NEXT, RUNS + NEXT)
END = "```\n\nWhat they print is in the `recount/` folder of each run."
lit("docs/claims.md", END, CLAIMS + END)
q = lambda s: s.replace("'", "''")
JFILE = f"evidence/{NAME}/rerun/judge.txt"


def entry(id_, value, unit, what, kind, regex, mentions):
    """one entry of the ledger: a number, where it comes from, and the documents that say it"""
    m = "".join(f"      - file: '{f}'\n        regex: '{q(r)}'\n" for f, r in mentions)
    return (f"\n  - id: '{id_}'\n    value: {value}\n    unit: '{unit}'\n    what: '{q(what)}'\n    rtl: 'v4, src/ 8c316b21, FPGA'\n    source: ['{JFILE}']\n    derive:\n      kind: '{kind}'\n      file: '{JFILE}'\n"
            f"      regex: '{q(regex)}'\n      group: 1\n    evidence_status: derived\n    mentions:\n{m}")


if OK:
    ledger = text("docs/ledger.yaml").rstrip("\n") + "\n"
    for id_, kind, what in (("dap_jfind_before", "plain", "with the ordinary program, too late for the probe"), ("dap_jfind_after", "find", "after a search of the chip")):
        n, m = P[kind][FAST]["right"], P[kind][FAST]["asked"]
        num = lambda a, b: a + r"([\d,]+) of [\d,]+ " + b
        ledger += entry(id_, n, "starts", f"starts of OpenOCD over JTAG at the fast clock that were right, of {m:,}, {what}, registered run", "regex_in_file",
                        rf"^\w+ +{kind}, asked {FAST} kHz: \d+ blocks, (\d+) of \d+ connections",
                        [("README.md", num(r"at [\d.]+ MHz ", "starts of OpenOCD right with our ordinary program, ") if kind == "plain" else num("right with our ordinary program, ", r"after a search \|")),
                         ("docs/submission.md", num("too late for the probe: ", "starts of OpenOCD were right") if kind == "plain" else num("the chip found both ends, and ", "starts were right")),
                         ("docs/writeup.md", num(r"at [\d.]+ MHz ", "starts of OpenOCD right with our ordinary program and ") if kind == "plain" else num("right with our ordinary program and ", "after a search")),
                         ("docs/tour.md", num("too late for ARM's probe firmware, and ", "starts of OpenOCD were right") if kind == "plain" else num("After that ", "starts were right"))])
    files["docs/ledger.yaml"] = ledger
if text("evidence/README.md").count(f"| `{NAME}` |") != 1:
    fails.append(f"evidence/README.md: not one row for {NAME} (run build_evidence_jfind.py first)")
if fails:
    print("STOP: nothing was written")
    for x in fails:
        print("  ANCHOR", x)
    sys.exit(3)

# 3. write
changed = []
for path, t in files.items():
    if t != rd(f"{repo}/{path}"):
        open(f"{repo}/{path}", "w", encoding="utf8").write(t)
        changed.append(path)
print("still to do by hand: tools/readme_numbers.py inventory, tools/evidence_check.py manifest and a line in tools/recheck.py, when all runs of the day are in")
print(f"JFIND_DOCS_DONE {len(changed)} files: {' '.join(changed)}; verdict {F['verdict']}")
