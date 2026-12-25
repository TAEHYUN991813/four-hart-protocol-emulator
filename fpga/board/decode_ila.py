#!/usr/bin/env python3
# ILA CSV를 읽어 UART, SPI, I2C 프레임을 복원하는 판독 도구
import csv
import sys


def load(path):
    rows = list(csv.reader(open(path)))
    head = [h.strip() for h in rows[0]]
    idx = {}
    for name in ("pin_in", "pin_oe"):
        idx[name] = next(i for i, h in enumerate(head) if h.startswith(name))
    data = rows[2:]
    return [int(r[idx["pin_in"]], 16) for r in data], [int(r[idx["pin_oe"]], 16) for r in data]


def uart(p, pin, clocks=96):  # 500 kbaud at the 48 MHz chip clock
    out, i = [], 1
    while i < len(p) - 10 * clocks:
        if (p[i - 1] >> pin) & 1 and not (p[i] >> pin) & 1:
            mid = i + clocks * 3 // 2
            v = sum(((p[mid + k * clocks] >> pin) & 1) << k for k in range(8))
            out.append(v)
            i += 10 * clocks
        else:
            i += 1
    return out


def spi(p, sck=2, mosi=3, miso=4, cs=5):
    bits, tx, rx = [], [], []
    for a, b in zip(p, p[1:]):
        if not (b >> cs) & 1 and not (a >> sck) & 1 and (b >> sck) & 1:
            bits.append(((b >> mosi) & 1, (b >> miso) & 1))
    for i in range(0, len(bits) - 7, 8):
        tx.append(sum(bits[i + k][0] << (7 - k) for k in range(8)))
        rx.append(sum(bits[i + k][1] << (7 - k) for k in range(8)))
    return tx, rx


def i2c(p, scl=6, sda=7):
    ev, bits = [], []
    for a, b in zip(p, p[1:]):
        s0, d0, s1, d1 = (a >> scl) & 1, (a >> sda) & 1, (b >> scl) & 1, (b >> sda) & 1
        if s0 and s1 and d0 and not d1:
            ev.append("S")
            bits = []
        elif s0 and s1 and not d0 and d1:
            ev.append("P")
        elif not s0 and s1:
            bits.append(d1)
            if len(bits) == 9:
                ev.append(f"{sum(x << (7 - k) for k, x in enumerate(bits[:8])):02x}{'n' if bits[8] else 'a'}")
                bits = []
    return ev


d = sys.argv[1]
p, _ = load(f"{d}/zcu_uart.csv")
print("UART chip TX P0", [hex(x) for x in uart(p, 0)])
print("UART peer TX P1", [hex(x) for x in uart(p, 1)])
p, oe = load(f"{d}/zcu_spi.csv")
tx, rx = spi(p)
print("SPI MOSI", [hex(x) for x in tx], "MISO", [hex(x) for x in rx])
p, _ = load(f"{d}/zcu_i2c.csv")
print("I2C chip side", i2c(p))
p, _ = load(f"{d}/kd240_i2c.csv")
print("I2C KD240 side", i2c(p))
