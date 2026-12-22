# SDI-12 v1.4 원문으로 쓴 독립 recorder 모델(break, marking, 7E1 음논리, 응답 시간 창)로 sdi12.pe sensor 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/sdi12.pe. Run from a private run directory (docs/sdi12.md),
COCOTB_TEST_MODULES=test_sdi12; SDI_FW selects another firmware file (controls).

The recorder model is written from "SDI-12, A Serial-Digital Interface Standard for
Microprocessor-Based Sensors", Version 1.4 (December 1, 2017), not from the firmware:
- 3.1, table 1: marking = logical 1 = -0.5 to 1.0 V, spacing = logical 0 = 3.5 to 5.5 V
  (the logic pin follows the line voltage: low = marking);
- 4.1, table 2: 1200 baud, start bit, 7 data bits LSB first, even parity, stop bit;
- 7.0: break = spacing for at least 12 ms, a sensor ignores breaks under 6.5 ms; 8.33 ms
  of marking after the break before the address; the sensor marks for 8.33 ms (-0.40)
  and its first start bit comes within 15 ms (+0.40) of the end of the command's stop bit;
  at most 1.66 ms of marking between characters; the sensor releases the line within 7.5 ms
  (+0.40) of its last stop bit; standby after an invalid address or 100 ms of marking, the
  recorder must send a break after 87 ms; tolerance +-0.40 ms;
- table 5 and 4.4: a! -> a<CR><LF>, ?! -> a<CR><LF>, aI! -> a ll cccccccc mmmmmm vvv
  <CR><LF> (version 14), aM! -> atttn<CR><LF> (ttt = 000 needs no service request), aD0! ->
  a<values><CR><LF>.
Most tests run with every time divided by 20 (firmware constants and model alike);
test_sdi12_realtime runs at real time. Only the pin, the firmware's identification and
value texts and the data memory addresses come from the firmware header. Results are
printed as 'SDI ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SDI_FW", os.path.join(HERE, "..", "firmware", "sdi12.pe"))
DQ = 0
ADDR, NVAL, NCMD, NERR, NBRK = 0, 1, 2, 3, 4
IDS, VALS = 0xA0, 0xC0
FAST = {"BTH": 0x04, "BTL": 0x12, "BHH": 0x02, "BHL": 0x09, "MSH": 0x04, "MSL": 0xE2}  # 1/20
ID_TEXT = "14" + "JANESTR " + "PEMU01" + "001"  # ll, cccccccc, mmmmmm, vvv
VAL_TEXT = "+3.14+2.718"


def frame(ch, bad_parity=False):
    """Line levels of one character: start (spacing = high), 7 data bits LSB first
    (logical 1 = marking = low), even parity, stop (marking = low)."""
    bits = [(ch >> i) & 1 for i in range(7)]
    par = (sum(bits) % 2) ^ bad_parity
    logical = [0] + bits + [par, 1]
    return [1 - v for v in logical]


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


class Recorder:
    """SDI-12 data recorder on the test side; `s` divides every time."""

    def __init__(self, b, s, chip_bit_clk):
        self.b, self.s, self.cbit = b, s, chip_bit_clk
        self.bit = round(1e12 / 1200 / s)  # ps
        b.drive(DQ, 0)  # marking (the line rests at marking)
        self.line = Edges(b, DQ)
        self.oe = []
        cocotb.start_soon(self._oe())

    async def _oe(self):
        dut = self.b.dut
        while True:
            await dut.uio_oe.value_change
            try:
                v = int(dut.uio_oe.value) & 1
            except ValueError:
                v = 0
            if not self.oe or self.oe[-1][1] != v:
                self.oe.append((now_clk(), v))

    def ms(self, x):
        return round(x * 1e9 / self.s)  # ps

    async def brk(self, ms=12.0):
        self.b.drive(DQ, 1)
        await Timer(self.ms(ms), unit="ps")
        self.b.drive(DQ, 0)

    async def mark(self, ms):
        await Timer(self.ms(ms), unit="ps")

    async def send(self, text, bad_parity_at=None):
        for k, ch in enumerate(text):
            for v in frame(ord(ch), bad_parity_at == k):
                self.b.drive(DQ, v)
                await Timer(self.bit, unit="ps")
        return now_clk()  # end of the last stop bit

    async def command(self, text, wait_ms=60.0, brk=True, **kw):
        """Break (optional), marking, command; returns (answer text or None, timing)."""
        if brk:
            await self.brk()
            await self.mark(8.33 + 0.5)
        o0, e0 = len(self.oe), len(self.line.ev)
        end = await self.send(text, **kw)
        await Timer(self.ms(wait_ms), unit="ps")
        return self.decode(end, o0, e0)

    def decode(self, end, o0, e0):
        ev = self.line.ev[e0:]
        ev = [(c, v) for c, v in ev if c > end]
        oe = self.oe[o0:]
        if not ev:
            assert not any(v for _, v in oe if True), f"sensor drove the line without answering {oe}"
            return None, None
        bitc = self.bit / 20000
        chars, starts, stops, grid = [], [], [], set()
        i = 0
        while i < len(ev):
            c, v = ev[i]
            if v != 1:
                i += 1
                continue
            lv = []
            for k in range(10):
                t = c + (k + 0.5) * bitc
                x = 0
                for cc, vv in ev:
                    if cc > t:
                        break
                    x = vv
                lv.append(x)
            logical = [1 - x for x in lv]
            assert logical[0] == 0 and logical[9] == 1, f"start/stop {logical}"
            data = logical[1:8]
            assert sum(data + [logical[8]]) % 2 == 0, f"parity {logical}"
            chars.append(chr(sum(v << k for k, v in enumerate(data))))
            grid |= {(cc - c) % self.cbit for cc, _ in ev if c <= cc < c + 9.5 * bitc}
            starts.append(c)
            stops.append(c + 10 * bitc)
            while i < len(ev) and ev[i][0] < c + 9.5 * bitc:
                i += 1
        drive_on = [c for c, v in oe if v == 1]
        drive_off = [c for c, v in oe if v == 0]
        t = {
            "first_start_ms": (starts[0] - end) * 2e-5 * self.s,
            "marking_ms": (starts[0] - drive_on[0]) * 2e-5 * self.s if drive_on else None,
            "gaps_ms": [(a - b_) * 2e-5 * self.s for a, b_ in zip(starts[1:], stops)],
            "release_ms": (drive_off[-1] - stops[-1]) * 2e-5 * self.s if drive_off else None,
            "widths": grid,
        }
        return "".join(chars), t


def check_timing(t):
    """SDI-12 7.0 limits with the 0.40 ms tolerances."""
    assert 8.33 - 0.40 <= t["first_start_ms"] <= 15.0 + 0.40, f"first start bit {t['first_start_ms']:.2f} ms"
    assert t["marking_ms"] >= 8.33 - 0.40, f"marking {t['marking_ms']:.2f} ms"
    assert all(g <= 1.66 for g in t["gaps_ms"]), f"gaps {t['gaps_ms']}"
    assert t["release_ms"] is not None and -0.01 <= t["release_ms"] <= 7.5 + 0.40, f"release {t['release_ms']}"


async def start(dut, s, defines=None):
    b = Bench(dut)
    await b.start()
    r = Recorder(b, s, 2084 if s == 20 else 41666)  # the firmware's bit: 2 x BT clocks
    data = {ADDR: ord("0"), NVAL: ord("2"), NCMD: 0, NERR: 0, NBRK: 0}
    for k, ch in enumerate(ID_TEXT + "\0"):
        data[IDS + k] = ord(ch)
    for k, ch in enumerate(VAL_TEXT + "\0"):
        data[VALS + k] = ord(ch)
    nw, _ = await load(b, fw_text(), 1, defines, data=data)
    await ClockCycles(dut.clk, 500)
    return b, r, len(nw)


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_sdi12_model(dut):
    """The model alone: '0' = 0x30 framed with negative logic, even parity."""
    assert frame(0x30) == [1, 1, 1, 1, 1, 0, 0, 1, 1, 0]
    assert frame(ord("!")) == [1, 0, 1, 1, 1, 1, 0, 1, 1, 0]
    assert len(ID_TEXT) == 2 + 8 + 6 + 3
    dut._log.info("SDI model: 7E1 frames in negative logic, identification field widths 2+8+6+3")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sdi12_commands(dut):
    """Times / 20: a!, aI!, aM!, aD0!, ?! after a break; a command without a break while
    awake; another address (no answer, then standby); after 120 ms of marking (asleep) a
    command and a 5 ms break plus a command not answered; a parity error not answered."""
    s = 20
    b, r, nw = await start(dut, s, FAST)
    ok = []

    async def want(text, answer, **kw):
        wait = 30.0 if answer is None else 12.0 + 11 * 0.84 * (len(answer) + 1)
        got, t = await r.command(text, wait_ms=wait, **kw)
        assert got == answer, f"{text}: answer {got!r}, want {answer!r}"
        if answer is not None:
            check_timing(t)
            assert t["widths"] == {0}, f"{text}: bit grid {t['widths']}"
            ok.append((text, round(t["first_start_ms"], 2), round(t["marking_ms"], 2),
                       round(max(t["gaps_ms"] or [0]), 2), round(t["release_ms"], 2)))
        dut._log.info(f"SDI {text}: {got!r}")

    await want("0!", "0\r\n")
    await want("0I!", "0" + ID_TEXT + "\r\n")
    await want("0M!", "00002\r\n")
    await want("0D0!", "0" + VAL_TEXT + "\r\n")
    await want("?!", "0\r\n")
    await want("0D0!", "0" + VAL_TEXT + "\r\n", brk=False)  # awake: no break needed
    await want("1M!", None)  # another sensor: no answer, standby
    await want("0!", None, brk=False)  # standby: needs a break
    await want("0!", "0\r\n")
    await r.mark(120)  # asleep after 100 ms of marking
    await want("0!", None, brk=False)
    await r.brk(5.0)  # too short (under 6.5 ms): still asleep
    await r.mark(9)
    await want("0!", None, brk=False)
    await want("0M!", "00002\r\n")
    await want("0!", None, bad_parity_at=1)
    await want("0!", "0\r\n")
    c = await mem(b, NCMD, 3)
    assert c[0] == len(ok), f"NCMD {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"SDI commands (times / 20, shown x 20 in ms): (command, first start, marking, largest "
                  f"gap, release) {ok}; counters (answers, errors, breaks) {c}; words {nw}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sdi12_realtime(dut):
    """Real time, 1200 baud: break 12 ms, marking 8.33 ms, 0! answered 0<CR><LF> within the
    7.0 windows; every bit 41,666 clocks."""
    b, r, _ = await start(dut, 1)
    got, t = await r.command("0!", wait_ms=45)
    assert got == "0\r\n", f"answer {got!r}"
    check_timing(t)
    assert t["widths"] == {0}, f"bit grid {t['widths']}"
    assert await late(b) == (0, 0)
    dut._log.info(f"SDI realtime: 0! -> 0<CR><LF>; first start bit {t['first_start_ms']:.2f} ms after the "
                  f"command, marking {t['marking_ms']:.2f} ms, gaps {[round(g, 3) for g in t['gaps_ms']]} ms, "
                  f"released {t['release_ms']:.3f} ms after the last stop bit")
