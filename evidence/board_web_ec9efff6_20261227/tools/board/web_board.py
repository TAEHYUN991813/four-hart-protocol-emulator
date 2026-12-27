# ZCU104 보드 쪽: 웹 프로그램 하나를 코어 0 에 올리고 페이지의 글을 한 번 넣은 뒤 preset 11(C19·A20 = USB 직렬 변환기)로 이어 두고, 끝나면 칩의 셈과 상태를 적고 핀을 끄는 스크립트
"""usage (board, through zcu_exec mmio, from the folder of pe_demo.py): python3 -B web_board.py <images.json> <key> <seconds> <BN BK BM B1 as hex>
Between READY and END nothing is sent to the chip: the only thing that this script reads then is the FPGA's own register with the levels of
the chip's pins, to note when P2 changes. LINK shows the counter of the SPI engine at both ends of that time.
Lines: READY, LINK, PIN, MEMORY (the 128 bytes of data memory), COUNTS, STATUS, LATE, END. No verdict."""
import json
import os
import sys
import time
from pe_demo import open_chip

PRESET = 11
R_STAT, R_DBG = 0x08, 0x14
IP = (192, 168, 7, 2)


def say(s):
    print("%.3f %s" % (time.time(), s), flush=True)


def hexs(b):
    return "".join("%02x" % x for x in b)


def link(chip):
    """Transfers of the SPI engine since power-up (mod 256) and the last byte that it sent: the host link of the chip."""
    v = chip.p.io.rd(R_DBG)
    return "%d %02x" % (v & 0xFF, v >> 8 & 0xFF)


def pin(chip):
    """P2 as the FPGA sees it: (level, driven by the chip)."""
    v = chip.p.io.rd(R_STAT)
    return v >> 10 & 1, v >> 18 & 1


def up(chip, img, key, setting):
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.p.preset(PRESET)                      # first the pins: the line is at 1 before and after (P0 is released)
    data = {0: list(setting) + [0] * 16 + list(IP) + [0] * 8, 0xA0: list(bytearray.fromhex(img["t404"])), 0xE0: list(b"0000000\0")}
    chip.load(img[key]["words"], img[key]["hart1"], data, 3, 0)
    chip.fifo_write(bytearray.fromhex(img["page"]))
    for _ in range(1000):
        if chip.data_read(4, 1)[0] == 1:
            return
    raise SystemExit("WEB_BOARD_FAIL the program has not taken the text of the page")


def down(chip):
    m = chip.data_read(0, 32) + chip.data_read(0xA0, 96)
    n = [m[a] | m[a + 1] << 8 for a in (0x0B, 0x0D, 0x0F, 0x11)]
    say("MEMORY %s" % hexs(m))
    say("COUNTS no_room %d right %d wrong %d other %d visits %s pin %s" % (n[0], n[1], n[2], n[3], bytearray(m[96:102]).decode("latin1"), chr(m[102])))
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))


def off(chip):
    chip.hard_reset(50)
    chip.p.preset(0)
    chip.stop()


def main(argv):
    here = os.getcwd()
    ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
    for f in (ready, end):
        if os.path.exists(f):
            os.remove(f)
    with open(argv[1]) as f:
        img = json.load(f)
    chip = open_chip()
    try:
        up(chip, img, argv[2], bytearray.fromhex(argv[4]))
        say("LINK %s" % link(chip))
        was = pin(chip)
        say("PIN %d driven %d" % was)
        with open(ready, "w") as f:
            f.write("%.3f %s %s\n" % (time.time(), argv[2], argv[4]))
        say("READY %s setting %s" % (argv[2], argv[4]))
        t0 = time.time()
        while time.time() - t0 < float(argv[3]) and not os.path.exists(end):
            now = pin(chip)
            if now != was:
                say("PIN %d driven %d" % now)
                was = now
            time.sleep(0.02)
        say("LINK %s" % link(chip))
        say("PIN %d driven %d" % pin(chip))
        down(chip)
        say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
    finally:
        off(chip)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
