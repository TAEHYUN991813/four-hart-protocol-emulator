# STM8 SWIM 호스트 펌웨어(fw/swim.pe)를 UM0470 으로 쓴 STM8 대상 모델(진입 순서 확인, 동기 프레임, ACK, ROTF/WOTF)에 붙여 판정하고 sigrok 기대값을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row swim (heldout/sigrok_list/PLAN_sigrok_list.md, row 46). The chip is the
debugger; the test models the STM8 device side, written from ST UM0470 (from memory of the
document, not at hand in this session): the device waits for the entry sequence (4
periods at 1 kHz, then 4 at 2 kHz), answers with a synchronization frame of 128 SWIM
clocks low (16 us, SWIM clock HSI/2 = 8 MHz), then takes low-speed bits of 22 SWIM clocks
(2.75 us; a short low of 2 clocks = 1, a long low of 20 clocks = 0); a host frame is start
bit 0, 3 command bits or 8 data bits MSB first and an even parity bit, answered by the
device with ACK (1) or NACK (0, on a wrong start or parity bit); ROTF = command 001, byte
count N, address bytes E, H, L, then N byte frames from the device (start bit 1), each
acknowledged by the host; WOTF = 010, N, E, H, L, then N byte frames from the host."""
import json
import os
import sys

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ROW_FW", os.path.join(HERE, "..", "heldout", "sigrok_list", "fw", "swim.pe"))
OUT = os.environ.get("ROW_OUT")
SW = 0
CLK_NS = 20
TSW = 125.0              # SWIM clock period, ns (8 MHz)
BIT = 22 * TSW           # 2750 ns


def now():
    return get_sim_time("ns")


class Device:
    def __init__(self, b, mem):
        self.b, self.mem, self.line = b, dict(mem), b.line(SW)
        self.err, self.log, self.periods, self.lows = None, [], [], {0: [], 1: []}
        self.flip_at = None
        self.task = cocotb.start_soon(self.run())

    async def sbit(self, v):
        self.b.drive(SW, 0)
        await Timer(2 * TSW if v else 20 * TSW, unit="ns")
        self.b.drive(SW, None)
        await Timer(20 * TSW if v else 2 * TSW, unit="ns")

    async def rbits(self, n):
        """n bits from the host: each starts at its falling edge; the low length decides."""
        out, t_prev = [], None
        self.falls = []
        for i in range(n):
            await FallingEdge(self.line)
            t0 = now()
            self.falls.append(t0)
            if t_prev is not None:
                self.periods.append(t0 - t_prev)
            t_prev = t0
            await RisingEdge(self.line)
            low = now() - t0
            v = 1 if low < 11 * TSW else 0
            self.lows[v].append(low)
            out.append(v)
        self.t_last = t_prev
        return out

    async def ack(self, ok):
        # the acknowledge follows the end of the host's parity bit
        await Timer(max(0.0, self.t_last + BIT - now()), unit="ns")
        await self.sbit(1 if ok else 0)

    async def rframe(self, n):
        bits = await self.rbits(1 + n + 1)
        val = int("".join(map(str, bits[1:1 + n])), 2)
        falls = list(self.falls)
        ok = bits[0] == 0 and sum(bits[1:1 + n]) % 2 == bits[-1]
        await self.ack(ok)
        if not ok:
            self.err = self.err or f"host frame {bits} rejected"
        return val, ok

    async def tframe(self, v):
        await Timer(BIT, unit="ns")
        par = bin(v).count("1") & 1
        for bit in [1] + [(v >> (7 - i)) & 1 for i in range(8)] + [par]:
            await self.sbit(bit)
        a = await self.rbits(1)
        if a != [1]:
            self.err = self.err or f"host did not ACK device byte {v:#04x}"

    async def run(self):
        rises = []
        while True:
            await RisingEdge(self.line)
            rises.append(now())
            if len(rises) >= 9:
                d = [b - a for a, b in zip(rises[-9:], rises[-8:])]
                if all(abs(x - 1e6) < 2e4 for x in d[:4]) and all(abs(x - 5e5) < 1e4 for x in d[4:]):
                    break
        self.log.append("entry")
        await Timer(1000, unit="ns")
        self.b.drive(SW, 0)
        await Timer(128 * TSW, unit="ns")
        self.b.drive(SW, None)
        while True:
            c, ok = await self.rframe(3)
            if not ok:
                continue
            if c == 0:
                self.log.append("SRST")
                continue
            n, ok1 = await self.rframe(8)
            e, ok2 = await self.rframe(8)
            h, ok3 = await self.rframe(8)
            lo, ok4 = await self.rframe(8)
            addr = e << 16 | h << 8 | lo
            if c == 2:
                data = []
                for i in range(n):
                    v, okd = await self.rframe(8)
                    falls = self.falls
                    if self.flip_at is None and v == 0xA0:
                        # bit 7 of the first data byte (a 1): its high part made low -> 0
                        self.flip_at = {"ch": "p0", "t_ns": int(falls[1] + 500), "dur_ns": 1500}
                    self.mem[addr + i] = v
                    data.append(v)
                self.log.append(("WOTF", addr, data))
            elif c == 1:
                data = [self.mem.get(addr + i, 0) for i in range(n)]
                for v in data:
                    await self.tframe(v)
                self.log.append(("ROTF", addr, data))


async def frame(b, cmd, timeout_ms=1):
    await b.send(cmd)
    return await b.recv(1, timeout_ms=timeout_ms)


async def wotf(b, addr, data):
    acks = await frame(b, [0x12]) + await frame(b, [0x20, len(data)])
    for a in (addr >> 16, (addr >> 8) & 0xFF, addr & 0xFF):
        acks += await frame(b, [0x20, a])
    for v in data:
        acks += await frame(b, [0x20, v])
    return acks


async def rotf(b, addr, n):
    acks = await frame(b, [0x11]) + await frame(b, [0x20, n])
    acks += await frame(b, [0x20, addr >> 16]) + await frame(b, [0x20, (addr >> 8) & 0xFF])
    await b.send([0x28, addr & 0xFF, n])
    r = await b.recv(1 + 2 * n, timeout_ms=1)
    return acks + r[:1], r[1::2], r[2::2]


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_swim(dut):
    """Entry and sync; WOTF 0xA0 to SWIM_CSR (0x007F80); ROTF 2 bytes of 0x004800; WOTF 0x12
    0x34 to RAM 0x000100 and ROTF of them; every bit inside the low-speed timing, every
    frame acknowledged."""
    b = Bench(dut)
    await b.start()
    b.drive(SW, None)
    dev = Device(b, {0x004800: 0x5A, 0x004801: 0xA5})
    with open(FW, encoding="utf8") as f:
        await load(b, f.read(), 1)
    assert await frame(b, [0xE0], timeout_ms=10) == [1], "no sync frame seen by the chip"
    acks = await wotf(b, 0x007F80, [0xA0])
    a2, d2, s2 = await rotf(b, 0x004800, 2)
    acks += a2 + await wotf(b, 0x000100, [0x12, 0x34])
    a3, d3, s3 = await rotf(b, 0x000100, 2)
    acks += a3
    await Timer(20, unit="us")
    assert dev.err is None, dev.err
    assert all(a == 1 for a in acks), acks
    assert d2 == [0x5A, 0xA5] and d3 == [0x12, 0x34] and s2 == [1, 1] and s3 == [1, 1], (d2, s2, d3, s3)
    assert dev.mem[0x007F80] == 0xA0
    # host bit timing (UM0470 low speed): period 22 SWIM clocks, lows of 2 and 20
    per = [p for p in dev.periods if p < 1.5 * BIT]
    assert all(21 * TSW <= p <= 23 * TSW for p in per), (min(per), max(per))
    assert all(1 * TSW <= x <= 3 * TSW for x in dev.lows[1]) and all(19 * TSW <= x <= 21 * TSW for x in dev.lows[0]), \
        (min(dev.lows[1]), max(dev.lows[1]), min(dev.lows[0]), max(dev.lows[0]))
    dut._log.info(f"SWIM device log {dev.log}; host bit period {min(per)}..{max(per)} ns")
    expect = ["synchronization frame", "enter sequence", "synchronization frame",
              "write on-the-fly", "byte count 0x01", "address 0x007f80", "0xa0",
              "read on-the-fly", "byte count 0x02", "address 0x004800", "0x5a", "0xa5",
              "write on-the-fly", "byte count 0x02", "address 0x000100", "0x12", "0x34",
              "read on-the-fly", "byte count 0x02", "address 0x000100", "0x12", "0x34"]
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as fo:
            json.dump({"pd": "swim:swim=p0", "ann": "swim=enterseq:cmd:bytes:address:data-write:data-read",
                       "expect": expect, "flip": dev.flip_at or {}, "speed": "규격 (저속 비트 2.76 us)"},
                      fo, ensure_ascii=False, indent=1)
