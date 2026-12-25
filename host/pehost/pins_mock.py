# 실물이나 시뮬레이터 없이 CPython 에서 host 라이브러리를 돌리기 위한 모의 핀 계층(host SPI 명령 해석 + 참조 모델 ISS 코어 + 단순 캡처)
# SPDX-License-Identifier: Apache-2.0
"""Pin layer over a Python model of the chip, for CPython on a PC.

The two cores are the reference model of tools/peiss (docs/iss.md, peiss.Chip: core 0
with harts 0 and 1, core 1 with harts 2 and 3), stepped one clock at a time; around them
this file models what the host library needs and no more:

- the host SPI at the pins (CS_N, SCK, MOSI in ui; MISO and data-ready in uo, the latter
  for core 0 as in the RTL), with the commands CTRL, START1, START3, STATUS, STATUS2,
  PROG_W/R, DATA_W/R, FIFO_W/R of both cores, CAP_CFG/ARM/R/STOP, FRAME_W;
- the capture without trigger and without pre-trigger at prescale 0, default and deep.

It is a model written from the documents, not the RTL: the RTL simulation
(test/test_host_bringup.py) is the check of the library, this is the quick one. The
Ethernet and USB line units, the launcher and capture triggers are not modeled; commands
for them are accepted and do nothing.

Fault for control runs: chip.prog_stuck = (and_mask, or_mask), applied to every program
word of core 0 read by the core and the host (pin faults: pins.FaultPins around this layer).
"""
import os
import re
import sys

from .pins import Pins

_TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools")
_SPI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "pe_hostif.v")


def _src_rtl_rev():
    """RTL_REV of src/pe_hostif.v, read from the source so the model follows every revision."""
    with open(_SPI, encoding="utf8") as f:
        return int(re.search(r"localparam \[7:0\] RTL_REV = 8'h([0-9A-Fa-f]{2});", f.read()).group(1), 16)


def _chip():
    if _TOOLS not in sys.path:
        sys.path.insert(0, _TOOLS)
    from peiss.machine import Chip
    return Chip


class ChipModel:
    RTL_REV = _src_rtl_rev()   # STATUS byte 11, read from src/pe_hostif.v

    def __init__(self):
        self.c = _chip()([])
        self.prog_stuck = (0xFFFF, 0x0000)
        self.reset()

    @property
    def m(self):
        """Core 0 (harts 0 and 1); the pins, the general outputs and the capture are seen
        through it."""
        return self.c.cores[0]

    def reset(self):
        c0, c1 = self.c.cores
        self.c = _chip()(c0.prog, c1.prog, shm0=c0.shm, shm1=c1.shm)
        self.run = 0      # CTRL bits 0, 1 (core 0) and 3, 4 (core 1)
        self.start1 = 0
        self.start3 = 0
        self.wdrop = 0
        self.state = "CMD"
        self.core = 0     # the core of the memory or FIFO command in progress
        self.selected = False
        self.sck = 0
        self.nbits = 0
        self.sr = 0
        self.tx = 0
        self.addr = 0
        self.hi = 0
        self.idx = 0
        self.out_sent = False
        self.cap_mask = 0xFF
        self.cap_deep = False
        self.cap_cfg = 0
        self.cap_state = 0
        self.cap_deep_on = 0
        self.cap_count = 0
        self.cap_dt = 0
        self.cap_last = 0
        self.cap_rdeep = False
        self.cap_lo = False
        self.deep = [0] * 512
        self.ext_out = self.ext_oe = 0
        self.gpi = 0

    def _run4(self):
        """The run bits as peiss.Chip.step takes them: harts 0 to 3 in bits 0 to 3."""
        return (self.run & 3) | ((self.run >> 1) & 0xC)

    def _running(self, core):
        return (self._run4() >> (2 * core)) & 3 != 0

    # ------------------------------------------------------------------ clocks
    def clocks(self, n):
        for _ in range(n):
            self.c.step(run=self._run4(), ext_out=self.ext_out, ext_oe=self.ext_oe, gpi=self.gpi)
            if self.cap_state:
                self._capture(self.m.pins_s)

    def _capture(self, pins):
        changed = (pins ^ self.cap_last) & self.cap_mask
        self.cap_last = pins
        if self.cap_state == 1:
            if not changed:
                return
            self.cap_state = 2
            self._entry(pins, 0)
        elif changed or self.cap_dt == 255:
            self._entry(pins, self.cap_dt)
        else:
            self.cap_dt += 1

    def _entry(self, pins, dt):
        k = self.cap_count
        if self.cap_deep_on:
            self.deep[k] = (pins << 8) | dt
        else:
            self.m.shm[0x200 + 2 * k], self.m.shm[0x201 + 2 * k] = pins, dt   # frame buffer (peiss Machine)
        self.cap_count += 1
        self.cap_dt = 0
        if self.cap_count == (512 if self.cap_deep_on else 32):
            self.cap_state = 0

    # ------------------------------------------------------------------ pins
    def set_ui(self, ui):
        self.gpi = (ui >> 3) & 0x1F
        cs_n, sck, mosi = (ui >> 1) & 1, ui & 1, (ui >> 2) & 1
        if cs_n:
            self.selected = False
            self.state = "CMD"
            self.nbits = 0
            self.tx = 0
        else:
            self.selected = True
            if sck and not self.sck:
                self.sr = ((self.sr << 1) | mosi) & 0xFF
                self.nbits += 1
                if self.nbits == 8:
                    self.nbits = 0
                    self.tx = self._byte(self.sr) & 0xFF
            elif not sck and self.sck and self.nbits:
                self.tx = (self.tx << 1) & 0xFF
        self.sck = sck

    def uo(self):
        miso = (self.tx >> 7) & 1 if self.selected else 0
        return ((self.m.gpo & 0x3F) << 2) | (2 if self.m.out_fifo else 0) | miso

    def uio(self):
        return self.c.bus(self.ext_out, self.ext_oe)

    # ------------------------------------------------------------------ host SPI
    def _prog(self, a, core=0):
        w = self.c.cores[core].prog[a & 0x3FF]
        return (w & self.prog_stuck[0]) | self.prog_stuck[1] if core == 0 else w

    def _data(self, a, core=0):
        a &= 0xFF
        return self.c.cores[core].dmem[a & 0x7F] if a < 0x20 or a >= 0xA0 else 0

    def _status(self, i, core=0):
        """STATUS (core 0) or STATUS2 (core 1, ID 0x51): the hart fields of that core."""
        m = self.c.cores[core]
        h0, h1 = m.harts
        run = (self._run4() >> (2 * core)) & 3
        raw = [0x50] * 16
        raw[0] = ((int(h1.halted) << 7) | (int(h0.halted) << 6) | (run << 4) | self.cap_state)
        raw[1] = h0.pc & 0xFF
        raw[2] = h1.pc & 0xFF
        # a tick lost by a hart's generator (int6) joins its late flag, as in pe_core
        l0, l1 = h0.late or m.tg[0].late, h1.late or m.tg[1].late
        raw[3] = ((int(l1) << 7) | (len(m.in_fifo) << 4) | (int(l0) << 3) | len(m.out_fifo))
        raw[4] = self.cap_count & 0x3F
        raw[5] = 0x51 if core else 0x50
        # {0, 0, steal, wdrop, pc1[9], pc0[9], pc1[8], pc0[8]}
        raw[6] = ((self.wdrop << 4) | (((h1.pc >> 9) & 1) << 3) | (((h0.pc >> 9) & 1) << 2)
                  | (((h1.pc >> 8) & 1) << 1) | ((h0.pc >> 8) & 1))
        raw[7] = (0x80 if self.cap_count else 0) | (self.cap_deep_on << 6) | (self.cap_count >> 8)
        raw[8] = self.cap_count & 0xFF
        raw[9] = raw[10] = 0
        raw[11] = self.RTL_REV
        return raw[i & 15]

    def _byte(self, b):
        """One received byte; returns the byte the chip sends next."""
        s = self.state
        m = self.c.cores[self.core]
        running = self._running(self.core)
        if s == "FIFO_R" and self.out_sent and m.out_fifo:
            m.out_fifo.popleft()
        if s == "CMD":
            # the core 1 forms of the memory and FIFO commands: 0x14 to 0x17, 0x22, 0x23
            self.core = 1 if b in (0x05, 0x14, 0x15, 0x16, 0x17, 0x22, 0x23) else 0
            base = {0x14: 0x10, 0x15: 0x11, 0x16: 0x12, 0x17: 0x13, 0x22: 0x20, 0x23: 0x21}.get(b, b)
            self.state = {0x01: "CTRL", 0x02: "START1", 0x03: "STATUS", 0x04: "START3", 0x05: "STATUS",
                          0x10: "PW_ADDR", 0x11: "PR_ADDR", 0x12: "DW_ADDR", 0x13: "DR_ADDR",
                          0x20: "FIFO_W", 0x21: "FIFO_R", 0x30: "CAP_MASK", 0x32: "CR_ADDR",
                          0x40: "EW_ADDR"}.get(base, "CMD")
            m = self.c.cores[self.core]
            running = self._running(self.core)
            if b in (0x03, 0x05):
                self.idx = 0
            elif b == 0x31 and self.cap_state == 0:
                if self.cap_cfg & 0xEF:
                    raise NotImplementedError("mock capture: prescale 0, no pre-trigger only")
                self.cap_deep_on = 1 if self.cap_deep else 0
                self.cap_state, self.cap_count, self.cap_dt = 1, 0, 0
                self.cap_last = m.pins_s
            elif b == 0x32:
                self.cap_rdeep = False
            elif b == 0x33:
                self.cap_state = 0
        elif s == "CTRL":
            self.run = b & 0x1B
            if b & 4:
                self.wdrop = 0
                self.c.cores[0].start1 = self.start1
                self.c.cores[1].start1 = self.start3
                self.c.step(run=self._run4(), soft_rst=True, ext_out=self.ext_out, ext_oe=self.ext_oe,
                            gpi=self.gpi)
                for h in self.c.harts:
                    h.late = False
        elif s in ("START1", "START3"):
            # one byte: the address below 256; a second byte makes the first one bits 9:8
            setattr(self, s.lower(), b)
            self.state = s + "B"
        elif s in ("START1B", "START3B"):
            name = s[:-1].lower()
            setattr(self, name, ((getattr(self, name) & 3) << 8) | b)
        elif s == "STATUS":
            self.idx += 1
        elif s in ("PW_ADDR", "PR_ADDR", "DW_ADDR", "DR_ADDR", "EW_ADDR"):
            self.addr = b
            self.state = {"PW_ADDR": "PW_HI", "PR_ADDR": "PR_HI", "DW_ADDR": "DW", "DR_ADDR": "DR",
                          "EW_ADDR": "EW_HI"}[s]
        elif s == "PW_HI":
            self.hi, self.state = b, "PW_LO"
        elif s == "PW_LO":
            if not running:
                m.prog[self.addr & 0x3FF] = (self.hi << 8) | b
            else:
                self.wdrop = 1
            self.addr, self.state = (self.addr + 1) & 0x3FF, "PW_HI"
        elif s == "PR_HI":
            self.state = "PR_LO"
        elif s == "PR_LO":
            self.addr, self.state = (self.addr + 1) & 0x3FF, "PR_HI"
        elif s == "DW":
            a = self.addr & 0xFF
            if not running and (a < 0x20 or a >= 0xA0):
                m.shm[a & 0x7F] = b   # data memory: bytes 0 to 127 of the core's shared SRAM
            elif running and (a < 0x20 or a >= 0xA0):
                self.wdrop = 1
            self.addr = (self.addr + 1) & 0x1FF
        elif s == "DR":
            self.addr = (self.addr + 1) & 0x1FF
        elif s == "FIFO_W":
            if len(m.in_fifo) < 4:
                m.in_fifo.append(b)
        elif s == "CAP_MASK":
            self.cap_mask, self.state, self.idx = b, "CAP_PRE", 0
        elif s == "CAP_PRE":
            if self.idx == 0:
                self.cap_cfg, self.cap_deep = b, bool(b & 0x10)
            elif b:
                raise NotImplementedError("mock capture: no trigger")
            self.idx += 1
        elif s == "CR_ADDR":
            if b & 0x80 and not self.cap_rdeep:
                self.cap_rdeep, self.addr = True, (b & 1) << 8
            else:
                self.addr = (self.addr & 0x100) | b if self.cap_rdeep else b & 0x3F
                self.cap_lo, self.state = False, "CR_DATA"
        elif s == "CR_DATA":
            if self.cap_lo:
                self.addr = (self.addr + 1) & 0x1FF if self.cap_rdeep else (self.addr + 1) & 0x3F
            self.cap_lo = not self.cap_lo
        elif s == "EW_HI":
            self.hi, self.state = b, "EW_LO"
        elif s == "EW_LO":
            if self.cap_state == 0:
                k = self.addr & 0x3F
                m.shm[0x200 + 2 * k], m.shm[0x201 + 2 * k] = self.hi, b
            self.addr, self.state = (self.addr + 1) & 0x1FF, "EW_HI"

        # the byte the shift register loads for the next eight clocks
        s = self.state
        self.out_sent = s == "FIFO_R" and bool(m.out_fifo)
        if s == "STATUS":
            return self._status(self.idx, self.core)
        if s == "PR_HI":
            return 0 if running else self._prog(self.addr, self.core) >> 8
        if s == "PR_LO":
            return 0 if running else self._prog(self.addr, self.core) & 0xFF
        if s == "DR":
            return self._data(self.addr, self.core)
        if s == "FIFO_R":
            return m.out_fifo[0] if m.out_fifo else 0
        if s == "CR_DATA":
            if self.cap_rdeep:
                w = self.deep[self.addr & 0x1FF]
            else:
                k = self.addr & 0x3F
                w = (m.fb[2 * k] << 8) | m.fb[2 * k + 1]
            return w & 0xFF if self.cap_lo else w >> 8
        return 0


class MockPins(Pins):
    """Pin layer over ChipModel. Every ui() lets MIN_CLOCKS model clocks pass."""

    def __init__(self, chip=None, pulldown=0xFF):
        self.chip = chip or ChipModel()
        self.pulldown = pulldown  # lines the board pulls down unless pullups() names them
        self.host_oe = self.host_out = 0
        self._ext()
        self.hz = 0
        self.in_reset = False
        self.clocks = 0
        self.pulled = 0

    def _run(self, n):
        self.clocks += n
        if self.hz and not self.in_reset:
            # the core fetches its own program words through the same fault
            c = self.chip
            if c.prog_stuck != (0xFFFF, 0):
                good = c.m.prog
                c.m.prog = [c._prog(a) for a in range(1024)]
                c.clocks(n)
                c.m.prog = good
            else:
                c.clocks(n)

    def clock(self, hz):
        self.hz = hz

    def reset(self, active):
        self.in_reset = bool(active)
        if active:
            self.chip.reset()
            self._ext()

    def ui(self, value):
        if not self.in_reset and self.hz:
            self.chip.set_ui(value)
        self._run(self.MIN_CLOCKS)

    def uo(self):
        return self.chip.uo()

    def uio(self):
        return self.chip.uio()

    def _ext(self):
        # The model's released lines read high. A line the board pulls down is held low
        # here unless the host drives it or asked for its pull-up (as in host_cocotb.py).
        low = self.pulldown & ~getattr(self, "pulled", 0) & ~self.host_oe & 0xFF
        self.chip.ext_oe = self.host_oe | low
        self.chip.ext_out = self.host_out & self.host_oe

    def uio_drive(self, oe, value):
        self.host_oe, self.host_out = oe & 0xFF, value & 0xFF
        self._ext()

    def pullups(self, mask):
        self.pulled = mask & 0xFF
        self._ext()
        return True

    def wait(self, clocks):
        self._run(clocks)
