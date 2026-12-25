#!/usr/bin/env python3
# 보드 쪽: PS CAN0(하드 제어기 + 업체 드라이버)이 평범한 프레임을 계속 보내는 동안, 칩이 자기 ACK bit 를 옮겨 찾은 다섯 값을 제어기 설정마다 적는 스크립트(판정하지 않음)
"""usage: python3 can_sp_board.py run <images.json> <can0_ref Hz> <out> <searches> <brp:ts1:ts2:sjw> [...]
       python3 can_sp_board.py tamper <the same>      control C1: the acknowledge goes out 4 ticks later than the chip takes it to
       python3 can_sp_board.py ordinary <images.json> <can0_ref Hz> <out> <seconds> <set> [...]      control C2: no search, only ordinary acknowledges
brp, ts1, ts2, sjw are numbers of time quanta (register value + 1). The chip is told the bit time only (chip_settings: ten bytes), the controller's
program (ps_can_flood) only its own registers; it sends random data frames without a pause and knows nothing of the chip.
Lines: SET <set> <the ten bytes> | CFG <set> <driver's answer> | SP <set> <i> <LO> <HI> <SL> <JW> <TQ> <error flags after probes> <after ordinary acknowledges> <bad frames> <ms>
       LOG <set> <i> <the probes: value and part * 2 + read, two bytes each> | STOP <set> <driver's answer> | CHIP <set> <status> <frames whose acknowledge was read> | TIME <set> <what> | BAD <where> | DONE <sets>"""
import json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
DONE, LOGA, NLOG = 0x10, 0xA0, 96
def chip_settings(quanta, xb):
    """Data memory 0 to 9 of can_ack_auto.pe, from the bit time alone: `quanta` = (1 + ts1 + ts2) * brp periods of 46.875 MHz, each 16/15 clocks of 20 ns."""
    n, k = divmod(16 * quanta, 15); t = round(16 * quanta / 30)
    return [n >> 8, n & 255, 0, k, 0, 15, t, t - 3, t // 2 - 10, t - xb]
class Flood:
    """The vendor's driver as a process: one command a line, one answer a line."""
    def __init__(self): self.p = subprocess.Popen([os.path.join(HERE, "ps_can_flood")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True, bufsize=1); self.init = self.p.stdout.readline().strip()
    def cmd(self, c):
        try: self.p.stdin.write(c + "\n"); self.p.stdin.flush()
        except BrokenPipeError: return "CF_DEAD"
        return self.p.stdout.readline().strip() or "CF_DEAD"
    def quit(self):
        if self.p.poll() is None: self.cmd("quit"); self.p.wait(5)
def search(c, w, x, n):
    for i in range(n):
        t = time.time(); c.fifo_write([1])
        while time.time() - t < 3:
            d = list(c.data_read(DONE, 9))
            if d[0] == (i + 1) & 255: break
        else: w("BAD no end %s %d %s" % (x, i, bytes(d).hex())); return
        w("SP %s %d %d %d %d %d %d %d %d %d %.1f" % ((x, i) + tuple(d[1:]) + ((time.time() - t) * 1000,)))
        if i < 3: w("LOG %s %d %s" % (x, i, bytes(c.data_read(LOGA, NLOG)).hex()))
def main(a):
    mode, img, out = a[0], json.load(open(a[1])), a[3]; xb = img["xb"] - (4 if mode == "tamper" else 0)
    if mode not in ("run", "tamper", "ordinary") or a[2] != "46875000": sys.exit(__doc__)
    from pe_demo import open_chip
    f = open(out, "w"); w = lambda s: (f.write(s + "\n"), f.flush())
    c = open_chip(); c.p.route_can(False); c.p.usb_detach(False); c.p.spi_out(False); c.p.spi_slave(False); c.p.uio_drive(0, 0); h = Flood(); w("INIT %s" % h.init)
    try:
        for x in a[5:]:
            t0 = time.time(); brp, ts1, ts2, sjw = map(int, x.split(":")); b = chip_settings((1 + ts1 + ts2) * brp, xb); w("SET %s %s" % (x, bytes(b).hex()))
            c.load(img["can_ack_auto"]["words"], 0, {0: b + [0] * 22}, 0); c.p.preset(9); w("CFG %s %s" % (x, h.cmd("cfg %d %d %d %d" % (brp, ts1, ts2, sjw))))
            c.run(1); time.sleep(0.01); r = h.cmd("go %d 8" % (1000 * brp + 100 * ts1 + 10 * ts2 + sjw))
            if not r.startswith("CF_GO"): w("BAD go %s %s" % (x, r)); continue
            w("TIME %s ready %.1f s" % (x, time.time() - t0)); time.sleep(0.02 if mode != "ordinary" else float(a[4]))
            if mode != "ordinary": search(c, w, x, int(a[4]))
            w("STOP %s %s" % (x, h.cmd("stop"))); r = c.data_read(0x1E, 2); w("CHIP %s %s %d" % (x, bytes(c.status_raw(16)).hex(), r[0] + 256 * r[1])); c.stop()
    finally: h.quit(); c.p.preset(0); c.stop()
    w("DONE %d" % len(a[5:])); print("DONE"); return 0
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
