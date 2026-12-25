#!/usr/bin/env python3
# G474 펌웨어 bin 을 unicorn(Cortex-M4 Thumb)으로 실제 실행해 GPIO/SPI/EXTI/CRC 레지스터 쓰기 순서와 SPI 바이트마다의 CS 핀 수준을 기록하는 에뮬레이터
"""A register-level run of the G474 firmware binaries, apart from the cocotb master models.

The simulation's host models are Python written beside the firmware, so a bug of the firmware
(the inverted CS of g474_spidev board run 1) is not in them. This runs the .bin itself: flash
at 08000000h, SRAM at 20000000h, the reset vector of the image, and the peripherals the
firmwares touch as small models after RM0440:
  RCC: HSIRDY and PLLRDY follow HSION and PLLON, CFGR.SWS follows SW; other registers keep
       what is written (APB2RSTR included).
  FLASH, GPIOA (MODER, OTYPER, OSPEEDR, PUPDR, AFRL/H, BSRR -> ODR), EXTI, PWR: memory, with
       GPIOA IDR from the scenario and EXTI PR1 write-1-to-clear.
  LPUART1: ISR TXFNF always set, RXNE while the scenario has input; TDR collected as text.
  SPI1: a master write to DR (8 bit) gives an RX byte from the scenario's device; a slave
       gets its RX bytes from the scenario and its TX writes are collected. A slave's TX
       FIFO holds 4 bytes; SR.FTLVL (bits 12:11) reads 0, 1, 2, 2, 3 for 0..4 bytes, every
       byte the slave takes in shifts one out, and the APB2RSTR reset of SPI1 empties it.
  CRC: POL, INIT, CR.POLYSIZE 8 bit and RESET, DR8 writes, DR read (MSB first, no reversal).
  I2C2 (target, RM0440 39.4.8, 39.4.12, 39.4.14): the class I2CTarget below plays bus
       transactions into the registers (ISR, ICR, CR2 NBYTES/PECBYTE, RXDR, TXDR, PECR).
Every SPI1 DR write records the pin state of PA4 (ODR bit and MODER mode) at that moment.
"""
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UcError
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC

FLASH, SRAM, PERIPH, AHB2 = 0x08000000, 0x20000000, 0x40000000, 0x48000000
RCC, GPIOA, SPI1, LPU, EXTI, CRC = 0x40021000, 0x48000000, 0x40013000, 0x40008000, 0x40010400, 0x40023000
I2C2 = 0x40005800
USART1 = 0x40013800


def crc8_unit(pol, init, data):
    c = init & 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ pol) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


class G474:
    def __init__(self, binpath, scenario):
        self.sc = scenario
        self.reg = {}
        self.uart_out = []
        self.spi_tx = []            # (byte, pa4_level, pa4_mode, cr1)
        self.writes = []            # (addr, value) of the GPIOA, SPI1, EXTI, CRC registers in order
        self.crc_data, self.crc_pol, self.crc_init = [], 0x07, 0xFF
        self.spi_rx_fifo = []
        self.txlvl = 0
        self.i2c = getattr(scenario, "i2c", None)
        self.usart = getattr(scenario, "usart", None)
        code = open(binpath, "rb").read()
        u = self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.mem_map(FLASH, 0x80000)
        u.mem_map(SRAM, 0x20000)
        u.mem_map(PERIPH, 0x30000)
        u.mem_map(AHB2, 0x10000)
        u.mem_write(FLASH, code)
        self.sp, self.reset = struct.unpack("<II", code[:8])
        u.hook_add(UC_HOOK_MEM_READ, self._rd, begin=PERIPH, end=PERIPH + 0x30000 - 1)
        u.hook_add(UC_HOOK_MEM_READ, self._rd, begin=AHB2, end=AHB2 + 0x10000 - 1)
        u.hook_add(UC_HOOK_MEM_WRITE, self._wr, begin=PERIPH, end=PERIPH + 0x30000 - 1)
        u.hook_add(UC_HOOK_MEM_WRITE, self._wr, begin=AHB2, end=AHB2 + 0x10000 - 1)
        self.reg[RCC + 0x08] = 0
        self.reg[GPIOA] = 0xABFFFFFF            # GPIOA MODER reset value (RM0440 9.4.1)

    # ---- helpers
    def r(self, a):
        return self.reg.get(a, 0)

    def pa4(self):
        return (self.r(GPIOA + 0x14) >> 4) & 1, (self.r(GPIOA) >> 8) & 3

    def _set(self, addr, val):
        self.u.mem_write(addr, struct.pack("<I", val & 0xFFFFFFFF))

    # ---- reads: refresh the backing word before the CPU reads it
    def _rd(self, u, access, addr, size, value, ud):
        a = addr & ~3
        if a == RCC:
            v = self.r(RCC)
            v = (v & ~((1 << 10) | (1 << 25))) | ((1 << 10) if v & (1 << 8) else 0) | ((1 << 25) if v & (1 << 24) else 0)
            self.reg[RCC] = v
        elif a == RCC + 0x08:
            v = self.r(a)
            self.reg[a] = (v & ~0xC) | ((v & 3) << 2)
        elif a == LPU + 0x1C:
            self.reg[a] = (1 << 7) | ((1 << 5) if self.sc.uart_pending() else 0)
        elif a == LPU + 0x24:
            self.reg[a] = self.sc.uart_take()
        elif a == GPIOA + 0x10:
            self.reg[a] = self.sc.idr(self)
        elif a == EXTI + 0x14:
            self.reg[a] = self.sc.exti_pr(self)
        elif a == SPI1 + 0x08:
            rxne = bool(self.spi_rx_fifo) or self.sc.slave_rx_ready(self)
            ftlvl = (0, 1, 2, 2, 3)[min(self.txlvl, 4)] if not self.r(SPI1) & 4 else 0
            self.reg[a] = (ftlvl << 11) | (1 << 1) | (1 if rxne else 0)   # TXE, BSY 0
        elif a == SPI1 + 0x0C:
            if self.spi_rx_fifo:
                self.reg[a] = self.spi_rx_fifo.pop(0)
            else:
                self.reg[a] = self.sc.slave_rx_take(self)
                self.txlvl = max(0, self.txlvl - 1)
        elif a == CRC:
            self.reg[a] = crc8_unit(self.crc_pol, self.crc_init, self.crc_data)
        elif self.i2c and I2C2 <= a < I2C2 + 0x30:
            self.reg[a] = self.i2c.read(self, a - I2C2)
        elif self.usart and USART1 <= a < USART1 + 0x30:
            self.reg[a] = self.usart.read(self, a - USART1)
        self._set(a, self.r(a))

    def _wr(self, u, access, addr, size, value, ud):
        a = addr & ~3
        sh = (addr & 3) * 8
        mask = ((1 << (8 * size)) - 1) << sh
        old = self.r(a)
        new = (old & ~mask) | ((value << sh) & mask)
        if a == GPIOA + 0x18:                       # BSRR
            odr = self.r(GPIOA + 0x14)
            odr = (odr | (new & 0xFFFF)) & ~(new >> 16)
            self.reg[GPIOA + 0x14] = odr
            self.writes.append(("GPIOA_BSRR", new))
            return
        if a == EXTI + 0x14:                        # PR1: write 1 to clear
            self.sc.exti_clear(self, new)
            return
        if a == SPI1 + 0x0C:
            lvl, mode = self.pa4()
            self.spi_tx.append((value & 0xFF, lvl, mode, self.r(SPI1)))
            if not self.r(SPI1) & 4:
                self.txlvl = min(4, self.txlvl + 1)
            rx = self.sc.master_byte(self, value & 0xFF, lvl)
            if rx is not None:
                self.spi_rx_fifo.append(rx)
            return
        if a == CRC:                                # DR8 feed
            self.crc_data.append(value & 0xFF)
            return
        if a == CRC + 0x08 and new & 1:             # CR.RESET
            self.crc_data = []
            self.reg[a] = new & ~1
            self.writes.append(("CRC_CR", new))
            return
        if a == RCC + 0x40 and new & (1 << 12):     # SPI1RST: FIFOs emptied
            self.txlvl = 0
        if self.usart and USART1 <= a < USART1 + 0x30:
            self.reg[a] = new
            self.usart.write(self, a - USART1, new)
            return
        if self.i2c and I2C2 <= a < I2C2 + 0x30:
            self.reg[a] = new
            self.i2c.write(self, a - I2C2, new)
            if a - I2C2 in (0x00, 0x04, 0x08, 0x10):
                self.writes.append(({0: "I2C2_CR1", 4: "I2C2_CR2", 8: "I2C2_OAR1", 0x10: "I2C2_TIMINGR"}[a - I2C2], new))
            return
        if a == CRC + 0x10:
            self.crc_init = new
        if a == CRC + 0x14:
            self.crc_pol = new
        self.reg[a] = new
        name = {GPIOA: "GPIOA_MODER", GPIOA + 0x08: "GPIOA_OSPEEDR", GPIOA + 0x0C: "GPIOA_PUPDR", GPIOA + 0x20: "GPIOA_AFRL",
                SPI1: "SPI1_CR1", SPI1 + 4: "SPI1_CR2", EXTI: "EXTI_IMR1", EXTI + 8: "EXTI_RTSR1", CRC + 0x08: "CRC_CR",
                CRC + 0x10: "CRC_INIT", CRC + 0x14: "CRC_POL", LPU + 0x28: None}.get(a, "")
        if a == LPU + 0x28:
            self.uart_out.append(chr(value & 0xFF))
            self.sc.on_text(self)
        elif name:
            self.writes.append((name, new))

    def run(self, max_insn):
        self.u.reg_write(UC_ARM_REG_SP, self.sp)
        pc = self.reset | 1
        left = max_insn
        while left > 0 and not self.sc.done(self):
            n = min(left, 200000)
            try:
                self.u.emu_start(pc, FLASH + 0x80000, count=n)
            except UcError as e:
                raise RuntimeError("emulation stopped at %08x: %s" % (self.u.reg_read(UC_ARM_REG_PC), e))
            pc = self.u.reg_read(UC_ARM_REG_PC) | 1
            left -= n
        return "".join(self.uart_out)


class I2CTarget:
    """I2C2 as a target, fed with transactions: each a list of [byte, ack] items and "Sr"
    marks, as a bus sniffer recorded them (the first item is the address byte). For each it
    shows BUSY, then ADDR with DIR and ADDCODE when OAR1 (OA1EN, 7 bit) matches, and waits for
    ADDRCF; then it delivers every written byte by RXNE (waits for the RXDR read) and takes
    every read byte from TXDR at TXIS, except the byte after NBYTES - 1 when PECBYTE is set,
    which is the PEC. The PEC is the CRC-8 (07h) of every byte since PE was set, addresses
    included, and is only kept when CR1.PECEN = 1. With SBC = 1, PECEN = 1 and PECBYTE, the
    byte after NBYTES - 1 written bytes is compared with it: a mismatch gives NACK and PECERR.
    The ACK the model gives to every written byte, and every byte it sends, are compared
    with the recorded ones (`mismatch`). A NACKed read byte sets NACKF; the end sets STOPF
    and clears BUSY. Clearing PE resets the PEC and the flags."""

    def __init__(self):
        self.queue, self.cur, self.i, self.phase = [], None, 0, "idle"
        self.flags, self.pec, self.mismatch, self.seen = 0, 0, [], []
        self.nb, self.pecbyte, self.cnt, self.dir = 0, 0, 0, 0
        self.rx_pending = None
        self.hold = 0

    def add(self, txns):
        self.queue += [list(t) for t in txns]

    def idle(self):
        return self.cur is None and not self.queue

    def _pec(self, g, b):
        if g.r(I2C2) & (1 << 23):
            self.pec = crc8_unit(7, self.pec, [b])

    def _start_next(self, g):
        if self.cur is None and self.queue and self.hold <= 0:
            self.cur, self.i, self.phase = self.queue.pop(0), 0, "addr"
            self.seen.append(self.cur)

    def _addr(self, g):
        b = self.cur[self.i][0]
        oar = g.r(I2C2 + 0x08)
        if not (oar & (1 << 15)) or ((oar >> 1) & 0x7F) != b >> 1 or not g.r(I2C2) & 1:
            # not addressed: nothing in the registers; the record must show the NACK
            if self.cur[self.i][1] != "N":
                self.mismatch.append("address %02x ACKed on the bus but not matched" % b)
            self.cur, self.phase = None, "idle"
            return
        if self.cur[self.i][1] != "A":
            self.mismatch.append("address %02x matched but NACKed on the bus" % b)
        self._pec(g, b)
        self.dir = b & 1
        self.flags |= (1 << 3)
        self.phase = "addr_wait"

    def step(self, g):
        """Advance the transaction as far as the firmware has served it."""
        self._start_next(g)
        if self.cur is None:
            self.hold -= 1
            return
        while True:
            if self.phase == "addr":
                self._addr(g)
                if self.cur is None:
                    return
                continue
            if self.phase == "addr_wait":
                return
            if self.phase == "data":
                if self.i >= len(self.cur):
                    self.flags |= (1 << 5)
                    self.phase = "stop_wait"
                    return
                it = self.cur[self.i]
                if it == "Sr":
                    self.i += 1
                    self.phase = "addr"
                    continue
                b, ack = it
                self.cnt += 1
                if self.dir == 0:
                    is_pec = self.pecbyte and self.cnt == self.nb and g.r(I2C2) & (1 << 23) and g.r(I2C2) & (1 << 16)
                    if is_pec:
                        mine = "A" if b == self.pec else "N"
                        if mine == "N":
                            self.flags |= (1 << 11)
                    else:
                        mine = "A"
                        self._pec(g, b)
                    if mine != ack:
                        self.mismatch.append("written byte %02x: the target gives %s, the record %s" % (b, mine, ack))
                    self.rx_pending = b
                    self.flags |= (1 << 2)
                    self.phase = "rx_wait"
                    self.i += 1
                    return
                if self.pecbyte and self.cnt == self.nb and g.r(I2C2) & (1 << 23):
                    sent = self.pec
                    self._after_send(g, sent, b, ack)
                    continue
                self.flags |= (1 << 1)
                self.phase = "tx_wait"
                return
            if self.phase in ("rx_wait", "tx_wait", "stop_wait"):
                return

    def _after_send(self, g, sent, want, ack):
        if sent != want:
            self.mismatch.append("read byte: the target sends %02x, the record %02x" % (sent, want))
        self._pec(g, sent)
        if ack == "N":
            self.flags |= (1 << 4)
        self.i += 1

    def read(self, g, off):
        if off == 0x18:                                  # ISR
            self.step(g)
            busy = (1 << 15) if self.cur is not None else 0
            txe = 1 if self.phase != "tx_wait" else 0
            return self.flags | busy | (self.dir << 16) | txe
        if off == 0x24:                                  # RXDR
            v = self.rx_pending or 0
            if self.phase == "rx_wait":
                self.flags &= ~(1 << 2)
                self.phase = "data"
            return v
        if off == 0x20:
            return self.pec
        return g.r(I2C2 + off)

    def write(self, g, off, v):
        if off == 0x00 and not v & 1:                    # PE 0: software reset
            self.pec, self.flags = 0, 0
        if off == 0x04:
            self.nb, self.pecbyte, self.cnt = (v >> 16) & 0xFF, (v >> 26) & 1, 0
        if off == 0x1C:                                  # ICR
            if v & (1 << 3) and self.phase == "addr_wait":
                self.flags &= ~(1 << 3)
                self.phase = "data"
                self.i += 1
            if v & (1 << 4):
                self.flags &= ~(1 << 4)
            if v & (1 << 11):
                self.flags &= ~(1 << 11)
            if v & (1 << 5) and self.phase == "stop_wait":
                self.flags &= ~(1 << 5)
                self.cur, self.phase, self.hold = None, "idle", 50
        if off == 0x28 and self.phase == "tx_wait":      # TXDR
            self.flags &= ~(1 << 1)
            self.phase = "data"
            b, ack = self.cur[self.i]
            self._after_send(g, v & 0xFF, b, ack)


class Usart:
    """USART1 in FIFO mode: TXFNF always set and every TDR write collected (`sent`), TC set
    when nothing is being sent; RXFNE while `rx` holds words, ISR bits 0..3 the flags of the
    word at the head (as RM0440 40.5.5 gives them with the character in RDR), RDR pops it;
    ICR clears the flags of the head word."""

    def __init__(self):
        self.rx, self.sent = [], []

    def read(self, g, off):
        if off == 0x1C:
            v = (1 << 7) | (1 << 6)
            if self.rx:
                v |= (1 << 5) | self.rx[0][1]
            return v
        if off == 0x24:
            return self.rx.pop(0)[0] if self.rx else 0
        return g.r(USART1 + off)

    def write(self, g, off, v):
        if off == 0x28:
            self.sent.append(v & 0x1FF)
        if off == 0x20 and self.rx:
            self.rx[0] = (self.rx[0][0], self.rx[0][1] & ~v & 0xF)


def decode_cr1(v):
    return {"CPHA": v & 1, "CPOL": (v >> 1) & 1, "MSTR": (v >> 2) & 1, "BR": (v >> 3) & 7, "SPE": (v >> 6) & 1,
            "LSBFIRST": (v >> 7) & 1, "SSI": (v >> 8) & 1, "SSM": (v >> 9) & 1}


def pin_af(afrl, moder, pin):
    return (moder >> (2 * pin)) & 3, (afrl >> (4 * pin)) & 15


if __name__ == "__main__":
    sys.exit("import this module; see check_fw.py")
