#!/usr/bin/env python3
# ZCU104 쪽 USB FS Protocol Block 실행기: preset 1(P0 D+, P1 D-)에서 usb_detach(SE0)로 떼어 둔 채 usb_fs_pb.pe 를 올리고, 시험(test_usb_fs UsbPB.start)과 같은 순서로 SU_OWN 0, soft reset, line_presets usb_fs(ETH_CFG 0, LINE_W), 실행, 붙임 뒤 구성 값(0x08)과 보고서 번호(0x09)를 찍고 끝에 다시 SE0 로 떼는 스크립트
# usage (ZCU104, folder with pe_demo.py and pehost): sudo env PE_PRESET=1 python3 usbfs_board_pb.py images_b4e.json <seconds>
import json, sys, time
from pe_demo import open_chip
im = json.load(open(sys.argv[1]))["usb_fs_pb"]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 20
chip = open_chip(); chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
chip.p.usb_detach(True)                        # SE0 while the firmware loads (D+ pull-up is fixed on the board)
chip.stop()                                    # test: [0x01, 0]
chip.prog_write(im["words"])                   # test: b.load(words), 657 words from 0
chip.xfer([0x46, 0])                           # SU_OWN: hart 0
chip.xfer([0x02, 0])                           # hart 0 PC 0 (test: [0x02, 0])
chip.xfer([0x01, 4])                           # soft reset (clears the line settings)
for c in im["host"]:                           # tools/line_presets.py usb_fs: ETH_CFG 0x00, LINE_W from setting 0
    chip.xfer(c)
chip.xfer([0x01, 1])                           # run hart 0
print("%.3f LOADED usb_fs_pb %d words, host %s, STATUS %s" % (time.time(), len(im["words"]), im["host"],
      " ".join("%02x" % b for b in chip.status_raw(4))), flush=True)
time.sleep(0.5)
t0 = time.time()
chip.p.usb_detach(False)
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
chip.p.usb_detach(True)
time.sleep(0.2)
chip.stop()
print("%.3f DETACHED" % (time.time() - t0), flush=True)
