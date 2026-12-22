# MAX7219, TM1637, HD44780U 데이터시트로 쓴 독립 장치 모델로 display.pe 와 hd44780.pe 의 신호 순서와 시간(설정, 유지, 펄스 폭, 초기화 대기)을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/display.pe (MAX7219 on hart 0, TM1637 on hart 1) and
firmware/hd44780.pe. Run from a private run directory (docs/display.md),
COCOTB_TEST_MODULES=test_display; DISP_FW and LCD_FW select other files (controls).

The device models are written from the datasheets, not from the firmware:
- MAX7219/MAX7221, Maxim 19-4452 Rev 6 (8/21): data shifts in on CLK's rising edge, D15
  first, D11-D8 the register address, D7-D0 the data; the last 16 bits are latched on
  LOAD's rising edge, which must come with or after the 16th rising clock edge and before
  the next one. Timing characteristics: tCP >= 100 ns, tCH >= 50 ns, tCL >= 50 ns,
  tDS >= 25 ns, tDH >= 0, tCSH >= 0, tLDCK >= 50 ns, tCSW >= 50 ns. Registers: no-op 0,
  digits 1-8, decode 9, intensity A, scan limit B, shutdown C, display test F.
- TM1637, Titan Micro V2.4: DIO changes while CLK is low; DIO falling while CLK is high
  starts, rising while CLK is high stops; data least significant bit first ("from low
  level to high level"); the chip pulls DIO low at the falling edge of the 8th clock and
  releases it at the end of the 9th; commands 0x40/0x44 data, 0xC0-0xC5 address,
  0x80-0x8F display control. Timing: Fmax 500 kHz, PWCLK >= 400 ns, tSETUP >= 100 ns,
  tHOLD >= 100 ns.
- HD44780U, Hitachi ADE-207-272(Z) Rev 0.0: Figure 24 (4-bit initialization: more than
  40 ms after power on, function set 0x3, more than 4.1 ms, 0x3, more than 100 us, 0x3,
  then 0x2 and the 4-bit instructions), Table 6 (execution times 37 us, clear and
  return home 1.52 ms), bus timing for writes (tcycE >= 1000 ns, PWEH >= 450 ns,
  tAS >= 60 ns, tAH >= 20 ns, tDSW >= 195 ns, tH >= 10 ns), DDRAM addresses 0x00 and
  0x40 for the two lines.
Results are printed as 'DISP ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
DISP_FW = os.environ.get("DISP_FW", os.path.join(FW_DIR, "display.pe"))
LCD_FW = os.environ.get("LCD_FW", os.path.join(FW_DIR, "hd44780.pe"))
DIN, MCLK, LOAD, TCLK, DIO = 0, 1, 2, 3, 4
RS, E, D4, D5, D6, D7 = 0, 1, 4, 5, 6, 7
MCNT, TBRI, TCNT, TNAK, TREQ = 0, 1, 2, 3, 4
NS = 1 / 20  # clocks per ns


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- MAX7219 model
def max7219(din, clk, load):
    """Replay the recorded lines through the datasheet's shift register and latch.
    Returns (registers, packets, timing dict in ns)."""
    rises = [c for c, v in clk.ev if v == 1]
    falls = [c for c, v in clk.ev if v == 0]
    lrise = [c for c, v in load.ev if v == 1]
    lfall = [c for c, v in load.ev if v == 0]
    dch = [c for c, _ in din.ev]
    t = {"tCH": min(f - r for r, f in zip(rises, [x for x in falls if x > rises[0]])) / NS,
         "tCL": min(r - f for f, r in zip(falls, [x for x in rises if x > falls[0]])) / NS,
         "tCP": min(b - a for a, b in zip(rises, rises[1:])) / NS}
    t["tDS"] = min(r - max([c for c in dch if c < r], default=-10**9) for r in rises) / NS
    t["tDH"] = min(min([c for c in dch if c >= r], default=10**9) - r for r in rises) / NS
    regs, packets, sr, n_since = {}, [], [], 0
    events = sorted([(c, "c") for c in rises] + [(c, "l") for c in lrise])
    tld, tcsh = [], []
    for c, kind in events:
        if kind == "c":
            sr.append(din.level_at(c - 1))
            n_since += 1
        else:
            assert n_since == 16, f"LOAD rose after {n_since} clock rises"
            word = sum(b << (15 - i) for i, b in enumerate(sr[-16:]))
            packets.append(word)
            regs[(word >> 8) & 0xF] = word & 0xFF
            tcsh.append(c - [r for r in rises if r <= c][-1])
            nxt = [r for r in rises if r > c]
            if nxt:
                tld.append(nxt[0] - c)
            n_since = 0
    t["tCSH"] = min(tcsh) / NS
    t["tLDCK"] = min(tld) / NS if tld else None
    t["tCSW"] = min(f - r for r, f in zip(lrise, [x for x in lfall if x > lrise[0]])) / NS
    return regs, packets, t


# ---------------------------------------------------------------- TM1637 model
class TM1637:
    """Live device: decodes START/STOP and bytes LSB first on CLK rising edges, pulls DIO
    low from the 8th clock's fall to the 9th clock's fall (ACK), keeps the display RAM."""

    def __init__(self, b, nack_at=None):
        self.b, self.clk, self.dio = b, b.line(TCLK), b.line(DIO)
        self.ram, self.ctrl, self.cmds, self.frames = [0] * 6, None, [], []
        self.nack_at, self.nbytes = nack_at, 0
        self.dio_ch, self.clk_r, self.violations = [], [], []
        cocotb.start_soon(self._clk())
        cocotb.start_soon(self._dio())
        self.bits, self.cur, self.addr, self.mode = [], [], 0, 0x40

    async def _dio(self):
        while True:
            await Edge(self.dio)
            c, v = now_clk(), int(self.dio.value)
            self.dio_ch.append(c)
            if int(self.clk.value) == 1 and not self.acking:
                if v == 0:          # START
                    self.cur, self.bits = [], []
                else:               # STOP
                    if self.cur:
                        self.frames.append(self.cur)
                        self._apply(self.cur)
                    self.cur, self.bits = [], []

    acking = False

    async def _clk(self):
        while True:
            await Edge(self.clk)
            c, v = now_clk(), int(self.clk.value)
            if v == 1:
                self.clk_r.append(c)
                if len(self.bits) < 8:
                    self.bits.append(int(self.dio.value))
            else:
                if len(self.bits) == 8 and not self.acking:
                    byte = sum(bit << i for i, bit in enumerate(self.bits))
                    self.cur.append(byte)
                    self.nbytes += 1
                    if self.nbytes != self.nack_at:
                        self.b.drive(DIO, 0)
                    self.acking = True
                elif self.acking:
                    self.b.drive(DIO, None)
                    self.acking = False
                    self.bits = []

    def _apply(self, f):
        cmd = f[0]
        if cmd & 0xC0 == 0x40:
            self.mode = cmd
        elif cmd & 0xC0 == 0xC0:
            a = cmd & 0x0F
            for x in f[1:]:
                if a < 6:
                    self.ram[a] = x
                if self.mode & 0x04 == 0:
                    a += 1
        elif cmd & 0xC0 == 0x80:
            self.ctrl = cmd


def tm_timing(m):
    """PWCLK (min high and low), clock period, setup and hold of DIO around CLK rises."""
    ev = [(c, v) for c, v in m.clkev.ev]
    hi = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 1]
    lo = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 0]
    rises = [c for c, v in ev if v == 1]
    per = min(b - a for a, b in zip(rises, rises[1:]))
    setup = min(r - max([c for c in m.dio_ch if c < r], default=-10**9) for r in rises)
    hold = min(min([c for c in m.dio_ch if c > r], default=10**9) - r for r in rises)
    return {"PWCLKH": min(hi) / NS, "PWCLKL": min(lo) / NS, "period": per / NS, "tSETUP": setup / NS,
            "tHOLD": hold / NS}


SEG = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_display_leds(dut):
    """Both harts at once: MAX7219 init and 8 digits (13 packets), TM1637 frames "1234"
    at brightness 7 and "5678" at brightness 2 (display off then on); the second data byte
    of a third frame is not acknowledged and is counted."""
    b = Bench(dut)
    await b.start()
    din, clk, ld = Edges(b, DIN), Edges(b, MCLK), Edges(b, LOAD)
    tm = TM1637(b, nack_at=None)
    tm.clkev = Edges(b, TCLK)
    words, labels = await load(b, text(DISP_FW), 3, data={MCNT: 0, TBRI: 0x0F, TCNT: 0, TNAK: 0, TREQ: 0})
    h = Host(b)
    init = [(0x0C, 0x01), (0x0F, 0x00), (0x0B, 0x07), (0x09, 0xFF), (0x0A, 0x08)]
    digits = [(k + 1, (k * 3 + 1) % 10) for k in range(8)]
    for r, d in init + digits:
        h.out += [r, d]
    await h.wait_sent(3000)
    await Timer(200, unit="us")
    regs, pk, t = max7219(din, clk, ld)
    want = dict(init + digits)
    assert regs == want, f"MAX7219 registers {regs}"
    assert len(pk) == 13 and pk[0] == 0x0C01
    assert t["tCP"] >= 100 and t["tCH"] >= 50 and t["tCL"] >= 50 and t["tDS"] >= 25 and t["tDH"] >= 0
    assert t["tCSH"] >= 0 and t["tCSW"] >= 50 and (t["tLDCK"] is None or t["tLDCK"] >= 50)
    dut._log.info(f"DISP max7219: 13 packets latched (shutdown 1, test 0, scan 7, decode FF, intensity 8, "
                  f"digits), timing ns {t}")
    # TM1637 (hart 1)
    h.out += [0x84] + [SEG[k] for k in (1, 2, 3, 4)]
    await h.wait_sent(3000)
    await Timer(600, unit="us")
    assert tm.frames == [[0x40], [0xC0] + [SEG[k] for k in (1, 2, 3, 4)], [0x8F]], f"frames {tm.frames}"
    assert tm.ram[:4] == [SEG[k] for k in (1, 2, 3, 4)] and tm.ctrl == 0x8F
    assert (await h.mem(TNAK))[0] == 0
    tt = tm_timing(tm)
    assert tt["PWCLKH"] >= 400 and tt["PWCLKL"] >= 400 and tt["period"] >= 2000
    assert tt["tSETUP"] >= 100 and tt["tHOLD"] >= 100, f"TM1637 timing {tt}"
    dut._log.info(f"DISP tm1637: START 40 STOP, START C0 + 4 bytes STOP, START 8F STOP, all ACKed; timing ns {tt}")
    await h.stop()
    # brightness 2: TBRI is written with DATA_W, which needs the harts stopped: reload
    tm.nack_at = tm.nbytes + 3
    await load(b, text(DISP_FW), 3, data={TBRI: 0x0A, TCNT: 0, TNAK: 0, TREQ: 0})
    h = Host(b)
    h.out += [0x84] + [SEG[k] for k in (5, 6, 7, 8)]
    await h.wait_sent(3000)
    await Timer(600, unit="us")
    assert tm.ram[:4] == [SEG[k] for k in (5, 6, 7, 8)] and tm.ctrl == 0x8A, f"ram {tm.ram} ctrl {tm.ctrl}"
    assert (await h.mem(TNAK))[0] == 1, "missing ACK not counted"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"DISP tm1637: second frame at brightness 2 (8A); a data byte without ACK counted (TNAK 1); "
                  f"words {len(words)} (hart 1 from {labels['hart1']})")


# ---------------------------------------------------------------- HD44780 model
def hd44780(lines, t_on):
    """Replay RS, E, D4-D7 through the datasheet: bus timing of every E pulse, the
    Figure 24 sequence and waits, Table 6 execution times, DDRAM. Returns (DDRAM dict,
    instructions, measured minimums in ns, init gaps in us)."""
    e = lines["E"]
    rises = [c for c, v in e.ev if v == 1]
    falls = [c for c, v in e.ev if v == 0 and c > rises[0]]   # E floats high before the chip drives it
    rises = rises[:len(falls)]      # a pulse still high at the end is left out
    pw = min(f - r for r, f in zip(rises, falls)) / NS
    cyc = min(b - a for a, b in zip(rises, rises[1:])) / NS
    data_ch = sorted(c for k in ("D4", "D5", "D6", "D7") for c, _ in lines[k].ev)
    rs_ch = [c for c, _ in lines["RS"].ev]
    tas = min(r - max([c for c in rs_ch if c <= r], default=-10**9) for r in rises) / NS
    tah = min(min([c for c in rs_ch if c >= f], default=10**9) - f for f in falls) / NS
    tdsw = min(f - max([c for c in data_ch if c <= f], default=-10**9) for f in falls) / NS
    th = min(min([c for c in data_ch if c > f], default=10**9) - f for f in falls) / NS
    timing = {"PWEH": pw, "tcycE": cyc, "tAS": tas, "tAH": tah, "tDSW": tdsw, "tH": th}
    nib = [(r, f, lines["RS"].level_at(f), sum(lines[k].level_at(f) << i for i, k in enumerate(("D4", "D5", "D6", "D7"))))
           for r, f in zip(rises, falls)]
    # Figure 24: three 8-bit function sets, then 0x2, then pairs
    assert [n[3] for n in nib[:4]] == [3, 3, 3, 2] and all(n[2] == 0 for n in nib[:4]), "Figure 24 start"
    gaps = [(nib[0][0] - t_on) / 50, (nib[1][0] - nib[0][1]) / 50, (nib[2][0] - nib[1][1]) / 50,
            (nib[3][0] - nib[2][1]) / 50]
    assert gaps[0] > 40000 and gaps[1] > 4100 and gaps[2] > 100 and gaps[3] >= 37, f"init waits {gaps} us"
    instr = []
    for k in range(4, len(nib) - 1, 2):
        a, z = nib[k], nib[k + 1]
        assert a[2] == z[2], "RS changed inside a byte"
        instr.append((a[0], z[1], a[2], a[3] << 4 | z[3]))
    assert (len(nib) - 4) % 2 == 0, "odd nibble count"
    prev_end, prev_exec = nib[3][1], 37
    ddram, ac, inc, n2 = {}, 0, 1, None
    waits = []
    for start, end, rs, v in instr:
        w = (start - prev_end) / 50
        waits.append((w, prev_exec))
        assert w >= prev_exec, f"instruction {v:#04x} {w:.1f} us after one needing {prev_exec} us"
        prev_end = end
        prev_exec = 37
        if rs:
            ddram[ac] = v
            ac = ac + inc
            if n2 and ac == 0x28:
                ac = 0x40
        elif v == 0x01:
            ddram = {a: 0x20 for a in list(range(0x28)) + list(range(0x40, 0x68))}
            ac, inc, prev_exec = 0, 1, 1520
        elif v & 0xFE == 0x02:
            ac, prev_exec = 0, 1520
        elif v & 0xFC == 0x04:
            inc = 1 if v & 2 else -1
        elif v & 0xE0 == 0x20:
            assert v & 0x10 == 0, "function set back to 8 bits"
            n2 = bool(v & 0x08)
        elif v & 0x80:
            ac = v & 0x7F
    return ddram, [(rs, v) for _, _, rs, v in instr], timing, gaps, waits


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_hd44780(dut):
    """hd44780.pe in real time: the Figure 24 sequence and waits after power on, every E
    pulse against the write timing, every instruction after the execution time of the
    one before; host text on two lines, then a clear and one more line."""
    b = Bench(dut)
    await b.start()
    lines = {k: Edges(b, p) for k, p in (("RS", RS), ("E", E), ("D4", D4), ("D5", D5), ("D6", D6), ("D7", D7))}
    words, _ = await load(b, text(LCD_FW), 1, data={0: 0})
    t_on = now_clk()
    h = Host(b)
    h.out += list(b"HELLO") + [0x0A] + list(b"World 4-bit")
    await h.wait_sent(60000)
    while (await h.mem(0))[0] < 16:
        await Timer(100, unit="us")
    await Timer(200, unit="us")
    ddram, instr, timing, gaps, waits = hd44780(lines, t_on)
    first = [v for rs, v in instr[:5]]
    assert first == [0x28, 0x08, 0x01, 0x06, 0x0C], f"init instructions {first}"
    l1 = bytes(ddram.get(a, 0x20) for a in range(5))
    l2 = bytes(ddram.get(0x40 + a, 0x20) for a in range(11))
    assert l1 == b"HELLO" and l2 == b"World 4-bit", f"DDRAM {l1} {l2}"
    assert timing["PWEH"] >= 450 and timing["tcycE"] >= 1000 and timing["tAS"] >= 60
    assert timing["tAH"] >= 20 and timing["tDSW"] >= 195 and timing["tH"] >= 10, f"bus timing {timing}"
    h.out += [0x0C] + list(b"Line 3")
    await h.wait_sent(5000)
    while (await h.mem(0))[0] < 22:
        await Timer(100, unit="us")
    await Timer(200, unit="us")
    ddram, instr, timing, gaps, waits = hd44780(lines, t_on)
    l1 = bytes(ddram.get(a, 0x20) for a in range(8))
    assert l1 == b"Line 3  " and all(ddram.get(0x40 + a) == 0x20 for a in range(11)), f"after clear {l1}"
    await h.stop()
    assert (await mem(b, 0))[0] == 22
    assert await late(b) == (0, 0)
    mins = min(w for w, need in waits if need == 37), min(w for w, need in waits if need == 1520)
    dut._log.info(f"DISP hd44780: init waits {[round(g, 1) for g in gaps]} us (need >40000, >4100, >100, >=37); "
                  f"bus timing ns {timing}; shortest wait after a 37 us instruction {mins[0]:.2f} us, after "
                  f"clear {mins[1]:.1f} us; DDRAM 'HELLO' / 'World 4-bit', then 'Line 3' after a clear; "
                  f"words {len(words)}")
