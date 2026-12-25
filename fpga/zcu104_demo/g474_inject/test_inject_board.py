# inject_spi.pe(핀 define 만 바꿈)를 G474 SPI1 slave 의 판정 규칙(비트 수, 바이트 수, CRC-8)을 옮긴 모델 상대로 시나리오마다 돌려 프레임별 예측을 쓰는 cocotb 시험
"""Prediction of the inject_spi board run: the chip's SPI injector against the G474 as SPI
device (main_inject.c).

Chip: firmware/inject_spi.pe with SCK = P2, MOSI = P0, MISO = P1, CS = P3 (PADS bit 17 on the
board), H = 25 ticks (500 kHz), LEN 4, MAX 8, the cases of inject_cases.json. The device model
follows main_inject.c rule for rule (and the SPI device model of test/test_inject.py, from
which the rules come): a frame is CS low; its bit count is the number of SCK rises; the bytes
are the full bytes, MSB first, taken at the rises; a frame of 16 bits whose first byte is 0x05
is a status read and gets the last data frame's status as its second MISO byte; any other
frame is a data frame whose status is 2 if the bit count is not a multiple of 8, else 4 if it
is not LEN + 1 bytes, else 1 if the CRC-8 (polynomial 07h, initial 0) of the first LEN bytes
is not the last byte, else 0. MISO bytes that carry no status are 00h, as the G474 sends them.
Writes $INJ_OUT (JSON): per case the chip's TRY, RES and table counts, and every frame.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, FallingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
from fw_host import load, mem  # noqa: E402
from test import Bench  # noqa: E402

C = json.load(open(os.path.join(HERE, "inject_cases.json")))
SCK, MOSI, MISO, CS = (C["defines"][k] for k in ("SCK", "MOSI", "MISO", "CS"))
LEN = len(C["payload"])


def crc8(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


class G474Device:
    def __init__(self, b):
        self.b, self.frames, self.status = b, [], 0
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        lsck, lcs = b.line(SCK), b.line(CS)
        while True:
            await FallingEdge(lcs)
            out = [0] * 8 + [(self.status >> (7 - i)) & 1 for i in range(8)]
            bits = []
            b.drive(MISO, out[0])
            while True:
                await First(Edge(lsck), Edge(lcs))
                if b.level(CS) == 1:
                    break
                if b.level(SCK) == 1:
                    bits.append(b.level(MOSI))
                elif len(bits) < len(out):
                    b.drive(MISO, out[len(bits)])
            b.drive(MISO, None)
            nb = len(bits)
            byts = [sum(x << (7 - i) for i, x in enumerate(bits[8 * k:8 * k + 8])) for k in range(nb // 8)]
            if nb == 16 and byts[0] == 0x05:
                self.frames.append({"kind": "status", "bits": nb, "bytes": byts, "sent": self.status})
            else:
                st = 2 if nb % 8 else (4 if len(byts) != LEN + 1 else (1 if crc8(byts[:LEN]) != byts[LEN] else 0))
                self.status = st
                self.frames.append({"kind": "data", "bits": nb, "bytes": byts, "status": st})


def settings(case):
    d = {0: C["H"], 1: LEN, 2: C["max"]}
    d.update({8 + i: v for i, v in enumerate(C["payload"])})
    for i in range(4):
        e = case["table"][i] if i < len(case["table"]) else [0, None, 0, 0, 0]
        pos, typ, bit, val, cnt = e
        t = C["types"][typ] if typ else 0
        for j, v in enumerate((pos, t | (bit << 4), val, cnt)):
            d[0x10 + 4 * i + j] = v
    return d


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_inject_board(dut):
    text = open(os.path.join(ROOT, "firmware", "inject_spi.pe"), encoding="utf8").read()
    out = {}
    for case in C["cases"]:
        b = Bench(dut)
        await b.start()
        b.drive(MISO, None)
        dev = G474Device(b)
        await load(b, text, 1, defines=C["defines"], data=settings(case))
        await b.send([1])
        res = (await b.recv(1, timeout_ms=200))[0]
        tries = (await mem(b, 3))[0]
        cnts = [(await mem(b, 0x13 + 4 * i))[0] for i in range(4)]
        await Timer(20, unit="us")
        dev.task.cancel()                       # one device per case: the next case starts clean
        b.drive(MISO, None)
        out[case["name"]] = {"try": tries, "res": res, "counts": cnts, "frames": list(dev.frames)}
        dut._log.info("INJ_BOARD %s: TRY %d RES %d counts %s frames %s" % (case["name"], tries, res, cnts,
              [(f["kind"], f["bits"], f.get("status", f.get("sent"))) for f in dev.frames]))
    if os.environ.get("INJ_OUT"):
        json.dump({"rule": C["rule"], "source": "test_inject_board.py (RTL of src/, icarus)", "cases": out},
                  open(os.environ["INJ_OUT"], "w"), indent=1)
