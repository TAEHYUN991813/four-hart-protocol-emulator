# 93LC46B Microwire 흉내(eeprom93.pe, 핀 define 만 바꿈)를 G474 SPI1 master 모델(mode 0, CS active high)로 mw_seq.json 순서대로 돌려 응답 예측을 쓰는 cocotb 시험
"""Prediction of the Microwire board run. Chip: firmware/eeprom93.pe with CS = P3, CLK = P2,
DI = P0, DO = P1 (PADS bit 18 on the board), both harts, the frame buffer preset with the
words of mw_seq.json and the programming time 2500 ticks (100 us). Host model: the G474's
SPI1 master in mode 0 at 144 MHz / 2^(BR + 1), MOSI set at the CLK fall, MISO read 5 ns
before the rise; CS a GPIO, active HIGH for Microwire: raised 1 us before the first edge,
lowered half a period after the last fall, 2 us low between steps. Writes $MW_OUT with every
reply and the chip's counters C_PRG and C_REF after the run.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
from fw_host import mem  # noqa: E402
from test import Bench  # noqa: E402

MOSI, MISO, SCK, CS = 0, 1, 2, 3
SETUP_PS = 5000


async def bytes_out(b, tx, hp):
    rx = []
    for byte in tx:
        v = 0
        for k in range(7, -1, -1):
            b.drive(MOSI, (byte >> k) & 1)
            await Timer(hp - SETUP_PS, unit="ps")
            v = (v << 1) | b.level(MISO)
            await Timer(SETUP_PS, unit="ps")
            b.drive(SCK, 1)
            await Timer(hp, unit="ps")
            b.drive(SCK, 0)
        rx.append(v)
    return rx


@cocotb.test(timeout_time=20000, timeout_unit="ms")
async def test_mw_board(dut):
    seq = json.load(open(os.path.join(HERE, "mw_seq.json")))
    d = seq["device"]
    text = open(os.path.join(ROOT, "firmware", d["fw"]), encoding="utf8").read()
    b = Bench(dut)
    await b.start()
    b.drive(CS, 0)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    await b.xfer([0x01, 0])
    fr = d["frame"]
    for w in range(0, len(fr), 32):
        await b.xfer([0x40, w // 2] + fr[w:w + 32])
    for a, v in d["data"].items():
        await b.xfer([0x12, int(a, 16)] + v)
    await b.run_program(text=text, defines=d["defines"], harts=d["harts"])
    await ClockCycles(dut.clk, 2000)
    hp = round(1e12 / (144e6 / d["apb2div"] / 2 ** (d["br"] + 1)) / 2)
    out = []
    for i, s in enumerate(seq["steps"]):
        b.drive(CS, 1)
        await Timer(1, unit="us")
        if s["t"] == "T":
            rx = await bytes_out(b, s["tx"], hp)
            rec = {"step": i, "name": s["name"], "rx": rx}
        else:
            polls = 0
            while True:
                rx = await bytes_out(b, s["tx"], hp)
                polls += 1
                if rx[s["at"]] & s["mask"] == s["val"] or polls >= s["max"]:
                    break
            rec = {"step": i, "name": s["name"], "last": rx, "polls": polls, "done": rx[s["at"]] & s["mask"] == s["val"]}
        await Timer(hp, unit="ps")
        b.drive(CS, 0)
        await Timer(2, unit="us")
        out.append(rec)
        dut._log.info("MW %d %s: %s%s" % (i, s["name"], " ".join("%02x" % x for x in rec.get("rx", rec.get("last"))),
                                          "" if s["t"] == "T" else " polls %d done %s" % (rec["polls"], rec["done"])))
    await Timer(50, unit="us")
    cnt = await mem(b, 0x08, 2)
    dut._log.info("MW counters C_PRG %d C_REF %d" % (cnt[0], cnt[1]))
    if os.environ.get("MW_OUT"):
        json.dump({"rule": "mw-board-v1", "source": "test_mw_board.py (RTL of src/, icarus)", "steps": out,
                   "c_prg": cnt[0], "c_ref": cnt[1]}, open(os.environ["MW_OUT"], "w"), indent=1)
