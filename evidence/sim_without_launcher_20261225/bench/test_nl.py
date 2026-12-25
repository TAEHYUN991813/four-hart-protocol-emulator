# test_ka.py 의 사본: 같은 호스트로 고른 펌웨어(NL_FW)의 자기 탐색을 돌리고, 필요하면 비트 길이를 제어 포트로 알려 주는 cocotb 시험
"""Simulation of the known-answer experiment.

The chip firmware is the frozen one of K3b (fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe). The
host is a timer-driven SPI master, as the new STM32G474 firmware: one bit period is T ticks of
1 / 144 MHz, SCK falls at 0 and rises at T // 2, MOSI changes MOSI_NS after the fall, and MISO is read
S ticks after the fall (an SPI peripheral would read at the rise, S = T / 2). One search is what
g474_spi_master/main_autooff2.c does: a lock read, a pause, 48 rounds of a 5-byte read and a 5-byte
write of the same four bytes, then the 10-byte result read. Searches follow each other on one chip
that is loaded once; CS stays high for RESTART_US before each, which clears the chip's data memory.

KA_SETS="T,S;T,S;..." gives the settings. Lines: 'KA SIM T S lo hi off chip_bitmap host_bitmap n_diff'.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

sys.path.insert(0, os.path.join(os.getcwd(), "..", "tools"))
sys.path.insert(0, os.getcwd())
from test import Bench  # noqa: E402

TICK_PS = 1e12 / 144e6
MOSI, MISO, SCK, CS = 0, 1, 2, 3
MOSI_PS = 45000
LEAD_PS, TRAIL_PS = 3_000_000, 1_500_000
GAP_US, PAUSE_US, RESTART_US = float(os.environ.get("KA_GAP_US", "40")), 200, 600
READ = [0x80, 0, 0, 0, 0]
RES = [0x80] + [0] * 9
REGS = [0xA5, 0x5A, 0xC3, 0x3C]
SETS = [tuple(int(x) for x in s.split(",")) for s in os.environ["KA_SETS"].split(";") if s]


def s8(v):
    return v - 256 if v > 127 else v


async def xfer(b, data, T, S):
    """n bytes, mode 0, MSB first; the times are taken from the start of the first bit, so they do not add up errors"""
    bits = [(byte >> k) & 1 for byte in data for k in range(7, -1, -1)]
    n, got = len(bits), [0] * len(bits)
    ev = []
    for i in range(n):
        t0 = round(i * T * TICK_PS)
        ev.append((round((i * T + T // 2) * TICK_PS), 1, "rise", i))
        ev.append((round((i * T + S) * TICK_PS), 0, "read", i))
        ev.append((round((i + 1) * T * TICK_PS), 2, "fall", i))
        if i:
            ev.append((t0 + MOSI_PS, 3, "mosi", i))
    ev.sort()
    b.drive(MOSI, bits[0])
    b.drive(CS, 0)
    await Timer(LEAD_PS, unit="ps")
    now = 0
    for t, _, what, i in ev:
        if t > now:
            await Timer(t - now, unit="ps")
            now = t
        if what == "read":
            got[i] = b.level(MISO)
        elif what == "mosi":
            b.drive(MOSI, bits[i])
        else:
            b.drive(SCK, 1 if what == "rise" else 0)
    await Timer(TRAIL_PS, unit="ps")
    b.drive(CS, 1)
    return [int("".join(map(str, got[8 * k:8 * k + 8])), 2) for k in range(n // 8)]


async def search(b, T, S):
    await Timer(RESTART_US, unit="us")
    await xfer(b, READ, T, S)
    await Timer(PAUSE_US, unit="us")
    host = 0
    for k in range(48):
        got = await xfer(b, READ, T, S)
        host |= (got[1:] == REGS) << k
        await Timer(GAP_US, unit="us")
        await xfer(b, [0x00] + got[1:], T, S)
        await Timer(GAP_US, unit="us")
    res = await xfer(b, RES, T, S)
    chip = sum(res[1 + i] << (8 * i) for i in range(6))
    return host, chip, res


@cocotb.test(timeout_time=4000, timeout_unit="ms")
async def test_nl(dut):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    with open(os.environ["NL_FW"], encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    harts = int(os.environ.get("NL_HARTS", "1"))
    await b.run_program(text=text, harts=harts)
    told = float(os.environ.get("NL_TOLD", "0"))
    if told:                                     # the bit length, given to the chip as a CPU gives it to a PIO program
        v = round(told * 50 / 144 * 256)
        await b.xfer([0x01, 0])
        await b.xfer([0x12, 0x10, v & 255, v >> 8])
        await b.xfer([0x01, 4])
        await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, 100)
    for T, S in SETS:
        host, chip, res = await search(b, T, S)
        dut._log.info(f"KA SIM T {T} S {S} lo {s8(res[7])} hi {s8(res[8])} off {s8(res[9])} chip {chip:012x} host {host:012x} n_diff {bin(host ^ chip).count('1')} rx0 {res[0]:02x}")
