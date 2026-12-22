# 분수 tick 생성기(pe_tickgen)의 clock 단위 동작 모델, 분수 명령(tfn/tfk/tfm/twait.f)의 부호화와 실행, 0xF 공간 할당 검사
"""Reference model of src/pe_tickgen.v and of the instructions that drive it (docs/tickgen.md).

- TickGen: clock-exact model of the RTL; test/test_tickgen.py runs it in lockstep with the RTL.
- tick_edges(): the closed form of the tick times, tick i at edge i N + floor(i k / M).
- best_nkm(): N, k, M for a target frequency (k / M the best fraction with M up to 4095).
- encode()/decode()/execute(): the instruction words and their effect, for the ISS.
- ALLOC_0XF, check_alloc(): the opcode 0xF allocation table and the overlap check.

    python3 tools/tickgen_model.py alloc      # the allocation table and its check
    python3 tools/tickgen_model.py rates      # N, k, M of the standard rates
"""
import sys
from fractions import Fraction
from math import floor

FCLK = 50_000_000
MMAX = 4095


class TickGen:
    """One pe_tickgen. step() is one clock edge: the arguments are the inputs during the
    clock that ends at that edge, the return value is `tick` during that clock."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.n = self.cnt = self.k = self.m = self.acc = 0
        self.last = self.xc = self.pend = self.late = False

    def fon(self):
        return self.k != 0 and self.k < self.m

    def on(self):
        return self.n != 0

    def tick(self, run=True):
        return self.on() and run and self.last and not self.xc

    def ready(self):
        return self.pend or not self.on()

    def step(self, run=True, wr=False, wsel=0, wdata=0, take=False, clear=False):
        t = self.tick(run)
        if clear:
            self.clear()
            return t
        s = dict(self.__dict__)  # values before the edge
        on = s["n"] != 0
        fon = self.fon()
        f_add = s["acc"] + s["k"]
        f_sub = (f_add - s["m"]) & 0x3FFF
        f_c = fon and not (f_sub >> 13) & 1
        if wr and wsel == 1:
            self.k = wdata & 0xFFF
        if wr and wsel == 2:
            self.m = wdata & 0xFFF
        if wr and wsel == 0:
            self.n = self.cnt = wdata & 0xFFFF
            self.last = self.n == 1
            self.xc = False
            self.acc = s["k"] if fon else 0
            self.pend = False
            return t
        if run and on:
            if s["last"] and not s["xc"]:
                self.cnt = s["n"]
                self.last = s["n"] == 1
                self.xc = f_c
                if fon:
                    self.acc = (f_sub if f_c else f_add) & 0xFFF
            elif s["last"]:
                self.xc = False
            else:
                self.cnt = (s["cnt"] - 1) & 0xFFFF
                self.last = s["cnt"] == 2
        if take:
            self.pend = t
        elif t:
            self.pend = True
            if s["pend"]:
                self.late = True
        return t


def tick_edges(n, k, m, count):
    """Edges (counted from the start edge, which is 0) at which ticks 1 .. count end."""
    frac = 0 < k < m
    return [i * n + ((i * k) // m if frac else 0) for i in range(1, count + 1)]


def hart_takes(edges, start_edge, parity):
    """Edges at which a hart that always waits in twait.f ends it: the first of its own edges
    (edge % 2 == parity, as the barrel gives every second clock to a hart) after the tick's
    edge, since the pending flag is a register. edges are relative to start_edge."""
    out = []
    for e in edges:
        a = start_edge + e + 1
        if a % 2 != parity:
            a += 1
        out.append(a)
    return out


def best_nkm(f, fclk=FCLK, mmax=MMAX):
    """(N, k, M, period) for a target frequency: N + k/M is the fraction closest to fclk / f
    with M <= mmax. k = 0, M = 1 when the period is a whole number of clocks."""
    p = Fraction(fclk) / Fraction(str(f))
    n = floor(p)
    fr = (p - n).limit_denominator(mmax)
    if fr == 1:
        n, fr = n + 1, Fraction(0)
    return n, fr.numerator, fr.denominator, p


# ------------------------------------------------------------------ instructions

# Opcode 0xF words, bits 11..0 (bits 15..12 are 1111). Each row: name, mask, value, source.
# A word belongs to a row when (word & mask) == value; check_alloc() proves that no word
# belongs to two rows.
ALLOC_0XF = [
    ("ljmp t", 0xC00, 0x800, "int5 C (built)"),
    ("lcall t", 0xC00, 0xC00, "int5 C (built)"),
    ("ldx rd,p:[ra]", 0x898, 0x000, "int5 C (built)"),
    ("stx rs,p:[ra]", 0x898, 0x080, "int5 C (built)"),
    ("dlyr rd,sel / dlyr.cal rd", 0x8B8, 0x008, "int5 D (built)"),
    ("dlyw sel,rs", 0x8F8, 0x088, "int5 D (built)"),
    ("pbread[.nb] rd,sel", 0x890, 0x010, "SU (int7, built; docs/pblock.md)"),
    ("pbwrite[.nb] sel,rs", 0x890, 0x090, "SU (int7, built; docs/pblock.md)"),
    ("tfn ra,rb", 0x8F8, 0x028, "R7 tick generator (int6, built)"),
    ("tfk ra,rb", 0x8F8, 0x068, "R7 tick generator (int6, built)"),
    ("tfm ra,rb", 0x8F8, 0x0A8, "R7 tick generator (int6, built)"),
    ("twait.f", 0xFFF, 0x0E8, "R7 tick generator (int6, built)"),
    ("twait.f.nb", 0xFFF, 0x0E9, "R7 tick generator (int6, built)"),
    ("reserved (R7 group)", 0x8F8, 0x0E8, "R7 tick generator (int6), other words: no-op"),
]
_TG = {"tfn": 0x028, "tfk": 0x068, "tfm": 0x0A8}


def encode(mn, ra=0, rb=0):
    """Instruction word of tfn/tfk/tfm ra,rb (ra in bits 10:8, rb in bits 2:0, as ldx/stx),
    twait.f, twait.f.nb."""
    if mn in _TG:
        return 0xF000 | _TG[mn] | (ra << 8) | rb
    if mn == "twait.f":
        return 0xF0E8
    if mn == "twait.f.nb":
        return 0xF0E9
    raise ValueError(mn)


def decode(word):
    """(mnemonic, ra, rb) of a tick generator word, None for any other word."""
    if word >> 12 != 0xF or word & 0x8F8 not in (0x028, 0x068, 0x0A8, 0x0E8):
        return None
    if word & 0x8F8 == 0x0E8:
        return {0xF0E8: ("twait.f", 0, 0), 0xF0E9: ("twait.f.nb", 0, 0)}.get(word, ("reserved", 0, 0))
    mn = {0x028: "tfn", 0x068: "tfk", 0x0A8: "tfm"}[word & 0x8F8]
    return mn, (word >> 8) & 7, word & 7


def execute(word, regs, z):
    """Effect of one tick generator word for a hart in the tick it runs: returns the pe_tickgen
    inputs (wr, wsel, wdata, take), whether the hart stalls (the PC stays) and the new Z.
    `ready` is the generator's ready output in that clock; regs is the hart's r0 to r7."""
    d = decode(word)
    if d is None:
        raise ValueError(f"{word:#06x} is not a tick generator word")
    mn, ra, rb = d

    def eff(ready):
        if mn in _TG:
            return dict(wr=True, wsel=("tfn", "tfk", "tfm").index(mn), wdata=(regs[ra] << 8) | regs[rb],
                        take=False, stall=False, z=z)
        if mn == "twait.f":  # keeps the flags, like twait
            return dict(wr=False, wsel=0, wdata=0, take=ready, stall=not ready, z=z)
        if mn == "twait.f.nb":  # Z = 1: nothing was pending; never stalls
            return dict(wr=False, wsel=0, wdata=0, take=ready, stall=False, z=not ready)
        return dict(wr=False, wsel=0, wdata=0, take=False, stall=False, z=z)  # reserved: no-op
    return eff


def check_alloc():
    """Every 0xF word against ALLOC_0XF: returns {row name: words}, the free words, and the
    words claimed twice (must be empty). The R7 'reserved' row overlaps twait.f and
    twait.f.nb on purpose and is counted without them."""
    claims, free, double = {}, [], []
    for w in range(4096):
        rows = [r[0] for r in ALLOC_0XF if (w & r[1]) == r[2]]
        if "reserved (R7 group)" in rows and len(rows) > 1:
            rows.remove("reserved (R7 group)")
        if not rows:
            free.append(w)
        elif len(rows) > 1:
            double.append((w, rows))
        for r in rows:
            claims.setdefault(r, []).append(w)
    return claims, free, double


def int5_decode(word):
    """What the int5 RTL (int5f f5f5660, before int6) does with an opcode 0xF word (pe_core.v
    OP_X): ljmp/lcall when bit 11 is set, ldx/stx when bits 4:3 are 00, dlyw or dlyr by bit 7
    alone when bits 4:3 are 01, otherwise nothing (the PC advances). So the R7 words were delay
    line operations there: tfn and tfk dlyr, tfm, twait.f and the reserved words dlyw."""
    if word & 0x800:
        return "lcall" if word & 0x400 else "ljmp"
    if word & 0x18 == 0:
        return "stx" if word & 0x80 else "ldx"
    if word & 0x18 == 0x08:
        return "dlyw" if word & 0x80 else "dlyr"
    return "nop"


# What the int6 decoder does with the words of each ALLOC_0XF row; the SU rows are not built
# and do nothing, like the reserved and the free words.
BUILT = {"ljmp t": "ljmp", "lcall t": "lcall", "ldx rd,p:[ra]": "ldx", "stx rs,p:[ra]": "stx",
         "dlyr rd,sel / dlyr.cal rd": "dlyr", "dlyw sel,rs": "dlyw", "tfn ra,rb": "tfn",
         "tfk ra,rb": "tfk", "tfm ra,rb": "tfm", "twait.f": "twait.f", "twait.f.nb": "twait.f.nb"}


def int6_expect(word):
    """The operation the int6 decoder must give an opcode 0xF word, from ALLOC_0XF alone
    ('nop' for a reserved, SU or free word)."""
    rows = [r[0] for r in ALLOC_0XF if (word & r[1]) == r[2]]
    rows = [r for r in rows if r != "reserved (R7 group)"] or rows
    return BUILT.get(rows[0], "nop") if rows else "nop"


# int7 builds the SU rows (pbread, pbwrite: src/pe_pblock.v in core 0).
BUILT7 = dict(BUILT, **{"pbread[.nb] rd,sel": "pbread", "pbwrite[.nb] sel,rs": "pbwrite"})


def int7_expect(word):
    """The operation the int7 decoder must give an opcode 0xF word, from ALLOC_0XF alone
    ('nop' for a reserved or free word). test_tickgen_chip.test_tick_decode_all compares it
    with the RTL for every word with bit 11 clear."""
    rows = [r[0] for r in ALLOC_0XF if (word & r[1]) == r[2]]
    rows = [r for r in rows if r != "reserved (R7 group)"] or rows
    return BUILT7.get(rows[0], "nop") if rows else "nop"


RATES = [
    ("UART 115200 bit/s", 115200),
    ("UART 921600 bit/s", 921600),
    ("I2S 48 kHz frame", 48000),
    ("I2S 44.1 kHz frame", 44100),
    ("DMX512 250 kbit/s", 250000),
    ("I2S 48 kHz x 64 BCLK half", 2 * 64 * 48000),
    ("I2S 44.1 kHz x 64 BCLK half", 2 * 64 * 44100),
    ("USB low speed 1.5 Mbit/s", 1500000),
    ("E1 2.048 Mbit/s", 2048000),
    ("MIDI 31250 bit/s", 31250),
    ("UART 9600 bit/s", 9600),
]


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "alloc":
        claims, free, double = check_alloc()
        print("| Instruction | Words | Source |")
        print("|---|---|---|")
        for name, mask, val, src in ALLOC_0XF:
            print(f"| {name} | {len(claims.get(name, []))} | {src} |")
        print(f"| free | {len(free)} | |")
        print("double claims:", double[:5], len(double))
        if double:
            sys.exit(1)
    elif what == "rates":
        for name, f in RATES:
            n, k, m, p = best_nkm(f)
            err = (Fraction(n) + Fraction(k, m) - p) / p * 1e6
            print(f"{name}: {float(p):.6f} clocks = {n} + {k}/{m}, error {float(err):.3g} ppm")
    else:
        print(__doc__)
