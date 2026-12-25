# ZCU104 에서 칩에 K3b(1 clock 정밀 단계) SPI device 펌웨어를 한 번 적재하고 END 가 올 때까지 SPI device 경로를 열어 두는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 pel_auto2_board.py images_pel_auto2.json
# PADS bit 18 (spi_slave): J55 pad 7 = SCK to P2, pad 4 = CS to P3, pads 2 and 3 = P0 MOSI, P1 MISO (as G6).
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["pel_auto2"]
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(True)
chip.load(img["words"], img.get("hart1", 0), None, img.get("harts", 1))
print("%.3f BOARD_READY loaded %d words" % (time.time(), len(img["words"])), flush=True)
for line in sys.stdin:
    if line.split()[:1] == ["END"]:
        break
chip.p.spi_slave(False)
print("BOARD_END", flush=True)
