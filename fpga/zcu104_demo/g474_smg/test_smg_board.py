# spi_master_gen.pe(핀 define 만 바꿈)를 모드 0~3 과 LSB first 로 돌리고 test_spi 의 SPI slave 모델(모드 정의로 쓴 모델)을 G474 자리에 물려 프레임별 예측을 쓰는 cocotb 시험
"""Prediction of the spi_master_gen board run against the G474's SPI1 slave (main_smg.c).

Chip: firmware/spi_master_gen.pe with SCK = P2, MOSI = P0, MISO = P1, CS = P3 (PADS bit 17 on
the board), HALF 25 ticks (500 kHz), the MODE of each case of smg_cases.json. The host sends
one CS frame of 8 bytes as two transfers of 4 (FLAGS KEEP, then 0) and reads the 8 MISO bytes.
The G474 side is test/test_spi.py's SpiSlave, written from the SPI mode definitions, with its
pins moved to this wiring and its reply bytes those of main_smg.c, (3Ch + 40h d + 11h i) & FFh.
It also checks the master's waveform (SCK at the CPOL level whenever CS changes, the half
periods, MOSI setup and hold). Writes $SMG_OUT (JSON): per case the MOSI bytes the slave took,
the chip's reply, the SCK level at the CS fall and rise, and the number of SCK edges.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, FallingEdge, RisingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
import test_spi  # noqa: E402
from fw_host import load, late  # noqa: E402
from test import Bench  # noqa: E402

C = json.load(open(os.path.join(HERE, "smg_cases.json")))
D = C["defines"]
test_spi.M_SCK, test_spi.M_MOSI, test_spi.M_MISO, test_spi.M_CS = D["SCK"], D["MOSI"], D["MISO"], D["CS"]
KEEP = 0x20


def mosi_bytes(m):
    return [(0xA1 + 0x2B * m + 0x35 * i) & 0xFF for i in range(8)]


def g474_byte(m, i):
    return (0x3C + 0x40 * m + 0x11 * i) & 0xFF


async def watch(b, rec):
    sck, cs = b.line(D["SCK"]), b.line(D["CS"])
    while True:
        await FallingEdge(cs)
        f = {"idle_fall": b.level(D["SCK"]), "edges": 0}
        while True:
            await First(Edge(sck), RisingEdge(cs))
            if b.level(D["CS"]):
                break
            f["edges"] += 1
        f["idle_rise"] = b.level(D["SCK"])
        rec.append(f)


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_smg_board(dut):
    text = open(os.path.join(ROOT, "firmware", "spi_master_gen.pe"), encoding="utf8").read()
    out = {}
    for case in C["cases"]:
        m = case["mode"]
        b = Bench(dut)
        await b.start()
        b.drive(D["MISO"], None)
        slave = test_spi.SpiSlave(b, m & 3, (m >> 2) & 1, half=C["half"] * test_spi.TICK, reply=lambda k, m=m: g474_byte(m, k))
        rec = []
        w = cocotb.start_soon(watch(b, rec))
        await load(b, text, 1, defines=D, data={0: m, 1: 0, 2: C["half"], 3: 0})
        d = mosi_bytes(m)
        await b.send([KEEP, 4] + d[:4])
        got = await b.recv(4, timeout_ms=200)
        await b.send([0, 4] + d[4:])
        got += await b.recv(4, timeout_ms=200)
        await Timer(20, unit="us")
        slave.stop(); w.cancel()
        lt = await late(b)
        out[case["name"]] = {"mode": m, "mosi_sent": d, "slave_frames": slave.frames, "reply": got,
                             "g474_tx": [g474_byte(m, i) for i in range(8)], "frames": rec,
                             "slave_errors": slave.errors, "late": list(lt)}
        dut._log.info("SMG_BOARD %s: frames %s reply %s want %s cs %s errors %s late %s" % (
            case["name"], [" ".join("%02x" % x for x in f) for f in slave.frames], " ".join("%02x" % x for x in got),
            " ".join("%02x" % g474_byte(m, i) for i in range(8)), rec, slave.errors, lt))
        assert slave.frames == [d] and got == [g474_byte(m, i) for i in range(8)] and not slave.errors and lt == (0, 0), case["name"]
    if os.environ.get("SMG_OUT"):
        json.dump({"rule": C["rule"], "source": "test_smg_board.py (RTL of src/, icarus)", "cases": out},
                  open(os.environ["SMG_OUT"], "w"), indent=1)
