#!/usr/bin/env python3
# ZCU104 쪽 PB 10BASE-T 송신 실행기(핀 구동 없음): eth_pb.pe 를 hart 1 로 올려 설정하고(test_eth_pb PbEth.boot 와 같은 순서), host line 설정 뒤 ETH_W/ETH_TX 로 프레임을 보내 칩 안 uio_out[4]/[5] 를 ILA 가 잡게 하는 스크립트
# usage (ZCU104, folder with pe_demo.py and pehost): sudo env PE_PRESET=5 python3 eth_pb_board.py eth_image.json <cfg> <mode>
#   cfg: 0 = no link pulses (frames), 1 = link pulses (pulse capture); mode: frames | frames_rev | pulses
#   (the ILA holds 327 us, so it sees the first frame only: frames_rev sends the second frame first)
import json, sys, time
from pe_demo import open_chip
im = json.load(open(sys.argv[1])); cfg = int(sys.argv[2]); mode = sys.argv[3]
chip = open_chip(); chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)
chip.stop()                                           # test: [0x01, 0]
chip.xfer([0x12, 0x18, cfg] + [0] * 6)                # DATA_W 0x18: CFG (bit 0 link pulses), MAC (filter off)
chip.xfer([0x46, 1])                                  # SU_OWN 1: hart 1 owns the Protocol Block
chip.prog_write(im["words"])                          # eth_pb.pe from word 0 (hart 0 halt at 0, hart 1 at 512)
chip.start1(im["hart1"])
chip.soft_reset()
chip.run(2)                                           # hart 1 (test: harts=2)
t0 = time.time()
while time.time() - t0 < 2:
    st = chip.status_raw(4)
    if st[0] & 0x80:
        break
    time.sleep(0.01)
print("%.3f ETH_PB SET cfg %d status %s" % (time.time(), cfg, " ".join("%02x" % b for b in chip.status_raw(4))), flush=True)
for c in im["line"]:                                  # host line settings (test_eth_pb.line_settings(fcs=True))
    chip.xfer(c)
print("LINE_SET", im["line"], flush=True)
if mode in ("frames", "frames_rev"):
    time.sleep(0.3)                                   # the ILA is armed by now (the runner waits for ARMED first)
    for f in (im["frames"] if mode == "frames" else im["frames"][::-1]):
        chip.xfer(f["wr"]); chip.xfer(f["tx"])
        t1 = time.time()
        while time.time() - t1 < 0.5 and chip.status_raw(4)[0] & 0x08:
            time.sleep(0.001)
        print("%.3f SENT %s status %s" % (time.time(), f["name"], " ".join("%02x" % b for b in chip.status_raw(4))), flush=True)
        time.sleep(0.05)
else:
    time.sleep(0.2)                                   # link pulses every 16 ms
print("%.3f DONE" % time.time(), flush=True)
chip.stop()
