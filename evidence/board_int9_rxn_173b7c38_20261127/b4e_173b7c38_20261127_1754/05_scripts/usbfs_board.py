#!/usr/bin/env python3
# ZCU104 쪽 묶음 4e 실행기: preset 1(P0 = J55-4 D+, P1 = J55-6 D-)에서 usb_detach(SE0)로 떼어 둔 채 usb_fs.pe 를 올리고 ETH_CFG 0x1C, 시작, usb_detach 해제로 붙인 뒤 n 초 동안 구성 값(0x08)과 보고서 번호(0x09)를 찍고, 끝에 다시 SE0 로 떼는 스크립트
# usage (ZCU104, folder with pe_demo.py and pehost): sudo env PE_PRESET=1 python3 usbfs_board.py images_b4e.json <seconds>
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["usb_fs"]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 20
chip = open_chip(); chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
chip.p.usb_detach(True)                        # SE0 while the firmware loads: the host sees no device (D+ pull-up is fixed on the board)
chip.stop()
chip.prog_write(img["words"])
chip.eth_cfg(0x1C)                             # bit 4 USB line unit on P0/P1, bit 2 CRC16 on DATA, bit 3 drop SOF (test_usb_fs start_device order)
chip.start1(0)
chip.soft_reset()
chip.run(1)
print("%.3f LOADED usb_fs %d words, STATUS %s" % (time.time(), len(img["words"]), " ".join("%02x" % b for b in chip.status_raw(4))), flush=True)
time.sleep(0.5)
t0 = time.time()
chip.p.usb_detach(False)                       # attach: D+ pull-up shows a full-speed device
print("%.3f ATTACH" % t0, flush=True)
last = None
while time.time() - t0 < secs:
    cfg, seq = chip.data_read(0x08, 2)
    st = chip.status_raw(4)
    cur = (cfg, seq // 50)
    if cur != last:
        print("%.3f STATE cfg %d seq %d status %s" % (time.time() - t0, cfg, seq, " ".join("%02x" % b for b in st)), flush=True)
        last = cur
    time.sleep(0.05)
cfg, seq = chip.data_read(0x08, 2)
print("%.3f FINAL cfg %d seq %d late %d" % (time.time() - t0, cfg, seq, (chip.status_raw(4)[3] >> 3) & 1), flush=True)
chip.p.usb_detach(True)                        # detach before stopping: the host sees a disconnect, not a hung device
time.sleep(0.2)
chip.stop()
print("%.3f DETACHED" % (time.time() - t0), flush=True)
