#!/usr/bin/env python3
# 펌웨어(.pe)를 싣기 전에 모든 twait 가 주기 안에 도착하는지(late flag 가 서지 않는지) 정적으로 판정하는 검사기
"""Usage: petime.py firmware.pe [more.pe ...] [-D NAME=value ...] [--data ADDR=value ...]
                 [--data-default V] [--wait-max TICKS] [--harts 0,1] [--json] [-v]

Static deadline check for the protocol emulator core. For every hart it explores all
paths of the assembled program with an abstract machine (a register is a known constant,
a range or unknown, a flag is known or unknown, the period timer is an interval) and decides, for every `twait`
it can reach, whether the timer may already have run out when the `twait` arrives. That
is the one event that sets the sticky late flag in the RTL (src/pe_core.v, SYS_TWAIT).

Verdict per program (the worst over its harts):
  PASS       no reachable twait can be late
  VIOLATION  on some path a twait arrives after its period has surely run out. "every-run":
             no branch on unknown data or pins leads there; "worst-path": the path takes
             such branches, and the tool does not prove that their outcomes can occur together
  UNDECIDED  no such path, but a twait whose timer may or may not have run out (a stall of
             unknown length, a period from unknown registers, ...); every reason is printed
  NO-DEADLINE  no twait is reachable, so there is nothing to check

Exit code: 0 PASS or NO-DEADLINE, 1 VIOLATION, 2 UNDECIDED, 3 error.
Rules, scope and limits: docs/petime.md.
"""
import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from peasm import AsmError, assemble  # noqa: E402

TMAX = 0xFFFF
# Exploration levels, tried in order until one finishes inside its state budget:
# (register states kept exactly at an anchor before joining, state budget). None: never join.
LEVELS = ((None, 150_000), (64, 300_000), (16, 400_000))
STATE_BUDGET = LEVELS[-1][1]
EXACT_PER_POINT = 8      # timer states kept exactly per program point before merging
MERGES_PER_POINT = 16    # merges of one program point before its lower bound is dropped to 0
WIDE_HI = 256            # a timer interval [0, hi] with hi above this is kept as [0, 65535]
GROWTHS_PER_REG = 3      # times a joined register range may grow before it becomes unknown

# Reasons a deadline cannot be decided (keys of the summaries).
R_PIN = "pin-wait"            # waitp / waitp2 between an anchor and a twait: the other side decides
R_PIN_TO = "pin-wait-timeout"  # waitp.to: ends between now and the end of the period
R_HOST = "host-fifo"          # blocking rxb / txb: the host decides
R_PEL = "launcher"            # plaunch stalls while a launch is pending (shared with the other hart)
R_ETH = "line-unit"           # rxarm / txframe / rxwait wait for the Ethernet or USB unit
R_PERIOD = "period-from-register"  # tsetr with registers whose range leaves the twait open
R_LOOP = "unbounded-loop"     # a loop without a time anchor whose exit depends on data
R_MERGE = "merged-paths"      # too many timer states at one program point, merged to an interval
R_FROZEN = "frozen-timer"     # twait while waitp.frz holds the timer above 1: may never end
R_IMAGE = "leaves-image"      # the PC runs past the last assembled word
R_BUDGET = "state-budget"     # exploration stopped at STATE_BUDGET states
R_JTAB = "indirect-jump"      # jtab with an unknown index: all 256 targets were followed

REASON_TEXT = {
    R_PIN: "a waitp/waitp2 lies between the time anchor and the twait; its length is set by the other device",
    R_PIN_TO: "a waitp.to lies between the time anchor and the twait; it may use the period up",
    R_HOST: "a blocking rxb/txb lies between the time anchor and the twait; its length is set by the host",
    R_PEL: "a plaunch lies between the time anchor and the twait; it stalls while a launch is pending",
    R_ETH: "an rxarm/txframe/rxwait lies between the time anchor and the twait; it waits for the line unit",
    R_PERIOD: "the period comes from registers (tsetr) whose range does not decide the twait",
    R_LOOP: "a loop without a time anchor is bounded only by data",
    R_MERGE: "more timer states at one program point than the tool keeps exactly",
    R_FROZEN: "a twait is reached while waitp.frz holds the timer; it may never end",
    R_IMAGE: "the program counter can run past the last assembled word",
    R_BUDGET: f"more than {STATE_BUDGET} abstract states",
    R_JTAB: "a jtab index is not a known constant",
}


def source_lines(text):
    """Source line number of every assembled word, with the same line rules as peasm.assemble
    (comment, .equ, label). peasm.assemble does not return them."""
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";")[0].strip()
        if not line or re.fullmatch(r"\.equ\s+(\w+)\s*,\s*(.+)", line):
            continue
        m = re.match(r"(\w+):\s*(.*)", line)
        if m:
            line = m.group(2)
        if line:
            out.append((n, line))
    return out


KEEP = object()


def norm(v):
    """Register value: int, None (0..255) or a (lo, hi) range with lo < hi."""
    if isinstance(v, tuple):
        lo, hi = v
        if lo == hi:
            return lo
        if lo <= 0 and hi >= 255:
            return None
    return v


def span(v):
    """(lo, hi) of a register value."""
    if v is None:
        return 0, 255
    if isinstance(v, tuple):
        return v
    return v, v


def known(v):
    return v if isinstance(v, int) else None


def data_key(addr):
    """Data memory byte behind a load/store address, or None for the frame buffer
    (docs/architecture.md, Load/store address space)."""
    addr &= 0xFF
    if addr < 0x20:
        return addr
    if addr >= 0xA0:
        return addr & 0x7F
    return None


class Analysis:
    """One hart of one program. State tuple:
    (pc, lr, regs, z, c, per, psc, frz, fs, pre, lo, hi, dd, taint)
      regs  8 values: int, (lo, hi) range or None (unknown)   z, c  0, 1 or None
      fs    what the unknown flags compare: (reg, k) after cmpi reg,k / cmp reg,const (Z: reg == k,
            C: reg < k) or test reg,reg with k = 0, while reg is unchanged; else None
      per   period register, int, (lo, hi) or None psc   prescale 0..7
      pre   tick count inside a timer unit, int or None (unknown phase)
      frz   timer frozen                           lo, hi  bounds of the timer count
      dd    a branch on unknown data or on a pin since the last anchor
      taint reasons the bounds are not exact since the last anchor (frozenset)
    """

    def __init__(self, words, lines, entry, data, written, wait_max, level=LEVELS[-1]):
        self.regs_per_anchor, self.budget = level
        self.words, self.lines = words, lines
        self.entry, self.data, self.wait_max = entry, data, wait_max
        self.written_in = written      # data bytes assumed to change (from the previous round)
        self.written = set()           # data bytes this hart can store to; "all" in it: any
        self.twaits = {}               # pc -> dict(cls, slack, state)
        self.reasons = {}              # reason -> set of pcs (program-level undecidable causes)
        self.parent = {}
        self.approx = set()            # states that follow a data-dependent branch or a join
        self.nstates = 0
        self.anchors = {}              # anchor point -> [register states, joined regs, growths]
        self.no_twait = False

    # ---- timer helpers -------------------------------------------------------------
    @staticmethod
    def _tick(lo, hi, pre, psc, frz):
        """One tick in which the hart runs: the default update of tmr and pre."""
        mask = (1 << psc) - 1
        if psc == 0:
            if not frz:
                lo, hi = max(lo - 1, 0), max(hi - 1, 0)
            return lo, hi, 0
        if pre is None:
            if not frz:
                lo = max(lo - 1, 0)
            return lo, hi, None
        if pre == mask and not frz:
            lo, hi = max(lo - 1, 0), max(hi - 1, 0)
        return lo, hi, (pre + 1) & mask

    def _stall(self, lo, hi, pre, psc, frz):
        """A stall of unknown length (at least the one tick of the instruction), or of at
        most wait_max ticks."""
        lo1, hi1, pre1 = self._tick(lo, hi, pre, psc, frz)
        if frz:
            return lo, hi, (None if psc else 0)
        if self.wait_max is None:
            lo1 = 0
        else:
            units = -(-self.wait_max // (1 << psc))  # most unit ends in wait_max ticks
            lo1 = max(lo - units, 0)
        return lo1, hi1, (None if psc else 0)

    def _reason(self, r, pc):
        self.reasons.setdefault(r, set()).add(pc)

    def _load(self, addr):
        if addr is None:
            return None
        k = data_key(addr)
        if k is None or "all" in self.written_in or k in self.written_in:
            return None
        return self.data.get(k)

    def _store(self, addr):
        if addr is None:
            self.written.add("all")
        else:
            k = data_key(addr)
            if k is not None:
                self.written.add(k)

    # ---- one instruction -----------------------------------------------------------
    def step(self, s):
        """Successor states of s. Records twait findings."""
        pc, lr, regs, z, c, per, psc, frz, fs, pre, lo, hi, dd, taint = s
        if pc >= len(self.words):
            self._reason(R_IMAGE, pc)
            return []
        ins = self.words[pc]
        op = ins >> 12
        rd, rs = (ins >> 9) & 7, (ins >> 6) & 7
        rdr, rsr = regs[rd], regs[rs]          # as stored: int, range or None
        rdv, rsv = known(rdr), known(rsr)      # int or None
        npc = (pc + 1) & 0x1FF
        tlo, thi, tpre = self._tick(lo, hi, pre, psc, frz)  # default timer update
        out = []

        def emit(pc_=npc, lr_=lr, wr=None, z_=KEEP, c_=KEEP, per_=per, psc_=psc, pre_=tpre, frz_=frz,
                 lo_=tlo, hi_=thi, dd_=dd, taint_=taint, fs_=KEEP):
            r = regs
            if wr is not None:
                r = regs[:wr[0]] + (norm(wr[1]),) + regs[wr[0] + 1:]
            if fs_ is KEEP:  # the flag source dies with a flag write or a write to its register
                dead = z_ is not KEEP or c_ is not KEEP or (wr is not None and fs and wr[0] == fs[0])
                fs_ = None if dead else fs
            out.append((pc_, lr_, r, z if z_ is KEEP else z_, c if c_ is KEEP else c_, per_, psc_,
                        frz_, fs_, pre_, lo_, hi_, dd_, taint_))

        def stall(reason, **kw):
            slo, shi, spre = self._stall(lo, hi, pre, psc, frz)
            emit(lo_=slo, hi_=shi, pre_=spre, taint_=taint | {reason}, **kw)

        def zf(v):
            return None if v is None else int(v == 0)

        def anchor(period):
            if period is None:
                return dict(per_=None, lo_=0, hi_=TMAX, pre_=0, dd_=False,
                            taint_=frozenset({R_PERIOD}))
            if isinstance(period, tuple):   # a period from registers known as a range
                return dict(per_=period, lo_=period[0], hi_=period[1], pre_=0, dd_=False,
                            taint_=frozenset({R_PERIOD}))
            return dict(per_=period, lo_=period, hi_=period, pre_=0, dd_=False, taint_=frozenset())

        if op == 0x0:
            sysop = ins & 15
            if sysop == 1:      # halt
                return []
            if sysop == 2:      # twait
                self._twait(s)
                if frz and lo > 1:
                    return []  # the frozen count stays above 1: this twait never ends
                a = anchor(per)
                a["frz_"] = frz
                emit(**a)
            elif sysop in (3, 4, 11):   # tgeth, tgetl, rxbytes
                emit(wr=(rd, None))
            elif sysop in (8, 9):       # rxarm, txframe
                stall(R_ETH)
            elif sysop == 10:           # rxwait
                stall(R_ETH, z_=None)
            elif sysop == 12:           # tpre
                emit(psc_=(ins >> 4) & 7, pre_=0)
            else:
                emit()
        elif op == 0x1:                 # ldi
            emit(wr=(rd, ins & 0xFF))
        elif op in (0x2, 0x3):          # addi, cmpi
            imm = ins & 0xFF
            if rdv is None and op == 2:
                lo_r, hi_r = span(rdr)
                sh = None  # a range moves as a whole when it does not wrap
                if hi_r + imm <= 255:
                    sh = (lo_r + imm, hi_r + imm)
                elif lo_r + imm >= 256:
                    sh = (lo_r + imm - 256, hi_r + imm - 256)
                emit(wr=(rd, sh), z_=None, c_=None)
            elif rdv is None:
                emit(z_=None, c_=None, fs_=(rd, imm))
            elif op == 2:
                t = rdv + imm
                emit(wr=(rd, t & 0xFF), z_=int(t & 0xFF == 0), c_=t >> 8)
            else:
                t = (rdv - imm) & 0xFF
                emit(z_=int(t == 0), c_=int(rdv < imm))
        elif op == 0x4:                 # ALU
            f, x, nw = ins & 7, (ins >> 4) & 1, (ins >> 3) & 1
            res, nc = None, c
            fsn = None
            if f == 0:
                res = rsr
            elif f in (1, 2):
                cin = c if x else 0
                if rdv is None or rsv is None or cin is None:
                    res, nc = None, None
                elif f == 1:
                    t = rdv + rsv + cin
                    res, nc = t & 0xFF, t >> 8
                else:
                    t = rdv - rsv - cin
                    res, nc = t & 0xFF, int(t < 0)
            elif f in (3, 4, 5):
                if rdv is not None and rsv is not None:
                    res = (rdv & rsv, rdv | rsv, rdv ^ rsv)[f - 3]
                elif f == 3 and (rdv is not None or rsv is not None):
                    res = (0, min(span(rdr)[1], span(rsr)[1]))  # and with a constant mask
                elif f == 3 and rd == rs:
                    res = rdr
                elif f == 5 and rd == rs:
                    res = 0
            else:
                cin = c if x else 0
                if rdv is None:
                    res, nc = None, None
                    if f == 6 and cin == 0 and span(rdr)[1] <= 127:   # a small range doubles
                        res, nc = (2 * span(rdr)[0], 2 * span(rdr)[1]), 0
                elif f == 6:
                    res = None if cin is None else ((rdv << 1) & 0xFF) | cin
                    nc = rdv >> 7
                else:
                    res = None if cin is None else (rdv >> 1) | (cin << 7)
                    nc = rdv & 1
            res = norm(res)
            if x and f in (0, 3, 4, 5):
                nc = None if known(res) is None else bin(res).count("1") & 1
            zz = zf(res) if not isinstance(res, tuple) else (0 if res[0] > 0 else None)
            if nw and not x and zz is None:
                if f == 2 and rsv is not None:
                    fsn = (rd, rsv)        # cmp ra, constant: Z = (ra == k), C = (ra < k)
                elif f == 3 and rd == rs:
                    fsn = (rd, 0, "z")     # test r, r: Z = (r == 0); C is kept
            emit(wr=None if nw else (rd, res), z_=zz, c_=nc, fs_=fsn)
        elif op == 0x5:                 # branches
            cond, target = (ins >> 9) & 7, ins & 0x1FF
            if cond == 0:
                emit(pc_=target)
            elif cond in (1, 2, 3, 4):
                flag = z if cond in (1, 2) else c
                want = 1 if cond in (1, 3) else 0
                if flag is None:
                    sides = self._refine(regs, fs, cond)   # [(want flag value, regs or None)]
                    both = all(r is not None for _, r in sides)
                    for val, r in sides:
                        if r is None:
                            continue   # this side contradicts what the compare said
                        kw = dict(z_=val) if cond in (1, 2) else dict(c_=val)
                        out.append((target if val == want else npc, lr, r,
                                    kw.get("z_", z), kw.get("c_", c), per, psc, frz, fs, tpre,
                                    tlo, thi, dd or both, taint))
                else:
                    emit(pc_=target if flag == want else npc)
            elif cond == 5:
                emit(pc_=target, lr_=npc)
            elif cond == 6:
                emit(pc_=lr)
            elif rsv is not None:
                emit(pc_=(pc + 1 + rsv) & 0x1FF)
            else:
                self._reason(R_JTAB, pc)
                for i in range(span(rsr)[0], span(rsr)[1] + 1):
                    emit(pc_=(pc + 1 + i) & 0x1FF, wr=(rs, i), dd_=True)
        elif op == 0x6:                 # djnz
            target = ins & 0x1FF
            if rdv is None:
                lo_r, hi_r = span(rdr)
                taken_hi = 255 if lo_r == 0 else hi_r - 1      # 0 wraps to 255
                lo1 = max(lo_r, 1)
                taken_lo = max(lo1 - 1, 1) if hi_r >= 2 else 255
                falls = lo1 == 1
                emit(pc_=target, wr=(rd, (taken_lo, taken_hi)), dd_=dd or falls)
                if falls:
                    emit(wr=(rd, 0), dd_=True)
            else:
                t = (rdv - 1) & 0xFF
                emit(pc_=target if t else npc, wr=(rd, t))
        elif op == 0x7:                 # pins
            sub = (ins >> 3) & 7
            if sub == 1:                # shout rotates rd
                lsb = (ins >> 2) & 1
                v = None
                if rdv is not None:
                    v = ((rdv >> 1) | ((rdv & 1) << 7)) if lsb else (((rdv << 1) & 0xFF) | (rdv >> 7))
                emit(wr=(rd, v))
            elif sub == 2:              # shin
                emit(wr=(rd, None), z_=None)
            elif sub in (3, 7):         # rdp, gpi
                emit(wr=(rd, None))
            else:
                emit()
        elif op == 0x8:                 # waitp, waitp2
            two, to, fz = (ins >> 5) & 1, (ins >> 1) & 1, (ins >> 2) & 1
            cc = None if two else c
            if not to:
                stall(R_PIN, c_=cc, frz_=frz or bool(fz))
            else:
                # Match: any tick from this one to the end of the period (the match wins there).
                mlo, mhi, mpre = self._stall(lo, hi, pre, psc, frz)
                if not frz:
                    mlo = 0
                emit(z_=0, c_=cc, frz_=frz or bool(fz), lo_=mlo, hi_=mhi, pre_=mpre, dd_=True,
                     taint_=taint | {R_PIN_TO})
                # Timeout: the count is 1 or less at the end of a unit and stays 0 after it.
                if not frz:
                    emit(z_=1, c_=0 if two else c, lo_=0, hi_=0, pre_=0, dd_=True)
                elif lo <= 1:
                    emit(z_=1, c_=0 if two else c, lo_=lo, hi_=min(hi, 1), pre_=0, dd_=True)
        elif op == 0x9:                 # tset
            emit(frz_=False, **anchor(ins & 0xFFF))
        elif op == 0xA:                 # tsetr
            # rd:rs as a range: each byte's range is a bound for its part of the period
            (dlo, dhi), (slo, shi) = span(rdr), span(rsr)
            plo, phi = (dlo << 8) | slo, (dhi << 8) | shi
            p = plo if plo == phi else None if (plo, phi) == (0, TMAX) else (plo, phi)
            emit(frz_=False, **anchor(p))
        elif op == 0xB:                 # rxb, txb
            tx, nb = ins & 1, (ins >> 1) & 1
            if nb:
                emit(wr=None if tx else (rd, None), z_=None)
            elif tx:
                stall(R_HOST, z_=0)
            else:
                stall(R_HOST, wr=(rd, None), z_=0)
        elif op == 0xC:                 # plaunch, plaunchr
            stall(R_PEL)
        elif op == 0xD:                 # ld, st
            addr = regs[ins & 7] if ins & 0x80 else ins & 0x7F
            if ins & 0x100:
                for a in ([None] if addr is None else range(span(addr)[0], span(addr)[1] + 1)):
                    self._store(a)
                emit()
            else:
                emit(wr=(rd, self._load(known(addr))))
        elif op == 0xE:                 # crc
            sub = (ins >> 3) & 7
            emit(wr=(rd, None) if sub in (4, 5) else None)
        else:
            emit()
        return out

    @staticmethod
    def _refine(regs, fs, cond):
        """Both sides of a branch on an unknown flag: [(flag value, regs)], regs None when
        the compare that set the flag rules that side out."""
        zflag = cond in (1, 2)
        if fs is None or (len(fs) == 3 and not zflag):
            return [(1, regs), (0, regs)]
        r, k = fs[0], fs[1]
        lo, hi = span(regs[r])

        def put(a, b):
            return None if a > b else regs[:r] + (norm((a, b)),) + regs[r + 1:]

        if zflag:   # Z = 1: reg == k
            eq = put(k, k) if lo <= k <= hi else None
            ne = put(lo + (lo == k), hi - (hi == k))
            return [(1, eq), (0, ne)]
        return [(1, put(lo, min(hi, k - 1))), (0, put(max(lo, k), hi))]   # C = 1: reg < k

    def _twait(self, s):
        pc, frz, lo, hi, dd, taint = s[0], s[7], s[10], s[11], s[12], s[13]
        rec = self.twaits.setdefault(pc, dict(cls="ok", slack=None, state=None, taint=set()))
        if frz and hi > 1:
            self._reason(R_FROZEN, pc)
            rec["taint"].add(R_FROZEN)
            if rec["cls"] == "ok":
                rec["cls"], rec["state"] = "maybe", s
            if lo > 1:
                return
        if hi == 0:
            cls = "cond" if dd else "late"
        elif lo == 0:
            cls = "maybe"
        else:
            cls = "ok"
            if rec["slack"] is None or lo - 1 < rec["slack"]:
                rec["slack"] = lo - 1
        if cls == "maybe":
            rec["taint"] |= taint or {R_MERGE}
        rank = {"ok": 0, "maybe": 1, "cond": 2, "late": 3}   # cond: late after a branch on data
        if rank[cls] > rank[rec["cls"]]:
            rec["cls"], rec["state"] = cls, s

    # ---- exploration ---------------------------------------------------------------
    def reach(self):
        """Program counters this hart can get to, over every branch target and without
        data (a superset of what the exploration visits)."""
        calls = [i + 1 for i, w in enumerate(self.words) if w >> 9 == 0x5 << 3 | 5]
        seen, work = set(), [self.entry]
        while work:
            pc = work.pop()
            if pc in seen or pc >= len(self.words):
                continue
            seen.add(pc)
            w = self.words[pc]
            op, cond, t = w >> 12, (w >> 9) & 7, w & 0x1FF
            if w == 1:
                continue
            if op == 5 and cond in (0, 5):
                work.append(t)
            elif op == 5 and cond == 6:
                work += calls
            elif op == 5 and cond == 7:
                work += [(pc + 1 + i) & 0x1FF for i in range(256)]
            else:
                work.append((pc + 1) & 0x1FF)
                if op == 6 or (op == 5 and cond in (1, 2, 3, 4)):
                    work.append(t)
        return seen

    def coarse_stores(self, pcs):
        """Data bytes the store instructions at `pcs` can change, without register values:
        a store through a register may change any byte."""
        out = set()
        for pc in pcs:
            w = self.words[pc]
            if w >> 12 == 0xD and w & 0x100:
                if w & 0x80:
                    out.add("all")
                elif data_key(w & 0x7F) is not None:
                    out.add(data_key(w & 0x7F))
        return out

    def run(self):
        pcs = self.reach()
        self.no_twait = not any(self.words[pc] == 2 for pc in pcs)
        coarse = self.coarse_stores(pcs)
        if self.no_twait and "all" not in coarse:
            self.written = coarse    # nothing to check, and the stores need no register values
            return self
        self.explore()
        if R_BUDGET in self.reasons:
            self.written |= coarse   # the exploration did not see every store
        return self

    def explore(self):
        start = (self.entry, 0, (None,) * 8, 0, 0, 0, 0, False, None, 0, 0, 0, False, frozenset())
        points = {}   # program point without the timer -> [exact states, merges, hull]
        seen = {start}
        self.parent[start] = None
        work = [start]
        while work:
            s = work.pop()
            self.nstates += 1
            if self.nstates > self.budget:
                self._reason(R_BUDGET, s[0])
                break
            succ = self.step(s)
            for n in succ:
                m = self._merge(points, self._join(n))
                if m not in seen:
                    seen.add(m)
                    self.parent[m] = s
                    work.append(m)
                    if len(succ) > 1 or m != n or s in self.approx:
                        self.approx.add(m)

    def _join(self, n):
        """At a time anchor (twait, tset, tsetr) and at an instruction that can stall, keep
        up to regs_per_anchor register states per (pc, return address, flags, period); after
        that join them register by register into ranges, so that counters of loops over many
        periods do not multiply the states. Loops without such an instruction stay exact."""
        pc = n[0]
        if pc >= len(self.words) or self.regs_per_anchor is None:
            return n
        w = self.words[pc]
        op = w >> 12
        stall = op in (0x8, 0xC) or (op == 0xB and not w & 2) or w in (8, 10) or (op == 0 and w & 15 == 9)
        if w != 2 and op not in (0x9, 0xA) and not stall:
            return n
        key = (pc, n[1]) + n[3:9]
        a = self.anchors.get(key)
        if a is None:
            a = self.anchors[key] = [set(), None, [0] * 8]
        if a[1] is None:
            if n[2] in a[0] or len(a[0]) < self.regs_per_anchor:
                a[0].add(n[2])
                return n
            a[1] = tuple(norm((min(span(r[i])[0] for r in a[0]), max(span(r[i])[1] for r in a[0])))
                         for i in range(8))
        j = list(a[1])
        for i in range(8):
            lo, hi = span(n[2][i])
            jl, jh = span(j[i])
            if lo < jl or hi > jh:
                a[2][i] += 1
                j[i] = None if a[2][i] > GROWTHS_PER_REG else norm((min(lo, jl), max(hi, jh)))
        a[1] = tuple(j)
        return n[:2] + (a[1],) + n[3:]

    def _merge(self, points, n):
        """Keep up to EXACT_PER_POINT timer states per program point; after that merge
        arrivals into one interval, and after MERGES_PER_POINT changes of that interval drop
        its lower bound to 0 (a loop that only data ends)."""
        if n[10] == 0 and n[11] > WIDE_HI:
            # Already undecided (the count may be 0) and far from surely 0: forget how far.
            n = n[:11] + (TMAX,) + n[12:]
        core = n[:9]
        pt = points.get(core)
        if pt is None:
            pt = points[core] = [set(), 0, None]
        tstate = n[9:]
        if pt[2] is None:
            if tstate in pt[0] or len(pt[0]) < EXACT_PER_POINT:
                pt[0].add(tstate)
                return n
            pres = {t[0] for t in pt[0]} | {n[9]}
            pt[2] = [min(t[1] for t in pt[0]), max(t[2] for t in pt[0]),
                     any(t[3] for t in pt[0]), frozenset().union(*(t[4] for t in pt[0])),
                     n[9] if len(pres) == 1 else None]
        h = pt[2]
        lo, hi = min(h[0], n[10]), max(h[1], n[11])
        dd, taint = h[2] or n[12], h[3] | n[13] | {R_MERGE}
        pre = h[4] if h[4] == n[9] else None
        if [lo, hi, dd, taint, pre] != h:
            pt[1] += 1
            if pt[1] > MERGES_PER_POINT and lo > 0:
                lo, taint = 0, taint | {R_LOOP}
            pt[2] = [lo, hi, dd, taint, pre]
        return core + (pre, lo, hi, dd, taint)

    # ---- report --------------------------------------------------------------------
    def segment(self, s):
        """Program counters from the last anchor before state s (a twait) up to it."""
        pcs = []
        p = self.parent.get(s)
        while p is not None:
            pcs.append(p[0])
            ins = self.words[p[0]] if p[0] < len(self.words) else 0
            if ins >> 12 in (0x9, 0xA) or ins == 2:
                break
            p = self.parent.get(p)
        return pcs[::-1]

    def verdict(self):
        if self.no_twait:
            return "NO-DEADLINE"
        if any(t["cls"] in ("late", "cond") for t in self.twaits.values()):
            return "VIOLATION"
        if self.reasons.keys() & {R_BUDGET, R_IMAGE, R_FROZEN}:
            return "UNDECIDED"
        if any(t["cls"] != "ok" for t in self.twaits.values()):
            return "UNDECIDED"
        return "PASS" if self.twaits else "NO-DEADLINE"

    def undecided_reasons(self):
        r = set()
        for t in self.twaits.values():
            if t["cls"] == "maybe":
                r |= t["taint"]
        if not self.no_twait:
            r |= self.reasons.keys() & {R_BUDGET, R_IMAGE, R_FROZEN}
        return sorted(r)


def analyse(text, defines=None, data=None, data_default=None, wait_max=None, harts=None):
    """Returns a dict: verdict, harts {n: {...}}, words. `data` maps load/store addresses
    to the bytes the host wrote with DATA_W; data_default is the value of every other data
    memory byte (None: unknown)."""
    words, labels = assemble(text, defines)
    lines = source_lines(text)
    assert len(lines) == len(words), "line map does not match the assembler"
    entries = {0: 0}
    if "hart1" in labels:
        entries[1] = labels["hart1"]
    if harts is not None:
        entries = {h: (labels.get("hart1", 0) if h else 0) for h in harts}
    mem = {} if data_default is None else {k: data_default for k in range(128)}
    for a, v in (data or {}).items():
        k = data_key(a)
        if k is None:
            raise AsmError(f"--data address {a:#x} is in the frame buffer")
        mem[k] = v & 0xFF
    written, first_level = set(), {}
    while True:   # until the set of data bytes the firmware itself changes is stable
        runs = {}
        for h, e in entries.items():
            for i in range(first_level.get(h, 0), len(LEVELS)):
                runs[h] = Analysis(words, lines, e, mem, written, wait_max, LEVELS[i]).run()
                first_level[h] = i   # a later round knows more is unknown: do not start lower
                if R_BUDGET not in runs[h].reasons:
                    break
        new = set().union(*(a.written for a in runs.values()))
        if new <= written:
            break
        written |= new
    order = ["NO-DEADLINE", "PASS", "UNDECIDED", "VIOLATION"]
    kinds = set()
    image = hashlib.sha256(b"".join(w.to_bytes(2, "big") for w in words)).hexdigest()
    res = {"words": len(words), "image_sha256": image, "harts": {}, "written": sorted(map(str, written)),
           "assumed": dict(data={f"{k:#04x}": v for k, v in sorted((data or {}).items())},
                           data_default=data_default, wait_max=wait_max)}
    for h, a in runs.items():
        tw = []
        for pc in sorted(a.twaits):
            t = a.twaits[pc]
            item = dict(pc=pc, line=lines[pc][0], cls=t["cls"], slack=t["slack"],
                        reasons=sorted(t["taint"]) if t["cls"] == "maybe" else [])
            if t["cls"] in ("late", "cond"):
                seg = a.segment(t["state"])
                every = t["cls"] == "late" and t["state"] not in a.approx
                item["cls"], item["kind"] = "late", "every-run" if every else "worst-path"
                item["timeout"] = any(words[p] >> 12 == 8 and words[p] & 2 for p in seg)
                item["segment"] = dict(anchor_line=lines[seg[0]][0] if seg else None,
                                       anchor_text=lines[seg[0]][1] if seg else None,
                                       instructions=max(len(seg) - 1, 0),
                                       period=t["state"][5], prescale=t["state"][6])
                kinds.add(item["kind"])
            tw.append(item)
        n_tw = sum(1 for w in words if w == 2)
        res["harts"][h] = dict(entry=a.entry, verdict=a.verdict(), states=a.nstates,
                               join=a.regs_per_anchor,
                               twaits=tw, twaits_in_image=n_tw,
                               reasons=a.undecided_reasons(),
                               other={} if a.no_twait else
                               {r: sorted(lines[p][0] if p < len(lines) else -1 for p in pcs)
                                for r, pcs in a.reasons.items()})
    res["verdict"] = max((r["verdict"] for r in res["harts"].values()), key=order.index)
    res["reasons"] = sorted(set().union(*(r["reasons"] for r in res["harts"].values())))
    res["kind"] = ("every-run" if "every-run" in kinds else "worst-path") if kinds else None
    return res


def report(res, name, verbose=False, out=sys.stdout):
    p = lambda *a: print(*a, file=out)
    p(f"{name}: {res['verdict']}" + (f" ({res['kind']})" if res["kind"] else "") + f"  ({res['words']} words)")
    for h, r in res["harts"].items():
        ok = [t for t in r["twaits"] if t["cls"] == "ok"]
        slack = min((t["slack"] for t in ok), default=None)
        p(f"  hart {h} (entry {r['entry']}): {r['verdict']}, {len(r['twaits'])} twait reached, "
          f"{len(ok)} always in time" + (f", least margin {slack} timer unit(s)" if ok else "")
          + f", {r['states']} states"
          + (f", registers joined at anchors after {r['join']} states" if r["join"] else ""))
        for t in r["twaits"]:
            if t["cls"] == "ok" and not verbose:
                continue
            if t["cls"] == "ok":
                p(f"    line {t['line']}: in time, margin {t['slack']}")
            elif t["cls"] == "late":
                s = t["segment"]
                p(f"    line {t['line']}: LATE ({t['kind']}). {s['instructions']} instruction(s) run after the "
                  f"anchor at line {s['anchor_line']} ({s['anchor_text']}), period {s['period']} unit(s) of "
                  f"{1 << s['prescale']} tick(s)"
                  + ("; a waitp.to on the way had used the period up" if t["timeout"] else
                     "; at most period - 1 fit"))
            else:
                p(f"    line {t['line']}: not decided: {', '.join(t['reasons'])}")
        for r_, ls in r["other"].items():
            if r_ in (R_BUDGET, R_IMAGE, R_FROZEN, R_JTAB):
                p(f"    {r_} at line(s) {ls[:8]}")
    for r_ in res["reasons"]:
        p(f"  reason {r_}: {REASON_TEXT[r_]}")


def parse_kv(items, what):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        try:
            out[k.strip() if what == "define" else int(k, 0)] = int(v, 0)
        except ValueError:
            raise SystemExit(f"bad {what} {it!r}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="+", help="one file: full report; several: one line each and totals")
    ap.add_argument("-D", "--define", action="append", metavar="NAME=VALUE", help="override a .equ")
    ap.add_argument("--data", action="append", metavar="ADDR=VALUE",
                    help="data memory byte the host writes with DATA_W before the run")
    ap.add_argument("--data-default", type=lambda v: int(v, 0), default=None, metavar="V",
                    help="value of every data memory byte not given with --data (0: as after a hard reset)")
    ap.add_argument("--wait-max", type=int, default=None, metavar="TICKS",
                    help="assume every stalling instruction ends within TICKS ticks")
    ap.add_argument("--harts", help="harts to check, e.g. 0 or 0,1 (default: 0, and 1 if a hart1 label exists)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true", help="list every twait")
    args = ap.parse_args()
    opts = (parse_kv(args.define, "define"), parse_kv(args.data, "data"), args.data_default,
            args.wait_max, [int(h) for h in args.harts.split(",")] if args.harts else None)
    worst, table, counts, why = 0, {}, {}, {}
    for path in args.input:
        try:
            with open(path, encoding="utf8") as f:
                res = analyse(f.read(), *opts)
        except (AsmError, OSError) as e:
            print(f"{path}: {e}", file=sys.stderr)
            sys.exit(3)
        table[path] = res
        v = res["verdict"] + (f"({res['kind']})" if res["verdict"] == "VIOLATION" else "")
        counts[v] = counts.get(v, 0) + 1
        for r in res["reasons"] if res["verdict"] == "UNDECIDED" else []:
            why[r] = why.get(r, 0) + 1
        worst = max(worst, {"PASS": 0, "NO-DEADLINE": 0, "VIOLATION": 1, "UNDECIDED": 2}[res["verdict"]])
        if args.json:
            continue
        if len(args.input) == 1:
            report(res, os.path.basename(path), args.verbose)
        else:
            print(f"{os.path.basename(path):28s} {v:21s} " + " ".join(
                f"h{h}:{r['verdict']}({sum(t['cls'] == 'ok' for t in r['twaits'])}/{len(r['twaits'])})"
                for h, r in res["harts"].items()) + ("  " + ",".join(res["reasons"]) if res["reasons"] else ""),
                flush=True)
    if args.json:
        json.dump(table if len(args.input) > 1 else res, sys.stdout, indent=1)
        print()
    elif len(args.input) > 1:
        print("total", len(args.input), " ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        print("undecided programs per reason:", " ".join(f"{k}={v}" for k, v in sorted(why.items())))
    sys.exit(worst)


if __name__ == "__main__":
    main()
