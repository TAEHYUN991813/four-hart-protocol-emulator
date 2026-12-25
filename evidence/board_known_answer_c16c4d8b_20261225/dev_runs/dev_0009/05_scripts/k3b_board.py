# ZCU104 보드 쪽: 칩에 SPI device 이미지 하나를 적재하고 PADS bit 18 을 켠 뒤 READY 파일을 남기고, END 파일이나 시간 한도까지 기다렸다가 bit 18 을 끄고 칩을 멈추는 스크립트(K3b v2)
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py):
#   python3 k3b_board.py <images.json> <key> <seconds> [off]
#   off: written to data memory 0x00 (the fixed launch offset of pel_sweep/spi_device_pel_g474.pe)
# PADS bit 18 (spi_slave) is switched on only after the image is loaded and switched off before the
# chip stops, so J87-8 (S1) is driven only while the SPI device firmware runs (wrapper_k3b.diff).
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
data = {0: [int(sys.argv[4]) & 0xFF]} if len(sys.argv) > 4 else None
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
chip = open_chip()
chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
chip.load(img["words"], img.get("hart1", 0), data, img.get("harts", 1))
chip.p.spi_slave(True)
open(ready, "w").write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(img["words"])))
print("%.3f K3B_BOARD_READY %s %d words" % (time.time(), sys.argv[2], len(img["words"])), flush=True)
t0 = time.time()
while time.time() - t0 < limit and not os.path.exists(end):
    time.sleep(0.2)
chip.p.spi_slave(False)
chip.stop()
print("%.3f K3B_BOARD_END after %.1f s (%s)" % (time.time(), time.time() - t0,
      "END file" if os.path.exists(end) else "time limit"), flush=True)
