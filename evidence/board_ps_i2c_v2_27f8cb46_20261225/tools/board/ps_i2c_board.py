#!/usr/bin/env python3
# ZCU104 보드 쪽: 칩에 eeprom24.pe 를 올려 preset 8 로 PS I2C0 에 잇고, Linux at24 의 sysfs eeprom 파일과 i2cdetect 로 읽고 쓰며 칩 메모리와 대조하는 스크립트(ps_hosts I2C 시험)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py and pehost/.

  python3 ps_i2c_board.py up <images.json> <seed>     load eeprom24 (stopped), fill the 256-byte array with
                                                      random bytes (seed), run, preset 8; the chip keeps running
  python3 ps_i2c_board.py test <seed> <out prefix>    with the overlay applied: i2cdetect, read 256 (= fill),
                                                      write 256 new random bytes, read back, chip array (DATA_R,
                                                      CAP_R); lines I2C_* in <out>.txt
  python3 ps_i2c_board.py pg16 <seed> <out prefix>    control C1 (overlay ps_i2c0_pg16): one 16-byte write at 0x10
                                                      with at24 told pagesize 16; prints the array the 8-byte page
                                                      roll-over predicts and what the chip holds
  python3 ps_i2c_board.py hold <out prefix>           control C2: the AXI host drives P7 (SDA) low; i2cdetect and a
                                                      256-byte read must fail; then releases it
  python3 ps_i2c_board.py down                        preset 0, chip stopped
The array is the chip's load/store space: data memory 0x00..0x1F and 0xA0..0xFF, the frame
buffer 0x20..0x9F (firmware/eeprom24.pe header; test/test_eeprom24.py preload/chip_array).
"""
import glob
import json
import os
import random
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def bus():
    for d in glob.glob("/sys/bus/i2c/devices/i2c-*"):
        if "ff020000" in os.path.realpath(os.path.join(d, "of_node")):
            return int(d.rsplit("-", 1)[1])
    raise SystemExit("PS_I2C_STOP no i2c bus on i2c@ff020000 (overlay not applied?)")


def eeprom():
    p = "/sys/bus/i2c/devices/%d-0050/eeprom" % bus()
    if not os.path.exists(p):
        raise SystemExit("PS_I2C_STOP no at24 eeprom file %s (probe failed?)" % p)
    return p


def fill(seed):
    return [random.Random(seed).randrange(256) for _ in range(256)]


def chip():
    from pe_demo import open_chip
    return open_chip(release=False)


def chip_array(c):
    return c.data_read(0x00, 0x20) + c.frame_read(0, 128) + c.data_read(0xA0, 0x60)


def preload(c, data):
    c.data_write(0x00, data[0x00:0x20])
    c.data_write(0xA0, data[0xA0:0x100])
    c.frame_write(0, data[0x20:0xA0])


def ee_read(n=256, off=0):
    with open(eeprom(), "rb") as f:
        f.seek(off)
        return list(f.read(n))


def ee_write(data, off=0):
    with open(eeprom(), "r+b") as f:
        f.seek(off)
        f.write(bytes(data))


def i2cdetect():
    r = subprocess.run(["i2cdetect", "-y", str(bus())], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    row = [l for l in r.stdout.splitlines() if l.startswith("50:")]
    return r.stdout, (row[0] if row else "50: (no row)")


def sh_lines(cmd):
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, universal_newlines=True).stdout.splitlines()


def diff(a, b):
    d = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    return "equal" if not d and len(a) == len(b) else "DIFFERENT at %d bytes, first 0x%02X" % (len(d), d[0] if d else -1)


def main(a):
    mode = a[0]
    if mode == "up":
        from pe_demo import open_chip
        img = json.load(open(a[1]))["eeprom24"]
        c = open_chip()
        c.p.route_can(False); c.p.usb_detach(False); c.p.spi_out(False); c.p.spi_slave(False); c.p.uio_drive(0, 0)
        c.load(img["words"], img.get("hart1", 0), None, 0)      # stopped
        preload(c, fill(int(a[2])))
        c.run(img.get("harts", 1))
        c.p.preset(8)
        print("PS_I2C_UP eeprom24 %d words, array filled (seed %s), preset 8" % (len(img["words"]), a[2]))
    elif mode == "test":
        seed, pre = int(a[1]), a[2]
        c = chip()
        out = []
        n0 = len(sh_lines("dmesg"))                       # only this test's kernel lines are counted below
        t, row = i2cdetect()
        out.append("I2C_DETECT %s" % row)
        r0 = ee_read()
        out.append("I2C_READ1 256 bytes vs fill: %s" % diff(r0, fill(seed)))
        new = fill(seed + 1000)
        t0 = time.time()
        ee_write(new)
        out.append("I2C_WRITE 256 bytes in %.3f s (32 pages; the write cycle is 2.5 ms each)" % (time.time() - t0))
        r1 = ee_read()
        out.append("I2C_READ2 256 bytes vs written: %s" % diff(r1, new))
        out.append("I2C_CHIP array vs written: %s" % diff(chip_array(c), new))
        new = sh_lines("dmesg")[n0:]
        bad = [l for l in new if re.search(r"cdns-i2c|at24.*(error|fail)|i2c.*(timeout|arbitration)", l, re.I)]
        out.append("I2C_DMESG error lines during this test: %d of %d new" % (len(bad), len(new)))
        open(pre + ".txt", "a").write("\n".join(out) + "\n")
        open(pre + "_i2cdetect.txt", "a").write(t)
        print("\n".join(out))
    elif mode == "pg16":
        seed, pre = int(a[1]), a[2]
        c = chip()
        base = chip_array(c)
        block = fill(seed + 2000)[:16]
        ee_write(block, 0x10)
        time.sleep(0.01)
        pred = list(base)
        for i, v in enumerate(block):                      # 24LC02B 6.2: the low 3 address bits roll over in the page
            pred[0x10 + (i % 8)] = v
        got = chip_array(c)
        line = "I2C_PG16 chip array vs the 8-byte page roll-over prediction: %s; vs a 16-byte write without roll-over: %s" % (
            diff(got, pred), diff(got, base[:0x10] + block + base[0x20:]))
        open(pre + ".txt", "a").write(line + "\n")
        print(line)
    elif mode == "hold":
        pre = a[1]
        c = chip()
        c.p.uio_drive(0x80, 0x00)                          # AXI host pulls P7 (SDA) low in the pad model
        try:
            t, row = i2cdetect()
            try:
                ee_read(16)
                rd = "read returned data"
            except OSError as e:
                rd = "read failed: %s" % e
        finally:
            c.p.uio_drive(0, 0)
        line = "I2C_HOLD SDA held low: i2cdetect %s; %s" % (row, rd)
        open(pre + ".txt", "a").write(line + "\n")
        print(line)
    elif mode == "down":
        c = chip()
        c.p.preset(0)
        c.stop()
        print("PS_I2C_DOWN")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
