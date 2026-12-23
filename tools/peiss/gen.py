# 유효한 명령만으로 끝나는(halt) 무작위 프로그램과 핀/호스트 자극 매개변수를 만드는 생성기
"""Random program generator for the differential test.

A program is assembly text for tools/peasm.py, so every word is one the assembler can emit.
It always ends: control flow only jumps forward, except djnz loops back to their own label
with a counter the loop body never writes; subroutines sit after the halt, contain no call
and end in ret; every twait and waitp.to follows a tset or tsetr of at most 40 ticks in the
same block (at most 200 before a polling loop) with no tset, tsetr, tpre or .frz in between (a tpre makes those waits at
most 2^n times longer; n is mostly small). waitp2 (two pins) follows the same rule with .to, and
without .to has a toggling ext pin as one of its two. jtab only jumps forward into a table of jmp to
forward labels. The other waits end through the stimulus: rxb (the host keeps sending), txb (the host keeps reading) and waitp without
.to only on pins the test drives and toggles (ext pins), which the chip never drives (low,
high, rel, shout and woe only touch chip pins).

Since branch int5 (1024-word program memory): a program may put hart 1 at .org 512, place
some subroutines in the other segment (call and the assembler's lcall, ret with a 10-bit
return address) and jump to a block there and back (ljmp), and it reaches the whole 1 KB of
the core's shared SRAM with ldx/stx (the test bench fills it first). A program for one
core of a two-core run (peer) also writes and reads the delay line registers (dlyw, dlyr,
dlyr.cal; part D1), always with the enable bit 0, and reads the launcher's period (pelper, v4).

With tick=True (int6, the tick generator of docs/tickgen.md) a program also writes k and M of
its hart's generator from any registers (tfk, tfm), starts it with N of 0 to 40 clocks (tfn
after two ldi), and waits for ticks (twait.f, at most N + 1 clocks) or takes them without
waiting (twait.f.nb). With tick=False the random stream is the one before int6, so every
seed gives the same program as then.

With su=True (int7, the shift unit of docs/pblock.md) a program also configures the shift unit of
core 0 (b_su: pins chosen among the chip pins, so the unit never drives a pin a waitp relies
on; clocked, table, external clock or off; divider of 1 to 4 clocks with a fraction, segment
lengths of 1 to 4 units, any lanes, order, stuffing, sample delay) and moves words through it.
Blocking forms only where they end: pushes and SYNC in a master mode that the block just
enabled, and a pop right after a full-duplex push there; elsewhere .nb forms, status reads and
flag clears. Both harts get such code; only the owner's reaches the unit (the test bench names
it with SU_OWN), the other hart's checks the forms that do nothing. With su=False the random
stream is the one before int7.

Program.stim holds the stimulus rates; the test bench draws the actual events from its own
random stream seeded with the same seed, so a seed reproduces a run exactly.
"""
import os
import random
import sys
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import peasm  # noqa: E402  (tools/peasm.py, the source of the encodings)

VALUES = (0, 1, 2, 0x7F, 0x80, 0x81, 0xFE, 0xFF)
# Shift unit registers that a read never stalls on (all but RXD and SYNC), for pbread (int7).
SU_READ = ("CTRL", "PINS", "PIN2", "CLKC", "DIVI", "DIVK", "DIVM", "DIVH", "W00", "W01", "W10",
           "W11", "LVL", "LEN", "STUF", "SMP", "TXD", "TXO", "RXW", "STAT", "FLAG", "CMD", 24, 31)
ADDR_EDGES = (0x00, 0x1F, 0x20, 0x7F, 0x9F, 0xA0, 0xFF)  # region edges of the ld/st map


@dataclass
class Program:
    seed: int
    text: str
    words: list
    labels: dict
    start1: int
    harts: int          # run bits: 1 hart 0, 2 hart 1, 3 both
    chip_pins: int      # pins the chip may drive
    ext_pins: int       # pins the test drives (and toggles)
    stim: dict = field(default_factory=dict)


class _HartGen:
    def __init__(self, rng, hid, chip, ext, hot, peer=False, isa3=False, tick=False, su=False):
        self.rng, self.hid = rng, hid
        self.su = su      # pbread/pbwrite and the shift unit blocks (int7)
        self.isa3 = isa3  # waitm, waite, evs, evc, .h pin writes, twait.t (branch int6)
        self.peer = peer  # rxp.nb/txp.nb to the other core (two-core runs, branch int5)
        self.tick = tick  # tfn/tfk/tfm/twait.f/twait.f.nb (int6)
        self.chip = [p for p in range(8) if chip >> p & 1]
        self.chip_mask = chip
        self.ext = [p for p in range(8) if ext >> p & 1]
        self.hot = hot
        self.lines = []
        self.subs = []
        self.far = []     # code placed in the other segment (far layouts only)
        self.far_ok = False
        self.nlabel = 0

    # ---------------------------------------------------------------- helpers
    def label(self, tag):
        self.nlabel += 1
        return f"h{self.hid}_{tag}{self.nlabel}"

    def val(self):
        r = self.rng
        return r.choice(VALUES) if r.random() < 0.5 else r.randrange(256)

    def reg(self, avoid=()):
        return self.rng.choice([i for i in range(8) if i not in avoid])

    def addr_abs(self):
        r = self.rng
        k = r.random()
        if k < 0.15:
            return r.choice([a for a in ADDR_EDGES if a < 128])
        if k < 0.5:
            return r.choice([a for a in self.hot if a < 128])
        return r.randrange(128)

    def addr_ind(self):
        """Address for ld/st [ra]: a hot byte, or the edge of a region."""
        r = self.rng
        return r.choice(ADDR_EDGES) if r.random() < 0.3 else r.choice(self.hot)

    def emit(self, *lines):
        self.lines.extend(lines)

    def tick_restart(self, prot):
        """tfn with N = 4 to 40: the pending tick is dropped, so a twait.f right after it
        waits for the first tick of the new grid."""
        r = self.rng
        rx = self.reg(prot)
        ry = self.reg(tuple(prot) + (rx,))
        return [f"ldi r{rx}, 0", f"ldi r{ry}, {r.randint(4, 40)}", f"tfn r{rx}, r{ry}"]

    def tick_cfg(self, prot):
        """tfk or tfm from any two registers, or tfn with N = 0 to 40 (a stopped generator or
        a short period, so that twait.f ends within N + 1 clocks)."""
        r = self.rng
        if r.random() < 0.5:
            return [f"{r.choice(('tfk', 'tfm'))} r{r.randrange(8)}, r{r.randrange(8)}"]
        rx = self.reg(prot)
        ry = self.reg(tuple(prot) + (rx,))
        return [f"ldi r{rx}, 0", f"ldi r{ry}, {r.choice((0, 1, 2, 3, r.randint(4, 40)))}",
                f"tfn r{rx}, r{ry}"]

    def tpre_n(self):
        """Timer prescale: mostly 0 to 3, sometimes up to 7 (waits grow by 2^n)."""
        r = self.rng
        return r.choice((0, 0, 1, 2, 3)) if r.random() < 0.85 else r.randint(4, 7)

    # ---------------------------------------------------------------- filler
    def filler(self, n, prot=(), in_timer=False, blocking=True, out=None):
        """n random instructions with no control flow. prot: registers not written.
        in_timer: no tset, tsetr or .frz (a twait or waitp.to of the block follows)."""
        out = self.lines if out is None else out
        r = self.rng
        for _ in range(n):
            rd = self.reg(prot)
            rs = r.randrange(8)
            ra = r.randrange(8)
            k = r.random()
            choices = [
                (6, lambda: [f"ldi r{rd}, {self.val()}"]),
                (2, lambda: [f"addi r{rd}, {self.val()}"]),
                (2, lambda: [f"cmpi r{ra}, {self.val()}"]),
                (8, lambda: [f"{r.choice(('mov', 'add', 'sub', 'and', 'or', 'xor'))} r{rd},"
                             f" r{rs}"]),
                (3, lambda: [f"{r.choice(('shl', 'shr'))} r{rd}"]),
                (3, lambda: [f"{r.choice(('cmp', 'test'))} r{ra}, r{rs}"]),
                (3, lambda: [f"{r.choice(('adc', 'sbc'))} r{rd}, r{rs}"]),
                (1, lambda: [f"cpc r{ra}, r{rs}"]),
                (2, lambda: [f"{r.choice(('rlc', 'rrc'))} r{rd}"]),
                (2, lambda: [f"par r{ra}" if r.random() < 0.4 else f"par r{ra}, r{rs}"]),
                (2, lambda: [f"{r.choice(('tgeth', 'tgetl'))} r{rd}"]),
                (3, lambda: [f"{r.choice(('low', 'high', 'rel'))} {r.choice(self.chip)}"]
                 if self.chip else ["nop"]),
                (3, lambda: [f"shout{r.choice(('', '.lsb'))}{r.choice(('', '.od'))} r{rd},"
                             f" {r.choice(self.chip)}"] if self.chip else ["nop"]),
                (3, lambda: [f"shin{r.choice(('', '.lsb'))} r{rd}, {r.randrange(8)}"]),
                (2, lambda: [f"{r.choice(('rdp', 'gpi'))} r{rd}"]),
                (2, lambda: [f"{r.choice(('wrp', 'gpo'))} r{rs}"]),
                (1, lambda: [f"ldi r{rd}, {r.randrange(256) & self.chip_mask}",
                             f"woe r{rd}"]),
                (5, lambda: [f"ld r{rd}, {self.addr_abs()}"]),
                (5, lambda: [f"st r{rs}, {self.addr_abs()}"]),
                (3, lambda: [f"ldi r{rd}, {self.addr_ind()}", f"ld r{self.reg(prot)}, [r{rd}]"]
                 if r.random() < 0.5 else [f"ld r{rd}, [r{ra}]"]),
                (3, lambda: [f"ldi r{rd}, {self.addr_ind()}", f"st r{rs}, [r{rd}]"]
                 if r.random() < 0.5 else [f"st r{rs}, [r{ra}]"]),
                (2, lambda: [f"ldi r{rd}, {r.randrange(256)}",
                             f"ldx r{self.reg(prot)}, {r.randrange(4)}:[r{rd}]"]),
                (2, lambda: [f"ldi r{rd}, {r.randrange(256)}",
                             f"stx r{rs}, {r.randrange(4)}:[r{rd}]"]),
                (3, lambda: [f"crc{r.choice(('', '.lsb'))} r{rs}, {r.randint(1, 8)}"]),
                (2, lambda: [f"{r.choice(('crcset', 'crcpoly'))} r{ra}, r{rs}"]),
                (2, lambda: [f"{r.choice(('crcgh', 'crcgl'))} r{rd}"]),
                (2, lambda: [f"rxb.nb r{rd}"]),
                (2, lambda: [f"txb.nb r{rs}"]),
                (2 if self.peer else 0, lambda: [f"rxp.nb r{rd}"]),
                (2 if self.peer else 0, lambda: [f"txp.nb r{rs}"]),
                (1, lambda: ["nop"]),
                (1, lambda: [f"pelsel {r.randrange(8)}, {r.randrange(2)}"]),
                (1, lambda: [r.choice(("rxwait", "capoff"))]),
                (1, lambda: [f"rxbytes r{rd}"]),
                (10 if self.tick else 0, lambda: self.tick_cfg(prot)),
                (5 if self.tick else 0, lambda: ["twait.f.nb"]),
                (3 if self.su else 0, lambda: [f"pbread{r.choice(('', '.nb'))} r{rd}, {r.choice(SU_READ)}"]),
                (2 if self.su else 0, lambda: [f"pbread.nb r{rd}, {r.choice(('RXD', 'SYNC'))}"]),
                (2 if self.su else 0, lambda: [f"pbwrite.nb {r.choice(('TXD', 'TXO'))}, r{rs}"]),
                (1 if self.su else 0, lambda: [f"ldi r{rd}, {r.randrange(4)}", f"pbwrite.nb RXW, r{rd}"]),
                (1 if self.su else 0, lambda: [f"pbwrite{r.choice(('', '.nb'))} FLAG, r{rs}"]),
            ]
            if self.isa3:
                choices += [
                    (3, lambda: [f"{r.choice(('low', 'high', 'rel'))}.h {r.choice(self.chip)}"]
                     if self.chip else ["nop"]),
                    (3, lambda: [f"shout{r.choice(('', '.lsb'))}{r.choice(('', '.od'))}.h r{rd},"
                                 f" {r.choice(self.chip)}"] if self.chip else ["nop"]),
                    (1, lambda: [f"wrp.h r{rs}"]),
                    (1, lambda: [f"ldi r{rd}, {r.randrange(256) & self.chip_mask}",
                                 f"woe.h r{rd}"]),
                    (3, lambda: [f"{r.choice(('evs', 'evc'))} {r.randint(4, 7)}"]),
                ]
            if blocking:
                choices += [
                    (6 if self.tick else 0, lambda: ["twait.f"] if r.random() < 0.5
                     else self.tick_restart(prot) + ["twait.f"]),
                    (1, lambda: [f"rxb r{rd}"]),
                    (2, lambda: [f"txb r{rs}"]),
                    (1, lambda: [f"waitp{'' if in_timer or r.random() < .6 else '.frz'} "
                                 f"{r.choice(self.ext)}, {r.randrange(2)}"]
                     if self.ext else ["nop"]),
                ]
            if not in_timer:
                choices += [
                    (1, lambda: [f"tset {r.choice((0, 1, 2, r.randrange(4096)))}"]),
                    (1, lambda: [f"tsetr r{ra}, r{rs}"]),
                    (1, lambda: [f"tpre {self.tpre_n()}"]),
                ]
            total = sum(w for w, _ in choices)
            pick = k * total
            for w, fn in choices:
                pick -= w
                if pick < 0:
                    out.extend(fn())
                    break

    # ---------------------------------------------------------------- blocks
    def b_seq(self, prot, in_timer=False):
        self.filler(self.rng.randint(1, 6), prot, in_timer)

    def b_skip(self, prot, in_timer=False, blocking=True):
        r = self.rng
        lab = self.label("s")
        if r.random() < 0.6:
            self.filler(1, prot, in_timer, blocking=False)
            if r.random() < 0.5:
                self.emit(f"{r.choice(('cmp', 'test'))} r{r.randrange(8)}, r{r.randrange(8)}")
            else:
                self.emit(f"cmpi r{r.randrange(8)}, {self.val()}")
        self.emit(f"{r.choice(('jz', 'jnz', 'jc', 'jnc', 'jz', 'jnz', 'jc', 'jnc', 'jmp'))} {lab}")
        self.filler(r.randint(1, 4), prot, in_timer, blocking=blocking)
        self.emit(f"{lab}:")

    def b_poll(self, prot):
        """A short loop of non-blocking FIFO and shared memory accesses, so that both harts
        meet on the FIFOs and the hot bytes in neighbouring clocks. Half of the loops wait
        first (a timer period), so host bytes pile up in the input FIFO and both harts can
        take one each in neighbouring clocks."""
        r = self.rng
        rc = self.reg(prot)
        prot = tuple(prot) + (rc,)
        lab = self.label("p")
        pause = r.random() < 0.5
        if pause:
            self.emit(f"tset {r.randint(40, 200)}", "twait")
        self.emit(f"ldi r{rc}, {r.randint(2, 20)}", f"{lab}:")
        for _ in range(r.randint(1, 3)):
            x = self.reg(prot)
            if pause:
                self.emit(f"rxb.nb r{x}")
            else:
                self.emit(r.choice((f"rxb.nb r{x}", f"rxb.nb r{x}", f"txb.nb r{x}",
                                    f"ld r{x}, {self.hot[0]}", f"st r{x}, {self.hot[0]}")))
        self.emit(f"djnz r{rc}, {lab}")

    def b_race(self, prot):
        """Two-core runs (peer): a loop of general-output and launcher-reference writes, so
        that writes of both cores meet in one clock (core 0's write wins)."""
        r = self.rng
        rc = self.reg(prot)
        prot = tuple(prot) + (rc,)
        rv = self.reg(prot)
        lab = self.label("g")
        self.emit(f"ldi r{rc}, {r.randint(16, 64)}", f"ldi r{rv}, {self.val()}", f"{lab}:")
        for _ in range(r.randint(1, 3)):
            self.emit(r.choice((f"gpo r{rv}", f"gpo r{rv}", f"pelsel {r.randrange(8)}, {r.randrange(2)}")),
                      f"addi r{rv}, {r.randrange(1, 256)}")
        self.emit(f"djnz r{rc}, {lab}")

    def b_dly(self, prot):
        """Two-core runs (peer): a loop of delay line register writes and reads (branch int5
        part D1), on two of the eight registers so that writes of both cores meet on one
        register in one clock (core 0's write wins) and a read meets the other core's
        write. The byte written is the loop counter (64 or less: the enable bit is 0), so
        the pins keep the timing the model has."""
        r = self.rng
        rc = self.reg(prot)
        prot = tuple(prot) + (rc,)
        rv = self.reg(prot)
        rt = self.reg(prot + (rv,))
        lab = self.label("d")
        self.emit(f"ldi r{rc}, {r.randint(16, 64)}", f"ldi r{rv}, {self.val()}", f"{lab}:")
        for _ in range(r.randint(1, 3)):
            sel = r.choice((1, 6))
            k = r.random()
            if k < 0.6:
                self.emit(f"dlyw {sel}, r{rc}")
            elif k < 0.8:
                self.emit(f"dlyr r{rt}, {sel}", f"add r{rv}, r{rt}")
            elif k < 0.85:
                self.emit(f"dlyr.cal r{rt}", f"xor r{rv}, r{rt}")
            else:
                self.emit(f"pelper r{rt}, {r.choice(('frac', 'int', 'hi'))}", f"xor r{rv}, r{rt}")
        self.emit(f"djnz r{rc}, {lab}")

    def b_su(self, prot):
        """Configure the shift unit and move a few words (int7). Every pin it may drive (data
        lanes, clock pin) is a chip pin; the external clock and select pins of the device mode
        are toggling ext pins when there are any."""
        r = self.rng
        if not self.chip:
            return
        ra = self.reg(prot)
        rb = self.reg(tuple(prot) + (ra,))
        mode = r.choice((0, 0, 1, 1, 2, 3))
        en = r.random() < 0.85
        chip = set(self.chip)
        opts = []
        for field, n in ((0, 1), (1, 2), (2, 4), (3, 4)):
            for txp in range(8):
                if {(txp + j) % 8 for j in range(n)} <= chip:
                    opts.append((field, txp, n))
        field, txp, n = r.choice(opts)
        if mode == 1:   # table mode: lanes 1 is a differential pair (two pins)
            field = 1 if n >= 2 else 0
        lanes = {(txp + j) % 8 for j in range(n if mode != 1 or field else 1)}
        free = sorted(chip - lanes)
        if mode == 2 and self.ext:
            ckp, ckoe = r.choice(self.ext), 0
        elif free:
            ckp, ckoe = r.choice(free), r.randrange(2)
        else:
            ckp, ckoe = r.randrange(8), 0
        selp = r.choice(self.ext) if self.ext else r.randrange(8)
        sel_en = r.randrange(2) if self.ext else 0
        # The pins, the unit length and the segment lengths always (a word then takes at most
        # 8 x 2 x 4 x 5 clocks); the others are left as they are now and then.
        # CLKC bits 1 and 0 (half-clock units, fine taps; int9_line) are outside the ISS model
        # until it is extended (plan 9, (A)): drawn 0 here, as test_su_model does. LEN bit 7
        # (page 1 of sel 24..28, G5 edge timing) likewise: drawn 0, the model has page 0 only
        cfg = [("CLKC", r.randrange(256) & ~0x03),
               ("DIVK", r.randrange(8)), ("DIVM", r.randrange(12)),
               ("LVL", r.randrange(256)), ("LEN", r.randrange(128)),
               ("STUF", r.choice((0, 0, (r.randrange(4) << 6) | (r.randrange(4) << 4) | r.randint(2, 6)))),
               ("SMP", r.randrange(256))]
        r.shuffle(cfg)
        cfg = cfg[:r.randint(2, len(cfg))]
        cfg += [("PINS", (txp << 4) | r.randrange(8)),
                ("PIN2", (sel_en << 7) | (selp << 4) | (ckoe << 3) | ckp),
                ("DIVI", r.randint(1, 4)), ("DIVH", 0),
                ("W00", r.randint(1, 4)), ("W01", r.randint(1, 4)),
                ("W10", r.randint(1, 4)), ("W11", r.randint(1, 4))]
        cfg.append(("CTRL", (en << 7) | (mode << 5) | (field << 3) | r.randrange(8)))
        for sel, v in cfg:
            self.emit(f"ldi r{ra}, {v}", f"pbwrite{'.nb' if r.random() < 0.2 else ''} {sel}, r{ra}")
        master = en and mode in (0, 1)
        for _ in range(r.randint(1, 5)):
            k = r.random()
            if master and k < 0.35:
                self.emit(f"ldi r{ra}, {self.val()}", f"pbwrite {r.choice(('TXD', 'TXO'))}, r{ra}")
            elif master and k < 0.5:
                # a full-duplex word always brings an RX word (or the FIFO is full already)
                self.emit(f"ldi r{ra}, {self.val()}", "pbwrite TXD, r%d" % ra, f"pbread r{rb}, RXD")
            elif master and k < 0.6:
                self.emit(f"ldi r{ra}, {r.randrange(3)}", f"pbwrite RXW, r{ra}")
            elif master and k < 0.7:
                self.emit(f"pbread r{rb}, SYNC")
            elif master and k < 0.78:
                # three or four pushes back to back: the FIFO fills and a push waits
                self.emit(f"ldi r{ra}, {self.val()}", *[f"pbwrite TXO, r{ra}"] * r.randint(3, 4))
            elif k < 0.85:
                self.emit(f"ldi r{ra}, {self.val()}", f"pbwrite.nb {r.choice(('TXD', 'TXO'))}, r{ra}")
            else:
                self.emit(f"pbread.nb r{rb}, {r.choice(('RXD', 'RXD', 'STAT', 'FLAG', 'SYNC'))}")
        k = r.random()
        if k < 0.15:
            self.emit(f"ldi r{ra}, {r.randint(1, 3)}", f"pbwrite CMD, r{ra}")
        elif k < 0.3:
            self.emit(f"ldi r{ra}, 0", f"pbwrite CTRL, r{ra}")

    def b_loop(self, prot, depth=0, timer=False, in_timer=False):
        """djnz loop; timer: tset before it and a twait at the end of each pass.
        in_timer: an enclosing timer loop needs its period kept, as for timer."""
        r = self.rng
        in_timer = in_timer or timer
        rc = self.reg(prot)
        prot = tuple(prot) + (rc,)
        lab = self.label("l")
        n = r.choice((1, 2, 3, 4, 5))
        body = r.randint(1, 4)
        blocking = r.random() < 0.3 and not in_timer
        long = not in_timer and depth == 0 and r.random() < 0.1
        if long:
            n, body, blocking = 0, r.randint(1, 3), False  # 256 passes of a short body
        if timer:
            self.emit(f"tset {r.randint(1, 30)}")
        self.emit(f"ldi r{rc}, {n}", f"{lab}:")
        self.filler(body, prot, in_timer=in_timer, blocking=blocking)
        if depth == 0 and not long and r.random() < 0.2:
            self.b_loop(prot, depth + 1, in_timer=in_timer)
        elif r.random() < 0.3:
            self.b_skip(prot, in_timer=in_timer, blocking=blocking)
        if timer:
            self.emit("twait")
        self.emit(f"djnz r{rc}, {lab}")

    def b_timer(self, prot):
        r = self.rng
        p = r.choice((0, 1, 2, 3, r.randint(1, 40), r.randint(1, 40)))
        if r.random() < 0.7:
            self.emit(f"tset {p}")
        else:
            ra, rb = self.reg(prot), self.reg(prot)
            if ra == rb:
                p = 0  # tsetr ra, ra: 0x0000 or 0x0101 and up; keep it small
                self.emit(f"ldi r{ra}, 0")
            else:
                self.emit(f"ldi r{ra}, 0", f"ldi r{rb}, {p}")
            self.emit(f"tsetr r{ra}, r{rb}")
        for _ in range(r.randint(1, 3)):
            self.filler(r.randint(0, 4), prot, in_timer=True)
            if self.isa3 and self.chip and r.random() < 0.4:
                self.emit(f"twait.t {r.choice(self.chip)}")
            else:
                self.emit("twait")
        if r.random() < 0.5:
            self.emit(f"tgeth r{self.reg(prot)}", f"tgetl r{self.reg(prot)}")

    def b_waitto(self, prot):
        r = self.rng
        pin = r.choice(self.ext) if self.ext and r.random() < 0.6 else r.randrange(8)
        self.emit(f"tset {r.randint(0, 40)}")
        if r.random() < 0.3:
            self.filler(r.randint(1, 3), prot, in_timer=True, blocking=False)
        self.emit(f"waitp.to{'.frz' if r.random() < 0.4 else ''} {pin}, {r.randrange(2)}")
        if r.random() < 0.5:
            lab = self.label("t")
            self.emit(f"{r.choice(('jz', 'jnz'))} {lab}")
            self.filler(r.randint(1, 3), prot)
            self.emit(f"{lab}:")
        self.emit(f"tgeth r{self.reg(prot)}", f"tgetl r{self.reg(prot)}")

    def b_waitm(self, prot):
        """waitm on a mask and a pattern with a timeout, or waitm.ne on one toggling ext pin
        (it always ends); then a branch on Z."""
        r = self.rng
        ra, rb = self.reg(prot), self.reg(prot)
        if ra == rb:
            return
        if self.ext and r.random() < 0.4:
            self.emit(f"ldi r{ra}, {1 << r.choice(self.ext)}", f"ldi r{rb}, {r.randrange(256)}",
                      f"waitm.ne r{ra}, r{rb}")
            return
        self.emit(f"ldi r{ra}, {r.randrange(256)}", f"ldi r{rb}, {r.randrange(256)}",
                  f"tset {r.randint(0, 40)}",
                  f"waitm{r.choice(('', '.ne'))}.to{'.frz' if r.random() < 0.3 else ''} r{ra}, r{rb}")
        lab = self.label("m")
        self.emit(f"{r.choice(('jz', 'jnz'))} {lab}")
        self.filler(r.randint(1, 2), prot, blocking=False)
        self.emit(f"{lab}:")

    def b_waite(self, prot):
        """waite on a mask of events with a timeout; sometimes a flag is set just before."""
        r = self.rng
        ra = self.reg(prot)
        if r.random() < 0.4:
            self.emit(f"{r.choice(('evs', 'evc'))} {r.randint(4, 7)}")
        self.emit(f"ldi r{ra}, {r.choice((r.randrange(256), 0xF0, 0x0E, 1 << r.randint(1, 7)))}",
                  f"tset {r.randint(0, 40)}",
                  f"waite.to{'.frz' if r.random() < 0.3 else ''} r{ra}")
        lab = self.label("e")
        self.emit(f"{r.choice(('jz', 'jnz'))} {lab}")
        self.filler(r.randint(1, 2), prot, blocking=False)
        self.emit(f"{lab}:")

    def b_frz(self, prot):
        """waitp.frz on a toggling pin, then read the frozen timer twice."""
        if not self.ext:
            return
        r = self.rng
        self.emit(f"tset {r.randint(50, 4095)}", f"waitp{r.choice(('', '.to'))}.frz"
                  f" {r.choice(self.ext)}, {r.randrange(2)}")
        self.filler(r.randint(0, 2), prot, in_timer=True, blocking=False)
        self.emit(f"tgetl r{self.reg(prot)}", f"tgeth r{self.reg(prot)}")

    def b_waitp2(self, prot):
        """waitp2 on two pins: without .to one of the two is a toggling ext pin, so it always
        ends; with .to after a short period. Then a branch on C (the pin that woke it)."""
        r = self.rng
        to = not self.ext or r.random() < 0.4
        frz = r.random() < 0.25
        pins = [r.choice(self.ext) if self.ext and r.random() < 0.7 else r.randrange(8)
                for _ in range(2)]
        if not to:
            pins[r.randrange(2)] = r.choice(self.ext)
        if to:
            self.emit(f"tset {r.randint(0, 40)}")
        elif frz:
            self.emit(f"tset {r.randint(50, 4095)}")
        sfx = (".to" if to else "") + (".frz" if frz else "")
        self.emit(f"waitp2{sfx} {pins[0]}, {r.randrange(2)}, {pins[1]}, {r.randrange(2)}")
        lab = self.label("w")
        self.emit(f"{r.choice(('jc', 'jnc'))} {lab}")
        self.filler(r.randint(1, 2), prot, blocking=False)
        self.emit(f"{lab}:")
        if frz:
            self.emit(f"tgetl r{self.reg(prot)}")

    def b_jtab(self, prot):
        """A jump table: jtab on an index of 0 to N-1 (N = 2, 4 or 8), N jmp entries to
        forward cases, each case a few instructions and a jmp to the common end."""
        r = self.rng
        n = r.choice((2, 4, 8))
        ri = self.reg(prot)
        rm = self.reg(tuple(prot) + (ri,))
        cases = [self.label("c") for _ in range(n)]
        end = self.label("e")
        self.emit(f"ldi r{ri}, {self.val()}", f"ldi r{rm}, {n - 1}", f"and r{ri}, r{rm}",
                  f"jtab r{ri}")
        self.emit(*[f"jmp {c}" for c in cases])
        for c in cases:
            self.emit(f"{c}:")
            self.filler(r.randint(0, 2), prot, blocking=False)
            self.emit(f"jmp {end}")
        self.emit(f"{end}:")

    def b_tpre(self, prot):
        """A prescaled timer: tpre n, a short period, twaits (some late), a read, back to 1."""
        r = self.rng
        self.emit(f"tpre {self.tpre_n()}", f"tset {r.randint(1, 6)}")
        for _ in range(r.randint(1, 3)):
            self.filler(r.randint(0, 6), prot, in_timer=True, blocking=False)
            self.emit("twait")
        self.emit(f"tgetl r{self.reg(prot)}")
        if r.random() < 0.5:
            self.emit(f"tset {r.randint(0, 8)}", f"waitp.to {r.randrange(8)}, {r.randrange(2)}")
        if r.random() < 0.7:
            self.emit("tpre 0")

    def b_shared_pin(self, prot):
        """Drive one chip pin for a while and let go: with the other hart doing the same on
        the shared chip pins, the two harts' drives meet on one pin (wired AND)."""
        if not self.chip:
            return
        r = self.rng
        pin = r.choice(self.chip)
        self.emit(f"{r.choice(('low', 'high', 'low'))} {pin}")
        self.filler(r.randint(1, 6), prot, blocking=False)
        self.emit(f"rdp r{self.reg(prot)}", f"{r.choice(('rel', 'rel', 'high', 'low'))} {pin}")

    def b_call(self, prot):
        lab = self.label("sub")
        self.emit(f"call {lab}")
        body = [f"{lab}:"]
        self.filler(self.rng.randint(1, 4), (), out=body)
        body.append("ret")
        # In a far layout some subroutines sit in the other segment: the assembler makes
        # the call an lcall, and ret comes back across the segments.
        (self.far if self.far_ok and self.rng.random() < 0.5 else self.subs).extend(body)

    def b_far(self, prot):
        """A block in the other segment, reached and left by ljmp."""
        if not self.far_ok:
            return self.b_seq(prot)
        there, back = self.label("far"), self.label("back")
        self.emit(f"ljmp {there}", f"{back}:")
        body = [f"{there}:"]
        self.filler(self.rng.randint(1, 4), prot, out=body)
        body.append(f"ljmp {back}")
        self.far.extend(body)

    def b_flags(self, prot):
        """Operand pairs at the flag corners: equal, x+y=256, 0x80 shifts, 0 and 1. For the
        instructions that read C: C set or cleared first, and pairs where the carry in
        decides a zero result (x+y+1 = 256, x-y-1 = 0, and 0-0xFF-1 with a borrow)."""
        r = self.rng
        a = self.reg(prot)
        b = self.reg(tuple(prot) + (a,))
        x = r.choice(VALUES)
        y = r.choice((x, (256 - x) & 0xFF, 0, 1, 0x80, 0xFF))
        op = r.choice(("add", "sub", "cmp", "and", "or", "xor", "mov", "test", "adc", "sbc",
                       "cpc", "par"))
        if op in ("adc", "sbc", "cpc"):
            k = r.random()
            if k < 0.25:
                y = (255 - x) & 0xFF if op == "adc" else (x - 1) & 0xFF
            elif k < 0.45 and op != "adc":
                x, y = 0, 0xFF
        self.emit(f"ldi r{a}, {x}", f"ldi r{b}, {y}")
        if op in ("adc", "sbc", "cpc"):
            # C in on purpose: cmpi with 0 clears it, with 0xFF sets it unless x is 0xFF
            self.emit(f"cmpi r{a}, {r.choice((0, 0xFF))}")
        self.emit(f"{op} r{a}, r{b}")
        if r.random() < 0.5:
            self.emit(f"{r.choice(('shl', 'shr', 'rlc', 'rrc'))} r{a}")
        if r.random() < 0.5:
            self.emit(f"{r.choice(('addi', 'cmpi'))} r{b}, {r.choice((x, (256 - x) & 0xFF, 0))}")

    def body(self, nblocks):
        r = self.rng
        kinds = [(5, self.b_seq), (4, self.b_skip), (3, self.b_loop), (3, self.b_timer),
                 (2, lambda p: self.b_loop(p, timer=True)), (2, self.b_waitto),
                 (1, self.b_frz), (2, self.b_call), (3, self.b_flags), (4, self.b_poll),
                 (2, self.b_jtab), (2, self.b_tpre), (2, self.b_shared_pin),
                 (2, self.b_waitp2), (2, self.b_far), (6 if self.peer else 0, self.b_race),
                 (6 if self.peer else 0, self.b_dly),
                 (4 if self.isa3 else 0, self.b_waitm), (4 if self.isa3 else 0, self.b_waite),
                 (6 if self.su else 0, self.b_su)]
        total = sum(w for w, _ in kinds)
        for _ in range(nblocks):
            pick = r.random() * total
            for w, fn in kinds:
                pick -= w
                if pick < 0:
                    fn(())
                    break


def generate(seed, harts=None, max_words=480, peer=False, pins=None, isa3=False, tick=False,
             su=False):
    """Return a Program for this seed (one or two harts, always ending in halt). peer:
    also rxp.nb/txp.nb (a program for one core of a two-core run); pins: (chip, ext) to
    share the pin roles with the program of the other core; isa3: also the instructions of
    branch int6 (waitm, waite, evs, evc, .h pin writes, twait.t); tick: also the tick
    generator instructions (int6); su: also the shift unit (int7)."""
    rng = random.Random(seed * 7919 + 1)
    while True:
        h = harts if harts is not None else rng.choice((1, 2, 3, 3, 3, 3))
        chip = rng.randrange(256)
        ext = rng.randrange(256) & ~chip
        if pins is not None:
            chip, ext = pins
        hot = [rng.randrange(256) for _ in range(3)] + [rng.randrange(32)]
        hot[0] = rng.randrange(128)
        text = []
        gens = []
        # Far layout (one seed in three): hart 1 at word 512, and each hart's far code in
        # the other hart's segment.
        far = rng.random() < 0.33
        for hid in (0, 1):
            g = _HartGen(rng, hid, chip, ext, hot, peer, isa3, tick, su)
            g.far_ok = far
            if (h >> hid) & 1:
                g.body(rng.randint(3, 10))
            g.emit("halt")
            gens.append(g)
        if far:
            text = (["; hart 0"] + gens[0].lines + gens[0].subs + gens[1].far + [".org 512", "hart1:"]
                    + gens[1].lines + gens[1].subs + gens[0].far)
        else:
            text = ["; hart 0"] + gens[0].lines + gens[0].subs + ["hart1:"] + gens[1].lines \
                + gens[1].subs
        src = "\n".join(line if line.endswith(":") or line.startswith(";") else "        " + line
                        for line in text) + "\n"
        try:
            words, labels = peasm.assemble(src)
        except peasm.AsmError:
            continue  # e.g. a segment overflowing into the next one
        if len(words) > (512 + max_words if far else max_words):
            continue
        stim = {
            # every ext pin toggles, so a waitp without .to on it always ends
            "ext_toggle": [rng.choice((0.01, 0.03, 0.08, 0.2)) for _ in range(8)],
            "gpi_toggle": rng.choice((0.0, 0.01, 0.05)),
            "push_gap": rng.choice((0, 50, 200, 800)),
            "read_gap": rng.choice((0, 50, 200, 800)),
            "push_burst": rng.randint(1, 4),
        }
        return Program(seed, src, words, labels, labels["hart1"], h, chip, ext, stim)


def _check(n, show):
    """Run seeds 0..n-1 in the model alone (SoftEnv stimulus): every program must halt."""
    import time
    from .cov import Coverage
    from .env import SoftEnv
    from .machine import Machine
    cov, t0, clocks = Coverage(), time.time(), []
    for seed in range(n):
        p = generate(seed)
        m = Machine(p.words, start1=p.start1, cov=cov)
        if not m.run(500_000, SoftEnv(p), run_bits=p.harts):
            raise SystemExit(f"seed {seed}: no halt\n{p.text}")
        clocks.append(m.clock)
    print(f"{n} programs halted, {sum(clocks) / n:.0f} clocks mean, {max(clocks)} max, "
          f"{time.time() - t0:.1f} s; model-only coverage {cov.summary()}, missing "
          f"{cov.missing()} (pause/soft reset bins come from the test bench's host)")
    if show is not None:
        print(generate(show).text)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="check that generated programs halt")
    ap.add_argument("--check", type=int, default=1000, help="number of seeds")
    ap.add_argument("--show", type=int, help="print the program of this seed")
    a = ap.parse_args()
    _check(a.check, a.show)
