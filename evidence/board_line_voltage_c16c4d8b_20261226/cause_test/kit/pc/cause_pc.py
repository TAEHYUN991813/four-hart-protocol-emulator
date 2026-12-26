#!/usr/bin/env python3
# PC 쪽: G474 진단 프로그램(g474_uart_cause_unit)에 F446 의심을 가리는 세 시험(임의 비트열이 모드를 바꾸는가, S3 전압과 되돌림 오류, S0 low 의 주인)을 차례로 시키고 줄마다 수를 적는 스크립트(판정 줄은 참고용)
"""usage: python3 -B cause_pc.py <vcp tty> <out> [<seconds of the released phase, 150>] [quick]
The board script runs "rel:<s>" (every chip pin released), then the chip's uart_echo at 1 Mbaud. Nothing here depends on the clock of
the board: the end of the released phase is seen when the chip echoes.
Lines: FOUND, LVL, T1 (one a stream), VTH, CAL, NOISE, T2 (one a row), LOW, T3, EV, END, SUM (one a question), DONE."""
import os, sys, time
import serial
TAG = {"uart": "U_CFG", "scope": "U_SCOPE", "nscope": "U_SCOPE", "scope3": "U_SCOPE", "uev": "U_EV", "ulvl": "U_LVL", "s3hold": "U_HOLD", "f446": "U_F446", "ustat": "U_STAT",
       "uoff": "U_OFF", "rnd": "U_RND", "s3cal": "U_CAL", "s3set": "U_SET", "s3get": "U_GET", "vth": "U_VTH", "nclk": "U_NCLK", "aecho": "U_AECHO", "low": "U_LOW"}
LEVELS = [900, 1050, 1200, 1350, 1500, 1650]
BITS = 1 << 20
class Unit:
    def __init__(self, tty):
        self.s = serial.Serial(tty, 115200, timeout=0.2, write_timeout=3); time.sleep(0.2); self.buf = b""; self.s.reset_input_buffer(); self.w = None
    def cmd(self, c, limit=5.0):
        want = TAG[c.split()[0]]; self.s.write((c + "\n").encode()); end = time.time() + limit
        while time.time() < end:
            self.buf += self.s.read(self.s.in_waiting or 1)
            while b"\n" in self.buf:
                l, self.buf = self.buf.split(b"\n", 1); l = l.decode(errors="replace").strip()
                if not l.startswith("U_") or l.startswith("U_INIT"): continue
                if l.startswith(want) or l.startswith("U_ERR"): return l
                if self.w: self.w("LATE " + l[:200])
        return "U_DEAD no answer to '%s' in %.0f s" % (c, limit)
def fields(a): return dict(x.split("=", 1) for x in a.split() if "=" in x)
def num(d, k): return int(d[k]) if d.get(k, "").lstrip("-").isdigit() else -1
def main(a):
    tty, out = a[0], a[1]; rel_s = float(a[2]) if len(a) > 2 and a[2] != "quick" else 150.0; quick = "quick" in a
    f = open(out, "a"); t0 = time.time(); base = out[:-4]
    w = lambda s: (f.write("%s\n" % s), f.flush())
    u = Unit(tty); u.w = w; T = lambda: "t=%.1f" % (time.time() - t0)
    sm = {}
    def ask(n=3): return num(fields(u.cmd("f446 ask %d 7" % n)), "ok")
    def setm(mode, n=5):
        r = u.cmd("f446 %s %d 7" % (mode, n)); return num(fields(r), "ok"), r
    name = lambda ok, n=3: "swd" if ok == n else "jtag" if ok == 0 else "unclear"
    try:
        s0 = u.cmd("ustat"); w("G474 " + s0)
        if not s0.startswith("U_STAT"): raise RuntimeError("no answer from the G474 program")
        r = u.cmd("f446 ask 10 7"); w("FOUND mode=%s %s" % (name(num(fields(r), "ok"), 10), r))
        w("LVL " + u.cmd("ulvl"))
        # T1: does a stream of random bits change the mode?
        tab = {k: [0, 0, 0] for k in ("rnd", "avoid", "ones")}
        for k in range(2 if quick else 10):
            for kind in ("rnd", "avoid", "ones"):
                b, _ = setm("jtag", 3); seed = "%08x" % (0x9E3779B9 * (k + 1) & 0xFFFFFFFF | 1)
                d = fields(u.cmd("rnd %d %s %s" % (BITS, seed, kind), 8)); q = ask()
                tab[kind][0] += 1; tab[kind][1] += name(b) == "jtag"; tab[kind][2] += name(q) == "swd"
                w("T1 %s seed=%s bits=%s pat=%s first=%s changed=%s us=%s before=%s after=%s" % (kind, seed, d.get("bits"), d.get("pat"), d.get("first"), d.get("changed"), d.get("us"), name(b), name(q)))
        for kind, (n, b, s) in tab.items(): w("SUM T1 %s streams=%d jtag_before=%d swd_after=%d" % (kind, n, b, s))
        # the input levels of the F446's SWCLK and the noise clocks that it sees
        ok, r = setm("swd"); w("MODE swd %s" % r)
        w("S3_FREE " + u.cmd("s3get")); v = fields(u.cmd("vth", 20)); w("VTH " + " ".join("%s=%s" % x for x in v.items()))
        hi, lo = num(v, "hi_ok"), num(v, "lo_ok"); mid = (hi + lo) // 2 if hi > 0 and lo > 0 else 1300
        levels = [("free", None, None)]
        for mv in LEVELS + [mid]:
            d = fields(u.cmd("s3cal %d" % mv)); w("CAL %d code=%s s3=%s" % (mv, d.get("code"), d.get("s3")))
            if num(d, "code") >= 0: levels.append(("%d%s" % (mv, "mid" if mv == mid and len(levels) == 7 else ""), num(d, "code"), num(d, "s3")))
        noise = {}
        for lname, code, _ in levels:
            for s1 in (0, 1):
                if time.time() - t0 > rel_s - 12: w("NOISE_SKIPPED %s s1=%d (the released phase ends)" % (lname, s1)); continue
                n, us = (20, 5000) if quick else (20, 500000) if code is None else (100, 5000)
                r = u.cmd("nclk %d %d %s %d" % (n, us, "off" if code is None else code, s1), 20); d = fields(r)
                noise[(lname, s1)] = d; w("NOISE s3=%s s1=%s n=%d us=%d zero=%s sum=%s max=%s sat=%s odd=%s noack=%s" % (lname, "busy" if s1 else "quiet", n, us, d.get("zero"), d.get("sum"), d.get("max"), d.get("sat"), d.get("odd"), d.get("noack")))
        w("LOW chip=released " + u.cmd("low"))
        w("REL_END %s" % T())
        # the chip starts to echo
        tw = time.time(); clean = False
        while time.time() - tw < rel_s + 60 and not clean:
            u.cmd("uart 144 8N1"); r = u.cmd("scope 16 5eed0001 16 1 0"); d = fields(r)
            clean = d.get("got") == "16" and d.get("bad") == "0" and d.get("events") == "0"
            if not clean: time.sleep(0.5)
        w("RUN %s %s" % ("ok" if clean else "FAIL the chip does not echo", T()))
        if not clean: raise RuntimeError("the chip does not echo")
        r = u.cmd("scope 16000 5eed0003 16 1 0", 20); d = fields(r); w("CHIP_LOW s0_lo_mode=%s s0_hi_mode=%s mV" % (d.get("s0_lo_mode"), d.get("s0_hi_mode")))
        # T2: echo at every level of S3, the F446 in SWD, then in JTAG
        best = (0, None); tot = {}
        na, nb, ms = (16000, 480, 500) if quick else (240000, 4000, 5000)
        for mode in ("swd", "jtag"):
            for lname, code, smv in levels:
                u.cmd("s3set off"); ok, r = setm(mode); before = name(ok, 5)
                u.cmd("s3set %s" % ("off" if code is None else code)); u.cmd("uart 144 8N1"); res = []
                for style, n, gap in (("steady", na, 1), ("bursts", nb, 10000)):
                    r = u.cmd("nscope %d %08x 16 %d 0" % (n, 0xC0DE0001 + 2 * len(tot) * 16, gap), 60); d = fields(r); d["over"] = "fail" in r or not r.startswith("U_SCOPE"); res.append(d)
                u.cmd("s3set off"); q1 = ask(); u.cmd("s3set %s" % ("off" if code is None else code)); u.cmd("uart 144 8N1")
                r = u.cmd("aecho %d %08x 32 0 %s" % (ms, 0xA0DE0001 + 2 * len(tot) * 16, mode), 60); d = fields(r); d["over"] = not r.startswith("U_AECHO trials"); d["bad"] = str(num(d, "wrong") + num(d, "lost")); res.append(d)
                g = fields(u.cmd("s3get")); u.cmd("s3set off"); q = ask()
                ev = [num(d, "events") for d in res]; wr = [num(d, "bad") for d in res]
                tot[(mode, lname)] = (before, name(q1), ev, wr)
                w("T2 f446=%s s3=%s s3_mv=%s s0_mv=%s before=%s | steady: sent=%s wrong=%d events=%d | gaps: sent=%s wrong=%d events=%d | mode then %s | after a line reset: bursts=%s wrong=%d events=%d held_low=%s | after=%s%s" % (
                    mode, lname, g.get("s3"), g.get("s0"), before, res[0].get("sent"), wr[0], ev[0], res[1].get("sent"), wr[1], ev[1], name(q1), res[2].get("trials"), wr[2], ev[2], res[2].get("held"), name(q),
                    " STOPPED_EARLY" if any(d["over"] for d in res) else ""))
                if mode == "swd" and ev[2] > best[0]: best = (ev[2], (lname, code))
        for mode in ("swd", "jtag"):
            rows = {k[1]: v for k, v in tot.items() if k[0] == mode}
            w("SUM T2 f446=%s rows=%d | echo: events=%d at %s | after a line reset: events=%d at %s | rows that left %s during the echo: %s" % (mode, len(rows),
                sum(v[2][0] + v[2][1] for v in rows.values()), ",".join(k for k, v in rows.items() if v[2][0] + v[2][1]) or "none",
                sum(v[2][2] for v in rows.values()), ",".join(k for k, v in rows.items() if v[2][2]) or "none", mode, ",".join(k for k, v in rows.items() if v[1] != mode) or "none"))
        # T3: whose low is it?
        u.cmd("s3set off"); ok, r = setm("swd"); w("MODE swd %s" % r)
        w("LOW chip=idle_high " + u.cmd("low"))
        lname, code = best[1] if best[1] else levels[-1][:2]
        u.cmd("s3set %s" % ("off" if code is None else code)); u.cmd("uart 144 8N1")
        r = u.cmd("aecho %d 5eed0005 32 6 swd" % (1000 if quick else 8000), 60); d = fields(r); w("T3 s3=%s %s" % (lname, r))
        for i in range(max(0, num(d, "kept"))):
            e = u.cmd("uev %d" % i, 8); de = fields(e); nm = "%s_ev%02d.txt" % (base, i)
            with open(nm, "w") as g: g.write(e + "\n")
            vr, thr = num(de, "vref_mv"), num(de, "thr"); S = bytes.fromhex(de.get("S", "")); s0 = [round(x * vr / 256) for x in S[0::2]]
            band = lambda lo, hi: sum(lo <= x < hi for x in s0); run = best_run = 0
            for x in s0: run = run + 1 if 600 <= x < 1000 else 0; best_run = max(best_run, run)
            s3 = [round(x * vr / 256) for x in S[3::4]]; s1 = [round(x * vr / 256) for x in S[1::4]]
            w("EV %d file=%s us=%s kind=%s S0 samples %d: below 350 mV %d, 350 to 600 %d, 600 to 1000 %d, 1000 to 2500 %d, above %d; longest run in 600 to 1000: %d samples = %.1f us; S1 min %s, S3 %s to %s mV" % (i, os.path.basename(nm), de.get("us"), de.get("kind"), len(s0), band(0, 350), band(350, 600), band(600, 1000), band(1000, 2500), band(2500, 9999), best_run, best_run * 0.611, min(s1, default=None), min(s3, default=None), max(s3, default=None)))
        # the end: S3 free, the F446 in JTAG mode
        u.cmd("s3set off"); a_, _ = setm("swd", 3); b_, r = setm("jtag", 10); w("END asked in swd: %d of 3 answered, then %s" % (a_, r)); w("END_MODE %s" % name(b_, 10))
        w("LVL " + u.cmd("ulvl"))
        rc = 0
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e)); rc = 3
    try: u.cmd("s3set off"); u.cmd("f446 jtag 3 7"); w("OFF " + u.cmd("uoff"))
    except Exception as e: w("FAIL uoff %s" % e)
    w("DONE cause %s" % T()); return rc
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
