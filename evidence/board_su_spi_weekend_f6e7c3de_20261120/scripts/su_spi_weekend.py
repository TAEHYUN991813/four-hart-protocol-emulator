# 주말 무인 시험: SU SPI 를 DIVI 4/2/1(6.25/12.5/25 MHz) x SMP 0..3 으로 20 회씩 돌리고, 이어서 12.5 MHz SMP 1 을 정해진 시간 동안 반복하는 보드 쪽 스크립트
# usage: sudo python3 su_spi_weekend.py images_su_spi_map.json <long_hours>
import json, sys, time
from pe_demo import open_chip
imgs = json.load(open(sys.argv[1])); hours = float(sys.argv[2])
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(True)
want = list(range(32))
def run(name):
    img = imgs[name]
    time.sleep(0.05)
    chip.load(img["words"], img.get("hart1", 0), {int(a): v for a, v in img["data"].items()}, img.get("harts", 1))
    t0 = time.time()
    while not chip.status_raw(1)[0] & 0x40:
        if time.time() - t0 > 2.0:
            return None
        time.sleep(0.005)
    return list(chip.data_read(0xC0, 32))
print("MAP_START", time.strftime("%Y-%m-%d %H:%M:%S"), flush=True)
for divi in (4, 2, 1):
    for smp in (0, 1, 2, 3):
        ok = 0; first_bad = None
        for k in range(20):
            got = run("su_spi_d%d_smp%d" % (divi, smp))
            print("MAP d%d smp%d run %d %s %s" % (divi, smp, k, " ".join("%02x" % b for b in got) if got else "TIMEOUT",
                                                 "OK" if got == want else "DIFF"), flush=True)
            ok += got == want
        print("MAPSUM divi %d (SCK %.3f MHz) smp %d: %d/20" % (divi, 50.0 / (2 * divi), smp, ok), flush=True)
print("LONG_START", time.strftime("%Y-%m-%d %H:%M:%S"), flush=True)
t_end = time.time() + hours * 3600; n = ok = 0
while time.time() < t_end:
    got = run("su_spi_d2_smp1"); n += 1; ok += got == want
    if got != want:
        print("LONG_BAD %s n=%d %s" % (time.strftime("%H:%M:%S"), n, " ".join("%02x" % b for b in got) if got else "TIMEOUT"), flush=True)
    if n % 1000 == 0:
        print("LONG %s n=%d ok=%d" % (time.strftime("%Y-%m-%d %H:%M:%S"), n, ok), flush=True)
print("LONG_END %s n=%d ok=%d" % (time.strftime("%Y-%m-%d %H:%M:%S"), n, ok), flush=True)
chip.p.spi_out(False)
