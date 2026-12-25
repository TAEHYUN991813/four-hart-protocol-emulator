# uart_gen.pe(TX P0, RX P1 그대로)를 uart_cases.json 형식마다 돌리고, test_uart 의 선로 모델(프레임 정의로 쓴 모델)을 G474 USART1 자리에 두어 두 방향의 바이트를 예측으로 쓰는 cocotb 시험
"""Prediction of the UART board run against the G474's USART1 (main_uart.c, SWAP).

Chip: firmware/uart_gen.pe unchanged (TX = P0, RX = P1, both harts), with BIT, NBITS, PAR
and STOP of each format of uart_cases.json. Per format the host gives the chip n bytes to
send, (C3h + 29h i) masked to the data bits; the G474 side sends n bytes, (35h + 4Bh i)
masked (g474_n bytes where the format gives it), at its own bit time (144 MHz / BRR, not
the chip's). The G474's place is taken by
test/test_uart.py's line model, written from the asynchronous frame definition: a receiver
that samples each bit in its middle (LineMonitor.decode) and a sender (frame_levels,
drive_levels). Writes $UART_OUT (JSON): per format the frames the receiver decoded from the
chip (value, parity, stop) and the chip's report bytes for the G474's frames.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
import test_uart as tu  # noqa: E402

C = json.load(open(os.path.join(HERE, "uart_cases.json")))


def chip_bytes(f):
    return [(0xC3 + 0x29 * i) & ((1 << f["nbits"]) - 1) for i in range(C["n"])]


def g474_bytes(f):
    return [(0x35 + 0x4B * i) & ((1 << f["nbits"]) - 1) for i in range(f.get("g474_n", C["n"]))]


@cocotb.test(timeout_time=3000, timeout_unit="ms")
async def test_uart_board(dut):
    b = await tu.new_bench(dut)
    out = {}
    for f in C["formats"]:
        n = C["n"]
        tx = chip_bytes(f)
        mon = tu.LineMonitor(b, tu.TX)
        await tu.uart_run(b, f["bit"], f["nbits"], f["par"], f["stop"], 0, tx[:4])
        await tu.wait_ready(b)
        await b.send(tx[4:])
        g_bit_ps = round(1e12 * f["brr"] / 144e6)
        levels, expect = [], []
        for c in g474_bytes(f):
            lv = tu.frame_levels(c, f["nbits"], f["par"], f["stop"])
            levels += lv
            expect += tu.report(*tu.model_receive(lv, f["nbits"], f["par"]))
        await Timer(20, unit="us")
        sender = cocotb.start_soon(tu.drive_levels(b, levels + [1], g_bit_ps))
        got = await tu.read_n(b, len(expect), len(levels) * g_bit_ps / 1e6 + 100)
        await sender
        await Timer(round(n * (3 + f["nbits"] + f["stop"]) * f["bit"] * tu.TICK_PS / 1e6) + 40, unit="us")
        frames = mon.decode(f["bit"] * tu.TICK_PS, f["nbits"], f["par"], f["stop"])
        mon.stop()
        got += await tu.read_n(b, 1, 2)
        late = await tu.late_flags(b)
        out[f["name"]] = {"chip_sent": tx, "g474_rx": [{"value": x["value"], "parity": x["parity"], "stop": x["stop"]} for x in frames],
                          "g474_sent": g474_bytes(f), "chip_report": got, "chip_report_want": expect, "late": list(late)}
        dut._log.info("UART_BOARD %s: G474 receives %s, chip reports %s (want %s) late %s" % (
            f["name"], [(x["value"], x["parity"], x["stop"]) for x in frames], got, expect, late))
        assert [x["value"] for x in frames] == tx and all(x["parity"] and x["stop"] for x in frames), f["name"]
        assert got == expect and late == (0, 0), f["name"]
    if os.environ.get("UART_OUT"):
        json.dump({"rule": C["rule"], "source": "test_uart_board.py (RTL of src/, icarus)", "formats": out},
                  open(os.environ["UART_OUT"], "w"), indent=1)
