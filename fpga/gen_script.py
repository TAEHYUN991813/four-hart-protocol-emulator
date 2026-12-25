#!/usr/bin/env python3
# FPGA 호스트 시퀀서가 실행할 시험 스크립트(펌웨어 적재, 송신, 기대값)를 hex로 만드는 도구
import binascii
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402

END, CS_LOW, CS_HIGH, XFER, EXPECT, WAIT, NONZERO, SECTION, HALT, JMODE = range(10)
s = []


def op(code, arg=0):
    s.append((code << 12) | arg)


def spi(*data):
    op(CS_LOW)
    for b in data:
        op(XFER, b)
    op(CS_HIGH)


def load(name, defines, hart1=None):
    """hart1: a second one-hart firmware file appended after the first, run by hart 1."""
    with open(os.path.join(HERE, "..", "firmware", name), encoding="utf8") as f:
        text = f.read()
    if hart1:
        with open(os.path.join(HERE, "..", "firmware", hart1), encoding="utf8") as f:
            text1 = f.read()
        lab = [set(re.findall(r"^\s*(\w+):", t, re.M)) for t in (text, text1)]
        equ = [set(re.findall(r"^\s*\.equ\s+(\w+)", t, re.M)) for t in (text, text1)]
        assert not (lab[0] & lab[1]) and "hart1" not in lab[0] | lab[1], lab[0] & lab[1]
        assert (equ[0] & equ[1]) <= set(defines), (equ[0] & equ[1]) - set(defines)
        text += "\nhart1:\n" + text1
    words, labels = assemble(text, defines)
    spi(0x01, 0)
    spi(0x10, 0, *[b for w in words for b in (w >> 8, w & 0xFF)])
    h1 = labels.get("hart1", 0)
    spi(0x02, *((h1 >> 8, h1 & 0xFF) if h1 > 255 else (h1,)))  # START1: bit 8 first above 255
    spi(0x01, 4)
    spi(0x01, 3 if "hart1" in labels else 1)
    return labels


def send(*data):
    for b in data:
        spi(0x20, b)
        op(WAIT, 2)


def expect(*data):
    op(CS_LOW)
    op(XFER, 0x21)
    for b in data:
        op(XFER, 0)
        op(EXPECT, b)
    op(CS_HIGH)


def chip_id():
    op(CS_LOW)
    for b in (0x03, 0, 0, 0, 0, 0, 0):
        op(XFER, b)
    op(EXPECT, 0x50)
    op(CS_HIGH)


# Mode select (VIO): 0 = self test with the KD240 peer, 1 = I2C target, 2 = SPI device,
# 3 = SPI device whose MISO is placed by the predictive launcher.
# Device modes load the firmware, start it and halt; the chip then serves the KD240 host.
# The GPI sweep value N comes straight from VIO, so it can change while the chip runs.
op(JMODE, (1 << 10) | 4)
op(JMODE, (2 << 10) | 4)  # patched below
op(JMODE, (3 << 10) | 4)  # patched below
op(JMODE, (0 << 10) | 4)  # patched below
i2c_entry = len(s)
op(SECTION, 0x11)
chip_id()
load("i2c_target.pe", {})
op(HALT)
spi_entry = len(s)
op(SECTION, 0x12)
chip_id()
load("spi_device.pe", {})
op(HALT)
pel_entry = len(s)
op(SECTION, 0x13)
chip_id()
load("spi_device_pel.pe", {})
op(HALT)
selftest = len(s)
s[0] = (JMODE << 12) | (1 << 10) | i2c_entry
s[1] = (JMODE << 12) | (2 << 10) | spi_entry
s[2] = (JMODE << 12) | (3 << 10) | pel_entry
s[3] = (JMODE << 12) | (0 << 10) | selftest
assert selftest < 1024

# Chip ID.
op(SECTION, 1)
chip_id()

# UART with capture: 500 kbaud on P0, P1. The peer answers byte + 1.
op(SECTION, 2)
load("uart.pe", {"TX": 0, "RX": 1})
spi(0x30, 0x03, 2)
spi(0x31)
for c in (0x41, 0x7E, 0x00):
    send(c)
    op(WAIT, 12)
    expect((c + 1) & 0xFF)
op(CS_LOW)
for b in (0x03, 0, 0, 0, 0, 0):
    op(XFER, b)
op(NONZERO)
op(CS_HIGH)
spi(0x33)

# SPI master on P2 to P5. The peer answers 0xA5, then the inverse of the previous byte.
op(SECTION, 3)
load("spi_master.pe", {"SCK": 2, "MOSI": 3, "MISO": 4, "CS": 5})
send(3, 0x12, 0xFE, 0x70)
op(WAIT, 6)
expect(0xA5, 0xED, 0x01)

# I2C on P6, P7 at about 100 kHz (HALF 120 ticks at 50 MHz): write, read back, then a wrong address.
op(SECTION, 4)
load("i2c_master.pe", {"SCL": 6, "SDA": 7, "HALF": 120})
send(0x42 << 1, 2, 0x5A, 0xC3)
op(WAIT, 58)
expect(0xA0)
send((0x42 << 1) | 1, 2)
op(WAIT, 58)
expect(0xA0, 0x5A, 0xC3)
send(0x33 << 1, 1)
op(WAIT, 58)
expect(0xEE)
spi(0x01, 0)
op(WAIT, 31)


def read(cmd, *want):
    """Send the command bytes, then one dummy byte per wanted reply (None: not checked)."""
    op(CS_LOW)
    for b in cmd:
        op(XFER, b)
    for b in want:
        op(XFER, 0)
        if b is not None:
            op(EXPECT, b)
    op(CS_HIGH)


# Sections 5 to 9 need only the host SPI and the chip (no peer pins, no Ethernet line).
# Data memory from the host: DATA_W fills all 32 bytes while both harts are stopped (the
# CTRL above cleared the run bits), DATA_R reads them back from 0 and from the middle.
op(SECTION, 5)
pattern = [(0x13 + 0x4B * i) & 0xFF for i in range(32)]
assert len(set(pattern)) == 32
spi(0x12, 0, *pattern)
read((0x13, 0), *pattern)
read((0x13, 21), *pattern[21:25])

# CRC (opcode 0xE) through firmware/crc.pe: the catalogue check input "123456789" with
# CRC-16/CCITT-FALSE (MSB first, the defaults) and CRC-16/MODBUS (LSB first). The expected
# values come from binascii and from a separate bit-by-bit reflected model, and both are
# pinned to the catalogue check values.
def crc16_reflected(data, poly, init):
    c = init
    for x in data:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ (poly if c & 1 else 0)
    return c


msg = b"123456789"
ccitt = binascii.crc_hqx(msg, 0xFFFF)
modbus = crc16_reflected(msg, 0xA001, 0xFFFF)
assert (ccitt, modbus) == (0x29B1, 0x4B37)
op(SECTION, 6)
load("crc.pe", {})
send(len(msg), *msg)
op(WAIT, 2)
expect(ccitt >> 8, ccitt & 0xFF)
load("crc.pe", {"POLYH": 0xA0, "POLYL": 0x01, "INITH": 0xFF, "INITL": 0xFF, "LSB": 1})
send(len(msg), *msg)
op(WAIT, 2)
expect(modbus >> 8, modbus & 0xFF)

# firmware/selftest_far.pe: 8-bit PC (hart 0 code and a call above word 127, hart 1 above
# word 200), ld/st of the data memory and of the frame buffer. The host sets two bytes
# with DATA_W and three frame words with FRAME_W before the start.
SET_A, SET_B = 0x37, 0x5C
FB40, FB45, FB61 = (0x96, 0x3C), (0xAA, 0x55), (0x11, 0x22)
SUM, XOR = (SET_A + SET_B) & 0xFF, SET_A ^ SET_B
H1 = (0xC3 + 3) & 0xFF  # hart 1: ldi 0xC3, then addi 1 three times
op(SECTION, 7)
spi(0x01, 0)  # stop the CRC firmware so that DATA_W is taken
spi(0x12, 0, SET_A, SET_B)
spi(0x40, 40, *FB40)
spi(0x40, 45, *FB45)
spi(0x40, 61, *FB61)
far = load("selftest_far.pe", {})
assert far["far"] > 127 and far["sum"] > 127 and far["hart1"] > 200, far
op(WAIT, 2)
expect(SUM, SUM)
read((0x03,), None, far["done"], far["h1end"])  # STATUS flags, pc0, pc1 of the halted harts

# Firmware stores read with DATA_R; a DATA_W while the run bits are set is ignored.
op(SECTION, 8)
spi(0x12, 16, 0xEE)
read((0x13, 16), SUM, XOR, FB40[0], FB40[1], H1)

# Frame buffer through CAP_R: word 40 as the host wrote it, and the two firmware byte
# stores, each of which must keep the other byte of its word.
op(SECTION, 9)
read((0x32, 40), *FB40)
read((0x32, 45), XOR, FB45[1])
read((0x32, 61), FB61[0], (FB40[0] + FB40[1]) & 0xFF)
spi(0x01, 0)


# Sections 10 to 14: the generalized (G) firmwares. 10 to 13 run against the KD240 peer
# (fpga/common/pe_peer.v: UART echo + 1 at 500 kbaud 8N1 on P0/P1, I2C target 0x42 with a
# two-byte memory on P6/P7); 14 is SPI master (hart 0) to SPI device (hart 1) inside the
# chip. Expected bytes come from the frame definitions, the peer behavior and the register
# map below, not from the firmware.
def restart(run, *settings):
    """Stop, write the settings from data address 0, soft reset, run (program kept)."""
    spi(0x01, 0)
    spi(0x12, 0, *settings)
    spi(0x01, 4)
    spi(0x01, run)


def fifo(*data):
    """FIFO_W of up to four bytes in one transaction; the host-to-core FIFO has four
    entries, so the caller makes sure the core has taken the earlier bytes."""
    assert 1 <= len(data) <= 4
    spi(0x20, *data)


def status_late_clear():
    """STATUS byte 3 = {late1, in count, late0, out count}: no late twait, FIFOs empty."""
    read((0x03,), None, None, None, 0x00)


def uart_line(c, nbits, par):
    """Bits after the start bit: data LSB first, parity (1 odd, 2 even), first stop bit."""
    d = [(c >> i) & 1 for i in range(nbits)]
    if par:
        d.append((sum(d) + (par == 1)) & 1)
    return d + [1]


def uart_echo_report(c, nbits, par):
    """The 8N1 peer reads 8 bits after the start (idle high after the frame) and sends that
    byte + 1 as 8N1; the chip receives it in the nbits/par format and reports per
    docs/uart.md: c, 0xFF 0xFF, 0xFF E c (E = 1 framing, 2 parity, 3 both), 0xFF 4 0 (break)."""
    line = uart_line(c, nbits, par) + [1] * 9
    assert line[8] == 1
    e = (sum(b << i for i, b in enumerate(line[:8])) + 1) & 0xFF
    back = [(e >> i) & 1 for i in range(8)] + [1]
    data = back[:nbits]
    pbit = back[nbits] if par else 0
    stop = back[nbits + (1 if par else 0)]
    v = sum(b << i for i, b in enumerate(data))
    if not any(back[:nbits + (1 if par else 0) + 1]):
        return [0xFF, 4, 0]
    err = (stop == 0) | ((par and ((sum(data) + pbit) & 1) != (par == 1)) << 1)
    if err:
        return [0xFF, err, v]
    return [0xFF, 0xFF] if v == 0xFF else [v]


def uart_case(chars, nbits, par):
    for c in chars:
        fifo(c)
        op(WAIT, 14)
        expect(*uart_echo_report(c, nbits, par))


# UART (firmware/uart_gen.pe, hart 0 TX on P0, hart 1 RX on P1), bit time 50 ticks =
# 2 us = the peer's 500 kbaud. 8N1: plain bytes and 0xFF doubled.
U_SET = [0, 50, 8, 0, 1, 0, 0, 0]  # BITH BITL NBITS PAR STOP AUTO READY OVR
assert uart_echo_report(0xFE, 8, 0) == [0xFF, 0xFF]
op(SECTION, 10)
spi(0x12, 0, *U_SET)
load("uart_gen.pe", {})
uart_case((0x41, 0xFE, 0x00), 8, 0)

# 7E1: 7 data bits + parity + stop is 10 bits like 8N1, so the peer sees the parity bit
# as bit 7 and echoes it + 1; the chip then checks the parity of what came back.
op(SECTION, 11)
restart(3, 0, 50, 7, 2, 1, 0, 0, 0)
uart_case((0x41, 0x01, 0x7E), 7, 2)

# 6O1: bit 7 the peer sees is the stop bit (1). 0x3F with its odd parity bit is 0xFF to
# the peer, whose echo 0x00 is all low up to the chip's stop bit: a break.
assert uart_echo_report(0x3F, 6, 1) == [0xFF, 4, 0]
op(SECTION, 12)
restart(3, 0, 50, 6, 1, 1, 0, 0, 0)
uart_case((0x15, 0x2A, 0x3F), 6, 1)
status_late_clear()


def spi_send(flags, data):
    """One transfer command; bytes after the first four follow one at a time, as the
    master takes one data byte per SPI byte."""
    b = [flags, data] if flags & 0x80 else [flags, len(data), *data]
    fifo(*b[:4])
    for x in b[4:]:
        op(WAIT, 4)
        fifo(x)


class I2cPeer:
    """The peer target: address 0x42, two bytes; a START sets the index to 0, each written
    byte goes to mem[index] and toggles it, a read gives mem0 then mem1."""

    def __init__(self):
        self.mem = [None, None]

    def txn(self, a, wdata, rl):
        if a != 0x42:
            return [0xFF] * rl + [0xA1]  # address NACK (UM10204 3.1.6), STATUS per docs/i2c.md
        for i, b in enumerate(wdata):
            self.mem[i & 1] = b
        return ([self.mem[0]] + [self.mem[1]] * (rl - 1))[:rl] + [0xA0]


def i2c_txn(peer, a, wdata, rl):
    fifo(0x01, a, len(wdata), rl)
    if wdata:
        op(WAIT, 1)  # the header is parsed at once; data bytes wait in the FIFO
        fifo(*wdata)
    op(WAIT, 48)
    expect(*peer.txn(a, wdata, rl))


# I2C master (firmware/i2c_master_gen.pe) on the peer pins P6 SCL, P7 SDA, Fast-mode
# timing from docs/i2c.md (T_LOW 34, T_HIGH 20 ticks, timeout 65535): write, read,
# write + Sr + read, a wrong address, a scan of 0x40 to 0x44.
op(SECTION, 13)
spi(0x01, 0)  # DATA_W is taken only while both harts are stopped
spi(0x12, 0, 0, 34, 0, 20, 0xFF, 0xFF)  # T_LOW T_HIGH T_TO
load("i2c_master_gen.pe", {"SCL": 6, "SDA": 7})
i2c = I2cPeer()
i2c_txn(i2c, 0x42, [0x5A, 0xC3], 0)
i2c_txn(i2c, 0x42, [], 2)
i2c_txn(i2c, 0x42, [0x3C], 2)
i2c_txn(i2c, 0x33, [0x77], 0)
fifo(0x03, 0x40, 0x44)
op(WAIT, 80)
expect(*[a for a in range(0x40, 0x45) if a == 0x42], 0xA0)
status_late_clear()


class SpiRegs:
    """Register map of docs/spi.md: register r = load/store address r, 0x00-0x1F data
    memory, 0x20-0x7F frame byte r - 0x20 (word (r - 0x20) / 2, even byte = hi)."""

    def __init__(self):
        self.r = {}

    def transfer(self, mosi):
        a, out = mosi[0] & 0x7F, []
        for b in mosi[1:]:
            if mosi[0] & 0x80:
                out.append(self.r[a])
            else:
                self.r[a] = b
            a = (a + 1) & 0x7F
        return out


# SPI master (hart 0) and SPI device (firmware/spi_device_gen.pe, hart 1) in one program,
# wired through the chip pins P2 SCK, P3 MOSI, P5 CS_N, P6 MISO (the peer sees a frame on
# P2/P3/P5 and drives only P4). Half period 40 ticks, longer than the device's MISO delay
# for any GPI skew N (docs/spi.md: 70.5 clocks at N = 31). The registers 0x00-0x03 are
# the master's settings and are not written over SPI. Mode 0, then mode 3.
regs = SpiRegs()
LOOP_SET = [0, 0, 40, 0x00]  # MODE 0, HALF 40, FILL 0x00
for i, v in enumerate(LOOP_SET):
    regs.r[i] = v
for i, v in zip(range(8, 14), (0, 0, 0, 0, 0, 0)):
    regs.r[i] = v
for i, v in zip(range(0x1C, 0x20), (0x11, 0x22, 0x33, 0x44)):
    regs.r[i] = v
regs.r[0x20], regs.r[0x21], regs.r[0x2A], regs.r[0x2B] = 0x55, 0x66, 0, 0
op(SECTION, 14)
spi(0x01, 0)
spi(0x12, 0, *LOOP_SET)
spi(0x12, 8, 0, 0, 0, 0, 0, 0)
spi(0x12, 0x1C, 0x11, 0x22, 0x33, 0x44)
spi(0x40, 0, 0x55, 0x66)
spi(0x40, 5, 0, 0)
load("spi_master_gen.pe", {"SCK": 2, "MOSI": 3, "MISO": 6, "CS": 5}, hart1="spi_device_gen.pe")
w = [0x08, 0xA1, 0xB2, 0xC3]
regs.transfer(w)
spi_send(0x40, w)
op(WAIT, 48)
read((0x13, 8), *[regs.r[a] for a in (8, 9, 10)])
for addr, n in ((0x08, 3), (0x1E, 4)):  # read through KEEP: address byte, then FILL bytes
    want = regs.transfer([0x80 | addr] + [0] * n)
    spi_send(0x60, [0x80 | addr])
    spi_send(0x80, n)
    op(WAIT, 48)
    expect(*want)
w = [0x2A, 0x5D, 0xE7]
regs.transfer(w)
spi_send(0x40, w)
op(WAIT, 48)
read((0x32, 5), regs.r[0x2A], regs.r[0x2B])
LOOP_SET[0] = 3  # mode 3: SCK idles high, the device sees it at the CS fall
restart(3, *LOOP_SET)
w = [0x0C, 0x9A, 0x4E]
regs.transfer(w)
spi_send(0x40, w)
op(WAIT, 48)
want = regs.transfer([0x8A, 0, 0, 0, 0])
spi_send(0x60, [0x8A])
spi_send(0x80, 4)
op(WAIT, 48)
expect(*want)
status_late_clear()


# SWD host (firmware/swd_host_gen.pe, hart 0) and SWD target (firmware/swd_target_gen.pe,
# hart 1) in one 428-word program: the chip debugs itself. Needs the 512-word program
# memory. SWCLK on P2 and SWDIO on P3, which the peer leaves alone while P5 (its CS_N)
# stays high; SWCLK 625 kHz (HALF 20), below the target firmware's limit near 1.2 MHz.
def swd(cmd, wdata=None):
    b = [cmd] + (wdata or [])
    fifo(*b[:4])  # the FIFO holds four bytes; the last data byte follows
    if len(b) > 4:
        op(WAIT, 4)
        fifo(*b[4:])
    op(WAIT, 120)


def le32(v):
    return [(v >> (8 * i)) & 0xFF for i in range(4)]


SWD_OK = 1
DPIDR = 0x2BA01477
op(SECTION, 15)
spi(0x01, 0)
spi(0x12, 0x00, 20, 0)  # host HALF
spi(0x12, 0x0C, *le32(DPIDR))  # target DPIDR
load("swd_host_gen.pe", {"CLK": 2, "IO": 3}, hart1="swd_target_gen.pe")
swd(0x11)  # JTAG-to-SWD and line reset
expect(0)
swd(0x02)  # DP read DPIDR
expect(*le32(DPIDR), SWD_OK)
swd(0x04, le32(0x50000000))  # DP write CTRL/STAT: CSYSPWRUPREQ, CDBGPWRUPREQ
expect(SWD_OK)
swd(0x06)  # DP read CTRL/STAT: both ACK bits follow the requests
expect(*le32(0xF0000000), SWD_OK)
swd(0x08, le32(0))  # DP write SELECT: AP bank 0
expect(SWD_OK)
swd(0x01, le32(0x10))  # AP write CSW: AddrInc single
expect(SWD_OK)
swd(0x05, le32(0x10))  # AP write TAR
expect(SWD_OK)
for v in (0x8BADF00D, 0x13579BDF):
    swd(0x0D, le32(v))  # AP write DRW
    expect(SWD_OK)
swd(0x05, le32(0x10))
expect(SWD_OK)
swd(0x0F)  # AP read DRW, posted: returns RDBUFF, 0 after the start
expect(*le32(0), SWD_OK)
swd(0x0F)
expect(*le32(0x8BADF00D), SWD_OK)
swd(0x0E)  # DP read RDBUFF
expect(*le32(0x13579BDF), SWD_OK)
# STATUS byte 3: FIFOs empty, the target (hart 1) never late; the host's late flag is
# always set, SWCLK stops between FIFO commands (docs/swd.md)
read((0x03,), None, None, None, 0x08)

# Deep capture in the second SRAM (a block RAM here): the chip sends 0x41 on P0 at 500
# kbaud (100 clocks per bit), triggered on its start bit (P0 falling). The trigger entry
# has dt 0. Bit 0 rises 100 clocks after the start bit fell (dt 99; uart.pe sent a start
# bit one tick longer, dt 101, until its fix on branch mem512), bit 1 falls 100 clocks
# later (dt 99), and 500 clocks pass to bit 6: a filler at 256 (dt 255) and the change 244
# clocks later (dt 243); then bit 7 and the stop bit (dt 99 each).
op(SECTION, 16)
load("uart.pe", {"TX": 0, "RX": 1})
spi(0x30, 0x03, 0x10, 0x00, 0x00, 0x10)  # watch P0, P1; deep; trigger P0 falling
spi(0x31)
send(0x41)
op(WAIT, 12)
expect(0x42)
spi(0x33)
read((0x03,), *([None] * 7), 0xC0, None, 0x00, 0x00)  # triggered, deep, index 0
read((0x32, 0x80, 0x00), None, 0x00, None, 99, None, 99, None, 255, None, 243, None, 99, None, 99)
spi(0x01, 0)
op(END)

out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else ".", "host_script.hex")
with open(out, "w", encoding="utf8") as f:
    f.write("\n".join(f"{w:04x}" for w in s) + "\n")
print(f"{len(s)} script words -> {out} (i2c_target at {i2c_entry}, spi_device at {spi_entry}, "
      f"self test at {selftest})")
assert len(s) < 8192
