# KNX Association 강의 자료와 NCN5121/TP-UART 데이터시트로 쓴 독립 모델(능동 pulse, 13 bit 문자, check octet, ACK 창, 50 bit idle, 0 우세 중재)로 knx.pe 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/knx.pe. Run from a private run directory (docs/knx.md),
COCOTB_TEST_MODULES=test_knx; KNX_FW selects another firmware file (controls).

The KNX standard (03_02_02 Communication Medium TP1) is a members' document and was not
read. The model is written from these public descriptions of it:
- KNX Association, "Serial Data Transmission and KNX Protocol", KNX Tutor Seminar
  E0808f: control field 1 0 R 1 P P 0 0 (R = 0 for a repetition, P priority 00 system,
  10 alarm, 01 normal high, 11 normal low); source and destination addresses; octet 6
  bit 7 = 1 for a group address; the check field by cross check with odd parity added to
  all characters (the complement of the XOR); characters with even parity and one stop
  bit, a delay t4 of 2 bit times between characters (13 bit times per character); the
  acknowledgement in the character after a break t2 of one character width; IACK 0xCC,
  INACK 0x0C, BUSY 0xC0; a bus idle time t3 of 50 bit times after the acknowledgement;
  priorities 1 and 2 and repetitions may start at once, lower ones t1 = 3 bit times later;
  a 0 overrides a 1, so the device that sends a 0 where another sends a 1 goes on;
  repetitions after INACK, BUSY or no IACK, up to three.
- onsemi NCN5121 datasheet (Rev. 5): 9600 bit/s, a bit period of 104 us, a logical 0 is
  the active pulse of 35 us, a 1 is no pulse.
- Siemens TP-UART 2 technical manual: 15 bit times of idle before the acknowledgement
  character; data bits LSB first.
The frame layout (octet 6 low nibble LG, LG + 8 octets in all) is taken from the KNX
"Data Link Layer General" 03_03_02 v01.02.02 (LG counts the APDU octets) as the firmware
uses it. Most tests run with times divided by 10 (firmware constants and model alike);
test_knx_realtime runs at 9600 bit/s. Results are printed as 'KNX ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("KNX_FW", os.path.join(HERE, "..", "firmware", "knx.pe"))
P = 0
OWNH, OWNL, GRPH, GRPL = 0, 1, 2, 3
RXOK, RXERR, ACKS, TXOK, TXREP, TXLOST = 11, 12, 13, 14, 15, 16
RBUF = 0xA0
# times / 10: segments 42 + 45 + 173 ticks = 260-tick bit (10.4 us)
FAST = {"S1M": 40, "S2M": 43, "S3M": 171, "BTM": 258, "I1H": 0x01, "I1L": 0x04,
        "RTH": 0x04, "RTL": 0x8A, "AWH": 0x14, "AWL": 0xCD}
ME = 0x1105        # the chip: individual address 1.1.5
GROUP = 0x0809     # its group address 1/0/9


# ---------------------------------------------------------------- KNX model
def check_octet(octets):
    """Cross check: odd parity of every bit column = the complement of the XOR."""
    x = 0
    for o in octets:
        x ^= o
    return x ^ 0xFF


def frame(src, dst, group, tpdu, prio=3, repeat=False):
    """Standard frame: control 1 0 R 1 P P 0 0, source, destination, octet 6 (address
    type, hop count 6, LG = len(tpdu) - 1), TPDU, check octet."""
    ctrl = 0x90 | (0 if repeat else 0x20) | (prio << 2)
    o6 = (0x80 if group else 0) | (6 << 4) | (len(tpdu) - 1)
    body = [ctrl, src >> 8, src & 0xFF, dst >> 8, dst & 0xFF, o6] + list(tpdu)
    return body + [check_octet(body)]


def char_bits(o, bad_parity=False):
    data = [(o >> i) & 1 for i in range(8)]
    par = (sum(data) % 2) ^ bad_parity
    return [0] + data + [par, 1]


class Bus:
    """The KNX line on P0 (open drain, pulled up): the test's model device pulls it low
    for its 0 pulses; the chip does the same with its own pin driver."""

    def __init__(self, b, scale):
        self.b, self.s = b, scale
        # 9600 bit/s and 35 us pulses; at 1/10 the model uses the scaled firmware's own
        # 260-tick bit and 87-tick pulse, so that rounding does not add a 0.16 % rate error
        self.bit_ps = round(1e12 / 9600) if scale == 1 else 260 * 40000
        self.pulse_ps = round(35e6) if scale == 1 else 87 * 40000
        self.samp_ps = round(17e6 / scale)
        b.drive(P, None)
        self.e = Edges(b, P)

    async def send_char(self, o, bad_parity=False, start_ps=None):
        """One character; returns False if a 1 it sent read back as 0 (it lost)."""
        for v in char_bits(o, bad_parity):
            if v == 0:
                self.b.drive(P, 0)
            await Timer(self.samp_ps, unit="ps")
            if v == 1 and self.b.level(P) == 0:
                return False
            await Timer(self.pulse_ps - self.samp_ps, unit="ps")
            self.b.drive(P, None)
            await Timer(self.bit_ps - self.pulse_ps, unit="ps")
        return True

    async def send(self, octets, bad_parity_at=None):
        for k, o in enumerate(octets):
            await self.send_char(o, bad_parity_at == k)
            await Timer(2 * self.bit_ps, unit="ps")  # t4
        return now_clk()

    def chars(self, c_from):
        """Characters on the line after clock c_from, from the falling edges: each start
        edge, then each bit read at 17 us (scaled) after its nominal start."""
        ev = [(c, v) for c, v in self.e.ev if c > c_from]
        bitc = self.bit_ps / 20000
        out, i = [], 0
        while i < len(ev):
            c, v = ev[i]
            if v != 0:
                i += 1
                continue
            bits = []
            for k in range(11):
                t = c + k * bitc + self.samp_ps / 20000
                lv = 1
                for cc, vv in ev:
                    if cc > t:
                        break
                    lv = vv
                bits.append(lv)
            assert bits[0] == 0 and bits[10] == 1, f"start/stop at {c}: {bits}"
            data = bits[1:9]
            par_ok = sum(data + [bits[9]]) % 2 == 0
            out.append((c, sum(v << k for k, v in enumerate(data)), par_ok))
            while i < len(ev) and ev[i][0] < c + 10.5 * bitc:
                i += 1
        return out

    def pulses(self, c_from, c_to):
        """Widths (clocks) of the low pulses between two clocks."""
        return [e - s for s, e in self.e.pulses(0) if c_from <= s <= c_to]


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def start(dut, scale):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, scale)
    await load(b, fw_text(), 1, FAST if scale == 10 else None,
               data={OWNH: ME >> 8, OWNL: ME & 0xFF, GRPH: GROUP >> 8, GRPL: GROUP & 0xFF,
                     RXOK: 0, RXERR: 0, ACKS: 0, TXOK: 0, TXREP: 0, TXLOST: 0})
    await ClockCycles(dut.clk, 200)
    return b, bus


async def counters(h):
    return tuple(await h.mem(RXOK, 6))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_knx_model(dut):
    """The model alone: check octet = complement of the XOR (odd column parity), the
    control field of a first try and of a repetition, 13 bit times per character."""
    f = frame(0x1101, 0x0809, True, [0x00, 0x81])
    assert f[:7] == [0xBC, 0x11, 0x01, 0x08, 0x09, 0xE1, 0x00] and len(f) == 9
    x = 0
    for o in f:
        x ^= o
    assert x == 0xFF
    for col in range(8):
        assert sum((o >> col) & 1 for o in f) % 2 == 1  # odd parity of every column
    assert frame(0x1101, 0x0809, True, [0, 0x81], repeat=True)[0] == 0x9C
    assert len(char_bits(0x55)) + 2 == 13
    dut._log.info("KNX model: check octet = NOT XOR (odd column parity), BC / 9C control fields")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_knx_rx(dut):
    """Times / 10: frames from the model to the chip's group address, another group, the
    chip's individual address, with a wrong check octet, with a parity error; ACK or NACK
    exactly 15 bit times after the last character, pulses of 35 us (scaled)."""
    b, bus = await start(dut, 10)
    h = Host(b)
    bitc = bus.bit_ps / 20000
    res = []

    async def case(name, octs, ack, report, **kw):
        n0 = len(h.got)
        end = await bus.send(octs, **kw)
        await Timer(round(40 * bus.bit_ps), unit="ps")
        ch = bus.chars(end - 2 * bitc - 1)
        await h.wait_got(n0 + 1, 2000)
        assert h.got[n0] == report, f"{name}: report {h.got[n0]:02x}, want {report:02x}"
        if ack is None:
            assert ch == [], f"{name}: the chip answered {ch}"
        else:
            assert [(v, p) for _, v, p in ch] == [(ack, True)], f"{name}: answer {ch}"
            stop_end = end - 2 * bitc  # end of the last character's stop bit
            gap = (ch[0][0] - stop_end) / bitc
            assert abs(gap - 15) <= 0.02, f"{name}: answer {gap:.3f} bit times after the frame"
            pw = bus.pulses(ch[0][0] - 1, ch[0][0] + 11 * bitc)
            assert set(pw) == {2 * 87}, f"{name}: pulse widths {sorted(set(pw))}"
            res.append((name, round(gap, 3)))
        dut._log.info(f"KNX rx {name}: report {report:02x}, answer {None if ack is None else hex(ack)}")
        await Timer(round(60 * bus.bit_ps), unit="ps")

    f1 = frame(0x1101, GROUP, True, [0x00, 0x81])
    await case("group write", f1, 0xCC, 0x40 | len(f1))
    got = await h.mem(RBUF, len(f1))
    assert got == f1, f"buffer {got}"
    f2 = frame(0x1101, 0x0A01, True, [0x00, 0x80])
    await case("other group", f2, None, len(f2))
    f3 = frame(0x1201, ME, False, [0x43, 0x00, 0x11, 0x22, 0x33], prio=0)
    await case("individual, 5-octet TPDU", f3, 0xCC, 0x40 | len(f3))
    f4 = frame(0x1101, GROUP, True, [0x00, 0x81])
    f4[-1] ^= 0x10
    await case("wrong check octet", f4, 0x0C, 0x60 | len(f4))
    f5 = frame(0x1101, GROUP, True, [0x00, 0x80])
    await case("parity error in octet 7", f5, 0x0C, 0x60 | len(f5), bad_parity_at=6)
    await h.stop()
    c = await counters(h)
    assert c[:3] == (3, 2, 4), f"counters {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"KNX rx: answers {res} bit times after the frames; counters (ok, err, acks) {c[:3]}")


class Acker:
    """The model as the addressed device: answers each frame sent by the chip with the next
    code in `codes` (None = no answer) 15 bit times after its end."""

    def __init__(self, bus, codes):
        self.bus, self.codes, self.frames, self.idle = bus, list(codes), [], []
        cocotb.start_soon(self._run())

    async def _run(self):
        bus = self.bus
        line = bus.b.line(P)
        bitc = bus.bit_ps / 20000
        while self.codes:
            while bus.b.level(P) == 1:
                await line.value_change
            c0 = now_clk()
            ends = [e for s_, e in bus.e.pulses(0) if e < c0]
            if ends:  # bit times since the end of the last pulse on the line
                self.idle.append((c0 - ends[-1]) / bitc)
            # read the frame octet by octet from the line
            octs = []
            n = 23
            while len(octs) < n:
                await Timer(round(11 * bus.bit_ps), unit="ps")
                ch = bus.chars(c0 - 1)
                if len(ch) > len(octs):
                    octs = [v for _, v, _ in ch]
                    if len(octs) >= 6:
                        n = 8 + (octs[5] & 0x0F)
                if len(octs) < n:
                    while bus.b.level(P) == 1:
                        await line.value_change
            self.frames.append(octs)
            last = bus.chars(c0 - 1)[n - 1][0]
            stop_end = last + 11 * bitc
            code = self.codes.pop(0)
            if code is not None:
                await Timer(round((stop_end + 15 * bitc - now_clk()) * 20000), unit="ps")
                await bus.send_char(code)
            await Timer(round(30 * bus.bit_ps), unit="ps")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_knx_tx(dut):
    """Times / 10: the host sends frames; the model acknowledges at once, after a NACK, a
    BUSY and a silence, or never; repetitions with R = 0; idle time before each attempt;
    the frame on the line equals the host's with the check octet; pulses 35 us."""
    b, bus = await start(dut, 10)
    h = Host(b)
    bitc = bus.bit_ps / 20000
    plans = [([0xCC], 0x80, 1), ([0x0C, None, 0xC0, 0xCC], 0x80, 4), ([None] * 4, 0x83, 4)]
    idles = []
    for codes, want, attempts in plans:
        ak = Acker(bus, codes)
        body = frame(ME, GROUP + 1, True, [0x00, 0x81], prio=3)[:-1]
        c0 = now_clk()
        n0 = len(h.got)
        h.out += [len(body)] + body
        await h.wait_got(n0 + 1, 30000)
        assert h.got[n0] == want, f"result {h.got[n0]:02x}, want {want:02x}"
        assert len(ak.frames) == attempts, f"{len(ak.frames)} attempts, want {attempts}"
        for k, fr in enumerate(ak.frames):
            exp = frame(ME, GROUP + 1, True, [0x00, 0x81], prio=3, repeat=k > 0)
            assert fr == exp, f"attempt {k}: {[hex(x) for x in fr]} != {[hex(x) for x in exp]}"
        # idle before each attempt: 53 bit times for the first (low priority), 50 for a
        # repetition, 150 after BUSY (measured from the end of the last pulse)
        need = [53] + [150 if c == 0xC0 else 50 for c in codes[:attempts - 1]]
        idle = ak.idle[-attempts:]
        assert all(i >= n for i, n in zip(idle, need)), f"idle {[round(i, 1) for i in idle]} < {need}"
        idles.append([round(i, 1) for i in idle])
        ch = bus.chars(c0)
        starts = [c for c, v, _ in ch]
        # inside a frame the characters start 13 bit times apart (11 bits and t4 = 2); an
        # acknowledgement starts 26 bit times after the last character, the next attempt later
        pitch = [(y - x) / bitc for x, y in zip(starts, starts[1:]) if y - x < 20 * bitc]
        assert len(pitch) == attempts * len(body), f"{len(pitch)} character pitches: {pitch}"
        assert all(abs(p - 13) <= 0.02 for p in pitch), f"character pitch {sorted(set(pitch))} bit times, want 13"
        pw = set(bus.pulses(c0, now_clk()))
        assert pw == {2 * 87}, f"pulse widths {sorted(pw)}"
        dut._log.info(f"KNX tx answers {codes}: result {want:02x}, {attempts} attempts, R = 1 then 0")
        await Timer(round(80 * bus.bit_ps), unit="ps")
    # idle time before the first attempt of a low-priority frame: at least 53 bit times
    c = await counters(h)
    await h.stop()
    assert c[3:5] == (2, 6), f"counters {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"KNX tx: counters (tx ok, repetitions) {c[3:5]}, every pulse 87 ticks (35 us / 10); "
                  f"idle bit times before the attempts {idles}")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_knx_arbitration(dut):
    """Times / 10: the chip and the model start in the same bit; the model's source
    address is lower, so it wins at the first differing bit; its frame is intact on the
    line, the chip reads (and acknowledges) it, then sends its own frame, which the model
    acknowledges."""
    b, bus = await start(dut, 10)
    h = Host(b)
    line = b.line(P)
    mine = frame(ME, 0x0A02, True, [0x00, 0x81])[:-1]
    theirs = frame(0x1101, GROUP, True, [0x00, 0x80])  # 1.1.1 < 1.1.5: wins in the source address
    n0 = len(h.got)
    h.out += [len(mine)] + mine
    while b.level(P) == 1:
        await line.value_change
    c0 = now_clk()
    won = True
    for k, o in enumerate(theirs):
        if k:
            await Timer(2 * bus.bit_ps, unit="ps")
        won = won and await bus.send_char(o)
    assert won, "the model lost: the chip did not stop"
    ch = bus.chars(c0 - 1)
    assert [v for _, v, _ in ch[:len(theirs)]] == theirs, f"line {[hex(v) for _, v, _ in ch]}"
    await Timer(30 * bus.bit_ps, unit="ps")  # the chip's ACK for the model's frame goes by
    ak = Acker(bus, [0xCC])
    await h.wait_got(n0 + 2, 30000)
    got = h.got[n0:n0 + 2]
    assert got == [0x40 | len(theirs), 0x80], f"reports {[hex(x) for x in got]}"
    assert ak.frames[0] == frame(ME, 0x0A02, True, [0x00, 0x81]), f"chip frame {ak.frames}"
    ch = bus.chars(c0 - 1)
    acks = [v for _, v, _ in ch if v in (0xCC, 0x0C)]
    # the chip's ACK of the winner's frame on the line: the character after the frame,
    # 0xCC with even parity, 15 bit times after the end of the frame's last stop bit
    bitc = bus.bit_ps / 20000
    ack = ch[len(theirs)]
    gap = (ack[0] - (ch[len(theirs) - 1][0] + 11 * bitc)) / bitc
    assert ack[1:] == (0xCC, True) and abs(gap - 15) <= 0.02, \
        f"after the winner's frame: character {ack[1]:02x} parity good {ack[2]}, {gap:.3f} bit times after it"
    assert acks == [0xCC, 0xCC], f"acknowledgements on the line {[hex(a) for a in acks]}"
    c = await counters(h)
    await h.stop()
    assert c[5] == 1 and c[3] == 1, f"counters {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"KNX arbitration: the model's frame intact, the chip lost (TXLOST 1), acknowledged it "
                  f"and sent its own after the idle time (ACK); acknowledgements on the line {[hex(a) for a in acks]}")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_knx_realtime(dut):
    """9600 bit/s: a group write to the chip, ACK 15 bit times after, every bit 5,208
    clocks apart and every pulse 1,750 clocks (35 us)."""
    b, bus = await start(dut, 1)
    h = Host(b)
    bitc = bus.bit_ps / 20000
    f1 = frame(0x1101, GROUP, True, [0x00, 0x81])
    end = await bus.send(f1)
    await Timer(round(30 * bus.bit_ps), unit="ps")
    ch = bus.chars(end - 2 * bitc - 1)
    assert [(v, p) for _, v, p in ch] == [(0xCC, True)], f"answer {ch}"
    gap = (ch[0][0] - (end - 2 * bitc)) / bitc
    assert abs(gap - 15) <= 0.01, f"ACK {gap:.3f} bit times after the frame"
    pw = bus.pulses(ch[0][0] - 1, ch[0][0] + 11 * bitc)
    assert set(pw) == {1750}, f"pulse widths {sorted(set(pw))}"
    falls = [s for s, _ in bus.e.pulses(0) if s >= ch[0][0]]
    assert all((x - falls[0]) % 5208 == 0 for x in falls), f"pulse starts {[(x - falls[0]) for x in falls]}"
    n0 = len(h.got)
    await h.wait_got(1, 2000)
    assert h.got[0] == 0x40 | len(f1)
    # the chip's own frame at 9600 bit/s: a low-priority frame after 50 + 3 bit times of
    # idle bus, characters 13 bit times apart, pulses of 35 us, acknowledged by the model
    ak = Acker(bus, [0xCC])
    body = frame(ME, GROUP + 1, True, [0x00, 0x81], prio=3)[:-1]
    c1 = now_clk()
    h.out += [len(body)] + body
    await h.wait_got(2, 60000)
    await h.stop()
    assert h.got[1] == 0x80, f"result {h.got[1]:02x}"
    assert ak.frames == [frame(ME, GROUP + 1, True, [0x00, 0x81], prio=3)], f"chip frame {ak.frames}"
    starts = [c for c, _, _ in bus.chars(c1)][:len(body) + 1]
    idle = ak.idle[0]  # from the end of the last pulse on the line, as in test_knx_tx
    assert idle >= 53, f"idle {idle:.2f} bit times before the chip's frame, want 50 + 3"
    pitch = [(y - x) / bitc for x, y in zip(starts, starts[1:])]
    assert len(pitch) == len(body) and all(abs(p - 13) <= 0.01 for p in pitch), f"character pitch {pitch} bit times"
    pw2 = set(bus.pulses(starts[0] - 1, starts[-1] + 11 * bitc))
    assert pw2 == {1750}, f"pulse widths of the chip's frame {sorted(pw2)}"
    assert await late(b) == (0, 0)
    dut._log.info(f"KNX realtime: ACK 0xCC {gap:.3f} bit times after the frame, pulses 1,750 clocks, "
                  f"bit pitch 5,208 clocks; the chip's own frame after {idle:.2f} idle bit times, "
                  f"character pitch {sorted(set(round(p, 3) for p in pitch))} bit times, pulses 1,750 clocks")
