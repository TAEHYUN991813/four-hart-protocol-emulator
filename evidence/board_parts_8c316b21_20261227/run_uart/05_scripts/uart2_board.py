# ZCU104 보드 쪽: images_parts.json 의 UART 되돌림 프로그램 하나를 두 코어에 올리고 설정을 쓴 뒤 preset 11(C19·A20 = USB 직렬 변환기)로 이어, 끝나면 칩의 오류 셈과 상태를 적고 핀을 끄는 스크립트
"""usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B uart2_board.py <images.json> <key> <seconds> <BITH BITL NBITS PAR STOP as hex>
Lines: READY, COUNTS (OVR, READY byte, framing, parity, both, break: the chip's own counters), STATUS, LATE, END. No verdict."""
import json
import os
import sys
import time
from pe_demo import open_chip

PRESET = 11


def say(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def hexs(b):
    return "".join("%02x" % x for x in b)


def up(chip, img, setting):
    """The same words in both cores: core 0 first without its run bits, then core 1 with all of them."""
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.p.preset(PRESET)                      # first the pins: the line is at 1 before and after (P0 is released)
    c0, c1 = img["core0"], img["core1"]
    chip.load(c0["words"], c0["hart1"], {0: list(setting) + [0] * (9 - len(setting))}, 0, 0)
    chip.load(c1["words"], c1["hart1"], None, c0["harts"] | c1["harts"] << 3, 1)


def down(chip):
    """The chip's counters, then its pins off."""
    v = chip.data_read(0, 13)
    say("SETTING %s" % hexs(v[:6]))
    say("COUNTS ready %d ovr %d framing %d parity %d both %d break %d" % (v[6], v[7], v[9], v[10], v[11], v[12]))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d %d %d" % (chip.late(0) + chip.late(1)))
    return v


def off(chip):
    chip.hard_reset(50)
    chip.p.preset(0)
    chip.stop()


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
    for f in (ready, end):
        if os.path.exists(f):
            os.remove(f)
    img = json.load(open(argv[1]))[argv[2]]
    chip = open_chip()
    try:
        up(chip, img, bytearray.fromhex(argv[4]))
        with open(ready, "w") as f:
            f.write("%.3f %s %s\n" % (time.time(), argv[2], argv[4]))
        say("READY %s setting %s" % (argv[2], argv[4]))
        t0 = time.time()
        while time.time() - t0 < float(argv[3]) and not os.path.exists(end):
            time.sleep(0.1)
        down(chip)
        say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
    finally:
        off(chip)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
