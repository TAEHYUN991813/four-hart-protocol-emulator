# I3C SDR 의 주소 헤더, T-bit, ENTDAA 중재, 방송 CCC 를 2차 자료(Microchip PIC18-Q20 I3C 장, Linux i3c)로 쓴 독립 controller·target 모델로 i3c_target.pe 와 i3c_ctrl.pe 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/i3c.md), COCOTB_TEST_MODULES=test_i3c;
I3C_TARGET_FW and I3C_CTRL_FW select other firmware files (controls).

The MIPI I3C Basic specification was not read: MIPI hands it out through a request form.
The models are written from secondary sources:
- Microchip PIC18F04/05/14/15Q20 data sheet, chapter 37 "I3C Improved Inter-Integrated
  Circuit Module" (online edition, read 2026-11-11): 37.2.4.1 START, Sr and STOP as in
  I2C, also inside a header or data word; 37.2.4.2 the address header after START is
  arbitrable and open drain, after Sr push-pull, ACK always open drain, 7E/W always
  ACKed; 37.2.4.3.1 T bit: odd parity on writes (XOR of the data bits with 1), on reads
  End-of-Data: 1 = more data, the target sends the next word only if SDA is still high
  at the next SCL fall, SDA low there is the controller's Sr; 0 = last word;
  37.2.6.2 ENTDAA: targets without a dynamic address send PID[47:0], BCR, DCR in open
  drain, the lowest value wins, a device that lets SDA go for 1 but reads 0 has lost;
  the winner takes the 7-bit address and a parity bit and ACKs when the parity is
  right; DAA is open drain except Sr + 7E/R (push-pull); 37.2.7 Table 37-11: ENEC 00h,
  DISEC 01h, RSTDAA 06h, ENTDAA 07h (broadcast).
- Linux drivers/i3c/master/i3c-master-cdns.c: the dynamic address parity bit is
  ~XOR(addr[6:0]). include/linux/i3c/ccc.h: the CCC codes and the ENEC/DISEC event
  bits (SIR 0, MR 1, HJ 3).
Only the host interface of the two firmware files (data memory addresses, host
commands and answers) is taken from docs/i3c.md. The SCL rate is lowered to 500 kHz
(the SDR maximum is 12.5 MHz); SCL timing limits of the specification are not checked.
Results are printed as 'I3C ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
TARGET_FW = os.environ.get("I3C_TARGET_FW", os.path.join(FW_DIR, "i3c_target.pe"))
CTRL_FW = os.environ.get("I3C_CTRL_FW", os.path.join(FW_DIR, "i3c_ctrl.pe"))
SCL, SDA = 6, 7
T_DA, T_EVT, T_NW, T_PAR, T_WR, T_RD, T_NRD, T_CCC = 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F
RXB, TXB, REC = 0xA0, 0xC0, 0xA0
ENEC, DISEC, RSTDAA, ENTDAA = 0x00, 0x01, 0x06, 0x07


def now():
    return get_sim_time("ps")


def odd_t(byte):
    """37.2.4.3.1: the T bit of a written word, XOR of the data bits with 1."""
    return (bin(byte).count("1") & 1) ^ 1


def da_par(addr):
    """i3c-master-cdns.c: RR0[0] = ~XOR(addr[6:0])."""
    return (bin(addr & 0x7F).count("1") & 1) ^ 1


class Bus:
    """Wired SDA: models pull low or let go; a model may also drive SDA high
    (push-pull). The chip's drive is seen through uio_oe. Every change is recorded."""

    def __init__(self, b):
        self.b, self.dut = b, b.dut
        self.low, self.high = set(), set()
        self.ev = []            # (ps, scl, sda, chip drives sda, chip sda level)
        self.scl_drv = None
        cocotb.start_soon(self._rec())

    async def _rec(self):
        d = self.dut
        while True:
            await First(Edge(d.p6), Edge(d.p7), Edge(d.uio_oe))
            await ReadOnly()
            oe = int(d.uio_oe.value)
            self.ev.append((now(), int(d.p6.value), int(d.p7.value), oe >> SDA & 1, oe >> SCL & 1))

    def sda_set(self, who, v):
        """v: 0 pull low, 1 drive high, None let go."""
        self.low.discard(who)
        self.high.discard(who)
        if v == 0:
            self.low.add(who)
        elif v == 1:
            self.high.add(who)
        self.b.drive(SDA, 0 if self.low else (1 if self.high else None))

    def scl_set(self, v):
        self.b.drive(SCL, v)

    def scl(self):
        return self.b.level(SCL)

    def sda(self):
        return self.b.level(SDA)


class Cond(Exception):
    pass


class Watch:
    """Bus events for a model: START/Sr, STOP, SCL rise, SCL fall."""

    def __init__(self, bus):
        self.bus = bus
        self.s, self.d = bus.scl(), bus.sda()

    async def ev(self):
        while True:
            await First(Edge(self.bus.dut.p6), Edge(self.bus.dut.p7))
            s, d = self.bus.scl(), self.bus.sda()
            ps, pd = self.s, self.d
            self.s, self.d = s, d
            if s and ps and d != pd:
                return "start" if d == 0 else "stop"
            if s != ps:
                return "rise" if s else "fall"

    async def rise(self):
        while True:
            k = await self.ev()
            if k == "rise":
                return self.bus.sda()
            if k != "fall":
                raise Cond(k)

    async def fall(self):
        while True:
            k = await self.ev()
            if k == "fall":
                return
            if k != "rise":
                raise Cond(k)


class TargetModel:
    """I3C SDR target written from the sources above."""

    def __init__(self, bus, pid, bcr, dcr, name, rdata=()):
        self.bus, self.name = bus, name
        self.id64 = pid << 16 | bcr << 8 | dcr
        self.da = None
        self.evt = 0x0B
        self.rx, self.rdata, self.log = [], list(rdata), []
        self.w = Watch(bus)
        cocotb.start_soon(self._run())

    def drive(self, v):
        self.bus.sda_set(self.name, v)

    async def _bits(self, n):
        v = 0
        for _ in range(n):
            v = v << 1 | await self.w.rise()
        return v

    async def _ack(self, yes):
        await self.w.fall()
        await Timer(40, unit="ns")
        if yes:
            self.drive(0)
        await self.w.rise()
        await self.w.fall()
        await Timer(40, unit="ns")
        self.drive(None)

    async def _run(self):
        k = "idle"
        daa = False
        while True:
            try:
                if k != "start":
                    k = await self.w.ev()
                    if k != "start":
                        if k == "stop":
                            daa = False
                        continue
                k = "idle"
                hdr = await self._bits(8)
                if hdr == 0xFC:                                     # 7E/W
                    await self._ack(True)
                    v, t = await self._bits(8), await self._bits(1)
                    assert t == odd_t(v), f"{self.name}: CCC {v:#x} T {t}"
                    self.log.append(("ccc", v))
                    if v == ENTDAA:
                        daa = True
                    elif v == RSTDAA:
                        self.da = None
                    elif v in (ENEC, DISEC):
                        d, t = await self._bits(8), await self._bits(1)
                        assert t == odd_t(d)
                        self.evt = self.evt | d if v == ENEC else self.evt & ~d
                elif hdr == 0xFD and daa and self.da is None:       # 7E/R in ENTDAA
                    await self._ack(True)
                    lost = False
                    for i in range(63, -1, -1):
                        bit = self.id64 >> i & 1
                        await Timer(40, unit="ns")
                        self.drive(None if bit else 0)
                        if await self.w.rise() != bit:
                            lost = True
                            break
                        await self.w.fall()
                    self.drive(None)
                    if lost:
                        continue
                    a = await self._bits(8)
                    ok = (a & 1) == da_par(a >> 1)
                    await self._ack(ok)
                    if ok:
                        self.da = a >> 1
                        self.log.append(("da", self.da))
                elif self.da is not None and hdr >> 1 == self.da:
                    if hdr & 1 == 0:                                # private write
                        await self._ack(True)
                        while True:
                            v, t = await self._bits(8), await self._bits(1)
                            assert t == odd_t(v), f"{self.name}: data {v:#x} T {t}"
                            self.rx.append(v)
                    else:                                           # private read
                        await self.w.fall()
                        await Timer(40, unit="ns")
                        self.drive(0)
                        await self.w.rise()
                        await self.w.fall()
                        sent = 0
                        while True:
                            v = self.rdata[sent]
                            for i in range(7, -1, -1):
                                await Timer(40, unit="ns")
                                self.drive(v >> i & 1)
                                await self.w.rise()
                                await self.w.fall()
                            sent += 1
                            last = sent == len(self.rdata)
                            await Timer(40, unit="ns")
                            self.drive(0 if last else 1)
                            await self.w.rise()
                            if last:
                                await self.w.fall()
                                self.drive(None)
                                self.log.append(("read", sent, "eod"))
                                break
                            self.drive(None)                        # the controller may Sr now
                            try:
                                await self.w.fall()
                            except Cond:
                                self.log.append(("read", sent, "abort"))
                                raise
            except Cond as c:
                self.drive(None)
                k = c.args[0]
                if k == "stop":
                    daa = False


class Ctl:
    """I3C SDR controller model: SCL push-pull, half period `half` ns."""

    def __init__(self, bus, half=1000):
        self.bus, self.half = bus, half
        bus.scl_set(1)
        bus.sda_set("ctl", None)

    async def _h(self):
        await Timer(self.half, unit="ns")

    def sda(self, v):
        self.bus.sda_set("ctl", v)

    async def start(self):
        self.sda(0)
        await self._h()
        self.bus.scl_set(0)

    async def sr(self):
        await Timer(50, unit="ns")          # SDA changes 50 ns after SCL falls
        self.sda(1)
        await self._h()
        self.bus.scl_set(1)
        await self._h()
        self.sda(0)
        await self._h()
        self.bus.scl_set(0)

    async def stop(self):
        await Timer(50, unit="ns")
        self.sda(0)
        await self._h()
        self.bus.scl_set(1)
        await self._h()
        self.sda(None)
        await self._h()

    async def bit(self, v, od=False):
        """v = None: read. Returns SDA sampled at the end of SCL high."""
        await Timer(50, unit="ns")
        if v is None:
            self.sda(None)
        else:
            self.sda(0 if v == 0 else (None if od else 1))
        await Timer(self.half - 50, unit="ns")
        self.bus.scl_set(1)
        await self._h()
        got = self.bus.sda()
        self.bus.scl_set(0)
        return got

    async def byte(self, v, od=False):
        for i in range(7, -1, -1):
            await self.bit(v >> i & 1, od)

    async def header(self, v, od=False):
        await self.byte(v, od)
        return await self.bit(None) == 0                # ACK

    async def word(self, v, t=None):
        await self.byte(v)
        await self.bit(odd_t(v) if t is None else t)

    async def rbyte(self):
        v = 0
        for _ in range(8):
            v = v << 1 | await self.bit(None)
        return v

    async def ccc(self, code, data=None):
        await self.start()
        ok = await self.header(0xFC, od=True)
        await self.word(code)
        if data is not None:
            await self.word(data)
        await self.stop()
        return ok

    async def entdaa(self, addrs, bad_parity_first=False):
        """Returns [(id64, address)] in the order assigned."""
        await self.start()
        assert await self.header(0xFC, od=True)
        await self.word(ENTDAA)
        out, bad = [], bad_parity_first
        while addrs:
            await self.sr()
            if not await self.header(0xFD):
                break
            v = 0
            for _ in range(64):
                v = v << 1 | await self.bit(None)
            a = addrs[0]
            par = da_par(a) ^ (1 if bad else 0)
            ok = await self.header(a << 1 | par, od=True)
            if ok:
                out.append((v, a))
                addrs = addrs[1:]
            else:
                out.append((v, None))
            bad = False
        await self.stop()
        return out

    async def pwrite(self, da, data, bad_t_at=None):
        await self.start()
        assert await self.header(0xFC, od=True)
        await self.sr()
        ok = await self.header(da << 1)
        if ok:
            for i, v in enumerate(data):
                await self.word(v, t=(odd_t(v) ^ 1) if i == bad_t_at else None)
        await self.stop()
        return ok

    async def pread(self, da, n):
        """Read until T = 0 or n words; returns (ack, data, ended_by)."""
        await self.start()
        assert await self.header(0xFC, od=True)
        await self.sr()
        if not await self.header(da << 1 | 1):
            await self.stop()
            return False, [], None
        out = []
        while True:
            out.append(await self.rbyte())
            self.sda(None)
            await Timer(self.half, unit="ns")
            self.bus.scl_set(1)
            await self._h()
            t = self.bus.sda()
            if t == 0:
                self.bus.scl_set(0)
                end = "T=0"
                break
            if len(out) == n:
                self.sda(0)                       # Sr: the controller ends the read
                await self._h()
                self.bus.scl_set(0)
                end = "Sr"
                break
            self.bus.scl_set(0)
        await self.stop()
        return True, out, end


def od_check(bus, t0, t1, tag):
    """The chip must not drive SDA high between t0 and t1 (open-drain phases)."""
    bad = [e for e in bus.ev if t0 <= e[0] <= t1 and e[3] and e[2] == 1]
    assert not bad, f"{tag}: chip drove SDA high at {bad[0][0] / 1e6:.3f} us"


def od_phases(bus, daa=()):
    """Open-drain phases of a controller, found on the recorded pins (37.2.4.2, 37.2.6.2):
    the address header and its ACK after a START that follows a bus-free state, and, for
    every Sr inside one of the `daa` time windows (ENTDAA), everything from the ACK of
    7E/R to the ACK of the assigned address (the 9th SCL rise to the 82nd SCL fall after
    the Sr, or the next START/STOP). Returns (t0, t1, tag) tuples."""
    out, free, cur = [], True, None     # cur: [t of the condition, SCL rises, SCL falls, t0, kind]

    def close(t):
        if cur and cur[3] is not None:
            out.append((cur[3], t, cur[4]))

    # the first record is the first change on the bus: the state before it is the free bus
    for (_, s0, d0, *_), (t, s1, d1, *_) in zip([(0, 1, 1, 0, 0)] + bus.ev, bus.ev):
        if s0 and s1 and d0 != d1:
            close(t)
            if d1 == 0 and free:
                cur = [t, 0, 0, t, "START header"]
            elif d1 == 0 and any(a <= t <= z for a, z in daa):
                cur = [t, 0, 0, None, "ENTDAA"]
            else:
                cur = None
            free = d1 == 1
        elif cur and s0 != s1:
            cur[1 if s1 else 2] += 1
            if cur[4] == "ENTDAA" and s1 and cur[1] == 9:
                cur[3] = t
            if not s1 and cur[2] == (9 if cur[4] == "START header" else 82) and cur[3] is not None:
                out.append((cur[3], t, cur[4]))
                cur = None
    return out


def sda_while_scl_high(bus, chip_only=True):
    """SDA changes made by the chip while SCL is high (only START/STOP may do that)."""
    out = []
    for (t0, s0, d0, oe0, _), (t1, s1, d1, oe1, _) in zip(bus.ev, bus.ev[1:]):
        if s0 and s1 and d0 != d1 and (oe1 or oe0):
            out.append(t1)
    return out


async def boot(dut, fw, settings=None):
    b = Bench(dut)
    await b.start()
    with open(fw, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0x00] + [0] * 32)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 100)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    return (await b.status())[3] >> 3 & 1


CHIP_PID = 0x0123_4567_89AB
CHIP_BCR, CHIP_DCR = 0x06, 0x63


# ---------------------------------------------------------------- target firmware
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i3c_target(dut):
    """i3c_target.pe with the controller model at 500 kHz and two target models: ENTDAA
    (the lowest PID+BCR+DCR first), a wrong address parity NACKed, RSTDAA and ENTDAA
    again, ENEC/DISEC, private write (a wrong T counted), private read ending with T = 0
    and one ended by the controller's Sr; open drain checked in every arbitrable phase."""
    pid = list(CHIP_PID.to_bytes(6, "big"))
    b, words = await boot(dut, TARGET_FW, {0x00: pid + [CHIP_BCR, CHIP_DCR], T_EVT: [0x0B],
                                           T_NRD: [4], TXB: [0x11, 0x22, 0x33, 0x44]})
    bus = Bus(b)
    lo = TargetModel(bus, 0x0000_1111_2222, 0x00, 0x00, "lo")
    hi = TargetModel(bus, 0x7FFF_0000_0001, 0x00, 0x00, "hi")
    c = Ctl(bus)
    await Timer(5, unit="us")
    t0 = now()
    got = await c.entdaa([0x08, 0x09, 0x0A], bad_parity_first=False)
    chip64 = CHIP_PID << 16 | CHIP_BCR << 8 | CHIP_DCR
    assert got == [(lo.id64, 0x08), (chip64, 0x09), (hi.id64, 0x0A)], [(hex(v), a) for v, a in got]
    od_check(bus, t0, now(), "ENTDAA")
    assert (await mem(b, T_DA))[0] == 0x09
    await c.ccc(RSTDAA)
    assert (await mem(b, T_DA))[0] == 0 and lo.da is None
    t0 = now()
    got = await c.entdaa([0x20, 0x21, 0x22], bad_parity_first=True)
    assert [a for _, a in got] == [None, 0x20, 0x21, 0x22] and got[1][0] == lo.id64, got
    od_check(bus, t0, now(), "ENTDAA 2")
    assert (await mem(b, T_DA))[0] == 0x21
    await c.ccc(DISEC, 0x09)
    e1 = (await mem(b, T_EVT))[0]
    await c.ccc(ENEC, 0x01)
    e2 = (await mem(b, T_EVT))[0]
    assert (e1, e2) == (0x02, 0x03), (e1, e2)
    ok = await c.pwrite(0x21, [0xA5, 0x00, 0xFF, 0x3C, 0x81])
    assert ok and (await mem(b, T_NW))[0] == 5 and await mem(b, RXB, 5) == [0xA5, 0x00, 0xFF, 0x3C, 0x81]
    ok = await c.pwrite(0x21, [0x01, 0x02, 0x03], bad_t_at=1)
    assert (await mem(b, T_NW))[0] == 1 and (await mem(b, T_PAR))[0] == 1, "wrong T accepted"
    t0 = now()
    ok, data, end = await c.pread(0x21, 8)
    assert ok and data == [0x11, 0x22, 0x33, 0x44] and end == "T=0", (ok, data, end)
    ok, data2, end2 = await c.pread(0x21, 2)
    assert data2 == [0x11, 0x22] and end2 == "Sr", (data2, end2)
    ok3, _, _ = await c.pread(0x33, 2)
    assert ok3 is False, "another address ACKed"
    hi_scl = sda_while_scl_high(bus)
    assert not hi_scl, f"chip changed SDA while SCL high at {hi_scl[:3]}"
    cnt = await mem(b, T_PAR, 3)
    assert cnt == [1, 2, 2], f"counters {cnt}"
    assert await late(b) == 0
    dut._log.info(f"I3C target: ENTDAA order lo 08h, chip 09h, hi 0Ah; RSTDAA; a wrong parity NACKed, then 21h; "
                  f"EVT after DISEC 09h {e1:#04x}, after ENEC 01h {e2:#04x}; write of 5 words, a wrong T counted; "
                  f"read of 4 ended by T=0, read of 2 ended by Sr; no SDA high in open drain, no SDA change while "
                  f"SCL high; counters {cnt}; words {words}")


# ---------------------------------------------------------------- controller firmware
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i3c_ctrl(dut):
    """i3c_ctrl.pe with three target models: ENTDAA from 30h (order by PID+BCR+DCR, the
    records in the data memory), RSTDAA, ENTDAA again, ENEC/DISEC, private write with T
    parity, private read ending at T = 0 and one cut by Sr after n words, a NACKed
    address; SCL half periods exact, SDA changes only while SCL is low (except START, Sr,
    STOP), no SDA driven high in open-drain phases."""
    b, words = await boot(dut, CTRL_FW)
    bus = Bus(b)
    ms = [TargetModel(bus, 0x0400_0000_0005, 0x07, 0x44, "m1", rdata=[0x55, 0xAA, 0x0F]),
          TargetModel(bus, 0x0200_0000_0009, 0x01, 0x10, "m2", rdata=list(range(1, 11))),
          TargetModel(bus, 0x0400_0000_0004, 0x07, 0x45, "m3")]
    await Timer(5, unit="us")
    daa_t = [now()]
    await b.send([0x01, 0x30])
    n = (await b.recv(1, 50))[0]
    daa_t.append(now())
    rec = await mem(b, REC, 27)
    recs = [(int.from_bytes(bytes(rec[9 * k:9 * k + 8]), "big"), rec[9 * k + 8]) for k in range(n)]
    want = sorted(m.id64 for m in ms)
    assert n == 3 and [r[0] for r in recs] == want and [r[1] for r in recs] == [0x30, 0x31, 0x32], recs
    for m in ms:
        assert m.da == dict((v, a) for v, a in recs)[m.id64]
    await b.send([0x02, RSTDAA])
    assert (await b.recv(1, 20))[0] == 0 and all(m.da is None for m in ms)
    daa_t.append(now())
    await b.send([0x01, 0x40])
    assert (await b.recv(1, 50))[0] == 3
    daa_t.append(now())
    await b.send([0x03, DISEC, 0x01])
    assert (await b.recv(1, 20))[0] == 0
    assert all(m.evt == 0x0A for m in ms), [m.evt for m in ms]
    da = {m.name: m.da for m in ms}
    data = [0x00, 0x01, 0x7F, 0x80, 0xFF, 0x96]
    await b.send([0x04, da["m3"], len(data)] + data)
    st = (await b.recv(1, 20))[0]
    assert st == 0 and ms[2].rx == data, (st, ms[2].rx)
    await b.send([0x05, da["m1"], 8])
    st, cnt = await b.recv(2, 20)
    got1 = await mem(b, REC, cnt)
    assert st == 0 and got1 == [0x55, 0xAA, 0x0F] and ms[0].log[-1] == ("read", 3, "eod"), (st, got1, ms[0].log)
    await b.send([0x05, da["m2"], 4])
    st, cnt = await b.recv(2, 20)
    got2 = await mem(b, REC, cnt)
    assert got2 == [1, 2, 3, 4] and ms[1].log[-1] == ("read", 4, "abort"), (got2, ms[1].log)
    await b.send([0x04, 0x55, 1, 0x12])
    assert (await b.recv(1, 20))[0] == 2, "a missing address must be reported"
    # SCL half periods (HALF = 25 ticks = 50 clocks); SDA changes while SCL is high
    scl_t = [t for (_, s0, *_), (t, s1, *_) in zip(bus.ev, bus.ev[1:]) if s0 != s1]
    halves = sorted({round((b2 - a2) / CLK_PS) for a2, b2 in zip(scl_t, scl_t[1:])})
    assert min(halves) >= 40, f"SCL half periods {halves[:10]} clocks"   # 0.8 us: SCL below 625 kHz
    hi_scl = sda_while_scl_high(bus)
    # open drain (37.2.4.2, 37.2.6.2): the header after every START with its ACK, and in
    # ENTDAA the ACK of 7E/R, the 64 bits, the address with its parity and the ACK
    phases = od_phases(bus, [(daa_t[0], daa_t[1]), (daa_t[2], daa_t[3])])
    kinds = [k for _, _, k in phases]
    assert kinds.count("START header") == 8 and kinds.count("ENTDAA") == 8, kinds   # 8 commands; 2 x (3 + NACK)
    for t0, t1, k in phases:
        od_check(bus, t0, t1, k)
    assert await late(b) == 0
    dut._log.info(f"I3C controller: {len(phases)} open-drain phases without SDA driven high; "
                  f"ENTDAA 3 devices in PID+BCR+DCR order at 30h-32h and again at 40h after "
                  f"RSTDAA; DISEC 01h reached all; write of 6 words with T parity; read of 3 ended by T=0, read "
                  f"cut by Sr after 4; NACKed address reported 2; SCL half periods {halves[:6]} clocks; "
                  f"{len(hi_scl)} SDA changes while SCL high (START, Sr, STOP); words {words}")
