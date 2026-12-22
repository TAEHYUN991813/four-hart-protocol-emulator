# SMBus 3.2 의 PEC(CRC-8), word 프로토콜, tTIMEOUT 으로 쓴 독립 target 모델과 controller 모델로 smbus_host.pe 와 smbus_target.pe 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/smbus.md), COCOTB_TEST_MODULES=test_smbus.

The models are written from the System Management Bus (SMBus) Specification Version 3.2
(SMI Forum, 2022), not from the firmware:
- 6.4 / 6.4.1.3: the PEC is a CRC-8 with C(x) = x^8 + x^2 + x + 1 over every byte of the
  message from the first START, addresses with their R/W bit included, in the order the
  bits are sent; the device that sends the last data byte appends it. 6.4.1: a target
  checks a PEC when there is one, processes the message only when it is right, and is
  encouraged to NACK a wrong one. 6.4.1.3: a target-transmitter answers extra clocks
  after the last byte with the PEC.
- 6.5.4 / 6.5.5, Figures 25 to 32: Write Byte/Word = S Addr Wr Cmd Data [DataHigh] [PEC]
  P; Read Byte/Word = S Addr Wr Cmd Sr Addr Rd Data [DataHigh] [PEC] P, the controller
  NACKs the last byte. Quick Command has no PEC.
- 6.5.7, Figures 35 to 38: Block Write = S Addr Wr Cmd Count=N Data1..DataN [PEC] P;
  Block Read = S Addr Wr Cmd Sr Addr Rd Count=N Data1..DataN [PEC] P, the count may be 0,
  at most 255 data bytes, the PEC is not counted; the controller ACKs the count and the
  data and NACKs the last byte (DataN, the PEC, or the count itself when N = 0 without
  PEC). 6.5.8: the Block Write-Block Read Process Call has the same read part.
- 4.2.2, Table 2 note 3: a device that sees one SCL low interval longer than tTIMEOUT,MIN
  = 25 ms may abort and release the bus, and must be ready for a START by
  tTIMEOUT,MAX = 35 ms. Table 2, 100 kHz class: tLOW >= 4.7 us, 4.0 <= tHIGH <= 50 us.
The bit-level bus (START, STOP, bytes, ACK) follows the I2C rules SMBus is built on.
Only the firmware's host interface (command bytes with the PEC bit, status bytes, data
memory addresses of settings, counters and registers) is taken from docs/smbus.md.
Results are printed as 'SMBUS ...' lines.
"""
import logging
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
HOST_FW = os.environ.get("SMBUS_HOST_FW", os.path.join(FW_DIR, "smbus_host.pe"))
TARGET_FW = os.environ.get("SMBUS_TARGET_FW", os.path.join(FW_DIR, "smbus_target.pe"))
OK, A_NACK, D_NACK, ARB, TOUT, BUSY, PEC_NACK, PEC_BAD, BLK_BIG = range(0xA0, 0xA9)
C_WR, C_PEC, C_TO, TREG = 8, 9, 10, 0xA0


def now_ns():
    return get_sim_time("ns")


# ---------------------------------------------------------------- spec model
def pec(data):
    """6.4.1.3: CRC-8, x^8 + x^2 + x + 1, bits in the order sent (MSB first), start 0."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


class Bus:
    """Open-drain lines: each model device pulls low or lets go (wired-AND); the chip's
    own pins take part through tb.v."""

    def __init__(self, b, scl, sda):
        self.b, self.scl, self.sda = b, scl, sda
        self.pulls = {scl: set(), sda: set()}

    def pull(self, who, pin, low):
        s = self.pulls[pin]
        (s.add if low else s.discard)(who)
        self.b.drive(pin, 0 if s else None)

    def level(self, pin):
        return self.b.level(pin)

    def line(self, pin):
        return self.b.line(pin)


class Timing:
    """SCL low and high intervals in ns between a START and a STOP (Table 2 checks): a
    high interval ended by a STOP is not a clock, and the first one after a START counts
    from the START (tHD;STA)."""

    def __init__(self, bus):
        self.bus, self.low, self.high, self.long_high = bus, [], [], []
        cocotb.start_soon(self._run())

    async def _run(self):
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        last, busy = now_ns(), False
        ps, pd = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
        while True:
            await First(Edge(scl), Edge(sda))
            s, d = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
            if s and ps and d != pd:
                busy = d == 0
                last = now_ns()  # after a START the first high is tHD;STA, from here
            elif s != ps:
                t = now_ns()
                if busy:
                    (self.low if s else self.high).append(t - last)
                    if not s and t - last > 50000:
                        self.long_high.append((last, t - last))
                last = t
            ps, pd = s, d


class Target:
    """SMBus device written from 6.4 and 6.5.4/6.5.5/6.5.7: registers by command code,
    words (Write/Read Word), for the commands in byte_cmds bytes (Write/Read Byte), and for
    the commands in block_cmds blocks (Block Write/Read: count, then the data). A write
    is taken at the STOP after its data bytes, or right away when the next byte is a
    right PEC; a wrong PEC is NACKed and the value dropped. A read gives the data bytes
    (a block: its count first), then the PEC (or bad_pec XOR it) for a further clock,
    then 0xFF.
    stretch_ns: in the ACK clock of the command byte, hold SCL low that long.
    4.2.2: an SCL low longer than 25 ms resets the model's interface."""

    def __init__(self, bus, addr, regs=None, byte_cmds=(), block_cmds=None, calls=(), name="tgt"):
        self.bus, self.addr, self.name = bus, addr, name
        self.regs = dict(regs or {})
        self.byte_cmds = set(byte_cmds)
        self.blocks = dict(block_cmds or {})  # command -> list of data bytes
        self.calls = set(calls)  # block commands answered as a Block Write-Block Read Process Call
        self.wire = []  # every read: the bytes the model put on SDA, ACK seen after each
        self.stretch_t0 = None
        self.bad_pec = 0
        self.nack_pec = False
        self.stretch_ns = 0
        self.log = []
        cocotb.start_soon(self._run())

    def _sda(self, low):
        self.bus.pull(self.name, self.bus.sda, low)

    def _scl(self, low):
        self.bus.pull(self.name, self.bus.scl, low)

    async def _run(self):
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        state, bits, v, msg, tx = "idle", 0, 0, [], None
        ps, pd = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
        t_fall = now_ns()
        while True:
            await First(Edge(scl), Edge(sda))
            s, d = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
            if s and not ps and now_ns() - t_fall > 25e6:  # tTIMEOUT,MIN: reset
                state = "idle"
                self._sda(False)
            if not s and ps:
                t_fall = now_ns()
            if s and ps and d != pd:  # START / STOP
                self._sda(False)
                if d == 0:
                    if state == "idle":
                        msg = []
                    state, bits, v = "addr", 0, 0
                else:
                    size = self._size(msg)
                    if state == "rx" and len(msg) == 2 + size and msg[0] == self.addr << 1:
                        val = self._value(msg)
                        self._store(msg)  # Write Word / Byte / Block without PEC
                        self.log.append(("write", msg[1], val, False))
                    state = "idle"
            elif s != ps and state != "idle":
                if s:  # rising: sample
                    if state in ("addr", "rx"):
                        if bits < 8:
                            v = v << 1 | d
                        bits += 1
                    elif state == "tx":
                        if bits == 8:
                            self.mack = d == 0
                            if self.sent:
                                self.wire[-1].append((self.cur, self.mack))
                        bits += 1
                else:  # falling: drive
                    await Timer(300, unit="ns")
                    if bits == 8 and state in ("addr", "rx"):
                        msg.append(v)
                        ack = True
                        if state == "addr":
                            if v >> 1 != self.addr:
                                state, ack = "idle", False
                            elif v & 1:
                                state, tx = "tx", self._tx_bytes(msg)
                                self.wire.append([])
                                self.sent = False
                            else:
                                state = "rx"
                        else:
                            n, size = len(msg), self._size(msg)  # addr, cmd, data, pec
                            if n == 3 + size:
                                good = pec(msg) == 0 and not self.nack_pec
                                ack = good
                                if good:
                                    self._store(msg)
                                self.log.append(("write", msg[1], self._value(msg), True, good))
                                state = "rx" if good else "skip"
                            elif n > 3 + size:
                                ack, state = False, "skip"
                        self._sda(ack)
                        if ack and state == "tx":
                            self.mack = True
                        if ack and state == "rx" and len(msg) == 2 and self.stretch_ns:
                            self.stretch_t0 = now_ns() - 300
                            self._scl(True)
                            await Timer(self.stretch_ns, unit="ns")
                            self._scl(False)
                    elif bits == 9 and state == "rx":
                        self._sda(False)
                        bits, v = 0, 0
                    elif bits == 9 and state == "tx":
                        if self.mack:
                            self.cur = next(tx)
                            self.sent = True
                            self._sda(not self.cur & 0x80)
                            bits = 0
                        else:
                            self._sda(False)
                            state = "skip"
                    elif state == "tx" and bits < 8:
                        self._sda(not (self.cur >> (7 - bits)) & 1)
                    elif state == "tx" and bits == 8:
                        self._sda(False)
                    if state == "skip":
                        self._sda(False)
                    s, d = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
            ps, pd = s, d

    def _size(self, msg):
        if len(msg) >= 2 and msg[1] in self.blocks:
            return 1 + msg[2] if len(msg) >= 3 else 999  # count byte, then N data bytes
        return 1 if len(msg) >= 2 and msg[1] in self.byte_cmds else 2

    def _value(self, msg):
        if msg[1] in self.blocks:
            return tuple(msg[3:3 + msg[2]])
        return msg[2] if self._size(msg) == 1 else msg[2] | msg[3] << 8

    def _store(self, msg):
        if msg[1] in self.blocks:
            self.blocks[msg[1]] = list(self._value(msg))
        else:
            self.regs[msg[1]] = self._value(msg)

    def _tx_bytes(self, msg):
        cmd = msg[1] if len(msg) >= 3 else 0
        w = self.regs.get(cmd, 0)
        if cmd in self.calls:  # 6.5.8: the reply depends on the block just written
            data = list(reversed(msg[3:3 + msg[2]]))
            out = [len(data)] + data
        elif cmd in self.blocks:
            out = [len(self.blocks[cmd])] + list(self.blocks[cmd])
        else:
            out = [w & 0xFF] if cmd in self.byte_cmds else [w & 0xFF, w >> 8]
        for v in out:
            yield v
        yield pec(list(msg) + out) ^ self.bad_pec
        while True:
            yield 0xFF


class Controller:
    """SMBus controller (100 kHz class, Table 2): tLOW 5 us, tHIGH 5 us, SDA changed 300
    ns after the SCL fall, sampled at the rise; follows SCL held low by a target."""

    def __init__(self, bus, low_ns=5000, high_ns=5000, name="ctl"):
        self.bus, self.low, self.high, self.name = bus, low_ns, high_ns, name

    def _sda(self, low):
        self.bus.pull(self.name, self.bus.sda, low)

    def _scl(self, low):
        self.bus.pull(self.name, self.bus.scl, low)

    async def _scl_high(self):
        while not self.bus.level(self.bus.scl):
            await RisingEdge(self.bus.line(self.bus.scl))

    async def start(self):
        logging.getLogger("cocotb.tb").info(f"SMBUS controller START at {now_ns():.0f} ns")
        self._sda(True)
        await Timer(self.high, unit="ns")
        self._scl(True)

    async def clock(self, bit, hold_low_ns=0):
        await Timer(300, unit="ns")
        self._sda(not bit)
        await Timer(self.low - 300 + hold_low_ns, unit="ns")
        self._scl(False)
        await self._scl_high()
        got = self.bus.level(self.bus.sda)
        await Timer(self.high, unit="ns")
        self._scl(True)
        return got

    async def write_byte(self, v):
        for i in range(7, -1, -1):
            await self.clock((v >> i) & 1)
        return (await self.clock(1)) == 0

    async def read_byte(self, ack):
        v = 0
        for _ in range(8):
            v = v << 1 | await self.clock(1)
        await self.clock(0 if ack else 1)
        return v

    async def restart(self):
        await Timer(300, unit="ns")
        self._sda(False)
        await Timer(self.low - 300, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.high, unit="ns")
        self._sda(True)
        await Timer(self.high, unit="ns")
        self._scl(True)

    async def stop(self):
        await Timer(300, unit="ns")
        self._sda(True)
        await Timer(self.low - 300, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.high, unit="ns")
        self._sda(False)
        await Timer(self.low, unit="ns")

    async def write_word(self, addr, cmd, word, with_pec=False, pec_xor=0, extra=()):
        msg = [addr << 1, cmd, word & 0xFF, word >> 8] + list(extra)
        if with_pec:
            msg.append(pec(msg) ^ pec_xor)
        await self.start()
        acks = []
        for v in msg:
            a = await self.write_byte(v)
            acks.append(a)
            if not a:
                break
        await self.stop()
        return acks

    async def write_bytecmd(self, addr, cmd, v, with_pec=False):
        """Write Byte (Figures 25, 27)."""
        msg = [addr << 1, cmd, v]
        if with_pec:
            msg.append(pec(msg))
        await self.start()
        acks = []
        for x in msg:
            acks.append(await self.write_byte(x))
            if not acks[-1]:
                break
        await self.stop()
        return acks

    async def read_bytecmd(self, addr, cmd, with_pec=False, extra=0):
        """Read Byte (Figures 29, 30); extra: more bytes clocked (ACKed) before the last."""
        await self.start()
        acks = [await self.write_byte(addr << 1), await self.write_byte(cmd)]
        await self.restart()
        acks.append(await self.write_byte(addr << 1 | 1))
        n = 1 + (1 if with_pec else 0) + extra
        got = [await self.read_byte(i < n - 1) for i in range(n)]
        await self.stop()
        ok = pec([addr << 1, cmd, addr << 1 | 1] + got[:2]) == 0 if with_pec else None
        return acks, got, ok

    async def read_word(self, addr, cmd, with_pec=False):
        await self.start()
        acks = [await self.write_byte(addr << 1), await self.write_byte(cmd)]
        await self.restart()
        acks.append(await self.write_byte(addr << 1 | 1))
        n = 3 if with_pec else 2
        got = [await self.read_byte(i < n - 1) for i in range(n)]
        await self.stop()
        ok = pec([addr << 1, cmd, addr << 1 | 1] + got) == 0 if with_pec else None
        return acks, got, ok


# ---------------------------------------------------------------- bench
async def boot(dut, fw, settings=None):
    b = Bench(dut)
    await b.start()
    with open(fw, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 40)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late0(b):
    return (await b.status())[3] >> 3 & 1


async def host_txn(b, addr, wdata=(), rlen=0, with_pec=False, timeout_ms=40):
    b.dut._log.info(f"SMBUS txn at {now_ns():.0f} ns: addr 0x{addr:02x} write {list(wdata)} read {rlen} pec {with_pec}")
    await b.send([0x81 if with_pec else 0x01, addr, len(wdata), rlen] + list(wdata))
    r = await b.recv(rlen + 1, timeout_ms)
    return r[:-1], r[-1]


async def host_block(b, addr, wdata=(), limit=255, with_pec=False, timeout_ms=60):
    """Block Read (command bit 6): reply K, K bytes, STATUS."""
    b.dut._log.info(f"SMBUS block read at {now_ns():.0f} ns: addr 0x{addr:02x} write {list(wdata)} limit {limit} pec {with_pec}")
    await b.send([(0xC1 if with_pec else 0x41), addr, len(wdata), limit] + list(wdata))
    got = await b.recv(1, timeout_ms)  # recv may return more than asked for
    k = got[0]
    r = got[1:]
    if len(r) < k + 1:
        r += await b.recv(k + 1 - len(r), timeout_ms)
    assert len(r) == k + 1, f"reply longer than K + 1: {got} {r}"
    return r[:-1], r[-1]


CLK_NS = 20


def table2_check(tm, tag):
    lows, highs = tm.low, tm.high
    assert min(lows) >= 4700, f"{tag}: tLOW {min(lows)} ns under 4.7 us"
    assert min(highs) >= 4000 and max(highs) <= 50000, f"{tag}: tHIGH {min(highs)}..{max(highs)} ns {tm.long_high}"
    # the same in clocks of 20 ns: every interval is a whole number of clocks
    for v in lows + highs:
        assert abs(v / CLK_NS - round(v / CLK_NS)) < 1e-6, f"{tag}: interval {v} ns not on the clock grid"
    return min(lows), min(highs), max(highs)


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_smbus_model(dut):
    """The PEC model against the catalogue check value of CRC-8/SMBUS."""
    assert pec(b"123456789") == 0xF4
    for msg in ([0x84, 0x10, 0x34, 0x12], [0x16, 0x09, 0x17]):
        assert pec(msg + [pec(msg)]) == 0
    dut._log.info("SMBUS model: CRC-8 check value 0xF4, a message with its PEC gives 0")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_smbus_host_pec(dut):
    """smbus_host.pe (hart 0, P0/P1) against the target model at 0x42: Write Word and
    Read Word with and without PEC, Read Byte with PEC, a wrong PEC from the target, a
    target that NACKs the PEC, the quick command with the PEC bit, Table 2 timing."""
    b, words = await boot(dut, HOST_FW)
    bus = Bus(b, 0, 1)
    tm = Timing(bus)
    t = Target(bus, 0x42, {0x10: 0x1234, 0x11: 0xBEEF, 0x12: 0x5A}, byte_cmds={0x12, 0x13})
    r, st = await host_txn(b, 0x42, [0x20, 0x34, 0x12], with_pec=True)
    assert st == OK and t.log[-1] == ("write", 0x20, 0x1234, True, True), (st, t.log)
    r, st = await host_txn(b, 0x42, [0x21, 0x78, 0x56])
    assert st == OK and t.regs[0x21] == 0x5678 and t.log[-1][3] is False, (st, t.log)
    r, st = await host_txn(b, 0x42, [0x10], rlen=2, with_pec=True)
    assert (r, st) == ([0x34, 0x12], OK), (r, st)
    r, st = await host_txn(b, 0x42, [0x11], rlen=2)
    assert (r, st) == ([0xEF, 0xBE], OK), (r, st)
    r, st = await host_txn(b, 0x42, [0x12], rlen=1, with_pec=True)  # Read Byte
    assert (r, st) == ([0x5A], OK), (r, st)
    r, st = await host_txn(b, 0x42, [0x13, 0xC3], with_pec=True)  # Write Byte
    assert st == OK and t.regs[0x13] == 0xC3 and t.log[-1] == ("write", 0x13, 0xC3, True, True), (st, t.log)
    t.bad_pec = 0x01
    r, st = await host_txn(b, 0x42, [0x10], rlen=2, with_pec=True)
    assert (r, st) == ([0x34, 0x12], PEC_BAD), (r, st)
    t.bad_pec = 0
    t.nack_pec = True
    r, st = await host_txn(b, 0x42, [0x22, 1, 2], with_pec=True)
    assert st == PEC_NACK and 0x22 not in t.regs, (st, t.regs)
    t.nack_pec = False
    r, st = await host_txn(b, 0x42, [], with_pec=True)  # quick command
    assert st == OK
    r, st = await host_txn(b, 0x43, [0x20, 1, 2], with_pec=True)
    assert st == A_NACK
    lo, hmin, hmax = table2_check(tm, "host")
    assert await late0(b) == 0
    dut._log.info(f"SMBUS host PEC: write word with and without PEC, read word with PEC checked, a wrong "
                  f"PEC reported 0x{PEC_BAD:02x}, a NACKed PEC 0x{PEC_NACK:02x}, quick command without PEC; "
                  f"tLOW >= {lo} ns, tHIGH {hmin}..{hmax} ns; words {words}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_smbus_host_timeout(dut):
    """The target model holds SCL low after the command byte: 20 ms is waited out, 40 ms
    ends the transfer with the timeout status between 25 and 35 ms."""
    b, _ = await boot(dut, HOST_FW)
    bus = Bus(b, 0, 1)
    t = Target(bus, 0x42)
    t.stretch_ns = 20_000_000
    r, st = await host_txn(b, 0x42, [0x30, 0xAA, 0x55], with_pec=True, timeout_ms=60)
    assert st == OK and t.regs.get(0x30) == 0x55AA, (st, t.regs)
    t.stretch_ns = 40_000_000
    t.stretch_t0 = None
    await b.send([0x81, 0x42, 3, 0, 0x31, 1, 2])
    # the SCL fall that starts the long low interval: the 8th of the command byte
    while t.stretch_t0 is None:
        await Timer(1, unit="us")
    t0 = t.stretch_t0
    while (await b.status())[3] & 7 == 0:
        await Timer(5, unit="us")
    dt = (now_ns() - t0) / 1e6
    st = (await b.recv(1))[0]
    assert st == TOUT and 25 <= dt <= 35, f"status 0x{st:02x} after {dt:.3f} ms"
    await Timer(25, unit="ms")
    t.stretch_ns = 0
    r, st = await host_txn(b, 0x42, [0x32, 3, 4], with_pec=True)
    assert st == OK and t.regs.get(0x32) == 0x0403, (st, t.regs)
    dut._log.info(f"SMBUS host timeout: 20 ms of SCL low waited out; 40 ms: status 0x{TOUT:02x} "
                  f"{dt:.3f} ms after SCL fell; next transfer status 0x{st:02x}")


async def target_bench(dut, settings=None):
    regs = [0x0100 * k + k for k in range(16)]
    s = {0xA0: [x for v in regs for x in (v & 0xFF, v >> 8)]}
    s.update(settings or {})
    b, words = await boot(dut, TARGET_FW, s)
    bus = Bus(b, 6, 7)
    return b, words, bus, Controller(bus), regs


async def tregs(b):
    raw = await mem(b, TREG, 32)
    return [raw[2 * k] | raw[2 * k + 1] << 8 for k in range(16)]


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_smbus_target_pec(dut):
    """smbus_target.pe (hart 0, P6/P7, address 0x42) with the controller model: Write
    Word with a right PEC, a wrong PEC, without PEC; Read Word with and without PEC; a
    command over 15, a Write Byte, another address."""
    b, words, bus, c, regs = await target_bench(dut)
    tm = Timing(bus)
    A = 0x42
    acks = await c.write_word(A, 3, 0xA55A, with_pec=True)
    assert acks == [True] * 5, acks
    regs[3] = 0xA55A
    acks = await c.write_word(A, 4, 0x1111, with_pec=True, pec_xor=0x80)
    assert acks == [True, True, True, True, False], f"wrong PEC: {acks}"
    acks = await c.write_word(A, 5, 0xC0DE)
    assert acks == [True] * 4
    regs[5] = 0xC0DE
    assert await tregs(b) == regs
    acks, got, ok = await c.read_word(A, 3, with_pec=True)
    assert acks == [True] * 3 and got[:2] == [0x5A, 0xA5] and ok, (acks, got, ok)
    acks, got, ok = await c.read_word(A, 5)
    assert got == [0xDE, 0xC0]
    acks, got, ok = await c.read_word(A, 15, with_pec=True)
    assert got[:2] == [15, 15] and ok
    acks = await c.write_word(A, 32, 0x2222)
    assert acks == [True, False], f"command 32: {acks}"
    # Write Byte (one data byte): not a word, nothing written
    await c.start()
    acks = [await c.write_byte(A << 1), await c.write_byte(6), await c.write_byte(0x77)]
    await c.stop()
    acks += await c.write_word(0x43, 7, 0x3333, with_pec=True)
    assert acks == [True, True, True, False], acks
    assert await tregs(b) == regs, "a refused write changed a register"
    cnt = await mem(b, C_WR, 3)
    assert cnt == [2, 1, 0], f"counters (written, wrong PEC, timeouts) {cnt}"
    lo, hmin, hmax = table2_check(tm, "target")
    assert await late0(b) == 0
    dut._log.info(f"SMBUS target PEC: right PEC written, wrong PEC NACKed and dropped, no PEC written at "
                  f"the STOP, read word PEC right, command 32 and another address NACKed, counters {cnt}, "
                  f"words {words}")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_smbus_target_timeout(dut):
    """The controller model holds SCL low while the target holds SDA low (the ACK of the
    command byte): 20 ms: the target keeps SDA; 40 ms: it lets go between 25 and 35 ms,
    and takes a START 35 ms after SCL fell."""
    b, _, bus, c, regs = await target_bench(dut)
    A = 0x42
    sda = bus.line(7)
    for hold_ms in (20, 40):
        await c.start()
        await c.write_byte(A << 1)
        # command byte, then hold SCL low in its ACK clock
        for i in range(7, -1, -1):
            await c.clock((9 >> i) & 1)
        t0 = now_ns()  # the 8th SCL fall: the low interval starts here
        await Timer(300, unit="ns")
        c._sda(False)
        await Timer(1, unit="us")
        assert bus.level(7) == 0, "target not ACKing"
        res = await First(FallingEdge(sda), RisingEdge(sda), Timer(hold_ms, unit="ms"))
        rel_ms = (now_ns() - t0) / 1e6
        if hold_ms == 20:
            assert bus.level(7) == 0 and rel_ms >= 19.99, f"released SDA at {rel_ms} ms"
            c._scl(False)
            await c._scl_high()
            await Timer(c.high, unit="ns")
            c._scl(True)
            for v in (0x11, 0x22):
                assert await c.write_byte(v)
            await c.stop()
            regs[9] = 0x2211
            assert (await tregs(b))[9] == 0x2211
        else:
            assert bus.level(7) == 1 and 25 <= rel_ms <= 35, f"SDA released after {rel_ms:.3f} ms"
            await Timer(round((35 - rel_ms) * 1e6), unit="ns")
            c._scl(False)  # SCL and SDA high: the bus is free 35 ms after SCL fell
            await Timer(10, unit="us")
            acks = await c.write_word(A, 10, 0x4321, with_pec=True)
            assert acks == [True] * 5, acks
            regs[10] = 0x4321
    assert await tregs(b) == regs
    cnt = await mem(b, C_WR, 3)
    assert cnt[2] == 1, f"timeouts {cnt}"
    dut._log.info(f"SMBUS target timeout: 20 ms kept, 40 ms: SDA released {rel_ms:.3f} ms after SCL fell, "
                  f"a write at 35 ms taken; counters {cnt}")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_smbus_host_block(dut):
    """smbus_host.pe Block Read (6.5.7, Figures 37 and 38) against the target model:
    10 bytes with and without PEC, count 0 with and without PEC, a count over the host's
    limit, a wrong PEC, a Block Write with PEC (Figure 36, an ordinary write), the Block
    Write-Block Read Process Call (6.5.8), and 255 bytes, the most 6.5.7 allows. The
    model records every byte it put on SDA and whether the chip ACKed it."""
    b, words = await boot(dut, HOST_FW)
    bus = Bus(b, 0, 1)
    tm = Timing(bus)
    ten = [0x11 * k & 0xFF for k in range(1, 11)]
    big = [(k * 7 + 3) & 0xFF for k in range(255)]
    t = Target(bus, 0x42, block_cmds={0x30: ten, 0x31: [], 0x32: list(range(40)), 0x33: big,
                                      0x34: [], 0x35: []}, calls={0x35})

    def acks_of(read):
        return [a for _, a in read]

    r, st = await host_block(b, 0x42, [0x30])
    assert (r, st) == (ten, OK), (r, st)
    assert t.wire[-1] == [(10, True)] + [(v, True) for v in ten[:-1]] + [(ten[-1], False)], t.wire[-1]
    r, st = await host_block(b, 0x42, [0x30], with_pec=True)
    assert (r, st) == (ten, OK), (r, st)
    w = t.wire[-1]
    assert acks_of(w) == [True] * 11 + [False], f"with PEC: data ACKed, PEC NACKed: {w}"
    assert w[-1][0] == pec([0x84, 0x30, 0x85, 10] + ten)
    r, st = await host_block(b, 0x42, [0x31])
    assert (r, st) == ([], OK) and t.wire[-1] == [(0, False)], (r, st, t.wire[-1])
    r, st = await host_block(b, 0x42, [0x31], with_pec=True)
    assert (r, st) == ([], OK) and acks_of(t.wire[-1]) == [True, False], (r, st, t.wire[-1])
    r, st = await host_block(b, 0x42, [0x32], limit=16, with_pec=True)
    assert (r, st) == ([], BLK_BIG) and t.wire[-1] == [(40, False)], (r, st, t.wire[-1])
    r, st = await host_block(b, 0x42, [0x32], limit=40)
    assert (r, st) == (list(range(40)), OK), (r, st)
    t.bad_pec = 0x10
    r, st = await host_block(b, 0x42, [0x30], with_pec=True)
    assert (r, st) == (ten, PEC_BAD), (r, st)
    t.bad_pec = 0
    r, st = await host_txn(b, 0x42, [0x34, 3, 0xA1, 0xB2, 0xC3], with_pec=True)  # Block Write
    assert st == OK and t.log[-1] == ("write", 0x34, (0xA1, 0xB2, 0xC3), True, True), (st, t.log[-1])
    r, st = await host_block(b, 0x42, [0x35, 4, 1, 2, 3, 4], with_pec=True)  # process call
    assert (r, st) == ([4, 3, 2, 1], OK), (r, st)
    r, st = await host_block(b, 0x43, [0x30])
    assert (r, st) == ([], A_NACK), (r, st)
    r, st = await host_block(b, 0x42, [0x33], with_pec=True, timeout_ms=120)
    assert (r, st) == (big, OK), (st, len(r))
    assert acks_of(t.wire[-1]) == [True] * 256 + [False]
    lo, hmin, hmax = table2_check(tm, "host block")
    assert await late0(b) == 0
    dut._log.info(f"SMBUS host block: 10 bytes with and without PEC, count 0 (NACKed without PEC), "
                  f"40 > limit 16: status 0x{BLK_BIG:02x}, wrong PEC 0x{PEC_BAD:02x}, block write, process "
                  f"call, 255 bytes with PEC; tLOW >= {lo // CLK_NS} clocks, tHIGH {hmin // CLK_NS}.."
                  f"{hmax // CLK_NS} clocks; words {words}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_smbus_host_settings(dut):
    """Every setting written by the host (T_LOW, T_HIGH, T_TO = 65535, T_REP = 10) instead
    of the defaults: the PEC must still be the CRC-8 of 6.4."""
    s = {0: [0, 120, 0, 122, 0xFF, 0xFF, 10]}
    b, words = await boot(dut, HOST_FW, s)
    bus = Bus(b, 0, 1)
    t = Target(bus, 0x42, {0x10: 0x1234})
    r, st = await host_txn(b, 0x42, [0x20, 0x34, 0x12], with_pec=True)
    assert st == OK and t.log[-1] == ("write", 0x20, 0x1234, True, True), (st, t.log)
    r, st = await host_txn(b, 0x42, [0x10], rlen=2, with_pec=True)
    assert (r, st) == ([0x34, 0x12], OK), (r, st)
    dut._log.info("SMBUS host settings: T_TO and T_REP from the host, PEC sent and checked right")


class AckLatency:
    """Time from the last SCL fall on the bus to each time the chip starts pulling `pin`
    low while SCL is low, in clocks."""

    def __init__(self, b, bus, pin):
        self.b, self.bus, self.pin, self.lat = b, bus, pin, []
        self.t_fall = now_ns()
        cocotb.start_soon(self._falls())
        cocotb.start_soon(self._run())

    async def _falls(self):
        scl = self.bus.line(self.bus.scl)
        while True:
            await FallingEdge(scl)
            self.t_fall = now_ns()

    async def _run(self):
        dut, prev = self.b.dut, 0
        while True:
            await Edge(dut.uio_oe)
            oe = int(dut.uio_oe.value) >> self.pin & 1
            if oe and not prev and not self.bus.level(self.bus.scl):
                self.lat.append((now_ns() - self.t_fall) / CLK_NS)
            prev = oe


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_smbus_target_bytes(dut):
    """smbus_target.pe byte registers (commands 0x10 to 0x1F) next to the word registers:
    Write Byte and Read Byte with and without PEC, a Read Word sent to a byte command
    (the second byte is the PEC), a Write Word sent to a byte command with PEC (its high
    byte is taken as the PEC and NACKed), command 0x20 NACKed; the ACK of each byte comes
    within the controller's low phase (in clocks)."""
    bregs = [0x30 + k for k in range(16)]
    b, words, bus, c, regs = await target_bench(dut, {0xC0: bregs})
    tm = Timing(bus)
    lat = AckLatency(b, bus, 7)
    A = 0x42
    acks = await c.write_bytecmd(A, 0x12, 0x9C, with_pec=True)
    assert acks == [True] * 4, acks
    bregs[2] = 0x9C
    acks = await c.write_bytecmd(A, 0x1F, 0x5E)
    assert acks == [True] * 3, acks
    bregs[15] = 0x5E
    acks = await c.write_bytecmd(A, 0x13, 0x77, with_pec=True)
    acks += await c.write_word(A, 0x13, 0x0101)  # no PEC, but word length: the 2nd byte is the "PEC"
    assert acks[:4] == [True] * 4 and acks[4:] == [True, True, True, False], acks
    bregs[3] = 0x77
    acks, got, ok = await c.read_bytecmd(A, 0x12, with_pec=True)
    assert acks == [True] * 3 and got[0] == 0x9C and ok, (acks, got, ok)
    acks, got, ok = await c.read_bytecmd(A, 0x1F)
    assert got == [0x5E], got
    acks, got, ok = await c.read_word(A, 0x14)  # Read Word on a byte command
    assert got == [bregs[4], pec([A << 1, 0x14, A << 1 | 1, bregs[4]])], f"byte, then its PEC: {got}"
    acks, got, ok = await c.read_bytecmd(A, 0x15, with_pec=True, extra=1)  # PEC ACKed: then 0xFF
    assert got[0] == bregs[5] and ok and got[2] == 0xFF, got
    acks, got, ok = await c.read_word(A, 7, with_pec=True)  # the word registers still work
    assert acks == [True] * 3 and got[:2] == [7, 7] and ok, (acks, got, ok)
    acks = await c.write_word(A, 0x20, 0x4444)
    assert acks == [True, False], f"command 0x20: {acks}"
    raw = await mem(b, 0xC0, 16)
    assert raw == bregs, f"byte registers {raw} != {bregs}"
    assert await tregs(b) == regs, "a byte access changed a word register"
    cnt = await mem(b, C_WR, 3)
    assert cnt == [3, 1, 0], f"counters (written, wrong PEC, timeouts) {cnt}"
    lo, hmin, hmax = table2_check(tm, "target bytes")
    worst = max(lat.lat)
    assert worst < (4700 - 250) / CLK_NS, f"SDA pulled {worst} clocks after the SCL fall"
    assert await late0(b) == 0
    dut._log.info(f"SMBUS target bytes: write/read byte with and without PEC, read word on a byte "
                  f"command gives byte + PEC, word with PEC on a byte command NACKed, 0x20 NACKed, "
                  f"counters {cnt}; SDA pulled low {min(lat.lat):.1f} to {worst:.1f} clocks after the SCL "
                  f"fall ({len(lat.lat)} times); words {words}")

