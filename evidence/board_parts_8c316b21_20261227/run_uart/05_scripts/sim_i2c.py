#!/usr/bin/env python3
# 보드의 I2C 스크립트(i2c1_board.py)를 부품 모형이 있는 시뮬레이션에서 그대로 돌리고, 선에서 모은 모든 전송을 허용 목록과 대조하는 시험
"""usage: sim_i2c.py <Vtb_i2c> <work folder> [case ...]      cases: see CASES; prints one line per case and SIM_I2C PASS|FAIL"""
import io, json, os, sys
import contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, ".."))
import simboard, judge_parts
import i2c1_board, i2c1_rules as R
import check_transfers


class SimLinux:
    """i2c1_linux.Linux with the same functions, on the part models."""
    sim = None

    def x(self, chan, a7, wr=(), nrd=0):
        a = self.sim.cmd("L %d %x %s %d" % (chan, a7, "".join("%02x" % b for b in wr) or "-", nrd))
        self.n += 1
        return -6 if a == "NACK" else -16 if a == "BUSY" else list(bytearray.fromhex(a)) if a != "-" else []

    def __init__(self): self.n = 0; self.noise = False
    def describe(self): return "simulated"
    def ina_reg(self, reg): r = self.x(3, 0x40, [reg], 2); return r if isinstance(r, int) else r[0] << 8 | r[1]
    def ina_mv(self): r = self.ina_reg(2); return -1 if r < 0 else int(round(r * 1.25))

    def eeprom(self):
        r = [self.x(0, 0x54 + b, [0], 256) for b in range(4)]
        return b"" if any(isinstance(x, int) for x in r) else bytes(bytearray(sum(r, [])))

    def tca_in(self): return self.x(-1, 0x20, [0], 2)
    def absent(self, a7): return self.x(-1, a7, (), 1)
    def switch(self): r = self.x(-1, 0x74, (), 1); return r if isinstance(r, int) else r[0]
    def set_switch(self, v): return self.x(-1, 0x74, [v], 0)
    def irqs(self): return self.n
    def currents(self): self.x(2, 0x43, [0x8C], 2); return [3000, 700]


def run(exe, work, name, khz, n=1, plus=(), before=None, words=None, edit=None):
    """One run of the board script. before(sim): faults planted first. Returns (records, transfers, log summary, text)."""
    log, raw, js = [os.path.join(work, name + e) for e in (".bus", ".jsonl", ".json")]
    img = json.load(open(os.path.join(HERE, "..", "images_parts.json")))
    if words: img["i2c"]["core0"]["words"] = words
    json.dump(img, open(js, "w"))
    sim = simboard.Sim(exe, "+log=" + log, *plus)
    simboard.attach(sim)
    SimLinux.sim = sim
    i2c1_board.Linux = SimLinux
    out = io.StringIO()
    try:
        if before: before(sim)
        with contextlib.redirect_stdout(out):
            rc = i2c1_board.main(["i2c1_board.py", js, raw, str(n)] + [str(k) for k in khz])
    finally:
        sim.close()
    open(os.path.join(work, name + ".out"), "w").write(out.getvalue())
    recs = [json.loads(x) for x in open(raw)]
    return rc, recs, check_transfers.check(log), out.getvalue()


Base = SimLinux                        # planted() below puts another class in the place of SimLinux
i2c1_board.QUIET = 0.001


def good(r): return judge_parts.window(r) == []


def main():
    exe, work = sys.argv[1], sys.argv[2]
    os.makedirs(work, exist_ok=True)
    want = sys.argv[3:]
    ok_all = True

    def case(name, f):
        nonlocal ok_all
        if want and name not in want: return
        ok, s = f()
        ok_all &= ok
        print("SIM_I2C %-14s %s %s" % (name, "PASS" if ok else "FAIL", s), flush=True)

    def plain(khz, plus=(), n=2):
        def f():
            rc, recs, c, _ = run(exe, work, "%dk%s" % (khz, "".join(plus).replace("+", "_").replace("=", "")), [khz], n, plus)
            t = c["times"]
            return rc == 0 and len(recs) == n and all(good(r) for r in recs) and c["ok"], \
                "windows %d of %.0f ms, %s; tLOW %d tHIGH %d tSU;DAT %d tHD;STA %d tSU;STA %d tSU;STO %d tBUF %d ns" % (
                    len(recs), max(r["ms"] for r in recs), c["text"], t["tLOW"], t["tHIGH"], t["tSU;DAT"], t["tHD;STA"], t["tSU;STA"], t["tSU;STO"], t["tBUF"])
        return f

    case("100k", plain(100))
    case("400k", plain(400))
    case("400k_fastrise", plain(400, ("+rise=2", "+tvd=5")))
    case("100k_slowrise", plain(100, ("+rise=50",)))
    case("400k_slowhost", plain(400, ("+acc=1500",), 1))       # 30 us for each access of the board's Python instead of 6

    def planted(cls, name, khz, n=1):
        """A run with SimLinux replaced by a class that plants a fault just before the window or removes it after."""
        keep = globals()["SimLinux"]
        globals()["SimLinux"] = cls
        try:
            return run(exe, work, name, [khz], n)
        finally:
            globals()["SimLinux"] = keep

    def at_window(fault, undo=None):
        class L(Base):
            on = True
            def ina_mv(self):                  # the last thing Linux does before the window
                v = Base.ina_mv(self)
                if self.on: self.sim.cmd("F " + fault)
                return v
            def switch(self):                  # the first thing after it
                self.on = False
                if undo: self.sim.cmd("F " + undo)
                return Base.switch(self)
        return L

    def busy():        # another reader on the board's Linux: no window at all
        class L(Base):
            def irqs(self): self.n += 1; return self.n
        rc, recs, c, txt = planted(L, "busy", 100)
        return rc == 3 and not recs and c["transfers"] == [] and "by itself" in txt, txt.strip().splitlines()[-1].split(" ", 1)[1]
    case("linux_busy", busy)

    def ch2():         # the switch stands on channel 2 when the window starts: one read, then nothing
        rc, recs, c, _ = planted(at_window("swch 4"), "ch2", 100)
        n = c["transfers"]
        return "channel 2 is open" in (recs[0]["err"] or "") and [t[:3] for t in n] == [[0x74, [], 1]] and c["ok"], "%s; transfers %s" % (recs[0]["err"], n)
    case("switch_at_ch2", ch2)

    def stuck():       # a part holds SDA low from before the window: no transfer at all, and the script stops
        rc, recs, c, txt = planted(at_window("sda 1"), "stuck", 100)
        return rc == 3 and "bus not idle" in (recs[0]["err"] or "") and c["transfers"] == [] and "STOP" in txt, "%s; transfers %d; %s" % (recs[0]["err"], len(c["transfers"]), txt.strip().splitlines()[-1].split(" ", 1)[1])
    case("sda_stuck", stuck)

    def flip():        # one wrong bit in what the chip reads: the record must differ from Linux's
        rc, recs, c, _ = planted(at_window("flip 517", "flip -1"), "flip", 400)
        a, b = recs[0]["ee"], recs[0]["linux"]["after"]["ee"]
        d = [i // 2 for i in range(0, 2048, 2) if a[i:i + 2] != b[i:i + 2]]
        return d == [517] and not good(recs[0]), "differing bytes %s" % d
    case("one_bit_wrong", flip)

    def gone():        # the EEPROM does not answer: an error with the address, and the switch back at its start value
        rc, recs, c, _ = planted(at_window("gone 1", "gone 0"), "gone", 100)
        r = recs[0]
        return "0x54 answered status 0xa1" in (r["err"] or "") and r["linux"]["switch"] == r["sw0"] == r.get("sw1") and c["ok"], "%s; switch back at 0x%02x" % (r["err"], r["linux"]["switch"])
    case("eeprom_gone", gone)

    def cut():         # the host stops in the middle of an EEPROM read: lines free, switch back, and the next window is good
        orig, left = i2c1_board.Bus.need, [7]
        def need(self, a7, wr=(), nrd=0):
            if nrd == 128:
                left[0] -= 1
                if left[0] == 0:
                    self.chip.fifo_write(R.command(a7, wr, nrd, self.start)); self.chip.fifo_read(37)
                    raise RuntimeError("host cut")
            return orig(self, a7, wr, nrd)
        i2c1_board.Bus.need = need
        try:
            rc, recs, c, _ = run(exe, work, "cut", [400], 2)
        finally:
            i2c1_board.Bus.need = orig
        r = recs[0]
        only = [b for b in c["bad"] if "cut transfer" not in b and "without a STOP" not in b]      # the cut read itself has no STOP
        return rc == 0 and "host cut" in (r["err"] or "") and r["lines_end"] == 3 and r["linux"]["switch"] == r["sw0"] == r.get("sw1") and good(recs[1]) and not only, \
            "%s; switch back at 0x%02x, second window %s; cut segments %d" % (r["err"], r["linux"]["switch"], "good" if good(recs[1]) else "bad", len(c["bad"]))
    case("host_cut", cut)

    def norestore():   # the reason for the restore: without it Linux's own reads fail, because its driver remembers channel 3
        orig = i2c1_board.Bus.switch
        i2c1_board.Bus.switch = lambda self, value=None: value if value is not None and value == self.start else orig(self, value)
        class L(Base):
            def set_switch(self, v): return []
        try:
            rc, recs, c, txt = planted(L, "norestore", 400)
        finally:
            i2c1_board.Bus.switch = orig
        return rc == 3 and recs[0]["linux"]["switch"] != recs[0]["sw0"] and "the switch was not back" in txt, "switch left at 0x%02x, start 0x%02x" % (recs[0]["linux"]["switch"], recs[0]["sw0"])
    case("no_restore", norestore)

    def planted_transfer(name, cmd, word, at=R.ABSENT):
        """The checker itself: a transfer sent past the rules, just before the first one to the address at, must be flagged."""
        def f():
            orig, todo = i2c1_board.Bus.xfer, [cmd]
            def xfer(self, a7, wr=(), nrd=0):
                if a7 == at and todo:
                    self.chip.fifo_write(todo.pop()); self.chip.fifo_read(1 + cmd[3], polls=300)
                return orig(self, a7, wr, nrd)
            i2c1_board.Bus.xfer = xfer
            try:
                rc, recs, c, _ = run(exe, work, name, [400])
            finally:
                i2c1_board.Bus.xfer = orig
            return not c["ok"] and any(word in b for b in c["bad"]), "flagged: %s" % "; ".join(c["bad"][:3])
        return f
    case("planted_power", planted_transfer("planted_power", [1, 0x43, 1, 2, 0x8C], "address 0x43 is a power device"))
    case("planted_ch2", planted_transfer("planted_ch2", [1, 0x74, 1, 0, 0x04], "a switch value with bit 2"))
    case("planted_write", planted_transfer("planted_write", [1, 0x54, 2, 0, 0x00, 0x55], "wr [0, 85] rd 0: an EEPROM transfer is one address byte and a read", 0x54))
    print("SIM_I2C %s" % ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
