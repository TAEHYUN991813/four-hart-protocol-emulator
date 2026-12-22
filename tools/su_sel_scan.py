# hart 프로그램(.pe 와 시험 안의 인라인 프로그램)이 쓰는 shift 장치 sel 값을 전수로 풀어 세는 검사 도구
"""List every sur/suw in the given files with its sel resolved like tools/peasm.py does
(a .equ of the file, else a register name of docs/pblock.md, else a number) and count those
at or above --min (default 24, the line settings of the hart).

Usage: python3 tools/su_sel_scan.py [--min N] FILE...
Prints 'SEL_SCAN lines=<sur/suw lines> files=<files with one> high=<lines with sel >= N>'
and one 'HIGH file:line sel text' per such line; exits 1 if a sel cannot be resolved.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import peasm  # noqa: E402

SU = re.compile(r"^\s*(?:\w+:\s*)?(sur|suw|pbread|pbwrite)(?:\.nb)?\s+([^;]+)", re.I)
EQU = re.compile(r"^\s*\.equ\s+(\w+)\s*,\s*([^;]+)", re.I)


def main(argv):
    lo = 24
    if argv[:1] == ["--min"]:
        lo, argv = int(argv[1], 0), argv[2:]
    lines = high = bad = 0
    files = set()
    for f in argv:
        text = Path(f).read_text(errors="replace").splitlines()
        syms = {}
        for t in text:
            m = EQU.match(t)
            if m:
                try:
                    syms[m.group(1)] = peasm.value(m.group(2).strip(), syms)
                except Exception:
                    pass
        for n, t in enumerate(text, 1):
            m = SU.match(t)
            if not m:
                continue
            ops = [o.strip() for o in m.group(2).split(",")]
            tok = ops[1] if m.group(1).lower() in ("sur", "pbread") else ops[0]
            try:
                sel = peasm.SU_REGS[tok.lower()] if tok not in syms and tok.lower() in peasm.SU_REGS \
                    else peasm.value(tok, syms)
            except Exception:
                print(f"UNRESOLVED {f}:{n} {t.strip()}")
                bad += 1
                continue
            lines += 1
            files.add(f)
            if sel >= lo:
                high += 1
                print(f"HIGH {f}:{n} sel={sel} {t.strip()}")
    print(f"SEL_SCAN lines={lines} files={len(files)} high={high} unresolved={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
