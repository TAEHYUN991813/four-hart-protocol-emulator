# TI Spy-Bi-Wire 대상 장치(MSP430Xv2) 모형을 SLAU320AJ 2.2.3 과 2.3.1 에서 옮긴 것: 세 slot 시분할, IEEE 1149.1 TAP, IR·DR16·DR20 shift, TCLK, 7 us·100 us 규칙
# SPDX-License-Identifier: Apache-2.0
"""Spy-Bi-Wire target model for test_sbw.py, written from Texas Instruments SLAU320AJ,
"MSP430 Programming With the JTAG Interface" (July 2010, revised May 2021; docs/sources.tsv,
pick sbw), not from any firmware. Sections:

- 2.2.1.3 / Figure 2-2: two pins, SBWTCK (clock, the TEST pin, pulled low in normal
  operation) and SBWTDIO (bidirectional data, shared with RST/NMI).
- 2.3.1.1: SBW is disabled while SBWTCK is held low. Pulling SBWTCK high enables it; "to
  select the 2-wire SBW mode, the SBWTDIO line is held high and the first clock is applied
  on SBWTCK. After this clock, the normal SBW timings are applied starting with the TMS
  slot". "Exit the SBW mode by holding the TEST/SBWTCK low for more than 100 us."
- 2.2.3.1 / Figures 2-8 and 2-10: three time slots, TMS, TDI and TDO, one SBWTCK clock each;
  TMS and TDI are captured on the falling edge of SBWTCK in their slots; one TCK of the
  internal JTAG per slot triplet. "After power up, as long as the SBW interface is not
  activated yet, TMS and TDI are set to logic 1 level internally."
- 2.2.3.4: the master releases SBWTDIO after the rising edge of SBWTCK of the TDI slot;
  the target drives SBWTDIO only during the low time of SBWTCK of the TDO slot; the master
  drives again after the rising edge. "The low phase of the clock signal supplied on
  SBWTCK must not be longer than 7 us. If the low phase is longer, the SBW logic is
  deactivated."
- 2.2.3.5.1 / Figure 2-11: in Run-Test/Idle the TDI slot sets TCLK; SBWTDIO must be low in
  the TMS slot to stay in Run-Test/Idle; when TCLK is 1, "the corresponding rising edge
  must occur in the low phase of SBWTCK in the TMS slot" (macro TMSLDH, 2.2.3.2.3).
- 2.1.2: the TAP controller of IEEE Std 1149.1. 2.3.1.2: TAP reset by at least six TCK with
  TMS high, then TMS low (Run-Test/Idle); the fuse check is not needed on the 430Xv2
  (F5xx, F6xx) this model is.
- 2.2.2.1.1 / Figure 2-3: IR_SHIFT, 8 bits, LSB first in; TDO gives the JTAG ID, MSB first,
  whatever the instruction. JTAG ID 0x91 (a 430Xv2 with flash, 2.4.2 "JTAG ID 0x91 or 0x99").
- 2.2.2.1.2 / Figure 2-4: DR_SHIFT16, MSB first in; TDO gives the last stored value of the
  register, MSB first (0x158B in, 0x55AA out). TCLK does not change during the macro.
- 2.2.2.1.3 / Figure 2-5: DR_SHIFT20 into the 20-bit address register (after IR_ADDR_16BIT
  or IR_ADDR_CAPTURE), MSB first in; TDO gives bits 15..0 and then 19..16 (0x12568 in,
  0xA55AA out).
- Table 2-5: the instruction values; "do not write any unlisted values".
"""
JTAG_ID = 0x91
IR_ADDR_16BIT, IR_ADDR_CAPTURE = 0x83, 0x84
IR_DATA_TO_ADDR, IR_DATA_16BIT, IR_DATA_QUICK, IR_BYPASS = 0x85, 0x41, 0x43, 0xFF
IR_CNTRL_SIG_16BIT, IR_CNTRL_SIG_CAPTURE, IR_CNTRL_SIG_RELEASE = 0x13, 0x14, 0x15
LISTED = {0x83, 0x84, 0x85, 0x41, 0x43, 0xFF, 0x13, 0x14, 0x15, 0x44, 0x46, 0x22, 0x24, 0x61}
LOW_MAX_PS = 7_000_000          # 7 us
EXIT_PS = 100_000_000           # 100 us

# IEEE 1149.1 TAP: state -> (next if TMS = 0, next if TMS = 1)
TAP = {
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SELDR"),
    "SELDR": ("CAPDR", "SELIR"), "CAPDR": ("SHDR", "EX1DR"), "SHDR": ("SHDR", "EX1DR"),
    "EX1DR": ("PADR", "UPDR"), "PADR": ("PADR", "EX2DR"), "EX2DR": ("SHDR", "UPDR"),
    "UPDR": ("RTI", "SELDR"),
    "SELIR": ("CAPIR", "TLR"), "CAPIR": ("SHIR", "EX1IR"), "SHIR": ("SHIR", "EX1IR"),
    "EX1IR": ("PAIR", "UPIR"), "PAIR": ("PAIR", "EX2IR"), "EX2IR": ("SHIR", "UPIR"),
    "UPIR": ("RTI", "SELDR"),
}


def reg_key(ir):
    if ir in (IR_ADDR_16BIT, IR_ADDR_CAPTURE):
        return "mab", 20
    if ir in (IR_CNTRL_SIG_16BIT, IR_CNTRL_SIG_CAPTURE, IR_CNTRL_SIG_RELEASE):
        return "cntrl", 16
    if ir == IR_BYPASS:
        return "bypass", 1
    return "mdb", 16


def tdo_order(value, width):
    """Bits of a register in the order TDO gives them."""
    if width == 20:
        return [(value >> i) & 1 for i in range(15, -1, -1)] + [(value >> i) & 1 for i in range(19, 15, -1)]
    if width == 1:
        return [0]
    return [(value >> i) & 1 for i in range(width - 1, -1, -1)]


class Jtag:
    """The JTAG side behind the SBW logic: one call of tck() per slot triplet."""

    def __init__(self):
        self.state = "TLR"
        self.ir = IR_BYPASS
        self.regs = {"mab": 0, "cntrl": 0, "mdb": 0, "bypass": 0}
        self.tclk = 1
        self.tclk_log = []           # (triplet number, new TCLK)
        self.tclk_rises = 0
        self.triplets = 0
        self.ir_log, self.dr_log = [], []
        self.errors = []
        self._out, self._in = [], []

    def tck(self, tms, tdi):
        """One TCK with the TMS and TDI of the triplet; returns the TDO of the triplet."""
        self.triplets += 1
        s = self.state
        out = 1
        if s == "RTI" and tdi != self.tclk:
            self.tclk = tdi
            self.tclk_log.append((self.triplets, tdi))
            self.tclk_rises += tdi
        if s == "CAPIR":
            self._out = [(JTAG_ID >> i) & 1 for i in range(7, -1, -1)]
            self._in = []
        elif s == "CAPDR":
            key, w = reg_key(self.ir)
            self._out = tdo_order(self.regs[key], w)
            self._in = []
        elif s in ("SHIR", "SHDR"):
            out = self._out.pop(0) if self._out else 1
            self._in.append(tdi)
        n = TAP[s][tms]
        if n == "UPIR":
            bits = self._in[-8:]
            v = sum(b << i for i, b in enumerate(bits))
            if len(bits) != 8:
                self.errors.append(f"IR update after {len(self._in)} bits")
            if v not in LISTED:
                self.errors.append(f"unlisted instruction {v:#04x} (Table 2-5)")
            self.ir = v
            self.ir_log.append(v)
        elif n == "UPDR":
            key, w = reg_key(self.ir)
            bits = self._in[-w:]
            v = 0
            for b in bits:
                v = v << 1 | b
            if len(self._in) != w:
                self.errors.append(f"DR update of {key} after {len(self._in)} bits, register of {w}")
            self.regs[key] = v
            self.dr_log.append((key, v))
        elif n == "TLR":
            self.ir = IR_BYPASS
        self.state = n
        return out


class SbwTarget:
    """The target on the bench pins: watches SBWTCK, captures SBWTDIO on its falling edges,
    drives TDO in the low time of the TDO slot (after `tdo_delay_clk` clocks), and keeps a
    list of rule violations."""

    def __init__(self, b, tck_pin, dio_pin, tdo_delay_clk=2):
        import cocotb
        self.b, self.tck_pin, self.dio_pin = b, tck_pin, dio_pin
        self.tdo_delay_ps = tdo_delay_clk * 20000
        self.jtag = Jtag()
        self.active = False
        self.enabled = False          # SBWTCK went high while inactive
        self.slot = "SEL"             # slot of the current SBWTCK clock: "SEL", "TMS", "TDI", "TDO"
        self.jtag_tdo = 1
        self._sel_seen = False
        self.tms = self.tdi = 1
        self.errors = []
        self.max_low_ps = 0
        self.entries = self.exits = 0
        self.tms_slots = []           # (TMS, SBWTDIO at the rising edge that ends the slot)
        self.dio_last_change = 0
        self.tdo_bits = []
        b.drive(tck_pin, 0)           # the internal pull-down of TEST/SBWTCK (2.2.1.3)
        self.task = cocotb.start_soon(self._run())
        self.mon = cocotb.start_soon(self._watch_dio())

    async def _watch_dio(self):
        from cocotb.utils import get_sim_time
        line = self.b.line(self.dio_pin)
        while True:
            await line.value_change
            self.dio_last_change = get_sim_time("ps")

    async def _run(self):
        from cocotb.triggers import FallingEdge, RisingEdge, Timer
        from cocotb.utils import get_sim_time
        tck = self.b.line(self.tck_pin)
        t_fall = get_sim_time("ps")
        while True:
            if int(tck.value) == 0:
                await RisingEdge(tck)
                self._on_rise(get_sim_time("ps") - t_fall)
                continue
            await FallingEdge(tck)
            t_fall = get_sim_time("ps")
            self._on_fall(t_fall)
            if not (self.active and self.slot == "TDO"):
                continue
            await Timer(self.tdo_delay_ps, unit="ps")
            if int(tck.value) != 0:
                self.errors.append("SBWTCK low time of a TDO slot shorter than the target's output delay")
                self._on_rise(get_sim_time("ps") - t_fall)
                continue
            bit = self.jtag_tdo
            self.b.drive(self.dio_pin, bit)
            self.tdo_bits.append(bit)
            await RisingEdge(tck)
            if int(self.b.line(self.dio_pin).value) != bit:
                self.errors.append(f"SBWTDIO not {bit} at the end of a TDO slot: the master drove it")
            self.b.drive(self.dio_pin, None)
            self._on_rise(get_sim_time("ps") - t_fall)

    def _on_fall(self, now):
        dio = int(self.b.line(self.dio_pin).value)
        if not self.active:
            self._sel_seen = self.enabled
            if self.enabled:
                if dio != 1:
                    self.errors.append("SBWTDIO low on the first clock: 4-wire JTAG selected, not SBW (2.3.1.1)")
            return
        if self.slot in ("TMS", "TDI") and now - self.dio_last_change < 20000:
            self.errors.append(f"SBWTDIO changed {(now - self.dio_last_change) / 1000:.0f} ns before the falling edge of the {self.slot} slot")
        if self.slot == "TMS":
            self.tms = dio
        elif self.slot == "TDI":
            self.tdi = dio
            self.jtag_tdo = self.jtag.tck(self.tms, self.tdi)

    def _on_rise(self, low_ps):
        if low_ps > EXIT_PS:
            if self.active:
                self.exits += 1
            self.active = False
            self.enabled = True
            self.slot = "SEL"
            return
        if not self.active:
            if self.enabled and self.slot == "SEL" and self._sel_seen:
                self.active, self.slot = True, "TMS"     # next clock: the TMS slot
                self.entries += 1
            else:
                self.enabled = True
            return
        self.max_low_ps = max(self.max_low_ps, low_ps)
        if low_ps > LOW_MAX_PS:
            self.errors.append(f"SBWTCK low for {low_ps / 1e6:.2f} us in the {self.slot} slot, over 7 us: SBW logic deactivated (2.2.3.4)")
            self.active, self.enabled, self.slot = False, False, "SEL"
            return
        if self.slot == "TMS":
            self.tms_slots.append((self.tms, int(self.b.line(self.dio_pin).value), self.jtag.tclk, self.jtag.state))
        self.slot = {"TMS": "TDI", "TDI": "TDO", "TDO": "TMS"}[self.slot]

    def check_tmsldh(self):
        """2.2.3.5.1: in Run-Test/Idle with TCLK = 1 and TMS = 0, SBWTDIO is high again at the
        rising edge that ends the TMS slot."""
        bad = [i for i, (tms, dio_rise, tclk, st) in enumerate(self.tms_slots)
               if st == "RTI" and tms == 0 and tclk == 1 and dio_rise == 0]
        return bad


def host_ir(j, ir):
    """IR_SHIFT from Run-Test/Idle on the JTAG model alone (for the selftest): returns the
    8 TDO bits as a number, MSB first."""
    tclk = j.tclk
    j.tck(1, tclk)                  # RTI -> Select-DR, TDI = TCLK (no TCLK change)
    j.tck(1, 1)                     # -> Select-IR
    j.tck(0, 1)                     # -> Capture-IR
    j.tck(0, 1)                     # capture, -> Shift-IR
    out = []
    for i in range(8):
        out.append(j.tck(1 if i == 7 else 0, (ir >> i) & 1))
    j.tck(1, 1)                     # Exit1 -> Update-IR
    j.tck(0, tclk)                  # -> RTI
    v = 0
    for b in out:
        v = v << 1 | b
    return v


def host_dr(j, value, width):
    tclk = j.tclk
    j.tck(1, tclk)
    j.tck(0, 1)                     # -> Capture-DR
    j.tck(0, 1)                     # capture, -> Shift-DR
    out = []
    for i in range(width):
        out.append(j.tck(1 if i == width - 1 else 0, (value >> (width - 1 - i)) & 1))
    j.tck(1, 1)
    j.tck(0, tclk)
    if width == 20:
        lo = sum(b << (15 - i) for i, b in enumerate(out[:16]))
        hi = sum(b << (3 - i) for i, b in enumerate(out[16:]))
        return hi << 16 | lo
    v = 0
    for b in out:
        v = v << 1 | b
    return v


def selftest():
    """The figures of the source on the JTAG model alone; run: python3 test/sbw_model.py."""
    j = Jtag()
    for _ in range(6):
        j.tck(1, 1)
    j.tck(0, 1)
    assert j.state == "RTI"
    assert host_ir(j, IR_ADDR_16BIT) == JTAG_ID and j.ir == 0x83          # Figure 2-3
    assert host_ir(j, IR_DATA_16BIT) == JTAG_ID and j.ir == 0x41
    j.regs["mdb"] = 0x55AA
    assert host_dr(j, 0x158B, 16) == 0x55AA and j.regs["mdb"] == 0x158B     # Figure 2-4
    host_ir(j, IR_ADDR_16BIT)
    j.regs["mab"] = 0xA55AA
    # Figure 2-5: TDO bits 15..0 then 19..16 of 0xA55AA
    assert tdo_order(0xA55AA, 20) == [0, 1, 0, 1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0]
    assert host_dr(j, 0x12568, 20) == 0xA55AA and j.regs["mab"] == 0x12568
    n = len(j.tclk_log)
    host_dr(j, 0x1234, 20)
    assert len(j.tclk_log) == n, "TCLK changed during a DR shift"
    assert j.errors == [], j.errors
    host_ir(j, 0x00)
    assert j.errors and "unlisted" in j.errors[0]
    return "sbw_model selftest PASS"


if __name__ == "__main__":
    print(selftest())
