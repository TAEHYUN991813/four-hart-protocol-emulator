# smbus_host.pe 와 inject_i2c.pe 를 그대로(P0 SCL, P1 SDA) i2c_cases.json 순서로 돌리고, test_smbus 의 SMBus target 모델(사양으로 쓴 모델)을 G474 I2C2 자리에 물려 칩 결과와 버스 바이트를 예측으로 쓰는 cocotb 시험
"""Prediction of the I2C/SMBus board run against the G474's I2C2 target (main_i2c.c).

Chip: firmware/smbus_host.pe and firmware/inject_i2c.pe unchanged (SCL = P0, SDA = P1, the
board's wiring A), one hart, loaded in turn as i2c_cases.json says. The G474's place is
taken by test/test_smbus.py's Target, written from SMBus 3.2 (6.4, 6.5), at address 42h with
the registers main_i2c.c presets; for the step that reads command F0h its PEC is XORed with
5Ah, as main_i2c.c sends it. A sniffer records every transaction on the bus: START, every
byte with its ACK bit, repeated STARTs, STOP. Writes $I2C_OUT (JSON): per step the chip's
reply (smbus_host: data and STATUS; inject_i2c: TRY, RES, table count) and the transactions.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
import test_smbus  # noqa: E402
from fw_host import load, mem  # noqa: E402
from test import Bench  # noqa: E402

C = json.load(open(os.path.join(HERE, "i2c_cases.json")))
REGS = {c: (c << 8) | (c ^ 0xFF) for c in range(256)}


async def sniff(bus, out):
    scl, sda = bus.line(bus.scl), bus.line(bus.sda)
    ps, pd = bus.level(bus.scl), bus.level(bus.sda)
    cur, bits = None, []
    while True:
        await First(Edge(scl), Edge(sda))
        s, d = bus.level(bus.scl), bus.level(bus.sda)
        if s and ps and d != pd:
            if d == 0:                       # START or repeated START
                if cur is None:
                    cur = []
                else:
                    cur.append("Sr")
                bits = []
            elif cur is not None:            # STOP
                out.append(cur)
                cur = None
        elif s and not ps and cur is not None:
            bits.append(d)
            if len(bits) == 9:
                cur.append([int("".join(map(str, bits[:8])), 2), "A" if bits[8] == 0 else "N"])
                bits = []
        ps, pd = s, d


@cocotb.test(timeout_time=3000, timeout_unit="ms")
async def test_i2c_board(dut):
    b = Bench(dut)
    await b.start()
    bus = test_smbus.Bus(b, 0, 1)
    tgt = test_smbus.Target(bus, C["addr"], dict(REGS))
    wire = []
    cocotb.start_soon(sniff(bus, wire))
    texts = {n: open(os.path.join(ROOT, "firmware", n + ".pe"), encoding="utf8").read() for n in ("smbus_host", "inject_i2c")}
    out = []
    for st in C["steps"]:
        n0 = len(wire)
        tgt.bad_pec = C["bad_pec_xor"] if st["fw"] == "smbus_host" and st["w"][:1] == [C["bad_pec_cmd"]] and st["rlen"] else 0
        if st["fw"] == "smbus_host":
            await load(b, texts["smbus_host"], 1, data={a: 0 for a in range(7)})   # defaults (the last step may have left Q etc.)
            await ClockCycles(dut.clk, 40)
            await b.send([0x81 if st["pec"] else 0x01, st["addr"], len(st["w"]), st["rlen"]] + st["w"])
            r = await b.recv(st["rlen"] + 1, timeout_ms=60)
            chip = {"data": r[:-1], "status": r[-1]}
        else:
            data = {0: st["q"], 1: len(st["wl"]), 2: st["rl"], 3: st["max"], 6: st["pec"]}
            data.update({8 + i: v for i, v in enumerate(st["wl"])})
            for i in range(4):
                e = st["table"][i] if i < len(st["table"]) else [0, 0, 0, 0, 0]
                pos, typ, bit, val, cnt = e
                data.update({0x10 + 4 * i: pos, 0x11 + 4 * i: typ | (bit << 4), 0x12 + 4 * i: val, 0x13 + 4 * i: cnt})
            await load(b, texts["inject_i2c"], 1, data=data)
            await b.send([1])
            res = (await b.recv(1, timeout_ms=200))[0]
            chip = {"try": (await mem(b, 4))[0], "res": res, "cnt": (await mem(b, 0x13))[0]}
        await Timer(100, unit="us")
        txns = wire[n0:]
        out.append({"name": st["name"], "chip": chip, "wire": txns})
        dut._log.info("I2C_BOARD %s: chip %s wire %s" % (st["name"], chip, txns))
    dut._log.info("I2C_BOARD target log %s regs 20h %04x 21h %04x" % (tgt.log, tgt.regs[0x20], tgt.regs[0x21]))
    if os.environ.get("I2C_OUT"):
        json.dump({"rule": C["rule"], "source": "test_i2c_board.py (RTL of src/, icarus)", "steps": out},
                  open(os.environ["I2C_OUT"], "w"), indent=1)
