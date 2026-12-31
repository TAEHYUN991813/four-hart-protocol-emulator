#!/usr/bin/env python3
# 어셈블러가 말없이 버리는 명령 끝의 오타(shout.lbs 처럼)를 .pe 파일에서 찾아 줄 번호와 맞는 끝을 알리는 검사
"""Find endings of instructions that do not exist in .pe files.

  python3 tools/check_suffixes.py               every .pe file of the repository
  python3 tools/check_suffixes.py my.pe ...     these files
  python3 tools/check_suffixes.py --selftest    the table below against tools/peasm.py

tools/peasm.py takes `shout.lbs r0, 0` without a message and drops the ending: the word is that of `shout r0, 0`,
which sends the highest bit first and not the lowest. This check names the line and the endings that the instruction has.
The self test puts every ending behind every instruction: the word of peasm.py must change exactly where the table
says that the instruction has this ending.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import peasm                                                   # noqa: E402

# The endings of each instruction; f.nb: .nb only together with .f. An instruction that is not here takes none.
ENDS = {
    "twait": "t f f.nb", "low": "h", "high": "h", "rel": "h", "wrp": "h", "woe": "h", "shout": "lsb od h", "shin": "lsb",
    "crc": "lsb", "waitp": "to frz", "waitp2": "to frz", "waite": "to frz", "waitm": "ne to frz", "rxb": "nb", "txb": "nb",
    "rxp": "nb", "txp": "nb", "pbread": "nb", "pbwrite": "nb", "dlyr": "cal", "pelsel": "oe",
}
# One example of the operands of every instruction, for the self test
OPERANDS = {
    "nop halt twait capon capoff rxarm rxwait ret": "", "tgeth tgetl txframe rxbytes shl shr rlc rrc par jtab waite": "r1",
    "rdp wrp woe gpo gpi crcgh crcgl rxb txb rxp txp": "r1", "ldi addi cmpi crc": "r1, 5",
    "mov add sub and or xor cmp test adc sbc cpc tsetr crcset crcpoly tfn tfk tfm waitm": "r1, r2",
    "jmp jz jnz jc jnc call ljmp lcall": "0", "djnz": "r1, 0", "ldx stx": "r1, 1:[r2]", "ld st": "r1, 5", "pbread dlyr": "r1, 2",
    "pbwrite dlyw": "2, r1", "pelper": "r1, int", "low high rel evs evc tset tpre": "5", "shout shin": "r1, 2",
    "waitp pelsel": "2, 1", "waitp2": "2, 1, 3, 1", "plaunch": "2, 1, 5", "plaunchr": "2, 1, r3",
}


def bad_ending(head):
    """The message about the ending of one instruction (`shout.lbs`), or None."""
    name, *given = head.lower().split(".")
    ends = ENDS.get(peasm.ALIAS.get(name, name), "").split()
    names = ["." + e for e in ends]
    every = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else (names or ["no ending"])[0]
    for e in given:
        if not any(e in x.split(".") for x in ends):
            near = [x for x in ends if sorted(x) == sorted(e)]
            return f"{name} has no ending .{e}" + (f", did you mean .{near[0]}?" if near else "") + f" ({name} takes {every})"
    if name == "twait" and given and ".".join(sorted(set(given))) not in ends:
        return f"twait takes one of {every}, not .{'.'.join(given)}"
    return None


def check(text):
    """[(line number, message)] of one program, its lines read as tools/peasm.py reads them."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";")[0].strip()
        if re.match(r"\.(equ|org)\s", line):
            continue
        m = re.match(r"\w+:\s*(.*)", line)
        head = (m.group(1) if m else line).partition(" ")[0]
        why = bad_ending(head) if head else None
        if why:
            out.append((n, why))
    return out


def word(head, operands):
    try:
        return peasm.encode(f"{head} {operands}".strip(), {})
    except peasm.AsmError:
        return None


def selftest():
    endings = sorted({e for v in ENDS.values() for x in v.split() for e in x.split(".")})
    tried = wrong = 0
    for names, operands in OPERANDS.items():
        for name in names.split():
            plain = word(name, operands)
            assert plain is not None, name
            for e in endings + ["lbs", "x", ""] + ["f.nb"] * (name == "twait"):
                head, tried = f"{name}.{e}", tried + 1
                # these two forms take other operands than the plain instruction
                w = word(head, {"twait.t": "5", "dlyr.cal": "r1"}.get(head, operands))
                known = w is not None and w != plain
                if known != (bad_ending(head) is None):
                    wrong += 1
                    print(f"DIFFERENT {head}: peasm.py {'knows' if known else 'drops or refuses'} it, the table does not agree")
    print(f"SUFFIX_SELFTEST {'FAIL' if wrong else 'PASS'} ({tried} endings tried, {wrong} different)")
    return wrong


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return 1 if selftest() else 0
    files = a.files or [os.path.join(ROOT, f) for f in subprocess.check_output(["git", "-C", ROOT, "ls-files", "*.pe"], text=True).split("\n") if f]
    bad = 0
    for f in files:
        with open(f, encoding="utf8") as fh:
            for n, why in check(fh.read()):
                bad += 1
                print(f"{os.path.relpath(f, ROOT) if not a.files else f}:{n}: {why}")
    print(f"SUFFIXES {'FAIL' if bad else 'PASS'} ({len(files)} files, {bad} endings that do not exist)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
