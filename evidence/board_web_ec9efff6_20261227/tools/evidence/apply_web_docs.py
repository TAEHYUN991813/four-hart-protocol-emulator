#!/usr/bin/env python3
# 두 번의 등록 실행(실패한 것과 스크립트를 고쳐 다시 등록한 것)의 facts.json 에서 수를 읽어 README.md, docs/writeup.md, docs/board/README.md, docs/slip_ppp.md 의 정해진 자리에 짧은 문장을 넣는 도구(찾는 구절이 정확히 한 번이 아니면 아무것도 쓰지 않음)
"""usage: python3 -B apply_web_docs.py <repository> <folder with web_page_en.png and .drawio of fig_web.py>
Run after both evidence folders are made: board_web_ec9efff6_<day> (failed) and board_web2_ec9efff6_<day>. Every number comes from their facts.json.
The texts follow the verdict of the second folder. The picture goes in only if that verdict is PASS.
Exit 2: a folder or the picture is missing. Exit 3: an anchor is not there exactly once, or a document names the evidence already. Then nothing is written."""
import json
import os
import re
import shutil
import sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
repo, fig = map(os.path.abspath, sys.argv[1:])


def rd(p):
    with open(repo + "/" + p, encoding="utf8") as f:
        return f.read()


def newest(kind):
    d = sorted(x for x in os.listdir(repo + "/evidence") if re.fullmatch(kind + r"_ec9efff6_\d{8}", x) and os.path.exists("%s/evidence/%s/facts.json" % (repo, x)))
    return d[-1] if d else None


ONE, TWO = newest("board_web"), newest("board_web2")
if not (ONE and TWO) or not all(os.path.exists(fig + "/web_page_en." + x) for x in ("png", "drawio")):
    print("STOP: missing: evidence %s, %s, or the picture - nothing was written" % (ONE, TWO))
    sys.exit(2)
A, B = (json.loads(rd("evidence/%s/facts.json" % x)) for x in (ONE, TWO))
if A["verdict"] != "FAIL":
    sys.exit("STOP: the texts say that %s failed, its verdict is %s" % (ONE, A["verdict"]))
OK, n = B["verdict"] == "PASS", "{:,}".format
right = lambda f: sum(r["verdict"] == "PASS" for r in f["rows"])
total = len(A["rows"])
rec = lambda up, name, text="record": "[%s](%sevidence/%s/README.md)" % (text, up, name)
CAUSE = "our script on the PC ended before it had recorded the answer to the last packet"
COUNT = "%s page requests of curl and %s pings" % (n(B["pages"]), n(B["pings"]))
WHY = "; ".join(B["missed"])
SECTION = "A web page for Chrome"
ANCHOR = "#a-web-page-for-chrome"
LIMIT = "It is not a full TCP: the chip never sends again by itself, and it closes after one answer. It is no test of Ethernet"

if OK:
    README = f"""- **A web page over a serial line, after a failed run.** The chip answered {n(B["pages"])} page requests of curl, and Chrome showed its page; the run before had failed, because {CAUSE} ([both](docs/board/README.md{ANCHOR})). {LIMIT}.
"""
    WRITEUP = f"""- **A web page over a serial line, after a failed run.** A program of {n(B["words"])} words serves a small page to Linux, with ping, curl and Chrome, all unchanged. One registered run failed, with {right(A)} of {total} rows right: {CAUSE}. The chip had counted this packet as right ({rec("../", ONE)}). With the script corrected and a new registration, all {len(B["rows"])} rows passed: {COUNT}, none answered wrong ({rec("../", TWO)}). {LIMIT}.
"""
    RESULT = f"PASS: {COUNT}, none answered wrong; Chrome showed the page. An earlier registered run failed because of our script"
    SLIP = f"with {COUNT}, none answered wrong ({rec('../', TWO)}). The registered run before it had failed, because {CAUSE} ({rec('../', ONE)})"
else:
    README = f"""- **A web page over a serial line.** Both registered runs with Linux, curl and Chrome failed: {right(A)} of {total} rows were right in one, {right(B)} of {len(B["rows"])} in the other ([what went wrong](docs/board/README.md{ANCHOR})). {LIMIT}.
"""
    WRITEUP = f"""- **A web page over a serial line.** A program of {n(B["words"])} words serves a small page to Linux, with ping, curl and Chrome, all unchanged. Both registered runs failed. In one, {right(A)} of {total} rows were right: {CAUSE}. The chip had counted this packet as right ({rec("../", ONE)}). With the script corrected and a new registration, {right(B)} of {len(B["rows"])} rows were right ({WHY}; {rec("../", TWO)}). {LIMIT}.
"""
    RESULT = f"FAIL, twice: {right(A)} of {total} rows right, then {right(B)} of {len(B['rows'])}"
    SLIP = f"but both registered runs failed: {right(A)} of {total} rows were right ({rec('../', ONE)}), then {right(B)} of {len(B['rows'])} ({rec('../', TWO)})"

ALT = "Chrome's window with the page from the chip: visit number and the level of a pin, with two links that set it. Below, five boxes from the browser to the chip: Chrome and Linux, not ours; a small script that frames packets, ours; a USB converter, not ours; this chip, the web server, ours."
rows = [r for r in B["rows"] if not r["name"].startswith("ctl_")]
table = "\n".join("| %s | %s | %s | %s | %s |" % (n(int(r["rate"])), "%s page requests" % n(r["pages"]) if r["pages"] else "%s pings" % n(r["pings"]) if r["pings"] else "Chrome", r["what"], n(r["turned"]), "PASS" if r["verdict"] == "PASS" else "**FAIL**") for r in rows)
last = "All %d rows passed" % len(B["rows"]) if OK else "It failed too: %d of %d rows were right (%s)" % (right(B), len(B["rows"]), WHY)
BOARD = f"""## {SECTION}

{"![%s](web_page.png)" % ALT + chr(10) + chr(10) if OK else ""}A program of {n(B["words"])} words in one core speaks UART, SLIP, IPv4, ping, and as much TCP and HTTP as one page needs. The partner was Linux with ping, curl and Chrome, all unchanged. A small script of ours stood between Linux and the USB serial converter of the FPGA board. It adds and removes the SLIP frame, writes down every packet, and in two rows it turns single bits.

**The run that failed.** It was registered, and {right(A)} of {total} rows were right. In the row with turned bits the record holds no answer to one packet, the last one. Linux had sent this packet three times, because our script had turned a bit in the two copies before. The third copy came 0.6 seconds after the last curl had ended; our script sent it and ended before an answer could come. The chip counted the packet as right. With the same bytes the simulated chip answered, and the answer was missing from the record in 2 of 2 trials; with a corrected script it was there in 2 of 2. That the chip on the board answered is likely, not proved ({rec("../../", ONE)}).

**The second registration.** The script was corrected and the plan got new seeds. The chip's program, the judge, the rules and the amounts stayed the same. {last} ({rec("../../", TWO)}):

| Bit rate | Amount | What | Packets with a turned bit | Result |
|---|---|---|---|---|
{table}

Every packet from the chip was compared with the expected one, byte for byte. {B["controls"][0]} of {B["controls"][1]} planted mistakes were noticed.

**What this does not show.** {LIMIT}. The chip keeps no table of connections, and when many requests come at once it drops some, which Linux sends again. The pin that the page sets does not leave the FPGA in this build.

"""
ROW = f"| [{SECTION}]({ANCHOR}) | the network stack of Linux, ping, curl and Chrome on the PC, all unchanged, over the FPGA board's USB serial converter | {RESULT} |\n"
SLIPS = f"""## A web server on SLIP

Another program, [`web.pe`](../evidence/{TWO}/tools/chip/web.pe), puts IPv4, ping, TCP and HTTP on top of SLIP and serves one page. It is not made from `slip_ppp.pe`. It ran on the board, with the submitted RTL in an FPGA, {SLIP}.

"""
VIVADO = "## The submitted version, seen in Vivado\n"
changes = [("README.md", "- **More:** [failures, also of earlier versions]", README + "- **More:** [failures, also of earlier versions]"),
           ("docs/writeup.md", "- **The 12 new protocols are slow.**", WRITEUP + "- **The 12 new protocols are slow.**"),
           ("docs/board/README.md", "| [The submitted version, seen in Vivado](#", ROW + "| [The submitted version, seen in Vivado](#"),
           ("docs/board/README.md", "\n" + VIVADO, "\n" + BOARD + VIVADO),
           ("docs/slip_ppp.md", "\n## Limits\n", "\n" + SLIPS + "## Limits\n")]
files, fails = {}, []
for path, old, new in changes:
    if path not in files:
        files[path] = rd(path)
        if "board_web" in files[path] or ANCHOR in files[path]:
            fails.append("%s tells of the web page already" % path)
    if files[path].count(old) != 1:
        fails.append("%s: %r found %d times" % (path, old, files[path].count(old)))
    files[path] = files[path].replace(old, new)
if fails:
    print("STOP: nothing was written")
    for x in fails:
        print("  ANCHOR", x)
    sys.exit(3)
for path, t in files.items():
    with open(repo + "/" + path, "w", encoding="utf8") as f:
        f.write(t)
if OK:
    shutil.copy(fig + "/web_page_en.png", repo + "/docs/board/web_page.png")
    os.makedirs(repo + "/docs/board/src", exist_ok=True)
    shutil.copy(fig + "/web_page_en.drawio", repo + "/docs/board/src/web_page.drawio")
print("WEB_DOCS_DONE %d files: %s; %s FAIL, %s %s" % (len(files), " ".join(files), ONE, TWO, B["verdict"]))
