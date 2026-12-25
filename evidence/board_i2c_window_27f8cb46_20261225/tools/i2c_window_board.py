#!/usr/bin/env python3
# 보드 쪽: PS I2C0(하드 제어기 + 업체 드라이버)을 호스트로, 호스트가 직접 훑은 두 끝과 칩이 스스로 찾은 두 끝을 SCL 분주값마다 적는 스크립트(판정은 PC 의 judge_i2c_window.py)
"""usage: python3 i2c_window_board.py run <images.json> <i2c0_ref Hz> <out> <searches> <D:Hz> [...]     chip searches, then the host sweep
          python3 i2c_window_board.py tamper <images.json> <i2c0_ref Hz> <out> <searches> <D:Hz>       control C1
          python3 i2c_window_board.py ordinary <images.json> <i2c0_ref Hz> <out> <searches> <D:Hz>     control C2
          python3 i2c_window_board.py capture <images.json> <i2c0_ref Hz> <out> <off> <D:Hz>           the chip's own capture of one read
The host knows nothing of the chip but its registers: it reads eight bytes, compares or writes them back.
Lines: INIT <D> <driver's answer> | SWEEP <D> <reads per offset> <first offset> <digits: reads right, one digit an offset>
       EDGE <D> <off> <bytes 4 to 7 read> | AUTO <D> <i> <host mask> <chip bitmap> <lo> <hi> <offset> <period> <result read twice the same> <ID right in every read>
       BAD <where> <reply> | COUNT <D> transfers <n> not acknowledged <n> | CAPT <D> <off> <edges>"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
ID, PAT = bytes([0x50, 0x45, 0x4C, 0x32]), bytes([0xA5, 0x5A, 0xC3, 0x3C])
READS, LO, HI = 4, -128, 126
s8 = lambda v: v - 256 if v > 127 else v
class Bm:
    """The vendor's driver as a process (ps_iic_bm): one command a line, one answer a line."""
    def __init__(self, ref, scl):
        self.p = subprocess.Popen([os.path.join(HERE, "ps_iic_bm"), str(ref), str(scl)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True, bufsize=1); self.init = self.p.stdout.readline().strip()
    def cmd(self, c):
        try: self.p.stdin.write(c + "\n"); self.p.stdin.flush()
        except BrokenPipeError: return "BM_DEAD"
        return self.p.stdout.readline().strip() or "BM_DEAD"
    def quit(self):
        if self.p.poll() is None: self.cmd("quit"); self.p.wait(5)
class Host:
    def __init__(self, w, d, ref, hz):
        self.w, self.d, self.n, self.bad = w, d, 0, 0; self.bm = Bm(ref, hz); w("INIT %d %s" % (d, self.bm.init))
    def read(self, n):
        r = self.bm.cmd("wr_rd 42 00 %d" % n); self.n += 1
        if r.startswith("BM_WR ok"): return bytes.fromhex(r.split()[2])
        self.bad += 1; self.w("BAD read %d %s" % (self.d, r)); return b""
    def write(self, reg, data):
        r = self.bm.cmd("write 42 " + (bytes([reg]) + data).hex()); self.n += 1
        if not r.startswith("BM_W ok"): self.bad += 1; self.w("BAD write %d %02x %s" % (self.d, reg, r))
    def done(self): self.w("COUNT %d transfers %d not acknowledged %d" % (self.d, self.n, self.bad)); self.bm.quit()
def sweep(h):
    h.write(0xFF, b"\0"); s = ""; seen = {}
    for off in range(LO, HI + 1):
        h.write(0xFE, bytes([off & 0xFF])); k = 0
        for _ in range(READS): v = h.read(8); k += v == ID + PAT; seen[off] = v[4:].hex()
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
def capture(c, h, off):
    h.write(0xFF, b"\0"); h.write(0xFE, bytes([off & 0xFF])); h.read(8)
    c.cap_cfg(0xC0, prescale=0, deep=True, trigger=(0x40, 0x40, 0x17)); c.cap_arm(); v = h.read(8); c.cap_stop(); n = min(int(c.status().cap_count), 512); ent = c.cap_read_deep(n)
    t = 0; ev = []; last = None
    for i, (pins, dt) in enumerate(ent):
        t += (dt + 1) if i else 0; now = (pins >> 6 & 1, pins >> 7 & 1)
        if last is None: ev.append("%d:%d%d" % ((t,) + now))
        elif now != last: ev.append("%d:%d%d" % ((t,) + now))
        last = now
    h.w("CAPT %d %d %s clock:SCL,SDA %s" % (h.d, off, v.hex(), " ".join(ev)))
def main(a):
    mode, img, ref, out = a[0], json.load(open(a[1])), int(a[2]), a[3]
    from pe_demo import open_chip
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush())
    c = open_chip(); c.p.route_can(False); c.p.usb_detach(False); c.p.spi_out(False); c.p.spi_slave(False); c.p.uio_drive(0, 0)
    try:
        for x in a[5:]:
            d, hz = map(int, x.split(":")); c.load(img["i2c_ordinary" if mode == "ordinary" else "i2c_auto"]["words"], 0, None, 0); c.run(1); c.p.preset(8); h = Host(w, d, ref, hz)
            if mode == "capture": capture(c, h, int(a[4]))
            else:
                for i in range(int(a[4])):
                    search(h, i, mode == "tamper")
                    if h.bad > 20: w("BAD stop %d more than 20 transfers not acknowledged" % d); break
                if mode == "run": sweep(h)          # after the chip's answers: the chip is never given an offset before it answers
            h.done(); w("CHIP %d status %s period %.3f" % (d, bytes(c.status_raw(16)).hex(), c.pel_period()))
    finally: c.p.preset(0); c.stop()
    w("DONE %s %d" % (mode, len(a[5:]))); print("DONE"); return 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
