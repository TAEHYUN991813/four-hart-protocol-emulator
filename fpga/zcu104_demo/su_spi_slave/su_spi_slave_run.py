# ZCU104 에서 칩 SU 를 SPI device 로 무장하고(PADS bit 18) G474 master 의 한 프레임 뒤 칩이 받은 MOSI 바이트를 확인하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py):
#   sudo python3 su_spi_slave_run.py images_su_spi_slave.json [early|std] [--repeat N] [--wait S]
# For each run: load and start the chip image, print ARMED, then wait up to S seconds (default
# 30) for hart 0 to halt, which it does after the 32nd MOSI byte; meanwhile send '1' (9 MHz) or
# '2' (18 MHz) to the G474's VCP; the G474 prints the MISO bytes it read.
import json, sys, time
from pe_demo import open_chip
def opt(name, d):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return d
rep = int(opt("--repeat", "1")); wait = float(opt("--wait", "30"))
imgs = json.load(open(sys.argv[1]))
key = sys.argv[2] if len(sys.argv) > 2 else "early"
img = imgs["su_spi_slave_" + key]
want = list(b"G474 SPI1 master to the PE chip.")
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(True)
for k in range(rep):
    chip.load(img["words"], img.get("hart1", 0), {int(a): v for a, v in img["data"].items()}, img.get("harts", 1))
    print("%.3f %s run %d: ARMED" % (time.time(), key, k), flush=True)
    t0 = time.time(); halted = False
    while time.time() - t0 < wait:
        if chip.status_raw(1)[0] & 0x40:
            halted = True
            break
        time.sleep(0.01)
    got = list(chip.data_read(0xC0, 32))
    print("%.3f %s run %d: %s MOSI %s %s" % (time.time(), key, k, "halted" if halted else "NOT HALTED",
                                           " ".join("%02x" % b for b in got), "OK" if got == want else "DIFF"), flush=True)
chip.p.spi_slave(False)
