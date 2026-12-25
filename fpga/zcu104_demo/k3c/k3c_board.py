# ZCU104 에서 K3c 칩 이미지(react, reactd, pel8 중 하나)를 값마다 다시 적재하는 보드 쪽 스크립트(표준 입력 "OFF n" 마다 data 0x00 = n 으로 적재 후 READY 출력)
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 k3c_board.py images_k3c.json <react|reactd|pel8>
# The same as ../pel_sweep/pel_sweep_board.py (G6) with the image name as an argument; n is
# the launch offset (pel8) or the delay in loop passes (reactd), and react ignores it.
# PADS bit 18 (spi_slave): J55 pad 7 = SCK to P2, pad 4 = CS to P3, pads 2 and 3 = P0 MOSI, P1 MISO.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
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
