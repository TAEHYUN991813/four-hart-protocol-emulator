# 음성 대조군: P0/P1 을 J55 에서 떼어 보드 안 모델(loop)로 돌린 상태에서 swd_host 를 돌리면 G474RE 응답이 없어야 함을 보이고, loop 를 끈 뒤 다시 읽히는지 확인하는 스크립트
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["swd_host"]; rep = int(sys.argv[2]) if len(sys.argv) > 2 else 5
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False)
def runs(tag):
    ok = 0
    for k in range(rep):
        chip.load(img["words"], 0, {}, 1); b = []; t0 = time.time()
        while len(b) < 5 and time.time() - t0 < 2.0:
            b += list(chip.fifo_drain()); time.sleep(0.05)
        b = b[:5]
        if len(b) < 5: print("%s run %d: %d bytes %s" % (tag, k, len(b), b)); continue
        dpidr = b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24; ack = b[4] & 7; par = (b[4] >> 3) & 1
        good = ack == 1 and par == bin(dpidr).count("1") % 2; ok += good
        print("%s run %d: bytes %s DPIDR 0x%08X ACK %d parity %d %s" % (tag, k, " ".join("%02X" % x for x in b), dpidr, ack, par, "OK" if good else "BAD"))
    print("%s RESULT %d/%d" % (tag, ok, rep))
chip.p.loop(True); runs("loop_on(J55 detached)")
chip.p.loop(False); runs("loop_off(J55)")
