#!/usr/bin/env python3
# PC 쪽(line_scope2): VCP 의 G474 진단 프로그램(g474_uart_scope2_unit)에 쉬는 줄 감시·적시기 감시·echo 를 차례로 시키고, 시작과 1분마다 S0~S3 전압 한 줄(ulvl), S3 붙잡기(hold)를 끼우며, 사건마다 시각과 표본 파일을 남기는 스크립트(판정 없음)
"""usage: python3 -B uart_scope_pc.py <vcp tty> <out> <part> [<part> ...]   parts run one after another:
  wet <minutes> <brr> <fmt> <burst> <idle_ms> [<mV>]  the wetting watch (the chip runs uart_echo at <brr> <fmt>): after a clean
                                                   probe, one "uwet 60 <burst> <idle_ms>" a minute: a burst of <burst> characters,
                                                   then <idle_ms> of watching S0 and S1 (S1 released) for a dip below <mV> (2500)
                                                   or a character from nowhere; one WET line a minute
  hold <0|1>                                       S3 held low by PA4 (1) or released (0) from here on: s3hold
  ulvl (S0..S3 in mV, S3 also with the PA4 pull-up and pull-down) runs at the start, before the first part and then once a minute,
  always between two other commands (it clears the kept events, which are read before)
  watch <minutes> [<S1 pin 8|10>]                  the quiet line watch (the chip has released P0 and P1: the board script's watch
                                                   phase): one "uwatch 60" a minute, one WATCH line a minute
  echo <minutes> <echo_s> <brr> <fmt> [<brr> <fmt> ...]   until <minutes> are over: find which listed setting the chip runs (a
                                                   probe: uart <brr> <fmt>, then scope 16 <seed> 16 1 0 must come back clean; none:
                                                   PROBE_FAIL and again after 1 s), then one scope of <echo_s> seconds (block 16,
                                                   gap 1 bit, as the registered uart rows), then uev for every kept event
  At most 16 events keep their window in one run (both parts together; maxev is what is left).
Lines: G474 <ustat> | PART <name> t=<s> | LVL <k> t=<s> wall=<epoch> <U_LVL answer> | HOLD <answer> | WET <k> t=<s> wall=<epoch> <U_WET answer> | WATCH <k> t=<s> wall=<epoch> <U_WATCH answer> | PROBE <k> t=<s> cfg=<i> ok|no <answer>
  | PROBE_FAIL <k> t=<s> | SCOPE <k> t=<s> wall=<epoch> cfg=<brr>,<fmt> seed= n= <U_SCOPE answer>
  | EV <j> wall=<epoch of the event> file=<name> mode=watch|echo cfg=<brr>,<fmt> <U_EV answer without S=>
  | EV_SWITCH <k> cfg <a> -> <b> (the events of scope k fell on a setting change) | LEVEL <k> t=<s> cfg=<brr>,<fmt> <s0_*, s1_* fields>
  | FAIL <why> | OFF <uoff> | DONE uart_scope watch_min= watch_events= scopes= events= kept= switch_events= probe_fail=
  | SCOPE_DONE events <N> minutes <M>      (N = watch events + echo events not on a setting change)
Event files: <out without .txt>_ev<jj>.txt, two lines: WALL <epoch> <local time> mode=.. cfg=.. <part counter>, then the U_EV line."""
import os, sys, time
import serial
FK, BLOCK, GAP = 144e6, 16, 1
class Unit:
    """The G474 program over its VCP: one command a line, one answer line a command."""
    def __init__(self, tty):
        self.s = serial.Serial(tty, 115200, timeout=0.2, write_timeout=3); time.sleep(0.2)
    def cmd(self, c, limit=3.0):
        self.s.reset_input_buffer(); self.s.write((c + "\n").encode()); end = time.time() + limit; buf = b""
        while time.time() < end:
            buf += self.s.read(self.s.in_waiting or 1)
            while b"\n" in buf:
                l, buf = buf.split(b"\n", 1); l = l.decode(errors="replace").strip()
                if l.startswith("U_") and not l.startswith("U_INIT"): return l
        return "U_DEAD no answer to '%s' in %.0f s" % (c, limit)
def fields(a):
    return dict(x.split("=", 1) for x in a.split() if "=" in x)
def bits(fmt):
    return 10 if fmt == "8N1" else 11
def main(a):
    tty, out = a[0], a[1]
    parts, i = [], 2
    while i < len(a):
        if a[i] == "hold":
            parts.append(("hold", a[i + 1])); i += 2
        elif a[i] == "wet":
            n = 7 if i + 6 < len(a) and a[i + 6] not in ("watch", "echo", "wet", "hold") else 6
            parts.append(("wet", float(a[i + 1]), int(a[i + 2]), a[i + 3], int(a[i + 4]), int(a[i + 5]), int(a[i + 6]) if n == 7 else 2500)); i += n
        elif a[i] == "watch":
            n = 2 if i + 2 < len(a) and a[i + 2] in ("8", "10") else 1
            parts.append(("watch", float(a[i + 1]), a[i + 2] if n == 2 else "10")); i += 1 + n
        elif a[i] == "echo":
            j = i + 3
            while j < len(a) and a[j] not in ("watch", "echo", "wet", "hold"): j += 1
            parts.append(("echo", float(a[i + 1]), float(a[i + 2]), [(int(b), f) for b, f in zip(a[i + 3:j:2], a[i + 4:j:2])])); i = j
        else: raise SystemExit("unknown part %s" % a[i])
    f = open(out, "a"); w = lambda s: (f.write(s + "\n"), f.flush())
    base = out[:-4] if out.endswith(".txt") else out
    st = {"k": 0, "cur": 0, "nev": 0, "kept": 0, "nsw": 0, "pfail": 0, "scopes": 0, "wmin": 0, "wev": 0}
    u, t0 = None, time.time()
    tl = [0.0]
    def lvl(force=False):
        if force or time.time() - tl[0] >= 60:
            tl[0] = time.time(); w("LVL %d t=%.1f wall=%.3f %s" % (st["k"], tl[0] - t0, tl[0], u.cmd("ulvl", 5)))
    rnd = lambda: "%08x" % (int.from_bytes(os.urandom(4), "little") | 1)
    def events(n, tc, mode, cfg):
        for i in range(n):
            e = u.cmd("uev %d" % i, 6); de = fields(e)
            wall = tc + int(de.get("us", 0)) / 1e6; name = "%s_ev%02d.txt" % (base, st["kept"])
            with open(name, "w") as g:
                g.write("WALL %.6f %s mode=%s cfg=%s part %d\n%s\n" % (wall, time.strftime("%F %T", time.localtime(wall)), mode, cfg, st["k"], e))
            w("EV %d wall=%.3f file=%s mode=%s cfg=%s %s" % (st["kept"], wall, os.path.basename(name), mode, cfg, e.split(" S=")[0]))
            st["kept"] += 1
    def probe(cfgs):
        for j in [st["cur"]] + [i for i in range(len(cfgs)) if i != st["cur"]]:
            if j >= len(cfgs): continue
            brr, fmt = cfgs[j]
            c = u.cmd("uart %d %s" % (brr, fmt))
            r = u.cmd("scope 16 %s %d %d 0" % (rnd(), BLOCK, GAP), 5) if c.startswith("U_CFG ok") else c
            d = fields(r)
            ok = r.startswith("U_SCOPE sent=") and d.get("got") == "16" and d.get("bad") == "0" and d.get("events") == "0"
            w("PROBE %d t=%.1f cfg=%d %s %s" % (st["k"], time.time() - t0, j, "ok" if ok else "no", r[:160]))
            if ok: return j
        return None
    def watch(minutes, pin):
        tp = time.time()
        while time.time() - tp < minutes * 60 - 1:
            lvl()
            secs = int(min(60, max(1, minutes * 60 - (time.time() - tp))))
            tc = time.time(); r = u.cmd("uwatch %d %d %s" % (secs, max(0, 16 - st["kept"]), pin), secs + 15)
            w("WATCH %d t=%.1f wall=%.3f %s" % (st["k"], tc - t0, tc, r)); d = fields(r)
            if not r.startswith("U_WATCH"): w("FAIL watch %d: %s" % (st["k"], r[:120])); st["k"] += 1; time.sleep(1); continue
            st["wmin"] += 1; st["wev"] += int(d.get("events", 0))
            events(int(d.get("kept", 0)), tc, "watch", "-"); st["k"] += 1
    def wet(minutes, brr, fmt, burst, idle_ms, mv):
        tp = time.time()
        while time.time() - tp < minutes * 60 - 1:
            lvl()
            if probe([(brr, fmt)]) is None:
                st["pfail"] += 1; w("PROBE_FAIL %d t=%.1f" % (st["k"], time.time() - t0)); time.sleep(1); st["k"] += 1; continue
            secs = int(min(60, max(1, minutes * 60 - (time.time() - tp))))
            tc = time.time(); r = u.cmd("uwet %d %d %d %d %d" % (secs, burst, idle_ms, max(0, 16 - st["kept"]), mv), secs + 20)
            w("WET %d t=%.1f wall=%.3f cfg=%d,%s %s" % (st["k"], tc - t0, tc, brr, fmt, r)); d = fields(r)
            if not r.startswith("U_WET"): w("FAIL wet %d: %s" % (st["k"], r[:120])); st["k"] += 1; time.sleep(1); continue
            st["wmin"] += 1; st["wev"] += int(d.get("events", 0))
            events(int(d.get("kept", 0)), tc, "wet", "%d,%s" % (brr, fmt)); st["k"] += 1
    def echo(minutes, echo_s, cfgs):
        tp = time.time()
        while time.time() - tp < minutes * 60:
            lvl()
            j = probe(cfgs)
            if j is None:
                st["pfail"] += 1; w("PROBE_FAIL %d t=%.1f" % (st["k"], time.time() - t0)); time.sleep(1); st["k"] += 1; continue
            st["cur"] = j; brr, fmt = cfgs[j]; seed = rnd(); n = min(1000000, int(FK / brr / bits(fmt) * min(echo_s, minutes * 60 - (time.time() - tp) + 1)))
            tc = time.time()
            r = u.cmd("scope %d %s %d %d %d" % (max(n, 16), seed, BLOCK, GAP, max(0, 16 - st["kept"])), 8 + 1.3 * echo_s + 25)
            st["scopes"] += 1
            w("SCOPE %d t=%.1f wall=%.3f cfg=%d,%s seed=%s n=%d %s" % (st["k"], tc - t0, tc, brr, fmt, seed, n, r))
            d = fields(r)
            if not r.startswith("U_SCOPE"):
                w("FAIL scope %d: %s" % (st["k"], r[:120])); st["k"] += 1; continue
            e_all = int(d.get("events", 0))
            events(int(d.get("kept", 0)), tc, "echo", "%d,%s" % (brr, fmt))
            if e_all:
                j2 = probe(cfgs)
                if j2 is not None and j2 != j:
                    st["nsw"] += e_all; w("EV_SWITCH %d cfg %d -> %d" % (st["k"], j, j2)); st["cur"] = j2
                else: st["nev"] += e_all
            w("LEVEL %d t=%.1f cfg=%d,%s %s" % (st["k"], tc - t0, brr, fmt, " ".join(x for x in r.split() if x.startswith(("s0_", "s1_", "vref_mv=", "adc")))))
            st["k"] += 1
    try:
        u = Unit(tty); s0 = u.cmd("ustat"); w("G474 " + s0)
        if not s0.startswith("U_STAT"): raise RuntimeError("no answer from the G474 program")
        lvl(True)
        for p in parts:
            w("PART %s t=%.1f" % (" ".join(str(x) for x in p), time.time() - t0))
            if p[0] == "hold": w("HOLD " + u.cmd("s3hold %s" % p[1]))
            elif p[0] == "wet": wet(*p[1:])
            elif p[0] == "watch": watch(p[1], p[2])
            else: echo(p[1], p[2], p[3])
    except Exception as e: w("FAIL %s: %s" % (type(e).__name__, e))
    try:
        if u: lvl(True); w("HOLD " + u.cmd("s3hold 0")); w("OFF " + u.cmd("uoff"))
    except Exception as e: w("FAIL uoff %s: %s" % (type(e).__name__, e))
    w("DONE uart_scope watch_min=%d watch_events=%d scopes=%d events=%d kept=%d switch_events=%d probe_fail=%d" % (
        st["wmin"], st["wev"], st["scopes"], st["nev"], st["kept"], st["nsw"], st["pfail"]))
    w("SCOPE_DONE events %d minutes %.1f" % (st["wev"] + st["nev"], (time.time() - t0) / 60)); return 0 if st["scopes"] or st["wmin"] else 3
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
