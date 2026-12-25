#!/usr/bin/env python3
# KD240 의 AXI IIC / AXI Quad SPI host 로 칩 device 에 쓰고 다시 읽어 일치 횟수를 세는 시험 도구
# Usage (on KD240, root): pe_xfer.py i2c|spi <repeats> [seed]
import ctypes
import fcntl
import os
import random
import struct
import subprocess
import sys

I2C_BUS, I2C_ADDR = 2, 0x42
SPIDEV = "/dev/spidev3.0"
SPI_IOC_MESSAGE1 = 0x40206B00
SPI_HZ = 585937


def i2c_once(data):
    w = ["i2ctransfer", "-y", str(I2C_BUS), f"w5@0x{I2C_ADDR:02x}", "0x00"] + [f"0x{b:02x}" for b in data]
    if subprocess.run(w, capture_output=True).returncode:
        return "wnack"
    r = subprocess.run(["i2ctransfer", "-y", str(I2C_BUS), f"w1@0x{I2C_ADDR:02x}", "0x00", f"r4@0x{I2C_ADDR:02x}"],
                       capture_output=True, text=True)
    if r.returncode:
        return "rnack"
    got = [int(x, 16) for x in r.stdout.split()]
    return "ok" if got == list(data) else "data " + " ".join(f"{x:02x}" for x in got)


def spi_xfer(fd, tx):
    t = ctypes.create_string_buffer(bytes(tx))
    r = ctypes.create_string_buffer(len(tx))
    msg = struct.pack("QQIIHBBBBBB", ctypes.addressof(t), ctypes.addressof(r), len(tx), SPI_HZ, 0, 8, 0, 0, 0, 0, 0)
    fcntl.ioctl(fd, SPI_IOC_MESSAGE1, msg)
    return list(r.raw)


def spi_rebind():
    """After a timeout the AXI Quad SPI FIFOs stay misaligned and every later transfer is wrong
    (11-05 chip ILA: the chip drove the right MISO, the host returned shifted bytes). Rebinding the
    spi-xilinx driver resets the IP; reopen spidev afterwards."""
    dev = "a0010000.spi"
    for op in ("unbind", "bind"):
        with open(f"/sys/bus/platform/drivers/xilinx_spi/{op}", "w") as f:
            f.write(dev)
    for _ in range(50):
        if os.path.exists(SPIDEV):
            return
        __import__("time").sleep(0.02)


def spi_once(fd, data):
    spi_xfer(fd, [0x00] + list(data))
    got = spi_xfer(fd, [0x80, 0, 0, 0, 0])[1:]
    return "ok" if got == list(data) else "data " + " ".join(f"{x:02x}" for x in got)


def main():
    kind, reps = sys.argv[1], int(sys.argv[2])
    if kind == "spiread":  # one read only, for an ILA capture triggered on the read command
        fd = os.open(SPIDEV, os.O_RDWR)
        print("XFER spiread", " ".join(f"{x:02x}" for x in spi_xfer(fd, [0x80, 0, 0, 0, 0])))
        return
    if kind == "i2cwrite":  # one address+pointer write, for an ACK capture
        print("XFER i2cwrite rc", subprocess.run(["i2ctransfer", "-y", str(I2C_BUS), f"w1@0x{I2C_ADDR:02x}", "0x00"]).returncode)
        return
    rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    fd = os.open(SPIDEV, os.O_RDWR) if kind == "spi" else None
    ok, first, tmo = 0, "", 0
    for _ in range(reps):
        data = [rnd.randrange(256) for _ in range(4)]
        try:
            res = i2c_once(data) if kind == "i2c" else spi_once(fd, data)
        except TimeoutError:
            res = "timeout"
            tmo += 1
            if kind == "spi":  # do not let a host-side timeout poison the next transfers
                os.close(fd)
                spi_rebind()
                fd = os.open(SPIDEV, os.O_RDWR)
        if res == "ok":
            ok += 1
        elif not first:
            first = f"want {' '.join(f'{x:02x}' for x in data)} got {res}"
    print(f"XFER {kind} ok {ok}/{reps} timeout {tmo} {first}")


main()
