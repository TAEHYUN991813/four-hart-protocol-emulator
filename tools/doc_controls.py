#!/usr/bin/env python3
# 일부러 틀리게 고친 README·문서 사본에서 문서 검사기(doclinks, ledger_check, readme_numbers)가 실패하는지 보는 대조군 도구
"""Controls for the document checkers: planted errors in a copy of the real documents.

    doc_controls.py            run every control, exit 1 if one is not caught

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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Firmware files of the tree (the ledger's fw_files recipe), so that registering a protocol
# (tools/register_protocol.py) needs no edit here.
N_FW = len(glob.glob(os.path.join(ROOT, "firmware", "*.pe")) + glob.glob(os.path.join(ROOT, "firmware", "gen", "*.pe")))

# (name, file, text in the file, planted text, checker)
CONTROLS = [
    ("README: RTL test count", "README.md", "<!-- num:sub_reg_tests -->1178<!-- /num --> tests, none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "<!-- num:sub_reg_tests -->1179<!-- /num --> tests, none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "ledger"),
    ("README: run count", "README.md", "| RTL tests | <!-- num:sub_reg_runs -->187<!-- /num --> runs,", "| RTL tests | <!-- num:sub_reg_runs -->188<!-- /num --> runs,", "ledger"),
    ("README: planted bugs", "README.md", "all <!-- num:sub_formal_mutants -->83<!-- /num --> bugs planted in them caught.", "all <!-- num:sub_formal_mutants -->82<!-- /num --> bugs planted in them caught.", "numbers"),
    ("README: soak minutes", "README.md", "failed after <!-- num:sub_soak_fail_min -->31<!-- /num --> minutes", "failed after <!-- num:sub_soak_fail_min -->32<!-- /num --> minutes", "numbers"),
    ("README: repeat share", "README.md", "fail in <!-- num:sub_rep_diff_pct -->60<!-- /num --> % of runs", "fail in <!-- num:sub_rep_diff_pct -->50<!-- /num --> % of runs", "numbers"),
    ("README: CAN steps", "README.md", "(<!-- num:sub_caninj_steps -->28<!-- /num --> steps)", "(<!-- num:sub_caninj_steps -->27<!-- /num --> steps)", "numbers"),
    ("README: firmware files", "README.md", f"| Firmware | {N_FW} files,", f"| Firmware | {N_FW + 8} files,", "ledger"),
    ("README: hart clock", "README.md", "one instruction per hart every 40 ns", "one instruction per hart every 20 ns", "ledger"),
    ("README: main test count", "README.md", "# the chip's main test, 19 tests", "# the chip's main test, 18 tests", "ledger"),
    ("README: SPI demo clock", "README.md", "the shift unit as SPI master at 12.5 MHz against", "the shift unit as SPI master at 25 MHz against", "ledger"),
    ("README: broken link", "README.md", "(docs/overview.md#12-limits-and-known-issues)", "(docs/overview.md#12-limits)", "doclinks"),
    ("README: missing file", "README.md", "(evidence/regression_src_a5e5cff8)", "(evidence/regression_src_a5e5cff)", "doclinks"),
    ("overview: hart isolation bugs", "docs/overview.md", "with 13, 36, 13 and 9 planted bugs caught", "with 14, 36, 13 and 9 planted bugs caught", "ledger"),
    ("overview: core isolation depth", "docs/overview.md", "Bounded only: core isolation (43 clocks from reset)", "Bounded only: core isolation (64 clocks from reset)", "ledger"),
    ("formal README: bugs with a reset trace", "formal/README.md", "In all, 153 of the 169 caught", "In all, 152 of the 169 caught", "ledger"),
    ("verification: line coverage", "docs/verification.md", "line 834 of 1,118 points (74.6 %)", "line 834 of 1,118 points (76.4 %)", "ledger"),
    ("overview: shift unit board run", "docs/overview.md", "<br>The RTL of `333edc3a`, with the shift unit, has run on the board in the SPI roles (bit", "<br>Bits of int8_su, with the shift unit, are built and not yet run on the board. The RTL of `333edc3a`, with the shift unit, has run on the board in the SPI roles (bit", "ledger"),
    ("mutation: third campaign score", "docs/mutation.md", "| **adjusted score** = killed / (scored - invalid - equivalent) | **78.8 %** |", "| **adjusted score** = killed / (scored - invalid - equivalent) | **79.8 %** |", "ledger"),
    ("docs index: missing page", "docs/README.md", "[pblock.md](pblock.md)", "[pblock.md](su2.md)", "doclinks"),
    ("README marker: skip count", "README.md", "none fail, <!-- num:sub_reg_skip -->38<!-- /num --> skipped |", "none fail, <!-- num:sub_reg_skip -->39<!-- /num --> skipped |", "numbers"),
    ("submission marker: mutation score", "docs/submission.md", "<!-- num:mut6su_adjusted_pct -->93.9<!-- /num -->", "<!-- num:mut6su_adjusted_pct -->93.8<!-- /num -->", "numbers"),
    ("raw file behind a marker: 10BASE-T frames", "evidence/board_retest_submitted_0eeefc8d_20261123/eth/tcpdump_run2.out", "20 packets captured", "19 packets captured", "numbers"),
    ("first-screen inventory: unmarked number", "docs/overview.md", "UART 3.125 Mbaud full duplex", "UART 3.126 Mbaud full duplex", "numbers"),
    # tools/doclinks_historical.txt: a path of an earlier revision that the list does not name is
    # a broken link, and the list cannot name a path the tree has or one its commit does not have
    ("historical list: a removed path left out", "tools/doclinks_historical.txt", "firmware/usb_fs.pe, 047a2da8, evidence/README.md:96\n", "", "doclinks"),
    ("historical list: a path the tree has", "tools/doclinks_historical.txt", "# path, last commit that has it, file:line that names it\n", "# path, last commit that has it, file:line that names it\nfirmware/usb_fs_pb.pe, 047a2da8, docs/usb_fs.md:1\n", "doclinks"),
    ("historical list: a commit without the path", "tools/doclinks_historical.txt", "src/pe_usb_fs.v, 047a2da8,", "src/pe_usb_fs.v, 9ff59e6b,", "doclinks"),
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
    subprocess.run(["git", "add", "-A"], cwd=dst, check=True)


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


def main():
    tmp = tempfile.mkdtemp(prefix="doc_controls_")
    try:
        clean = os.path.join(tmp, "clean")
        tree_copy(clean)
        ok = True
        for checker in ("ledger", "doclinks", "numbers"):
            passed, last = run(checker, clean)
            print(f"clean copy, {checker}: {'PASS' if passed else 'FAIL'} ({last})")
            ok &= passed
        if not ok:
            print("DOC_CONTROLS FAIL (the clean copy does not pass)")
            return 1
        missed = 0
        for name, rel, old, new, checker in CONTROLS:
            path = os.path.join(clean, rel)
            text = open(path, encoding="utf8").read()
            planted = plant(text, old, new)
            if planted is None:
                print(f"NOT APPLIED  {name}: '{old}' does not occur exactly once in {rel}")
                missed += 1
                continue
            open(path, "w", encoding="utf8").write(planted)
            passed, last = run(checker, clean)
            open(path, "w", encoding="utf8").write(text)
            print(f"{'caught' if not passed else 'MISSED'}  {name} ({checker}: {last})")
            missed += passed
        print(f"DOC_CONTROLS {'PASS' if missed == 0 else 'FAIL'} ({len(CONTROLS) - missed} of {len(CONTROLS)} planted errors caught)")
        return 1 if missed else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
