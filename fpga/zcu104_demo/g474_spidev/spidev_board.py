# ZCU104 에서 장치 흉내 칩 이미지(w25q, fram, sd)를 표준 입력 명령대로 적재하는 보드 쪽 스크립트(LOAD dev 마다 frame buffer 와 data memory 를 채우고 READY 출력)
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 spidev_board.py images_spidev.json
# PADS bit 18 (spi_slave): J55-8 SCK -> P2, J55-2 CS -> P3, J55-5 -> P0 MOSI, P1 MISO -> J55-7.
import json, sys, time
from pe_demo import open_chip
imgs = json.load(open(sys.argv[1]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(True)
print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "LOAD":
        im = imgs[w[1]]
        chip.stop()
        fr = im["frame"]
        for k in range(0, len(fr), 32):
            chip.frame_write(k // 2, fr[k:k + 32])
        data = dict((int(a, 16), v) for a, v in im["data"].items())
        chip.load(im["words"], im["hart1"], data, im["harts"])
        time.sleep(0.05)
        print("%.3f READY %s" % (time.time(), w[1]), flush=True)
chip.stop(); chip.p.spi_slave(False)
print("BOARD_END", flush=True)
