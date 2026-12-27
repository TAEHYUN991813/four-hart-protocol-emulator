#!/usr/bin/env python3
# 일부러 틀리게 고친 README·문서 사본에서 문서 검사기(doclinks, ledger_check, readme_numbers)가 실패하는지 보는 대조군 도구
"""Controls for the document checkers: planted errors in a copy of the real documents.

    doc_controls.py            run every control, exit 1 if one is not caught
    doc_controls.py --jobs N   the same with N copies of the tree side by side

The two controls in NEED_HISTORY plant errors that tools/doclinks.py can only see with the
development history (doclinks.history_complete). Before any control runs, that function is
called on this repository: without the history (a single-commit clone, as the public
repository is) the two are not run and are named as such; with it they run like the others,
and a miss is a FAIL.

Each control copies the tree (the files git tracks or would track), changes one thing in one
document (a number, a link, an anchor) and runs the checker named for it on the copy with
--root. The control passes when that checker reports FAIL on the copy; the clean copy must
pass both checkers first. Python 3 standard library only.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import doclinks  # noqa: E402  (history_complete, the same test doclinks.historical uses)

NEED_HISTORY = ("historical list: a commit without the path", "historical list: a commit the repository does not have")

# Firmware files of the tree (the ledger's fw_files recipe), so that registering a protocol
# (tools/register_protocol.py) needs no edit here.
def _fw_files():
    """The count of the ledger entry fw_files: its globs less its exclude list (the planted-bug copies)."""
    import ledger_check  # its own parser: the tools run without PyYAML
    ent = next(e for e in ledger_check.load_ledger(os.path.join(ROOT, "docs", "ledger.yaml"))["entries"] if e["id"] == "fw_files")
    d = ent["derive"]
    names = {os.path.relpath(f, ROOT) for g in d["glob"] for f in glob.glob(os.path.join(ROOT, g))}
    return len(names - set(d.get("exclude", [])))


N_FW = _fw_files()

# (name, file, text in the file, planted text, checker)
CONTROLS = [
    ("README: RTL test count", "docs/submission_details.md", "<!-- num:sub_reg_tests -->1473<!-- /num --> tests, none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "<!-- num:sub_reg_tests -->1474<!-- /num --> tests, none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "ledger"),
    ("README: run count", "docs/submission_details.md", "| RTL tests | <!-- num:sub_reg_runs -->239<!-- /num --> runs,", "| RTL tests | <!-- num:sub_reg_runs -->240<!-- /num --> runs,", "ledger"),
    ("README: planted bugs", "docs/submission_details.md", "eight scripts, <!-- num:sub_formal_mutants -->77<!-- /num --> of", "eight scripts, <!-- num:sub_formal_mutants -->76<!-- /num --> of", "numbers"),
    ("tour: soak minutes", "docs/tour.md", "stopped after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes", "stopped after <!-- num:sub_soak_fail_min -->32<!-- /num --> minutes", "numbers"),
    ("README: repeat share", "docs/submission_details.md", "fail in <!-- num:sub_rep_diff_pct -->60<!-- /num --> % of runs", "fail in <!-- num:sub_rep_diff_pct -->50<!-- /num --> % of runs", "numbers"),
    ("README: CAN steps", "docs/submission_details.md", "(<!-- num:sub_caninj_steps -->28<!-- /num --> steps)", "(<!-- num:sub_caninj_steps -->27<!-- /num --> steps)", "numbers"),
    ("README: firmware files", "docs/submission_details.md", f"| Firmware | <!-- num:fw_files -->{N_FW}<!-- /num --> files,", f"| Firmware | <!-- num:fw_files -->{N_FW + 8}<!-- /num --> files,", "ledger"),
    ("README: hart clock", "docs/submission_details.md", "| Harts | 4, in 2 cores; one instruction per hart every 40 ns", "| Harts | 4, in 2 cores; one instruction per hart every 20 ns", "ledger"),
    ("README: main test count", "README.md", "# the chip's main test, 19 tests", "# the chip's main test, 18 tests", "ledger"),
    ("README: SPI demo clock", "docs/submission_details.md", "the shift unit as SPI master at 12.5 MHz against", "the shift unit as SPI master at 25 MHz against", "ledger"),
    ("README: broken link", "docs/revisions.md", "[section 12 of the overview](overview.md#12-limits-and-known-issues)", "[section 12 of the overview](overview.md#12-limits)", "doclinks"),
    ("README: missing file", "docs/submission_details.md", "[189 runs](../evidence/regression_src_8c316b21)", "[189 runs](../evidence/regression_src_8c316b2)", "doclinks"),
    ("overview: hart isolation bugs", "docs/revisions.md", "with 13, 36, 13 and 9 planted bugs caught", "with 14, 36, 13 and 9 planted bugs caught", "ledger"),
    ("overview: core isolation depth", "docs/revisions.md", "Bounded only: core isolation (43 clocks from reset)", "Bounded only: core isolation (64 clocks from reset)", "ledger"),
    ("formal README: bugs with a reset trace", "formal/README.md", "In all, 153 of the 169 caught", "In all, 152 of the 169 caught", "ledger"),
    ("verification: line coverage", "docs/verification.md", "line 909 of 1,004 points (90.5 %)", "line 909 of 1,004 points (92.3 %)", "ledger"),
    ("overview: shift unit board run", "docs/revisions.md", "<br>The RTL of `333edc3a`, with the shift unit, has run on the board in the SPI roles (bit", "<br>Bits of int8_su, with the shift unit, are built and not yet run on the board. The RTL of `333edc3a`, with the shift unit, has run on the board in the SPI roles (bit", "ledger"),
    ("mutation: third campaign score", "docs/mutation.md", "| **adjusted score** = killed / (scored - invalid - equivalent) | **78.8 %** |", "| **adjusted score** = killed / (scored - invalid - equivalent) | **79.8 %** |", "ledger"),
    ("docs index: missing page", "docs/README.md", "[pblock.md](pblock.md)", "[pblock.md](su2.md)", "doclinks"),
    # MD5SUMS at the root: a list that no longer matches the files fails `md5sum -c` for the reader
    ("MD5SUMS: one character of the GDS line", "MD5SUMS", "54fab8aa5a30fa917389cb63d05ba1e5  gds/", "54fab8aa5a30fa917389cb63d05ba1e6  gds/", "doclinks"),
    ("draft placeholder left in a document", "docs/faq.md", "# Questions a reviewer may ask\n", "# Questions a reviewer may ask\n" + "\u27e6TBD:planted\u27e7\n", "doclinks"),
    ("README marker: skip count", "docs/submission_details.md", "none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "none fail, <!-- num:sub_reg_skip -->39<!-- /num --> skipped |", "numbers"),
    ("submission marker: mutation score", "docs/submission_details.md", "<!-- num:mut5v4_adjusted_now_pct -->83.4<!-- /num -->", "<!-- num:mut5v4_adjusted_now_pct -->84.5<!-- /num -->", "numbers"),
    ("raw file behind a marker: 10BASE-T frames", "evidence/board_retest_submitted_0eeefc8d_20261123/eth/tcpdump_run2.out", "20 packets captured", "19 packets captured", "numbers"),
    ("first-screen inventory: unmarked number", "docs/overview.md", "UART 3.125 Mbaud full duplex", "UART 3.126 Mbaud full duplex", "numbers"),
    ("revisions marker: deep core isolation clocks", "docs/revisions.md", "no counterexample at <!-- num:int8_coreiso_deep_clocks -->46<!-- /num --> clocks", "no counterexample at <!-- num:int8_coreiso_deep_clocks -->47<!-- /num --> clocks", "numbers"),
    # tools/doclinks_historical.txt: a path of an earlier revision that the list does not name is
    # a broken link, and the list cannot name a path the tree has or one its commit does not have
    ("historical list: a removed path left out", "tools/doclinks_historical.txt", "firmware/usb_fs.pe, 047a2da8, evidence/README.md:96\n", "", "doclinks"),
    ("historical list: a path the tree has", "tools/doclinks_historical.txt", "# path, last commit that has it, file:line that names it\n", "# path, last commit that has it, file:line that names it\nfirmware/usb_fs_pb.pe, 047a2da8, docs/usb_fs.md:1\n", "doclinks"),
    ("historical list: a commit without the path", "tools/doclinks_historical.txt", "src/pe_usb_fs.v, 047a2da8,", "src/pe_usb_fs.v, 9ff59e6b,", "doclinks"),
    ("historical list: a commit the repository does not have", "tools/doclinks_historical.txt", "firmware/usb_fs.pe, 047a2da8, evidence/README.md:96\n", "firmware/usb_fs.pe, 0badc0de, evidence/README.md:96\n", "doclinks"),
]


def tree_copy(dst):
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT,
                         capture_output=True, check=True).stdout.decode().split("\0")
    for rel in filter(None, out):
        src = os.path.join(ROOT, rel)
        if not os.path.isfile(src):
            continue
        os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
        shutil.copy2(src, os.path.join(dst, rel))
    subprocess.run(["git", "init", "-q"], cwd=dst, check=True)
    subprocess.run(["git", "add", "-A", "-f"], cwd=dst, check=True)      # -f: tracked files that .gitignore names, such as recordings


MARK = re.compile(r"<!-- num:[\w.-]+ -->|<!-- /num -->")


def plant(text, old, new):
    """Replace the one occurrence of old; in a document with number markers of
    tools/readme_numbers.py, old may also be the text as the page shows it (markers left out)."""
    if text.count(old) == 1:
        return text.replace(old, new)
    if text.count(old) > 1:
        return None
    keep, pos = [], 0          # raw position of each character of the marker-free text
    for m in MARK.finditer(text):
        keep.extend(range(pos, m.start()))
        pos = m.end()
    keep.extend(range(pos, len(text)))
    plain = "".join(text[i] for i in keep)
    if plain.count(old) != 1:
        return None
    i = plain.index(old)
    a, b = keep[i], keep[i + len(old) - 1] + 1
    return text[:a] + new + text[b:]


def run(checker, root):
    if checker == "numbers":
        cmd = [sys.executable, os.path.join(ROOT, "tools", "readme_numbers.py"), "--root", root, "-q", "check"]
    elif checker == "ledger":
        cmd = [sys.executable, os.path.join(ROOT, "tools", "ledger_check.py"), "--root", root, "--git", ROOT, "-q", "check"]
    else:
        cmd = [sys.executable, os.path.join(ROOT, "tools", "doclinks.py"), "--root", root, "--git", ROOT, "-q"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    last = (p.stdout.strip().splitlines() or [""])[-1]
    return p.returncode == 0, last


def put(path, text):
    """Write a new file in place of the old one: the copies share their files by hard links."""
    os.remove(path)
    open(path, "w", encoding="utf8").write(text)


def control(item, copies):
    """Plant one error in a free copy, run its checker, put the document back: (line to print, missed)."""
    name, rel, old, new, checker = item
    root = copies.get()
    try:
        path = os.path.join(root, rel)
        text = open(path, encoding="utf8").read()
        planted = plant(text, old, new)
        if planted is None:
            return f"NOT APPLIED  {name}: '{old}' does not occur exactly once in {rel}", 1
        put(path, planted)
        passed, last = run(checker, root)
        put(path, text)
        return f"{'caught' if not passed else 'MISSED'}  {name} ({checker}: {last})", int(passed)
    finally:
        copies.put(root)


def main():
    jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 1
    tmp = tempfile.mkdtemp(prefix="doc_controls_")
    try:
        clean = os.path.join(tmp, "clean")
        tree_copy(clean)
        ok = True
        with ThreadPoolExecutor(jobs) as pool:
            checkers = ("ledger", "doclinks", "numbers")
            for checker, (passed, last) in zip(checkers, pool.map(lambda c: run(c, clean), checkers)):
                print(f"clean copy, {checker}: {'PASS' if passed else 'FAIL'} ({last})")
                ok &= passed
        if not ok:
            print("DOC_CONTROLS FAIL (the clean copy does not pass)")
            return 1
        copies = Queue()
        copies.put(clean)
        for k in range(1, jobs):
            copies.put(shutil.copytree(clean, os.path.join(tmp, f"copy{k}"), symlinks=True, copy_function=os.link))
        missed = 0
        history = doclinks.history_complete(ROOT)          # decided before any control runs
        not_run = [] if history else list(NEED_HISTORY)
        for name in not_run:
            print(f"NOT RUN  {name}: needs the development history (doclinks.history_complete is False here)")
        with ThreadPoolExecutor(jobs) as pool:
            for line, miss in pool.map(lambda c: control(c, copies), [c for c in CONTROLS if c[0] not in not_run]):
                print(line, flush=True)
                missed += miss
        n = len(CONTROLS) - len(not_run)
        tail = f"; {len(not_run)} need the development history, not run" if not_run else ""
        print(f"DOC_CONTROLS {'PASS' if missed == 0 else 'FAIL'} ({n - missed} of {n} planted errors caught{tail})")
        return 1 if missed else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
