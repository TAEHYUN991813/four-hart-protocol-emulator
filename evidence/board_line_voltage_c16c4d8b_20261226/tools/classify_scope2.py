#!/usr/bin/env python3
# classify_scope.py(line_scope3)의 새 판: 늦게 온 답(다음 명령 줄에 붙은 U_SCOPE, LATE 줄)을 제 명령에 돌려 읽고, PROBE·LVL 줄에서 잡힌 사건(깨진 탐침, 쉬는 S0·S1 이 낮은 LVL)을 표와 SUMMARY 에 넣는 판별 스크립트
"""usage: python3 -B classify_scope.py <out.txt>
Per event (EV line + its file): levels around the event, the S0 decode at 115200, one class:
  ga  S0 high between 1.3 and 2.3 V around the event, low normal: the pull-up lost (the chip is fine)
  na  S0 and S1 lows (or highs) shifted together: GND
  da  S0 held at one level for more than 3 character times while the G474 was sending on S1: strand open
      (held high near 3.3 V: the J87 side; held low: pull-up and strand together)
  ra  S0 waveform normal but the character wrong: decoded wire = received -> the chip sent another one (or got another on S1);
      decoded wire = expected -> the PA9 strand / the G474 input. At 1 Mbaud (1.8 samples a bit on S0) not decodable: ra?
  ma  single-sample pulses on S0 near the event (narrow pulses: noise); seen only where a bit spans several samples
  --  none of these
Watch events (mode=wet: the chip runs uart_echo, S1 released in the idle part; mode=watch: chip released, G474 pull-downs):
  w-F446  S0 alone below, at 0.2..1.1 V: someone pulls S0 down (the F446's PA13 through R30 220 Ohm: 3.3 x 220 / 1720 = 0.42 V)
  f446    (echo) S0 held low longer than a frame at 0.2..1.1 V: the same
  w-R18   S0 alone below the threshold (wet: at about 1.3..1.4 V = the FPGA's weak '1' alone): the S0 pull-up R18 side (5h, R18 legs, + rail)
  w-R5    S1 alone: the S1 pull-up R5 side (9h -> 6h, row 6 j -> top + rail)
  w-rail  S0 and S1 together: the + rail or J55-11
  w-rx    a character came while nothing was sent and no sample was below the threshold: a pulse shorter than the sampling, or PA9 side
Probe and level events (line_scope3 classify_scope2.py): a PROBE, inside a wet or echo part, whose own 16-character scope broke (got below
16, a wrong character or a flag) and was not merely a try at another speed than the chip's (the next probe of the same round came back clean
at another setting); the probes of waitrun and waitrel wait for the chip on purpose and are left out. And an LVL whose S0 or S1 is below 2.5 V. Late answers (a U_SCOPE written on the line of a later command, or a LATE line of
uart_scope_pc2.py) are given back to the SCOPE that waited in vain (LATE_ANSWER lines). Classes of these events:
  p-F446  S0 alone low at an LVL near the event, 0.2..1.1 V   p-R18  S0 alone at 1.2..1.5 V   p-rail  S0 and S1 low together
  p-R5    S1 alone low                                        p-?    a probe broke and no LVL within 10 s shows a low line
Lines: PLEV t=<s> wall=<epoch> kind=probe|lvl <what> s0= s1= s3= class=<x> | LATE_ANSWER ...
Lines: EVENT <j> ... / LV ... / WIRE ... / CLASS <x> <why> | LEVELS <field> min= max= first= last= over <k> rounds | SUMMARY ..."""
import os, re, sys
TS = 1e9 / 2.4e6
S0_TS = TS * 4 / 3
def fields(a):
    return dict(x.split("=", 1) for x in a.split() if "=" in x)
def mode(a):
    c = {}
    for x in a: c[round(x, 2)] = c.get(round(x, 2), 0) + 1
    return max(c, key=c.get) if c else None
def stats(v, vr, thr):
    """stable high / low levels (V) of one channel's samples, longest run of one class (samples), single-sample pulses, rises"""
    hi, lo, run, best, bk, gl = [], [], 0, 0, None, 0
    k = [1 if x >= thr else 0 for x in v]
    for i, x in enumerate(v):
        same = i > 0 and k[i] == k[i - 1]
        if same: (hi if k[i] else lo).append(x * vr / 256.0)
        run = run + 1 if same else 1
        if run > best: best, bk = run, k[i]
        if 0 < i < len(v) - 1 and k[i - 1] == k[i + 1] != k[i]: gl += 1
    return {"hi_mode": mode(hi), "hi_min": min(hi) if hi else None, "lo_mode": mode(lo), "lo_max": max(lo) if lo else None,
            "run": best, "run_cls": bk, "glitch": gl, "rises": sum(1 for i in range(1, len(k)) if k[i] and not k[i - 1])}
def decode(t, k, bit, nbits):
    """UART frames from (time ns, class) samples: start = a low after a high, each bit read at its middle (nearest sample)"""
    out, i, n = [], 1, len(t)
    def at(x):
        a, b = 0, n - 1
        while a < b:
            m = (a + b) // 2
            if t[m] < x: a = m + 1
            else: b = m
        if a and abs(t[a - 1] - x) < abs(t[a] - x): a -= 1
        return k[a] if abs(t[a] - x) < bit / 3 else None
    while i < n:
        if k[i] == 0 and k[i - 1] == 1:
            t0 = (t[i] + t[i - 1]) / 2
            if t0 + nbits * bit > t[-1]: break
            b = [at(t0 + (j + 0.5) * bit) for j in range(nbits)]
            if None not in b: out.append((t0, t0 + nbits * bit, sum(b[1 + j] << j for j in range(8)), b[-1]))
            while i < n and t[i] < t0 + (nbits - 0.5) * bit: i += 1
        i += 1
    return out
def one(j, ev, efile):
    d = fields(ev); line = open(efile).read().split("\n")[1] if os.path.exists(efile) else ""
    e = fields(line); s = bytes.fromhex(e.get("S", ""))
    cfg = d.get("cfg", "0,8N1"); brr = int(cfg.split(",")[0]); nb = 10 if cfg.endswith("8N1") else 11
    bit = brr / 144e6 * 1e9; vr = (int(e.get("vref_mv", "0")) or 3300) / 1000.0; thr = int(e.get("thr", "78"))
    kind = int(e.get("kind", "0"), 16)
    kinds = [n for b, n in ((1, "bad"), (2, "pe"), (4, "fe"), (8, "ne"), (16, "ore"), (32, "late")) if kind & b]
    head = "EVENT %d %s %s cfg=%s idx=%s us=%s exp=%s rx=%s post=%s" % (j, d.get("wall"), "+".join(kinds), cfg, e.get("idx"), e.get("us"),
                                                                     e.get("exp"), e.get("rx"), e.get("post"))
    if len(s) < 400 or e.get("pos", "-") == "-":
        return head, "--", "no samples kept"
    pos = int(e["pos"]); s0t, s0, s1t, s1 = [], [], [], []
    for i in range(0, len(s) - 3, 4):
        for q in range(3): s0t.append((i + q) * TS); s0.append(s[i + q])
        s1t.append((i + 3) * TS); s1.append(s[i + 3])
    tev, chr_ns = pos * TS, nb * bit
    reg = lambda t, v, a, b: [x for tt, x in zip(t, v) if a <= tt <= b]
    a = tev - max(3 * chr_ns, 60000.0)
    r0, r1 = stats(reg(s0t, s0, a, tev + 2000), vr, thr), stats(reg(s1t, s1, a, tev + 2000), vr, thr)
    c0 = stats(reg(s0t, s0, tev - chr_ns - 2 * bit, tev + bit), vr, thr)
    c1 = stats(reg(s1t, s1, tev - chr_ns - 2 * bit, tev + bit), vr, thr)
    f = lambda x: "-" if x is None else "%.2f" % x
    run_us = r0["run"] * S0_TS / 1000
    head += "\n  LV region of %.0f us: S0 hi %s (min %s) lo %s (max %s) longest run %.0f us class %s glitch %d | S1 hi %s lo %s rises %d" % (
        (tev - a) / 1000, f(r0["hi_mode"]), f(r0["hi_min"]), f(r0["lo_mode"]), f(r0["lo_max"]), run_us, r0["run_cls"], r0["glitch"],
        f(r1["hi_mode"]), f(r1["lo_mode"]), r1["rises"])
    head += "\n  LV event character: S0 hi %s (min %s) lo %s (max %s) | S1 hi %s lo %s" % (
        f(c0["hi_mode"]), f(c0["hi_min"]), f(c0["lo_mode"]), f(c0["lo_max"]), f(c1["hi_mode"]), f(c1["lo_mode"]))
    spb = bit / S0_TS
    # a valid stream has at most 10 high bits in a row (stop, gap, 8 ones) and at most 10 low bits (start, 8 zeros, even parity): a low run longer than 0.95 of a character + 1 us (sample spacing) is a frame with a low stop bit
    held_hi = r0["run_cls"] == 1 and r0["run"] * S0_TS > 2 * chr_ns and r1["rises"] > 0
    held_lo = r0["run_cls"] == 0 and r0["run"] * S0_TS > 0.95 * chr_ns + 1000
    if held_hi and (r0["hi_mode"] or 0) > 2.9:
        return head, "da", "S0 held high near 3.3 V for %.0f us while S1 sent: strand open on the J87 side (pull-up still there)" % run_us
    if held_lo and r0["lo_mode"] is not None and 0.2 <= r0["lo_mode"] <= 1.1:
        return head, "f446", "S0 held low at %.2f V for %.0f us: someone pulls S0 down (the F446's PA13 through R30 220 Ohm, about 0.42 V)" % (r0["lo_mode"], run_us)
    if held_lo:
        return head, "da", "S0 held low for %.0f us (longer than any frame): pull-up and strand together (or the chip holds it low)" % run_us
    if c0["lo_mode"] is not None and c1["lo_mode"] is not None and c0["lo_mode"] > 0.4 and c1["lo_mode"] > 0.4:
        return head, "na", "both lows shifted at the event (S0 %.2f V, S1 %.2f V): GND" % (c0["lo_mode"], c1["lo_mode"])
    if c0["hi_mode"] is not None and c1["hi_mode"] is not None and c0["hi_mode"] < 2.9 and c1["hi_mode"] < 2.9 and (c0["lo_mode"] or 0) > 0.2:
        return head, "na", "both highs low (S0 %.2f V, S1 %.2f V) and S0 low raised: GND or supply" % (c0["hi_mode"], c1["hi_mode"])
    if c0["hi_mode"] is not None and 1.3 <= c0["hi_mode"] <= 2.3 and (c0["lo_mode"] is None or c0["lo_mode"] < 0.4):
        return head, "ga", "S0 high %.2f V in the event character, low %s V: the pull-up lost (the FPGA pad alone gives about 1.35 V)" % (c0["hi_mode"], f(c0["lo_mode"]))
    if held_hi:
        return head, "da", "S0 held high at %s V for %.0f us while S1 sent: strand open" % (f(r0["hi_mode"]), run_us)
    if spb >= 4 and r0["glitch"]:
        return head, "ma", "%d single-sample pulse(s) on S0 near the event (a bit = %.1f samples): narrow pulses, noise" % (r0["glitch"], spb)
    if spb < 4:
        return head, "ra?", "S0 levels normal; %.1f samples a bit: the bits cannot be read at this speed" % spb
    rx, ex = e.get("rx", ""), e.get("exp", "")
    k0 = [1 if x >= thr else 0 for x in s0]
    fr = [c for c in decode(s0t, k0, bit, nb) if c[1] <= tev + bit]
    if not fr or len(rx) < 2:
        return head, "--", "no frame decoded before the event"
    wire, got, want = fr[-1][2], int(rx[-2:], 16), int(ex[-2:], 16)
    head += "\n  WIRE last frames %s (last stop bit %s)" % (" ".join("%02x" % c[2] for c in fr[-4:]), fr[-1][3])
    if wire == got != want:
        return head, "ra", "the wire carried %02x as received (expected %02x): the chip sent another character (or got another on S1)" % (got, want)
    if wire == want != got:
        return head, "ra", "the wire carried the expected %02x, the USART got %02x: the PA9 strand / the G474 input" % (want, got)
    if wire == want == got:
        return head, "--", "the wire and the USART agree with the expected character (a flag-only event)"
    return head, "--", "wire %02x, received %02x, expected %02x" % (wire, got, want)
def watch_one(j, ev, efile):
    d = fields(ev); line = open(efile).read().split("\n")[1] if os.path.exists(efile) else ""
    e = fields(line); s = bytes.fromhex(e.get("S", "")); mode = d.get("mode")
    vr = (int(e.get("vref_mv", "0")) or 3300) / 1000.0; wthr = int(e.get("wthr", "0")); kind = int(e.get("kind", "0"), 16)
    order = e.get("order", "s0s1")
    tsp_of = {"S0": 1e9 / 3272727 * 2, "S1": 1e9 / 3272727 * (2 if order == "s0s1" else 4)}
    head = "EVENT %d %s mode=%s kind=%s cycle=%s" % (j, d.get("wall"), mode, "+".join(n for b, n in ((1, "rx"), (64, "S0"), (128, "S1"), (256, "awd")) if kind & b), e.get("idx"))
    if mode == "wet": head += " after_last_char_us=%s" % e.get("got")
    ch = {}
    if order == "s0s1s0s3":
        chan = {"S0": [x for i, x in enumerate(s) if i % 4 in (0, 2)], "S1": list(s[1::4]), "S3": list(s[3::4])}
    else:
        chan = {"S0": list(s[0::2]), "S1": list(s[1::2])}
    for name in ("S0", "S1"):
        v = chan[name]; low = [x for x in v if x < wthr]
        run, best = 0, 0
        for x in v:
            run = run + 1 if x < wthr else 0; best = max(best, run)
        ch[name] = (low, best)
        head += "\n  %s rest %.2f V, min %.2f V, below %.2f V: %d samples, longest %.1f us, level while below %s V" % (
            name, (mode_of(v) or 0) * vr / 256, min(v) * vr / 256 if v else 0, wthr * vr / 256, len(low), best * tsp_of[name] / 1000,
            "%.2f" % (mode_of(low) * vr / 256) if low else "-")
    if "S3" in chan and chan["S3"]:
        v3 = chan["S3"]; head += "\n  S3 mode %.2f V, min %.2f V, max %.2f V (0.82 MS/s)" % (mode_of(v3) * vr / 256, min(v3) * vr / 256, max(v3) * vr / 256)
    a0, a1 = len(ch["S0"][0]) > 0, len(ch["S1"][0]) > 0
    if a0 and a1: return head, "w-rail", "S0 and S1 below together: the + rail or J55-11"
    if a0 and mode == "wet" and 0.2 <= mode_of(ch["S0"][0]) * vr / 256 <= 1.1:
        return head, "w-F446", "S0 alone below, at %.2f V: someone pulls S0 down (the F446's PA13 through R30 220 Ohm gives about 0.42 V; a lost pull-up gives about 1.35 V)" % (mode_of(ch["S0"][0]) * vr / 256)
    if a0:
        lv = mode_of(ch["S0"][0]) * vr / 256
        return head, "w-R18", "S0 alone below, at %.2f V%s: the S0 pull-up R18 side (5h, R18 legs, + rail)" % (lv, " (the FPGA's weak '1' alone)" if 1.2 <= lv <= 1.5 else "")
    if a1: return head, "w-R5", "S1 alone below: the S1 pull-up R5 side (9h -> 6h, row 6 j -> top + rail)"
    if kind & 1: return head, "w-rx", "a character from nowhere with no sample below the threshold: a pulse shorter than the sampling (0.61 us a channel), or the PA9 side"
    return head, "--", "the AWD flag without a sample below the threshold in the window"
def mode_of(a):
    c = {}
    for x in a: c[x] = c.get(x, 0) + 1
    return max(c, key=c.get) if c else None
def probe_lvl(lines):
    """the late answers given back, and the events of PROBE and LVL lines: returns (late, events, scopes) where scopes maps a SCOPE number
    to its answer (the late one when it came late)"""
    late, scopes, dead, ev, lv, t0w, part = [], {}, None, [], [], None, ""
    for n_, l in enumerate(lines):
        if l.startswith("PART "): part = l.split()[1]
        m = re.match(r"(\w+) (\S+) t=([\d.]+)(?: wall=([\d.]+))?", l)
        if m and m.group(4) and t0w is None: t0w = float(m.group(4)) - float(m.group(3))
        ans = l[l.index(" U_") + 1:] if " U_" in l else ""
        if l.startswith("SCOPE "):
            k = l.split()[1]; scopes[k] = ans
            dead = (k, re.search(r"n=(\d+)", l).group(1)) if ans.startswith("U_DEAD") else None
            continue
        if l.startswith("LATE "):
            ans = l.split(" ", 2)[2]
        if ans.startswith("U_SCOPE") and dead and fields(ans).get("sent") == dead[1] and not (l.startswith("PROBE ") and fields(ans).get("sent") == "16"):
            late.append("LATE_ANSWER on the line '%s' -> SCOPE %s: %s" % (l[:40], dead[0], ans[:200])); scopes[dead[0]] = ans; dead = None
            continue
        if l.startswith("LVL ") and ans.startswith("U_LVL"):
            d = fields(ans); lv.append((float(m.group(3)), d))
            if int(d.get("s0", 9999)) < 2500 or int(d.get("s1", 9999)) < 2500:
                ev.append(["lvl", float(m.group(3)), "rest levels", d])
        if l.startswith("PROBE ") and ans.startswith("U_SCOPE") and part in ("wet", "echo"):
            d = fields(ans)
            k, cf = l.split()[1], fields(l).get("cfg")
            nxt = next((x for x in lines[n_ + 1:] if x.startswith("PROBE ")), "")
            if nxt.split()[1:2] == [k] and " ok " in nxt and fields(nxt).get("cfg") != cf: continue
            if d.get("sent") == "16" and (d.get("got") != "16" or d.get("bad") != "0" or any(d.get(x, "0") != "0" for x in ("pe", "fe", "ne", "ore"))):
                ev.append(["probe", float(m.group(3)), "16 sent, %s back, first wrong %s, pe %s fe %s ne %s" % (d.get("got"), d.get("first_bad"), d.get("pe"), d.get("fe"), d.get("ne")), None])
    out = []
    for kind, t, what, d in ev:
        near = d or min((x for x in lv if abs(x[0] - t) <= 10), key=lambda x: abs(x[0] - t), default=(0, None))[1]
        s0, s1, s3 = (int(near.get(k, 0)) for k in ("s0", "s1", "s3")) if near else (None, None, None)
        low0, low1 = near is not None and s0 < 2500, near is not None and s1 < 2500
        c = "p-rail" if low0 and low1 else "p-F446" if low0 and 200 <= s0 <= 1100 else "p-R18" if low0 and 1200 <= s0 <= 1500 else "p-S0" if low0 else "p-R5" if low1 else "p-?"
        out.append((kind, t, (t0w + t) if t0w else None, what, s0, s1, s3, c))
    return late, out, scopes
def main(p):
    lines = open(p).read().split("\n"); base = os.path.dirname(os.path.abspath(p)); cnt = {}
    for l in lines:
        if l.startswith("EV "):
            d = fields(l)
            fn = watch_one if d.get("mode") in ("wet", "watch") else one
            h, c, why = fn(int(l.split()[1]), l, os.path.join(base, d.get("file", "")))
            print(h); print("  CLASS %s %s" % (c, why)); cnt[c] = cnt.get(c, 0) + 1
        if l.startswith("EV_SWITCH"): print(l + "  (that scope's events fell on a setting change: not counted)")
    late, pl, scopes = probe_lvl(lines)
    for x in late: print(x)
    for kind, t, wall, what, s0, s1, s3, c in pl:
        print("PLEV t=%.1f wall=%s kind=%s %s s0=%s s1=%s s3=%s class=%s" % (t, "%.3f" % wall if wall else "-", kind, what.replace(" ", "_"), s0, s1, s3, c)); cnt[c] = cnt.get(c, 0) + 1
    lv = [fields(l) for l in lines if l.startswith("LEVEL ")]
    for k in ("s0_hi_mode", "s0_hi_min", "s0_hi_q001", "s0_lo_mode", "s0_lo_max", "s0_rise_ns", "s0_glitch", "s1_hi_mode", "s1_hi_min", "s1_lo_mode", "s1_lo_max", "s1_rise_ns"):
        v = [int(x[k]) for x in lv if x.get(k, "-").isdigit()]
        if v: print("LEVELS %s min=%d max=%d first=%d last=%d over %d rounds" % (k, min(v), max(v), v[0], v[-1], len(v)))
    for tag in ("WET", "WATCH"):
        wl = [fields(l) for l in lines if l.startswith(tag + " ")]
        for k in ("s0_mean_mv", "s0_min_mv", "s0_below", "s1_mean_mv", "s1_min_mv", "s1_below", "events", "idle_rx", "burst_bad"):
            v = [int(x[k]) for x in wl if x.get(k, "-").isdigit()]
            if v: print("%s_MINUTES %s min=%d max=%d first=%d last=%d over %d minutes" % (tag, k, min(v), max(v), v[0], v[-1], len(v)))
    wev = sum(1 for c in cnt if c.startswith("w-"))
    if any(not c.startswith("w-") and c not in ("--",) for c in cnt) and not wev and any(l.startswith(("WET ", "WATCH ")) for l in lines):
        print("NOTE echo events but no watch event: the pull-ups held; look at the FPGA side strands (S0: J87-2, 1j, R24 / S1: J87-8, 24j, R33, 27j..9j) or PA9 / PA8")
    # S3 from U_LVL: Thevenin source of the line (V_open = s3, R_th from the PA4 pull-up / pull-down of 40 kOhm, DS12288 table 54
    # typical), then split into an FPGA pull-up to 3.3 V (R_f) and a pull-down to 0 V (R_d, the F446): V_open = 3.3 R_d / (R_f + R_d), R_th = R_f || R_d
    for l in lines:
        if not l.startswith("LVL "): continue
        d = fields(l)
        try:
            vo, vu, vd = int(d["s3"]) / 1000.0, int(d["s3_pu"]) / 1000.0, int(d["s3_pd"]) / 1000.0
        except (KeyError, ValueError):
            print("LVL %s s0=%s s1=%s s2=%s s3=%s hold=%s" % (l.split()[1], d.get("s0"), d.get("s1"), d.get("s2"), d.get("s3"), d.get("hold"))); continue
        r_u = 40.0 * (vu - vo) / (3.3 - vu) if 3.3 - vu > 0.01 else float("nan")
        r_d = 40.0 * (vo - vd) / vd if vd > 0.01 else float("nan")
        rt = (r_u + r_d) / 2 if r_u == r_u and r_d == r_d else (r_u if r_u == r_u else r_d)
        rf = rt * 3.3 / vo if vo > 0.05 else float("inf"); rd = rt * 3.3 / (3.3 - vo) if vo < 3.25 else float("inf")
        print("LVL %s s0=%s s1=%s s2=%s s3=%s s3_pu=%s s3_pd=%s hold=%s | S3 source %.2f V, R_th %.1f k (from pull-up %.1f k, pull-down %.1f k) -> pull-up %.1f k to 3.3 V, pull-down %.1f k to 0 V%s" % (
            l.split()[1], d.get("s0"), d.get("s1"), d.get("s2"), d["s3"], d["s3_pu"], d["s3_pd"], d.get("hold"), vo, rt, r_u, r_d, rf, rd,
            " (a pull-down of 25..55 k fits the F446's PA14 SWCLK pull-down)" if 25 <= rd <= 55 else ""))
    for l in lines:
        if l.startswith("F446 "):
            d = fields(l)
            print("F446 %s ok=%s/%s dpidr=0x%s -> %s" % (d.get("mode"), d.get("ok"), d.get("reads"), d.get("dpidr", "0x-")[2:], "the F446 answered in SWD: its SWJ-DP can be switched from these wires" if d.get("mode") == "swd" and d.get("ok", "0") != "0"
                  else "no SWD answer" + (" (expected after the switch back to JTAG)" if d.get("mode") == "jtag" else ": the F446 does not take SWD from these wires, drop H-F446")))
    done = [l for l in lines if l.startswith("SCOPE_DONE")]
    print("PROBE_LVL events %d, late answers given back %d" % (len(pl), len(late)))
    print("SUMMARY classes %s; %s" % (" ".join("%s=%d" % kv for kv in sorted(cnt.items())) or "none", done[-1] if done else "no SCOPE_DONE"))
if __name__ == "__main__": main(sys.argv[1])
