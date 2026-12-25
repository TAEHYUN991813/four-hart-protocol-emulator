# SPI 장치 흉내 1차 DIFFERS 진단: 칩에 장치 이미지를 적재하고 칩 핀 P0~P3 의 변화를 deep capture 로 기록해 칩이 CS, SCK, MOSI 를 보았는지와 STATUS 를 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 spidev_diag_board.py images_spidev.json <w25q|fram|sd>
# stdin: ARM (load the image, arm a deep capture of P0..P3 at the first CS fall), READ (stop,
# print the entries, STATUS and STATUS2 as JSON), END.
import json, sys, time
from pe_demo import open_chip, R_PADS
imgs = json.load(open(sys.argv[1])); im = imgs[sys.argv[2]]
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(True)
print("BOARD_READY pads 0x%08X" % chip.p.io.rd(R_PADS), flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "ARM":
        chip.stop()
        fr = im["frame"]
        for k in range(0, len(fr), 32):
            chip.frame_write(k // 2, fr[k:k + 32])
        chip.load(im["words"], im["hart1"], dict((int(a, 16), v) for a, v in im["data"].items()), im["harts"])
        chip.cap_cfg(0x0F, 0, True, 0, (0, 0, 0x10 | 3))      # P0..P3, trigger: first fall of P3 (CS)
        chip.cap_arm()
        print("%.3f ARMED stat 0x%08X" % (time.time(), chip.p.io.rd(0x08)), flush=True)
    elif w[0] == "READ":
        st0 = chip.status_raw(16, 0); st1 = chip.status_raw(16, 1)
        chip.cap_stop()
        n = ((st0[7] & 3) << 8) | st0[8]
        ent = chip.cap_read_deep(min(n, 512))
        print("DIAG " + json.dumps({"status0": st0, "status1": st1, "cap_count": n, "triggered": (st0[7] >> 7) & 1,
                                    "entries": [list(e) for e in ent], "stat_axi": chip.p.io.rd(0x08),
                                    "pads": chip.p.io.rd(R_PADS)}), flush=True)
chip.stop(); chip.p.spi_slave(False)
print("BOARD_END", flush=True)
