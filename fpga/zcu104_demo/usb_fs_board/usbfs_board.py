# ZCU104 에서 칩에 usb_fs.pe 를 적재하고(적재 중에는 SE0 로 분리) ETH_CFG 0x1C 로 USB full-speed 선로 장치를 켠 뒤 PC host 가 열거하도록 붙여 두는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 usbfs_board.py images_usbfs.json [seconds]
# Wiring (README.md): D+ via 22..27 Ohm to J55-5 (P0), D- via 22..27 Ohm to J55-7 (P1), 1.5 kOhm
# from D+ (connector side) to J55-8 (P2, attach), ground; no pull-up on P1 (R5 off).
# PADS bit 17 lets the chip drive P2 on J55-8. While loading, usb_detach drives J55-5/7 low (SE0).
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["usb_fs"]
seconds = int(sys.argv[2]) if len(sys.argv) > 2 else 120
ETH_CFG = 0x42
chip = open_chip(); chip.p.route_can(False); chip.p.spi_slave(False)
chip.p.usb_detach(True)
chip.p.spi_out(True)                       # chip P2 on J55-8: the D+ pull-up switch
chip.xfer([ETH_CFG, 0x1C])                 # USB line unit on P0/P1, CRC16 appended, SOF dropped
chip.load(img["words"], 0, None, 1)
print("%.3f LOADED usb_fs %d words src %s STATUS %s" % (time.time(), len(img["words"]), img["src_sha256"][:12],
      " ".join("%02x" % b for b in chip.status_raw(16))), flush=True)
time.sleep(0.5)
chip.p.usb_detach(False)
print("%.3f ATTACH" % time.time(), flush=True)
t_end = time.time() + seconds
while time.time() < t_end:
    time.sleep(5)
    st = chip.status_raw(16)
    print("%.3f STATUS %s late %s" % (time.time(), " ".join("%02x" % b for b in st), list(chip.late())), flush=True)
chip.p.usb_detach(True)
chip.stop(); chip.p.spi_out(False); chip.p.usb_detach(False)
print("BOARD_END", flush=True)
