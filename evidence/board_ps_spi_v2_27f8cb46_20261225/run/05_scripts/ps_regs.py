#!/usr/bin/env python3
# ZCU104 PS 의 정해진 CRL_APB 레지스터 넷만 읽고, RST_LPD_IOU2 의 SPI0 리셋 비트(bit 3)만 풀거나 되돌리는 도구(ps_hosts, zcu_exec mmio 로 root 실행)
"""usage (on the board, through zcu_exec_y03.sh mmio ps_hosts ...):
  python3 ps_regs.py read                 prints the four registers below
  python3 ps_regs.py release-spi0         RST_LPD_IOU2 <- V0 & ~0x8 (only bit 3), read back, undo on mismatch
  python3 ps_regs.py restore <V0>         RST_LPD_IOU2 <- V0, only if V0 equals the current value outside bit 3
Addresses (crl_apb.h of Vitis 2023.1 zynqmp_pmufw: 17, 558, 600, 1058, 2142, 2214); any other is refused."""
import mmap
import os
import struct
import sys

BASE = 0xFF5E0000
READ = {0x238: "RST_LPD_IOU2", 0x07C: "SPI0_REF_CTRL", 0x084: "CAN0_REF_CTRL", 0x120: "I2C0_REF_CTRL"}
WRITE_OFF = 0x238
SPI0_BIT = 0x00000008


def mem():
    fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
    m = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=BASE)
    os.close(fd)
    return m


def rd(m, off):
    assert off in READ, "address not allowed: 0x%08X" % (BASE + off)
    return struct.unpack_from("<I", m, off)[0]


def wr(m, off, v):
    assert off == WRITE_OFF, "write not allowed: 0x%08X" % (BASE + off)
    struct.pack_into("<I", m, off, v & 0xFFFFFFFF)


def main(a):
    m = mem()
    if a[:1] == ["read"]:
        for off in sorted(READ):
            v = rd(m, off)
            note = ""
            if off == 0x238:
                note = " spi0_reset %d can0_reset %d i2c0_reset %d" % (v >> 3 & 1, v >> 7 & 1, v >> 9 & 1)
            else:
                note = " clkact %d divisor0 %d srcsel %d" % (v >> 24 & 1, v >> 8 & 0x3F, v & 7)
            print("PS_REG %s 0x%08X = 0x%08X%s" % (READ[off], BASE + off, v, note))
        return 0
    if a[:1] == ["release-spi0"]:
        v0 = rd(m, WRITE_OFF)
        print("PS_REG RST_LPD_IOU2 before 0x%08X" % v0)
        if not v0 & SPI0_BIT:
            print("PS_REG SPI0 reset already released, nothing written")
            return 0
        want = v0 & ~SPI0_BIT
        wr(m, WRITE_OFF, want)
        got = rd(m, WRITE_OFF)
        print("PS_REG RST_LPD_IOU2 wrote 0x%08X read 0x%08X" % (want, got))
        if got != want:
            wr(m, WRITE_OFF, v0)
            print("PS_REG MISMATCH, wrote back 0x%08X, now 0x%08X" % (v0, rd(m, WRITE_OFF)))
            return 1
        return 0
    if len(a) == 2 and a[0] == "restore":
        v0 = int(a[1], 16) if a[1].lower().startswith("0x") else int(a[1])
        cur = rd(m, WRITE_OFF)
        if (cur | SPI0_BIT) != (v0 | SPI0_BIT):
            print("PS_REG RESTORE_REFUSED current 0x%08X and 0x%08X differ outside bit 3" % (cur, v0))
            return 2
        wr(m, WRITE_OFF, v0)
        print("PS_REG RST_LPD_IOU2 restored 0x%08X (was 0x%08X), read 0x%08X" % (v0, cur, rd(m, WRITE_OFF)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
