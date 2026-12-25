# W25Q, FRAM, SD-SPI 장치 흉내 펌웨어(핀 define 만 바꿈)를 G474 SPI1 master 모델로 spidev_seq.json 순서대로 돌려 응답 바이트 예측을 쓰는 cocotb 시험
"""Prediction of the SPI device bundle on the board.

Chip: firmware/<fw> of each device with its pin defines only (spidev_seq.json), loaded by
the host as the board does (pehost.Chip on host_cocotb; frame buffer and data memory presets
first). Host model: the G474's SPI1 master in mode 0 (as ../pel_sweep/test_pel_sweep_g474.py:
MOSI set at the SCK fall, MISO read 5 ns before the SCK rise, SCK not locked to the chip
clock) at SCK 144 MHz / APB2 divider / 2^(BR + 1), CS a GPIO, 2 us between transactions,
bytes back to back. The steps of spidev_seq.json run in order; a P step repeats its
transaction until the condition holds. Writes the replies to $SPIDEV_OUT (merged into spidev_prediction_20261123.json by
run_sim.sh); prints 'SPIDEV ...' lines.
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
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

MOSI, MISO, SCK, CS = 0, 1, 2, 3
SETUP_PS = 5000
GAP_US = 2


def half_ps(br, div):
    return round(1e12 / (144e6 / div / 2 ** (br + 1)) / 2)


async def xfer(b, tx, hp, lead=False, hold_low=False, start_low=False):
    if not lead and not start_low:
        b.drive(CS, 0)
        await Timer(1, unit="us")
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
    await Timer(hp, unit="ps")
    if not hold_low:
        b.drive(CS, 1)
        await Timer(GAP_US, unit="us")
    return rx


async def run_dev(dut, b, name, d):
    text = open(os.path.join(ROOT, "firmware", d["fw"]), encoding="utf8").read()
    words, labels = assemble(text, d["defines"])
    await b.xfer([0x01, 0])                                      # stop, then the presets
    if d.get("frame"):
        fr = d["frame"]
        for w in range(0, len(fr), 32):
            await b.xfer([0x40, w // 2] + fr[w:w + 32])          # ETH_W at word w/2
    for a, v in d.get("data", {}).items():
        await b.xfer([0x12, int(a, 16)] + v)                     # DATA_W
    await b.run_program(text=text, defines=d["defines"], harts=3 if "hart1" in labels else 1)
    await ClockCycles(dut.clk, 2000)
    hp = half_ps(d["br"], d["apb2div"])
    out, low = [], False
    for i, s in enumerate(d["steps"]):
        if s["t"] == "T":
            rx = await xfer(b, s["tx"], hp, lead=s.get("lead", 0) == 1, hold_low=s["hold"], start_low=low)
            low = s["hold"]
            rec = {"step": i, "name": s["name"], "rx": rx}
        else:
            polls, first = 0, None
            while True:
                rx = await xfer(b, s["tx"], hp, hold_low=True, start_low=True) if low else \
                    await xfer(b, s["tx"], hp)
                polls += 1
                first = rx if first is None else first
                if rx[s["at"]] & s["mask"] == s["val"] or polls >= s["max"]:
                    break
            if low and not s["hold"]:
                b.drive(CS, 1)
                await Timer(GAP_US, unit="us")
                low = False
            rec = {"step": i, "name": s["name"], "first": first, "last": rx, "polls": polls,
                   "done": rx[s["at"]] & s["mask"] == s["val"]}
        out.append(rec)
        short = rec.get("rx", rec.get("last"))
        dut._log.info("SPIDEV %s %d %s: %s%s" % (name, i, s["name"], " ".join("%02x" % x for x in short[:24]),
                                                 " ... (%d bytes)" % len(short) if len(short) > 24 else "")
                      + ("" if s["t"] == "T" else " polls %d done %s" % (rec["polls"], rec["done"])))
    return out


@cocotb.test(timeout_time=20000, timeout_unit="ms")
async def test_spidev_board(dut):
    seq = json.load(open(os.path.join(HERE, "spidev_seq.json")))
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 1)
    res = {}
    only = os.environ.get("SPIDEV_ONLY")
    for name, d in seq["devices"].items():
        if only and name != only:
            continue
        res[name] = await run_dev(dut, b, name, d)
    if os.environ.get("SPIDEV_OUT"):
        with open(os.environ["SPIDEV_OUT"], "w") as f:
            json.dump({"rule": "spidev-board-v1", "source": "test_spidev_board.py (RTL of src/, icarus)",
                       "results": res}, f, indent=1)
            f.write("\n")
