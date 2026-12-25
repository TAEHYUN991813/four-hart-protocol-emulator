# TM1638 LED/키 구동 IC 를 Titan Micro 데이터시트 V1.3 에서 쓴 시험 모형: 명령 해석, 표시 레지스터, 키 데이터, STB/CLK/DIO 시간 규칙 판정, selftest
# SPDX-License-Identifier: Apache-2.0
"""Test model of the third blind round's pick `tm1638` (heldout/record.json, pick 6).

Source (docs/sources.tsv, pick tm1638): Titan Micro Electronics, TM1638 data sheet V1.3
(English). Section numbers are the data sheet's.

The device side, as the source gives it:
- IV: DIO "Input serial data at rising edge of the clock, starting from lower bits";
  "Output serial data at falling edge of the clock, starting from lower bits"; during
  output an open-drain output (the note: NMOS; "an external pull-up resistor should be
  provided"); CLK "Read serial data at rising edge and output data at falling edge"; STB
  "Initialize the serial interface at falling edge ... The first byte after STB becomes
  low is considered as an instruction ... When STB is high, CLK is ignored."
- V: B7 B6 = 01 data command, 10 display control, 11 address. "If STB is set high during
  instruction or data transmission, serial communication is initialized, and the
  instruction or data being transmitted is invalid (but the instruction or data
  transmitted before remains active.)"
- 5.1 data command: B1 B0 = 00 write display register, 10 read key data ("Bits B1 and B0
  cannot set to 01 or 11"); B2 0 auto increment, 1 fixed address; B3 test mode (for
  internal use); B5 B4 "Unrelated item, fill 0".
- 5.2 address command: B3..B0 address 00H..0FH; "If the address is 10H or higher, data
  will be ignored until a valid address is set. On power-up, the address is set to 00H".
- 5.3 display control: B2..B0 pulse width 1/16, 2/16, 4/16, 10/16 .. 14/16, B3 display
  on, B5 B4 fill 0.
- VI: 16 display bytes, 00H..0FH. VIII Figure (4): key bytes BYTE1..BYTE4, BYTEn holds
  KS(2n-1) in B0 B1 B2 (K3 K2 K1) and KS(2n) in B4 B5 B6 (K3 K2 K1); B3 and B7 are X
  (read here as 0); "TM1638 can be read up to four bytes only", "in order from BYTE1 to
  BYTE4 without skipping any byte".
- IX Note 1 and Figure (6): a waiting time Twait "minimum 2 uS" from the eighth rising
  edge of the read command to the first falling edge of the data; the Timing
  Characteristics table gives tWAIT >= 1 us. This model takes the note's 2 us (a host that
  waits 2 us meets both).
- XII Timing Characteristics: PWCLK >= 400 ns (each phase), PWSTB >= 1 us (STB high),
  tSETUP >= 100 ns and tHOLD >= 100 ns (DIO around the rising edge), CLK rising -> STB
  rising >= 1 us; Switching Characteristics: Fmax 1 MHz (period >= 1 us), tPLZ <= 300 ns
  and tPZL <= 100 ns (CLK falling -> DIO of the device).
"""
import sys

STB, CLK, DIO = 0, 1, 2
NAMES = {STB: "STB", CLK: "CLK", DIO: "DIO"}
PWCLK_NS, PERIOD_NS, PWSTB_NS = 400, 1_000, 1_000
SETUP_NS, HOLD_NS, CLK_STB_NS, TWAIT_NS = 100, 100, 1_000, 2_000


class ModelError(AssertionError):
    """A rule of the data sheet is broken; the message names the section."""


def key_bytes(pressed):
    """VIII Figure (4): pressed = set of (k, ks), k in 1..3 (K1..K3), ks in 1..8 (KS1..KS8);
    the four key bytes, bit = 1 for a pressed key."""
    out = [0, 0, 0, 0]
    for k, ks in pressed:
        assert 1 <= k <= 3 and 1 <= ks <= 8
        bit = {3: 0, 2: 1, 1: 2}[k] + (4 if ks % 2 == 0 else 0)
        out[(ks - 1) // 2] |= 1 << bit
    return out


class Tm1638:
    """Register state of the device, fed with whole transfers: one STB-low period as the
    list of bytes the host wrote (the command first) plus the number of key bytes read."""

    def __init__(self):
        self.display = [None] * 16      # None: never written (power-up value random, VI note)
        self.addr = 0                   # 5.2: 00H on power-up
        self.mode_read, self.fixed = False, False
        self.on, self.pulse = False, None
        self.keys = [0, 0, 0, 0]
        self.violations = []            # (section, text)
        self.writes = []                # (address, byte) in order

    def _bad(self, sec, text):
        self.violations.append((sec, text))

    def transfer(self, written, n_read=0):
        """Apply one STB-low period. written: bytes clocked in, LSB first; n_read: key
        bytes clocked out after a read command. A byte cut by STB high is not in
        `written` (V: it is invalid, the bytes before it stay active)."""
        if not written:
            if n_read:
                self._bad("V", "key bytes clocked without a command")
            return
        cmd, data = written[0], written[1:]
        kind = cmd >> 6
        if kind == 0:
            self._bad("V", f"instruction {cmd:#04x}: B7 B6 = 00 is not an instruction")
            return
        if kind == 1:                          # 5.1 data command
            if cmd & 0x30:
                self._bad("5.1", f"data command {cmd:#04x}: B5 B4 not 0")
            if cmd & 0x08:
                self._bad("5.1", f"data command {cmd:#04x}: test mode (internal use)")
            if cmd & 0x03 in (0x01, 0x03):
                self._bad("5.1", f"data command {cmd:#04x}: B1 B0 = {cmd & 3:02b}")
            self.mode_read = (cmd & 0x03) == 0x02
            self.fixed = bool(cmd & 0x04)
            if self.mode_read:
                if data:
                    self._bad("IV", f"bytes written after the read command: {bytes(data).hex()}")
                if n_read > 4:
                    self._bad("VIII", f"{n_read} key bytes read, up to four only")
            elif data or n_read:
                self._bad("X", f"data after a write data command without an address: {bytes(data).hex()}")
            return
        if n_read:
            self._bad("IV", "key bytes clocked after a command that is not a read")
        if kind == 2:                          # 5.3 display control
            if cmd & 0x30:
                self._bad("5.3", f"display control {cmd:#04x}: B5 B4 not 0")
            self.on, self.pulse = bool(cmd & 0x08), cmd & 0x07
            if data:
                self._bad("V", f"bytes after display control: {bytes(data).hex()}")
            return
        if cmd & 0x30:                         # 5.2 address command
            self._bad("5.2", f"address command {cmd:#04x}: B5 B4 not 0")
        if self.mode_read:
            self._bad("5.1", "address command while the data command says read")
        self.addr = cmd & 0x0F
        for i, byte in enumerate(data):
            if self.fixed and i > 0:
                self._bad("X (2)", "fixed address: one byte per address command")
                break
            if self.addr < 16:
                self.display[self.addr] = byte
                self.writes.append((self.addr, byte))
            else:
                self._bad("5.2", f"byte {byte:#04x} to address {self.addr:#x} is ignored")
            if not self.fixed:
                self.addr += 1


class Byte:
    def __init__(self):
        self.rises, self.falls = [], []


class Transfer:
    """One STB-low period decoded from the edges: bytes written (read at the rising edges
    while the host drives DIO), key bytes read, edge times."""

    def __init__(self, t0, t1):
        self.t0, self.t1 = t0, t1
        self.bytes = []          # Byte objects, the command first
        self.values = []
        self.partial = 0

    def __repr__(self):
        return f"<STB {self.t0 / 1000:.2f}..{self.t1 / 1000:.2f} us {bytes(self.values).hex()}>"


def _times(edges, pin, level=None, t0=-1, t1=float("inf")):
    return [t for t, p, v in edges if p == pin and t0 < t < t1 and (level is None or v == level)]


def _level(edges, start, pin, t):
    v = start[pin]
    for te, p, lv in edges:
        if te >= t:
            break
        if p == pin:
            v = lv
    return v


def decode(edges, start=None):
    """Transfers in the edges (time ns, pin, level), each with its bytes read at the
    rising edges of CLK."""
    edges = sorted(edges)
    start = dict(start or {STB: 1, CLK: 1, DIO: 1})
    out = []
    for t0 in _times(edges, STB, 0):
        up = _times(edges, STB, 1, t0=t0)
        t1 = up[0] if up else float("inf")
        tr = Transfer(t0, t1)
        rises = _times(edges, CLK, 1, t0, t1)
        falls = _times(edges, CLK, 0, t0, t1)
        for k in range(len(rises) // 8):
            b = Byte()
            b.rises = rises[8 * k:8 * k + 8]
            b.falls = [f for f in falls if f < b.rises[-1]][-8:]
            tr.bytes.append(b)
            tr.values.append(sum(_level(edges, start, DIO, t + 1) << i for i, t in enumerate(b.rises)))
        tr.partial = len(rises) % 8
        out.append(tr)
    return out, edges, start


def check_host(trs, edges, start, read_after=None, oe_edges=()):
    """XII timing of the host (the chip) over all transfers: CLK high at the STB edges,
    each CLK phase >= 400 ns and period >= 1 us, DIO steady from 100 ns before to 100 ns
    after each rising edge of a byte the host writes, >= 1 us from the last rising edge to
    STB high, STB high >= 1 us between transfers, Twait >= 2 us before the first falling
    edge of a key byte. read_after: per transfer the number of written bytes before the
    reads (1 for a read command, None for a write transfer). oe_edges: (ns, level) of the
    chip's output enable of DIO; it must be off while key bytes are clocked out."""
    for n, tr in enumerate(trs):
        if _level(edges, start, CLK, tr.t0) != 1 or (tr.t1 != float("inf") and _level(edges, start, CLK, tr.t1) != 1):
            raise ModelError(f"IX: CLK not high when STB changes in {tr}")
        rises = [r for b in tr.bytes for r in b.rises]
        falls = _times(edges, CLK, 0, tr.t0, tr.t1)
        for f in falls:
            r = [x for x in rises if x > f]
            if r and r[0] - f < PWCLK_NS:
                raise ModelError(f"XII PWCLK: CLK low {r[0] - f} ns in {tr}")
        for r in rises:
            f = [x for x in falls if x > r]
            if f and f[0] - r < PWCLK_NS:
                raise ModelError(f"XII PWCLK: CLK high {f[0] - r} ns in {tr}")
        for a, b in zip(rises, rises[1:]):
            if b - a < PERIOD_NS:
                raise ModelError(f"XII Fmax: rising edges {b - a} ns apart in {tr}")
        n_w = len(tr.bytes) if read_after is None or read_after[n] is None else read_after[n]
        for k, byte in enumerate(tr.bytes[:n_w]):
            for r in byte.rises:
                for t in _times(edges, DIO, None, r - SETUP_NS - 1, r + HOLD_NS + 1):
                    raise ModelError(f"XII tSETUP/tHOLD: DIO changed {t - r} ns from a rising edge "
                                     f"of byte {k} in {tr}")
        if read_after is not None and read_after[n] is not None and len(tr.bytes) > n_w:
            cmd_end = tr.bytes[n_w - 1].rises[-1]
            first = tr.bytes[n_w].falls[0]
            if first - cmd_end < TWAIT_NS:
                raise ModelError(f"IX Twait: {first - cmd_end} ns from the 8th rising edge of the read "
                                 f"command to the first falling edge, want >= {TWAIT_NS}")
            t_rd0, t_rd1 = first, tr.bytes[-1].rises[-1]
            oe = 0
            for t, v in sorted(oe_edges):
                if t > t_rd1:
                    break
                if t <= t_rd0:
                    oe = v
                elif v:
                    raise ModelError(f"IV: the host drove DIO at {t / 1000:.3f} us while key bytes were read")
            if oe:
                raise ModelError("IV: the host drove DIO when the key bytes began")
        if rises and tr.t1 - rises[-1] < CLK_STB_NS:
            raise ModelError(f"XII tCLK-STB: {tr.t1 - rises[-1]} ns from the last rising edge to STB high")
        if n + 1 < len(trs) and trs[n + 1].t0 - tr.t1 < PWSTB_NS:
            raise ModelError(f"XII PWSTB: STB high {trs[n + 1].t0 - tr.t1} ns")


# --- synthetic waveforms for the selftest ----------------------------------------------------------
def synth(transfers, half=500, twait=2_500, stb_gap=2_000, clk_stb=1_500, setup=200, t0=1_000,
          dio_late=0):
    """Edges of host transfers [(written bytes, n key bytes read)]: STB low, per byte 8
    CLK cycles, host DIO set `setup` ns before each rising edge (+dio_late), the key bytes
    driven by an ideal device; STB high clk_stb after the last rising edge."""
    e, t, dio = [], t0, 1

    def put(tt, v):
        nonlocal dio
        if v != dio:
            e.append((tt, DIO, v))
            dio = v
    for written, n_read in transfers:
        e.append((t, STB, 0))
        t += 1_000
        for k, byte in enumerate(list(written) + [0xA5] * n_read):
            reading = k >= len(written)
            if reading and k == len(written):
                t += twait - 2 * half
            for i in range(8):
                e.append((t, CLK, 0))
                bit = (byte >> i) & 1
                put(t + (100 if reading else 2 * half - half - setup + dio_late), bit)
                e.append((t + half, CLK, 1))
                t += 2 * half
            if reading:
                put(t - half + 200, 1)
        t += clk_stb - half
        put(t - 300, 1)
        e.append((t, STB, 1))
        t += stb_gap
    return e


def selftest():
    assert key_bytes({(1, 1)}) == [0x04, 0, 0, 0] and key_bytes({(3, 8), (2, 8)}) == [0, 0, 0, 0x30]
    assert key_bytes({(2, 8), (1, 8)}) == [0, 0, 0, 0x60]     # VIII note 2: K1 and K2 on KS8 -> B5, B6
    d = Tm1638()
    d.transfer([0x40])                              # write, auto increment
    d.transfer([0xC0, 0x3F, 0x06, 0x5B])
    d.transfer([0x44])                              # fixed address
    d.transfer([0xCF, 0x80])
    d.transfer([0x8F])
    d.transfer([0x42], n_read=4)
    assert d.display[:3] == [0x3F, 0x06, 0x5B] and d.display[15] == 0x80 and d.on and d.pulse == 7
    assert d.violations == [], d.violations
    for bad in ([0x41], [0x48], [0x50], [0xD0, 1], [0x9F], [0x02]):
        d2 = Tm1638()
        d2.transfer(bad)
        assert d2.violations, bad
    d3 = Tm1638()
    d3.transfer([0x40])
    d3.transfer([0xCE, 1, 2, 3])
    assert d3.display[14:] == [1, 2] and d3.violations       # 10H is ignored
    d4 = Tm1638()
    d4.transfer([0x42], n_read=5)
    assert d4.violations
    good = [([0x40], 0), ([0xC0, 0x3F, 0x06], 0), ([0x8A], 0), ([0x42], 4)]
    trs, e, st = decode(synth(good))
    assert [t.values for t in trs] == [[0x40], [0xC0, 0x3F, 0x06], [0x8A], [0x42, 0xA5, 0xA5, 0xA5, 0xA5]]
    check_host(trs, e, st, read_after=[None, None, None, 1])
    bad = {"CLK 350 ns phases": dict(half=350), "Twait 1.9 us": dict(twait=1_900),
           "STB high 0.9 us": dict(stb_gap=900), "STB 0.9 us after the last rise": dict(clk_stb=900),
           "DIO 50 ns before the rise": dict(setup=50), "DIO changed 50 ns after the rise": dict(dio_late=250)}
    for name, kw in bad.items():
        trs, e, st = decode(synth(good, **kw))
        try:
            check_host(trs, e, st, read_after=[None, None, None, 1])
        except ModelError:
            continue
        raise AssertionError(f"model accepted: {name}")
    trs, e, st = decode(synth(good))
    try:
        check_host(trs, e, st, read_after=[None, None, None, 1], oe_edges=[(trs[3].bytes[2].falls[3], 1)])
        raise AssertionError("model accepted the host driving DIO during a read")
    except ModelError:
        pass
    return "TM1638_MODEL SELFTEST PASS"


if __name__ == "__main__":
    print(selftest())
    sys.exit(0)
