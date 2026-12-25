# ZCU104 에서 칩에 예측 발사기 SPI device 펌웨어를 오프셋마다 다시 적재하는 보드 쪽 스크립트(표준 입력 "OFF n" 마다 적재 후 READY 출력)
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 pel_sweep_board.py images_pel_sweep.json
# PADS bit 18 (spi_slave): J55 pad 7 = SCK to P2, pad 4 = CS to P3, pads 2 and 3 = P0 MOSI, P1 MISO.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["pel_sweep_g474"]
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(True)
print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    off = int(w[1])
    chip.load(img["words"], img.get("hart1", 0), {0: [off & 0xFF]}, img.get("harts", 1))
    print("%.3f READY off %d" % (time.time(), off), flush=True)
chip.p.spi_slave(False)
print("BOARD_END", flush=True)
