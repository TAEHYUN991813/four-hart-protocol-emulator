#!/usr/bin/env python3
# spic_diag_pc.py 가 남긴 Y_DIAG 기록을 읽어 틀린 전송마다 모양(가 모두 0/1, 나 첫 바이트만, 다 비트 밀림, 라 다른 전송, 마 그 밖)을 말하고 S0 전압 분포를 요약하는 도구(판정 없음)
"""usage: python3 -B classify_spic.py <out file of spic_diag_pc.py> [--vref <V>]   (default: vref_mv of Y_DIAG, else 3.3)
Prints one line per logged transfer (CLASS ...), one line per sample window (ANALOG ...) and the voltage summary (VOLT ...).
Expected bytes of transfer t: byte 0 = k = t & 0xFF, bytes 1..n-1 = xorshift32 low bytes of (seed + k), as g474_spic_unit.c checks
them. t is the G474's transfer number: it equals the board's k only when the G474 got every transfer from the board's first one
(checked with the Y_SERVE line: last_k == (xfers - 1) & 0xFF and partial == 0; printed as NUMBERING ok or NUMBERING suspect).
Classes, tried in this order:
  (ga)   all n bytes 0x00 or all 0xFF
  (na)   only byte 0 wrong: bytes 1..n-1 are those of k (the firmware then counts n-1 wrong bytes, because it seeds from byte 0)
  (da)   bit shift: the received bit stream is the expected one moved by s bits (1 <= |s| <= 7; the |s| bits at the edge not compared);
         s > 0: received later (one extra clock edge before the data at the receiver), s < 0: earlier (a missing edge)
  (ra)   another transfer's data: bytes 1..n-1 are those of some k' != k (byte 0 any)
  (ma)   anything else; flips counted against the expected bytes: 1->0 (a '1' read as '0', what a weak pull-up gives) and 0->1
The bits are always compared against the expected bytes of k = t & 0xFF too (flips_10, flips_01, wrong bytes)."""
import sys


def xs(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def expected(k, n, seed):
    x = (seed + k) & 0xFFFFFFFF or 1
    out = [k & 0xFF]
    for _ in range(n - 1):
        x = xs(x)
        out.append(x & 0xFF)
    return out


def bits(bs):
    return [(b >> (7 - i)) & 1 for b in bs for i in range(8)]


def flips(rx, ex):
    f10 = f01 = 0
    for a, b in zip(bits(rx), bits(ex)):
        if b == 1 and a == 0:
            f10 += 1
        elif b == 0 and a == 1:
            f01 += 1
    return f10, f01


def classify(rx, t, n, seed):
    """(class, detail) for the received bytes rx of transfer number t."""
    ex = expected(t & 0xFF, n, seed)
    if all(b == 0 for b in rx) or all(b == 0xFF for b in rx):
        return "ga", "all 0x%02X" % rx[0]
    if rx[1:] == ex[1:] and rx[0] != ex[0]:
        return "na", "byte0 0x%02X expected 0x%02X (bits 0x%02X differ)" % (rx[0], ex[0], rx[0] ^ ex[0])
    rb, eb = bits(rx), bits(ex)
    for s in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7):
        if s > 0 and rb[s:] == eb[:len(eb) - s]:
            return "da", "shift +%d (received %d bit later)" % (s, s)
        if s < 0 and rb[:len(rb) + s] == eb[-s:]:
            return "da", "shift %d (received %d bit earlier)" % (s, -s)
    for k2 in range(256):
        if k2 != (t & 0xFF) and rx[1:] == expected(k2, n, seed)[1:]:
            return "ra", "data of k'=%d (k-k'=%d)" % (k2, ((t & 0xFF) - k2) % 256)
    return "ma", "other"


def parse(path):
    diag = serve = None
    for line in open(path, errors="replace"):
        p = line.split(" ", 2)
        if len(p) == 3 and p[0] == "ANS":
            if p[2].startswith("Y_DIAG "):
                diag = p[2].strip()
            elif p[2].startswith("Y_SERVE ms="):
                serve = p[2].strip()
    return diag, serve


def fields(line):
    kv, recs, wins = {}, [], []
    for tok in line.split()[1:]:
        k, _, v = tok.partition("=")
        if k == "R":
            a = v.split(",")
            recs.append({"xfer": int(a[0]), "ms": int(a[1]), "cnd": int(a[2]), "max": None if a[3] == "-" else int(a[3]),
                         "mid": None if a[4] == "-" else int(a[4]), "slot": None if a[5] == "-" else int(a[5]),
                         "bytes": list(bytes.fromhex(a[6]))})
        elif k == "W":
            a = v.split(",")
            wins.append({"slot": int(a[0]), "xfer": int(a[1]), "pre": int(a[2]), "len": int(a[3]), "s": list(bytes.fromhex(a[4]))})
        else:
            kv[k] = v
    return kv, recs, wins


def score(s, o, spb, ref, lo, hi):
    """Samples that agree with the bit stream ref, and samples used, for bit 0 starting at sample o and spb samples a bit.
    Samples in the first 20 % and last 15 % of a bit are not used (edges); samples between lo and hi count as disagreement."""
    ag = tot = 0
    for i, v in enumerate(s):
        u = (i - o) / spb
        b = int(u // 1)
        if b < 0 or b >= len(ref):
            continue
        fr = u - b
        if fr < 0.2 or fr > 0.85:
            continue
        tot += 1
        ag += (1 if v > hi else 0 if v < lo else -1) == ref[b]
    return ag, tot


def decode(s, pre, n, ref, lo, hi):
    """Best agreement of the thresholded samples with the bit stream ref: (agree, total, offset, samples a bit).
    The bit time is taken from the window (pre + span + 8 samples, span = first byte to last byte = 8 (n-1) bits, no pause)
    and tried 2 % around; the start of bit 0 one byte time before the first byte's arrival, tried +-2 bits."""
    span = len(s) - pre - 8
    if span <= 0:
        return 0, 0, 0, 0
    spb0 = span / (8.0 * (n - 1))
    best = (0, 1, 0, spb0)
    for m in range(-4, 5):
        spb = spb0 * (1 + m * 0.005)
        for oi in range(-20, 21):
            o = pre - 8 * spb + oi * spb / 10.0
            ag, tot = score(s, o, spb, ref, lo, hi)
            if tot and ag * best[1] > best[0] * tot:
                best = (ag, tot, o, spb)
    return best


def main():
    a = sys.argv[1:]
    vref = float(a[a.index("--vref") + 1]) if "--vref" in a else None
    path = a[0]
    diag, serve = parse(path)
    if not diag:
        print("NO_DIAG no Y_DIAG line in %s" % path)
        return 1
    kv, recs, wins = fields(diag)
    n, seed = int(kv["n"]), int(kv["seed"], 16)
    lo, hi = int(kv["mid_lo"]), int(kv["mid_hi"])
    vm = int(kv.get("vref_mv", "0"))
    if vref is None:
        vref = vm / 1000.0 if 1800 <= vm <= 3600 else 3.3
    print("VREF %.3f V (%s; vrefint=%s, mid band codes %d..%d)" % (vref, "measured by the G474" if 1800 <= vm <= 3600 and "--vref" not in a else "given or assumed", kv.get("vrefint", "-"), lo, hi))
    v = lambda c: c * vref / 256.0
    print("DIAG mode=%s n=%d seed=%08x xfers=%s bad_xfers=%s bad_bytes=%s recs=%s lost=%s adc=%s adc_n=%s adc_skip=%s adc_ovr=%s proc_max_us=%s"
          % (kv["mode"], n, seed, kv["xfers"], kv["bad_xfers"], kv["bad_bytes"], kv["recs"], kv["lost"], kv["adc"], kv["adc_n"],
             kv["adc_skip"], kv["adc_ovr"], kv["proc_max_us"]))
    if serve:
        sv = dict(t.partition("=")[::2] for t in serve.split()[1:])
        ok = int(sv.get("partial", "1")) == 0 and int(sv.get("last_k", "-1")) == (int(sv.get("xfers", "0")) - 1) & 0xFF
        print("NUMBERING %s (Y_SERVE xfers=%s partial=%s last_k=%s rx_bad=%s first_bad=%s; bad_bytes of Y_DIAG %s)"
              % ("ok" if ok else "suspect", sv.get("xfers"), sv.get("partial"), sv.get("last_k"), sv.get("rx_bad"), sv.get("first_bad"),
                 "equal" if sv.get("rx_bad") == kv["bad_bytes"] else "differs: wrong bytes in broken transfers"))
    count = {}
    for r in recs:
        c, d = classify(r["bytes"], r["xfer"], n, seed)
        count[c] = count.get(c, 0) + 1
        ex = expected(r["xfer"] & 0xFF, n, seed)
        f10, f01 = flips(r["bytes"], ex)
        wrong = [j for j in range(n) if r["bytes"][j] != ex[j]]
        an = "max=%.2fV mid=%d" % (v(r["max"]), r["mid"]) if r["max"] is not None else "max=- mid=-"
        print("CLASS xfer=%d ms=%d cndtr=%d class=%s %s | flips_10=%d flips_01=%d wrong_bytes=%s | %s slot=%s | rx=%s"
              % (r["xfer"], r["ms"], r["cnd"], c, d, f10, f01, ",".join(map(str, wrong)), an,
                 "-" if r["slot"] is None else r["slot"], bytes(r["bytes"]).hex()))
    print("CLASS_COUNT " + " ".join("%s=%d" % (c, count.get(c, 0)) for c in ("ga", "na", "da", "ra", "ma")))
    byx = {r["xfer"]: r for r in recs}
    for w in wins:
        s = w["s"]
        ex = bits(expected(w["xfer"] & 0xFF, n, seed))
        ag, tot, o, spb = decode(s, w["pre"], n, ex, lo, hi)
        mid = sum(1 for c in s if lo <= c <= hi)
        line = "ANALOG slot=%d xfer=%d samples=%d pre=%d min=%.2fV max=%.2fV mid=%d bit=%.2f_samples wire_vs_expected=%d/%d" % (
            w["slot"], w["xfer"], len(s), w["pre"], v(min(s)), v(max(s)), mid, spb, ag, tot)
        r = byx.get(w["xfer"])
        if r is not None:
            rb = bits(r["bytes"])
            ags, tots = score(s, o, spb, rb, lo, hi)
            agr, totr, _, _ = decode(s, w["pre"], n, rb, lo, hi)
            line += " wire_vs_received=%d/%d (same alignment %d/%d)" % (agr, totr, ags, tots)
            if tot and totr and tots:
                pe, ps, pr = ag / float(tot), ags / float(tots), agr / float(totr)
                line += " -> %s" % ("the wire carried the expected bits (the receiver read them wrong)" if pe >= 0.95 and pe > ps
                                    else "the wire carried the received bits (the data was wrong on S0)" if pr >= 0.95 and pr > pe
                                    else "neither fits (level or timing on S0 out of the model)")
        else:
            line += " (reference: a good transfer)"
        print(line)
    hs = [int(x) for x in kv["hs"].split(",")]
    hm = [int(x) for x in kv["hmax"].split(",")]
    hd = [int(x) for x in kv["hmid"].split(",")]
    tot_s = sum(hs) or 1
    print("VOLT samples=%d by 16 codes (%.3f V each): %s" % (sum(hs), 16 * vref / 256, " ".join(
        "%.2f-%.2fV:%d" % (v(16 * i), v(16 * i + 16), c) for i, c in enumerate(hs) if c)))
    mid_s = sum(c for i, c in enumerate(hs) if lo <= 16 * i + 8 <= hi)
    print("VOLT share of samples in the codes %d..%d (bins whose centre is inside): %.4f" % (lo, hi, mid_s / float(tot_s)))
    print("VOLT transfer maximum: %s" % " ".join("%.2f-%.2fV:%d" % (v(16 * i), v(16 * i + 16), c) for i, c in enumerate(hm) if c))
    print("VOLT mid samples a transfer (0,1,2,3-4,5-8,9-16,17-32,33-64,65+): %s" % ",".join(map(str, hd)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
