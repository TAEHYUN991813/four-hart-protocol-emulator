#!/usr/bin/env python3
# ZCU104 쪽 실행기: 핀 배치 preset 0 + PADS bit 17 에서 칩에 짧은 펌웨어를 올려 핀 하나만 구동하고, 끝나면 칩을 멈춤(USB 핀은 이 배치에서 구동되지 않음)
"""usage (ZCU104, as root, env PE_PRESET=0): pin_board.py <images json> idle | run <image>"""
import json, sys, time
from pe_demo import open_chip, R_CTRL, R_PADS, CTRL_DETACH
images, mode = json.load(open(sys.argv[1])), sys.argv[2]
chip = open_chip()                              # resets the chip: nothing runs, all its pins are released
chip.p.route_can(False); chip.p.loop(False); chip.p.spi_slave(False); chip.p.spi_out(mode == "run")
pads = chip.p.io.rd(R_PADS)
if chip.p.io.rd(R_CTRL) & CTRL_DETACH or (pads >> 20) & 15:
    raise SystemExit("the wrapper is not in preset 0 with the USB detach clear: PADS 0x%08x" % pads)
if mode == "run":
    im = images[sys.argv[3]]
    chip.stop(); chip.prog_write(im["words"])
    same = list(chip.prog_read(len(im["words"]))) == im["words"]
    chip.xfer([0x02, 0]); chip.xfer([0x01, 4])  # hart 0 PC 0, soft reset
    if not same:
        raise SystemExit("program read back differs, not started")
    chip.xfer([0x01, 1])                        # run hart 0
    print("%.3f START %s PIN %d, %d words read back same, PADS 0x%08x" % (time.time(), sys.argv[3], im["PIN"], len(im["words"]), pads), flush=True)
    time.sleep(0.2)
chip.stop(); chip.p.spi_out(False)
print("STOPPED RTL_REV 0x%02x STATUS %s PADS 0x%08x" % (chip.status().rtl_rev or 0, " ".join("%02x" % b for b in chip.status_raw(4)), chip.p.io.rd(R_PADS)), flush=True)
