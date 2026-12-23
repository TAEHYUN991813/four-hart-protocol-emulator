# 두 hart barrel 코어를 클록 단위로 돌리는 참조 모델 기계(핀 동기화, 호스트 FIFO, 데이터 메모리 포함)
"""Clock-level machine of the protocol emulator core.

Time (docs/architecture.md "Timing"): the clock is 50 MHz and hart 0 and hart 1 own
alternating clocks, hart 0 first after a soft reset, so each hart gets one tick every two
clocks. One call of Machine.step() is one rising clock edge: the hart that owns the edge
runs one instruction (or stalls), the host FIFO events of that edge are applied, and the
two input synchronizer flip-flops shift. All reads in an edge see the state before it.

Scope: hart state (r0-r7, PC, return address, Z, C, halted, late, timer, period, freeze,
CRC, polynomial, timer prescale and its unit count, the hart's own pin outputs and output
enables), the shared data memory and frame buffer (as plain memory: the capture and the
Ethernet engines are idle), the two 4-byte host FIFOs, general outputs, the launcher
reference selection and the input synchronizers. The pins are the wired AND of the two
harts' drives (docs/dual_role.md). capon, rxarm, txframe, plaunch and plaunchr raise
NotModeled.

The external bus is the one of test/tb.v: a pin the chip drives shows the chip's level,
else the level the test drives, else the pull-up (1).
"""
import os
import sys
from collections import deque

from .isa import decode, disasm

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tickgen_model import TickGen  # noqa: E402  (tools/tickgen_model.py, clock exact to pe_tickgen.v)
from su_model import FIELDS as SU_FIELDS, ShiftUnit  # noqa: E402,F401  (tools/su_model.py, pe_pblock.v)


class Hart:
    __slots__ = ("id", "r", "pc", "lr", "z", "c", "halted", "late", "tmr", "per", "frz",
                 "crc", "poly", "psc", "pre", "out", "oe", "npc", "ntmr", "npre", "hp")

    def __init__(self, hid):
        self.id = hid
        self.r = [0] * 8  # the register file has no soft reset
        self.clear(0)

    def clear(self, pc):
        """Soft reset of the hart control state; r0-r7 keep their values."""
        self.pc, self.lr = pc, 0
        self.z = self.c = self.halted = self.late = self.frz = False
        self.tmr = self.per = self.crc = self.poly = 0
        self.psc = self.pre = 0  # timer unit 2^psc ticks; pre counts the ticks of a unit
        self.out = self.oe = 0   # this hart's pin outputs and output enables
        self.hp = None           # a .h pin write waiting for the next clock: (out, oe)

    def ptick(self):
        """The last tick of a timer unit: the count drops and a period can end only here."""
        mask = (1 << self.psc) - 1
        return (self.pre & mask) == mask

    def state(self):
        return (self.pc, self.lr, int(self.z), int(self.c), int(self.halted), int(self.late),
                self.tmr, self.per, int(self.frz), self.crc, self.poly, self.psc, self.pre,
                self.out, self.oe, tuple(self.r))


class Periph:
    """Core-side view of the capture, Ethernet and launcher blocks; idle (as after reset)."""

    def __init__(self):
        self.tx_busy = self.rx_own = self.rx_done = self.rx_crc_ok = False
        self.rx_len = 0
        self.cap_state = 0

    def cap_stop(self):
        self.cap_state = 0

    def fb_locked(self):
        # "dropped while the capture is armed or running, while the transmitter is busy
        # and while the receiver owns the buffer"
        return self.cap_state != 0 or self.tx_busy or self.rx_own


STATE_FIELDS = ("pc", "lr", "z", "c", "halted", "late", "tmr", "per", "frz", "crc", "poly",
                "psc", "pre", "out", "oe", "regs")
# The registers of a hart's tick generator (pe_tickgen.v), as Machine.tg_state() returns them.
TG_FIELDS = ("n", "cnt", "k", "m", "acc", "last", "xc", "pend", "late")


class Machine:
    def __init__(self, prog, dmem=None, fb=None, start1=0, cov=None, trace=0, shm=None, su=True,
                 su_adv=True):
        self.prog = list(prog) + [0] * (1024 - len(prog))
        # The core's shared SRAM, 1 KB (branch int5): data memory at bytes 0x000-0x07F,
        # frame buffer at 0x200-0x27F, the rest reached by ldx/stx only.
        self.shm = list(shm) if shm is not None else [0] * 1024
        if dmem is not None:
            self.shm[0:128] = list(dmem)
        if fb is not None:
            self.shm[0x200:0x280] = list(fb)
        self.start1 = start1
        self.harts = [Hart(0), Hart(1)]
        self.harts[1].pc = start1
        self.periph = Periph()
        self.slot = 0
        self.gpo = 0
        self.pin_out = self.pin_oe = 0  # pad registers (see _pads)
        self.pel_ref_pin = self.pel_ref_pol = 0
        self.in_fifo, self.out_fifo = deque(), deque()
        self.pins_m = self.pins_s = self.gpi_m = self.gpi_s = 0
        self.su_pin_s = self.su_pin_m = 0   # su_pin_s, su_pin_m: the unit's inputs one clock later (retiming, 11-26)
        self.clock = 0
        self.pushed = []      # (clock, hart, byte) of every txb
        self.host_rx = []     # bytes the host popped, in order
        self.host_dropped = 0  # host bytes pushed into a full FIFO
        self.stores = []      # (clock, hart, address, byte, kept) of every st
        self.cov = cov
        self.outcome = None
        self.trace = deque(maxlen=trace) if trace else None
        self.last_exec = None  # (hart, row name, stall cause) of the last edge, or None
        self.late = None       # (hart, rd, byte) of a load at this edge, written at the next
        # Peer FIFOs (Chip, branch int5): the queue this core pops and the one it pushes,
        # the counts before the edge and the bytes pushed in this edge.
        self.peer_in, self.peer_out = deque(), deque()
        self.peer_avail = self.peer_room = 0
        self.peer_push = []
        self.wr_gpo = self.wr_sel = None
        # Delay line registers (branch int5 part D1): eight bytes {enable, 0, tap}, the
        # write of this edge (register, byte) and what dlyr.cal reads: in range, 25 taps
        # per clock (the RTL's tap of 770 ps at a 20 ns clock, docs/dly.md).
        self.dly = [0] * 8
        self.wr_dly = None
        # Debug unit (branch int6): an injected word (slot, word) waits for its hart's clock.
        self.inj = None
        self.evf = 0   # event flags 7 to 4 of this core (evs, evc, waite; branch int6)
        self.dly_cal = 0x99
        # The launcher's period estimate, 23 bits (pelper, v4). The launcher is not modeled:
        # the lockstep test sets this from the RTL before every edge.
        self.pel_per = 0
        # Fractional tick generators, one per hart (int6, docs/tickgen.md): stepped at every
        # edge with run = the hart's run bit and not halted; tg_in[h] are the write and take
        # inputs of this edge, left by the executing hart's tfn/tfk/tfm/twait.f.
        self.tg = [TickGen(), TickGen()]
        self.tg_in = [{}, {}]
        # Shift unit (docs/pblock.md): core 0's has ADV 1, core 1's ADV 0 (su_adv False). su_owner
        # is the hart of this core the host named (SU_OWN bit 0 for core 0, bit 1 for core 1);
        # su_in the owner's access of this edge (pbread/pbwrite), the unit steps at every edge after
        # the instruction. su_drive: its pin flip-flops before the edge, which the pad registers
        # take at the edge (0 in a soft reset).
        self.su = ShiftUnit(adv=su_adv) if su else None
        self.su_owner = 0
        self.su_in = {}
        self.su_drive = (0, 0)
        self.c_in = False      # C before the instruction of the last edge (coverage)

    # ---------------------------------------------------------------- pins
    # A pin is driven when either hart enables it; it is low when either drives it low and
    # high when one drives it high and none low (wired AND). The RTL registers the pads
    # (pin_out, pin_oe) from the next values of the hart registers, so after every edge
    # they are these functions of the hart registers as they now stand, except for the two
    # staged moves of _pads() (docs/dual_role.md, Pad timing).
    # The shift unit is one more driver of the wired AND (su_drive = its out, oe).
    def want_oe(self):
        h0, h1 = self.harts
        return (h0.oe | h1.oe | self.su_drive[1]) & 0xFF

    def want_out(self):
        h0, h1 = self.harts
        so, se = self.su_drive
        low = (h0.oe & ~h0.out) | (h1.oe & ~h1.out) | (se & ~so)
        high = (h0.oe & h0.out) | (h1.oe & h1.out) | (se & so)
        return high & ~low & 0xFF

    def _pads(self):
        """Pad registers after an edge. Release to high: the output bit first, the enable
        one clock later; high to release: the enable first, the output bit one clock later.
        No pad changes both bits at one edge in these moves."""
        w_out, w_oe = self.want_out(), self.want_oe()
        up_first = ~self.pin_oe & ~self.pin_out & w_oe & w_out & 0xFF
        down_first = self.pin_oe & self.pin_out & ~w_oe & 0xFF
        self.pin_out = w_out | down_first
        self.pin_oe = w_oe & ~up_first & 0xFF

    # ---------------------------------------------------------------- memory map
    def _region(self, addr):
        if addr < 0x20:
            return "dm_lo"
        if addr < 0xA0:
            return "fb"
        return "dm_hi"

    @property
    def dmem(self):
        return self.shm[0:128]

    @property
    def fb(self):
        return self.shm[0x200:0x280]

    @staticmethod
    def shm_byte(addr):
        """The shared SRAM byte of a ld/st address."""
        return (addr & 0x7F) if (addr < 0x20 or addr >= 0xA0) else 0x200 + addr - 0x20

    def load(self, h, addr):
        reg = self._region(addr)
        self._mem_event(h, "ld", addr, reg)
        return self.shm[self.shm_byte(addr)]

    def store(self, h, addr, value):
        reg = self._region(addr)
        self._mem_event(h, "st", addr, reg)
        kept = True
        if reg == "fb" and self.periph.fb_locked():
            kept = False
        else:
            self.shm[self.shm_byte(addr)] = value
        self.stores.append((self.clock, h.id, self.shm_byte(addr), value, kept))

    def load_x(self, h, b):
        self._mem_event(h, "ldx", b, "x")
        return self.shm[b]

    def store_x(self, h, b, value):
        """stx: pages 2 and 3 (the frame buffer area) follow the frame buffer rule."""
        self._mem_event(h, "stx", b, "x")
        kept = not (b >= 0x200 and self.periph.fb_locked())
        if kept:
            self.shm[b] = value
        self.stores.append((self.clock, h.id, b, value, kept))

    def _mem_event(self, h, kind, addr, reg):
        self.outcome = reg
        if self.cov is not None:
            self.cov.mem(self.clock, h.id, kind, addr)

    # ---------------------------------------------------------------- environment
    def bus(self, ext_out, ext_oe):
        oe = self.pin_oe
        return ((self.pin_out & oe) | (ext_out & ext_oe & ~oe) | (~oe & ~ext_oe)) & 0xFF

    def soft_reset(self):
        self.harts[0].clear(0)
        self.harts[1].clear(self.start1)
        self.slot = 0
        self.gpo = 0
        self.pel_ref_pin = self.pel_ref_pol = 0
        self.dly[:] = [0] * 8
        self.evf = 0
        for t in self.tg:
            t.clear()
        self.in_fifo.clear()
        self.out_fifo.clear()
        self.peer_in.clear()
        self.peer_out.clear()
        self.periph = Periph()

    # ---------------------------------------------------------------- one clock edge
    def step(self, run=3, soft_rst=False, ext_out=0, ext_oe=0, gpi=0, host_push=None,
             host_pop=False, inject=None):
        """One rising edge. Inputs are the levels during the clock before the edge:
        run bits and soft reset from CTRL, the test's drive of the pins, ui[7:3], a byte
        the host offers to the input FIFO, and a host pop of the output FIFO."""
        if inject is not None:
            self.inj = inject
        bus = self.bus(ext_out, ext_oe)
        popped, pend = self._edge(run, soft_rst, host_push, host_pop)
        if self.wr_dly is not None:
            self.dly[self.wr_dly[0]] = self.wr_dly[1]
        if pend is not None:
            pend[0].r[pend[1]] = pend[2]
        self._pads()
        self.su_pin_s, self.su_pin_m = self.pins_s, self.pins_m
        self.pins_s, self.pins_m = self.pins_m, bus
        self.gpi_s, self.gpi_m = self.gpi_m, gpi & 0x1F
        self.clock += 1
        return popped

    def _edge(self, run, soft_rst, host_push, host_pop):
        """The core's part of an edge: the owning hart's instruction, the host FIFO events,
        the slot. Returns (byte popped by the host, the load write of the last edge)."""
        popped = None
        self.last_exec = None
        self.wr_gpo = self.wr_sel = self.wr_dly = None
        self.peer_avail, self.peer_room = len(self.peer_in), 4 - len(self.peer_out)
        self.peer_push = []
        pend, self.late = self.late, None  # the load of the last edge, written at this one
        self.tg_in = [{}, {}]
        self.su_in = {}
        su = self.su
        self.su_drive = (0, 0) if (soft_rst or su is None) else (su.pin_out, su.pin_oe)
        if soft_rst:
            self.soft_reset()  # no instruction runs in the soft reset cycle
            self.inj = None
            if su is not None:
                su.step(pins_in=self.su_pin_s, pins_pre=self.su_pin_m, clear=True)
        else:
            tg_run = [bool((run >> i) & 1) and not self.harts[i].halted for i in (0, 1)]
            in_n0, out_n0 = len(self.in_fifo), len(self.out_fifo)
            # A .h write of the last clock lands now, in its hart's own pair.
            for x in self.harts:
                if x.hp is not None:
                    o, e, mo, me = x.hp
                    x.out = (x.out & ~mo & 0xFF) | (o & mo)
                    x.oe = (x.oe & ~me & 0xFF) | (e & me)
                    x.hp = None
            h = self.harts[self.slot]
            if self.inj is not None and self.inj[0] == self.slot:
                # The injected word runs whatever run and halt say (pe_dbg, pe_core).
                word, self.inj = self.inj[1], None
                self._exec(h, word)
            elif (run >> self.slot) & 1 and not h.halted:
                self._exec(h)
            if host_push is not None:
                if in_n0 < 4:
                    self.in_fifo.append(host_push)
                else:
                    self.host_dropped += 1
                if self.cov is not None:
                    self.cov.host_push(in_n0 < 4)
            if host_pop and out_n0 > 0:
                popped = self.out_fifo.popleft()
                self.host_rx.append(popped)
            for i in (0, 1):
                self.tg[i].step(run=tg_run[i], **self.tg_in[i])
            if su is not None:
                su.step(pins_in=self.su_pin_s, pins_pre=self.su_pin_m, **self.su_in)
            self.slot ^= 1
        return popped, pend

    def set_tg_state(self, i, values):
        """Set hart i's tick generator from values in the order of TG_FIELDS (a test bench
        taking the RTL state as the model's start)."""
        t = self.tg[i]
        t.n, t.cnt, t.k, t.m, t.acc, last, xc, pend, late = values
        t.last, t.xc, t.pend, t.late = bool(last), bool(xc), bool(pend), bool(late)

    def set_su_state(self, values, owner):
        """Set the shift unit from values in the order of su_model.FIELDS and its owner hart
        (a test bench taking the RTL state as the model's start)."""
        self.su.set_state(values)
        self.su_owner = owner

    def tg_state(self, i):
        """State of hart i's tick generator, in the order of TG_FIELDS."""
        t = self.tg[i]
        return (t.n, t.cnt, t.k, t.m, t.acc, int(t.last), int(t.xc), int(t.pend), int(t.late))

    def _exec(self, h, inj=None):
        word = self.prog[h.pc] if inj is None else inj
        row, args = decode(word)
        h.npc = (h.pc & 0x200) | ((h.pc + 1) & 0x1FF)
        h.ntmr = h.tmr - 1 if h.tmr and not h.frz and h.ptick() else h.tmr
        h.npre = (h.pre + 1) & ((1 << h.psc) - 1)
        self.outcome = None
        self.c_in = h.c
        stall = row.fn(self, h, *args)
        if self.trace is not None:
            self.trace.append((self.clock, h.id, h.pc, word, row.name, stall))
        if self.cov is not None:
            self.cov.exec(self, h, row, args, stall)
        # An injected word leaves the PC alone unless it is jmp or ljmp.
        if stall is None and (inj is None or row.name in ("jmp", "ljmp")):
            h.pc = h.npc
        h.tmr = h.ntmr
        h.pre = h.npre
        self.last_exec = (h.id, row.name, stall)

    # ---------------------------------------------------------------- helpers
    def run(self, max_clocks, stim=None, run_bits=3):
        """Run without an RTL partner: soft reset, then step until both running harts
        halt. stim(machine) returns the step() keyword inputs for the next edge."""
        self.step(soft_rst=True, run=0)
        for _ in range(max_clocks):
            kw = stim(self) if stim else {}
            kw.setdefault("run", run_bits)
            self.step(**kw)
            if all(self.harts[i].halted for i in (0, 1) if (run_bits >> i) & 1):
                return True
        return False

    def format_trace(self):
        if not self.trace:
            return "(no trace)"
        out = []
        for clk, hid, pc, word, name, stall in self.trace:
            out.append(f"  clk {clk:6d} h{hid} pc {pc:3d} {word:04x} {disasm(word):24s}"
                       + (f" stall({stall})" if stall else ""))
        return "\n".join(out)


class Chip:
    """The chip of branch int5: core 0 (harts 0, 1) and core 1 (harts 2, 3), each a
    Machine with its own program, shared SRAM and host FIFOs, stepping on the same edges.
    Shared: the pins (the wired AND of all four harts' drives, one set of pad registers),
    the general outputs and the launcher reference (a write of core 0 wins over core 1's
    in the same clock), the input synchronizers, and two peer FIFOs of four bytes (core
    0's txp to core 1's rxp, and back)."""

    def __init__(self, prog0, prog1=(), start1=0, start3=0, shm0=None, shm1=None, cov=None,
                 trace=0):
        self.cores = [Machine(prog0, start1=start1, shm=shm0, cov=cov, trace=trace),
                      Machine(prog1, start1=start3, shm=shm1, trace=trace, su_adv=False)]
        c0, c1 = self.cores
        p01, p10 = deque(), deque()
        c0.peer_out, c0.peer_in = p01, p10
        c1.peer_out, c1.peer_in = p10, p01
        self.p01, self.p10 = p01, p10
        c1.dly = c0.dly   # one set of delay line registers
        self.pin_out = self.pin_oe = 0
        self.clock = 0

    @property
    def harts(self):
        return self.cores[0].harts + self.cores[1].harts

    def want(self):
        hs = self.harts
        oe = low = high = 0
        for m in self.cores:                # the shift units of core 0 and core 1
            so, se = m.su_drive
            oe, low, high = oe | se, low | (se & ~so), high | (se & so)
        for h in hs:
            oe |= h.oe
            low |= h.oe & ~h.out
            high |= h.oe & h.out
        return (high & ~low) & 0xFF, oe & 0xFF

    def _pads(self):
        w_out, w_oe = self.want()
        up_first = ~self.pin_oe & ~self.pin_out & w_oe & w_out & 0xFF
        down_first = self.pin_oe & self.pin_out & ~w_oe & 0xFF
        self.pin_out = w_out | down_first
        self.pin_oe = w_oe & ~up_first & 0xFF
        for m in self.cores:
            m.pin_out, m.pin_oe = self.pin_out, self.pin_oe

    def bus(self, ext_out, ext_oe):
        oe = self.pin_oe
        return ((self.pin_out & oe) | (ext_out & ext_oe & ~oe) | (~oe & ~ext_oe)) & 0xFF

    def step(self, run=0xF, soft_rst=False, ext_out=0, ext_oe=0, gpi=0, host_push=None,
             host_pop=False, host_core=0, inject=None):
        """One rising edge of the chip; run has the four run bits (CTRL bits 0, 1, 3, 4 as
        bits 0 to 3), the host FIFO events go to core host_core."""
        if inject is not None:   # (hart 0 to 3, word)
            self.cores[inject[0] >> 1].inj = (inject[0] & 1, inject[1])
        bus = self.bus(ext_out, ext_oe)
        c0, c1 = self.cores
        out = []
        for k, m in enumerate(self.cores):
            hp = host_push if host_core == k else None
            out.append(m._edge((run >> (2 * k)) & 3, soft_rst, hp, host_pop and host_core == k))
        for m in self.cores:
            m.peer_out.extend(m.peer_push)
        # Shared registers: core 0's write of this clock wins.
        if not soft_rst:
            gpo = c0.wr_gpo if c0.wr_gpo is not None else c1.wr_gpo if c1.wr_gpo is not None \
                else c0.gpo
            sel = c0.wr_sel if c0.wr_sel is not None else c1.wr_sel if c1.wr_sel is not None \
                else (c0.pel_ref_pin, c0.pel_ref_pol)
            for m in self.cores:
                m.gpo = gpo
                m.pel_ref_pin, m.pel_ref_pol = sel
            # Delay line registers: core 1's write first, so core 0's of the same register wins.
            for m in (c1, c0):
                if m.wr_dly is not None:
                    c0.dly[m.wr_dly[0]] = m.wr_dly[1]
        for popped, pend in out:
            if pend is not None:
                pend[0].r[pend[1]] = pend[2]
        self._pads()
        for m in self.cores:
            m.su_pin_s, m.su_pin_m = m.pins_s, m.pins_m
            m.pins_s, m.pins_m = m.pins_m, bus
            m.gpi_s, m.gpi_m = m.gpi_m, gpi & 0x1F
            m.clock += 1
        self.clock += 1
        return out[host_core][0]
