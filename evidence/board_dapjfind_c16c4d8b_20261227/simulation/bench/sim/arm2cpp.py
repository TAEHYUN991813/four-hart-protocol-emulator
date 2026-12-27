#!/usr/bin/env python3
# G474 이미지(ELF)에서 CCM SRAM 에서 도는 기계어를, 명령마다 Cortex-M4 의 클럭 수를 세는 C++ 함수 partner_main 으로 옮기는 변환기
"""usage: python3 -I sim/arm2cpp.py <elf> <out.cpp>          (sim/run.sh calls it)

So the co-simulation runs the same instructions as the board. Clocks: ARM DDI 0439B, 3.3.1 and 3.3.2 (Cortex-M4). What ARM leaves open (the
refill after a jump, loads from the ports and from the code memory) is fitted to what g474/rise.c measured on the board; see COST."""
import os
import re
import subprocess
import sys

G = os.environ.get("ARM_GCC_BIN", "/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin") + "/arm-none-eabi-"
COST = {"jump": 1, "wide": 1, "far": 0, "ret": 1, "lit": 1, "again": 1, "index": 2, "ldm": 1, "stm": 1}
# Clocks beyond the usual ones. A taken jump: 1, and 1 more if a 32-bit instruction crosses a word there; a call: 0; a jump to an address in a register or
# from the stack: 1. A constant from the code memory: 1. A load right behind another one that also moves its base register: 1. A store with an
# index register: 2. The 32-bit forms of a load and of a store of many registers: 1.
COST.update({k: int(v) for k, v in (x.split("=") for x in os.environ.get("ARM_COST", "").split(",") if x)})
CC = {"eq": "Z", "ne": "!Z", "cs": "C", "hs": "C", "cc": "!C", "lo": "!C", "mi": "N", "pl": "!N", "vs": "V", "vc": "!V", "hi": "(C && !Z)",
      "ls": "(!C || Z)", "ge": "(N == V)", "lt": "(N != V)", "gt": "(!Z && N == V)", "le": "(Z || N != V)"}
REG = dict([("r%d" % i, i) for i in range(16)] + [("sb", 9), ("sl", 10), ("fp", 11), ("ip", 12), ("sp", 13), ("lr", 14), ("pc", 15)])
MATH = {"add", "adc", "sub", "sbc", "rsb", "and", "orr", "eor", "bic", "orn", "addw", "subw"}
MOVE = {"mov", "mvn", "movw"}
TEST = {"cmp", "cmn", "tst", "teq"}
SHIFT = {"lsl", "lsr", "asr", "ror"}
OTHER = {"mul", "mla", "mls", "smlabb", "umull", "smull", "umlal", "udiv", "sdiv", "ubfx", "sbfx", "bfi", "bfc", "clz", "rbit", "rev", "rev16", "uxtb",
         "uxth", "sxtb", "sxth", "uxtab", "uxtah", "neg", "movt", "nop"}
LOAD = {"ldr": 4, "ldrb": 1, "ldrh": 2, "ldrsb": -1, "ldrsh": -2}
STORE = {"str": 4, "strb": 1, "strh": 2}
MANY = {"push", "pop", "ldmia", "stmia", "stmdb", "ldmdb", "ldrd", "strd"}
JUMP = {"b", "bl", "bx", "blx", "cbz", "cbnz", "tbb", "tbh"}
BASE = MATH | MOVE | TEST | SHIFT | OTHER | set(LOAD) | set(STORE) | MANY | JUMP


def tool(name, *a):
    return subprocess.run([G + name] + list(a), stdout=subprocess.PIPE, check=True).stdout


def split(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch in "[{"
        depth -= ch in "]}"
        if ch == "," and not depth:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()] if cur.strip() else out


def number(t):
    return int(t.lstrip("#"), 0)


class Program:
    def __init__(self, elf):
        self.names = {w[2]: int(w[0], 16) for w in (l.split() for l in tool("nm", elf).decode().split("\n")) if len(w) == 3}
        self.code = []                                                  # (address, mnemonic, operands)
        for l in tool("objdump", "-d", "--no-show-raw-insn", "-j", ".fast", elf).decode().split("\n"):
            m = re.match(r"^\s*([0-9a-f]+):\t(\S+)(?:\t(.*))?$", l)
            if m:
                self.code.append((int(m[1], 16), m[2], re.sub(r"\s*(;|<).*", "", m[3] or "").strip()))
        self.at = {a: i for i, (a, _, _) in enumerate(self.code)}
        self.size = {a: (self.code[i + 1][0] - a if i + 1 < len(self.code) else 2) for i, (a, _, _) in enumerate(self.code)}
        self.memory = {}
        for sec, start in ((".fast", "_sfast"), (".data", "_sdata")):
            f = "/dev/stdout"
            self.memory[start] = tool("objcopy", "-O", "binary", "--only-section=" + sec, "--set-section-flags", sec + "=alloc,load,contents", elf, f)

    def refill(self, target, kind):
        """clocks of a taken jump beyond its own one"""
        return COST[kind] + (COST["wide"] if self.size.get(target, 2) == 4 and target & 2 else 0)


def translate(p):
    out, it, before = [], 0, None
    w = out.append

    def val(t, a):
        return "0x%xu" % ((a + 4) & ~3) if REG[t] == 15 else "R[%d]" % REG[t]

    def shifted(x, how):
        """value, carry of a register shifted by a constant"""
        k, n = how.split()
        n = number(n)
        if k == "lsl":
            return "(%s << %d)" % (x, n), "(%s >> %d & 1)" % (x, 32 - n)
        if k == "lsr":
            return ("(%s >> %d)" % (x, n) if n < 32 else "0u"), "(%s >> %d & 1)" % (x, n - 1)
        if k == "asr":
            return "(uint32_t)((int32_t)%s >> %d)" % (x, min(n, 31)), "(%s >> %d & 1)" % (x, n - 1)
        return "ror32(%s, %d)" % (x, n), "(%s >> %d & 1)" % (x, n - 1)

    def second(t, a):
        """the flexible operand from its one or two tokens"""
        if t[0].startswith("#"):
            return "0x%xu" % (number(t[0]) & 0xFFFFFFFF), None
        return shifted(val(t[0], a), t[1]) if len(t) > 1 else (val(t[0], a), None)

    def address(t, a):
        """expression of the address, statement for the base register, its number"""
        inner = split(t[0].rstrip("!")[1:-1])
        b = REG[inner[0]]
        off = "0u"
        if len(inner) > 1:
            off = second(inner[1:], a)[0]
        if len(t) > 1:                                                  # [rn], #n
            return "R[%d]" % b, "R[%d] += 0x%xu;" % (b, number(t[1]) & 0xFFFFFFFF), b, REG[inner[0]]
        x = "%s + %s" % (val(inner[0], a), off)
        return x, "R[%d] = %s;" % (b, x) if t[0].endswith("!") else "", b, REG.get(inner[1]) if len(inner) > 1 and inner[1] in REG else b

    for a, m, ops in p.code:
        if m in (".word", ".short", ".byte"):
            before = None
            continue
        t = split(ops)
        name = m.split(".")[0]
        if re.match(r"^it[te]*$", name):
            it = len(name) - 1
            w("L_%x: pt += 1;" % a)                                     # sometimes 0 clocks (folded), which ARM does not promise
            before = None
            continue
        cond = None
        if it:
            it -= 1
            if name[-2:] in CC and (name[:-2] in BASE or name[:-2][-1:] == "s" and name[:-3] in BASE):
                cond, name = CC[name[-2:]], name[:-2]
            else:
                sys.exit("ARM2CPP_STOP: no condition in %x %s %s" % (a, m, ops))
        elif name[0] == "b" and name[1:] in CC:
            cond, name = CC[name[1:]], "b"
        s = 0
        if name not in BASE and name[-1] == "s" and name[:-1] in BASE:
            s, name = 1, name[:-1]
        if name not in BASE:
            sys.exit("ARM2CPP_STOP: unknown instruction %x %s %s" % (a, m, ops))
        do, cost, after, extra = "", 1, "", ""
        nz = "N = (int32_t)%s < 0; Z = !%s;"
        this = None
        if name in MATH or name in MOVE and name != "movw" or name in SHIFT or name in ("neg", "movt", "movw"):
            shift = t.pop() if len(t) > 1 and re.match(r"^(lsl|lsr|asr|ror) ", t[-1]) else None
            d = REG[t[0]]
            if d == 15:
                sys.exit("ARM2CPP_STOP: a jump by %x %s %s" % (a, m, ops))
            if name in SHIFT:
                x, how = (t[1], t[2]) if len(t) == 3 else (t[0], t[1])
                if how.startswith("#"):
                    v, c = shifted(val(x, a), "%s %s" % (name, how))
                    do = "{ uint32_t v = %s; %s R[%d] = v; }" % (v, "C = %s; %s" % (c, nz % ("v", "v")) if s else "", d)
                else:
                    do = "{ uint32_t v = %s_by(%s, %s & 255u, %s); %s R[%d] = v; }" % (name, val(x, a), val(how, a), "&C" if s else "nullptr", nz % ("v", "v") if s else "", d)
            elif name == "neg":
                do = "R[%d] = sum(0u, ~%s, 1u, %s);" % (d, val(t[1], a), "FLAGS" if s else "NONE")
            elif name == "movt":
                do = "R[%d] = (R[%d] & 0xFFFFu) | 0x%xu;" % (d, d, number(t[1]) << 16)
            elif name in ("mov", "mvn", "movw"):
                v, c = second(t[1:] + ([shift] if shift else []), a)
                do = "{ uint32_t v = %s%s; %s R[%d] = v; }" % ("~" if name == "mvn" else "", v, ("C = %s; " % c if c else "") + nz % ("v", "v") if s else "", d)
            else:
                if len(t) == 2:
                    t = [t[0], t[0], t[1]]
                x, (y, c) = val(t[1], a), second(t[2:] + ([shift] if shift else []), a)
                f = "FLAGS" if s else "NONE"
                name = name[:3]
                if name in ("add", "adc"):
                    do = "R[%d] = sum(%s, %s, %s, %s);" % (d, x, y, "0u" if name == "add" else "C", f)
                elif name in ("sub", "sbc"):
                    do = "R[%d] = sum(%s, ~%s, %s, %s);" % (d, x, y, "1u" if name == "sub" else "C", f)
                elif name == "rsb":
                    do = "R[%d] = sum(%s, ~%s, 1u, %s);" % (d, y, x, f)
                else:
                    v = {"and": "%s & %s", "orr": "%s | %s", "eor": "%s ^ %s", "bic": "%s & ~%s", "orn": "%s | ~%s"}[name] % (x, y)
                    do = "{ uint32_t v = %s; %s R[%d] = v; }" % (v, ("C = %s; " % c if c else "") + nz % ("v", "v") if s else "", d)
        elif name in TEST:
            shift = t.pop() if re.match(r"^(lsl|lsr|asr|ror) ", t[-1]) else None
            x, (y, c) = val(t[0], a), second(t[1:] + ([shift] if shift else []), a)
            if name in ("cmp", "cmn"):
                do = "sum(%s, %s%s, %s, FLAGS);" % (x, "~" if name == "cmp" else "", y, "1u" if name == "cmp" else "0u")
            else:
                do = "{ uint32_t v = %s %s %s; %s %s }" % (x, "&" if name == "tst" else "^", y, "C = %s;" % c if c else "", nz % ("v", "v"))
        elif name in OTHER:
            q = [val(x, a) if x in REG else x for x in t]
            if name == "nop":
                do = ";"
            elif name == "mul":
                if len(q) == 2:
                    q = [q[0], q[0], q[1]]
                do = "%s = %s * %s; %s" % (q[0], q[1], q[2], nz % (q[0], q[0]) if s else "")
            elif name in ("mla", "mls"):
                do = "%s = %s %s %s * %s;" % (q[0], q[3], "+" if name == "mla" else "-", q[1], q[2])
            elif name == "smlabb":
                do = "%s = (uint32_t)((int32_t)(int16_t)%s * (int16_t)%s) + %s;" % (q[0], q[1], q[2], q[3])
            elif name == "umull":
                do = "{ uint64_t v = (uint64_t)%s * %s; %s = (uint32_t)v; %s = (uint32_t)(v >> 32); }" % (q[2], q[3], q[0], q[1])
            elif name in ("udiv", "sdiv"):
                if len(q) == 2:
                    q = [q[0], q[0], q[1]]
                ty = "" if name == "udiv" else "(int32_t)"
                do = "{ uint32_t x = %s, y = %s; pt += divide_time(x, y); %s = y ? (uint32_t)(%sx / %sy) : 0u; }" % (q[1], q[2], q[0], ty, ty)
            elif name in ("ubfx", "sbfx"):
                lo, n = number(t[2]), number(t[3])
                do = "%s = (uint32_t)(%s(%s << %d) >> %d);" % (q[0], "(int32_t)" if name[0] == "s" else "", q[1], 32 - lo - n, 32 - n)
            elif name in ("bfi", "bfc"):
                lo, n = (number(t[2]), number(t[3])) if name == "bfi" else (number(t[1]), number(t[2]))
                k = ((1 << n) - 1) << lo
                do = "%s = (%s & 0x%xu)%s;" % (q[0], q[0], ~k & 0xFFFFFFFF, " | (%s << %d & 0x%xu)" % (q[1], lo, k) if name == "bfi" else "")
            elif name == "clz":
                do = "%s = %s ? (uint32_t)__builtin_clz(%s) : 32u;" % (q[0], q[1], q[1])
            elif name in ("rbit", "rev", "rev16"):
                do = "%s = %s(%s);" % (q[0], {"rbit": "turn", "rev": "__builtin_bswap32", "rev16": "swap16"}[name], q[1])
            elif name in ("uxtab", "uxtah"):
                if len(t) > 3:
                    sys.exit("ARM2CPP_STOP: turned operand %x %s %s" % (a, m, ops))
                do = "%s = %s + (uint32_t)(%s)%s;" % (q[0], q[1], "uint8_t" if name == "uxtab" else "uint16_t", q[2])
            else:                                                       # uxtb ...
                if len(t) > 2:
                    sys.exit("ARM2CPP_STOP: turned operand %x %s %s" % (a, m, ops))
                do = "%s = (uint32_t)(%s)%s;" % (q[0], {"uxtb": "uint8_t", "uxth": "uint16_t", "sxtb": "int8_t", "sxth": "int16_t"}[name], q[1])
        elif name in LOAD or name in STORE:
            x, back, base, index = address(t[1:], a)
            d = REG[t[0]]
            size = LOAD.get(name) or STORE[name]
            if name in LOAD:
                if d == 15:
                    sys.exit("ARM2CPP_STOP: a jump by %x %s %s" % (a, m, ops))
                do = "{ uint32_t v = %sld%d(%s); %s R[%d] = v; }" % ("(uint32_t)(int%d_t)" % (-8 * size) if size < 0 else "", abs(size), x, back, d)
                cost = 2 if before is None or before in (base, index) else 1 + (COST["again"] if back else 0)
                if base == 15:
                    cost += COST["lit"]
                this = d
            else:
                do = "st%d(%s, %s); %s" % (size, x, val(t[0], a), back)
                cost = 1 + (COST["index"] if len(split(t[1].rstrip("!")[1:-1])) > 1 and "#" not in t[1] or "lsl" in t[1] else 0)
        elif name in MANY:
            load = name in ("pop", "ldmia", "ldmdb", "ldrd")
            if name in ("ldrd", "strd"):
                x, back, _, _ = address(t[2:], a)
                regs = [REG[t[0]], REG[t[1]]]
            else:
                if name in ("push", "pop"):
                    t = ["sp!", t[0]]
                b = REG[t[0].rstrip("!")]
                regs = []
                for g in t[1][1:-1].split(","):
                    g = g.strip()
                    lo, hi = (g.split("-") + [g])[:2] if "-" in g else (g, g)
                    regs += range(REG[lo], REG[hi] + 1)
                down = name in ("push", "stmdb", "ldmdb")
                x = "R[%d]%s" % (b, " - %du" % (4 * len(regs)) if down else "")
                back = "R[%d] %s= %du;" % (b, "-" if down else "+", 4 * len(regs)) if t[0].endswith("!") else ""
            cost = 1 + len(regs) + (COST["ldm" if load else "stm"] if name[:3] in ("ldm", "stm") else 0)
            if load:
                do = "{ uint32_t x = %s; %s %s }" % (x, back, " ".join("%s = ld4(x + %du);" % ("pc" if g == 15 else "R[%d]" % g, 4 * i) for i, g in enumerate(regs)))
                if 15 in regs:
                    after = "goto jump;"
            else:
                do = "{ uint32_t x = %s; %s %s }" % (x, " ".join("st4(x + %du, R[%d]);" % (4 * i, g) for i, g in enumerate(regs)), back)
        else:                                                           # jumps
            if name in ("cbz", "cbnz"):
                cond, to = "%sR[%d]" % ("!" if name == "cbz" else "", REG[t[0]]), int(t[1], 16)
                extra = "pt += %d; goto L_%x;" % (1 + p.refill(to, "jump"), to)
            elif name in ("b", "bl"):
                to = int(t[0], 16)
                extra = "%spt += %d; goto L_%x;" % ("R[14] = 0x%xu; " % (a + p.size[a] | 1) if name == "bl" else "", 1 + p.refill(to, "far" if name == "bl" else "jump"), to)
            elif name in ("bx", "blx"):
                extra = "pc = R[%d]; %sgoto jump;" % (REG[t[0]], "R[14] = 0x%xu; " % (a + 2 | 1) if name == "blx" else "")
            else:                                                       # tbb, tbh: 2 for the load, 1 for the sum, and the refill
                i = REG[split(t[0][1:-1])[1]]
                extra = "pc = 0x%xu + 2u * ld%d(0x%xu + %sR[%d]); pt += 2; goto jump;" % (a + 4, 1 if name == "tbb" else 2, a + 4, "" if name == "tbb" else "2u * ", i)
        if extra:
            w("L_%x: %s%s" % (a, "if (%s) { %s } pt += 1;" % (cond, extra) if cond else extra, ""))
        else:
            w("L_%x: %s pt += %d;%s" % (a, "if (%s) { %s }" % (cond, do) if cond else do, cost, " " + after if after else ""))
        before = this
    return out


def main():
    p = Program(sys.argv[1])
    lines = translate(p)
    n = p.names
    with open(sys.argv[2], "w") as f:
        f.write("// sim/arm2cpp.py 가 만든 파일: 상대 장치 이미지의 기계어를 클럭 수와 함께 옮긴 것\n#include <cstdint>\n#include <cstring>\n#include \"arm.h\"\n#define FLAGS &N, &Z, &C, &V\n#define NONE nullptr, nullptr, nullptr, nullptr\n")
        for k, start in (("code", "_sfast"), ("data", "_sdata")):
            f.write("static const uint8_t %s_bytes[] = {%s};\n" % (k, ",".join(str(b) for b in p.memory[start]) or "0"))
        f.write("extern \"C\" void partner_main(void)\n{\n  static uint32_t R[16]; uint32_t N = 0, Z = 0, C = 0, V = 0, pc = 0;\n")
        f.write("  memcpy(arm_ccm + 0x%xu, code_bytes, sizeof code_bytes); memcpy(arm_ram + 0x%xu, data_bytes, %du);\n" % (n["_sfast"] - 0x10000000, n["_sdata"] - 0x20000000, len(p.memory["_sdata"])))
        f.write("  R[13] = 0x%xu; R[14] = 0xFFFFFFFFu; goto L_%x;\n" % (n["_estack"], n["main"]))
        f.write("jump:\n  switch (pc & ~1u) {\n")
        for a, m, _ in p.code:
            if not m.startswith("."):
                f.write("  case 0x%x: pt += %d; goto L_%x;\n" % (a, 1 + p.refill(a, "ret"), a))
        f.write("  default: arm_lost(pc);\n  }\n")
        f.write("\n".join(lines))
        f.write("\n  arm_lost(0);\n}\n")
    print("ARM2CPP_DONE %d instructions" % len(lines))


main()
