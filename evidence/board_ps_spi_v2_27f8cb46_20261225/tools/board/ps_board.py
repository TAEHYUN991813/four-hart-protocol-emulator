#!/usr/bin/env python3
# ZCU104 보드 쪽: 칩에 SPI device 이미지를 올리고 preset 7 로 PS SPI0 에 이은 뒤, spidev 로 K3b 호스트 순서(읽고 되쓰기 48 회, 결과 읽기)를 돌려 G474 와 같은 형식으로 기록하는 스크립트(ps_hosts)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py and pehost/.

  python3 ps_board.py run    <images.json> <key> <off|-> <hz6> <hz7> <out prefix> <cmd ...>
  python3 ps_board.py sweep  <images.json> <key> <br> <hz6> <hz7> <out dir> <off ...>
  python3 ps_board.py spread <images.json> <key> <br> <hz6> <hz7> <n> <out file>
  python3 ps_board.py wire   <images.json> <key> <hz6> <hz7> <out prefix> <delay s> [br]   (ILA step: one '6' (or br) after a delay)

Commands as the G474 host firmware main_autooff2.c takes them: '6' and '7' run the K3b sequence at
speed_hz hz6 or hz7 (tags BR6, BR7 as the judges read them), 'Fkk' flips bit 0 of the first written
byte of round kk in the next run, 'R' arms 1000 repeats of the result read for the next run.
The program only reads and writes back what it read; it judges nothing.

HOST_GAP rule (registration 7.2): every gap between two ioctl calls after the 2 ms pause is
measured; a run with a gap of 300 us or more is marked HOST_GAP in the raw log, left out of the
judged log and run again (at most 3 times). The chip restarts its search after 491 us of CS high.
"""
import array
import ctypes
import fcntl
import glob
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SPI_IOC_MESSAGE_1 = 0x40206B00      # _IOW('k', 0, struct spi_ioc_transfer[1]), 32 bytes
SPI_IOC_WR_MODE = 0x40016B01
SPI_IOC_WR_BITS = 0x40016B03
ROUNDS, RES_N, REPEAT_N = 48, 9, 1000
PAUSE_S, GAP_S, GAP_LIMIT_S, TRIES = 0.002, 100e-6, 300e-6, 3


def spidev_path():
    """The spidev whose controller is spi@ff040000 (PS SPI0)."""
    for d in glob.glob("/sys/class/spidev/spidev*"):
        node = os.path.realpath(os.path.join(d, "device", "of_node"))
        if "ff040000" in node:
            return "/dev/" + os.path.basename(d)
    raise SystemExit("PS_BOARD_STOP no spidev on spi@ff040000 (overlay not applied?)")


class Spi:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR)
        fcntl.ioctl(self.fd, SPI_IOC_WR_MODE, struct.pack("B", 0))
        fcntl.ioctl(self.fd, SPI_IOC_WR_BITS, struct.pack("B", 8))
        self.tx = ctypes.create_string_buffer(16)
        self.rx = ctypes.create_string_buffer(16)
        self.last_end = None
        self.gaps = []

    def xfer(self, data, hz):
        n = len(data)
        ctypes.memmove(self.tx, bytes(data), n)
        tr = struct.pack("<QQIIHBBBBBB", ctypes.addressof(self.tx), ctypes.addressof(self.rx), n, hz, 0, 8, 0, 0, 0, 0, 0)
        t0 = time.perf_counter()
        if self.last_end is not None:
            self.gaps.append(t0 - self.last_end)
        fcntl.ioctl(self.fd, SPI_IOC_MESSAGE_1, array.array("B", tr), True)
        self.last_end = time.perf_counter()
        return list(self.rx.raw[:n])


def wait(s):
    end = time.perf_counter() + s
    while time.perf_counter() < end:
        pass


def hx(v):
    return " ".join("%02x" % x for x in v)


def k3b_run(spi, hz, flip, repeat):
    """One '6' or '7' as main_autooff2.c: returns the lines and the largest gap after the pause."""
    rd, wrb = [], []
    spi.last_end = None
    spi.xfer([0x80, 0, 0, 0, 0], hz)                 # lock the launcher
    time.sleep(PAUSE_S)
    spi.last_end, spi.gaps = None, []
    for k in range(ROUNDS):
        got = spi.xfer([0x80, 0, 0, 0, 0], hz)
        rd.append(got)
        wait(GAP_S)
        w = [0x00] + got[1:5]
        if k == flip:
            w[1] ^= 1
        wrb.append(w)
        spi.xfer(w, hz)
        wait(GAP_S)
    res = spi.xfer([0x80] + [0] * RES_N, hz)
    rep = None
    if repeat:
        diff, first_at, d0 = 0, None, None
        for i in range(REPEAT_N):
            wait(GAP_S)
            again = spi.xfer([0x80] + [0] * RES_N, hz)
            if again != res:
                if diff == 0:
                    first_at, d0 = i, again
                diff += 1
        rep = (diff, first_at, d0)
    return rd, wrb, res, rep, max(spi.gaps) if spi.gaps else 0.0


def lines(tag, rd, wrb, res, rep):
    out = ["%sk=%02d R: %s W: %s" % (tag, k, hx(rd[k]), hx(wrb[k])) for k in range(ROUNDS)]
    out.append("%sRESULT: %s" % (tag, hx(res)))
    if rep is not None:
        out.append("%sREPEAT n=%d diff=%d first: %s" % (tag, REPEAT_N, rep[0], hx(res)))
        if rep[0]:
            out.append("%sREPEAT first diff at %d: %s" % (tag, rep[1], hx(rep[2])))
    return out


class Session:
    def __init__(self, chip, hz6, hz7, raw, judged, pel):
        self.chip, self.hz = chip, {"6": hz6, "7": hz7}
        self.spi = Spi(spidev_path())
        self.raw, self.judged, self.pel = raw, judged, pel
        self.flip, self.repeat = -1, False
        self.raw.write("# %.3f PS_BOARD spidev %s hz6 %d hz7 %d\n" % (time.time(), spidev_path(), hz6, hz7))

    def command(self, c):
        if c[0] == "F":
            self.flip = int(c[1:3])
            for f in (self.raw, self.judged):
                f.write("FLIP round %02d armed\n" % self.flip)
            return True
        if c == "R":
            self.repeat = True
            for f in (self.raw, self.judged):
                f.write("REPEAT armed\n")
            return True
        tag = "AUTO2 BR%s " % c
        for t in range(1, TRIES + 1):
            rd, wrb, res, rep, gmax = k3b_run(self.spi, self.hz[c], self.flip, self.repeat)
            ok = gmax < GAP_LIMIT_S
            self.raw.write("# %.3f send %s try %d GAPMAX_US %.0f %s\n" % (time.time(), c, t, gmax * 1e6, "OK" if ok else "HOST_GAP"))
            self.raw.write("\n".join(lines(tag, rd, wrb, res, rep)) + "\n")
            per = self.chip.pel_period()
            self.pel.write("%.3f BR%s try %d PEL_R %.4f clocks (%.1f ns)\n" % (time.time(), c, t, per, per * 20))
            if ok:
                self.judged.write("# %.3f send %s\n" % (time.time(), c))
                self.judged.write("\n".join(lines(tag, rd, wrb, res, rep)) + "\n")
                break
        else:
            self.judged.write("# HOST_GAP %s: %d tries, not judged\n" % (c, TRIES))
        for f in (self.raw, self.judged, self.pel):
            f.flush()
        self.flip, self.repeat = -1, False
        return ok


def chip_up(images, key, off):
    from pe_demo import open_chip
    img = json.load(open(images))[key]
    chip = open_chip()
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.p.uio_drive(0, 0)
    data = {0: [int(off) & 0xFF]} if off not in (None, "-") else None
    chip.load(img["words"], img.get("hart1", 0), data, img.get("harts", 1))
    chip.p.preset(int(os.environ.get("PS_PRESET", "7")))   # control C3: PS_PRESET=0 (PS not connected)
    return chip


def chip_down(chip):
    chip.p.preset(0)
    chip.stop()


def main(a):
    mode = a[0]
    if mode == "run":
        images, key, off, hz6, hz7, pre = a[1], a[2], a[3], int(a[4]), int(a[5]), a[6]
        chip = chip_up(images, key, off)
        try:
            with open(pre + ".raw.txt", "a") as raw, open(pre + ".txt", "a") as jd, open(pre + ".pel.txt", "a") as pel:
                s = Session(chip, hz6, hz7, raw, jd, pel)
                for c in a[7:]:
                    s.command(c)
        finally:
            chip_down(chip)
        print("PS_BOARD_RUN_DONE %s" % pre)
    elif mode == "sweep":
        images, key, br, hz6, hz7, outd = a[1], a[2], a[3], int(a[4]), int(a[5]), a[6]
        os.makedirs(os.path.join(outd, "raw"), exist_ok=True)     # only br<b>_off_<n>.txt in outd (the judges' glob)
        for off in a[7:]:
            chip = chip_up(images, key, off)
            try:
                name = "br%s_off_%s" % (br, off)
                rawb = os.path.join(outd, "raw", name)
                with open(rawb + ".raw.txt", "a") as raw, open(os.path.join(outd, name + ".txt"), "a") as jd, open(rawb + ".pel.txt", "a") as pel:
                    Session(chip, hz6, hz7, raw, jd, pel).command(br)
            finally:
                chip_down(chip)
        print("PS_BOARD_SWEEP_DONE br%s %d offsets" % (br, len(a) - 7))
    elif mode == "spread":
        images, key, br, hz6, hz7, n, out = a[1], a[2], a[3], int(a[4]), int(a[5]), int(a[6]), a[7]
        chip = chip_up(images, key, "-")
        try:
            with open(out + ".raw.txt", "a") as raw, open(out + ".txt", "a") as jd, open(out + ".pel.txt", "a") as pel:
                s = Session(chip, hz6, hz7, raw, jd, pel)
                for _ in range(n):
                    s.command(br)
        finally:
            chip_down(chip)
        print("PS_BOARD_SPREAD_DONE br%s n %d" % (br, n))
    elif mode == "wire":
        images, key, hz6, hz7, pre, delay = a[1], a[2], int(a[3]), int(a[4]), a[5], float(a[6])
        br = a[7] if len(a) > 7 else "6"
        chip = chip_up(images, key, "0")
        try:
            open("WIRE_READY", "w").write("%.3f preset %d\n" % (time.time(), int(os.environ.get("PS_PRESET", "7"))))
            time.sleep(delay)                            # the PC arms the ILA meanwhile (CS reads 1 now: preset 7, PS released)
            with open(pre + ".raw.txt", "a") as raw, open(pre + ".txt", "a") as jd, open(pre + ".pel.txt", "a") as pel:
                Session(chip, hz6, hz7, raw, jd, pel).command(br)
        finally:
            chip_down(chip)
        print("PS_BOARD_WIRE_DONE %s" % pre)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
