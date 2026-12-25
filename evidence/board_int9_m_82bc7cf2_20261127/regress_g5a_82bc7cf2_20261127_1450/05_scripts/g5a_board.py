#!/usr/bin/env python3
# ZCU104 쪽 G5-a 보드 시험 스크립트: map1c 래퍼(preset 5, 칩 P6 = J87-2) 위에서 images_g5a.json 의 sum8/classify 를 적재하고, hart 0 이 멈추면 RXD 로 받은 word 를 출력
# usage (ZCU104, folder with pe_demo.py and pehost of the wrapper): sudo env PE_PRESET=5 python3 g5a_board.py images_g5a.json
# stdin: LOAD <image> (prints LOADED), READ <image> <n> (waits up to 5 s for the halt, prints WORDS), END.
import json, sys, time
from pe_demo import open_chip
IMG = json.load(open(sys.argv[1]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "LOAD":
        im = IMG[w[1]]
        chip.stop()
        chip.xfer([0x46, 0])                       # SU_OWN hart 0 (test_su_chip.start_fw order)
        chip.load(im["words"], 0, {0xC0: [0] * 8}, 1)
        time.sleep(0.01)                           # settings written, unit on (300 clocks in the bench)
        print("%.3f LOADED %s" % (time.time(), w[1]), flush=True)
    if w[0] == "READ":
        n, t0, st = int(w[2]), time.time(), None
        while time.time() - t0 < 5.0:
            st = chip.status_raw(2)
            if st[0] & 0x40:
                break
            time.sleep(0.002)
        halted = bool(st and st[0] & 0x40)
        words = chip.data_read(0xC0, n)
        print("%.3f WORDS %s halted %d status %s %s" % (time.time(), w[1], halted, " ".join("%02x" % x for x in st),
              " ".join("%02x" % x for x in words)), flush=True)
