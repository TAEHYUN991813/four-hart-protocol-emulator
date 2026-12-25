# 하드웨어 NSS 시험: 칩 SU SPI master 전송을 간격(--gap 초)을 바꿔 반복하고 칩이 받은 MISO 를 보는 보드 쪽 스크립트
# usage (ZCU104 PS, ~/pe_su): sudo python3 su_spi_run_nss.py images_su_spi_nss.json <key ...> --repeat N --gap S
import json, sys, time
from pe_demo import open_chip
def opt(name, d):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return d
rep = int(opt("--repeat", "1")); gap = float(opt("--gap", "0.05"))
imgs = json.load(open(sys.argv[1]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(True)
want = list(range(32))
for key in sys.argv[2:]:
    img = imgs["su_spi_smp" + key]
    for k in range(rep):
        time.sleep(gap)
        chip.load(img["words"], img.get("hart1", 0), {int(a): v for a, v in img["data"].items()}, img.get("harts", 1))
        t0 = time.time()
        while not chip.status_raw(1)[0] & 0x40:
            if time.time() - t0 > 2.0:
                break
            time.sleep(0.01)
        got = list(chip.data_read(0xC0, 32))
        print("%.3f %s gap %.3f run %d: MISO %s %s" % (time.time(), key, gap, k, " ".join("%02x" % b for b in got),
                                                    "OK" if got == want else "DIFF"))
chip.p.spi_out(False)
