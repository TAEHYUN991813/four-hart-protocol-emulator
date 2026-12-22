# PMBus 1.3.1 Part III(AVSBus) 원문으로 쓴 독립 master·slave 모델로 avsbus.pe 의 slave(hart 0)와 master(hart 1)의 frame, CRC-3, SlaveAck, status 응답 frame, resync, alert 를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/avsbus.md), COCOTB_TEST_MODULES=test_avsbus;
AVS_FW selects another firmware file (controls).

The models are written from the PMBus Power System Management Protocol Specification Part
III (AVSBus), Revision 1.3.1, 13 March 2015 (original):
- 5.2, 5.5: the master keeps AVS_MData high when not sending; the slave keeps AVS_SData
  high except to signal an alert, which it does by pulling it low while idle until the
  master starts a frame. 5.6: 34 clock pulses with MData high resynchronize the slave.
  5.8: a suspended clock is low.
- 6.1, 6.2: a transmitter launches at the clock rise, a receiver captures at the fall.
- 6.7 SlaveAck: 10b bad CRC, 11b good CRC but invalid selector, type, data or action, 01b
  unavailable, 00b done. 6.8 StatusResponse: VDone, StatusAlert, AVS_Control, two
  manufacturer bits. 6.9 CRC-3 x^3 + x + 1 over the first 29 bits, register at 0 before
  the first shift. 6.10 voltage writes outside VOUT_MIN..VOUT_MAX get 11b. 6.11 write and
  commit (00b), write and hold (01b).
- 7.1, 7.2, Table 5: master sub-frame 01, Cmd, CmdGroup, CmdDataType, Select, CmdData
  (all 1s in a read), CRC; slave sub-frame SlaveAck, 0, StatusResponse, 21 1s or CmdData
  and 5 1s, CRC; the slave sub-frame follows the master sub-frame. 7.3: a master sub-frame
  may start together with the slave sub-frame of the previous frame. 7.4: during the first
  master sub-frame after idle the slave sends a Status Response Frame (prefix 00b or 11b,
  0, StatusResponse, 1s, CRC).
- 8.1 voltage 1 mV/LSB, 8.3 current, 8.4 temperature read only, 8.5 voltage reset data 0,
  8.6 power mode 000b or 011b..111b (001b, 010b reserved), 8.8 status, write 1 to clear,
  VDone bit 15, 8.9 version 0000b for PMBus 1.3, select 1111b.
The defaults (900 mV, 600..1200 mV), the clock rate, the host commands and the data
memory addresses come from the firmware header. Results are printed as 'AVS ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("AVS_FW", os.path.join(HERE, "..", "firmware", "avsbus.pe"))
CLK, MD, SD = 2, 3, 4
STH, STL, C_FR, C_CRC = 0x0F, 0x10, 0x13, 0x14
HALF_NS = 12480         # the firmware's default 312 ticks of 40 ns (40.06 kHz)
HALF_CLK = 624
CURR, TEMP = 0x0A, 0x0C


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def crc3(bits):
    """6.9: CRC-3, polynomial x^3 + x + 1, register 0 at the start, MSB first."""
    r = 0
    for b in bits:
        fb = (r >> 2 & 1) ^ b
        r = (r << 1) & 7
        if fb:
            r ^= 0b011
    return r


def tobits(v, n):
    return [v >> (n - 1 - i) & 1 for i in range(n)]


def master_frame(cmd, grp, typ, sel, data, bad_crc=False):
    """7.1, 7.2: 32 bits."""
    b = [0, 1] + tobits(cmd, 2) + [grp] + tobits(typ, 4) + tobits(sel, 4) + tobits(data, 16)
    c = crc3(b) ^ (1 if bad_crc else 0)
    return b + tobits(c, 3)


def slave_fields(bits):
    """SlaveAck, StatusResponse, the 16 bits after them, CRC ok."""
    v = lambda a, n: int("".join(map(str, bits[a:a + n])), 2)
    return v(0, 2), bits[2], v(3, 5), v(8, 16), crc3(bits[:29]) == v(29, 3)


class Master:
    """Master from 5.2, 6.1, 6.2, 7; half period in ns."""

    def __init__(self, b, half_ns=HALF_NS):
        self.b, self.half = b, half_ns
        b.drive(CLK, 0)
        b.drive(MD, 1)
        self.sd = Edges(b, SD)
        self.clk = Edges(b, CLK)

    async def clocks(self, out_bits):
        """One clock per bit: MData set at the rise, SData taken at the fall."""
        got = []
        for x in out_bits:
            self.b.drive(CLK, 1)
            self.b.drive(MD, x)
            await Timer(self.half, unit="ns")
            self.b.drive(CLK, 0)
            got.append(self.b.level(SD))
            await Timer(self.half, unit="ns")
        self.b.drive(MD, 1)
        return got

    async def frame(self, *a, **kw):
        """A frame after idle: (status frame bits, slave sub-frame bits)."""
        got = await self.clocks(master_frame(*a, **kw) + [1] * 32)
        await Timer(20, unit="us")
        return got[:32], got[32:]

    async def frames(self, frames):
        """Master sub-frames back to back, each starting with the slave sub-frame of the one
        before (7.3); returns the 32-bit slave sub-frames."""
        bits = []
        for f in frames:
            bits += master_frame(*f)
        got = await self.clocks(bits + [1] * 32)
        await Timer(20, unit="us")
        return [got[32 * k:32 * k + 32] for k in range(len(frames) + 1)]

def setup_min(data_ev, clk_ev, half_clk):
    """6.1, 6.2: data launched at a rise, captured at the next fall. For every data change
    followed by a fall within half a period: the time to that fall (clocks); the smallest
    is the setup margin. Changes in a low phase (the next fall more than half a period
    away) are hold-side changes and are skipped."""
    falls = [t for t, v in clk_ev.ev if v == 0]
    worst, j = None, 0
    for t, _ in data_ev.ev:
        while j < len(falls) and falls[j] <= t:
            j += 1
        if j < len(falls) and falls[j] - t <= half_clk:
            d = falls[j] - t
            worst = d if worst is None else min(worst, d)
    return worst



async def boot(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    b.drive(CLK, 0)
    b.drive(MD, 1)
    words, _ = await load(b, text(), harts, data=data)
    await ClockCycles(dut.clk, 400)
    return b, len(words)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_avs_slave(dut):
    """40 kHz: the status frame, voltage read, write and commit, out of range, write and
    hold, a bad CRC, group 1, current and temperature, power mode, version, status read,
    voltage reset; launch timing."""
    b, words = await boot(dut, 1, {CURR: 0x00, CURR + 1: 150, TEMP: 0x01, TEMP + 1: 0xC2})
    m = Master(b)
    await Timer(20, unit="us")
    st, r = await m.frame(3, 0, 0, 0, 0xFFFF)
    sack, z, sstat, sones, scrc = slave_fields(st)
    assert st[:2] == [1, 1] and z == 0 and sstat == 0b10100 and sones == 0xFFFF and scrc, f"status frame {st}"
    res = {}

    async def do(name, *a, **kw):
        _, r = await m.frame(*a, **kw)
        ack, z, stt, data, ok = slave_fields(r)
        assert z == 0 and ok, f"{name}: slave sub-frame {r}"
        res[name] = (ack, stt, data)
        return ack, data

    assert await do("rd_v", 3, 0, 0, 0, 0xFFFF) == (0, 900)
    assert await do("wr_v", 0, 0, 0, 0, 1000) == (0, 0xFFFF)
    assert await do("rd_v2", 3, 0, 0, 0, 0xFFFF) == (0, 1000)
    assert (await do("wr_hi", 0, 0, 0, 0, 1500))[0] == 3, "above VOUT_MAX"
    assert (await do("wr_lo", 0, 0, 0, 0, 500))[0] == 3, "below VOUT_MIN"
    assert (await do("hold", 1, 0, 0, 0, 800))[0] == 0
    assert await do("rd_v3", 3, 0, 0, 0, 0xFFFF) == (0, 1000), "held value applied"
    assert (await do("bad", 0, 0, 0, 0, 700, bad_crc=True))[0] == 2, "bad CRC"
    assert await do("rd_v4", 3, 0, 0, 0, 0xFFFF) == (0, 1000)
    assert (await do("grp", 3, 1, 0, 0, 0xFFFF))[0] == 3, "group 1"
    assert await do("cur", 3, 0, 2, 0, 0xFFFF) == (0, 150)
    assert await do("tmp", 3, 0, 3, 0, 0xFFFF) == (0, 450)
    assert (await do("wcur", 0, 0, 2, 0, 5))[0] == 3, "current is read only"
    assert (await do("pm1", 0, 0, 5, 0, 1))[0] == 3, "power mode 001b reserved"
    assert (await do("pm3", 0, 0, 5, 0, 3))[0] == 0
    assert await do("rpm", 3, 0, 5, 0, 0xFFFF) == (0, 3)
    assert await do("ver", 3, 0, 15, 15, 0xFFFF) == (0, 0)
    assert (await do("ver0", 3, 0, 15, 0, 0xFFFF))[0] == 3, "version needs select 1111b"
    assert await do("sts", 3, 0, 14, 15, 0xFFFF) == (0, 0x8000), "status broadcast read"
    assert (await do("rsel", 3, 0, 0, 3, 0xFFFF))[0] == 3, "rail 3 does not exist"
    assert (await do("rst", 0, 0, 4, 15, 0))[0] == 0
    assert await do("rd_v5", 3, 0, 0, 0, 0xFFFF) == (0, 900), "voltage reset"
    su = setup_min(m.sd, m.clk, HALF_CLK)
    assert su is not None and su >= HALF_CLK - 30, f"SData setup to the fall {su} clocks"
    cnt = await mem(b, C_FR, 2)
    assert await late(b) == (0, 0)
    dut._log.info(f"AVS slave 40 kHz: status frame 11 0 10100 1s, CRC right; voltage 900 -> 1000 (write and commit), "
                  f"1500 and 500 -> 11b, hold 800 not applied, bad CRC -> 10b, group 1 -> 11b, current 150, temperature "
                  f"450, current write 11b, power mode 1 -> 11b and 3 set, version 0 (select 1111b only), status 8000h, "
                  f"rail 3 -> 11b, reset to 900; every slave sub-frame CRC right; SData set at least {su} clocks "
                  f"({su / 50:.2f} us) before the capturing fall (launched within {HALF_CLK - su} clocks of the rise); "
                  f"sub-frames {cnt[0]}, bad CRC {cnt[1]}; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_avs_overlap_resync_alert(dut):
    """Back-to-back sub-frames (7.3); a broken frame then 34 ones (5.6); an alert by a
    status bit (OCW): SData low while idle, prefix 00 and StatusAlert, cleared by a status
    write."""
    b, words = await boot(dut, 1, {STH: 0x40})
    m = Master(b)
    await Timer(20, unit="us")
    assert b.level(SD) == 0, "no alert while idle"
    st, r = await m.frame(3, 0, 14, 0, 0xFFFF)
    assert st[:3] == [0, 0, 0] and slave_fields(st)[2] == 0b11100 and slave_fields(st)[4], f"alert status frame {st}"
    ack, z, stt, data, ok = slave_fields(r)
    assert (ack, data) == (0, 0xC000) and stt & 0b01000, f"status {data:#x}"
    _, r = await m.frame(0, 0, 14, 0, 0x4000)       # clear OCW
    await Timer(20, unit="us")
    assert slave_fields(r)[0] == 0 and b.level(SD) == 1, "alert not cleared"
    subs = await m.frames([(0, 0, 0, 0, 1100), (3, 0, 0, 0, 0xFFFF), (3, 0, 2, 0, 0xFFFF)])
    f1, f2, f3 = (slave_fields(x) for x in subs[1:])
    assert f1[0] == 0 and f2[:4:3] == (0, 1100) and f3[0] == 0 and all(x[4] for x in (f1, f2, f3)), \
        f"overlapped {f1} {f2} {f3}"
    # a broken frame: 10 bits of a sub-frame, then 34 ones, then a normal frame
    await m.clocks(master_frame(3, 0, 0, 0, 0xFFFF)[:10] + [1] * 40)
    await Timer(20, unit="us")
    st, r = await m.frame(3, 0, 0, 0, 0xFFFF)
    assert slave_fields(r)[:4:3] == (0, 1100), f"after the resynchronization {slave_fields(r)}"
    assert await late(b) == (0, 0)
    dut._log.info(f"AVS overlap, resync, alert: SData low while idle with OCW set, status frame prefix 00 and "
                  f"StatusAlert, cleared by writing 4000h; three sub-frames back to back each answered in the next 32 "
                  f"clocks; a frame broken after 10 bits and 40 clocks of 1s, then a frame answered; words {words}")


class Slave:
    """Slave model for the master test (7.1 to 7.4)."""

    def __init__(self, b, ack=0, data=0x1234, stat=0b10100):
        self.b, self.ack, self.data, self.stat = b, ack, data, stat
        self.bad = 0            # bit 0: wrong CRC in the status frame, bit 1: in the slave sub-frame
        b.drive(SD, 1)
        self.frames = []
        self.md = Edges(b, MD)
        self.clk = Edges(b, CLK)
        cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        clk = b.line(CLK)
        while True:
            bits = []
            while len(bits) < 2 or bits[-2:] != [0, 1]:
                await FallingEdge(clk)
                bits.append(b.level(MD))
            sf = [1, 1, 0] + tobits(self.stat, 5) + [1] * 21
            sf += tobits(crc3(sf) ^ (self.bad & 1), 3)
            rx = [0, 1]
            for k in range(2, 32):
                await RisingEdge(clk)
                b.drive(SD, sf[k])
                await FallingEdge(clk)
                rx.append(b.level(MD))
            cmd = int("".join(map(str, rx[2:4])), 2)
            body = [self.ack >> 1, self.ack & 1, 0] + tobits(self.stat, 5)
            body += tobits(self.data, 16) + [1] * 5 if cmd == 3 else [1] * 21
            body += tobits(crc3(body) ^ (self.bad >> 1 & 1), 3)
            md2 = []
            for k in range(32):
                await RisingEdge(clk)
                b.drive(SD, body[k])
                await FallingEdge(clk)
                md2.append(b.level(MD))
            b.drive(SD, 1)
            self.frames.append((rx, md2))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_avs_master(dut):
    """The master against the slave model: sub-frame layout and CRC, MData high during the
    slave sub-frame and at idle, MData changed only after rises, the clock low when
    suspended; read and write answers; a slave sub-frame with a bad CRC flagged; resync
    clocks; the alert level."""
    b = Bench(dut)
    await b.start()
    s = Slave(b)
    words = len((await load(b, text(), 2))[0])
    h = Host(b)

    async def cmd(c, n, t=20000):
        h.out += c
        await h.wait_got(n, t)
        r = h.got[:n]
        del h.got[:n]
        return r

    r = await cmd([1, 3 << 5 | 0, 0, 0xFF, 0xFF], 5)
    assert r == [0xD4, 0x14, 0x12, 0x34, 3], f"read {r}"
    r = await cmd([1, 0 << 5 | 1, 0, 0x03, 0xE8], 5)
    rx, md2 = s.frames[-1]
    assert rx == master_frame(0, 0, 1, 0, 1000) and md2 == [1] * 32, f"write sub-frame {rx}"
    assert r[1:4] == [0x14, 0xFF, 0xFF] and r[4] == 3, f"write {r}"
    s.ack, s.stat = 3, 0b00100
    r = await cmd([1, 3 << 5 | 2, 0, 0xFF, 0xFF], 5)
    assert r[1] == 0xC4 and r[4] == 3, f"11b {r}"
    rd = s.frames[-1][0]
    assert rd == master_frame(3, 0, 2, 0, 0xFFFF), "read sub-frame"
    s.data = 0x0F0F
    s.stat = 0b10100
    s.ack = 0
    r = await cmd([1, 3 << 5, 15, 0xFF, 0xFF], 5)
    assert r[2:4] == [0x0F, 0x0F], f"data {r}"
    # 6.9: one wrong CRC bit in the slave sub-frame, then in the status frame; each flag
    # must drop alone and come back with the next good frame
    crc_flags = []
    for s.bad in (2, 1, 0):
        r = await cmd([1, 3 << 5, 0, 0xFF, 0xFF], 5)
        crc_flags.append(r[4])
    assert crc_flags == [1, 2, 3], f"CRC flags with a bad slave sub-frame, a bad status frame, good: {crc_flags}"
    clk_before = len(s.clk.ev)
    r = await cmd([2], 1)
    resync_clocks = (len(s.clk.ev) - clk_before) // 2
    assert r == [1] and resync_clocks >= 34, f"resync {resync_clocks}"
    b.drive(SD, 0)
    r = await cmd([3], 1)
    b.drive(SD, 1)
    assert r == [0], "alert level"
    await h.stop()
    rises = [t for t, v in s.clk.ev if v == 1]
    su = setup_min(s.md, s.clk, HALF_CLK)
    assert su is not None and su >= HALF_CLK - 10, f"MData setup to the fall {su} clocks"
    assert b.level(CLK) == 0 and b.level(MD) == 1, "idle levels"
    periods = {b2 - a for a, b2 in zip(rises, rises[1:]) if b2 - a < 4 * HALF_CLK}
    assert periods == {2 * HALF_CLK}, f"clock periods {periods}"
    assert await late(b) == (0, 0)
    dut._log.info(f"AVS master: read and write sub-frames bit for bit with the CRC-3, MData 1 during the slave "
                  f"sub-frame and at idle, clock {2 * HALF_CLK} clocks per period (40 kHz), MData set {su} clocks before each fall, "
                  f"clock low when suspended; answers and CRC flags passed to the host; CRC flags {crc_flags} for a wrong CRC in the slave sub-frame, in the status frame, in none; resync {resync_clocks} clocks; "
                  f"alert level read; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_avs_loopback(dut):
    """Both harts: the master on hart 1 reads and writes the slave on hart 0."""
    b, words = await boot(dut, 3)
    h = Host(b)

    async def cmd(c, n):
        h.out += c
        await h.wait_got(n, 20000)
        r = h.got[:n]
        del h.got[:n]
        return r

    out = [await cmd([1, 3 << 5, 0, 0xFF, 0xFF], 5), await cmd([1, 0, 0, 0x04, 0x4C], 5),
           await cmd([1, 3 << 5, 0, 0xFF, 0xFF], 5), await cmd([1, 0, 0, 0x07, 0xD0], 5)]
    await h.stop()
    assert out[0][2:] == [0x03, 0x84, 3] and out[1][1] == 0x14 and out[2][2:4] == [0x04, 0x4C] and out[3][1] == 0xD4, \
        f"{out}"
    dut._log.info(f"AVS loopback: {out}; words {words}")
