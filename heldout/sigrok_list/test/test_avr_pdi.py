# AVR PDI 프로그래머 펌웨어(fw/avr_pdi.pe)를 XMEGA 설명서의 PDI 장으로 쓴 대상(장치) 모델에 붙여 판정하고 sigrok 기대값을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row avr_pdi (heldout/sigrok_list/PLAN_sigrok_list.md, row 45). The chip is the
programmer; the test models the XMEGA device side of PDI, written from the Atmel AVR XMEGA
AU manual, chapter "PDI - Program and Debug Interface" (from memory of that chapter; the
document was not at hand in this session): the device samples PDI_DATA on rising PDI_CLK
edges and drives it after falling edges; a frame is start (0), 8 bits LSB first, even
parity, two stop bits (1); the PDI is enabled after PDI_DATA has been high for 16 rising
edges of PDI_CLK; instructions LDS, LD, STS, ST, LDCS, REPEAT, STCS, KEY with the operand
sizes of the instruction set summary; the device answers after a guard time of idle bits
set by CTRL.GTVAL (0: 128, 1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6 and 7: 2); a frame with a
wrong parity or stop bit puts the device in its error state, where it ignores everything
(here until the end of the test); STATUS.NVMEN (bit 1) is set by KEY with the NVM key
0x1289AB45CDD888FF (bytes sent least significant first)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ROW_FW", os.path.join(HERE, "..", "heldout", "sigrok_list", "fw", "avr_pdi.pe"))
OUT = os.environ.get("ROW_OUT")
CLK, DAT = 0, 1
CLK_NS = 20
NVM_KEY = 0x1289AB45CDD888FF
GT = {0: 128, 1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6: 2, 7: 2}


class Device:
    """The device side of PDI over PDI_CLK / PDI_DATA."""

    def __init__(self, b, memory):
        self.b, self.mem = b, dict(memory)
        self.enabled, self.ones, self.error = False, 0, None
        self.gtval, self.nvmen, self.reset = 0, 0, 0
        self.bits, self.insn, self.tx = [], [], []
        self.frames = []          # (clock of the start bit, byte, 'P' programmer / 'D' device)
        self.rep = 0
        self.task = cocotb.start_soon(self.run())

    def frame(self, bits):
        """12 bits sampled -> byte; the frame rules of the manual."""
        assert bits[0] == 0
        val = sum(bit << i for i, bit in enumerate(bits[1:9]))
        if (sum(bits[1:9]) + bits[9]) % 2:
            self.error = f"parity error in frame {val:#04x}"
        elif bits[10] != 1 or bits[11] != 1:
            self.error = f"stop bit error in frame {val:#04x}"
        return val

    def answer(self, data):
        """Guard time of idle bits, then frames of the bytes in data."""
        q = [None] * GT[self.gtval]
        for v in data:
            par = bin(v).count("1") & 1
            q += [0] + [(v >> i) & 1 for i in range(8)] + [par, 1, 1]
            self.frames.append((None, v, "D"))
        q.append(None)
        self.tx = q

    def take(self, v):
        """One byte from the programmer, at the instruction layer."""
        self.insn.append(v)
        op, a32, a10, a30 = v >> 5, (self.insn[0] >> 2) & 3, self.insn[0] & 3, self.insn[0] & 15
        op = self.insn[0] >> 5
        n = len(self.insn)
        if op == 0:                          # LDS: address, then the device sends data
            if n == 1 + a32 + 1:
                addr = sum(x << (8 * i) for i, x in enumerate(self.insn[1:]))
                self.answer([self.mem.get(addr + i, 0) for i in range(a10 + 1)])
                self.insn = []
        elif op == 2:                        # STS: address, data
            if n == 1 + (a32 + 1) + (a10 + 1):
                addr = sum(x << (8 * i) for i, x in enumerate(self.insn[1:a32 + 2]))
                for i, x in enumerate(self.insn[a32 + 2:]):
                    self.mem[addr + i] = x
                self.insn = []
        elif op == 4:                        # LDCS
            reg = {0: self.nvmen << 1, 1: self.reset, 2: self.gtval}.get(a30, 0)
            self.answer([reg])
            self.insn = []
        elif op == 6:                        # STCS
            if n == 2:
                if a30 == 1:
                    self.reset = self.insn[1]
                elif a30 == 2:
                    self.gtval = self.insn[1] & 7
                self.insn = []
        elif op == 7:                        # KEY
            if n == 9:
                key = sum(x << (8 * i) for i, x in enumerate(self.insn[1:]))
                self.nvmen = int(key == NVM_KEY)
                self.insn = []
        else:
            self.error = f"instruction {self.insn[0]:#04x} not used by this test"

    async def run(self):
        b = self.b
        clk = b.line(CLK)
        while True:
            await Edge(clk)
            if int(clk.value) == 0:          # falling edge: the device drives
                if self.tx:
                    v = self.tx.pop(0)
                    b.drive(DAT, v)
                continue
            d = b.level(DAT)
            if self.error or self.tx:
                continue
            if not self.enabled:
                self.ones = self.ones + 1 if d else 0
                self.enabled = self.ones >= 16
                continue
            if not self.bits and d == 1:
                continue
            if not self.bits:
                self.start = now_clk()
            self.bits.append(d)
            if len(self.bits) == 12:
                v = self.frame(self.bits)
                self.bits = []
                if self.error:
                    continue
                self.frames.append((self.start, v, "P"))
                self.take(v)


async def command(b, tx, nrx):
    await b.send([len(tx), nrx] + tx)
    return await b.recv(nrx, timeout_ms=3) if nrx else []


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_avr_pdi(dut):
    """Enable, STCS CTRL (guard time 4 bits), LDCS STATUS (NVMEN 0), KEY with the NVM key,
    LDCS STATUS (NVMEN 1), LDS of the device ID byte at 0x01000090, STS 0x5A to SRAM
    0x01002000 and LDS of it back; every frame of the programmer correct for the device."""
    b = Bench(dut)
    await b.start()
    b.drive(DAT, None)
    dev = Device(b, {0x01000090: 0x1E, 0x01000091: 0x97, 0x01002000: 0x00})
    with open(FW, encoding="utf8") as f:
        await load(b, f.read(), 1, data={0x10: 0})
    key = [(NVM_KEY >> (8 * i)) & 0xFF for i in range(8)]
    steps = [([0xC2, 0x05], 0), ([0x80], 1), ([0xE0] + key, 0), ([0x80], 1),
             ([0x0C, 0x90, 0x00, 0x00, 0x01], 1), ([0x4C, 0x00, 0x20, 0x00, 0x01, 0x5A], 0),
             ([0x0C, 0x00, 0x20, 0x00, 0x01], 1)]
    got = []
    for tx, nrx in steps:
        got.append(await command(b, tx, nrx))
        assert dev.error is None, dev.error
    await Timer(50, unit="us")
    assert dev.enabled
    assert got == [[], [0x00], [], [0x02], [0x1E], [], [0x5A]], got
    assert (await mem(b, 0x10))[0] == 0, "the chip saw a frame error or no answer"
    assert dev.gtval == 5 and dev.nvmen == 1 and dev.mem[0x01002000] == 0x5A
    dut._log.info(f"PDI answers {got}, device frames {len(dev.frames)}")
    expect = ["STCS ctrl 0x05", "LDCS status 0x00", "KEY 0x%016x" % NVM_KEY, "LDCS status 0x02",
              "LDS 0x01000090 0x1e", "STS 0x01002000 0x5a", "LDS 0x01002000 0x5a"]
    # flip: bit 0 of the data byte of STCS (0x05 -> 0x04: parity error)
    st = [c for c, v, who in dev.frames if who == "P"][1]
    period = 12 * 2 * 2    # PDI_CLK period in clocks (H = 12 ticks of 2 clocks, twice)
    t0 = st + period       # the rising edge that samples data bit 0, one period after the start bit's
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as fo:
            json.dump({"pd": "avr_pdi:reset=p0:data=p1", "ann": "avr_pdi=cmd-data", "expect": expect,
                       "flip": {"ch": "p1", "t_ns": (t0 - period // 4) * CLK_NS, "dur_ns": period // 2 * CLK_NS},
                       "speed": "규격 (PDI_CLK 1.04 MHz)"}, fo, ensure_ascii=False, indent=1)
