# 칩에 swd_host 펌웨어를 올려 P0/P1 에 이은 MCU(NUCLEO-G474RE) 의 DPIDR 를 읽고 FIFO 5 바이트를 해석하는 보드 쪽 스크립트
# usage (ZCU104): sudo python3 swd_host_run.py images_swd.json [repeat]
import json, sys, time
sys.argv += [] ; from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["swd_host"]; rep = int(sys.argv[2]) if len(sys.argv) > 2 else 5
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False)
ok = 0
for k in range(rep):
    chip.load(img["words"], 0, {}, 1); b = []; t0 = time.time()
    while len(b) < 5 and time.time() - t0 < 2.0:
        b += list(chip.fifo_drain()); time.sleep(0.05)
    b = b[:5]
    if len(b) < 5: print("run %d: %d bytes %s" % (k, len(b), b)); continue
    dpidr = b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24; ack = b[4] & 7; par = (b[4] >> 3) & 1
    good = ack == 1 and par == bin(dpidr).count("1") % 2
    ok += good
    print("run %d: bytes %s DPIDR 0x%08X ACK %d parity %d %s" % (k, " ".join("%02X" % x for x in b), dpidr, ack, par, "OK" if good else "BAD"))
print("RESULT %d/%d" % (ok, rep))
