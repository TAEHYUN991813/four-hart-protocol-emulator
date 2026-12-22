# 펌웨어와 시험 안 어셈블리에서 SU sel 24(EDGE, page 1)와 sel 27(SPMH, page 3) 쓰기를 찾아 값과 page 를 추적하는 감사 스크립트
import re, sys, glob, os
ROOT = sys.argv[1]
SELS = tuple(int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else "24,27").split(","))
NAMES = {n: i for i, n in enumerate(("ctrl", "pins", "pin2", "clkc", "divi", "divk", "divm",
        "divh", "w00", "w01", "w10", "w11", "lvl", "len", "stuf", "smp", "txd", "txo", "rxw", "rxd",
        "stat", "flag", "sync", "cmd"))}
files = sorted(glob.glob(f"{ROOT}/firmware/*.pe")) + sorted(
    f for d in ("tools", "test", "host", "fpga", "cosim", "verif_sv") for f in glob.glob(f"{ROOT}/{d}/**/*", recursive=True)
    if os.path.isfile(f) and f.endswith((".py", ".pe", ".tcl", ".c", ".h", ".sv", ".v", ".txt", ".json")))
ins = re.compile(r"^\s*(?:[A-Za-z_]\w*:)?\s*(ldi|(?:suw|pbwrite)(?:\.nb)?|mov|addi|ori|andi|ld)\s+([^;]*)", re.I)
def num(t, equ):
    t = t.strip()
    if t.lower() in equ: return equ[t.lower()]
    try: return int(t, 0)
    except ValueError: return None
rows = []
for f in files:
    try: lines = open(f, encoding="utf8", errors="replace").read().split("\n")
    except Exception: continue
    if not any(("suw" in l.lower() or "pbwrite" in l.lower()) for l in lines): continue
    equ, regs, page, seen = {}, {}, None, 0
    for n, l in enumerate(lines, 1):
        m = re.match(r"^\s*\.equ\s+(\w+)\s*,\s*([^;]+)", l, re.I)
        if m:
            v = num(m.group(2), equ)
            if v is not None: equ[m.group(1).lower()] = v
            continue
        m = ins.match(l.replace('"', ' ').replace("\\n", " "))
        if not m: continue
        op, args = m.group(1).lower(), [a.strip() for a in m.group(2).split(",")]
        if op == "ldi" and len(args) == 2:
            regs[args[0].lower()] = num(args[1], equ) if num(args[1], equ) is not None else args[1]
        elif op in ("mov", "addi", "ori", "andi", "ld") and args:
            regs[args[0].lower()] = f"runtime({op} {','.join(args[1:])})"
        elif op.startswith(("suw", "pbwrite")) and len(args) == 2:
            s = args[0].lower()
            sel = NAMES.get(s, num(s, equ))
            val = regs.get(args[1].lower(), "unknown")
            if sel == 13 and isinstance(val, int):
                page = (val >> 7 & 1) | ((val >> 3 & 1) << 1)
            elif sel == 13:
                page = f"?({val})"
            if sel in SELS or sel is None:
                rows.append((os.path.relpath(f, ROOT), n, args[0], sel, page, val, l.strip()[:90]))
for r in rows: print("\t".join(str(x) for x in r))
