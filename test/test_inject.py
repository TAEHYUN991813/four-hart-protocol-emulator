# 표 기반 오류 주입 펌웨어(UART, I2C, SPI)를 규격으로 쓴 상대 모델(16550 수신기, SMBus PEC 타깃과 tSP 필터, SPI 장치)로 자리·폭·반응을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/inject_uart.pe, inject_i2c.pe and inject_spi.pe (docs/inject.md).
Run from a private build directory: COCOTB_TEST_MODULES=test_inject. INJ_UART_FW,
INJ_I2C_FW and INJ_SPI_FW select other firmware files (planted-bug controls).

The counterparts are written from the protocol descriptions, not from the firmware:
- UART: a 16450/16550-class receiver as the Intersil 82C50A data sheet describes it
  (start bit found on the falling edge and checked in its middle, every bit sampled once
  in its middle, 8 data bits LSB first, even parity, framing error when the stop bit is
  low; after a framing error this model waits for the line to go high) behind a packet check (CRC-8 x^8+x^2+x+1, start
  0, the CRC-8/SMBUS check value 0xF4 is asserted below). It answers ACK 0x06 or NAK
  0x15 as one 8N1 byte two bit times after the last stop bit.
- I2C: a target after NXP UM10204 Rev. 7.0 (3.1.3 data valid while SCL is high, 3.1.4
  START and STOP, 3.1.5 byte and ACK clock, 3.1.6 ACK and NACK, 3.1.10 address and R/W)
  whose SCL and SDA inputs pass a spike filter that suppresses pulses up to tSP = 50 ns
  (UM10204 Table 10, Fast-mode tSP 0 to 50 ns; Table 11 tLOW 1.3 us), and which checks the SMBus PEC (SMBus 3.2 6.4: CRC-8
  over every byte from the START; a target may NACK a wrong PEC; this one does).
- SPI: a mode 0 device (MOSI taken at the SCK rise, MISO changed after the fall, frame =
  CS low) with a frame check (bit count a multiple of 8, LEN + 1 bytes, CRC-8 of the
  payload) whose status byte comes back as the second MISO byte of a 0x05 frame.
Only the data memory layout, the table format and the meaning of the error types come
from docs/inject.md. Times are measured at the pins in clocks of 20 ns. Results are
printed as 'INJ ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import Bus, Monitor  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
UART_FW = os.environ.get("INJ_UART_FW", os.path.join(FW_DIR, "inject_uart.pe"))
I2C_FW = os.environ.get("INJ_I2C_FW", os.path.join(FW_DIR, "inject_i2c.pe"))
SPI_FW = os.environ.get("INJ_SPI_FW", os.path.join(FW_DIR, "inject_spi.pe"))

FLIP, PAR, NACK, STOP, RSTART, LONG, SHORT, GLITCH = 1, 2, 3, 4, 5, 6, 7, 8
TAB = 0x10


def crc8(data):
    c = 0
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


assert crc8(b"123456789") == 0xF4  # CRC-8/SMBUS check value


def parity_even(v):
    return bin(v).count("1") & 1


def table(entries):
    """Data memory image of the table: (POS, type, bit, VAL, CNT) -> 0x10.."""
    img = {}
    for i in range(4):
        pos, typ, bit, val, cnt = entries[i] if i < len(entries) else (0, 0, 0, 0, 0)
        for j, v in enumerate((pos, typ | (bit << 4), val, cnt)):
            img[TAB + 4 * i + j] = v
    return img


async def run(b, fw, data, timeout_ms):
    with open(fw, encoding="utf8") as f:
        text = f.read()
    words, _ = await load(b, text, 1, data=data)
    await b.send([1])
    res = (await b.recv(1, timeout_ms=timeout_ms))[0]
    return len(words), res


async def counts(b):
    t = await mem(b, TAB, 16)
    return [t[4 * i + 3] for i in range(4)]


# =================================================================== UART
U_BIT = 50                      # ticks per bit (2 us)
U_T = U_BIT * 40                # ns
U_PAY = [0x55, 0xAA, 0x0F, 0xC3]


class UartPeer:
    """16550-style receiver on P0 (one sample in the middle of each bit, 10 ns past it so
    it never meets an edge the chip makes on the 20 ns grid) and the ACK/NAK sender on
    P1. Each attempt is LEN + 1 characters; `log` has one dict per attempt."""

    def __init__(self, b, n):
        self.b, self.n, self.log = b, n, []
        b.drive(1, 1)
        cocotb.start_soon(self._run())

    async def _char(self):
        b, line = self.b, self.b.line(0)
        while True:
            if b.level(0) == 0:
                await RisingEdge(line)
            await FallingEdge(line)
            t0 = get_sim_time("ns")

            async def at(i):
                await Timer(t0 + (i + 0.5) * U_T + 10 - get_sim_time("ns"), unit="ns")
                return b.level(0)

            if await at(0):
                continue                     # no start bit in the middle: noise
            bits = [await at(i) for i in range(1, 9)]
            par, stop = await at(9), await at(10)
            v = sum(x << i for i, x in enumerate(bits))
            return v, par != parity_even(v), stop == 0

    async def _run(self):
        b = self.b
        while True:
            got, errs = [], []
            for j in range(self.n + 1):
                v, perr, ferr = await self._char()
                got.append(v)
                if perr:
                    errs.append(("parity", j))
                if ferr:
                    errs.append(("frame", j))
            if crc8(got[:self.n]) != got[self.n]:
                errs.append(("crc",))
            ans = 0x15 if errs else 0x06
            self.log.append(dict(bytes=got, errors=errs, answer=ans))
            await Timer(2 * U_T - 0.5 * U_T, unit="ns")   # two bit times after the stop bit
            b.drive(1, 0)
            await Timer(U_T, unit="ns")
            for i in range(8):
                b.drive(1, (ans >> i) & 1)
                await Timer(U_T, unit="ns")
            b.drive(1, 1)
            await Timer(U_T, unit="ns")


def u_settings(entries, maxtry=8):
    d = {0: U_BIT, 1: len(U_PAY), 2: maxtry}
    d.update({8 + i: v for i, v in enumerate(U_PAY)})
    d.update(table(entries))
    return d


def u_expected_char(value, ent):
    """Line segments (level, clocks) of one 8E1 character as the table entry `ent`
    (type, bit, VAL) or None describes it (docs/inject.md, UART types)."""
    par, stop, wire = parity_even(value), 1, value
    typ, bit, val = ent if ent else (0, 0, 0)
    if typ == FLIP:
        wire = value ^ val
    if typ == PAR:
        par ^= 1
    if typ == STOP:
        stop = 0
    lv = [0] + [(wire >> i) & 1 for i in range(8)] + [par, stop]
    seg = []
    for i, x in enumerate(lv):
        d = 2 * U_BIT
        if ent and i == bit and typ == LONG:
            d += 2 * val
        if ent and i == bit and typ == SHORT:
            d -= 2 * val
        if ent and i == bit and typ == GLITCH:
            g0 = 2 * (U_BIT // 2 - val // 2)
            seg += [(x, g0), (1 - x, 2 * val), (x, d - g0 - 2 * val)]
        else:
            seg.append((x, d))
    return seg


def edges_of(seg):
    """(clock offset, new level) of every change, from the start bit fall at 0; the line
    is high after the last segment."""
    out, t, cur = [(0, 0)], 0, 0
    for x, d in seg:
        if x != cur:
            if t:
                out.append((t, x))
            cur = x
        t += d
    if cur != 1:
        out.append((t, 1))
    return out


def u_plan(entries, maxtry):
    """Per attempt: the table entry (type, bit, VAL) that applies to each wire byte, by
    the table semantics: an entry with CNT = c applies to the first c attempts."""
    attempts = []
    for a in range(maxtry):
        attempts.append({e[0]: (e[1], e[2], e[3]) for e in entries if a < e[4]})
    return attempts


def u_check_wave(edges, plan, n_att):
    """Every character of every attempt has exactly the edges the table asks for."""
    vals = U_PAY + [crc8(U_PAY)]
    ev, k = edges.ev, 0
    for a in range(n_att):
        for j, v in enumerate(vals):
            while ev[k][1] != 0:
                k += 1
            c0 = ev[k][0]
            want = edges_of(u_expected_char(v, plan[a].get(j)))
            got = [(c - c0, x) for c, x in ev[k:k + len(want)]]
            assert got == want, f"attempt {a + 1} byte {j}: edges {got} != {want}"
            k += len(want)


async def uart_case(dut, name, entries, want_errs, maxtry=8):
    b = Bench(dut)
    await b.start()
    edges = Edges(b, 0)
    peer = UartPeer(b, len(U_PAY))
    nw, res = await run(b, UART_FW, u_settings(entries, maxtry), 30)
    tries = (await mem(b, 3))[0]
    cnt = await counts(b)
    dut._log.info(f"INJ UART {name}: {nw} words, attempts {tries}, answer {res:#04x}, "
                  f"counts left {cnt}")
    for a, rec in enumerate(peer.log):
        dut._log.info(f"INJ UART {name} attempt {a + 1}: bytes "
                      f"{bytes(rec['bytes']).hex()} errors {rec['errors']} -> {rec['answer']:#04x}")
    assert [r["errors"] for r in peer.log] == want_errs, [r["errors"] for r in peer.log]
    assert tries == len(want_errs)
    assert res == peer.log[-1]["answer"]
    u_check_wave(edges, u_plan(entries, maxtry), tries)
    for i, e in enumerate(entries):
        assert cnt[i] == max(0, e[4] - tries), f"entry {i} count {cnt[i]}"
    assert await late(b) == (0, 0)
    return peer, edges


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_uart_clean(dut):
    """Empty table: one attempt, every character exactly 8E1 at 100 clocks a bit, ACK."""
    await uart_case(dut, "clean", [], [[]])


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_uart_table(dut):
    """Parity flip at byte 0 (once), a data flip 0x10 at byte 2 (twice), a CRC flip 0x03
    (even weight: parity stays right) three times, a low stop bit at byte 3 once. The
    receiver reports each error at its byte and NAKs until the table is used up."""
    crc = ("crc",)
    ents = [(0, PAR, 0, 0, 1), (2, FLIP, 0, 0x10, 2), (4, FLIP, 0, 0x03, 3), (3, STOP, 0, 0, 1)]
    peer, _ = await uart_case(dut, "table", ents, [
        [("parity", 0), ("parity", 2), ("frame", 3), crc],
        [("parity", 2), crc],
        [crc],
        []])
    want = U_PAY + [crc8(U_PAY)]
    assert peer.log[0]["bytes"] == [want[0], want[1], want[2] ^ 0x10, want[3], want[4] ^ 0x03]
    assert peer.log[2]["bytes"] == want[:4] + [want[4] ^ 0x03]
    assert peer.log[3]["bytes"] == want


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_uart_timing(dut):
    """Bit 3 of byte 1 longer by 10 ticks, bit 5 of byte 2 shorter by 10 ticks (20 % of
    a bit, inside what a middle-sampling receiver takes), a 2-tick glitch in the middle
    of bit 4 (data bit 3) of byte 3: the edges move by exactly that many clocks; only
    the glitch is seen by the receiver (data bit 3 read as 1: parity error at byte 3)."""
    ents = [(1, LONG, 3, 10, 1), (2, SHORT, 5, 10, 1), (3, GLITCH, 4, 2, 1)]
    peer, edges = await uart_case(dut, "timing", ents, [[("parity", 3), ("crc",)], []])
    assert peer.log[0]["bytes"][3] == U_PAY[3] | 0x08
    # The glitch: 4 clocks wide, centred on the middle of the bit (the receiver's sample).
    pul = [(s, e) for s, e in edges.pulses(1) if e - s < 20]
    assert len(pul) == 1 and pul[0][1] - pul[0][0] == 4, pul
    dut._log.info(f"INJ UART timing: glitch {pul[0][1] - pul[0][0]} clocks wide")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_uart_attempt_limit(dut):
    """A parity flip with CNT 255 and MAX 3: three attempts, all NAKed, the last answer
    0x15 reported, CNT 252 left."""
    await uart_case(dut, "limit", [(1, PAR, 0, 0, 255)],
                    [[("parity", 1)]] * 3, maxtry=3)


# =================================================================== I2C
I_Q = 21
I_ADDR = 0x50
I_WR = [I_ADDR << 1, 0x10, 0x3C, 0xC3]   # address byte W, command, two data bytes
I_RD = [0x11, 0x22, 0x33]
I_TSP = 50                               # ns, UM10204 Fast-mode spike filter
I_TVD = 200                              # ns, target data valid after the SCL fall
FM_TLOW = 1300                           # ns, UM10204 Fast-mode tLOW minimum


class I2cTarget:
    """SMBus target with PEC behind a 50 ns spike filter. Decodes the filtered lines;
    `trans` holds one dict per START..STOP: bytes as (pos, value, ack) with pos counted
    from the START (not reset by Sr; ack 'A'/'N', '-' when nobody was addressed), the Sr
    positions, the PEC result, the byte position of an early NACK by the controller, and
    the SCL low phases as (pos, clock, ns); `spikes` the pulses the filter suppressed."""

    def __init__(self, b, wl, pec=True):
        self.b, self.wl, self.pec = b, wl, pec
        self.f = {0: 1, 1: 1}
        self.trans, self.spikes, self.cur = [], [], None
        self.t_fall = None
        for pin in (0, 1):
            cocotb.start_soon(self._filter(pin))

    async def _filter(self, pin):
        line = self.b.line(pin)
        while True:
            await Edge(line)
            v = int(line.value)
            await Timer(I_TSP, unit="ns")
            if int(line.value) != v:            # gone again within tSP: suppressed
                c = self.cur
                self.spikes.append(dict(pin=pin, pos=c["pos"] if c else None,
                                        clock=c["clock"] if c else None))
                continue
            if v != self.f[pin]:
                self.f[pin] = v
                self._change(pin, v)

    def _later(self, low):
        """SDA low (or let go) I_TVD after now: the data valid time after an SCL fall."""
        async def go():
            await Timer(I_TVD, unit="ns")
            self.b.drive(1, 0 if low else None)
        cocotb.start_soon(go())

    def _change(self, pin, v):
        t = get_sim_time("ns")
        c = self.cur
        if pin == 1:
            if self.f[0] == 0:
                return                              # data change while SCL is low
            if v == 0:                              # START or repeated START
                if c is None:
                    c = self.cur = dict(bytes=[], sr=[], pec_ok=None, lows=[], nacked_rd=None,
                                        pos=0, clock=0, bits=[], mode="addr", crc=[],
                                        ack_by=None, after_ack=False)
                else:
                    c["sr"].append(c["pos"])
                    c.update(mode="addr", bits=[], clock=0, after_ack=False)
            elif c is not None:                     # STOP
                c["stop_pos"], c["stop_bits"] = c["pos"], len(c["bits"])
                self.trans.append(c)
                self.cur = None
                self.b.drive(1, None)
            return
        if c is None:
            return
        if v == 0:                                  # SCL fall
            self.t_fall = t
            if c["clock"] == 8:                     # the ACK clock starts
                if c["ack_by"] == "target":
                    self._later(c["ack_pending"])
                else:
                    self._later(False)              # the controller ACKs a read byte
            elif c["clock"] == 0 and c["after_ack"]:
                c["after_ack"] = False
                if c["mode"] == "read":
                    self._drive_bit()
                else:
                    self._later(False)
            elif c["mode"] == "read" and 0 < c["clock"] < 8:
                self._drive_bit()
            return
        # SCL rise: one clock
        if self.t_fall is not None:
            c["lows"].append((c["pos"], c["clock"], t - self.t_fall))
        if c["clock"] < 8:
            c["bits"].append(self.f[1])
            c["clock"] += 1
            if c["clock"] == 8:
                self._byte_done()
            return
        if c["ack_by"] == "controller":             # 9th clock of a read byte
            ack = self.f[1] == 0
            p, val, _ = c["bytes"][-1]
            c["bytes"][-1] = (p, val, "A" if ack else "N")
            if not ack:
                c["mode"] = "ignore"
                if c["rd_i"] < len(I_RD):
                    c["nacked_rd"] = p
        c.update(clock=0, bits=[], after_ack=True)
        c["pos"] += 1

    def _byte_done(self):
        c = self.cur
        v = sum(x << (7 - i) for i, x in enumerate(c["bits"]))
        pos, ack = c["pos"], None
        c["ack_by"] = "target"
        if c["mode"] == "addr":
            ack = (v >> 1) == I_ADDR
            if ack and (v & 1):
                c["mode"], c["rd_i"] = "read", 0
            elif ack:
                c["mode"], c["wi"], c["crc"] = "write", 0, [v]
            else:
                c["mode"] = "ignore"
        elif c["mode"] == "write":
            c["wi"] += 1
            if self.pec and c["wi"] == self.wl:    # the PEC byte
                ack = crc8(c["crc"]) == v
                c["pec_ok"] = ack
                c["mode"] = "write_end" if ack else "ignore"
            else:
                c["crc"].append(v)
                ack = True
        elif c["mode"] == "read":
            c["ack_by"] = "controller"
            return
        if ack is None:
            c["ack_by"] = None
            c["bytes"].append((pos, v, "-"))
            c["ack_pending"] = False
            return
        c["bytes"].append((pos, v, "A" if ack else "N"))
        c["ack_pending"] = ack

    def _drive_bit(self):
        c = self.cur
        if c["clock"] == 0:
            byte = I_RD[c["rd_i"]] if c["rd_i"] < len(I_RD) else 0xFF
            c["rd_byte"] = byte
            c["bytes"].append((c["pos"], byte, "?"))
            c["rd_i"] += 1
        self._later(((c["rd_byte"] >> (7 - c["clock"])) & 1) == 0)


def i_settings(entries, maxtry=8, wr=None, rl=3, q=I_Q):
    wr = wr or I_WR
    d = {0: q, 1: len(wr), 2: rl, 3: maxtry, 6: 1}
    d.update({8 + i: v for i, v in enumerate(wr)})
    d.update(table(entries))
    return d


def i_pec(wr=None):
    return crc8(wr or I_WR)


def full_bytes(acks="AAAAA" "A" "AAN"):
    """The clean transfer as (pos, value, ack): written bytes, PEC, read address, read."""
    vals = I_WR + [i_pec(), (I_ADDR << 1) | 1] + I_RD
    return [(i, v, a) for i, (v, a) in enumerate(zip(vals, acks))]


async def i2c_case(dut, name, entries, maxtry=8):
    b = Bench(dut)
    await b.start()
    tgt = I2cTarget(b, len(I_WR))
    tgt.scl = Edges(b, 0)
    tgt.mon = Monitor(Bus(b, 0, 1))             # passive: UM10204 Table 11 times on the bus
    high = []

    async def od():
        while True:
            await First(Edge(dut.uio_out), Edge(dut.uio_oe))
            if int(dut.uio_out.value) & int(dut.uio_oe.value) & 3:
                high.append(get_sim_time("ns"))
    cocotb.start_soon(od())
    nw, res = await run(b, I2C_FW, i_settings(entries, maxtry), 30)
    tries = (await mem(b, 4))[0]
    rd = await mem(b, 0xA0, 3)
    cnt = await counts(b)
    dut._log.info(f"INJ I2C {name}: {nw} words, attempts {tries}, RES {res:#04x}, read "
                  f"{bytes(rd).hex()}, counts left {cnt}")
    for a, t in enumerate(tgt.trans):
        dut._log.info(f"INJ I2C {name} attempt {a + 1}: bytes {[(p, hex(v), k) for p, v, k in t['bytes']]} "
                      f"Sr at {t['sr']} PEC ok {t['pec_ok']} early NACK at {t['nacked_rd']} "
                      f"P after {t['stop_pos']} bytes + {t['stop_bits']} bits")
    for s in tgt.spikes:
        dut._log.info(f"INJ I2C {name}: spike on P{s['pin']} suppressed at byte {s['pos']} clock {s['clock']}")
    assert not high, f"the chip drove SCL or SDA high at {high[:3]} ns"
    assert await late(b) == (0, 0)
    return tgt, tries, res, rd, cnt


def scl_glitches(tgt):
    """Raw SCL low pulses shorter than 10 clocks: (clocks after the SCL rise before it,
    width in clocks)."""
    ev, out = tgt.scl.ev, []
    for s, e in tgt.scl.pulses(0):
        if e - s < 10:
            rise = max(c for c, v in ev if v == 1 and c < s)
            out.append((s - rise, e - s))
    return out


def low_map(t):
    return {(p, k): round(d / 20) for p, k, d in t["lows"]}


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_i2c_clean(dut):
    """Empty table: one attempt, every byte ACKed as UM10204 and SMBus want (the PEC
    right, the last read byte NACKed), the read data stored, every SCL low 84 clocks."""
    tgt, tries, res, rd, cnt = await i2c_case(dut, "clean", [])
    assert tries == 1 and res == 0 and rd == I_RD and len(tgt.trans) == 1
    t = tgt.trans[0]
    assert t["bytes"] == full_bytes() and t["sr"] == [5] and t["pec_ok"] is True
    lows = low_map(t)
    assert set(lows.values()) == {4 * I_Q}, lows
    assert not tgt.spikes
    # the clean bus (about 300 kHz, docs/inject.md) against UM10204 Table 11, Fast-mode
    tokens, mins, errs = tgt.mon.check("Fm")
    dut._log.info(f"INJ I2C clean: Table 11 Fm minimums {mins}; {errs}")
    assert tokens[0] == "S" and tokens[-1] == "P" and not errs, (tokens, errs)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_positions(dut):
    """STOP after byte 2, Sr before byte 3, the PEC flipped (bit 0), an early NACK of
    read byte 1 (wire byte 7): one per attempt, each at its byte; the target's reaction
    (no PEC check on a short write, NACK of the 'address' after Sr, NACK of the wrong
    PEC, no more data after the NACK) makes the controller try again, five attempts."""
    ents = [(2, STOP, 0, 0, 1), (3, RSTART, 0, 0, 1), (4, FLIP, 0, 0x01, 1), (7, NACK, 0, 0, 1)]
    tgt, tries, res, rd, cnt = await i2c_case(dut, "positions", ents)
    tr = tgt.trans
    assert tries == 5 and res == 0 and len(tr) == 5 and cnt == [0, 0, 0, 0]
    full = full_bytes()
    # 1: P right after the ACK clock of byte 2
    assert tr[0]["bytes"] == full[:3] and tr[0]["stop_pos"] == 3
    assert tr[0]["pec_ok"] is None and tr[0]["sr"] == []
    # 2: Sr before byte 3, which the target takes as an address and NACKs
    assert tr[1]["sr"] == [3] and tr[1]["bytes"] == full[:3] + [(3, I_WR[3], "N")]
    assert tr[1]["stop_pos"] == 4
    # 3: PEC ^ 0x01 NACKed, nothing more
    assert tr[2]["bytes"] == full[:4] + [(4, i_pec() ^ 1, "N")] and tr[2]["pec_ok"] is False
    assert tr[2]["stop_pos"] == 5
    # 4: read byte 1 (wire byte 7) NACKed by the controller, then P
    assert tr[3]["bytes"] == full[:7] + [(7, I_RD[1], "N")] and tr[3]["nacked_rd"] == 7
    assert tr[3]["stop_pos"] == 8
    # 5: clean
    assert tr[4]["bytes"] == full and rd == I_RD


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_i2c_clock(dut):
    """SCL low of clock 3 of byte 1 shorter by 10 ticks (64 clocks = 1280 ns, below the
    Fast-mode tLOW of 1300 ns), clock 5 of byte 2 longer by 10 ticks (104 clocks), a
    40 ns SCL glitch in the high phase of clock 2 of byte 3 (below tSP: suppressed).
    One attempt, data and PEC good; only those two low phases differ from 84 clocks."""
    ents = [(1, SHORT, 3, 10, 1), (2, LONG, 5, 10, 1), (3, GLITCH, 2, 1, 1)]
    tgt, tries, res, rd, cnt = await i2c_case(dut, "clock", ents)
    assert tries == 1 and res == 0 and rd == I_RD and tgt.trans[0]["bytes"] == full_bytes()
    lows = low_map(tgt.trans[0])
    odd = {k: v for k, v in lows.items() if v != 4 * I_Q}
    assert odd == {(1, 3): 4 * I_Q - 20, (2, 5): 4 * I_Q + 20}, odd
    viol = [k for k, v in lows.items() if v * 20 < FM_TLOW]
    assert viol == [(1, 3)], viol
    sp = [(s["pin"], s["pos"], s["clock"]) for s in tgt.spikes]
    assert sp == [(0, 3, 3)], sp                # after clock 2's rise of byte 3
    g = scl_glitches(tgt)
    assert g == [(2 * (I_Q + 9), 2)], g         # Q + 9 ticks after the rise, 1 tick wide
    dut._log.info(f"INJ I2C clock: tLOW (1,3) {lows[(1, 3)] * 20} ns, (2,5) {lows[(2, 5)] * 20} ns, "
                  f"Fm tLOW violation at {viol}, spike suppressed at byte 3 after clock 2")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_i2c_glitch_seen(dut):
    """An 80 ns SCL glitch (2 ticks, above tSP) in clock 2 of byte 1: the target counts
    an extra clock, takes 0x08 for 0x10, ACKs one clock early and is not driving in the
    controller's ACK clock, which reads NACK and tries again; the second attempt is clean."""
    tgt, tries, res, rd, cnt = await i2c_case(dut, "glitch80", [(1, GLITCH, 2, 2, 1)])
    tr = tgt.trans
    assert tries == 2 and res == 0 and len(tr) == 2 and not tgt.spikes
    assert tr[0]["bytes"][:2] == [(0, I_WR[0], "A"), (1, 0x08, "A")], tr[0]["bytes"]
    assert tr[0]["stop_pos"] == 2
    short = [(p, k, v) for (p, k), v in low_map(tr[0]).items() if v < 10]
    assert short == [(1, 3, 4)], short          # the glitch: a 4-clock low phase as clock 3
    g = scl_glitches(tgt)
    assert g == [(2 * (I_Q + 9), 4)], g
    dut._log.info(f"INJ I2C glitch80: SCL low {g[0][1]} clocks from {g[0][0]} clocks after the rise")
    assert tr[1]["bytes"] == full_bytes()


# =================================================================== SPI
S_H = 20
S_PAY = [0x02, 0x5A, 0xA5, 0x3C]       # command 0x02 (not 0x05), then data
S_TCL = 700                            # ns, the device's minimum SCK low time here


class SpiDevice:
    """Mode 0 device: MOSI at the rise, MISO after the fall (50 ns), frame = CS low.
    `frames` has one dict per frame: bits, bytes, status (data frames), the low and high
    SCK phases as (rise index, clocks)."""

    def __init__(self, b, n):
        self.b, self.n, self.frames, self.status = b, n, [], 0
        cocotb.start_soon(self._run())

    def _miso(self, v):
        async def go():
            await Timer(50, unit="ns")
            self.b.drive(2, v)
        cocotb.start_soon(go())

    async def _run(self):
        b = self.b
        sck, cs = b.line(0), b.line(3)
        while True:
            await FallingEdge(cs)
            bits, lows, highs = [], [], []
            out = [1] * 8
            self._miso(1)
            t_fall = t_rise = None
            while True:
                await First(Edge(sck), Edge(cs))
                t = now_clk()
                if b.level(3) == 1:
                    break
                if b.level(0) == 1:                    # rise
                    if t_fall is not None:
                        lows.append((len(bits), t - t_fall))
                    t_rise = t
                    bits.append(b.level(1))
                    if len(bits) == 8:
                        cmd = sum(x << (7 - i) for i, x in enumerate(bits))
                        nxt = self.status if cmd == 0x05 else 0
                        out += [(nxt >> (7 - i)) & 1 for i in range(8)]
                else:                                  # fall
                    if t_rise is not None:
                        highs.append((len(bits) - 1, t - t_rise))
                    t_fall = t
                    if len(bits) < len(out):
                        self._miso(out[len(bits)])
            b.drive(2, None)
            nb = len(bits)
            byts = [sum(x << (7 - i) for i, x in enumerate(bits[8 * k:8 * k + 8]))
                    for k in range(nb // 8)]
            fr = dict(bits=nb, bytes=byts, lows=lows, highs=highs)
            if nb == 16 and byts[0] == 0x05:
                fr["kind"] = "status"
            else:
                st = 0
                if nb % 8:
                    st |= 2
                elif len(byts) != self.n + 1:
                    st |= 4
                elif crc8(byts[:self.n]) != byts[self.n]:
                    st |= 1
                self.status = st
                fr["kind"], fr["status"] = "data", st
            self.frames.append(fr)


def s_settings(entries, maxtry=8):
    d = {0: S_H, 1: len(S_PAY), 2: maxtry}
    d.update({8 + i: v for i, v in enumerate(S_PAY)})
    d.update(table(entries))
    return d


async def spi_case(dut, name, entries, maxtry=8):
    b = Bench(dut)
    await b.start()
    dev = SpiDevice(b, len(S_PAY))
    nw, res = await run(b, SPI_FW, s_settings(entries, maxtry), 30)
    tries = (await mem(b, 3))[0]
    cnt = await counts(b)
    data = [f for f in dev.frames if f["kind"] == "data"]
    dut._log.info(f"INJ SPI {name}: {nw} words, attempts {tries}, RES {res:#04x}, counts left {cnt}")
    for a, f in enumerate(data):
        dut._log.info(f"INJ SPI {name} attempt {a + 1}: {f['bits']} bits {bytes(f['bytes']).hex()} "
                      f"status {f['status']:#04x}")
    assert [f["kind"] for f in dev.frames] == ["data", "status"] * len(data)
    assert await late(b) == (0, 0)
    return dev, data, tries, res, cnt


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spi_clean(dut):
    """Empty table: one data frame of LEN + 1 bytes with the right CRC, status 0, every
    SCK low and high phase inside a byte 40 clocks."""
    dev, data, tries, res, cnt = await spi_case(dut, "clean", [])
    assert tries == 1 and res == 0 and len(data) == 1
    assert data[0]["bytes"] == S_PAY + [crc8(S_PAY)] and data[0]["status"] == 0
    assert {d for _, d in data[0]["lows"]} == {2 * S_H}
    assert {d for i, d in data[0]["highs"] if i % 8 != 7} == {2 * S_H}


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spi_table(dut):
    """An extra 80 ns SCK pulse in bit 3 of byte 1 and CS raised after byte 2 (attempt 1:
    25 bits, bit count error 0x02), the CRC byte XOR 0x80 (attempt 2, which first reaches
    byte 4: CRC error 0x01), then a clean attempt with status 0."""
    ents = [(2, STOP, 0, 0, 1), (4, FLIP, 0, 0x80, 1), (1, GLITCH, 3, 2, 1)]
    dev, data, tries, res, cnt = await spi_case(dut, "table", ents)
    good = S_PAY + [crc8(S_PAY)]
    assert tries == 3 and res == 0 and cnt == [0, 0, 0, 0]
    assert [f["status"] for f in data] == [0x02, 0x01, 0x00]
    assert data[0]["bits"] == 25
    gl = [(i, d) for i, d in data[0]["highs"] if d < 10]
    assert gl == [(8 + 3, 4)], gl                    # rise number 11 = the extra one
    lo = dict(data[0]["lows"])
    assert (lo[11], lo[12]) == (20, 2 * S_H - 20 - 4), (lo[11], lo[12])   # 10 ticks after the fall
    dut._log.info(f"INJ SPI table: extra SCK pulse {gl[0][1]} clocks wide, {lo[11]} clocks after the fall")
    assert data[1]["bytes"] == good[:4] + [good[4] ^ 0x80]
    assert data[2]["bytes"] == good


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spi_clock(dut):
    """SCK low of bit 2 of byte 1 shorter by 3 ticks (34 clocks = 680 ns, below the
    device's 700 ns) and of bit 6 of byte 3 longer by 7 ticks (54 clocks); data and CRC
    good, one attempt; only those low phases differ from 40 clocks."""
    ents = [(1, SHORT, 2, 3, 1), (3, LONG, 6, 7, 1)]
    dev, data, tries, res, cnt = await spi_case(dut, "clock", ents)
    assert tries == 1 and res == 0 and data[0]["status"] == 0
    odd = {(i // 8, i % 8): d for i, d in data[0]["lows"] if d != 2 * S_H}
    assert odd == {(1, 2): 2 * S_H - 6, (3, 6): 2 * S_H + 14}, odd
    viol = [(i // 8, i % 8) for i, d in data[0]["lows"] if d * 20 < S_TCL]
    assert viol == [(1, 2)], viol
    dut._log.info(f"INJ SPI clock: low phases {odd} clocks, tCL violation at {viol}")
