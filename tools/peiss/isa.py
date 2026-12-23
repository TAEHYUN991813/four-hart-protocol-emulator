# 프로토콜 에뮬레이터 코어의 명령을 디코드 표와 hart 별 의미 함수로 정의하는 참조 모델 명령 집합
"""Instruction set of the protocol emulator core, as a decode table.

Every instruction is one row: name, mask, match, operand fields, semantic function and an
assembly format. A word is decoded by the first row whose (word & mask) == match. To add an
instruction, add a row (and its semantic function); nothing else in the model changes.

The rows follow the encodings of tools/peasm.py (the assembler is the source of truth for
the bits) and only accept what the assembler can emit; any other word is IllegalInstruction.

Semantics follow docs/architecture.md. Where the documents are silent, the choice made here
is marked "CHOICE" with the evidence used (firmware comments, existing tests); docs/iss.md
lists them all. A semantic function gets (m, h, *operands): m is the Machine, h the Hart.
It returns None when the instruction completes, or a stall cause (a string) when it must be
retried in the hart's next tick. A stalling function must not change any state; the machine
then only lets the timer count.
"""
from collections import namedtuple

Row = namedtuple("Row", "name mask match fields fn fmt group")


class IllegalInstruction(Exception):
    pass


class NotModeled(Exception):
    """The instruction starts a peripheral that the model does not cover."""


# ---------------------------------------------------------------- semantic functions
# Flags: Z and C per hart. "Z from result" = Z is 1 when the 8-bit result is 0.

def _ldi(m, h, rd, imm):
    h.r[rd] = imm  # CHOICE: flags unchanged (docs only call ldi an immediate)


def _addi(m, h, rd, imm):
    s = h.r[rd] + imm
    h.r[rd] = s & 0xFF
    h.z = (s & 0xFF) == 0
    h.c = s > 0xFF  # carry out: test.py "addi r0, 100 ; 44 with carry", then jnc


def _cmpi(m, h, rd, imm):
    a = h.r[rd]
    h.z = a == imm
    h.c = a < imm  # C = borrow: i2c_master_gen.pe "cmpi r0, 3 / jnc other ; 3 and up"


def _alu(op):
    def fn(m, h, rd, rs):
        a, b = h.r[rd], h.r[rs]
        if op == "mov":
            v = b
        elif op == "add":
            v = a + b
            h.c = v > 0xFF
        elif op == "sub":
            v = a - b
            h.c = a < b  # borrow, as cmp/cmpi
        elif op == "and":
            v = a & b
        elif op == "or":
            v = a | b
        else:
            v = a ^ b
        v &= 0xFF
        h.r[rd] = v
        h.z = v == 0  # CHOICE: every ALU result sets Z (mov too); and/or/xor/mov keep C
    return fn


def _shl(m, h, rd):
    a = h.r[rd]
    h.c = a >> 7  # spi_master_gen.pe "shl r7 ; C = FILL"
    v = (a << 1) & 0xFF
    h.r[rd] = v
    h.z = v == 0


def _shr(m, h, rd):
    a = h.r[rd]
    h.c = a & 1  # spi_master_gen.pe "shr r0 ; C = CPHA"
    v = a >> 1
    h.r[rd] = v
    h.z = v == 0  # i2c_target.pe "shr r3 ; Z: address matches"


def _cmp(m, h, ra, rb):
    a, b = h.r[ra], h.r[rb]
    h.z = a == b
    h.c = a < b


def _test(m, h, ra, rb):
    h.z = (h.r[ra] & h.r[rb]) == 0  # CHOICE: C unchanged, like and


# Extended ALU (bit 4): carry in for add/sub, rotate through C, parity into C.
def _adc(m, h, rd, rs):
    v = h.r[rd] + h.r[rs] + h.c
    h.c = v > 0xFF
    h.r[rd] = v & 0xFF
    h.z = (v & 0xFF) == 0


def _sbc_flags(h, a, b):
    v = a - b - h.c
    h.c = v < 0  # borrow, as sub
    h.z = (v & 0xFF) == 0
    return v & 0xFF


def _sbc(m, h, rd, rs):
    h.r[rd] = _sbc_flags(h, h.r[rd], h.r[rs])


def _cpc(m, h, ra, rb):
    _sbc_flags(h, h.r[ra], h.r[rb])


def _rlc(m, h, rd):
    a = h.r[rd]
    v = ((a << 1) & 0xFF) | h.c
    h.c = a >> 7
    h.r[rd] = v
    h.z = v == 0


def _rrc(m, h, rd):
    a = h.r[rd]
    v = (h.c << 7) | (a >> 1)
    h.c = a & 1
    h.r[rd] = v
    h.z = v == 0


def _par(m, h, ra, rb):
    v = h.r[ra] & h.r[rb]
    h.z = v == 0
    h.c = bin(v).count("1") & 1  # 1: odd number of ones


# Program memory of 1024 words since branch int5, in two segments of 512 (PC bit 9): the
# sequential step, the near branches (9-bit targets), jtab and djnz stay in the segment
# of the instruction; ljmp and lcall reach any word, ret returns to a 10-bit address.
def _seg(h, word):
    return (h.pc & 0x200) | (word & 0x1FF)


def _jtab(m, h, rs):
    h.npc = _seg(h, h.pc + 1 + h.r[rs])  # the word after jtab plus rs, in the segment


def _branch(cond):
    def fn(m, h, target):
        if cond == "jmp":
            take = True
        elif cond == "jz":
            take = h.z
        elif cond == "jnz":
            take = not h.z
        elif cond == "jc":
            take = h.c
        else:
            take = not h.c
        if take:
            h.npc = _seg(h, target)
        m.outcome = "taken" if take else "not"
    return fn


def _call(m, h, target):
    h.lr = h.npc  # one level: the return address is the word after the call
    h.npc = _seg(h, target)


def _ljmp(m, h, target):
    h.npc = target


def _lcall(m, h, target):
    h.lr = h.npc
    h.npc = target


def _ret(m, h):
    h.npc = h.lr


def _djnz(m, h, rd, target):
    v = (h.r[rd] - 1) & 0xFF
    h.r[rd] = v
    take = v != 0  # CHOICE: flags unchanged
    if take:
        h.npc = _seg(h, target)
    m.outcome = "taken" if take else "not"


# Pins. Each hart writes its own output and enable bits; the pins are the wired AND of
# both harts (Machine.pin_out, pin_oe; docs/dual_role.md). Push-pull: out = bit, oe = 1.
# Open drain (.od, and rel which the assembler encodes as the open-drain form of high):
# out = 0, oe = !bit, so 1 releases the line to its pull-up.
def _drive(h, mask, bit, od):
    if od:
        h.out &= ~mask & 0xFF
        if bit:
            h.oe &= ~mask & 0xFF
        else:
            h.oe |= mask
    else:
        if bit:
            h.out |= mask
        else:
            h.out &= ~mask & 0xFF
        h.oe |= mask


# .h on a pin write (branch int6, docs/isa3.md): the hart's own pair takes the new values
# one clock later, in the other hart's clock (Machine._edge applies Hart.hp there).
# pin_arg: the argument that holds the pin of a one-pin form (low, high, rel, shout), which
# lands that pin; None for wrp and woe, which land only the bits they change (RTL hp*_mo,
# hp*_me). The model has no launch (PEL), so the two masks differ only when something else
# writes the pair between the clocks.
def _half(fn, pin_arg=None):
    def g(m, h, *args):
        out, oe = h.out, h.oe
        fn(m, h, *args)
        if pin_arg is None:
            mo, me = h.out ^ out, h.oe ^ oe
        else:
            mo = me = 1 << args[pin_arg]
        h.hp = (h.out, h.oe, mo, me)
        h.out, h.oe = out, oe
    return g


def _low(m, h, pin):
    _drive(h, 1 << pin, 0, False)


def _high(m, h, pin):
    _drive(h, 1 << pin, 1, False)


def _rel(m, h, pin):
    _drive(h, 1 << pin, 1, True)  # CHOICE: out bit cleared too (open-drain form)


def _shout(lsb, od):
    def fn(m, h, rd, pin):
        a = h.r[rd]
        if lsb:
            bit = a & 1
            h.r[rd] = (a >> 1) | (bit << 7)
        else:
            bit = a >> 7
            h.r[rd] = ((a << 1) & 0xFF) | bit
        _drive(h, 1 << pin, bit, od)
    return fn


def _shin(lsb):
    def fn(m, h, rd, pin):
        p = (m.pins_s >> pin) & 1
        a = h.r[rd]
        h.r[rd] = (p << 7) | (a >> 1) if lsb else ((a << 1) & 0xFF) | p
        h.z = p == 0  # "Z=1 if the pin is low"; C unchanged
    return fn


def _rdp(m, h, rd):
    h.r[rd] = m.pins_s


def _wrp(m, h, rd):
    h.out = h.r[rd]


def _woe(m, h, rd):
    h.oe = h.r[rd]


def _gpo(m, h, rd):
    m.gpo = h.r[rd] & 0x3F  # uo[2:7]: six general outputs
    m.wr_gpo = m.gpo        # a core 0 write wins over core 1's in the same clock (Chip)


def _gpi(m, h, rd):
    h.r[rd] = m.gpi_s  # ui[3:7]: five general inputs, zero extended


# Timer. A down counter per hart; tset/tsetr load it and the period. In every tick the hart
# runs (stalled or not) the instruction reads the count and the count then drops by one,
# unless it is 0 or frozen. "Each twait ends exactly P ticks after the previous one": with
# tset at tick t, the twait at t+P reads P-(P-1) = 1, so a period has ended when the count
# is 1 or less, and a count of 0 means it ended at least one tick before (late).
# With tpre n the count drops only in the last tick of each unit of 2^n ticks (Hart.ptick),
# and a period ends only there; tset, tsetr and tpre restart the unit.
def _timer_ended(h):
    return h.tmr <= 1 and h.ptick()


def _twait(m, h):
    if not _timer_ended(h):
        return "twait"
    if h.tmr == 0:
        h.late = True
        m.outcome = "late"
    else:
        m.outcome = "ontime"
    h.ntmr = h.per  # the next period starts in this tick


def _twait_t(m, h, pin):
    """twait.t pin: twait, and the hart's output bit pin toggles in the tick the period ends."""
    if _twait(m, h) is not None:
        return "twait"
    h.out ^= 1 << pin


def _tset(m, h, imm):
    h.ntmr = h.per = imm
    h.frz = False
    h.npre = 0


def _tsetr(m, h, ra, rb):
    v = (h.r[ra] << 8) | h.r[rb]
    h.ntmr = h.per = v
    h.frz = False  # CHOICE: tsetr also unfreezes (autobaud.pe relies on it after waitp.frz)
    h.npre = 0


def _tpre(m, h, n):
    h.psc = n  # timer unit 2^n ticks from the next tick on
    h.npre = 0


def _tgeth(m, h, rd):
    h.r[rd] = h.tmr >> 8


def _tgetl(m, h, rd):
    h.r[rd] = h.tmr & 0xFF


def _waitp(to, frz):
    def fn(m, h, pin, level):
        if ((m.pins_s >> pin) & 1) == level:
            if frz:
                h.frz = True  # CHOICE: the match tick itself still counts
            if to:
                h.z = False  # autobaud.pe "waitp.to RX, 0 / jz idle2" needs Z=0 on a match
            m.outcome = "match"
            return None
        if to and _timer_ended(h):
            h.z = True  # "gives up when the timer ends and sets Z"
            m.outcome = "timeout"
            return None
        return "waitp"
    return fn


def _wait_more(to, frz, hit, name):
    def fn(m, h, *args):
        if hit(m, h, *args):
            if frz:
                h.frz = True
            if to:
                h.z = False
            m.outcome = "match"
            return None
        if to and _timer_ended(h):
            h.z = True
            m.outcome = "timeout"
            return None
        return name
    return fn


def _waitm_hit(m, h, ra, rb, ne):
    """waitm ra, rb: (pins & ra) == (rb & ra); waitm.ne: until they differ."""
    return ((m.pins_s & h.r[ra]) == (h.r[rb] & h.r[ra])) != bool(ne)


def _waite_hit(m, h, ra):
    """waite ra: one of the events in ra. 7 to 4 the core's event flags, 3 the end of this
    hart's timer period, 2 room in the host output FIFO, 1 a byte in the host input FIFO."""
    ev = (m.evf << 4) | (_timer_ended(h) << 3) | ((len(m.out_fifo) < 4) << 2) | (bool(m.in_fifo) << 1)
    return (ev & h.r[ra]) != 0


def _evs(m, h, n):
    if n >= 4:
        m.evf |= 1 << (n - 4)


def _evc(m, h, n):
    if n >= 4:
        m.evf &= ~(1 << (n - 4)) & 0xF


def _waitp2(to, frz):
    """waitp2 pin_a, level_a, pin_b, level_b: ends when either pin is at its level; C = 1
    when pin b is (also when pin a is too), 0 when only pin a is or on a timeout. Z, .to
    and .frz as for waitp."""
    def fn(m, h, pa, la, pb, lb):
        ma = ((m.pins_s >> pa) & 1) == la
        mb = ((m.pins_s >> pb) & 1) == lb
        if ma or mb:
            if frz:
                h.frz = True
            if to:
                h.z = False
            h.c = mb
            m.outcome = "ab" if ma and mb else ("b" if mb else "a")
            return None
        if to and _timer_ended(h):
            h.z = True
            h.c = False
            m.outcome = "timeout"
            return None
        return "waitp2"
    return fn


# Host FIFOs, four bytes each, shared by both harts.
def _rxb(nb):
    def fn(m, h, rd):
        if m.in_fifo:
            h.r[rd] = m.in_fifo.popleft()
            h.z = False  # CHOICE: Z=0 whenever a byte moves, with or without .nb
            m.outcome = "got"
            return None
        if nb:
            h.z = True
            m.outcome = "empty"
            return None
        return "rxb"
    return fn


def _txb(nb):
    def fn(m, h, rs):
        if len(m.out_fifo) < 4:
            m.out_fifo.append(h.r[rs])
            m.pushed.append((m.clock, h.id, h.r[rs]))
            h.z = False
            m.outcome = "sent"
            return None
        if nb:
            h.z = True
            m.outcome = "full"
            return None
        return "txb"
    return fn


# Peer FIFOs between the two cores (branch int5): rxp/txp are rxb/txb on them. The other
# core's push of the same edge is not seen yet (Machine.peer_* hold the counts from before
# the edge, and pushes land after both cores executed), as in pe_fifo.
def _rxp(nb):
    def fn(m, h, rd):
        if m.peer_avail > 0:
            m.peer_avail -= 1
            h.r[rd] = m.peer_in.popleft()
            h.z = False
            m.outcome = "got"
            return None
        if nb:
            h.z = True
            m.outcome = "empty"
            return None
        return "rxp"
    return fn


def _txp(nb):
    def fn(m, h, rs):
        if m.peer_room > 0:
            m.peer_room -= 1
            m.peer_push.append(h.r[rs])
            h.z = False
            m.outcome = "sent"
            return None
        if nb:
            h.z = True
            m.outcome = "full"
            return None
        return "txp"
    return fn


# Load/store address space (docs/architecture.md): 0x00-0x1F data memory 0-31,
# 0x20-0x9F frame buffer byte addr-0x20, 0xA0-0xFF data memory addr[6:0].
# Since branch int5 both live in the core's shared SRAM: a load reads it at the end of
# its cycle and its byte reaches rd one clock later (Machine.late), in the other hart's
# cycle, which the loading hart cannot see (its next instruction is two clocks away).
def _ld_abs(m, h, rd, addr):
    m.late = (h, rd, m.load(h, addr))


def _ld_ind(m, h, rd, ra):
    m.late = (h, rd, m.load(h, h.r[ra]))


def _st_abs(m, h, rs, addr):
    m.store(h, addr, h.r[rs])


def _st_ind(m, h, rs, ra):
    m.store(h, h.r[ra], h.r[rs])


# ldx/stx rd, page:[ra]: byte {page, r[ra]} of the core's 1 KB shared SRAM (branch int5).
def _ldx(m, h, rd, page, ra):
    m.late = (h, rd, m.load_x(h, (page << 8) | h.r[ra]))


def _stx(m, h, rs, page, ra):
    m.store_x(h, (page << 8) | h.r[ra], h.r[rs])


# Delay line registers of P0 to P3 (branch int5 part D1, docs/dly.md): eight registers
# {enable, 0, tap[5:0]} shared by all harts (register 0 also keeps bit 6, the fine USB edges
# of part D2). A write lands at the end of the edge (a read
# of the same edge by the other core sees the old value; core 0's write wins over core 1's
# of the same register). The model keeps the registers only: it has no delay, so a
# lockstep program must leave the enable bit 0. dlyr.cal reads Machine.dly_cal. pelper (v4)
# reads a byte of Machine.pel_per, the launcher's period estimate (15.8 fixed point).
def _dlyw(m, h, rs, sel):
    m.wr_dly = (sel, h.r[rs] & (0xFF if sel == 0 else 0xBF))


def _dlyr(m, h, rd, sel):
    h.r[rd] = m.dly[sel]


def _dlyr_cal(m, h, rd):
    h.r[rd] = m.dly_cal


def _pelper(sel):
    def fn(m, h, rd):
        h.r[rd] = m.pel_per >> 8 * (sel - 1) & 0xFF
    return fn


# Fractional tick generator of the hart (int6, docs/tickgen.md): Machine.tg[h.id] is a
# tickgen_model.TickGen, stepped by the machine every clock; an instruction leaves its inputs
# for this edge in Machine.tg_in[h.id]. tfn, tfk, tfm write N (and start), k, M = {ra, rb}.
def _tfw(sel):
    def fn(m, h, ra, rb):
        m.tg_in[h.id] = dict(wr=True, wsel=sel, wdata=(h.r[ra] << 8) | h.r[rb])
    return fn


# twait.f waits until a tick is pending (or the generator is stopped) and uses it; the flags
# stay. twait.f.nb never waits: it uses a pending tick, Z = 1 when there was none.
def _twait_f(nb):
    def fn(m, h):
        ready = m.tg[h.id].ready()
        if nb:
            h.z = not ready
        elif not ready:
            return "twait.f"
        if ready:
            m.tg_in[h.id] = dict(take=True)
        m.outcome = "tick" if ready else "none"
    return fn


# Shift unit (int7, docs/pblock.md): one, in core 0 (Machine.su, a tools/su_model.ShiftUnit),
# reached only by the hart that Machine.su_owner names. The owner's access completes with Z = 0
# (C kept) and leaves its inputs for this edge in Machine.su_in, or stalls when the unit says
# so (a push into a full TX FIFO, a pop from an empty RX FIFO, SYNC with work left): the
# blocking form waits, .nb gives up with Z = 1. For any other hart (core 1 has no SU) both
# forms do nothing: pbread writes 0, .nb sets Z = 1, neither stalls.
def _su(write, nb):
    def fn(m, h, r, sel):
        su = m.su if m.su is not None and m.su_owner == h.id else None
        if su is None:
            if not write:
                h.r[r] = 0
            if nb:
                h.z = True
            m.outcome = "other"
            return None
        if su.stall(write, not write, sel):
            if nb:
                h.z = True
                m.outcome = "refused"
                return None
            return "pbwrite" if write else "pbread"
        h.z = False
        m.su_in = dict(wr=write, rd=not write, sel=sel, wdata=h.r[r] if write else 0)
        if not write:
            h.r[r] = su.rdata(sel)
        m.outcome = "done"
    return fn


# CRC: "Feed the low n bits of rd into the CRC register, MSB first (rd[n-1] first) or LSB
# first (rd[0] first)". MSB first: left aligned w-bit CRC; LSB first: reflected, low bits.
def _crc(lsb):
    def fn(m, h, rd, n):
        c, p, v = h.crc, h.poly, h.r[rd]
        bits = range(n) if lsb else range(n - 1, -1, -1)
        for i in bits:
            b = (v >> i) & 1
            if lsb:
                c = (c >> 1) ^ (p if (c ^ b) & 1 else 0)
            else:
                c = ((c << 1) & 0xFFFF) ^ (p if ((c >> 15) ^ b) & 1 else 0)
        h.crc = c
    return fn


def _crcset(m, h, ra, rb):
    h.crc = (h.r[ra] << 8) | h.r[rb]


def _crcpoly(m, h, ra, rb):
    h.poly = (h.r[ra] << 8) | h.r[rb]


def _crcgh(m, h, rd):
    h.r[rd] = h.crc >> 8


def _crcgl(m, h, rd):
    h.r[rd] = h.crc & 0xFF


# System.
def _nop(m, h):
    pass


def _halt(m, h):
    h.halted = True
    h.npc = h.pc  # the PC stays on the halt (test.py checks STATUS pc == the halt label)


def _pelsel(m, h, pin, pol):
    m.pel_ref_pin, m.pel_ref_pol = pin, pol  # shared by both harts
    m.wr_sel = (pin, pol)


def _capoff(m, h):
    m.periph.cap_stop()


def _rxwait(m, h):
    p = m.periph
    if p.rx_own:
        return "rxwait"
    h.z = not (p.rx_done and p.rx_crc_ok)  # "Z=0: a good frame"


def _rxbytes(m, h, rd):
    h.r[rd] = min(m.periph.rx_len, 255)  # "255 if longer"


def _not_modeled(name):
    def fn(m, h, *args):
        raise NotModeled(f"{name} starts a peripheral the model does not cover")
    return fn


# ---------------------------------------------------------------- decode table
# fields: (name, lo bit, width, kind); kind is used by the disassembler only.
R9, R6, R0 = ("rd", 9, 3, "r"), ("rs", 6, 3, "r"), ("ra", 0, 3, "r")
IMM8 = ("imm", 0, 8, "u")
ADDR9 = ("target", 0, 9, "u")
PIN6 = ("pin", 6, 3, "u")


def _rows():
    rows = []

    def add(name, mask, match, fields, fn, fmt, group):
        rows.append(Row(name, mask, match, fields, fn, fmt, group))

    # Opcode 0: system. Operand-free forms are matched on the whole word.
    add("nop", 0xFFFF, 0x0000, (), _nop, "nop", "sys")
    add("halt", 0xFFFF, 0x0001, (), _halt, "halt", "sys")
    add("twait", 0xFFFF, 0x0002, (), _twait, "twait", "timer")
    add("twait.t", 0xF8FF, 0x0802, (("pin", 8, 3, "u"),), _twait_t, "twait.t {0}", "timer")
    add("evs", 0xF8FF, 0x000D, (("n", 8, 3, "u"),), _evs, "evs {0}", "sys")
    add("evc", 0xF8FF, 0x000E, (("n", 8, 3, "u"),), _evc, "evc {0}", "sys")
    add("tgeth", 0xF1FF, 0x0003, (R9,), _tgeth, "tgeth r{0}", "timer")
    add("tgetl", 0xF1FF, 0x0004, (R9,), _tgetl, "tgetl r{0}", "timer")
    add("capon", 0xFFFF, 0x0005, (), _not_modeled("capon"), "capon", "periph")
    add("capoff", 0xFFFF, 0x0006, (), _capoff, "capoff", "periph")
    add("pelsel", 0xFE1F, 0x0007, (PIN6, ("pol", 5, 1, "u")), _pelsel, "pelsel {0},{1}",
        "periph")
    add("rxarm", 0xFFFF, 0x0008, (), _not_modeled("rxarm"), "rxarm", "periph")
    add("txframe", 0xF1FF, 0x0009, (R9,), _not_modeled("txframe"), "txframe r{0}", "periph")
    add("rxwait", 0xFFFF, 0x000A, (), _rxwait, "rxwait", "periph")
    add("rxbytes", 0xF1FF, 0x000B, (R9,), _rxbytes, "rxbytes r{0}", "periph")
    add("tpre", 0xFF8F, 0x000C, (("n", 4, 3, "u"),), _tpre, "tpre {0}", "timer")
    # Opcodes 1 to 3: immediates (bit 8 is always 0).
    add("ldi", 0xF100, 0x1000, (R9, IMM8), _ldi, "ldi r{0},{1}", "imm")
    add("addi", 0xF100, 0x2000, (R9, IMM8), _addi, "addi r{0},{1}", "imm")
    add("cmpi", 0xF100, 0x3000, (R9, IMM8), _cmpi, "cmpi r{0},{1}", "imm")
    # Opcode 4: ALU. Bits 5:3 are 0 except cmp/test (bit 3 = no write).
    for f, op in enumerate(("mov", "add", "sub", "and", "or", "xor")):
        add(op, 0xF03F, 0x4000 | f, (R9, R6), _alu(op), op + " r{0},r{1}", "alu")
    add("shl", 0xF1FF, 0x4006, (R9,), _shl, "shl r{0}", "alu")
    add("shr", 0xF1FF, 0x4007, (R9,), _shr, "shr r{0}", "alu")
    add("cmp", 0xF03F, 0x400A, (R9, R6), _cmp, "cmp r{0},r{1}", "alu")
    add("test", 0xF03F, 0x400B, (R9, R6), _test, "test r{0},r{1}", "alu")
    # ALU bit 4 (the extended instructions).
    add("adc", 0xF03F, 0x4011, (R9, R6), _adc, "adc r{0},r{1}", "alu")
    add("sbc", 0xF03F, 0x4012, (R9, R6), _sbc, "sbc r{0},r{1}", "alu")
    add("cpc", 0xF03F, 0x401A, (R9, R6), _cpc, "cpc r{0},r{1}", "alu")
    add("rlc", 0xF1FF, 0x4016, (R9,), _rlc, "rlc r{0}", "alu")
    add("rrc", 0xF1FF, 0x4017, (R9,), _rrc, "rrc r{0}", "alu")
    add("par", 0xF03F, 0x401B, (R9, R6), _par, "par r{0},r{1}", "alu")
    # Opcode 5: branches, 9-bit target.
    for cnd, name in enumerate(("jmp", "jz", "jnz", "jc", "jnc")):
        add(name, 0xFE00, 0x5000 | (cnd << 9), (ADDR9,), _branch(name), name + " {0}", "br")
    add("call", 0xFE00, 0x5A00, (ADDR9,), _call, "call {0}", "br")
    add("ret", 0xFFFF, 0x5C00, (), _ret, "ret", "br")
    add("jtab", 0xFE3F, 0x5E00, (R6,), _jtab, "jtab r{0}", "br")
    # Opcode 6: djnz.
    add("djnz", 0xF000, 0x6000, (R9, ADDR9), _djnz, "djnz r{0},{1}", "br")
    # Opcode 7: pins.
    add("low", 0xFE3F, 0x7000, (PIN6,), _low, "low {0}", "pin")
    add("high", 0xFE3F, 0x7001, (PIN6,), _high, "high {0}", "pin")
    add("rel", 0xFE3F, 0x7003, (PIN6,), _rel, "rel {0}", "pin")
    add("low.h", 0xFE3F, 0x7200, (PIN6,), _half(_low, 0), "low.h {0}", "pin")
    add("high.h", 0xFE3F, 0x7201, (PIN6,), _half(_high, 0), "high.h {0}", "pin")
    add("rel.h", 0xFE3F, 0x7203, (PIN6,), _half(_rel, 0), "rel.h {0}", "pin")
    for lsb in (0, 1):
        for od in (0, 1):
            name = "shout" + (".lsb" if lsb else "") + (".od" if od else "")
            add(name, 0xF03F, 0x7008 | (lsb << 2) | (od << 1), (R9, PIN6), _shout(lsb, od),
                name + " r{0},{1}", "pin")
            add(name + ".h", 0xF03F, 0x7009 | (lsb << 2) | (od << 1), (R9, PIN6),
                _half(_shout(lsb, od), 1), name + ".h r{0},{1}", "pin")
        name = "shin" + (".lsb" if lsb else "")
        add(name, 0xF03F, 0x7010 | (lsb << 2), (R9, PIN6), _shin(lsb), name + " r{0},{1}",
            "pin")
    for sub, (name, fn) in zip(range(3, 8), (("rdp", _rdp), ("wrp", _wrp), ("woe", _woe),
                                               ("gpo", _gpo), ("gpi", _gpi))):
        add(name, 0xF1FF, 0x7000 | (sub << 3), (R9,), fn, name + " r{0}", "pin")
    add("wrp.h", 0xF1FF, 0x7021, (R9,), _half(_wrp), "wrp.h r{0}", "pin")
    add("woe.h", 0xF1FF, 0x7029, (R9,), _half(_woe), "woe.h r{0}", "pin")
    # Opcode 8: waitp.
    for to in (0, 1):
        for frz in (0, 1):
            name = "waitp" + (".to" if to else "") + (".frz" if frz else "")
            add(name, 0xFE3E, 0x8000 | (to << 1) | (frz << 2), (PIN6, ("level", 0, 1, "u")),
                _waitp(to, frz), name + " {0},{1}", "wait")
    # Opcode 8 with bit 5: waitp2, a second pin in bits 11:9 and its level in bit 4.
    for to in (0, 1):
        for frz in (0, 1):
            name = "waitp2" + (".to" if to else "") + (".frz" if frz else "")
            add(name, 0xF02E, 0x8020 | (to << 1) | (frz << 2),
                (PIN6, ("level", 0, 1, "u"), ("pin2", 9, 3, "u"), ("level2", 4, 1, "u")),
                _waitp2(to, frz), name + " {0},{1},{2},{3}", "wait")
    # Opcode 8 with bit 3 (branch int6): waitm (bit 5 clear) and waite (bit 5 set).
    for to in (0, 1):
        for frz in (0, 1):
            sfx = (".to" if to else "") + (".frz" if frz else "")
            add("waitm" + sfx, 0xF03E, 0x8008 | (to << 1) | (frz << 2), (R9, R6, ("ne", 0, 1, "u")),
                _wait_more(to, frz, _waitm_hit, "waitm"), "waitm" + sfx + " r{0},r{1},{2}", "wait")
            add("waite" + sfx, 0xF1FF, 0x8028 | (to << 1) | (frz << 2), (R9,),
                _wait_more(to, frz, _waite_hit, "waite"), "waite" + sfx + " r{0}", "wait")
    # Opcodes 9, A: timer period.
    add("tset", 0xF000, 0x9000, (("imm", 0, 12, "u"),), _tset, "tset {0}", "timer")
    add("tsetr", 0xF03F, 0xA000, (R9, R6), _tsetr, "tsetr r{0},r{1}", "timer")
    # Opcode B: host FIFO.
    for nb in (0, 1):
        sfx = ".nb" if nb else ""
        add("rxb" + sfx, 0xF1FF, 0xB000 | (nb << 1), (R9,), _rxb(nb), "rxb" + sfx + " r{0}",
            "host")
        add("txb" + sfx, 0xF1FF, 0xB001 | (nb << 1), (R9,), _txb(nb), "txb" + sfx + " r{0}",
            "host")
    for nb in (0, 1):
        sfx = ".nb" if nb else ""
        add("rxp" + sfx, 0xF1FF, 0xB004 | (nb << 1), (R9,), _rxp(nb), "rxp" + sfx + " r{0}",
            "host")
        add("txp" + sfx, 0xF1FF, 0xB005 | (nb << 1), (R9,), _txp(nb), "txp" + sfx + " r{0}",
            "host")
    # Opcode C: launcher.
    add("plaunch", 0xF080, 0xC000, (("pin", 9, 3, "u"), ("val", 8, 1, "u"), ("off", 0, 7, "s")),
        _not_modeled("plaunch"), "plaunch {0},{1},{2}", "periph")
    add("plaunchr", 0xF0F8, 0xC080, (("pin", 9, 3, "u"), ("val", 8, 1, "u"), R0),
        _not_modeled("plaunchr"), "plaunchr {0},{1},r{2}", "periph")
    # Opcode D: load/store.
    add("ld", 0xF180, 0xD000, (R9, ("addr", 0, 7, "u")), _ld_abs, "ld r{0},{1}", "mem")
    add("ld[]", 0xF1F8, 0xD080, (R9, R0), _ld_ind, "ld r{0},[r{1}]", "mem")
    add("st", 0xF180, 0xD100, (R9, ("addr", 0, 7, "u")), _st_abs, "st r{0},{1}", "mem")
    add("st[]", 0xF1F8, 0xD180, (R9, R0), _st_ind, "st r{0},[r{1}]", "mem")
    # Opcode F (branch int5): ljmp, lcall (10-bit target), ldx, stx.
    add("ljmp", 0xFC00, 0xF800, (("target", 0, 10, "u"),), _ljmp, "ljmp {0}", "br")
    add("lcall", 0xFC00, 0xFC00, (("target", 0, 10, "u"),), _lcall, "lcall {0}", "br")
    add("ldx", 0xF898, 0xF000, (("rd", 8, 3, "r"), ("page", 5, 2, "u"), R0), _ldx,
        "ldx r{0},{1}:[r{2}]", "mem")
    add("stx", 0xF898, 0xF080, (("rs", 8, 3, "r"), ("page", 5, 2, "u"), R0), _stx,
        "stx r{0},{1}:[r{2}]", "mem")
    # Opcode F with bit 3 (branch int5 part D1): the delay line registers.
    add("dlyw", 0xF8F8, 0xF088, (("rs", 8, 3, "r"), ("sel", 0, 3, "u")), _dlyw,
        "dlyw {1},r{0}", "pin")
    add("dlyr", 0xF8F8, 0xF008, (("rd", 8, 3, "r"), ("sel", 0, 3, "u")), _dlyr,
        "dlyr r{0},{1}", "pin")
    add("dlyr.cal", 0xF8FF, 0xF048, (("rd", 8, 3, "r"),), _dlyr_cal, "dlyr.cal r{0}", "pin")
    for sel, b in ((1, "frac"), (2, "int"), (3, "hi")):  # v4: the launcher's period
        add("pelper", 0xF8FF, 0xF048 | sel, (("rd", 8, 3, "r"),), _pelper(sel),
            "pelper r{0}," + b, "pin")
    # Opcode F with bits 5:3 = 101 (int6): the hart's fractional tick generator.
    for i, mn in enumerate(("tfn", "tfk", "tfm")):
        add(mn, 0xF8F8, 0xF028 | (i << 6), (("ra", 8, 3, "r"), R0), _tfw(i), mn + " r{0},r{1}",
            "tick")
    add("twait.f", 0xFFFF, 0xF0E8, (), _twait_f(False), "twait.f", "tick")
    add("twait.f.nb", 0xFFFF, 0xF0E9, (), _twait_f(True), "twait.f.nb", "tick")
    # Opcode F with bit 4 (int7): the shift unit, register {bit 5, bits 3:0}, bit 7 write,
    # bit 6 .nb.
    for nb in (0, 1):
        sfx = ".nb" if nb else ""
        add("pbread" + sfx, 0xF8D0, 0xF010 | (nb << 6), (("rd", 8, 3, "r"), ("sel", 0, 6, "su")),
            _su(False, nb), "pbread" + sfx + " r{0},{1}", "su")
        add("pbwrite" + sfx, 0xF8D0, 0xF090 | (nb << 6), (("rs", 8, 3, "r"), ("sel", 0, 6, "su")),
            _su(True, nb), "pbwrite" + sfx + " {1},r{0}", "su")
    # Opcode E: CRC.
    add("crc", 0xF1F8, 0xE000, (R9, ("n", 0, 3, "n")), _crc(0), "crc r{0},{1}", "crc")
    add("crc.lsb", 0xF1F8, 0xE008, (R9, ("n", 0, 3, "n")), _crc(1), "crc.lsb r{0},{1}", "crc")
    add("crcset", 0xF03F, 0xE010, (R9, R6), _crcset, "crcset r{0},r{1}", "crc")
    add("crcpoly", 0xF03F, 0xE018, (R9, R6), _crcpoly, "crcpoly r{0},r{1}", "crc")
    add("crcgh", 0xF1FF, 0xE020, (R9,), _crcgh, "crcgh r{0}", "crc")
    add("crcgl", 0xF1FF, 0xE028, (R9,), _crcgl, "crcgl r{0}", "crc")
    return rows


ROWS = _rows()
NOT_MODELED = {r.name for r in ROWS if r.group == "periph"} - {"capoff", "pelsel", "rxwait",
                                                               "rxbytes"}
_cache = {}


def decode(word):
    """Return (row, operands) for a 16-bit word, or raise IllegalInstruction."""
    hit = _cache.get(word)
    if hit is not None:
        return hit
    for row in ROWS:
        if word & row.mask == row.match:
            args = []
            for _, lo, width, kind in row.fields:
                v = (word >> lo) & ((1 << width) - 1)
                if kind == "n":
                    v += 1  # crc bit count is stored as n-1
                elif kind == "su":
                    v = (v & 0xF) | ((v >> 1) & 0x10)  # shift unit register {bit 5, bits 3:0}
                elif kind == "s" and v >> (width - 1):
                    v -= 1 << width
                args.append(v)
            hit = (row, tuple(args))
            _cache[word] = hit
            return hit
    raise IllegalInstruction(f"word {word:#06x} is not an instruction of the assembler")


def disasm(word):
    try:
        row, args = decode(word)
    except IllegalInstruction:
        return f".word {word:#06x}"
    return row.fmt.format(*args)
