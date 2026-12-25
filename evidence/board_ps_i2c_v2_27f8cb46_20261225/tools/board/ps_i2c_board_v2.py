#!/usr/bin/env python3
# ZCU104 보드 쪽 I2C v2: 리눅스 드라이버 대신 embeddedsw iicps 드라이버(수정 없음)를 담은 ps_iic_bm 으로, 칩의 eeprom24.pe 를 at24 와 같은 순서(page 쓰기, NACK polling, 반복 START 임의 읽기)로 읽고 쓰며 칩 메모리와 대조하는 스크립트(ps_hosts)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py, pehost/,
ps_i2c_board.py (v1, unchanged: up, hold of the SDA line, chip array helpers) and ps_iic_bm.

  python3 ps_i2c_board_v2.py test <i2c0_ref Hz> <scl Hz> <seed> <out prefix>
        detect (one-byte read at 0x50..0x57), read 256 (= the array filled with seed by v1 up), write 256 new bytes
        (seed + 1000) as 32 page writes of 8 with NACK polling (1 ms, at most 25 ms, as at24), read back, chip array
  python3 ps_i2c_board_v2.py pg16 <i2c0_ref Hz> <scl Hz> <seed> <out prefix>
        control C1: one 16-byte write at 0x10 (a host that takes the page as 16); chip array vs the 8-byte roll-over
  python3 ps_i2c_board_v2.py hold <i2c0_ref Hz> <scl Hz> <out prefix>
        control C2: the AXI host holds P7 (SDA) low; detect and a 16-byte read must fail; then it releases SDA
Reads are wr_rd: address byte, repeated START, read with NACK on the last byte and STOP (an at24 random read),
in 128-byte pieces (at24's io_limit).
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps_i2c_board as v1   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class Bm:
    def __init__(self, ref, scl, log):
        self.log = log
        self.p = subprocess.Popen([os.path.join(HERE, "ps_iic_bm"), str(ref), str(scl)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=log, universal_newlines=True, bufsize=1)
        self.init = self.line()
        if not self.init.startswith("BM_INIT OK"):
            raise SystemExit("PS_I2C_V2_STOP ps_iic_bm: %s" % self.init)
        self.polls = 0

    def line(self):
        l = self.p.stdout.readline().strip()
        self.log.write(l + "\n")
        self.log.flush()
        return l

    def cmd(self, c):
        self.log.write("> " + c + "\n")
        try:
            self.p.stdin.write(c + "\n")
            self.p.stdin.flush()
        except BrokenPipeError:
            return "BM_DEAD"
        return self.line() or "BM_DEAD"

    def read(self, off, n):
        out = []
        while n > 0:
            k = min(n, 128)
            for _ in range(26):                        # NACK during a write cycle: again after 1 ms (25 ms)
                r = self.cmd("wr_rd 50 %02x %d" % (off & 0xFF, k)).split()
                if r[:2] == ["BM_WR", "ok"]:
                    break
                if r[0] in ("BM_DEAD", "BM_TIMEOUT"):
                    raise IOError(" ".join(r))
                self.polls += 1
                time.sleep(0.001)
            else:
                raise IOError("read 0x%02x: no ACK in 25 ms" % off)
            out += list(bytes.fromhex(r[2]))
            off, n = off + k, n - k
        return out

    def write_page(self, off, data):
        for _ in range(26):
            r = self.cmd("write 50 %02x%s" % (off & 0xFF, bytes(data).hex())).split()
            if r[:2] == ["BM_W", "ok"]:
                return
            if r[0] in ("BM_DEAD", "BM_TIMEOUT"):
                raise IOError(" ".join(r))
            self.polls += 1
            time.sleep(0.001)
        raise IOError("write 0x%02x: no ACK in 25 ms" % off)

    def detect(self):
        row = ["50:"]
        for a in range(0x50, 0x58):
            r = self.cmd("read %02x 1" % a).split()
            row.append("%02x" % a if r[:2] == ["BM_R", "ok"] else "--")
            if r[0] in ("BM_DEAD", "BM_TIMEOUT"):
                row += ["(%s)" % r[0]]
                break
        return " ".join(row)

    def quit(self):
        if self.p.poll() is None:
            self.cmd("quit")
            self.p.wait(5)


def main(a):
    mode = a[0]
    if mode == "test":
        ref, scl, seed, pre = int(a[1]), int(a[2]), int(a[3]), a[4]
        c = v1.chip()
        out = []
        with open(pre + "_bm.txt", "a") as log:
            bm = Bm(ref, scl, log)
            out.append("I2C_BM %s" % bm.init)
            try:
                out.append("I2C_DETECT %s" % bm.detect())
                try:
                    out.append("I2C_READ1 256 bytes vs fill: %s" % v1.diff(bm.read(0, 256), v1.fill(seed)))
                except IOError as e:
                    out.append("I2C_READ1 256 bytes vs fill: DIFFERENT (read failed: %s)" % e)
                new = v1.fill(seed + 1000)
                t0 = time.time()
                try:
                    for p in range(0, 256, 8):
                        bm.write_page(p, new[p:p + 8])
                    out.append("I2C_WRITE 256 bytes in %.3f s (32 pages; NACKed polls %d)" % (time.time() - t0, bm.polls))
                except IOError as e:
                    out.append("I2C_WRITE failed: %s" % e)
                try:
                    out.append("I2C_READ2 256 bytes vs written: %s" % v1.diff(bm.read(0, 256), new))
                except IOError as e:
                    out.append("I2C_READ2 256 bytes vs written: DIFFERENT (read failed: %s)" % e)
                out.append("I2C_CHIP array vs written: %s" % v1.diff(v1.chip_array(c), new))
                out.append("I2C_POLLS NACKed polls in this test: %d" % bm.polls)
            finally:
                bm.quit()
        open(pre + ".txt", "a").write("\n".join(out) + "\n")
        print("\n".join(out))
    elif mode == "pg16":
        ref, scl, seed, pre = int(a[1]), int(a[2]), int(a[3]), a[4]
        c = v1.chip()
        with open(pre + "_bm.txt", "a") as log:
            bm = Bm(ref, scl, log)
            try:
                base = v1.chip_array(c)
                block = v1.fill(seed + 2000)[:16]
                bm.write_page(0x10, block)                     # one message of 16 data bytes
                time.sleep(0.01)
            finally:
                bm.quit()
        pred = list(base)
        for i, v in enumerate(block):                          # 24LC02B 6.2: the low 3 address bits roll over in the page
            pred[0x10 + (i % 8)] = v
        got = v1.chip_array(c)
        line = "I2C_PG16 chip array vs the 8-byte page roll-over prediction: %s; vs a 16-byte write without roll-over: %s" % (
            v1.diff(got, pred), v1.diff(got, base[:0x10] + block + base[0x20:]))
        open(pre + ".txt", "a").write(line + "\n")
        print(line)
    elif mode == "hold":
        ref, scl, pre = int(a[1]), int(a[2]), a[3]
        c = v1.chip()
        with open(pre + "_bm.txt", "a") as log:
            c.p.uio_drive(0x80, 0x00)                          # AXI host pulls P7 (SDA) low in the pad model
            try:
                bm = Bm(ref, scl, log)
                try:
                    row = bm.detect()
                    try:
                        bm.read(0, 16)
                        rd = "read returned data"
                    except IOError as e:
                        rd = "read failed: %s" % e
                finally:
                    bm.quit()
            except SystemExit as e:
                row, rd = "50: (init failed)", "read failed: %s" % e
            finally:
                c.p.uio_drive(0, 0)
        line = "I2C_HOLD SDA held low: detect %s; %s" % (row, rd)
        open(pre + ".txt", "a").write(line + "\n")
        print(line)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
