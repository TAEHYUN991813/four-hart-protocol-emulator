# 네 hart 동시 실행(SPI-SU, UART, WS2812, DShot)을 ZCU104 보드와 같은 host 순서로 시뮬레이션해 capture 원자료 예측 파일을 만드는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Four harts at once, as the ZCU104 board will run them (K2 of the review), on the RTL in src/.

| hart | firmware | pins |
|---|---|---|
| core 0 hart 0 | SPI master through the shift unit (`SPI_FW` of test_su_chip.py, as test_four_protocols) | P0 MOSI, P1 MISO, P2 SCK, P3 CS |
| core 0 hart 1 | UART transmitter (hart 0 of firmware/uart.pe, TX = 4, as test_four_protocols) | P4 |
| core 1 hart 2 | WS2812 (firmware/ws2812.pe, DIN = 5; the count and bytes from data memory, no answer byte) | P5 |
| core 1 hart 3 | DShot600 (firmware/dshot.pe from data memory, as test_four_protocols) | P7 |

The board has no device on the other side: in loop mode (PADS bit 16) every pin is the
FPGA's model of a Tiny Tapeout pad, the wired AND of the chip and the host with a pull-up.
So here no bench model answers either: every line is released and pulled up by tb.v (MISO
reads 1, the SPI bytes stored are FF). The host side is pehost.Chip on host_cocotb's pin
layer, running fpga/zcu104_demo/four_harts/four_seq.py, the sequence the board runs with
pe_demo's DemoChip: load both cores, SU_OWN, the UART bytes into the core 0 FIFO, CAP_CFG
(deep, prescale 0, a trigger), CAP_ARM, one CTRL byte that starts the harts, 150,000 clocks
of nothing, STATUS of both cores, CAP_STOP, 512 entries, the SPI bytes.

The runs (images.json "runs"): the joint run twice with two capture masks (A: P0..P4, B: P5
and P7), both triggered by the first fall of CS (P3), so B shows WS2812 and DShot against the
same clock as A; each hart alone; and the control, the joint run B with one nop in front of
the DShot hart. The joint run A is repeated at the end (the same entries again).

Checks here: the capture entries decode to what each firmware sends (SPI MOSI bytes, UART
bytes, WS2812 bytes, DShot values with checksum), the joint entries of each protocol have
the same shape as its entries alone, the control moves the DShot entries and nothing else,
and the repetition gives the same entries. FOUR_WRITE=1 writes images.json and the
prediction file; without it the images are compared with the committed images.json.
"""
import hashlib
import json
import os
import re
import sys

import cocotb

HERE = os.path.dirname(os.path.abspath(__file__))
FOUR = os.path.join(HERE, "..", "fpga", "zcu104_demo", "four_harts")
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, FOUR)
from peasm import assemble  # noqa: E402
from host_cocotb import CocotbPins, in_thread  # noqa: E402
from pehost.chip import Chip  # noqa: E402
import four_image_diff  # noqa: E402
from test_four_protocols import prefixed, spi_fw, uart_tx_fw, dshot_fw, fw, SPI_OUT, UART_MSG, DSHOT_V  # noqa: E402
import four_seq  # noqa: E402
import four_decode  # noqa: E402

MOSI, MISO, SCK, CS, UTX, DIN, P6, DP = range(8)
WS_BYTES = [0x10, 0x80, 0x01, 0xA5, 0x3C, 0x0F]      # two LEDs, G R B each
CS_FALL = [0, 0, 0x10 | CS]
H_ALL = 1 | 2 | 8 | 16


def ws2812_fw():
    """ws2812.pe with the count at data memory 0x01 and the bytes from 0xE0, every frame
    again after the latch, and no answer byte (the host does not read it)."""
    t = fw("ws2812.pe")
    old = ("cmd:    rxb r3                ; byte count\n"
           "        test r3, r3\n"
           "        jz cmd\n"
           "        mov r4, r3\n"
           "        ldi r2, 0x20\n"
           "fill:   rxb r0\n"
           "        st r0, [r2]\n"
           "        addi r2, 1\n"
           "        djnz r3, fill\n"
           "\n"
           "        mov r3, r4\n"
           "        ldi r2, 0x20\n")
    assert t.count(old) == 1
    t = t.replace(old, "cmd:    ld r3, NCNT\n        ldi r2, BUF\n")
    old2 = "        txb r4\n        jmp cmd\n"
    assert t.count(old2) == 1
    return t.replace(old2, "        jmp cmd\n") + "\n.equ NCNT, 0x01\n.equ BUF, 0xE0\n"


def image(dshot_nop=False):
    t0 = prefixed(spi_fw(), "S_") + "hart1:\n" + prefixed(uart_tx_fw(), "U_")
    t1 = prefixed(ws2812_fw(), "W_") + "hart1:\n" + ("        nop\n" if dshot_nop else "") \
        + prefixed(dshot_fw(), "D_")
    w0, l0 = assemble(t0, {"U_TX": UTX})
    w1, l1 = assemble(t1, {"W_DIN": DIN, "D_DP": DP})
    data0 = {"00": [0x10, 2, 1, len(SPI_OUT)], "a0": SPI_OUT}
    data1 = {"00": [0], "01": [len(WS_BYTES)], "e0": WS_BYTES, "10": [DSHOT_V >> 8, DSHOT_V & 0xFF]}
    return {"core0": {"words": w0, "hart1": l0["hart1"], "data": data0},
            "core1": {"words": w1, "hart1": l1["hart1"], "data": data1}}


def runs():
    r = lambda name, img, harts, mask, trig: {"name": name, "image": img, "harts": harts, "mask": mask,
                                              "trigger": trig, "fifo0": UART_MSG, "fifo1": []}
    return [r("joint_a", "main", H_ALL, 0x1F, CS_FALL),
            r("joint_b", "main", H_ALL, 0xA0, CS_FALL),
            r("solo_spi", "main", 1, 0x0F, CS_FALL),
            r("solo_uart", "main", 2, 0x10, None),
            r("solo_ws2812", "main", 8, 0x20, None),
            r("solo_dshot", "main", 16, 0x80, None),
            r("ctl_nop_b", "dshot_nop", H_ALL, 0xA0, CS_FALL),
            r("joint_a_again", "main", H_ALL, 0x1F, CS_FALL)]


def build():
    return {"rule": "four-harts-v1", "images": {"main": image(), "dshot_nop": image(True)},
            "runs": runs(), "expect": {"spi_mosi": SPI_OUT, "uart": UART_MSG, "ws2812": WS_BYTES,
                                       "dshot": (DSHOT_V << 4) | four_decode.dshot_csum(DSHOT_V)}}


@cocotb.test(timeout_time=400, timeout_unit="ms")
async def test_four_board(dut):
    """The board sequence in simulation: decodes, shapes, control, repetition; the prediction."""
    imgs = build()
    path = os.path.join(FOUR, "images.json")
    write = os.environ.get("FOUR_WRITE") == "1"
    if write:   # the image and prediction files are stamped evidence (.ots): never rewrite them
        locked = four_image_diff.stamped([path, os.path.join(FOUR, "prediction_four_20261123.json")])
        assert not locked, f"FOUR_WRITE refused: stamped files {locked} (write a new file name instead)"
    if write:
        with open(path, "w") as f:
            json.dump(imgs, f, indent=1)
            f.write("\n")
    else:
        with open(path) as f:
            stamped = json.load(f)
        # images.json is stamped evidence (.ots): compare, accept only the listed differences (four_image_diff.py)
        allowed = {(f"/images/{k}/core0/words", 10, 0x1088, 0x1000) for k in ("main", "dshot_nop")}  # d87dd28e
        now = json.loads(json.dumps(imgs))
        extra, missing = four_image_diff.check(stamped, now, allowed)
        assert not extra, f"images.json differs from the firmware beyond the accepted list: {extra[:4]}"
        assert not missing, f"images.json: an accepted difference is gone: {missing}"
        # controls of the check itself: an empty list, one more changed word, and an accepted
        # difference that is not there (the stamped image against itself) must all fail
        assert four_image_diff.check(stamped, now, set())[0], "control: empty list passed"
        bent = json.loads(json.dumps(now)); bent["images"]["main"]["core0"]["words"][0] ^= 1
        assert four_image_diff.check(stamped, bent, allowed)[0], "control: a changed word passed"
        assert four_image_diff.check(stamped, stamped, allowed)[1], "control: a missing difference passed"
        assert not four_image_diff.controls(), f"control: the comparator let pass {four_image_diff.controls()}"
    with open(path, "rb") as f:
        img_sha = hashlib.sha256(f.read()).hexdigest()
    pins = CocotbPins(dut, pulldown=0)
    await in_thread(pins.clock, 50_000_000)
    chip = Chip(pins)
    await in_thread(chip.hard_reset, 50)          # as pe_demo.open_chip does
    got = {}
    for run in imgs["runs"]:
        res = await in_thread(four_seq.run_once, chip, imgs, run)
        got[run["name"]] = res
        dut._log.info(f"FOUR_BOARD {run['name']}: {res['cap_count']} entries, late "
                      f"{res['status0'][3] & 0x88:#x} {res['status1'][3] & 0x88:#x}, spi {res['spi_rx']}")
    report = four_decode.check(imgs, got)
    for line in report["lines"]:
        dut._log.info("FOUR_BOARD " + line)
    if write:
        with open(os.path.join(FOUR, "prediction_four_20261123.json"), "w") as f:
            json.dump({"rule": imgs["rule"], "images_sha256": img_sha, "source": "test/test_four_board.py (RTL of src/, icarus)",
                       "results": got}, f, indent=1)
            f.write("\n")
    assert report["ok"], "\n".join(report["lines"])
