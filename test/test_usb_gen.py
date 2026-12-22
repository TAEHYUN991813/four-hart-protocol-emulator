# USB low-speed 장치 펌웨어(usb_dev.pe)를 사양서 기반 호스트·선로 모델로 검증하고 응답 시간을 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run in an own build directory (see the brief): COCOTB_TEST_MODULES=test_usb_gen

Reference model, written from the USB 2.0 specification and independent of the firmware:
  line level, imported from test_usb.py (checked there against the crcdes.pdf examples):
    NRZI 7.1.8, bit stuffing 7.1.9, SYNC 7.1.10, EOP 7.1.7.4.1, CRC5 / CRC16 8.3.5,
    token format 8.4.1;
  a low-speed host, in this file: PID check 8.3.1, handshake rules 8.4.6 (Tables 8-4,
    8-6, SETUP 8.4.6.4), data toggle 8.6, control transfers 8.5.3, device request
    layout 9.3 / 9.4.3 / 9.4.6, turnaround 7.1.18.1 (TRSPIPD2 7.5 bit times, TIPD 2),
    host timeout 7.1.19.1 (16 to 18 bit times), keep-alive 11.8.4.1 and Table 7-2,
    reset 7.1.7.5 (TDETRST 2.5 us).
The memory layout and state bytes are the documented interface (docs/usb_ls.md).
Results are printed as 'USBD ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, _crc_model  # noqa: E402
from test_usb import (J, K, SE0, LEVELS, T_BIT, PUB_DATA0, PUB_DATA1, PUB_IN,  # noqa: E402
                      PUB_OUT, PUB_SETUP, analyse_tx, bits_lsb, crc16, data_packet, encode,
                      pack_lsb, token)

FW = os.path.join(HERE, "..", "firmware", "usb_dev.pe")
# PIDs, Table 8-1, as sent on the wire (check nibble in the high 4 bits)
OUT, IN, SETUP, DATA0, DATA1, ACK, NAK, STALL = 0xE1, 0x69, 0x2D, 0xC3, 0x4B, 0xD2, 0x5A, 0x1E
VALID_PIDS = {(p | ((~p & 0xF) << 4)) for p in range(16)}
# Data memory interface (docs/usb_ls.md, usb_dev.pe)
PSLOT, HOLD, ADDR, EPN, STAT, EP0, EPX = 0x0C, 0x0D, 0x17, 0x18, 0x19, 0x1A, 0x1D
# ADDR holds the device address shifted left by one (docs/usb_ls.md)
S_BAD, S_CRC, S_SETUP, S_KA, S_RST = 0x01, 0x02, 0x08, 0x40, 0x80
TICK_PS = 40000
DEVICE_DESC = bytes([18, 1, 0x10, 0x01, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01,
                     0, 0, 0, 1])


def bus_state(dut):
    v = int(dut.uio_in.value)
    return {(0, 1): J, (1, 0): K, (0, 0): SE0}.get((v & 1, (v >> 1) & 1), "1")


# ---------------------------------------------------------------- chip side helpers
async def start_device(b, mem=None, fb=b"", defines=None):
    """Load usb_dev.pe, write the data memory (DATA_W) and the frame buffer (FRAME_W)
    while the harts are stopped, then start hart 0."""
    with open(FW, encoding="utf8") as f:
        words, _ = assemble(f.read(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    data = [0] * 32
    for a, v in (mem or {}).items():
        data[a] = v
    await b.xfer([0x12, 0] + data)
    if fb:
        fb = bytes(fb) + bytes(len(fb) & 1)
        await b.xfer([0x40, 0] + list(fb))
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    return len(words)


async def peek(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def poke(b, addr, value):
    """Run-time write through the FIFO: both bytes in one burst. The firmware takes it
    between packets; wait until the FIFO is empty, then the write has happened."""
    while ((await b.status())[3] >> 4 & 7) > 2:
        await ClockCycles(b.dut.clk, 20)
    await b.xfer([0x20, addr, value])
    while (await b.status())[3] >> 4 & 7:
        await ClockCycles(b.dut.clk, 20)


async def late_flag(b):
    return bool((await b.status())[3] & 0x08)


# ---------------------------------------------------------------- USB host model
class Host:
    """Low-speed host: drives the bus through the bench, records every bus change and
    decodes the device's packets from the edges."""

    def __init__(self, b, rate=0.0, jitter_ns=0.0, seed=1, gap_bits=3.0):
        self.b, self.dut = b, b.dut
        self.bit = T_BIT / (1 + rate)
        self.jit = jitter_ns
        self.rng = random.Random(seed)
        self.gap = gap_bits
        self.changes = []
        self.rec = cocotb.start_soon(self._record())

    def drive(self, state):
        dp, dm = LEVELS[state]
        self.b.oe |= 3
        self.b.out = (self.b.out & ~3) | dp | (dm << 1)
        self.dut.ext_oe.value = self.b.oe
        self.dut.ext_out.value = self.b.out

    async def _record(self):
        last = bus_state(self.dut)
        while True:
            await First(self.dut.p0.value_change, self.dut.p1.value_change)
            await ReadOnly()
            s = bus_state(self.dut)
            if s != last:
                self.changes.append((get_sim_time("ps"), s))
                last = s

    async def wait_bits(self, n):
        await Timer(int(round(n * T_BIT)), unit="ps")

    async def send_states(self, states):
        """Drive one bus state per bit time (edges with uniform jitter). Returns the
        time of the SE0 to J transition at the end of the EOP."""
        t0 = get_sim_time("ps")
        prev, t_eop = J, None
        for i, s in enumerate(states):
            if s != prev:
                jit = self.rng.uniform(-self.jit, self.jit) * 1000 if i else 0
                wait = int(round(t0 + i * self.bit + jit - get_sim_time("ps")))
                if wait > 0:
                    await Timer(wait, unit="ps")
                self.drive(s)
                if prev == SE0 and s == J:
                    t_eop = get_sim_time("ps")
                prev = s
        end = t0 + len(states) * self.bit
        await Timer(int(round(end - get_sim_time("ps"))), unit="ps")
        self.drive(J)
        return t_eop

    async def send(self, packet, gap_bits=None):
        await self.wait_bits(self.gap if gap_bits is None else gap_bits)
        return await self.send_states(encode(packet))

    async def response(self, t_eop):
        """Wait for a device packet: SOP within 18 bit times of t_eop (7.1.19.1), then
        the whole packet until the device releases the bus. Returns a dict or None."""
        await Timer(int(18 * T_BIT - (get_sim_time("ps") - t_eop)), unit="ps")
        sop = [t for t, s in self.changes if t > t_eop and s == K]
        if not sop:
            return None
        t_sop = sop[0]
        deadline = get_sim_time("us") + 200
        while int(self.dut.uio_oe.value) & 3:
            assert get_sim_time("us") < deadline, "device never released the bus"
            await ClockCycles(self.dut.clk, 10)
        release = get_sim_time("ps")
        seg = [(t, s) for t, s in self.changes if t_sop <= t <= release]
        r = analyse_tx(seg, [release])
        r["ipd_bits"] = (t_sop - t_eop) / T_BIT
        r["t_end"] = release
        pkt = r["packet"]
        r["pid"] = pkt[0]
        r["pid_ok"] = pkt[0] in VALID_PIDS
        if pkt[0] in (DATA0, DATA1):
            payload = pkt[1:-2]
            r["payload"] = payload
            r["crc_ok"] = len(pkt) >= 3 and pack_lsb(crc16(bits_lsb(payload))) == pkt[-2:]
        return r

    async def transaction(self, pid, addr, endp, data_pid=None, payload=(), ack=True):
        """One transaction (8.5): token, then for OUT/SETUP the data packet, then the
        device's answer. For IN the host ACKs an error free DATA packet (Table 8-5)."""
        t = await self.send(token(pid, addr, endp))
        if pid in (OUT, SETUP):
            t = await self.send(data_packet(data_pid, list(payload)), gap_bits=self.gap)
        r = await self.response(t)
        if r and pid == IN and r["pid"] in (DATA0, DATA1) and r["crc_ok"] and ack:
            await self.wait_bits(self.gap)
            await self.send_states(encode([ACK]))
        return r


def kind(r):
    if r is None:
        return "none"
    return {ACK: "ACK", NAK: "NAK", STALL: "STALL", DATA0: "DATA0", DATA1: "DATA1"}.get(
        r["pid"], hex(r["pid"]))


_benches = {}


async def setup_dev(dut, mem, fb=b"", defines=None, rate=0.0, jitter_ns=0.0, seed=1,
                    gap_bits=3.0):
    """One bench and host model per test (one clock); every call loads the firmware
    again with new settings (stop, PROG_W, DATA_W, FRAME_W, soft reset, run)."""
    if dut not in _benches or _benches[dut][1].rec.done():  # tasks end with each test
        b = Bench(dut)
        await b.start()
        b.oe = 3
        h = Host(b)
        h.drive(J)  # the far end holds the idle J
        _benches[dut] = (b, h)
    b, h = _benches[dut]
    h.bit = T_BIT / (1 + rate)
    h.jit, h.rng, h.gap = jitter_ns, random.Random(seed), gap_bits
    n = await start_device(b, mem, fb, defines)
    await h.wait_bits(4)
    return b, h, n


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_usb_gen_model(dut):
    """Model and crc instruction settings: the line model reproduces the crcdes.pdf
    packets, and the CRC-5/USB and CRC-16/USB register settings the firmware uses
    (reflected poly, init, inverted result) give the catalogue check values with the
    same bit model test.py uses for firmware/crc.pe."""
    assert token(SETUP & 0xF, 0x15, 0xE) == PUB_SETUP
    assert token(OUT & 0xF, 0x3A, 0xA) == PUB_OUT
    assert token(IN & 0xF, 0x70, 0x4) == PUB_IN
    assert data_packet(DATA0 & 0xF, [0, 1, 2, 3]) == PUB_DATA0
    assert data_packet(DATA1 & 0xF, [0x23, 0x45, 0x67, 0x89]) == PUB_DATA1
    msg = list(b"123456789")
    assert _crc_model(msg, 8, 0x14, 0x1F, 1) ^ 0x1F == 0x19, "CRC-5/USB check value"
    assert _crc_model(msg, 8, 0xA001, 0xFFFF, 1) ^ 0xFFFF == 0xB4C8, "CRC-16/USB check value"
    # Residues the firmware compares with: a good token body / data packet run through
    # the same register settings.
    for p in (PUB_SETUP, PUB_OUT, PUB_IN):
        assert _crc_model(p[1:], 8, 0x14, 0x1F, 1) == 0x06
    for p in (PUB_DATA0, PUB_DATA1, data_packet(3, [])):
        assert _crc_model(p[1:], 8, 0xA001, 0xFFFF, 1) == 0xB001
    dut._log.info("USBD model: crcdes.pdf packets, CRC-5/USB 0x19, CRC-16/USB 0xB4C8, "
                  "residues 0x06 / 0xB001 OK")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_usb_dev_handshakes(dut):
    """Address and endpoint filter, NAK / STALL / no answer for IN, OUT data with ACK,
    NAK, STALL and a repeated toggle, for several address / endpoint settings."""
    for addr, epn in ((0, 0), (5, 1), (127, 15), (0x2A, 6)):
        mem = {ADDR: addr << 1, EPN: epn, EP0: NAK, EP0 + 2: NAK,
               EPX: STALL, EPX + 1: 0, EPX + 2: DATA0}
        b, h, words = await setup_dev(dut, mem)
        other = epn if epn else 3
        res = {}
        res["IN ep0"] = kind(await h.transaction(IN, addr, 0))
        res["IN other addr"] = kind(await h.transaction(IN, (addr + 1) & 0x7F, 0))
        res["IN ep not ours"] = kind(await h.transaction(IN, addr, (other + 1) & 0xF or 2))
        res["OUT ep0 (NAK)"] = kind(await h.transaction(OUT, addr, 0, DATA0, [1, 2]))
        if epn:
            res["IN epN (STALL)"] = kind(await h.transaction(IN, addr, epn))
            r = await h.transaction(OUT, addr, epn, DATA0, [0x11, 0x22, 0x33])
            res["OUT epN DATA0"] = kind(r)
            hold = await peek(b, PSLOT, 4)
            assert hold == [8 - 3, 0x11, 0x22, 0x33], f"HOLD {hold}"
            assert (await peek(b, EPX + 2))[0] == NAK, "taken: NAK until armed again"
            res["OUT epN again (NAK)"] = kind(await h.transaction(OUT, addr, epn, DATA1, [9]))
            await poke(b, EPX + 2, DATA1)  # host software arms the next OUT
            res["OUT epN DATA0 repeat"] = kind(await h.transaction(OUT, addr, epn, DATA0, [7]))
            assert (await peek(b, EPX + 2))[0] == DATA1, "a repeat is dropped (8.4.6.3)"
            await poke(b, EPX + 2, STALL)
            res["OUT epN (STALL)"] = kind(await h.transaction(OUT, addr, epn, DATA1, [5]))
        want = {"IN ep0": "NAK", "IN other addr": "none", "IN ep not ours": "none",
                "OUT ep0 (NAK)": "NAK", "IN epN (STALL)": "STALL", "OUT epN DATA0": "ACK",
                "OUT epN again (NAK)": "NAK", "OUT epN DATA0 repeat": "ACK",
                "OUT epN (STALL)": "STALL"}
        for k, v in res.items():
            assert v == want[k], f"addr {addr} epn {epn} {k}: {v}"
        assert (await peek(b, STAT))[0] & (S_BAD | S_CRC) == 0, "no error flagged"
        assert not await late_flag(b), "handshakes start at TURN"
        dut._log.info(f"USBD handshakes addr {addr} EPN {epn}: " +
                      ", ".join(f"{k} {v}" for k, v in res.items()))
    dut._log.info(f"USBD firmware {words} words")


@cocotb.test(timeout_time=60, timeout_unit="ms")
# usb_ls device: the flag marks an answer that started later than TURN, not a fault (docs/usb_ls.md); test_usb_dev_late_flag judges it
@late_on_purpose
async def test_usb_dev_in_data(dut):
    """IN data of 0 to 8 bytes: PID from the state, CRC16 made by the chip (checked by
    the host model), ACK -> NAK; no ACK -> the same packet again. Response timing."""
    payloads = [bytes(range(0x30, 0x30 + n)) for n in range(9)]
    fb, ptr = b"", []
    for p in payloads:
        ptr.append(0x20 + len(fb))
        fb += bytes([len(p)]) + p
    b, h, _ = await setup_dev(dut, {ADDR: 9 << 1, EPN: 1, EP0: NAK, EP0 + 2: NAK, EPX: NAK,
                                    EPX + 2: NAK}, fb)
    worst = 0
    for n, p in enumerate(payloads):
        pid = DATA1 if n & 1 else DATA0
        await poke(b, EPX + 1, ptr[n])
        await poke(b, EPX, pid)
        r = await h.transaction(IN, 9, 1, ack=(n != 4))
        assert r and r["pid"] == pid and r["crc_ok"] and r["payload"] == list(p), (n, r)
        assert 1250 <= r["se0_ns"] <= 1500 and abs(r["rate_err"]) < 1.5, r
        worst = max(worst, r["ipd_bits"])
        if n == 4:  # no ACK: still armed, the retry sends the same packet (8.6.4)
            assert (await peek(b, EPX))[0] == pid
            r2 = await h.transaction(IN, 9, 1)
            assert r2["pid"] == pid and r2["payload"] == list(p)
        assert (await peek(b, EPX))[0] == NAK, "ACK received: NAK until armed again"
        dut._log.info(f"USBD IN {n} B: {kind(r)}, response after {r['ipd_bits']:.2f} bit, "
                      f"rate err {r['rate_err']:+.3f} %, grid {r['grid_ns']:.1f} ns, "
                      f"SE0 {r['se0_ns']:.0f} ns")
    assert worst <= 7.5, f"TRSPIPD2: {worst:.2f} bit"


async def turnaround_set(b, h, label):
    """Every kind of answer, for several token bodies (so the host packet ends in J or
    in K). Returns {kind: [response delay in bit times]} and asserts the answers."""
    out = {}

    def add(k, r, want):
        assert kind(r) == want, f"{label} {k}: {kind(r)}"
        out.setdefault(k, []).append(r["ipd_bits"])

    fb = b""
    for n in range(9):
        fb += bytes([n]) + bytes((0xA5 ^ (17 * i)) & 0xFF for i in range(n))
    await b.xfer([0x40, 0] + list(fb + bytes(len(fb) & 1)))
    ptr = [0x20 + sum(1 + m for m in range(n)) for n in range(9)]
    for addr, epn in ((0, 1), (1, 2), (0x55, 3), (0x2A, 9), (0x7F, 15)):
        for a, v in ((ADDR, addr << 1), (EPN, epn), (EP0, NAK), (EP0 + 2, NAK), (EPX, STALL),
                     (EPX + 2, STALL)):
            await poke(b, a, v)
        add("NAK to IN", await h.transaction(IN, addr, 0), "NAK")
        add("STALL to IN", await h.transaction(IN, addr, epn), "STALL")
        add("STALL to OUT", await h.transaction(OUT, addr, epn, DATA0, [1, 2, 3]), "STALL")
        add("NAK to OUT", await h.transaction(OUT, addr, 0, DATA1, []), "NAK")
        add("ACK to SETUP", await h.transaction(SETUP, addr, 0, DATA0, [0x80, 6, 0, 1, 0, 0,
                                                                        addr, 0]), "ACK")
        for n in (0, 4, 8):
            await poke(b, EPX + 2, DATA1 if n & 4 else DATA0)
            add(f"ACK to OUT {n} B", await h.transaction(
                OUT, addr, epn, DATA1 if n & 4 else DATA0, [(addr + 3 * i) & 0xFF
                                                            for i in range(n)]), "ACK")
        for n in range(9):
            pid = DATA1 if (n + addr) & 1 else DATA0
            await poke(b, EPX + 1, ptr[n])
            await poke(b, EPX, pid)
            add(f"DATA {n} B to IN", await h.transaction(IN, addr, epn), kind({"pid": pid}))
    return out


@cocotb.test(timeout_time=200, timeout_unit="ms")
# usb_ls device: the flag marks an answer that started later than TURN, not a fault (docs/usb_ls.md); test_usb_dev_late_flag judges it
@late_on_purpose
async def test_usb_dev_turnaround(dut):
    """Response delay from the host's SE0-to-J to the device's first K (7.1.18.1),
    with the shipped TURN and with TURN = 1 (each answer as early as the firmware can)."""
    rows = {}
    for turn in (None, 1):
        defines = {"TURN": turn} if turn else None
        b, h, _ = await setup_dev(dut, {}, defines=defines)
        res = await turnaround_set(b, h, f"TURN {turn}")
        late = await late_flag(b)
        for k, v in res.items():
            rows.setdefault(k, {})[turn] = (min(v), max(v))
        dut._log.info(f"USBD TURN {turn or 'default'}: late flag {int(late)}")
    dut._log.info("USBD response delay in bit times (min..max over 5 token bodies), "
                  "shipped TURN | TURN=1 (firmware limit):")
    for k, v in rows.items():
        d, f = v[None], v[1]
        dut._log.info(f"USBD   {k:18s} {d[0]:5.2f}..{d[1]:5.2f} | {f[0]:5.2f}..{f[1]:5.2f}")
        assert 2.0 <= d[0] and d[1] <= 7.5, f"{k}: outside TIPD 2 .. TRSPIPD2 7.5"


@cocotb.test(timeout_time=150, timeout_unit="ms")
# usb_ls device: the flag marks an answer that started later than TURN, not a fault (docs/usb_ls.md); test_usb_dev_late_flag judges it
@late_on_purpose
async def test_usb_dev_enumeration(dut):
    """Bus reset, GET_DESCRIPTOR(device) with wLength 64 at address 0, SET_ADDRESS(7),
    GET_DESCRIPTOR(device) with wLength 18 at address 7. The USB host model runs the
    control transfers (8.5.3, retrying NAKed stages); a host-software coroutine reads
    the SETUP from HOLD over SPI and arms EP0 with descriptor packets in the frame
    buffer."""
    recs = [DEVICE_DESC[i:i + 8] for i in range(0, 18, 8)]
    fb, ptr = b"", []
    for r in recs + [b""]:
        ptr.append(0x20 + len(fb))
        fb += bytes([len(r)]) + r
    b, h, _ = await setup_dev(dut, {ADDR: 0x33 << 1, EPN: 0, EP0: NAK, EP0 + 2: NAK}, fb)
    log = []

    async def app():
        """Device software: answer GET_DESCRIPTOR(device) and SET_ADDRESS."""
        while True:
            st = (await peek(b, STAT))[0]
            if st & S_RST:
                await poke(b, STAT, 0)
                log.append("reset")
            if not (st & S_SETUP) or (await peek(b, EP0 + 2))[0] != NAK:
                await ClockCycles(dut.clk, 200)
                continue
            await poke(b, STAT, 0)
            req = await peek(b, HOLD, 8)
            log.append("setup " + bytes(req).hex())
            if req[:2] == [0x80, 6] and req[3] == 1:
                want = min(req[6] | req[7] << 8, 18)
                sent, i, pid = 0, 0, DATA1
                while sent < want:
                    await poke(b, EP0 + 1, ptr[i])
                    await poke(b, EP0 + 2, DATA1)  # status stage OUT
                    await poke(b, EP0, pid)
                    while (await peek(b, EP0))[0] == pid:
                        if (await peek(b, STAT))[0] & S_SETUP:
                            break
                        await ClockCycles(dut.clk, 100)
                    sent, i, pid = sent + len(recs[i]), i + 1, pid ^ DATA0 ^ DATA1
            elif req[:2] == [0, 5]:
                await poke(b, EP0 + 1, ptr[3])  # zero length DATA1 for the status stage
                await poke(b, EP0, DATA1)
                while (await peek(b, EP0))[0] == DATA1:
                    await ClockCycles(dut.clk, 100)
                await poke(b, ADDR, req[2] << 1)  # takes effect after the status stage (9.4.6)
                log.append(f"address {req[2]}")
            else:
                await poke(b, EP0, STALL)
                await poke(b, EP0 + 2, STALL)

    task = cocotb.start_soon(app())
    # bus reset (7.1.7.5): SE0 for 10 ms is long to simulate; the device may take any
    # SE0 over 2.5 us (TDETRST) as a reset, so 50 us is used here.
    h.drive(SE0)
    await Timer(50, unit="us")
    h.drive(J)
    await Timer(200, unit="us")

    async def control_read(addr, setup, length):
        tries = 0
        while True:  # Setup stage
            r = await h.transaction(SETUP, addr, 0, DATA0, setup)
            if kind(r) == "ACK":
                break
            tries += 1
            assert tries < 20, f"SETUP not taken: {kind(r)}"
        data, toggle = [], DATA1
        while len(data) < length:  # Data stage: IN until a short packet or length
            r = await h.transaction(IN, addr, 0)
            if kind(r) == "NAK":
                await Timer(20, unit="us")
                continue
            assert r and r["crc_ok"] and r["pid"] == toggle, (kind(r), r and r["packet"])
            data += r["payload"]
            toggle ^= DATA0 ^ DATA1
            if len(r["payload"]) < 8:
                break
        while True:  # Status stage: zero length DATA1 OUT
            r = await h.transaction(OUT, addr, 0, DATA1, [])
            if kind(r) == "ACK":
                return data
            assert kind(r) == "NAK", kind(r)
            await Timer(20, unit="us")

    async def control_nodata(addr, setup):
        r = await h.transaction(SETUP, addr, 0, DATA0, setup)
        assert kind(r) == "ACK", kind(r)
        while True:
            r = await h.transaction(IN, addr, 0)
            if kind(r) == "NAK":
                await Timer(20, unit="us")
                continue
            assert kind(r) == "DATA1" and r["crc_ok"] and r["payload"] == [], kind(r)
            return

    d1 = await control_read(0, [0x80, 6, 0, 1, 0, 0, 64, 0], 64)
    assert bytes(d1) == DEVICE_DESC, bytes(d1).hex()
    await control_nodata(0, [0, 5, 7, 0, 0, 0, 0, 0])
    await Timer(100, unit="us")  # SetAddress recovery (9.2.6.3) is 2 ms; the app is faster
    assert kind(await h.transaction(IN, 0, 0)) == "none", "old address no longer answers"
    d2 = await control_read(7, [0x80, 6, 0, 1, 0, 0, 18, 0], 18)
    assert bytes(d2) == DEVICE_DESC
    task.cancel()
    assert log[0] == "reset" and "address 7" in log, log
    dut._log.info(f"USBD enumeration: device descriptor read at address 0 and 7, "
                  f"SET_ADDRESS 7; device software saw: {log}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_usb_dev_reset_keepalive(dut):
    """Keep-alive (a low-speed EOP, Table 7-2 note 4, 11.8.4.1) sets STAT bit 6 and
    nothing else; SE0 of 2.5 us or more is a bus reset (TDETRST): ADDR = 0, STAT bit 7.
    Prints the SE0 length where the reset starts."""
    b, h, _ = await setup_dev(dut, {ADDR: 12 << 1, EP0: NAK, EP0 + 2: NAK})
    for i in range(3):  # keep-alives: SE0 two low-speed bit times, then J
        await h.send_states([SE0, SE0, J])
        await Timer(30, unit="us")
    assert (await peek(b, STAT))[0] == S_KA, hex((await peek(b, STAT))[0])
    assert (await peek(b, ADDR))[0] == 12 << 1
    assert kind(await h.transaction(IN, 12, 0)) == "NAK", "packets after keep-alives"
    thr = None
    for se0_ns in range(2000, 3301, 100):
        await poke(b, ADDR, 12 << 1)
        await poke(b, STAT, 0)
        h.drive(SE0)
        await Timer(se0_ns, unit="ns")
        h.drive(J)
        await Timer(10, unit="us")
        st = (await peek(b, STAT))[0]
        reset = bool(st & S_RST)
        assert reset == ((await peek(b, ADDR))[0] == 0)
        if se0_ns < 2500:
            assert not reset, f"SE0 {se0_ns} ns taken as reset"
        if reset and thr is None:
            thr = se0_ns
        if thr is not None:
            assert reset, f"SE0 {se0_ns} ns not a reset"
    assert thr is not None and thr <= 3000
    h.drive(SE0)  # a long reset
    await Timer(500, unit="us")
    h.drive(J)
    await Timer(10, unit="us")
    assert (await peek(b, ADDR))[0] == 0 and (await peek(b, STAT))[0] & S_RST
    assert kind(await h.transaction(IN, 0, 0)) == "NAK", "answers at address 0 after reset"
    dut._log.info(f"USBD keep-alive: STAT 0x40 only; reset from SE0 >= {thr} ns "
                  f"(2.0 us sweep start, 100 ns steps); 500 us reset OK")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_usb_dev_errors(dut):
    """Corrupted packets get no answer and set STAT (8.7.1, Table 8-8): token CRC5,
    data CRC16, PID check, bit stuffing, token length; an over-long packet does not
    write past the receive buffer."""
    mem = {ADDR: 3 << 1, EPN: 1, EP0: NAK, EP0 + 2: NAK, EPX: NAK, EPX + 2: DATA0}
    b, h, _ = await setup_dev(dut, mem)
    tok = token(IN, 3, 0)
    cases = []

    async def check(name, states, flag):
        await poke(b, STAT, 0)
        t = await h.send_states(states)
        r = await h.response(t)
        st = (await peek(b, STAT))[0]
        cases.append(f"{name}: {kind(r)}, STAT {st:#04x}")
        assert r is None and st == flag, cases[-1]

    await check("token CRC5 bit flipped", encode(tok[:2] + [tok[2] ^ 0x08]), S_CRC)
    await check("PID check field wrong", encode([0x79] + tok[1:]), S_BAD)
    await check("token 4 bytes", encode(tok + [0]), S_BAD)
    # OUT then a DATA0 with a CRC16 error: no handshake, the endpoint stays armed
    bad = data_packet(DATA0, [1, 2, 3])
    bad[-1] ^= 0x40
    await poke(b, STAT, 0)
    await h.send(token(OUT, 3, 1))
    t = await h.send(bad)
    r = await h.response(t)
    st = (await peek(b, STAT))[0]
    cases.append(f"DATA CRC16 bit flipped: {kind(r)}, STAT {st:#04x}")
    assert r is None and st == S_CRC and (await peek(b, EPX + 2))[0] == DATA0, cases[-1]
    # seven 1s without a stuffed bit (7.1.9.1), once with the run in J, once in K:
    # drop the first stuffed transition and invert the rest, so the later bits stay
    # valid NRZI
    flip = {J: K, K: J, SE0: SE0}
    for payload in ([0xFF, 0xFF], [0xFE, 0xFF, 0xFF]):
        states = encode(data_packet(DATA0, payload))
        prev, ones, cut = J, 0, None
        for i, s in enumerate(states[:-3]):
            ones = ones + 1 if s == prev else 0
            if ones == 6:
                cut = i + 1
                break
            prev = s
        await poke(b, STAT, 0)
        await h.send(token(OUT, 3, 1))
        t = await h.send_states(states[:cut] + [flip[s] for s in states[cut + 1:-3]]
                                + states[-3:])
        r = await h.response(t)
        st = (await peek(b, STAT))[0]
        cases.append(f"bit stuffing error, seven 1s in {states[cut - 1]}: {kind(r)}, "
                     f"STAT {st:#04x}")
        assert r is None and st & (S_BAD | S_CRC) and not st & S_RST, cases[-1]
        assert (await peek(b, ADDR))[0] == 3 << 1 and (await peek(b, EPX + 2))[0] == DATA0
    # babble: a 24 byte DATA packet after an armed OUT, settings must survive
    await poke(b, STAT, 0)
    await h.send(token(OUT, 3, 1))
    t = await h.send(data_packet(DATA0, list(range(0x40, 0x40 + 22))))
    r = await h.response(t)
    mem_now = await peek(b, ADDR, 9)
    cases.append(f"24 byte DATA: {kind(r)}, STAT {(await peek(b, STAT))[0]:#04x}")
    assert r is None or kind(r) != "ACK", cases[-1]
    assert mem_now[:2] == [3 << 1, 1] and mem_now[3:] == [NAK, 0, NAK, NAK, 0, DATA0], mem_now
    assert kind(await h.transaction(IN, 3, 0)) == "NAK", "still answers"
    for c in cases:
        dut._log.info(f"USBD error case {c}")


def crc16_reg(data, reg=0xFFFF):
    """CRC-16/USB register (reflected 0xA001, no final inversion) after `data`. A packet
    with a good CRC16 leaves 0xB001."""
    for byte in data:
        reg ^= byte
        for _ in range(8):
            reg = (reg >> 1) ^ (0xA001 if reg & 1 else 0)
    return reg


@cocotb.test(timeout_time=120, timeout_unit="ms")
# usb_ls device: the flag marks an answer that started later than TURN, not a fault (docs/usb_ls.md); test_usb_dev_late_flag judges it
@late_on_purpose
async def test_usb_dev_late_flag(dut):
    """The late flag (an answer started later than TURN) for each kind of answer, one
    load per case because the flag is sticky: handshakes and ACKs of OUT data up to the
    longest packet keep it 0; DATA answers set it from the length docs/usb_ls.md gives.
    Then the case tools/petime.py pointed at (docs/petime.md): the CRC16 loop of a DATA
    packet runs once per byte the packet is longer than its PID, so an over-long packet
    whose first ten bytes are chosen to make the CRC16 over the receive buffer and the
    settings behind it come out right was ACKed, and late (7.8 bit times at 25 bytes).
    A DATA packet must have 3 to 11 bytes; any other length gets no answer."""
    mem = {ADDR: 3 << 1, EPN: 1, EP0: NAK, EP0 + 2: NAK, EPX: NAK, EPX + 2: DATA0}
    rows = []

    async def case(name, run):
        b, h, _ = await setup_dev(dut, mem)
        r = await run(b, h)
        late = await late_flag(b)
        rows.append((name, kind(r), None if r is None else round(r["ipd_bits"], 2), int(late)))
        return b, r, late

    for name, run in (
            ("NAK to IN", lambda b, h: h.transaction(IN, 3, 0)),
            ("NAK to OUT, 8 bytes", lambda b, h: h.transaction(OUT, 3, 0, DATA0, list(range(8)))),
            ("ACK to OUT, 0 bytes", lambda b, h: h.transaction(OUT, 3, 1, DATA0, [])),
            ("ACK to OUT, 8 bytes", lambda b, h: h.transaction(OUT, 3, 1, DATA0, [0xFF, 0, 0x55, 0xAA, 1, 2, 4, 8])),
            ("ACK to SETUP", lambda b, h: h.transaction(SETUP, 3, 0, DATA0, [0x80, 6, 0, 1, 0, 0, 18, 0]))):
        _, r, late = await case(name, run)
        assert r is not None and not late, f"{name}: {rows[-1]}"
    first_late = None
    for n in range(9):
        async def data_in(b, h, n=n):
            await b.xfer([0x01, 0])
            await b.xfer([0x40, 0, n] + [0x11 * (i + 1) for i in range(n)] + [0] * ((n + 1) & 1))
            await b.xfer([0x01, 1])
            await h.wait_bits(4)
            await poke(b, EPX + 1, 0x20)
            await poke(b, EPX, DATA1)
            return await h.transaction(IN, 3, 1)
        _, r, late = await case(f"DATA {n} bytes to IN", data_in)
        assert kind(r) == "DATA1" and r["crc_ok"] and list(r["payload"]) == [0x11 * (i + 1) for i in range(n)], rows[-1]
        assert 2.0 <= r["ipd_bits"] <= 7.5, rows[-1]
        if late and first_late is None:
            first_late = n
        assert bool(late) == (n >= 3), f"DATA answers are late from 3 bytes on (docs/usb_ls.md): {rows[-1]}"
    # An over-long DATA0 after an armed OUT: 11 + k bytes on the wire. The receive buffer
    # holds the first 11 (PSLOT to PSLOT + 10); bytes 9 and 10 are chosen so that the CRC16
    # over PSLOT + 1 .. PSLOT + 10 + k (ten received bytes, then ADDR, EPN, STAT, the
    # endpoint states and what follows) is good.
    over = {}
    for k in (1, 9, 14, 40):
        async def overlong(b, h, k=k):
            await b.xfer([0x01, 0])
            await b.xfer([0x40, 0] + [0] * 64)      # addresses 0x20 on are the frame buffer
            await b.xfer([0x01, 1])
            await h.wait_bits(4)
            await poke(b, STAT, 0)
            tail = (await peek(b, PSLOT + 11, min(k, 9)) + [0] * k)[:k]
            head = [0x40 + i for i in range(8)]
            reg = crc16_reg(head)
            fix = next((x, y) for x in range(256) for y in range(256)
                       if crc16_reg([x, y] + tail, reg) == 0xB001)
            await h.send(token(OUT, 3, 1))
            t = await h.send_states(encode([DATA0] + head + list(fix) + [0x5A] * k))
            return await h.response(t)
        b, r, late = await case(f"over-long DATA0, {11 + k} bytes, CRC16 made good", overlong)
        over[k] = (kind(r), None if r is None else round(r["ipd_bits"], 2), int(late),
                   (await peek(b, STAT))[0], (await peek(b, EPX + 2))[0])
        assert over[k] == ("none", None, 0, S_BAD, DATA0), \
            f"over-long DATA0 of {11 + k} bytes (answer, bit times, late, STAT, OUT state): {over[k]}"
    for short in ([DATA0], [DATA0, 0x00]):
        async def too_short(b, h, short=short):
            await poke(b, STAT, 0)
            await h.send(token(OUT, 3, 1))
            return await h.response(await h.send_states(encode(short)))
        b, r, late = await case(f"DATA0 of {len(short)} byte(s)", too_short)
        assert (kind(r), int(late), (await peek(b, STAT))[0], (await peek(b, EPX + 2))[0]) == \
            ("none", 0, S_BAD, DATA0), rows[-1]
    for row in rows:
        dut._log.info(f"USBD late flag: {row[0]}: answer {row[1]}, {row[2]} bit times, late flag {row[3]}")
    dut._log.info(f"USBD late flag: DATA answers set it from {first_late} bytes on; over-long packets "
                  f"(answer, bit times, late, STAT, OUT state) {over}")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_usb_dev_rx_margin(dut):
    """Host data rate offset (7.1.11 TLDRATE +-1.5 %) and uniform edge jitter per edge
    (an interval then moves by up to twice that; a device receiver must take +-75 ns to
    the next transition, TDJR1, and +-45 ns over two, TDJR2, Table 7-10). OUT DATA with
    8 x 0xFF (stuffed bits) and a mixed pattern to an armed endpoint, token to data gap
    of 2 bit times (TIPD). Spec points asserted, the wider sweep printed."""
    def outcome_key(jit, rate):
        return f"{rate * 100:+.1f}%"

    async def point(jit, rate, seed):
        b, h, _ = await setup_dev(dut, {ADDR: 4 << 1, EPN: 2, EP0: NAK, EP0 + 2: NAK,
                                        EPX: NAK, EPX + 2: DATA0},
                                  rate=rate, jitter_ns=jit, seed=seed, gap_bits=2.0)
        good = True
        for i, payload in enumerate(([0xFF] * 8, [0x7E, 0xFC, 0x3F, 0x00, 0x80, 0x01, 0xFE,
                                                    0xFF])):
            pid = DATA1 if i else DATA0
            await poke(b, EPX + 2, pid)
            r = await h.transaction(OUT, 4, 2, pid, payload)
            good &= kind(r) == "ACK" and (await peek(b, PSLOT, 9)) == [0] + payload
        return good

    for jit in (0, 40, 75):
        for rate in (-0.015, 0.015):
            for seed in range(3):
                assert await point(jit, rate, 100 * seed + jit), \
                    f"spec point jitter {jit} ns rate {rate} seed {seed}"
    dut._log.info("USBD RX spec points: +-1.5 % with 0, 40, 75 ns per-edge jitter, "
                  "3 seeds each: OK")
    sweep = {0: (-0.06, -0.045, -0.03, 0.03, 0.045, 0.06), 75: (-0.045, -0.03, 0.03, 0.045),
             100: (-0.03, -0.015, 0.015, 0.03), 150: (-0.015, 0.015)}
    for jit, rates in sweep.items():
        res = []
        for rate in rates:
            res.append(f"{outcome_key(jit, rate)}:"
                       f"{'ok' if await point(jit, rate, 7 + jit) else 'FAIL'}")
        dut._log.info(f"USBD RX sweep jitter +-{jit} ns: " + " ".join(res))
