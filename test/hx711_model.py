# Avia HX711 데이터시트로 옮긴 24 bit ADC 장치 모형: DOUT 준비, PD_SCK 25~27 펄스와 다음 변환의 입력·gain, T1~T4, 60 us 전원 차단과 재설정
# SPDX-License-Identifier: Apache-2.0
"""HX711 device model for test_hx711.py, written from the Avia Semiconductor HX711 data sheet
(English, 9 pages; docs/sources.tsv, pick hx711), not from any firmware. Sections:

- Pin description: PD_SCK, "power down control (high active) and serial clock input";
  DOUT, serial data output.
- Serial Interface: "When output data is not ready for retrieval, digital output pin DOUT
  is high. Serial clock input PD_SCK should be low. When DOUT goes to low, it indicates
  data is ready for retrieval. By applying 25~27 positive clock pulses at the PD_SCK pin,
  data is shifted out from the DOUT output pin. Each PD_SCK pulse shifts out one bit,
  starting with the MSB bit first, until all 24 bits are shifted out. The 25th pulse at
  PD_SCK input will pull DOUT pin back to high (Fig.2)." "PD_SCK clock pulses should not be
  less than 25 or more than 27 within one conversion period."
- Table 3: 25 pulses -> channel A, gain 128; 26 -> channel B, gain 32; 27 -> channel A,
  gain 64, for the next conversion (Fig. 2, "Next Conversion").
- Fig. 2 table: T1 DOUT falling edge to PD_SCK rising edge >= 0.1 us; T2 PD_SCK rising edge
  to DOUT data ready <= 0.1 us; T3 PD_SCK high time 0.2 .. 50 us; T4 PD_SCK low time
  >= 0.2 us.
- Output data coding: 2's complement, saturated at 800000h (MIN) and 7FFFFFh (MAX).
- Reset and Power-Down (Fig. 3): PD_SCK high for longer than 60 us -> power down; "When
  PD_SCK returns to low, chip will reset and enter normal operation mode. After a reset or
  power-down event, input selection is default to Channel A with a gain of 128."

Device time is shortened (docs/flexibility.md 4): the conversion period is `period_us`
(10 or 80 SPS in the data sheet), and conversions run back to back from reset.
"""
SEL = {25: ("A", 128), 26: ("B", 32), 27: ("A", 64)}
DEFAULT = ("A", 128)
T1_PS, T2_PS = 100_000, 100_000
T3_MIN_PS, T3_MAX_PS, T4_MIN_PS = 200_000, 50_000_000, 200_000
PD_PS = 60_000_000


def code(v):
    """24-bit output code of a signed value, saturated (Output data coding)."""
    v = max(-0x800000, min(0x7FFFFF, v))
    return v & 0xFFFFFF


def default_value(n, ch, gain):
    """A value for conversion n that also tells which input and gain made it."""
    base = {("A", 128): 0x123456, ("B", 32): -0x0ABCDE, ("A", 64): 0x3C3C3C}[(ch, gain)]
    return base + 0x010101 * n


class Hx711:
    """The device on the bench pins: PD_SCK on `sck_pin` (the chip drives it), DOUT on
    `dout_pin` (the model drives it). Keeps `reads` (one per conversion period in which the
    host clocked data out: value, input, gain, pulses), `errors`, `power_downs`."""

    def __init__(self, b, sck_pin, dout_pin, period_us=300, first_ready_us=None, value=default_value):
        import cocotb
        self.b, self.sck, self.dout = b, sck_pin, dout_pin
        self.period_ps = int(period_us * 1e6)
        self.first_ps = int((first_ready_us if first_ready_us is not None else period_us) * 1e6)
        self.value = value
        self.sel = DEFAULT          # input and gain of the conversion now running
        self.n = 0                  # conversions completed
        self.data = None            # (code, input, gain) ready for retrieval
        self.k = 0                  # PD_SCK pulses in this conversion period
        self.t_ready = 0
        self.t_rise = self.t_fall = None
        self.powered = True
        self.reads, self.errors = [], []
        self.pending = []           # errors of the pulse now high: dropped if it becomes a power down
        self.power_downs = 0
        self.max_high_ps = 0
        self.min_high_ps = self.min_low_ps = None
        self.data_read = None
        b.drive(dout_pin, 1)
        # PD_SCK high from power-up (the line floats high until the host drives it): no
        # conversion until it first goes low (Reset and Power-Down, Fig. 3)
        self.conv = cocotb.start_soon(self._conversions(self.first_ps)) if str(b.line(sck_pin).value) == "0" else None
        self.edges = cocotb.start_soon(self._edges())
        self.pd = cocotb.start_soon(self._watch_power_down())

    def _now(self):
        from cocotb.utils import get_sim_time
        return get_sim_time("ps")

    def _err(self, msg, pending=False):
        line = f"{self._now() / 1e6:.3f} us: {msg}"
        (self.pending if pending else self.errors).append(line)

    def _close_period(self):
        """End of a conversion period: judge the pulse count and select the next input."""
        if self.k:
            if not 25 <= self.k <= 27:
                self._err(f"{self.k} PD_SCK pulses in one conversion period, not 25..27")
            if self.data_read is not None:
                c, ch, g = self.data_read
                self.reads.append((c, ch, g, self.k))
            if self.k in SEL:
                self.sel = SEL[self.k]
        self.k = 0
        self.data_read = None

    async def _conversions(self, first_ps):
        from cocotb.triggers import Timer
        await Timer(first_ps, unit="ps")
        while True:
            self._close_period()
            ch, g = self.sel
            self.data = (code(self.value(self.n, ch, g)), ch, g)
            self.n += 1
            self.t_ready = self._now()
            self.b.drive(self.dout, 0)
            await Timer(self.period_ps, unit="ps")

    async def _edges(self):
        import cocotb
        from cocotb.triggers import FallingEdge, RisingEdge, Timer
        line = self.b.line(self.sck)
        while True:
            if int(line.value) == 0:
                await RisingEdge(line)
                now = self._now()
                self.t_rise = now
                if self.t_fall is not None and self.k and self.powered:
                    low = now - self.t_fall
                    self.min_low_ps = low if self.min_low_ps is None else min(self.min_low_ps, low)
                    if low < T4_MIN_PS:
                        self._err(f"PD_SCK low {low / 1000:.0f} ns between pulses, under T4 0.2 us", True)
                if not self.powered:
                    continue
                self.k += 1
                if self.k == 1:
                    if self.data is None:
                        self._err("PD_SCK pulse while DOUT is high (no data ready)", True)
                    elif now - self.t_ready < T1_PS:
                        self._err(f"first PD_SCK rising edge {(now - self.t_ready) / 1000:.0f} ns after DOUT fell, under T1 0.1 us", True)
                    self.data_read, self.data = self.data, None
                k, d = self.k, self.data_read
                await Timer(T2_PS, unit="ps")
                if d is not None and k <= 24:
                    self.b.drive(self.dout, (d[0] >> (24 - k)) & 1)
                elif k == 25:
                    self.b.drive(self.dout, 1)
            else:
                await FallingEdge(line)
                now = self._now()
                self.t_fall = now
                if self.t_rise is None:
                    # PD_SCK high from the start of the test until the host first drives it
                    # low: a power-up with PD_SCK high, not a pulse. Fig. 3: "When PD_SCK
                    # returns to low, chip will reset"; no data is ready until the first
                    # conversion after it (Serial Interface: DOUT high), input A gain 128
                    if self.conv is not None:
                        self.conv.cancel()
                    self.k, self.data, self.data_read, self.sel = 0, None, None, DEFAULT
                    self.b.drive(self.dout, 1)
                    self.conv = cocotb.start_soon(self._conversions(self.first_ps))
                    continue
                high = now - self.t_rise
                if high > PD_PS:
                    self.pending = []
                    self.power_downs += 1
                    self.powered = True
                    self.k, self.data, self.data_read, self.sel = 0, None, None, DEFAULT
                    self.b.drive(self.dout, 1)
                    self.conv.cancel()
                    self.conv = cocotb.start_soon(self._conversions(self.period_ps))
                    continue
                self.errors += self.pending
                self.pending = []
                self.max_high_ps = max(self.max_high_ps, high)
                self.min_high_ps = high if self.min_high_ps is None else min(self.min_high_ps, high)
                if high > T3_MAX_PS:
                    self._err(f"PD_SCK high {high / 1e6:.1f} us, over T3 50 us")
                elif high < T3_MIN_PS:
                    self._err(f"PD_SCK high {high / 1000:.0f} ns, under T3 0.2 us")

    async def _watch_power_down(self):
        """Marks the device powered down once PD_SCK has been high for 60 us."""
        from cocotb.triggers import Timer
        while True:
            await Timer(1, unit="us")
            if int(self.b.line(self.sck).value) == 1 and self.t_rise is not None and self._now() - self.t_rise > PD_PS and self.powered:
                self.powered = False
                self.conv.cancel()
                self.b.drive(self.dout, 1)
                self.data = None


def selftest():
    assert code(9_000_000) == 0x7FFFFF and code(-9_000_000) == 0x800000
    assert code(-1) == 0xFFFFFF and code(0x123456) == 0x123456
    vals = {default_value(0, ch, g) for ch, g in SEL.values()}
    assert len(vals) == 3
    assert SEL[25] == DEFAULT
    return "hx711_model selftest PASS"


if __name__ == "__main__":
    print(selftest())
