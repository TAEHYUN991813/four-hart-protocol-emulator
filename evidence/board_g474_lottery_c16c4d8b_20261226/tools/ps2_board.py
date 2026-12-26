# ZCU104 보드 쪽: images_ps2.json 의 PS/2 키보드 칩 프로그램(ps2_device.pe 또는 결함 사본, 코어 0 hart 0)을 올리고, rx 는 시드의 scan code 를 FIFO 로 넣어 칩이 G474 host 로 보내게 하고, tx 는 칩이 host 에게서 받은 byte 와 상태를 FIFO 에서 읽어 명령 열과 견주어 적는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B ps2_board.py <images.json> <key> <seconds> mode=<rx|tx> seed=<hex> n=<bytes> [delay=<s>] [badpar=<k>]
# Lines: READY, then rx: PS2_FED n= written= | tx: PS2_HEARD n= right= wrong= first_wrong= par_flag= stop_flag= fnv=<FNV-1a 32 over status, byte of each> and PS2_WRONG <k> <status byte>
#   <wanted> for the first 5; then STATUS, LATE, END. No verdict.
# Bytes of a seed: the low byte of each new xorshift32 value. tx commands (as g474_ps2_unit.c ptx): k % 50 == 10: EE, 20: FF,
# 40: FE, else the seed byte with bit 7 cleared when it is EE or above; status bit 0 (parity error) wanted when badpar > 0 and
# k % badpar == badpar - 1.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
mode, seed, n = opt.get("mode", "rx"), int(opt.get("seed", "7032c0de"), 16), int(opt.get("n", "1000"))
delay, badpar = float(opt.get("delay", "3")), int(opt.get("badpar", "0"))


def seed_bytes(seed, n):
    x, out = seed, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        out.append(x & 0xFF)
    return out


def commands(seed, n, badpar):
    out = []
    for k, v in enumerate(seed_bytes(seed, n)):
        if v >= 0xEE:
            v &= 0x7F
        v = {10: 0xEE, 20: 0xFF, 40: 0xFE}.get(k % 50, v)
        out.append((1 if badpar and k % badpar == badpar - 1 else 0, v))
    return out


c0 = img["core0"]
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.load(c0["words"], c0["hart1"], {}, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P0 (CLK) and P1 (DAT) on S0 and S1
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, mode %s seed %08x n %d badpar %d" % (sys.argv[2], len(c0["words"]), mode, seed, n, badpar))
    t0 = time.time()
    if mode == "rx":
        while time.time() - t0 < delay and not os.path.exists(end):
            time.sleep(0.1)
        data, done = seed_bytes(seed, n), 0
        for i in range(0, n, 64):
            if time.time() - t0 > limit or os.path.exists(end):
                break
            chip.fifo_write(data[i:i + 64], polls=20000, gap=200)
            done = min(i + 64, n)
        say("PS2_FED n=%d written=%d" % (n, done))
    else:
        want, buf, got = commands(seed, n, badpar), [], []
        while time.time() - t0 < limit and not os.path.exists(end) and len(got) < n:
            buf += chip.fifo_drain()
            while len(buf) >= 2:
                got.append((buf[0], buf[1]))
                buf = buf[2:]
            time.sleep(0.002)
        wrong = [k for k, g in enumerate(got) if k >= n or g != want[k]]
        fnv = 2166136261
        for g in got:
            for v in g:
                fnv = ((fnv ^ v) * 16777619) & 0xFFFFFFFF
        say("PS2_HEARD n=%d right=%d wrong=%d first_wrong=%d par_flag=%d stop_flag=%d fnv=0x%08X" % (
            len(got), len(got) - len(wrong), len(wrong), wrong[0] if wrong else -1, sum(g[0] & 1 for g in got), sum((g[0] >> 1) & 1 for g in got), fnv))
        for k in wrong[:5]:
            say("PS2_WRONG %d %02x%02x want %s" % (k, got[k][0], got[k][1], "%02x%02x" % want[k] if k < n else "-"))
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()
