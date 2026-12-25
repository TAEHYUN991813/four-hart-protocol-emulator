#!/usr/bin/env python3
# I2C v2 개발 측정(도장 전, 판정 없음): 칩 펌웨어 없이(응답하는 장치 없음) ps_iic_bm 으로 0x50 을 불러 NACK 이 오는지, 칩의 capture 로 SCL 의 실제 주기를 100·400 kHz 에서 재고, 끝난 뒤 SDA·SCL 이 1 인지 보는 스크립트(zcu_exec mmio 로 root 실행)
"""usage: python3 ps_i2c_devmeas.py <i2c0_ref Hz> <out file>
First access: one ps_iic_bm start in a child with a 5 s timeout (CfgInitialize, SetSClk, quit). Then the chip is
reset with no program running (every pin released), preset 8 (P6 = SCL, P7 = SDA from the PS). Per SCL setting:
the chip's deep capture watches P6 and P7 (prescale 0: dt + 1 clocks of 20 ns at 50 MHz, docs/capture.md), triggered
on the first START (SDA falls while SCL is high: tmask 0x40, tval 0x40, edge 0x17), ps_iic_bm reads one byte
from 0x50 (nobody answers: NACK expected) and writes one byte to 0x50; the capture gives the SCL rising-edge
intervals; afterwards the AXI status register shows the levels the chip reads on P6 and P7 (both 1 expected)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
BM = os.path.join(HERE, "ps_iic_bm")


def main(ref, out):
    f = open(out, "a")
    w = lambda s: (f.write(s + "\n"), f.flush(), print(s, flush=True))  # noqa: E731
    try:
        r = subprocess.run([BM, str(ref), "100000"], input="quit\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=5)
        w("DEVI2C first access rc %d: %s" % (r.returncode, " | ".join(r.stdout.strip().splitlines())))
        if r.returncode != 0 or "BM_INIT OK" not in r.stdout:
            w("DEVI2C_STOP first access failed")
            return 3
    except subprocess.TimeoutExpired:
        w("DEVI2C_STOP first access timed out")
        return 3
    from pe_demo import open_chip
    c = open_chip()                                    # hard reset
    c.p.route_can(False); c.p.usb_detach(False); c.p.spi_out(False); c.p.spi_slave(False); c.p.uio_drive(0, 0)
    c.stop()                                           # harts stopped: no device on the bus
    c.p.preset(8)
    w("DEVI2C chip stopped, preset 8; uio_oe 0x%02x (AXI word 2 bits 23..16), chip reads SCL %d SDA %d before" % (
        c.p.io.rd(0x08) >> 16 & 0xFF, c.p.uio() >> 6 & 1, c.p.uio() >> 7 & 1))
    try:
        for scl in (100000, 400000):
            c.cap_cfg(0xC0, prescale=0, deep=True, trigger=(0x40, 0x40, 0x17))
            c.cap_arm()
            r = subprocess.run([BM, str(ref), str(scl)], input="read 50 1\nwrite 50 00\nsclk\nquit\n", stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True, timeout=10)
            c.cap_stop()
            st = c.status()
            n = min(int(st.cap_count), 512)
            ent = c.cap_read_deep(n) if n else []
            t, last, rises = 0, None, []
            for i, (pins, dt) in enumerate(ent):
                if i:
                    t += dt + 1
                s6 = pins >> 6 & 1
                if last is not None and s6 == 1 and last == 0:
                    rises.append(t)
                last = s6
            per = [b - a for a, b in zip(rises, rises[1:])]
            lv = c.p.uio()                                 # AXI word 2 bits 15..8: uio_in the chip sees
            lines = r.stdout.strip().splitlines()
            w("DEVI2C scl %d: ps_iic_bm %s; capture entries %d, SCL rises %d, period clocks min %s median %s max %s "
              "(%s Hz at the median); after: chip reads SCL %d SDA %d; uio_oe 0x%02x" % (
                  scl, " | ".join(lines), n, len(rises), min(per) if per else "-", sorted(per)[len(per) // 2] if per else "-",
                  max(per) if per else "-", "%.0f" % (50e6 / sorted(per)[len(per) // 2]) if per else "-", lv >> 6 & 1, lv >> 7 & 1, c.p.io.rd(0x08) >> 16 & 0xFF))
    finally:
        c.p.preset(0)
        c.stop()
    w("DEVI2C_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), sys.argv[2]))
