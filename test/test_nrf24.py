# nRF24L01+ Product Specification v1.0 으로 쓴 독립 MCU 모델과 장치 모델로 nrf24.pe(장치)와 nrf24_drv.pe(driver)의 SPI 명령, register, FIFO, CE/IRQ 시간을 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/nrf24.md), COCOTB_TEST_MODULES=test_nrf24;
NRF_FW and NRFD_FW select other firmware files (controls).

Both models are written from the Nordic nRF24L01+ Product Specification v1.0 (September
2008), not from the firmware:
- 8.3.1 and Table 20: every command starts with a CSN fall; STATUS is shifted out on MISO
  while the command byte goes in; command MSBit first, data LSByte first with MSBit first
  in each byte. R_REGISTER 000AAAAA, W_REGISTER 001AAAAA (1 to 5 bytes), R_RX_PAYLOAD
  61h (payload deleted after it is read), W_TX_PAYLOAD A0h, FLUSH_TX E1h, FLUSH_RX E2h,
  REUSE_TX_PL E3h, NOP FFh. A multi-byte register written with fewer bytes keeps its
  unwritten MSBytes. W_REGISTER only in power down or standby (CE low).
- 8.3.2, Figures 26 to 28 and Table 22: SPI mode 0 (data taken at the SCK rise, changed
  after the fall); Tcwh, CSN inactive time, 50 ns; MISO high Z after CSN rises (Tcdz).
- 9.1 Table 28: reset values (CONFIG 08h, EN_AA 3Fh, EN_RXADDR 03h, SETUP_AW 03h,
  SETUP_RETR 03h, RF_CH 02h, RF_SETUP 0Eh, STATUS 0Eh, RX_ADDR_P0 E7E7E7E7E7h,
  RX_ADDR_P1 C2C2C2C2C2h, RX_ADDR_P2..P5 C3h..C6h, TX_ADDR E7E7E7E7E7h, FIFO_STATUS 11h);
  STATUS bits RX_DR 6, TX_DS 5, MAX_RT 4 (write 1 to clear), RX_P_NO 3:1 (111 empty),
  TX_FULL 0; OBSERVE_TX PLOS_CNT 7:4 (reset by writing RF_CH), ARC_CNT 3:0; FIFO_STATUS
  TX_REUSE 6, TX_FULL 5, TX_EMPTY 4, RX_FULL 1, RX_EMPTY 0; CONFIG MASK_RX_DR 6,
  MASK_TX_DS 5, MASK_MAX_RT 4, PWR_UP 1, PRIM_RX 0.
- 8.5: IRQ active low while a STATUS flag is set and not masked.
- 6.1.5, 6.1.6 Table 15, 6.1.7 Table 16: TX needs PWR_UP 1, PRIM_RX 0, a payload and a CE
  high pulse of at least 10 us (Thce); standby to TX/RX takes 130 us (Tstby2a); CE goes
  high at least Tpd2stby (1.5 ms, up to 4.5 ms with an Ls = 90 mH crystal) after PWR_UP;
  Tpece2csn 4 us from a CE rise to a CSN fall. 5.7 Table 14: TPOR up to 100 ms.
- 7.4.2 and Appendix A: ARD from the end of a packet to its retransmission, in steps of
  250 us; up to ARC retransmissions, then MAX_RT with the payload kept in the TX FIFO;
  ARC_CNT counts the retransmissions of the current packet, PLOS_CNT the MAX_RT events.
  RX: the pipe must be enabled in EN_RXADDR, RX_PW_Px set; listening 130 us after CE.
The way the host plays the air ([len, payload] out, a verdict byte back; [pipe, len,
payload] in, a verdict byte back), the pins and the data memory addresses are taken
from the firmware headers. Results are printed as 'NRF ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, First, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
DEV_FW = os.environ.get("NRF_FW", os.path.join(FW_DIR, "nrf24.pe"))
DRV_FW = os.environ.get("NRFD_FW", os.path.join(FW_DIR, "nrf24_drv.pe"))
SCK, MOSI, MISO, CSN, CE, IRQ = 2, 3, 4, 5, 6, 7
# nrf24.pe counters
C_TX, C_RX, C_DROP, C_SHORT = 0x11, 0x12, 0x13, 0x14
# nrf24_drv.pe settings and results
D_HP, D_CH, D_RETR, D_PW, D_POR, D_TO, D_RES, D_ST = range(8)
D_ST1, D_ST2, D_CFG, D_OBS, D_FIFO = range(9, 14)
D_ADDR, DTX, DRX = 0x10, 0xA0, 0xB0

RESET = {0x00: [0x08], 0x01: [0x3F], 0x02: [0x03], 0x03: [0x03], 0x04: [0x03], 0x05: [0x02],
         0x06: [0x0E], 0x07: [0x0E], 0x08: [0x00], 0x09: [0x00], 0x0A: [0xE7] * 5,
         0x0B: [0xC2] * 5, 0x0C: [0xC3], 0x0D: [0xC4], 0x0E: [0xC5], 0x0F: [0xC6],
         0x10: [0xE7] * 5, 0x11: [0], 0x12: [0], 0x13: [0], 0x14: [0], 0x15: [0], 0x16: [0],
         0x17: [0x11], 0x1C: [0], 0x1D: [0]}
MULTI = (0x0A, 0x0B, 0x10)


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


def us(clocks):
    return clocks / 50


# ---------------------------------------------------------------- MCU model (device tests)
class Mcu:
    """SPI master, mode 0, from 8.3: CSN low, then MOSI set while SCK is low, MISO taken at
    the rise. CSN to first rise `setup_us`."""

    def __init__(self, b, khz=500, setup_us=2.0):
        self.b, self.half = b, round(1e9 / khz / 2)
        self.setup = round(setup_us * 1e6)
        b.drive(SCK, 0)
        b.drive(MOSI, 0)
        b.drive(CSN, 1)
        b.drive(CE, 0)
        self.miso, self.sck, self.csn = Edges(b, MISO), Edges(b, SCK), Edges(b, CSN)
        self.rises = []

    async def xfer(self, cmd, data=(), n=None):
        """Command byte and data bytes (or n bytes of FFh); returns (STATUS, bytes)."""
        out = [cmd] + (list(data) if n is None else [0xFF] * n)
        self.b.drive(CSN, 0)
        await Timer(self.setup - self.half, unit="ps")
        rx = []
        for v in out:
            got = 0
            for i in range(7, -1, -1):
                self.b.drive(MOSI, v >> i & 1)
                await Timer(self.half, unit="ps")
                got = got << 1 | self.b.level(MISO)
                self.rises.append(now_clk())
                self.b.drive(SCK, 1)
                await Timer(self.half, unit="ps")
                self.b.drive(SCK, 0)
            rx.append(got)
        await Timer(self.half, unit="ps")
        self.b.drive(CSN, 1)
        await Timer(3, unit="us")
        return rx[0], rx[1:]

    async def rreg(self, a, n=1):
        return await self.xfer(a, n=n)

    async def wreg(self, a, data):
        return await self.xfer(0x20 | a, data)

    def timing(self):
        """Every MISO change while CSN is low falls in an SCK low phase (mode 0); returns
        the shortest time from a MISO change to the next SCK rise (clocks)."""
        bad = [c for c, _ in self.miso.ev if self.csn.level_at(c) == 0 and self.sck.level_at(c) == 1]
        assert not bad, f"MISO changed while SCK high at {bad[:3]}"
        period = round(2 * self.half / 20000)
        worst, j = None, 0
        for c, _ in self.miso.ev:
            while j < len(self.rises) and self.rises[j] < c:
                j += 1
            if j < len(self.rises) and self.rises[j] - c < period:
                d = self.rises[j] - c
                worst = d if worst is None else min(worst, d)
        return worst


async def boot_dev(dut):
    b = Bench(dut)
    await b.start()
    words, _ = await load(b, text(DEV_FW), 1)
    await Timer(100, unit="us")                # power on reset (TPOR, Table 14); the firmware needs about 15 us
    return b, len(words)


def status(flags=0, pipe=7, tx_full=0):
    return flags | pipe << 1 | tx_full


async def miso_driven(b):
    return int(b.dut.uio_oe.value) >> MISO & 1


# ---------------------------------------------------------------- tests: device
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_nrf_dev_registers(dut):
    """Reset values of Table 28 through R_REGISTER (five bytes for the address registers),
    STATUS with every command byte, W_REGISTER round trips, a one-byte write to a five-
    byte register, writes to read-only registers ignored, MISO released with CSN high,
    MISO changed only while SCK is low."""
    b, words = await boot_dev(dut)
    m = Mcu(b)
    assert await miso_driven(b) == 0, "MISO driven while CSN high"
    bad = []
    for a, val in RESET.items():
        st, got = await m.rreg(a, len(val))
        if st != 0x0E:
            bad.append(f"STATUS {st:#x} with R_REGISTER {a:#x}")
        if got != val:
            bad.append(f"reg {a:02x} {got} != {val}")
    assert not bad, bad
    # round trips
    await m.wreg(0x05, [0x4C])
    await m.wreg(0x0B, [0x11, 0x22, 0x33, 0x44, 0x55])
    await m.wreg(0x10, [0xA1, 0xA2, 0xA3, 0xA4, 0xA5])
    await m.wreg(0x0A, [0x99])                                  # LSByte only
    await m.wreg(0x0F, [0x7E])
    await m.wreg(0x12, [0x20])
    await m.wreg(0x1D, [0x04])
    for a in (0x08, 0x09, 0x17):                                # read-only
        await m.wreg(a, [0x5A])
    exp = {0x05: [0x4C], 0x0B: [0x11, 0x22, 0x33, 0x44, 0x55], 0x10: [0xA1, 0xA2, 0xA3, 0xA4, 0xA5],
           0x0A: [0x99, 0xE7, 0xE7, 0xE7, 0xE7], 0x0F: [0x7E], 0x12: [0x20], 0x1D: [0x04],
           0x08: [0], 0x09: [0], 0x17: [0x11], 0x07: [0x0E]}
    for a, val in exp.items():
        st, got = await m.rreg(a, len(val))
        assert got == val, f"after writes reg {a:02x} {got} != {val}"
    st, _ = await m.xfer(0xFF)
    assert st == 0x0E, f"NOP STATUS {st:#x}"
    assert await miso_driven(b) == 0
    setup = m.timing()
    assert setup is not None and setup > 0, "MISO changed while SCK high or at the rise"
    assert await late(b) == (0, 0)
    dut._log.info(f"NRF device registers: {len(RESET)} reset values of Table 28 right (five bytes for 0Ah, 0Bh, 10h), "
                  f"STATUS 0Eh with every command; round trips right, one-byte write to RX_ADDR_P0 kept the four "
                  f"MSBytes, writes to 08h, 09h, 17h ignored; MISO released while CSN high; at 500 kHz every MISO "
                  f"change in an SCK low phase, at least {setup} clocks ({us(setup):.2f} us) before the next rise; "
                  f"words {words}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_nrf_dev_tx(dut):
    """PTX: two payloads fill the TX FIFO (TX_FULL), a third is ignored; a 5 us CE pulse
    sends nothing; a 15 us pulse sends one payload 130 us after CE rose; ACK -> TX_DS and
    IRQ; MASK_TX_DS; lost packets retransmitted ARD apart, ARC = 2 -> MAX_RT with
    ARC_CNT 2 and PLOS_CNT 1, payload kept; RF_CH clears PLOS_CNT; REUSE_TX_PL; FLUSH_TX."""
    b, _ = await boot_dev(dut)
    m = Mcu(b)
    h = Host(b)
    irq = Edges(b, IRQ)
    ce = Edges(b, CE)
    await m.wreg(0x00, [0x0A])                 # PWR_UP, EN_CRC, PTX
    await m.wreg(0x01, [0x00])                 # no auto ACK
    p1, p2, p3 = [0x11, 0x22, 0x33], [0x44] * 32, [0x55]
    await m.xfer(0xA0, p1)
    st, _ = await m.xfer(0xA0, p2)
    st, _ = await m.xfer(0xA0, p3)             # full: ignored
    assert st == 0x0F, f"STATUS with two payloads {st:#x} (TX_FULL)"
    _, fs = await m.rreg(0x17)
    assert fs == [0x20 | 0x01], f"FIFO_STATUS {fs}"
    # a CE pulse of 5 us: nothing sent
    b.drive(CE, 1)
    await Timer(5, unit="us")
    b.drive(CE, 0)
    await Timer(300, unit="us")
    assert h.got == [], f"sent after a 5 us CE pulse: {h.got}"
    assert (await h.mem(C_SHORT))[0] == 1
    # 15 us pulse
    t_ce = now_clk()
    b.drive(CE, 1)
    await Timer(15, unit="us")
    b.drive(CE, 0)
    await h.wait_got(4, 2000)
    assert h.got[:4] == [3] + p1, f"air packet {h.got}"
    del h.got[:4]
    falls = [c for c, v in irq.ev if v == 0 and c > t_ce]
    assert falls, "no IRQ after the transmission"
    dt = falls[0] - t_ce
    assert 6500 <= dt <= 6900, f"CE rise to TX_DS IRQ {dt} clocks"
    st, _ = await m.xfer(0xFF)
    assert st == status(0x20, 7, 0), f"STATUS after TX {st:#x}"
    await m.wreg(0x07, [0x20])
    t_clr = m.csn.ev[-1][0]
    await Timer(10, unit="us")
    rises = [c for c, v in irq.ev if v == 1 and c > t_clr]
    assert rises, "IRQ still low after TX_DS cleared"
    irq_off = rises[0] - t_clr
    # MASK_TX_DS: the next packet sets TX_DS without IRQ
    await m.wreg(0x00, [0x2A])
    b.drive(CE, 1)
    await Timer(15, unit="us")
    b.drive(CE, 0)
    await h.wait_got(33, 3000)
    assert h.got[:33] == [32] + p2
    del h.got[:33]
    await Timer(50, unit="us")
    st, _ = await m.xfer(0xFF)
    assert st & 0x20 and st & 0x10 == 0 and int(b.line(IRQ).value) == 1, f"masked TX_DS {st:#x}"
    _, fs = await m.rreg(0x17)
    assert fs == [0x11], f"FIFO empty after two packets: {fs}"
    await m.wreg(0x07, [0x70])
    # auto ACK with losses: ARD 500 us, ARC 2
    await m.wreg(0x00, [0x0A])
    await m.wreg(0x01, [0x01])
    await m.wreg(0x04, [0x12])
    await m.xfer(0xA0, [0xC0, 0xC1])
    b.drive(CE, 1)
    await Timer(15, unit="us")
    b.drive(CE, 0)
    seen, sent = [], []
    for k in range(3):
        await h.wait_got(3, 5000)
        seen.append(get_sim_time("us"))
        assert h.got[:3] == [2, 0xC0, 0xC1], f"retransmission {k}: {h.got}"
        del h.got[:3]
        await h.xfer([0x20, 0])                # lost
        sent.append(get_sim_time("us"))
    while int(b.line(IRQ).value):
        await ClockCycles(dut.clk, 10)
    gaps = [round(t2 - t1, 1) for t1, t2 in zip(sent, seen[1:])]
    assert all(500 <= g <= 545 for g in gaps), f"lost verdict to retransmission {gaps} us for ARD 500 us"
    st, _ = await m.xfer(0xFF)
    assert st == status(0x10, 7, 0), f"STATUS after MAX_RT {st:#x}"
    _, obs = await m.rreg(0x08)
    assert obs == [0x12], f"OBSERVE_TX {obs} (PLOS 1, ARC_CNT 2)"
    _, fs = await m.rreg(0x17)
    assert fs == [0x01], f"payload kept after MAX_RT: FIFO_STATUS {fs}"
    # no transmission while MAX_RT is set
    b.drive(CE, 1)
    await Timer(15, unit="us")
    b.drive(CE, 0)
    await Timer(300, unit="us")
    assert h.got == [], "sent with MAX_RT set"
    await m.wreg(0x07, [0x10])
    await m.wreg(0x05, [0x10])                 # RF_CH: PLOS_CNT reset
    _, obs = await m.rreg(0x08)
    assert obs[0] >> 4 == 0, f"PLOS after RF_CH write {obs}"
    # REUSE_TX_PL: the payload (still in the FIFO) goes out twice
    await m.xfer(0xE3)
    _, fs = await m.rreg(0x17)
    assert fs == [0x41], f"FIFO_STATUS with TX_REUSE {fs}"
    for k in range(2):
        b.drive(CE, 1)
        await Timer(15, unit="us")
        b.drive(CE, 0)
        await h.wait_got(3, 5000)
        assert h.got[:3] == [2, 0xC0, 0xC1]
        del h.got[:3]
        h.out.append(1)                        # ACK
        while int(b.line(IRQ).value):
            await ClockCycles(dut.clk, 10)
        _, obs = await m.rreg(0x08)
        assert obs == [0x00], f"ARC_CNT of a new transaction {obs}"
        await m.wreg(0x07, [0x20])
    _, fs = await m.rreg(0x17)
    assert fs == [0x41], f"reused payload kept {fs}"
    await m.xfer(0xE1)
    _, fs = await m.rreg(0x17)
    assert fs == [0x11], f"after FLUSH_TX {fs}"
    pulses = [round(us(e - s), 2) for s, e in ce.pulses(1)]
    cnt = await h.mem(C_TX, 4)
    assert cnt == [7, 0, 0, 1], f"counters {cnt}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"NRF device TX: CE rise to TX_DS IRQ {dt} clocks ({us(dt):.2f} us, Tstby2a 130 us); 5 us CE pulse "
                  f"ignored and counted; two-level FIFO with TX_FULL; MASK_TX_DS kept IRQ high; retransmissions "
                  f"{gaps} us after the lost verdict (ARD 500 us), IRQ high {irq_off} clocks after the CSN rise of the STATUS write, MAX_RT with OBSERVE_TX 12h and the payload kept; RF_CH cleared "
                  f"PLOS_CNT; REUSE_TX_PL sent the payload twice, ARC_CNT 0 each; CE pulses {pulses} us; "
                  f"counters {cnt}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_nrf_dev_rx(dut):
    """PRX: a packet within 130 us of CE rising is not received; pipes 0 and 1 stored with
    RX_DR, IRQ and RX_P_NO; a third packet with the FIFO full is dropped; wrong length and
    a disabled pipe dropped; R_RX_PAYLOAD pops; MASK_RX_DR; FLUSH_RX; CE low stops
    listening."""
    b, _ = await boot_dev(dut)
    m = Mcu(b)
    h = Host(b)
    await m.wreg(0x00, [0x0B])                 # PWR_UP, PRIM_RX
    await m.wreg(0x11, [4])
    await m.wreg(0x12, [2])
    pa, pb = [0xDE, 0xAD, 0xBE, 0xEF], [0x5A, 0xA5]
    window = []
    for wait_us, verdict in ((105, 0), (135, 1)):
        b.drive(CE, 0)
        await Timer(10, unit="us")
        b.drive(CE, 1)
        t0 = get_sim_time("us")
        await Timer(wait_us, unit="us")
        await h.xfer([0x20, 0])                # the pipe byte starts the packet
        window.append(round(get_sim_time("us") - t0, 1))
        h.out += [4] + pa
        await h.wait_got(1, 500)
        assert h.got == [verdict], f"packet {window[-1]} us after CE rose: verdict {h.got}"
        h.got.clear()
    early, late_ok = window
    while int(b.line(IRQ).value):
        await ClockCycles(dut.clk, 10)
    st, _ = await m.xfer(0xFF)
    assert st == status(0x40, 0, 0), f"STATUS after pipe 0 {st:#x}"
    h.out += [1, 2] + pb
    await h.wait_got(1, 500)
    h.out += [1, 2, 9, 9]                      # FIFO full
    await h.wait_got(2, 500)
    h.out += [0, 3, 7, 7, 7]                   # wrong length (FIFO full anyway)
    await h.wait_got(3, 500)
    assert h.got == [1, 0, 0], f"verdicts {h.got}"
    h.got.clear()
    _, fs = await m.rreg(0x17)
    assert fs == [0x12], f"FIFO_STATUS with two payloads {fs}"
    st, got = await m.xfer(0x61, n=4)
    assert got == pa and st == status(0x40, 0, 0), f"first payload {got} {st:#x}"
    st, got = await m.xfer(0x61, n=2)
    assert got == pb and st == status(0x40, 1, 0), f"second payload {got} STATUS {st:#x} (RX_P_NO 1)"
    await m.wreg(0x07, [0x40])
    st, _ = await m.xfer(0xFF)
    assert st == 0x0E and int(b.line(IRQ).value) == 1, f"empty STATUS {st:#x}"
    h.out += [2, 4, 1, 1, 1, 1]                # pipe 2 not enabled
    h.out += [0, 5, 1, 1, 1, 1, 1]             # wrong length
    await h.wait_got(2, 500)
    assert h.got == [0, 0]
    h.got.clear()
    await m.wreg(0x00, [0x4B])                 # MASK_RX_DR
    h.out += [0, 4] + pa
    await h.wait_got(1, 500)
    assert h.got == [1]
    h.got.clear()
    st, _ = await m.xfer(0xFF)
    assert st == status(0x40, 0, 0) and int(b.line(IRQ).value) == 1, "masked RX_DR"
    await m.xfer(0xE2)
    _, fs = await m.rreg(0x17)
    assert fs == [0x11], f"after FLUSH_RX {fs}"
    b.drive(CE, 0)
    await Timer(5, unit="us")
    h.out += [0, 4] + pa
    await h.wait_got(1, 500)
    assert h.got == [0], "received with CE low"
    cnt = await h.mem(C_TX, 3)
    assert cnt == [0, 3, 6], f"counters {cnt}"
    await h.stop()
    dut._log.info(f"NRF device RX: packet {early} us after CE rose not received, {late_ok} us after received "
                  f"(Tstby2a 130 us); pipes 0 and 1 "
                  f"stored with RX_P_NO 0 then 1; FIFO full, wrong length, disabled pipe, CE low dropped; MASK_RX_DR "
                  f"kept IRQ high; FLUSH_RX; counters {cnt}")


# ---------------------------------------------------------------- device model (driver tests)
class Device:
    """nRF24L01+ seen by the MCU, from 8.3, 9.1, 6.1 and 7.4; records every command with
    the CE level and the timing the MCU must keep."""

    def __init__(self, b, tx_result="ack", rx_payload=None, rx_after_us=300):
        self.b, self.dut = b, b.dut
        self.reg = {a: list(v) for a, v in RESET.items()}
        self.flags = 0
        self.txf, self.rxf = [], []
        self.tx_result, self.rx_payload, self.rx_after = tx_result, rx_payload, rx_after_us
        self.log = []                       # (clock, command, data, CE level)
        self.ce_rise, self.ce_pulses, self.csn_falls, self.csn_rises = [], [], [], []
        self.mosi_bad, self.pwrup_at = [], None
        self.sent = []
        b.drive(MISO, None)
        b.drive(IRQ, 1)
        cocotb.start_soon(self._spi())
        cocotb.start_soon(self._ce())
        cocotb.start_soon(self._mosi())

    def status(self):
        pipe = self.rxf[0][0] if self.rxf else 7
        return self.flags | pipe << 1 | (1 if len(self.txf) >= 3 else 0)

    def irq(self):
        on = self.flags & ~self.reg[0][0] & 0x70
        self.b.drive(IRQ, 0 if on else 1)

    async def _mosi(self):
        sck, mosi = self.b.line(SCK), self.b.line(MOSI)
        while True:
            await mosi.value_change
            if int(sck.value) and not self.b.level(CSN):
                self.mosi_bad.append(now_clk())

    async def _ce(self):
        ce = self.b.line(CE)
        while True:
            await RisingEdge(ce)
            t = now_clk()
            self.ce_rise.append(t)
            await FallingEdge(ce)
            self.ce_pulses.append((t, now_clk()))

    async def _air(self):
        """CE high in PTX with a payload: Tstby2a, then the result; PRX: a payload."""
        cfg = self.reg[0][0]
        if cfg & 1:
            await Timer(self.rx_after, unit="us")
            if self.rx_payload is not None and self.b.level(CE):
                self.rxf.append((0, list(self.rx_payload)))
                self.flags |= 0x40
                self.irq()
            return
        await Timer(130, unit="us")
        if not self.txf:
            return
        self.sent.append(list(self.txf[0]))
        if self.tx_result == "ack":
            self.txf.pop(0)
            self.flags |= 0x20
            self.reg[8] = [0]
        elif self.tx_result == "maxrt":
            self.flags |= 0x10
            arc = self.reg[4][0] & 15
            self.reg[8] = [min(15, (self.reg[8][0] >> 4) + 1) << 4 | arc]
        else:
            return
        self.irq()

    async def _spi(self):
        b = self.b
        sck, csn = b.line(SCK), b.line(CSN)
        while True:
            await FallingEdge(csn)
            t = now_clk()
            self.csn_falls.append(t)
            out = [self.status()]
            bits, inb, got, nbits = [], 0, [], 0
            obyte, obit = out[0], 7
            b.drive(MISO, obyte >> 7 & 1)
            cmd = None
            while True:
                trig = await First(RisingEdge(sck), RisingEdge(csn))
                if trig is not None and int(csn.value):
                    break
                inb = inb << 1 | b.level(MOSI)
                nbits += 1
                if nbits % 8 == 0:
                    got.append(inb & 0xFF)
                    inb = 0
                    if len(got) == 1:
                        cmd = got[0]
                        self.data_out = self.read_data(cmd)
                trig = await First(FallingEdge(sck), RisingEdge(csn))
                if int(csn.value):
                    break
                k = nbits // 8
                obit = 7 - nbits % 8
                v = out[0] if k == 0 else (self.data_out[k - 1] if k - 1 < len(self.data_out) else 0)
                b.drive(MISO, v >> obit & 1)
            self.csn_rises.append(now_clk())
            b.drive(MISO, None)
            if got:
                self.command(got[0], got[1:], t)

    def read_data(self, cmd):
        if cmd & 0xE0 == 0x00:
            return self.reg.get(cmd & 0x1F, [0])
        if cmd == 0x61 and self.rxf:
            return self.rxf[0][1]
        return []

    def command(self, cmd, data, t):
        ce = self.b.level(CE)
        self.log.append((t, cmd, list(data), ce))
        if cmd & 0xE0 == 0x20 and data:
            a = cmd & 0x1F
            if a == 7:
                self.flags &= ~(data[0] & 0x70)
            elif a not in (8, 9, 0x17):
                cur = self.reg.get(a, [0])
                self.reg[a] = list(data[:len(cur)]) + cur[len(data):]
                if a == 0 and data[0] & 2 and self.pwrup_at is None:
                    self.pwrup_at = self.csn_rises[-1]
        elif cmd == 0xA0 and data:
            self.txf.append(list(data[:32]))
        elif cmd == 0x61 and data and self.rxf:
            self.rxf.pop(0)
        elif cmd == 0xE1:
            self.txf.clear()
        elif cmd == 0xE2:
            self.rxf.clear()
        self.irq()

    async def watch_ce(self):
        """Start the air side on each CE rise."""
        ce = self.b.line(CE)
        while True:
            await RisingEdge(ce)
            cocotb.start_soon(self._air())


async def boot_drv(dut, payload, ch=0x4C, retr=0x13, pw=None, addr=(1, 2, 3, 4, 5), to_ms=5, **kw):
    b = Bench(dut)
    await b.start()
    pw = pw or len(payload)
    data = {D_HP: 0, D_CH: ch, D_RETR: retr, D_PW: pw, D_POR: 1, D_TO: to_ms}
    data.update({D_ADDR + i: a for i, a in enumerate(addr)})
    data.update({DTX + i: v for i, v in enumerate(payload)})
    dev = Device(b, **kw)
    cocotb.start_soon(dev.watch_ce())
    words, _ = await load(b, text(DRV_FW), 1, data=data)
    return b, dev, len(words)


async def wait_done(b, ms):
    t0 = get_sim_time("ms")
    while True:
        r = (await mem(b, D_RES))[0]
        if r & 0x80:
            return r
        assert get_sim_time("ms") - t0 < ms, "driver not done"
        await Timer(100, unit="us")


def spi_checks(dev):
    """Tcwh, Tpece2csn, mode 0 MOSI stability."""
    assert not dev.mosi_bad, f"MOSI changed while SCK high at {dev.mosi_bad[:3]}"
    gaps = [f - r for r, f in zip(dev.csn_rises, dev.csn_falls[1:])]
    pece = []
    for r in dev.ce_rise:
        nxt = [f for f in dev.csn_falls if f >= r]
        if nxt:
            pece.append(nxt[0] - r)
    return min(gaps), min(pece) if pece else None


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_nrf_drv_session(dut):
    """The driver against the device model: register writes in power down/standby only,
    CONFIG with PWR_UP and Tpd2stby before CE, the Appendix A setup (TX_ADDR = RX_ADDR_P0,
    EN_AA, RX_PW_P0), a CE pulse of at least 10 us, TX_DS cleared, PRX, the payload read
    and RX_DR cleared; Tpece2csn and SPI mode 0 timing."""
    payload = [0x10, 0x32, 0x54, 0x76, 0x98, 0xBA]
    rxp = [0xA5, 0x5A, 0x0F, 0xF0, 0x01, 0x80]
    b, dev, words = await boot_drv(dut, payload, rx_payload=rxp)
    res = await wait_done(b, 60)
    assert res == 0x80, f"result {res:#x}"
    cmds = [(c, d, ce) for _, c, d, ce in dev.log]
    wr = [(c, d) for c, d, ce in cmds if c & 0xE0 == 0x20]
    assert all(not ce for c, d, ce in cmds if c & 0xE0 == 0x20), "W_REGISTER with CE high"
    assert wr[0] == (0x20, [0x0E]), f"first write {wr[0]}"
    regs = dev.reg
    assert regs[0x10] == regs[0x0A] == [1, 2, 3, 4, 5], "TX_ADDR, RX_ADDR_P0"
    assert regs[0x01][0] & 1 and regs[0x02][0] & 1 and regs[0x11] == [6], "EN_AA, EN_RXADDR, RX_PW_P0"
    assert regs[0x05] == [0x4C] and regs[0x04] == [0x13], "RF_CH, SETUP_RETR"
    assert dev.sent == [payload], f"sent {dev.sent}"
    tx_pulse = [e - s for s, e in dev.ce_pulses][0]
    assert tx_pulse >= 500, f"CE pulse {tx_pulse} clocks, Thce 10 us"
    pd2stby = dev.ce_rise[0] - dev.pwrup_at
    assert pd2stby >= 4.5 * 50000, f"PWR_UP to CE {pd2stby} clocks"
    i_tx = [i for i, (c, d, ce) in enumerate(cmds) if c == 0xA0][0]
    clr = [(c, d) for c, d, ce in cmds[i_tx:] if c == 0x27]
    assert clr[0] == (0x27, [0x70]) and clr[1] == (0x27, [0x40]), f"STATUS clears {clr}"
    rd = [(c, d) for c, d, ce in cmds if c == 0x61]
    assert len(rd) == 1 and len(rd[0][1]) == 6
    got = await mem(b, DRX, 6)
    assert got == rxp, f"payload read {got}"
    r = await mem(b, D_ST1, 5)
    assert r[0] & 0x20 and r[1] & 0x40 and r[2] == 0x0E and r[4] == 0x11, f"results {r}"
    tcwh, pece = spi_checks(dev)
    assert tcwh >= 3 and pece >= 200, f"Tcwh {tcwh}, Tpece2csn {pece} clocks"
    order = [f"{c:02X}" for c, d, ce in cmds]
    dut._log.info(f"NRF driver session: commands {' '.join(order)}; PWR_UP to CE {pd2stby} clocks "
                  f"({us(pd2stby) / 1000:.2f} ms, Tpd2stby 4.5 ms max); TX CE pulse {tx_pulse} clocks "
                  f"({us(tx_pulse):.1f} us, Thce 10 us); shortest CE rise to CSN fall {pece} clocks "
                  f"({us(pece):.1f} us, Tpece2csn 4 us); shortest CSN high {tcwh} clocks (Tcwh 50 ns); "
                  f"no W_REGISTER with CE high, no MOSI change while SCK high; STATUS after TX {r[0]:#04x}, "
                  f"after RX {r[1]:#04x}; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_nrf_drv_maxrt(dut):
    """MAX_RT: the driver clears it and flushes the TX FIFO (Appendix A: no further packet
    until MAX_RT is cleared, payload kept); no RX payload: the IRQ wait times out."""
    payload = [1, 2, 3, 4]
    b, dev, _ = await boot_drv(dut, payload, retr=0x23, tx_result="maxrt", rx_payload=None, to_ms=2)
    res = await wait_done(b, 60)
    assert res == 0x82, f"result {res:#x} (RX timeout only)"
    cmds = [c for _, c, d, ce in dev.log]
    i = cmds.index(0xA0)
    after = cmds[i:]
    assert 0xE1 in after and after.index(0xE1) > after.index(0x27), f"FLUSH_TX after MAX_RT cleared: {after}"
    assert dev.txf == [], "payload left in the FIFO"
    r = await mem(b, D_ST1, 4)
    assert r[0] & 0x10 and r[3] == 0x13, f"STATUS {r[0]:#x}, OBSERVE_TX {r[3]:#x}"
    dut._log.info(f"NRF driver MAX_RT: STATUS {r[0]:#04x}, OBSERVE_TX {r[3]:#04x}, FLUSH_TX after clearing MAX_RT; "
                  f"no RX payload: result {res:#04x} (timeout bit)")
