# 보드에서 core 0 에 can_dist.pe, core 1 에 can_gen.pe(ACK 전용)를 올려 KD240 CAN 의 sample point 를 칩이 찾게 하는 실행기
# usage (on the ZCU104): sudo python3 g6c_run.py images_g6c.json <kbps 125|250> <d0> <npts> <seconds>
import json
import sys
import time

sys.argv, args = ["pe_demo.py"], sys.argv[1:]
import pe_demo as P  # noqa: E402

img_path, kbps, d0, npts, secs = args[0], int(args[1]), int(args[2]), int(args[3]), float(args[4])
img = json.load(open(img_path))
bit = {250: 100, 125: 200}[kbps]                 # ticks of 40 ns per bit


def dist_settings(bit, bidx, d0, npts, estop=0):
    """test/test_can_dist.py dist_settings()"""
    half = bit // 2
    out = []
    for v in (bit - 9, half - 9, half - 4, 2 * bit, (11 * bit) // 2):
        out += [v >> 8, v & 0xFF]
    out += [bidx, d0 >> 8, d0 & 0xFF, npts, estop]
    return out + [0] * 7


chip = P.open_chip()
chip.p.usb_detach(False)
chip.p.route_can(True)
gen_set = P.can_settings_19(*P.CAN_RATES[kbps])     # images_g6c.json: can_gen before d5d2341
# core 0 first without run bits, then core 1 (the soft reset of the second load keeps data memory)
chip.load(img["can_dist"]["words"], img["can_dist"]["hart1"], {0: dist_settings(bit, 21, d0, npts, 4)}, 0, core=0)
chip.load(img["can_gen"]["words"], img["can_gen"]["hart1"], {0: gen_set}, 0, core=1)
back0 = list(chip.data_read(0, 15, core=0))
back1 = list(chip.data_read(0, len(gen_set), core=1))
chip.run(0x1B)                                   # harts 0..3 (RUN_HART0 1, 1 2, 2 8, 3 16)
print("loaded: dist settings %s, gen settings %s" % (
    "ok" if back0 == dist_settings(bit, 21, d0, npts, 4)[:15] else "BAD %s" % back0,
    "ok" if back1 == gen_set else "BAD %s" % back1), flush=True)
t0 = time.time()
while time.time() - t0 < secs:
    if chip.data_read(15, 1, core=0)[0] == 1:
        break
    time.sleep(0.05)
r = list(chip.data_read(15, 8, core=0))
mp = list(chip.data_read(0xA0, npts, core=0))
res = {"kbps": kbps, "d0": d0, "npts": npts, "done": r[0], "ndone": r[1], "thri": r[2],
       "thr": (r[3] << 8) | r[4], "map": mp, "secs": round(time.time() - t0, 2),
       "status": list(chip.status_raw(4)), "gen_rec": list(chip.data_read(19, 5, core=1))}
chip.run(0)
print(json.dumps(res))
