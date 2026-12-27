#!/usr/bin/env python3
# 칩을 SWD·JTAG 디버그 대상으로 둔 시험의 증거(facts.json)에서 수를 읽어 README.md 와 docs/ 의 정해진 자리에 문장·표를 넣는 도구 (찾는 구절이 하나라도 정확히 한 번이 아니면 아무것도 쓰지 않음)
"""usage: python3 -B apply_dap_docs.py <repository> [<evidence name>; default: the newest board_dap_c16c4d8b_* of the repository]

Run after build_evidence_dap.py. The verdict and every number come from facts.json and rerun/judge.txt of the evidence folder.
Stops without writing anything: exit 2 if the evidence is incomplete, exit 3 if an anchor is not found exactly once in its file (file and anchor
are printed), or if a document names the evidence already.
Changes README.md (rows SWD and JTAG of the nine), docs/swd.md, docs/jtag.md, docs/jtag_tap.md, docs/board/README.md, docs/writeup.md,
docs/verification.md, docs/brief.md, docs/claims.md, docs/ledger.yaml and the list BOARD in tools/protocol_table.py, then runs
protocol_table.py write. Last line: DAP_DOCS_DONE <n> files: ..."""
import decimal
import json
import os
import re
import subprocess
import sys

if len(sys.argv) not in (2, 3):
    sys.exit(__doc__)
repo = os.path.abspath(sys.argv[1])
found = sorted(d for d in os.listdir(repo + "/evidence") if re.fullmatch(r"board_dap_c16c4d8b_\d{8}", d))
NAME = sys.argv[2] if len(sys.argv) == 3 else found[-1] if found else ""
E = f"{repo}/evidence/{NAME}"
rd = lambda p: open(p, encoding="utf8").read()
missing = [f for f in ("README.md", "facts.json", "rerun/judge.txt", "registration/PREREG_dap.md.ots") if not NAME or not os.path.exists(f"{E}/{f}")]
if missing:
    print(f"STOP: evidence/{NAME} has no {missing} - nothing was written")
    sys.exit(2)
F, JUDGE = json.loads(rd(E + "/facts.json")), rd(E + "/rerun/judge.txt")
S, T, OK, DATE = F["swd"], F["jtag"], F["verdict"] == "PASS", F["date"]
n = lambda x: f"{x:,}"
of = lambda x: f"{x[0]:,} of {x[1]:,}"
V = dict(re.findall(r"^DAP_ROW (\w+) (PASS|FAIL)$", JUDGE, re.M))
good = {"SWD": all(V[r] == "PASS" for r in V if r.startswith("swd")), "JTAG": all(V[r] == "PASS" for r in V if r == "jtag")}
WHY = "; ".join(F["missed"])
CLEAN = lambda x, connections: x["commands"][0] == x["commands"][1] and x["connections"][0] == x["connections"][1]
link = lambda up, text="record": f"[{text}]({up}evidence/{NAME}/README.md)"
TITLE = f"{DATE}: a debugger that is not ours"
slug = lambda t: re.sub(r"[^a-z0-9_ -]", "", t.lower()).replace(" ", "-")

# 1. the sentences
swd = f"{n(S['transfers'])} transfers and {n(S['connections'][1])} connections"
jtag = f"{n(T['scans'])} scans and {n(T['connections'][1])} connections"
says = {"SWD": f"{swd}, none wrong" if good["SWD"] else f"**failed** its registered test: {of(S['connections'])} connections and {of(S['commands'])} commands right",
        "JTAG": f"{jtag}, none wrong" if good["JTAG"] else f"**failed** its registered test: {of(T['connections'])} connections and {of(T['commands'])} commands right"}
TOP = {p: max((c["clock"][0], r, k) for r, x in F["rows"].items() if r in rows for k, c in x.items()) for p, rows in (("SWD", ("swd", "swd_s2")), ("JTAG", ("jtag",)))}       # highest clock in a run of bits, kHz
mhz = lambda p: str((decimal.Decimal(TOP[p][0]) / 1000).quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP))
count = {"SWD": f"{n(S['transfers'])} transfers", "JTAG": f"{n(T['scans'])} scans"}
cell = {p: f"device for ARM's CMSIS-DAP and OpenOCD, both unchanged: " + (f"{count[p]} up to {mhz(p)} MHz, none wrong" if good[p] else f"{says[p]} ([more](docs/{f}#{slug(TITLE)}))") for p, f in (("SWD", "swd.md"), ("JTAG", "jtag_tap.md"))}


def table(names, what):
    out = [f"| Program of the chip | {what[0]} in a run of bits, kHz | Average with the pauses, kHz | Connections of OpenOCD right | {what[1]} by ARM's code alone | Commands answered right |", "|---|---|---|---|---|---|"]
    for r, t in names:
        for k, f in sorted(F["rows"].get(r, {}).items(), key=lambda x: int(x[0])):
            out.append(f"| {t} | {n(f['clock'][0])} | {n(f['clock'][1])} | {of(f['connects'])} | {n(f['list'][0])} | {f['list'][3]:,} of {f['list'][2]:,} |")
    return "\n".join(out)


PARTNER = (f"The debugger was not ours. ARM's CMSIS-DAP firmware 2.1.2 ran unchanged on an STM32G474 and made every edge on the wires; OpenOCD, also unchanged, ran on the PC. "
           f"The rows, their amounts and the rules had a time stamp before the run ({link('../')}).")
ended = lambda p: "" if good[p] else f" **The test failed** by the rules fixed before the run: {WHY}."
CTL = {r: V.get(r) == "PASS" for r in V if r.startswith("ctl_")}
SWDC, TAPC = [r for r in CTL if r.startswith("ctl_swd")], [r for r in CTL if r.startswith("ctl_tap")]
SWD_NEW = f"""
### {TITLE}

The submitted RTL in an FPGA (bit `c16c4d8b`, 50 MHz) ran `swd_target_gen.pe`. {PARTNER}{ended('SWD')}

{table((("swd", "as in the repository"), ("swd_s2", "copy with SWCLK on `uio[2]`")), ("SWCLK", "Transfers"))}

- A connection is a new start of OpenOCD. It reads the DPIDR, the IDR and BASE of the MEM-AP, writes 64 random bytes and reads them back. The FPGA board reads the same bytes from the inside.
- The transfers of ARM's code alone are random: single reads and writes, reads that it compares by itself, blocks, all registers of both ports.
- In this FPGA build the first wire, SWCLK, is also the input `ui[7]`. So the unchanged program read a reply delay of 16 steps from `ui[7:3]` at each start bit, and ran below the speed measured above. The copy has the delay 0.
- {sum(CTL[r] for r in SWDC)} of {len(SWDC)} planted mistakes were noticed: an acknowledge that does not exist, a wrong parity bit, data one clock late, and a write that is lost. OpenOCD does not compare what it writes, so only ARM's compare reads noticed the lost write.
- What this did not show: other probes and programs, a processor behind the port (there is only a memory), and WAIT, which the program never answers.
"""
LATE = [x for x in F["failed_before"] if x["row"] == "jtag"]
LATE = f"- In a development run before the registration JTAG failed at {LATE[0]['clock'] / 1000:.2f} MHz: on this bench a 1 from the chip rises too slowly for that clock ([the count, bit by bit](../evidence/{NAME}/README.md#what-ran-on-the-board-before)). So we claim nothing above {mhz('JTAG')} MHz.\n" if LATE else ""
TAP_NEW = f"""## {TITLE}

The submitted RTL in an FPGA (bit `c16c4d8b`, 50 MHz) ran `jtag_tap.pe` with the pin numbers of TMS and TDO exchanged, because the chip can drive only two wires of this bench. {PARTNER}{ended('JTAG')}

{table((("jtag", "TMS and TDO exchanged"),), ("TCK", "Scans"))}

- A connection is a new start of OpenOCD. It finds one device in the chain, checks IDCODE and the capture value of the instruction register, sends 60 random bits through BYPASS, and exchanges two values with USER.
- The scans of ARM's code alone are random: all three registers, random lengths, pauses inside a scan, unknown instruction codes, resets.
- USER both ways: {of(T['user'])} exchanges right. A value scanned in came out at the chip's pins, and the value on its input pins came back in the next scan. Bit 4 is not compared, because that input is TCK here.
- {sum(CTL[r] for r in TAPC)} of {len(TAPC)} planted mistakes were noticed by OpenOCD: a wrong bit in the IDCODE, and a wrong capture value.
- CMSIS-DAP has a command of its own for the IDCODE. It sends the instruction code of ARM's debug ports, `1110`, which is BYPASS here; so the IDCODE was read by a plain scan.
{LATE}
"""
BOARD = (f"| [A debugger that is not ours](../../evidence/{NAME}/README.md) | ARM's CMSIS-DAP probe code on the STM32G474 and OpenOCD on the PC, both unchanged; the chip is the device that they debug | "
         f"SWD: {says['SWD']}. JTAG: {says['JTAG']}. {of(F['controls'])} planted mistakes noticed |\n")
RUNS = (f"| The chip as the target of a debugger, over SWD and JTAG, bit md5 `c16c4d8b`, {DATE} | an FPGA emulation, not a chip, of the v4 RTL (`src/` `8c316b21`) | "
        f"`firmware/swd_target_gen.pe` as it is and a copy with SWCLK on another pin, and `firmware/jtag_tap.pe` with two pin numbers exchanged. The debugger is ARM's CMSIS-DAP 2.1.2 on an STM32G474 with OpenOCD on a PC, both unchanged. Rows, amounts, rules and files time-stamped before the run | "
        f"`{re.search(r'^DAP_JUDGE .*$', JUDGE, re.M)[0]}`{'' if OK else ': ' + WHY}. SWD: {says['SWD']}. JTAG: {says['JTAG']}. {of(F['controls'])} controls noticed ({link('../', 'evidence')}) |\n")
CLAIMS = f"# the chip as the target of a debugger, over SWD and JTAG\n(cd evidence/{NAME} && python3 tools/judge_dap.py tools/plan_main.tsv run | tail -n 1)      # {JUDGE.strip().splitlines()[-1]}\n"

# 2. every change, checked in memory before anything is written
files, fails = {}, []


def text(path):
    if path not in files:
        files[path] = rd(f"{repo}/{path}")
        if NAME in files[path] and path != "evidence/README.md":
            fails.append(f"{path}: names {NAME} already (was this tool run before?)")
    return files[path]


def lit(path, old, new, after=None):
    """old, found once in path (behind the text after, itself found once), is replaced by new"""
    t = text(path)
    if after and t.count(after) != 1:
        fails.append(f"{path}: {after!r} found {t.count(after)} times")
    elif t.count(old) != 1:
        fails.append(f"{path}: {old!r} found {t.count(old)} times")
    elif after and t.index(old) < t.index(after):
        fails.append(f"{path}: {old!r} stands before {after!r}")
    else:
        files[path] = t.replace(old, new)


def last_cell(path, start, new):
    """the row that begins with start gets new in front of its last cell; the rest of the cell stays"""
    rows = [l for l in text(path).split("\n") if l.startswith(start)]
    if len(rows) != 1 or not rows[0].endswith(" |"):
        fails.append(f"{path}: {len(rows)} rows begin with {start!r}")
        return
    head, _, cell_ = rows[0][:-2].rpartition(" | ")
    lit(path, rows[0], f"{head} | {new}; {cell_} |")


for p, start in (("SWD", "| [SWD](docs/swd.md) |"), ("JTAG", "| [JTAG](docs/jtag.md) |")):
    last_cell("README.md", start, cell[p])
MET = "(DPIDR read at 100, 240 and 480 kHz; Real-hardware tests below)."
lit("docs/swd.md", MET, f"{MET} With the submitted RTL ARM's probe code and OpenOCD, both unchanged, read and wrote it on {DATE} ([counts](#{slug(TITLE)})).")
lit("docs/swd.md", "- Not tested: an AP access and the MEM-AP model (OpenOCD stopped after `init`, no target defined), and the response delay N.", f"- Not tested in this run: an AP access and the MEM-AP model (OpenOCD stopped after `init`, no target defined), and the response delay N. The MEM-AP model was read and written on {DATE} ([counts](#{slug(TITLE)})).")
SWDEND = "Logs, the script and the image: [evidence/board_swd_mem_g474_cc9fbbae_20261119](../evidence/board_swd_mem_g474_cc9fbbae_20261119).\n"
lit("docs/swd.md", SWDEND, SWDEND + SWD_NEW)
lit("docs/jtag_tap.md", "## Limits\n", TAP_NEW + "## Limits\n")
lit("docs/jtag_tap.md", "- Not tested: a real JTAG adapter or tool (OpenOCD, SVF), a chain with other devices on a board, gate-level simulation, and the board.", "- Not tested: SVF, a chain with other devices on a board, and gate-level simulation.")
lit("docs/jtag.md", "Start it on hart 0 (CTRL `0x01` with value 1).", f"Start it on hart 0 (CTRL `0x01` with value 1).\n\nThe other side, the chip as a JTAG device, is in [jtag_tap.md](jtag_tap.md); OpenOCD scanned it over wires on {DATE} ([counts](jtag_tap.md#{slug(TITLE)})).")
JUDGED = "| [Judged by hardware that is not ours](#judged-by-hardware-that-is-not-ours) |"
lit("docs/board/README.md", JUDGED, BOARD + JUDGED)
lit("docs/writeup.md", "Ethernet, SWD and JTAG met real devices with earlier versions.", (f"As a device for SWD and JTAG it worked with OpenOCD and ARM's own probe code ({link('../')}). " if OK else f"As a device for SWD and JTAG it failed its registered test with OpenOCD and ARM's own probe code ({link('../')}). ")
    + "Ethernet, and SWD and JTAG as host, met real devices with earlier versions.")
NEXT = "| The board self test, the submitted RTL (v4), bit md5 `27f8cb46`, 2026-12-25 20:42 to 20:43 |"
lit("docs/verification.md", NEXT, RUNS + NEXT)
lit("docs/verification.md", "Not met yet: a PC sending to the Ethernet receiver, a JTAG adapter, a PS/2 device or host,", f"The submitted RTL (bit `c16c4d8b`) was the device of a debugger that is not ours, over SWD and JTAG, on {DATE} ({link('../', 'evidence')}). Not met yet: a PC sending to the Ethernet receiver, a PS/2 device or host,")
new = lambda p: f"; v4: device of ARM's probe code and OpenOCD: {says[p]} ({link('../')}) |"       # at the end of the cell: apply_f446dbg_docs.py looks for the beginning of it
lit("docs/brief.md", "; replay on v2, host and TAP target |", "; replay on v2, host and TAP target" + new("JTAG"))
lit("docs/brief.md", "no boundary-scan register; no real adapter yet |", "no boundary-scan register |")
lit("docs/brief.md", "`0x20036469` through its MEM-AP ([docs/swd.md](swd.md)) |", "`0x20036469` through its MEM-AP ([docs/swd.md](swd.md))" + new("SWD"))
lit("docs/brief.md", "on the board the probe read only the target's DPIDR;", "that probe read only the target's DPIDR;")
END = "```\n\nWhat they print is in the `recount/` folder of each run."
lit("docs/claims.md", END, CLAIMS + END)
lit("tools/protocol_table.py", '    "swd.md": [(', f'    "swd.md": [("v4: ARM\'s probe code and OpenOCD, both unchanged, read and write the chip: {says["SWD"].replace("**", "")}", "evidence/{NAME}/README.md"),\n               (', after="BOARD = {\n")
lit("tools/protocol_table.py", '    "net.md": [(', f'    "jtag_tap.md": [("v4: ARM\'s probe code and OpenOCD, both unchanged, scan the chip: {says["JTAG"].replace("**", "")}", "evidence/{NAME}/README.md")],\n    "net.md": [(', after="BOARD = {\n")
REG, HIST, KIT = f"evidence/{NAME}/registration/PREREG_dap.md", "tools/doclinks_historical.txt", "evidence/tdo_bits.py"        # the stamped text names a file of its kit; tools/doclinks.py takes that for a path of the repository
at = [i + 1 for i, line in enumerate(rd(f"{repo}/{REG}").split("\n")) if f"`{KIT}`" in line]
if at:
    files[HIST] = text(HIST).rstrip("\n") + "\n# the stamped registration of the run with ARM's debug probe names a file of its own kit, which is in the tools/ folder of that evidence\n" + "".join(f"{KIT}, -, {REG}:{i}\n" for i in at)
    count = re.search(r"- id: 'doclinks_historical'\n    value: (\d+)\n", text("docs/ledger.yaml"))
    if count:
        files["docs/ledger.yaml"] = text("docs/ledger.yaml")[:count.start(1)] + str(int(count[1]) + len(at)) + text("docs/ledger.yaml")[count.end(1):]
    else:
        fails.append("docs/ledger.yaml: no entry doclinks_historical")
q = lambda s: s.replace("'", "''")
JFILE = f"evidence/{NAME}/rerun/judge.txt"


def entry(id_, value, unit, what, regex, mentions, kind="sum_regex", more=""):
    """one entry of the ledger: a number, where it comes from, and the documents that say it"""
    m = "".join(f"      - file: '{f}'\n        regex: '{q(r)}'\n" for f, r in mentions)
    return (f"\n  - id: '{id_}'\n    value: {value}\n    unit: '{unit}'\n    what: '{q(what)}'\n    rtl: 'v4, src/ 8c316b21, FPGA'\n    source: ['{JFILE}']\n    derive:\n      kind: '{kind}'\n      file: '{JFILE}'\n"
            f"      regex: '{q(regex)}'\n      group: 1\n{more}    evidence_status: derived\n    mentions:\n{m}")


if OK:
    ledger = text("docs/ledger.yaml").rstrip("\n") + "\n"
    README, PAGE = "ARM's CMSIS-DAP and OpenOCD, both unchanged: ([\\d,]+) {} up to", "ARM's CMSIS-DAP probe code on the STM32G474 .*?{}: ([\\d,]+) {}"
    ledger += entry("dap_swd_transfers", S["transfers"], "transfers", "SWD transfers that ARM's probe code made with the chip as the device, registered run, without the controls",
                    r"^DAP swd\w* asked \d+ kHz: .*?code: (\d+) transfers in ", [("README.md", README.format("transfers")), ("docs/board/README.md", PAGE.format("SWD", "transfers"))])
    ledger += entry("dap_jtag_scans", T["scans"], "scans", "JTAG scans that ARM's probe code made with the chip as the device, registered run, without the controls",
                    r"^DAP jtag asked \d+ kHz: .*?code: (\d+) scans in ", [("README.md", README.format("scans")), ("docs/board/README.md", PAGE.format("JTAG", "scans"))])
    ledger += entry("dap_swd_connections", S["connections"][0], "connections", "starts of OpenOCD over SWD with the chip as the device, all right",
                    r"^DAP swd\w* asked \d+ kHz: OpenOCD (\d+) of \d+ connections right", [("docs/board/README.md", r"[\d,]+ transfers and ([\d,]+) connections")])
    ledger += entry("dap_jtag_connections", T["connections"][0], "connections", "starts of OpenOCD over JTAG with the chip as the device, all right",
                    r"^DAP jtag asked \d+ kHz: OpenOCD (\d+) of \d+ connections right", [("docs/board/README.md", r"[\d,]+ scans and ([\d,]+) connections")])
    for p, w in (("SWD", "transfers"), ("JTAG", "scans")):
        ledger += entry(f"dap_{p.lower()}_top_mhz", mhz(p), "MHz", f"highest clock of ARM's probe code over {p} in a run of bits, registered run", rf"^DAP {TOP[p][1]} asked {TOP[p][2]} kHz: .*?; clock (\d+) kHz",
                        [("README.md", rf"both unchanged: [\d,]+ {w} up to ([\d.]+) MHz")], "regex_in_file", "      divide: 1000\n    round: 2\n")
    if ledger.count("\nentries:\n") != 1:
        fails.append("docs/ledger.yaml: the line entries: is not there once")
    ledger = ledger.replace("\nentries:\n", f"""
  - id: 'f_jtag_tap_no_outside_tool'
    regex: 'Not tested: a real JTAG adapter or tool'
    reason: 'OpenOCD and the probe code of ARM scanned the chip over wires on {DATE} (evidence/{NAME})'
    sample: '- Not tested: a real JTAG adapter or tool (OpenOCD, SVF), a chain with other devices on a board'

entries:
""")
    files["docs/ledger.yaml"] = ledger
if text("evidence/README.md").count(f"| `{NAME}` |") != 1:
    fails.append(f"evidence/README.md: not one row for {NAME} (run build_evidence_dap.py first)")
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
r = subprocess.run([sys.executable, "-B", "tools/protocol_table.py", "write"], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
print("tools/protocol_table.py write:", r.stdout.strip().split("\n")[-1])
for p in ("SWD", "JTAG"):
    print(f"README {p}: {cell[p]}")
print("still to do by hand: tools/readme_numbers.py inventory and tools/evidence_check.py manifest, when all runs of the day are in")
print(f"DAP_DOCS_DONE {len(changed)} files: {' '.join(changed)}; verdict {F['verdict']}")
