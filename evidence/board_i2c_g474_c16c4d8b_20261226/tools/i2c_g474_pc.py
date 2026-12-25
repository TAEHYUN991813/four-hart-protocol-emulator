#!/usr/bin/env python3
# PC 쪽: VCP 의 G474 I2C2 호스트(g474_i2c_host)로, 호스트가 직접 훑은 두 끝과 칩이 스스로 찾은 두 끝을 TIMINGR 설정마다 적는 스크립트(board_i2c_window 의 i2c_window_board.py 를 옮김, 판정은 judge_i2c_g474.py)
"""usage: python3 i2c_g474_pc.py <mode> <vcp tty> <out> <searches> <id:timingr> [...]     mode: run | tamper | ordinary | dev
  run       the chip's searches, then the host's sweep (the chip is never given an offset before it answers)
  tamper    control C1: the host spoils bytes 4 to 7 it writes back in rounds 16 to 31 and 44 to 47
  ordinary  control C2: the chip image without the launcher (loaded by the runner); every round passes
  dev       as run, for the development settings (before the registration; no verdict)
The chip side (image loaded, PADS bit 18 on) is started by the runner before this script and stopped after it.
Lines (as i2c_window_board.py, so judge_i2c_window's rules apply): INIT <id> <cfg answer> got <scl_est> | SWEEP <id> <reads> <first> <digits>
  | EDGE <id> <off> <bytes 4 to 7> | AUTO <id> <i> <host mask> <chip bitmap> <lo> <hi> <offset> <period> <same twice> <ID right>
  | BAD <where> <answer> | COUNT <id> transfers <n> not acknowledged <n> | DONE <mode> <settings>"""
import sys, time
import serial
ID, PAT = bytes([0x50, 0x45, 0x4C, 0x32]), bytes([0xA5, 0x5A, 0xC3, 0x3C])
READS, LO, HI = 4, -128, 126
s8 = lambda v: v - 256 if v > 127 else v
class Bm:
    """The G474 program over its VCP: one command a line, one answer a line (the words of ps_iic_bm)."""
    def __init__(self, tty):
        self.s = serial.Serial(tty, 115200, timeout=3); time.sleep(0.2); self.s.reset_input_buffer()
    def cmd(self, c):
        self.s.write((c + "\n").encode())
        for _ in range(4):                      # skip an empty line or a late BM_INIT banner
            r = self.s.readline().decode(errors="replace").strip()
            if r and not r.startswith("BM_INIT"): return r
        return "BM_DEAD"
class Host:
    def __init__(self, bm, w, d, t):
        self.bm, self.w, self.d, self.n, self.bad = bm, w, d, 0, 0
        r = bm.cmd("cfg %08x" % t); hz = r.split("scl_est=")[-1] if "scl_est=" in r else "0"
        w("INIT %d %s got %s" % (d, r, hz))
        if not r.startswith("BM_CFG ok"): self.bad += 1
    def read(self, n):
        r = self.bm.cmd("wr_rd 42 00 %d" % n); self.n += 1
        if r.startswith("BM_WR ok"): return bytes.fromhex(r.split()[2])
        self.bad += 1; self.w("BAD read %d %s" % (self.d, r)); return b""
    def write(self, reg, data):
        r = self.bm.cmd("write 42 " + (bytes([reg]) + data).hex()); self.n += 1
        if not r.startswith("BM_W ok"): self.bad += 1; self.w("BAD write %d %02x %s" % (self.d, reg, r))
    def done(self): self.w("COUNT %d transfers %d not acknowledged %d" % (self.d, self.n, self.bad))
def sweep(h):
    h.write(0xFF, b"\0"); s = ""; seen = {}
    for off in range(LO, HI + 1):
        h.write(0xFE, bytes([off & 0xFF])); k = 0
        for _ in range(READS): v = h.read(8); k += v == ID + PAT; seen[off] = v[4:].hex()
        if h.bad > 100: h.w("BAD stop %d the sweep ends at %d: more than 100 transfers not acknowledged (no SWEEP line)" % (h.d, off)); return
        s += str(k)
    h.w("SWEEP %d %d %d %s" % (h.d, READS, LO, s))
    for i in range(1, len(s)):
        if s[i] != s[i - 1]:
            for off in (LO + i - 1, LO + i): h.w("EDGE %d %d %s" % (h.d, off, seen[off]))
def search(h, i, tamper):
    h.write(0xFF, b"\0"); mask = 0; idok = True
    for k in range(48):
        v = h.read(8); idok &= v[:4] == ID
        if tamper and (16 <= k < 32 or k >= 44): v = v[:4] + bytes([v[4] ^ 0x10] if len(v) > 4 else []) + v[5:]
        mask |= (v == ID + PAT) << k; h.write(0x00, v)
    r, r2 = h.read(16), h.read(16); v = r.ljust(16, b"\0"); idok &= v[:4] == ID
    h.w("AUTO %d %d %012x %s %d %d %d %.3f %d %d" % (h.d, i, mask, v[:9:-1].hex(), s8(v[4]), s8(v[5]), s8(v[6]), v[7] + v[8] / 256 + 256 * v[9], r == r2, idok))
def main(a):
    mode, tty, out, n = a[0], a[1], a[2], int(a[3]); assert mode in ("run", "tamper", "ordinary", "dev"), mode
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush())
    bm = Bm(tty); st = bm.cmd("status"); w("G474 %s" % st)
    if not st.startswith("BM_STATUS"): w("BAD start no answer from the G474 program"); w("DONE %s 0" % mode); return 3
    for x in a[4:]:
        d, t = x.split(":"); d, t = int(d), int(t, 16); h = Host(bm, w, d, t)
        for i in range(n):
            search(h, i, mode == "tamper")
            if h.bad > 20: w("BAD stop %d more than 20 transfers not acknowledged" % d); break
        if mode in ("run", "dev"): sweep(h)
        h.done(); w("HOST %d %s" % (d, bm.cmd("status")))
    w("DONE %s %d" % (mode, len(a[4:]))); print("DONE"); return 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
