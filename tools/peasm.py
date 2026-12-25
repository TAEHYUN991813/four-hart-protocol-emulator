#!/usr/bin/env python3
# 프로토콜 에뮬레이터 코어의 어셈블리를 16비트 명령어로 변환하는 어셈블러
"""Usage: peasm.py input.pe [-o output.hex]

Labels end with ':'. '.equ NAME, value' defines a constant. A label named 'hart1'
is the start address of hart 1 (START1); in a program for core 1 (branch int5) a label
named 'hart3' is the start address of hart 3 (START3), and the summary line names it when
the program has one. Comments start with ';'. An operand may be a sum
such as FB+12. '.org N' continues at word N (the words skipped are 0, nop).

Program memory: 1024 words since branch int5, in two segments of 512 (PC[9]). The
near branches (jmp, jz .. jnc, call, djnz) carry 9 bits and stay in the segment of
the branch; a jmp or call to the other segment is assembled as ljmp or lcall (one word
as well), a jz, jnz, jc or jnc as the opposite branch over an ljmp (two words), and a
djnz there is an error. Code must not run from word 511 into word 512: the PC wraps
to 0 of its segment there, so end a segment with a jump and start the next with
'.org 512'.

The extended instructions (adc sbc cpc rlc rrc par jtab tpre, and waitp2 since branch
int3) use encodings the first instruction set left free (ALU bit 4, branch condition 7,
system code 12, waitp bits 11:9 and 5:4); every older program assembles to the same words
(test/check_asm_compat.py).

Delay lines of P0 to P3 (branch int5 part D1, docs/dly.md), on opcode 0xF like ljmp and
ldx: 'dlyw sel, rs' writes delay line register sel (0 to 3 the outputs of P0 to P3, 4 to
7 their inputs) with rs = {enable, 0, tap[5:0]}, 'dlyr rd, sel' reads it back and
'dlyr.cal rd' reads {in range, 0, taps per clock[5:0]}. 'pelper rd, frac|int|hi' (v4, the word
of dlyr.cal with 1, 2, 3 in bits 2:0) reads a byte of the launcher's period estimate: the
fraction (/256), the integer part mod 256, and its upper 7 bits.

Fractional tick generator of each hart (int6, docs/tickgen.md), on opcode 0xF as well:
'tfn ra, rb', 'tfk ra, rb', 'tfm ra, rb' set N (and start), k, M = {ra, rb}; 'twait.f' waits
for the next tick, 'twait.f.nb' takes one if pending (Z = 1 if none).

Protocol Block of the core (int7, docs/pblock.md), on opcode 0xF with bit 4 set: 'pbread rd, sel'
reads register sel (0 to 31) into rd, 'pbwrite sel, rs' writes rs into it; '.nb' gives up with
Z = 1 instead of waiting. sel is a number, a .equ name or one of the register names of
docs/pblock.md (CTRL, PINS, ..., TXD, RXD, SYNC, CMD; any case) when no .equ of that name exists.
"""
import argparse
import re
import sys

PROG_WORDS = 1024
SEG = 512  # words per segment; near branches stay in the segment of the branch
SYS = {"nop": 0, "halt": 1, "twait": 2, "capon": 5, "capoff": 6, "rxarm": 8, "rxwait": 10}
SYS_PELSEL = 7
SYS_RD = {"tgeth": 3, "tgetl": 4, "txframe": 9, "rxbytes": 11}
# Earlier names (before 4e), still taken: the same words as the names they map to.
ALIAS = {"erxon": "rxarm", "erxw": "rxwait", "etx": "txframe", "erxl": "rxbytes", "sur": "pbread",
         "suw": "pbwrite"}
ALU = {"mov": 0, "add": 1, "sub": 2, "and": 3, "or": 4, "xor": 5, "shl": 6, "shr": 7}
BR = {"jmp": 0, "jz": 1, "jnz": 2, "jc": 3, "jnc": 4, "call": 5}
INVERT = {"jz": "jnz", "jnz": "jz", "jc": "jnc", "jnc": "jc"}
PIN_REG = {"rdp": 3, "wrp": 4, "woe": 5, "gpo": 6, "gpi": 7}
CRC_RR = {"crcset": 2, "crcpoly": 3}
CRC_RD = {"crcgh": 4, "crcgl": 5}
ALU_C = {"adc": 1, "sbc": 2}  # ALU bit 4: add and sub with C in
ROT_C = {"rlc": 6, "rrc": 7}  # ALU bit 4: shl and shr through C
# Protocol Block registers (docs/pblock.md, Register map), for the sel operand of pbread/pbwrite (int7).
PEL_BYTES = {"frac": 1, "int": 2, "hi": 3}  # pelper (v4)
SU_REGS = {n: i for i, n in enumerate(("ctrl", "pins", "pin2", "clkc", "divi", "divk", "divm",
                                       "divh", "w00", "w01", "w10", "w11", "lvl", "len", "stuf",
                                       "smp", "txd", "txo", "rxw", "rxd", "stat", "flag", "sync",
                                       "cmd"))}


class AsmError(Exception):
    pass


def reg(tok):
    m = re.fullmatch(r"r([0-7])", tok.lower())
    if not m:
        raise AsmError(f"bad register {tok!r}")
    return int(m.group(1))


def value(tok, syms):
    tok = tok.strip()
    if "+" in tok and not (len(tok) == 3 and tok[0] == tok[2] == "'"):
        return sum(value(t, syms) for t in tok.split("+"))
    if tok in syms:
        return syms[tok]
    if len(tok) == 3 and tok[0] == tok[2] == "'":
        return ord(tok[1])
    try:
        return int(tok, 0)
    except ValueError:
        raise AsmError(f"unknown symbol {tok!r}") from None


def rng(v, lo, hi, what):
    if not lo <= v <= hi:
        raise AsmError(f"{what} {v} out of range {lo}..{hi}")
    return v


def far(line, syms, pc):
    """Number of words a line takes at word pc: 2 for a conditional branch to the other
    segment (the opposite branch over an ljmp), else 1."""
    head, _, rest = line.partition(" ")
    m = head.lower().split(".")[0]
    if m in INVERT and rest.strip():
        try:
            t = value(rest.strip(), syms)
        except AsmError:
            return 1
        return 2 if (t // SEG) != (pc // SEG) else 1
    return 1


def encode(line, syms, pc=0):
    """The word(s) of one line at word pc."""
    head, _, rest = line.partition(" ")
    parts = head.lower().split(".")
    m, flags = ALIAS.get(parts[0], parts[0]), set(parts[1:])
    a = [x.strip() for x in rest.split(",")] if rest.strip() else []

    def need(n):
        if len(a) != n:
            raise AsmError(f"{m} takes {n} operand(s)")

    pin = lambda t: rng(value(t, syms), 0, 7, "pin")
    addr = lambda t: rng(value(t, syms), 0, PROG_WORDS - 1, "address")

    def near(t, what):
        """A 9-bit branch target in the segment of the branch."""
        a = addr(t)
        if a // SEG != pc // SEG:
            raise AsmError(f"{what} target {a} is in another segment than word {pc}")
        return a % SEG
    imm = lambda t: rng(value(t, syms), -128, 255, "immediate") & 0xFF

    if m == "twait" and "t" in flags:  # twait.t pin: the hart's output bit toggles at the period end
        need(1)
        return 0x0802 | (pin(a[0]) << 8)
    if m == "twait" and "f" in flags:  # twait.f / twait.f.nb: the hart's tick generator (int6)
        need(0)
        return 0xF0E8 | (1 if "nb" in flags else 0)
    if m in SYS:
        need(0)
        return SYS[m]
    if m in SYS_RD:
        need(1)
        return (reg(a[0]) << 9) | SYS_RD[m]
    if m == "ldi":
        need(2)
        return 0x1000 | (reg(a[0]) << 9) | imm(a[1])
    if m == "addi":
        need(2)
        return 0x2000 | (reg(a[0]) << 9) | imm(a[1])
    if m == "cmpi":
        need(2)
        return 0x3000 | (reg(a[0]) << 9) | imm(a[1])
    if m in ("shl", "shr"):
        need(1)
        return 0x4000 | (reg(a[0]) << 9) | ALU[m]
    if m in ALU:
        need(2)
        return 0x4000 | (reg(a[0]) << 9) | (reg(a[1]) << 6) | ALU[m]
    if m in ("cmp", "test"):
        need(2)
        return 0x4008 | (reg(a[0]) << 9) | (reg(a[1]) << 6) | (2 if m == "cmp" else 3)
    if m in ("ljmp", "lcall"):
        need(1)
        return (0xFC00 if m == "lcall" else 0xF800) | addr(a[0])
    if m in BR:
        need(1)
        t = addr(a[0])
        if t // SEG != pc // SEG:
            if m in ("jmp", "call"):
                return (0xFC00 if m == "call" else 0xF800) | t
            # the opposite branch over an ljmp, both in the segment of the branch
            if (pc + 2) // SEG != pc // SEG:
                raise AsmError(f"{m} at word {pc} to the other segment needs two words here")
            return [0x5000 | (BR[INVERT[m]] << 9) | ((pc + 2) % SEG), 0xF800 | t]
        return 0x5000 | (BR[m] << 9) | (t % SEG)   # 9-bit target in the segment (word 512 and up too)
    if m == "ret":
        need(0)
        return 0x5000 | (6 << 9)
    if m == "djnz":
        need(2)
        return 0x6000 | (reg(a[0]) << 9) | near(a[1], "djnz")
    if m in ("ldx", "stx"):  # ldx rd, p:[ra]  /  stx rs, p:[ra]: byte {p, ra} of the shared SRAM
        need(2)
        mm = re.fullmatch(r"(.+):\s*\[\s*(r[0-7])\s*\]", a[1].strip(), re.I)
        if not mm:
            raise AsmError(f"{m} takes rd, page:[ra]")
        page = rng(value(mm.group(1), syms), 0, 3, "page")
        return (0xF000 | (reg(a[0]) << 8) | (0x80 if m == "stx" else 0) | (page << 5)
                | reg(mm.group(2)))
    if m in ("tfn", "tfk", "tfm"):  # N, k or M of the hart's tick generator = {ra, rb} (int6)
        need(2)
        return 0xF000 | {"tfn": 0x28, "tfk": 0x68, "tfm": 0xA8}[m] | (reg(a[0]) << 8) | reg(a[1])
    if m in ("pbread", "pbwrite"):  # pbread rd, sel / pbwrite sel, rs: Protocol Block register sel (int7)
        need(2)
        tok = a[1] if m == "pbread" else a[0]
        r = reg(a[0] if m == "pbread" else a[1])
        sel = SU_REGS[tok.lower()] if tok not in syms and tok.lower() in SU_REGS else value(tok, syms)
        rng(sel, 0, 31, "shift unit register")
        return (0xF010 | (r << 8) | (0x80 if m == "pbwrite" else 0) | (0x40 if "nb" in flags else 0)
                | ((sel >> 4) << 5) | (sel & 15))
    if m == "dlyw":  # dlyw sel, rs: delay line register sel = rs
        need(2)
        return 0xF088 | (reg(a[1]) << 8) | rng(value(a[0], syms), 0, 7, "delay line register")
    if m == "dlyr":  # dlyr rd, sel  /  dlyr.cal rd: a delay line register, or the calibration
        if "cal" in flags:
            need(1)
            return 0xF048 | (reg(a[0]) << 8)
        need(2)
        return 0xF008 | (reg(a[0]) << 8) | rng(value(a[1], syms), 0, 7, "delay line register")
    if m == "pelper":  # pelper rd, frac|int|hi: a byte of the launcher's period estimate (v4)
        need(2)
        if a[1].lower() not in PEL_BYTES:
            raise AsmError(f"pelper reads frac, int or hi, not {a[1]}")
        return 0xF048 | (reg(a[0]) << 8) | PEL_BYTES[a[1].lower()]
    if m in ("low", "high", "rel"):
        need(1)
        low = {"low": 0, "high": 1, "rel": 3}[m]
        return 0x7000 | (pin(a[0]) << 6) | low | (0x200 if "h" in flags else 0)
    if m == "shout":
        need(2)
        return (0x7000 | (reg(a[0]) << 9) | (pin(a[1]) << 6) | (1 << 3)
                | (4 if "lsb" in flags else 0) | (2 if "od" in flags else 0)
                | (1 if "h" in flags else 0))
    if m == "shin":
        need(2)
        return (0x7000 | (reg(a[0]) << 9) | (pin(a[1]) << 6) | (2 << 3)
                | (4 if "lsb" in flags else 0))
    if m in PIN_REG:
        need(1)
        if "h" in flags and m not in ("wrp", "woe"):
            raise AsmError(f"{m} has no .h form")
        return 0x7000 | (reg(a[0]) << 9) | (PIN_REG[m] << 3) | (1 if "h" in flags else 0)
    if m == "waitp":
        need(2)
        return (0x8000 | (pin(a[0]) << 6) | rng(value(a[1], syms), 0, 1, "level")
                | (2 if "to" in flags else 0) | (4 if "frz" in flags else 0))
    if m == "waitm":  # waitm ra, rb: until (pins & ra) == (rb & ra); .ne: until they differ
        need(2)
        return (0x8008 | (reg(a[0]) << 9) | (reg(a[1]) << 6) | (1 if "ne" in flags else 0)
                | (2 if "to" in flags else 0) | (4 if "frz" in flags else 0))
    if m == "waite":  # waite ra: until an event of ra (7..4 flags, 3 timer, 2 txb room, 1 rxb byte)
        need(1)
        return (0x8028 | (reg(a[0]) << 9) | (2 if "to" in flags else 0)
                | (4 if "frz" in flags else 0))
    if m in ("evs", "evc"):  # set or clear event flag 4 to 7 of the core
        need(1)
        return (0x000D if m == "evs" else 0x000E) | (rng(value(a[0], syms), 4, 7, "event flag") << 8)
    if m == "waitp2":  # waitp with a second pin in bits 11:9, its level in bit 4, bit 5 set
        need(4)
        return (0x8020 | (pin(a[2]) << 9) | (pin(a[0]) << 6)
                | (rng(value(a[3], syms), 0, 1, "level") << 4)
                | rng(value(a[1], syms), 0, 1, "level")
                | (2 if "to" in flags else 0) | (4 if "frz" in flags else 0))
    if m == "tset":
        need(1)
        return 0x9000 | rng(value(a[0], syms), 0, 0xFFF, "period")
    if m == "tsetr":
        need(2)
        return 0xA000 | (reg(a[0]) << 9) | (reg(a[1]) << 6)
    if m in ("rxb", "txb", "rxp", "txp"):  # rxp, txp: the peer FIFOs of the other core (int5)
        need(1)
        return (0xB000 | (reg(a[0]) << 9) | (1 if m[0] == "t" else 0)
                | (2 if "nb" in flags else 0) | (4 if m[2] == "p" else 0))
    if m == "plaunch":
        need(3)
        off = rng(value(a[2], syms), -64, 63, "offset") & 0x7F
        return 0xC000 | (pin(a[0]) << 9) | (rng(value(a[1], syms), 0, 1, "value") << 8) | off
    if m == "plaunchr":
        need(3)
        return (0xC000 | (pin(a[0]) << 9) | (rng(value(a[1], syms), 0, 1, "value") << 8)
                | 0x80 | reg(a[2]))
    if m in ("ld", "st"):
        need(2)
        op = 0xD000 | (reg(a[0]) << 9) | (0x100 if m == "st" else 0)
        if a[1].startswith("[") and a[1].endswith("]"):
            return op | 0x80 | reg(a[1][1:-1].strip())
        return op | rng(value(a[1], syms), 0, 127, "data address")
    if m == "crc":
        need(2)
        return (0xE000 | (reg(a[0]) << 9) | (8 if "lsb" in flags else 0)
                | (rng(value(a[1], syms), 1, 8, "bit count") - 1))
    if m in CRC_RR:
        need(2)
        return 0xE000 | (reg(a[0]) << 9) | (reg(a[1]) << 6) | (CRC_RR[m] << 3)
    if m in CRC_RD:
        need(1)
        return 0xE000 | (reg(a[0]) << 9) | (CRC_RD[m] << 3)
    if m == "pelsel":
        need(2)
        # pelsel.oe (v2 C1): launches armed after it write the output enable bit (ins[4])
        return ((pin(a[0]) << 6) | (rng(value(a[1], syms), 0, 1, "polarity") << 5)
                | (0x10 if "oe" in flags else 0) | SYS_PELSEL)
    if m in ALU_C:
        need(2)
        return 0x4010 | (reg(a[0]) << 9) | (reg(a[1]) << 6) | ALU_C[m]
    if m == "cpc":  # sbc, flags only
        need(2)
        return 0x401A | (reg(a[0]) << 9) | (reg(a[1]) << 6)
    if m in ROT_C:
        need(1)
        return 0x4010 | (reg(a[0]) << 9) | ROT_C[m]
    if m == "par":  # and with bit 4, flags only: C = parity of ra & rb, Z = (ra & rb) == 0
        if len(a) not in (1, 2):
            raise AsmError("par takes 1 or 2 operands")
        return 0x401B | (reg(a[0]) << 9) | (reg(a[-1]) << 6)
    if m == "jtab":
        need(1)
        return 0x5000 | (7 << 9) | (reg(a[0]) << 6)
    if m == "tpre":
        need(1)
        return 0x000C | (rng(value(a[0], syms), 0, 7, "prescale") << 4)
    raise AsmError(f"unknown instruction {m!r}")


_FW_TEXTS = None


def _fw_texts():
    """firmware/*.pe and test/fw_controls/*.pe of this tree: {text: relative path}."""
    global _FW_TEXTS
    if _FW_TEXTS is None:
        import glob, os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        _FW_TEXTS = {}
        for f in sorted(glob.glob(os.path.join(root, "firmware", "*.pe")) + glob.glob(os.path.join(root, "test", "fw_controls", "*.pe"))):
            with open(f, encoding="utf8") as fh:
                _FW_TEXTS.setdefault(fh.read(), os.path.relpath(f, root))
    return _FW_TEXTS


_FW_LOGGED = set()


def _log_load(text, defines, words):
    """In a cocotb simulation only, one INFO line (logger cocotb.peasm) for each firmware text and
    define set the first time it is assembled in the process, so a run log names the firmware it
    ran: FWLOAD name=<file, files+test text, or test text> sha256=<first 16 hex of the text>
    words=<n> defines=<n>. Board scripts and other callers print nothing."""
    import hashlib, logging
    cocotb = sys.modules.get("cocotb")
    if cocotb is None or getattr(cocotb, "top", None) is None:
        return
    key = (text, tuple(sorted((defines or {}).items())))
    if key in _FW_LOGGED:
        return
    _FW_LOGGED.add(key)
    lg = logging.getLogger("cocotb.peasm")
    fw = _fw_texts()
    if text in fw:
        name = fw[text]
    else:
        parts = [n for t, n in fw.items() if len(t) > 200 and t in text]
        name = "+".join(parts) + "+test text" if parts else "test text"
    lg.info("FWLOAD name=%s sha256=%s words=%d defines=%d", name,
            hashlib.sha256(text.encode("utf8")).hexdigest()[:16], len(words), len(defines or {}))


def assemble(text, defines=None):
    """Return (words, labels). defines overrides .equ values."""
    words, labels = _assemble(text, defines)
    _log_load(text, defines, words)
    return words, labels


def _assemble(text, defines=None):
    syms, items = dict(defines or {}), []  # items: ("org", n, N) | ("label", name) | (n, line)
    equ_line, seen = {}, set()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";")[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"\.equ\s+(\w+)\s*,\s*(.+)", line)
        if m:
            name = m.group(1)
            if name in equ_line and name not in (defines or {}):
                # A second .equ of a name the caller did not override must agree with the first.
                if value(m.group(2), syms) != syms[name]:
                    raise AsmError(f"line {n}: .equ {name!r} redefined with another value "
                                   f"(first at line {equ_line[name]})")
            equ_line.setdefault(name, n)
            if name not in syms:
                syms[name] = value(m.group(2), syms)
            continue
        m = re.fullmatch(r"\.org\s+(.+)", line)
        if m:
            items.append(("org", n, value(m.group(1), syms)))
            continue
        m = re.match(r"(\w+):\s*(.*)", line)
        if m:
            if m.group(1) in seen:
                raise AsmError(f"line {n}: label {m.group(1)!r} defined twice")
            seen.add(m.group(1))
            items.append(("label", m.group(1)))
            line = m.group(2)
        if line:
            items.append((n, line))
    # Layout: a conditional branch to the other segment takes two words, which can move
    # labels and so other branches; repeat until the sizes settle.
    sizes = {}
    for _ in range(16):
        labels, pc, placed = {}, 0, []
        for it in items:
            if it[0] == "org":
                if it[2] < pc:
                    raise AsmError(f"line {it[1]}: .org {it[2]} is below word {pc}")
                pc = it[2]
            elif it[0] == "label":
                labels[it[1]] = pc
            else:
                placed.append((it, pc))
                pc += sizes.get(id(it), 1)
        s2 = dict(syms)
        s2.update(labels)
        new = {id(it): far(it[1], s2, at) for it, at in placed}
        if new == sizes or (not sizes and all(v == 1 for v in new.values())):
            break
        sizes = new
    syms.update(labels)
    if pc > PROG_WORDS:
        raise AsmError(f"program has {pc} words, limit is {PROG_WORDS}")
    words = [0] * pc
    used = set()
    for (n, line), at in placed:
        try:
            w = encode(line, syms, at)
        except AsmError as e:
            raise AsmError(f"line {n}: {e}") from None
        for k, x in enumerate(w if isinstance(w, list) else [w]):
            words[at + k] = x
            used.add(at + k)
    for b in range(SEG - 1, PROG_WORDS - 1, SEG):
        if b in used and b + 1 in used:
            raise AsmError(f"code runs from word {b} into word {b + 1}: the PC wraps to the "
                           f"start of its segment there (end the segment with a jump, then .org {b + 1})")
    return words, labels


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    args = ap.parse_args()
    with open(args.input, encoding="utf8") as f:
        words, labels = assemble(f.read())
    out = "\n".join(f"{w:04x}" for w in words) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf8") as f:
            f.write(out)
    else:
        sys.stdout.write(out)
    hart3 = f", hart3={labels['hart3']}" if "hart3" in labels else ""
    print(f"{len(words)} words, hart1={labels.get('hart1', 0)}{hart3}", file=sys.stderr)


if __name__ == "__main__":
    main()
