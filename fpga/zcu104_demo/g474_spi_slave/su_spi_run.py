# ZCU104 에서 칩 SU 의 SPI master(12.5 MHz, mode 3)를 SPI 시연 pad 모드로 돌리고 칩이 받은 MISO 바이트를 확인하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 su_spi_run.py images_su_spi.json [smp ...] [--repeat N]
import json, sys, time
from pe_demo import open_chip
args = [a for a in sys.argv[2:] if not a.startswith("--")]
rep = int(sys.argv[sys.argv.index("--repeat") + 1]) if "--repeat" in sys.argv else 1
if "--repeat" in sys.argv:
    args.remove(sys.argv[sys.argv.index("--repeat") + 1])
imgs = json.load(open(sys.argv[1]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(True)
want = list(range(32))                                   # MISO of the G474 firmware: 0x00, 0x01, ...
for smp in (args or ["1", "2", "3"]):
    img = imgs["su_spi_smp" + smp]
    for k in range(rep):
        time.sleep(0.05)   # the G474 demo firmware prints a line (about 10 ms) and does not fill its SPI FIFO meanwhile
        chip.load(img["words"], img.get("hart1", 0), {int(a): v for a, v in img["data"].items()}, img.get("harts", 1))
        t0 = time.time()
        while not chip.status_raw(1)[0] & 0x40:          # hart 0 halted
            if time.time() - t0 > 2.0:
                break
            time.sleep(0.01)
        got = list(chip.data_read(0xC0, 32))
        print("SMP %s run %d: MISO %s %s" % (smp, k, " ".join("%02x" % b for b in got),
                                              "OK" if got == want else "DIFF"))
chip.p.spi_out(False)
