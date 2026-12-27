#!/usr/bin/env python3
# 찾기 시험(칩이 디버그 탐침의 읽는 때를 스스로 찾음)의 facts.json 에서 수를 읽어 README.md 와 docs/ 의 정해진 자리에 문장·표를 넣는 도구 (찾는 구절이 하나라도 정확히 한 번이 아니면 아무것도 쓰지 않음)
"""usage: python3 -B apply_find_docs.py <repository> [<evidence name>; default: the newest board_dapfind_c16c4d8b_* of the repository]

Run after build_evidence_find.py, before or after apply_dap_docs.py. The verdict and every number come from facts.json and rerun/judge.txt.
Stops without writing anything: exit 2 if the evidence is incomplete, exit 3 if an anchor is not found exactly once in its file, or if a
document names the evidence already.
Verdict PASS: README.md, docs/submission.md, writeup.md, novelty.md, tour.md, faq.md, board/README.md, swd.md, verification.md, claims.md,
ledger.yaml. Verdict FAIL: only board/README.md, swd.md, verification.md and claims.md, and they say that the test failed.
Last line: FIND_DOCS_DONE <n> files: ..."""
import json
import os
import re
import sys

if len(sys.argv) not in (2, 3):
    sys.exit(__doc__)
repo = os.path.abspath(sys.argv[1])
found = sorted(d for d in os.listdir(repo + "/evidence") if re.fullmatch(r"board_dapfind_c16c4d8b_\d{8}", d))
NAME = sys.argv[2] if len(sys.argv) == 3 else found[-1] if found else ""
E = f"{repo}/evidence/{NAME}"
rd = lambda p: open(p, encoding="utf8").read()
missing = [f for f in ("summary.md", "facts.json", "swd_search.png", "rerun/judge.txt", "registration/PREREG_dap_find.md.ots") if not NAME or not os.path.exists(f"{E}/{f}")]
if missing:
    print(f"STOP: evidence/{NAME} has no {missing} - nothing was written")
    sys.exit(2)
F, JUDGE = json.loads(rd(E + "/facts.json")), rd(E + "/rerun/judge.txt")
OK, DATE, C, CT, N = F["verdict"] == "PASS", F["date"], F["clocks"], F["controls"], F["searches"]
WHY = "; ".join(F["missed"])
of = lambda x: f"{x[0]:,} of {x[1]:,}"
pair = lambda v: " to ".join(f"{x:+d}" if x else "0" for x in v)
mhz = [f"{c['real'] / 1000:.2f}" for c in C.values()]
SPEEDS = ", ".join(mhz[:-1]) + " and " + mhz[-1] + " MHz"
WORST = F["worst_ns"]
link = lambda up, text="evidence": f"[{text}]({up}evidence/{NAME}/summary.md)"
HOW = f"{N[1]:,} searches at {len(C)} clock speeds"
wrong = sum(c["judged_wrong"] for c in CT.values())
must = sum(c["must_be_wrong"] for c in CT.values())
CTL = f"{wrong} of {must} searches with a planted mistake were judged wrong"
ended = "" if OK else f" **The test failed** by the rules fixed before the run: {WHY}. {of(N)} searches were right."

# 1. the sentences
README_ROW = (f"| **[A debugger of ARM microcontrollers](evidence/{NAME}/summary.md)** (SWD): ARM's own probe firmware and OpenOCD, neither changed, over real wires | "
              f"{HOW}, within {WORST} ns of the moments that the probe's own timers measured |\n")
SUBMISSION = (f"| **SWD**, the debug port of ARM microcontrollers, for ARM's probe firmware on an STM32G474 and OpenOCD, both unchanged, over wires | {HOW}: {SPEEDS} | "
              f"OpenOCD asks again after a wrong reply. From this alone the chip found both ends, within {WORST} ns of the two moments at which ARM's code reads. "
              f"The probe had measured these moments with its own timers, while the chip was silent ({link('../')}) |\n")
WRITEUP = (f"| Debug probe with ARM's firmware, and OpenOCD, over wires; the chip is the microcontroller that they debug (SWD) | {HOW} | "
           f"both ends within {WORST} ns of the two moments that the probe measured with its own timers ({link('../', 'record')}) |\n")
NOVELTY = f" A debugger needs none either: OpenOCD asks a microcontroller again after a wrong reply over SWD, and in the place of the microcontroller the chip found when ARM's probe firmware reads ({link('../')})."
TOUR = (f"- **A debugger needs none either.** The chip played the debug port of an ARM microcontroller (SWD). OpenOCD and ARM's probe firmware, both unchanged, ask again after a wrong reply. "
        f"From this the chip found when the probe reads, in {HOW}, within {WORST} ns of what the probe's own timers had measured ({link('../')}).\n")
FAQ = f" OpenOCD, which debugs microcontrollers, asks again after a wrong reply too; in the place of a microcontroller the chip found when ARM's probe firmware reads ([board runs](board/README.md#a-debugger-with-no-program-of-ours-behind-it), {link('../')})."
TOP = (f"| [A debugger, with no program of ours behind it](#a-debugger-with-no-program-of-ours-behind-it) | ARM's probe firmware on the STM32G474 and OpenOCD on the PC, both unchanged | "
       + (f"{HOW}: both ends within {WORST} ns of the moments that the probe's own timers measured |\n" if OK else f"the registered test failed: {of(N)} searches right |\n"))
TABLE = "\n".join(f"| {m} MHz | {of(c['searches'])} | {c['reading_ns'][0]:,} ns after the clock falls | {pair(c['early_ns'])} ns from it | {c['reading_ns'][1]:,} ns after the clock falls | {pair(c['late_ns'])} ns from it |" for m, c in zip(mhz, C.values()))
BOARD = f"""## A debugger, with no program of ours behind it

![The chip's data wire over two clock cycles, for seven replies. The probe must read 1 at the first red line and 0 at the second. While the wire falls before the first reading, OpenOCD asks again. When it falls just behind that reading, OpenOCD goes on: the early end. Then the wire falls after the second reading and moves earlier until OpenOCD goes on again: the late end. From then on the chip changes its data in the middle.](../../evidence/{NAME}/swd_search.png)

*The reply begins with 1, 0. The chip moves the fall between the two bits until OpenOCD goes on. Not to scale; a search needs more tries than the picture shows.*

On {DATE} the chip, in an FPGA, played the debug port of an ARM microcontroller (SWD). The probe was an STM32G474 with ARM's own firmware (CMSIS-DAP 2.1.2), and OpenOCD ran on the PC; neither was changed. OpenOCD first asks for an identification number. After a wrong reply it asks again, and after a right one it goes on. The chip had no other sign. A hash chose the clock of every search, and nobody told it to the chip.{ended}

| Clock | Searches right | The probe reads the first bit | The chip's early end | The probe reads the second bit | The chip's late end |
|---|---|---|---|---|---|
{TABLE}

**How the true moments are known.** The chip was silent, and a timer of the probe's microcontroller pulled the data wire low, 7 ns later each time, while ARM's code read. What the code returned told which bit it had read before the fall. So the chip had no part in it.

**The controls.** {CTL}: a chip that does not search, a chip that takes a wrong reply for a right one, and a clock that did not change when the list said so.

**What it does not show.** One probe firmware, one program on the PC, one set of wires. The host has to ask again after a wrong reply. Only a change from 1 to 0 was moved. The chip is the submitted design in an FPGA, not silicon. The rows, the rules and the files were time-stamped before the run.

Evidence: [`evidence/{NAME}`](../../evidence/{NAME}/summary.md).

"""
SWD = f"""
### {DATE}: the chip finds when the debugger reads

`swd_target_find.pe` is `swd_target_gen.pe` with a search in front. It moves the first fall of its reply until OpenOCD goes on, first from too early to later, then from too late to earlier. Then it changes its data half a clock away from both ends.{ended}

{f"In {HOW} ({SPEEDS}) both ends lay within {WORST} ns of the two moments at which ARM's probe firmware reads. " if OK else ""}[Picture and table](board/README.md#a-debugger-with-no-program-of-ours-behind-it), {link('../')}, [program](../evidence/{NAME}/tools/search/swd_target_find.pe).
"""
RUNS = (f"| The chip finds when a debug probe reads its reply, over SWD, bit md5 `c16c4d8b`, {DATE} | an FPGA emulation, not a chip, of the v4 RTL (`src/` `8c316b21`) | "
        f"`swd_target_find.pe`, one hart. The debugger is ARM's CMSIS-DAP 2.1.2 on an STM32G474 with OpenOCD on a PC, both unchanged. A hash chooses the clock of every search. The truth comes from two timers of the STM32G474. Rows, amounts, rules and files time-stamped before the run | "
        f"`{re.search(r'^FIND_JUDGE .*$', JUDGE, re.M)[0]}`{'' if OK else ': ' + WHY}. {of(N)} searches right. {CTL} ({link('../')}) |\n")
BEFORE = ("| Before the stamp: the search on SWD, where the true moments come from | the chip's reply set to each place in turn, and the right answers of the probe counted | the simulation of the development plan: at 1000 kHz the count had no clear end, and the judge said FAIL. "
          "Also, both sides of the comparison came from the chip | a timer of the probe's microcontroller makes the fall while the chip is silent, and ARM's code reads it | "
          f"`FIND_JUDGE {'PASS' if OK else 'FAIL'}`; the largest distance {WORST} ns, limit {F['limit_ns']} ns | [notes](../evidence/{NAME}/simulation/notes.txt) points 1 and 2 |\n")
CLAIMS = f"# the chip finds when a debug probe reads its reply\n(cd evidence/{NAME} && python3 tools/search/judge_find.py tools/search/plan_find.tsv run | tail -n 1)      # {JUDGE.strip().splitlines()[-1]}\n"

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
    lit("README.md", "CAN and SD card hosts repeat a bad transfer by themselves; on most SPI", "CAN and SD card hosts repeat a bad transfer by themselves, and so does OpenOCD, a program that debugs microcontrollers; on most SPI")
    behind("README.md", f"| **[SD card driver of Zephyr]({SD}),**", README_ROW)
    behind("docs/submission.md", "| **SD card** on SPI, for Zephyr on an STM32G474,", SUBMISSION)
    lit("docs/writeup.md", "Only the CAN controller has its moment in a register; the others are compared with a slow sweep:", "Only the CAN controller has its moment in a register, and the debug probe measured its own with a timer; the others are compared with a slow sweep:")
    behind("docs/writeup.md", "| SD card host, Zephyr on a microcontroller, over wires;", WRITEUP)
    lit("docs/novelty.md", f"found when an STM32G474 reads ([evidence](../{SD})).", f"found when an STM32G474 reads ([evidence](../{SD}))." + NOVELTY)
    behind("docs/tour.md", "- **An SD card needs no program of ours on the host.**", TOUR)
    SDFAQ = f"([board runs](board/README.md#an-sd-card-with-no-program-of-ours-on-the-host), [evidence](../{SD})). The driver prints a line \"Bad data CRC\" for each repeat, so the search shows in the host's log."
    lit("docs/faq.md", SDFAQ, SDFAQ + FAQ)
behind("docs/board/README.md", "| [An SD card, with no program of ours on the host](#an-sd-card-with-no-program-of-ours-on-the-host) |", TOP)
lit("docs/board/README.md", "\n## When a UART receiver reads a bit\n", "\n" + BOARD + "## When a UART receiver reads a bit\n")
MAIN = "- What this did not show: other probes and programs, a processor behind the port"          # the last line of the section of apply_dap_docs.py, if that ran before
behind("docs/swd.md", MAIN if MAIN in text("docs/swd.md") else "Logs, the script and the image: [evidence/board_swd_mem_g474_cc9fbbae_20261119]", SWD)
NEXT = "| The board self test, the submitted RTL (v4), bit md5 `27f8cb46`, 2026-12-25 20:42 to 20:43 |"
lit("docs/verification.md", NEXT, RUNS + NEXT)
behind("docs/verification.md", "| Before the stamp: UART receivers, the number of looks |", BEFORE)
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
    ledger += entry("dap_find_searches", N[1], "searches", "searches of the chip for the reading moment of ARM's probe firmware over SWD, registered run, without the controls", "sum_regex",
                    r"^find\w*: \d+ of (\d+) searches right",
                    [("README.md", r"over real wires \| ([\d,]+) searches at \d clock speeds, within \d+ ns of the moments that the probe"), ("docs/submission.md", r"both unchanged, over wires \| ([\d,]+) searches at \d clock speeds"),
                     ("docs/writeup.md", r"debug \(SWD\) \| ([\d,]+) searches"), ("docs/board/README.md", r"both unchanged \| ([\d,]+) searches at \d clock speeds: both ends within")])
    ledger += entry("dap_find_worst_ns", WORST, "ns", "largest distance between an end that the chip found and the moment at which ARM's probe firmware reads, registered run", "regex_in_file",
                    r"^FIND_JUDGE .*ARM's reading (\d+) ns \(limit",
                    [("README.md", r"clock speeds, within (\d+) ns of the moments that the probe's own timers"), ("docs/submission.md", r"within (\d+) ns of the two moments at which ARM's code reads"),
                     ("docs/writeup.md", r"both ends within (\d+) ns of the two moments that the probe measured"), ("docs/board/README.md", r"both ends within (\d+) ns of the moments that the probe's own timers")])
    files["docs/ledger.yaml"] = ledger
if text("evidence/README.md").count(f"| `{NAME}` |") != 1:
    fails.append(f"evidence/README.md: not one row for {NAME} (run build_evidence_find.py first)")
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
print(f"FIND_DOCS_DONE {len(changed)} files: {' '.join(changed)}; verdict {F['verdict']}")
