#!/usr/bin/env python3
# CAN ACK 탐색 보드 시험의 재계수기: judge_can_sp.py 를 보지 않고 등록문 초안 3·6 절과 원자료 줄 꼴만으로 다섯 값의 차이·설정별 평균·되찾은 설정·프레임 수·C1·C2 를 다시 셈 (sub3, 12-25)
"""usage: recount_can_sp.py <run folder or its 03_logs> [--searches N] [--c1-searches N] [--images images_can_sp.json] [--xb N] [--tsv out.tsv]
       recount_can_sp.py <run txt>[,<run txt>...] <c1 txt> <c2 txt> [the same options]
   A folder: every 03_logs/cansp_run*.txt in the order of their numbers, cansp_c1.txt and cansp_c2.txt.

Reads only the raw lines of can_sp_board.py (SET, CFG, SP, STOP, CHIP, BAD, DONE) and the bit timing the controller
holds, as its driver read it back (CFG ... brpr=0x.. btr=0x..): quantum q = (brpr + 1) * 8/15 ticks of 40 ns
(46.875 MHz reference), TS1 = btr[3:0] + 1, TS2 = btr[6:4] + 1, SJW = btr[8:7] + 1, R = (1 + TS1) * q, bit = (1 + TS1 + TS2) * q,
f = bit - (bit rounded to an integer), -0.5 .. +0.5 tick.
Predictions (PREREG_can_sp.md, stamped 2026-12-25 17:24, section 3): LO = R - 2 + f, HI = R - 3 + 2f, SL = R - 3 + f,
JW = SJW * q, TQ = q - 3 + f (K and FM below). Every constant, limit and count of section 6 is a name at the top of this file.
Prints one line per item and a last line RECOUNT_CAN_SP PASS|NOT_PASS <items>; exit 0 either way (it recounts, the
registered judge judges). This file shares no code with reg/judge_can_sp.py, which was not read.
"""
import collections, json, math, os, re, statistics, sys

# ---- constants of the registration (PREREG_can_sp.md sections 3 and 6, stamped 17:24:00); change here only ----
K = {"LO": -2, "HI": -3, "SL": -3, "JW": 0, "TQ": -3}               # prediction offsets, ticks
FM = {"LO": 1, "HI": 2, "SL": 1, "JW": 0, "TQ": 1}                  # times f (the fraction of the bit time) in each prediction
DECODE_K = K                 # J5 decodes with the formula of section 3
NEAR, FAR = 2.5, 4.0        # J2-J4: (a) at least FRAC of the searches within NEAR ticks, (b) all within FAR,
FRAC = 0.99
MEAN_TOL = 1.0              # (c) the mean of the searches within MEAN_TOL ticks
SEARCHES = 100              # searches per setting (--searches for the rehearsals)
J5_MIN = 70                 # settings whose decode equals the controller (of 72); scaled to the number of settings
J5_OF = 72
C1_SHIFT, C1_NEAR = -4, 2.5  # C1: LO = prediction - 4 within 2 ticks, and every one outside NEAR of the prediction
REF_HZ = 46875000
TICK = 40e-9
NQ_RANGE, TS1_RANGE, TS2_RANGE, SJW_RANGE = range(4, 26), range(1, 17), range(1, 9), range(1, 5)
VALS = ("LO", "HI", "SL", "JW", "TQ")
HERE = os.path.dirname(os.path.abspath(__file__))
DEF_IMAGES = HERE + "/images_can_sp.json" if os.path.isfile(HERE + "/images_can_sp.json") else os.path.join(os.path.dirname(HERE), "reg", "images_can_sp.json")   # beside this file in the evidence folder


def quantum_ticks(brp):
    """brp in quanta (register + 1): one quantum = brp periods of 46.875 MHz = brp * 8/15 ticks."""
    return brp * 8 / 15   # = brp / REF_HZ / TICK, written exactly: a bit of 80.000 ticks must give f = 0 and a mean 1.000 off must stay 1.000 (the limit is inclusive)


def chip_bytes(quanta, xb):
    """The ten bytes the chip gets from the bit time alone (can_sp_board.py, Lines and chip_settings): quanta = bit time
    in periods of 46.875 MHz, each 16/15 clocks of 20 ns. Written again here from that docstring's formula."""
    n, k = divmod(16 * quanta, 15)
    t = round(16 * quanta / 30)
    return bytes([n >> 8, n & 255, 0, k, 0, 15, t, t - 3, t // 2 - 10, t - xb])


def parse(paths):
    sets = collections.OrderedDict()
    other = {"bad": [], "done": 0, "init": None}
    for line in (l for path in paths for l in open(path, errors="replace")):
        p = line.split()
        if not p:
            continue
        tag = p[0]
        if tag == "INIT":
            other["init"] = line.strip()
        elif tag == "DONE":
            other["done"] += int(p[1])
        elif tag == "BAD":
            other["bad"].append(line.strip())
        elif tag in ("SET", "CFG", "SP", "STOP", "CHIP", "TIME", "LOG"):
            s = sets.setdefault(p[1], {"sp": [], "cfg": None, "set": None, "stop": None, "chip": None})
            if tag == "SET":
                s["set"] = p[2]
            elif tag == "CFG":
                s["cfg"] = " ".join(p[2:])
            elif tag == "SP":
                v = [int(x) for x in p[3:11]]
                s["sp"].append({"i": int(p[2]), **dict(zip(VALS, v[:5])), "err_probe": v[5], "err_ord": v[6], "bad": v[7], "ms": float(p[11])})
            elif tag == "STOP":
                s["stop"] = dict(re.findall(r"(\w+)=(-?\d+)", line))
            elif tag == "CHIP":
                s["chip"] = (p[2], int(p[3]) if len(p) > 3 else -1)   # before 17:00 the line had no frame count
    return sets, other


def regs(cfg):
    m = re.search(r"CF_CFG ok brpr=0x([0-9A-Fa-f]+) btr=0x([0-9A-Fa-f]+)", cfg or "")
    if not m:
        return None
    brpr, btr = int(m.group(1), 16), int(m.group(2), 16)
    return {"brpr": brpr, "btr": btr, "brp": brpr + 1, "ts1": (btr & 15) + 1, "ts2": ((btr >> 4) & 7) + 1, "sjw": ((btr >> 7) & 3) + 1}


def frac(bit):
    return bit - math.floor(bit + 0.5)


def model(q, ts1, sjw, f, k):
    R = (1 + ts1) * q
    return {"LO": R + k["LO"] + FM["LO"] * f, "HI": R + k["HI"] + FM["HI"] * f, "SL": R + k["SL"] + FM["SL"] * f,
            "JW": sjw * q + k["JW"] + FM["JW"] * f, "TQ": q + k["TQ"] + FM["TQ"] * f}


def predict(r, k=K):
    q = quantum_ticks(r["brp"])
    return model(q, r["ts1"], r["sjw"], frac((1 + r["ts1"] + r["ts2"]) * q), k)


def decode(bit_ticks, m):
    """the integer (quanta per bit, TS1, TS2, SJW) nearest to the five values m by the formula of section 3, the bit time known (least squares)"""
    best = None
    f = frac(bit_ticks)
    for nq in NQ_RANGE:
        q = bit_ticks / nq
        for ts1 in TS1_RANGE:
            ts2 = nq - 1 - ts1
            if ts2 not in TS2_RANGE:
                continue
            for sjw in SJW_RANGE:
                p = model(q, ts1, sjw, f, DECODE_K)
                e = sum((m[v] - p[v]) ** 2 for v in VALS)
                if best is None or e < best[0]:
                    best = (e, nq, ts1, ts2, sjw)
    assert best is not None
    return best[1:]


def allowed_out(n):
    return n - math.ceil(FRAC * n - 1e-9)


def main(a):
    if not a:
        sys.exit(__doc__)
    nsearch = int(a[a.index("--searches") + 1]) if "--searches" in a else SEARCHES
    n1search = int(a[a.index("--c1-searches") + 1]) if "--c1-searches" in a else nsearch
    images = a[a.index("--images") + 1] if "--images" in a else DEF_IMAGES
    tsv = a[a.index("--tsv") + 1] if "--tsv" in a else None
    xb = int(a[a.index("--xb") + 1]) if "--xb" in a else json.load(open(images))["xb"]   # --xb: runs before the 40 ns shift (xb 4)
    if os.path.isdir(a[0]):
        lg = a[0] + "/03_logs" if os.path.isdir(a[0] + "/03_logs") else a[0]
        rf = sorted((f for f in os.listdir(lg) if re.fullmatch(r"cansp_run\d+\.txt", f)), key=lambda f: int(re.search(r"\d+", f).group(0)))
        runs, c1f, c2f = [os.path.join(lg, f) for f in rf], os.path.join(lg, "cansp_c1.txt"), os.path.join(lg, "cansp_c2.txt")
    elif len(a) >= 3:
        runs, c1f, c2f = a[0].split(","), a[1], a[2]
    else:
        sys.exit(__doc__)
    run, ro = parse(runs); c1, c1o = parse([c1f]); c2, c2o = parse([c2f])
    items = {}
    out = []

    # ---- J1: every search ended, no error flag after ordinary acknowledges, no bad frame, the chip's ten bytes, the
    # registers as planned, no error passive or bus off, no late flag, frames put in = frames the chip counted ----
    prob = []
    for x, s in run.items():
        brp, ts1, ts2, sjw = map(int, x.split(":"))
        r = regs(s["cfg"])
        if r is None:
            prob.append(f"{x}: no CF_CFG ok"); continue
        if (r["brpr"], r["btr"]) != (brp - 1, ((sjw - 1) << 7) | ((ts2 - 1) << 4) | (ts1 - 1)):
            prob.append(f"{x}: read back brpr 0x{r['brpr']:02X} btr 0x{r['btr']:03X}, planned other")
        if s["set"] != chip_bytes((1 + ts1 + ts2) * brp, xb).hex():
            prob.append(f"{x}: chip bytes {s['set']} != {chip_bytes((1 + ts1 + ts2) * brp, xb).hex()}")
        if len(s["sp"]) != nsearch or [p["i"] for p in s["sp"]] != list(range(nsearch)):
            prob.append(f"{x}: {len(s['sp'])} searches of {nsearch}")
        e_ord = sum(p["err_ord"] for p in s["sp"]); bad = sum(p["bad"] for p in s["sp"])
        if e_ord or bad:
            prob.append(f"{x}: error flags after ordinary acknowledges {e_ord}, bad frames {bad}")
        st = s["stop"] or {}
        if not st:
            prob.append(f"{x}: no STOP")
        elif int(st.get("passive", 1)) or int(st.get("busoff", 1)):
            prob.append(f"{x}: passive {st.get('passive')} busoff {st.get('busoff')}")
        if not s["chip"]:
            prob.append(f"{x}: no CHIP")
        else:
            status = bytes.fromhex(s["chip"][0])
            if len(status) > 3 and status[3] & 0x88:   # STATUS byte 3 bits 3 and 7: the late flags of harts 0 and 1
                prob.append(f"{x}: late flag in status byte 3 0x{status[3]:02X}")
            if st and int(st.get("queued", -1)) != s["chip"][1]:
                prob.append(f"{x}: frames put in {st.get('queued')} != counted by the chip {s['chip'][1]}")
    if ro["bad"]:
        prob += ro["bad"]
    if ro["done"] != len(run):
        prob.append(f"DONE {ro['done']} for {len(run)} settings")
    items["J1"] = not prob
    out.append(f"J1 {'ok' if not prob else 'FAIL'} settings {len(run)} searches {sum(len(s['sp']) for s in run.values())}" + "".join(f"\n  {p}" for p in prob[:20]))

    # ---- J2-J4: differences from the prediction ----
    diffs = {v: [] for v in VALS}
    per = {v: collections.defaultdict(list) for v in VALS}
    rows = []
    for x, s in run.items():
        r = regs(s["cfg"])
        if r is None:
            continue
        pr = predict(r)
        for p in s["sp"]:
            for v in VALS:
                d = p[v] - pr[v]; diffs[v].append(d); per[v][x].append(d)
        if s["sp"]:
            mean = {v: statistics.mean(p[v] for p in s["sp"]) for v in VALS}
            nq = 1 + r["ts1"] + r["ts2"]
            dec = decode(nq * quantum_ticks(r["brp"]), mean)
            rows.append((x, r, pr, mean, {v: min(p[v] for p in s["sp"]) for v in VALS}, {v: max(p[v] for p in s["sp"]) for v in VALS},
                         dec, dec == (nq, r["ts1"], r["ts2"], r["sjw"]),
                         sum(decode(nq * quantum_ticks(r["brp"]), p) == (nq, r["ts1"], r["ts2"], r["sjw"]) for p in s["sp"]), len(s["sp"])))
    for j, vs in (("J2", ("LO", "HI", "SL")), ("J3", ("JW",)), ("J4", ("TQ",))):
        ok = bool(rows)
        parts = []
        for v in vs:
            bad_sets = []
            for x, ds in per[v].items():
                near_out = sum(1 for d in ds if abs(d) > NEAR); far_out = sum(1 for d in ds if abs(d) > FAR); mn = statistics.mean(ds)
                if near_out > allowed_out(len(ds)) or far_out or abs(mn) > MEAN_TOL:
                    bad_sets.append(f"{x} ({near_out} over {NEAR:g}, {far_out} over {FAR:g}, mean {mn:+.2f})")
            ok &= not bad_sets
            ds = diffs[v]
            hist = collections.Counter(round(d) for d in ds)
            means = [statistics.mean(x) for x in per[v].values()]
            parts.append(f"{v} largest {max((abs(d) for d in ds), default=0):.2f} ticks, over {NEAR:g}: {sum(abs(d) > NEAR for d in ds)}, over {FAR:g}: {sum(abs(d) > FAR for d in ds)}, "
                         f"largest setting mean {max((abs(x) for x in means), default=0):.2f}, "
                         f"mean {statistics.mean(ds) if ds else 0:+.2f}, rounded {dict(sorted(hist.items()))}" + (f"; settings outside: {', '.join(bad_sets)}" if bad_sets else ""))
        items[j] = ok
        out.append(f"{j} {'ok' if ok else 'FAIL'} " + " | ".join(parts))

    # ---- J5: the decode of the means ----
    need = math.ceil(J5_MIN * len(rows) / J5_OF) if rows else 1
    hit = sum(1 for r in rows if r[7])
    items["J5"] = bool(rows) and hit >= need
    out.append(f"J5 {'ok' if items['J5'] else 'FAIL'} settings decoded from the means: {hit} of {len(rows)} (needed {need}); from a single search (not judged): "
               f"{sum(r[8] for r in rows)} of {sum(r[9] for r in rows)}" + "".join(f"\n  {r[0]}: decoded {r[6]}, controller {(1 + r[1]['ts1'] + r[1]['ts2'], r[1]['ts1'], r[1]['ts2'], r[1]['sjw'])}" for r in rows if not r[7]))

    # ---- frames: host's queued against the chip's count, every setting of the three files ----
    fr = []
    for name, ss in (("run", run), ("C1", c1), ("C2", c2)):
        for x, s in ss.items():
            st = s["stop"] or {}; ch = s["chip"]
            fr.append((name, x, int(st.get("queued", -1)), ch[1] if ch else -1, int(st.get("left", -1))))
    eq = sum(1 for f in fr if f[2] == f[3] and f[2] >= 0)
    out.append(f"FRAMES host queued = chip counted in {eq} of {len(fr)} settings (run, C1, C2); frames {sum(f[2] for f in fr if f[2] > 0)}; "
               f"left in the host FIFO at stop (host's own count, not judged) {sum(f[4] for f in fr if f[4] > 0)}" + "".join(f"\n  {f[0]} {f[1]}: queued {f[2]} chip {f[3]}" for f in fr if f[2] != f[3]))

    # ---- C1: the acknowledge goes out 4 ticks later than the chip takes it to ----
    c1p = []
    n1 = 0
    for x, s in c1.items():
        r = regs(s["cfg"])
        if r is None:
            c1p.append(f"{x}: no CF_CFG ok"); continue
        pr = predict(r)
        for p in s["sp"]:
            n1 += 1; d = p["LO"] - pr["LO"]
            if abs(d - C1_SHIFT) > C1_NEAR:
                c1p.append(f"{x} {p['i']}: LO {d:+.2f} from the prediction, not {C1_SHIFT} within {C1_NEAR:g}")
            if abs(d) <= NEAR:
                c1p.append(f"{x} {p['i']}: LO {d:+.2f} inside the limit of J2")
    c1n = sum(len(s["sp"]) for s in c1.values())
    if c1n != n1search * max(1, len(c1)) or c1o["bad"]:
        c1p.append(f"{c1n} searches of {n1search} per setting; {len(c1o['bad'])} BAD lines")
    items["C1"] = bool(c1) and not c1p
    lo1 = [p["LO"] - predict(regs(s["cfg"]))["LO"] for s in c1.values() if regs(s["cfg"]) for p in s["sp"]]
    out.append(f"C1 {'ok' if items['C1'] else 'FAIL'} {n1} searches, LO minus prediction mean {statistics.mean(lo1) if lo1 else 0:+.2f}, range {min(lo1, default=0):+.2f} .. {max(lo1, default=0):+.2f}"
               + "".join(f"\n  {p}" for p in c1p[:10]))

    # ---- C2: no search: no error of any kind, frames equal ----
    c2p = []
    for x, s in c2.items():
        st = s["stop"] or {}
        if not st:
            c2p.append(f"{x}: no STOP"); continue
        errs = {k: int(st.get(k, -1)) for k in ("acker", "other_err", "isr_error", "tec_max", "rec_max", "passive", "busoff")}
        if any(errs.values()):
            c2p.append(f"{x}: {errs}")
        if not s["chip"] or int(st.get("queued", -1)) != s["chip"][1]:
            c2p.append(f"{x}: queued {st.get('queued')} chip {s['chip'][1] if s['chip'] else None}")
        if s["sp"]:
            c2p.append(f"{x}: {len(s['sp'])} SP lines in the control without search")
    if c2o["bad"]:
        c2p += c2o["bad"]
    items["C2"] = bool(c2) and not c2p
    out.append(f"C2 {'ok' if items['C2'] else 'FAIL'} settings {len(c2)}, frames {sum(int((s['stop'] or {}).get('queued', 0)) for s in c2.values())}" + "".join(f"\n  {p}" for p in c2p[:10]))

    if tsv:
        with open(tsv, "w") as f:
            f.write("\t".join(["set", "brpr", "btr", "quanta", "ts1", "ts2", "sjw"] + [f"pred_{v}" for v in VALS] + [f"mean_{v}" for v in VALS]
                              + [f"min_{v}" for v in VALS] + [f"max_{v}" for v in VALS] + ["decoded", "decoded_equal", "single_equal", "searches"]) + "\n")
            for x, r, pr, mean, mn, mx, dec, ok, single, n in rows:
                f.write("\t".join([x, f"0x{r['brpr']:02X}", f"0x{r['btr']:03X}", str(1 + r["ts1"] + r["ts2"]), str(r["ts1"]), str(r["ts2"]), str(r["sjw"])]
                                  + [f"{pr[v]:.2f}" for v in VALS] + [f"{mean[v]:.2f}" for v in VALS] + [str(mn[v]) for v in VALS] + [str(mx[v]) for v in VALS]
                                  + [":".join(map(str, dec)), "1" if ok else "0", str(single), str(n)]) + "\n")
        out.append(f"TSV {tsv}: {len(rows)} rows")
    out.insert(0, f"FILES run {', '.join(os.path.basename(r) for r in runs)}; C1 {os.path.basename(c1f)}; C2 {os.path.basename(c2f)}; searches {nsearch}, C1 {n1search}")
    print("\n".join(out))
    keys = ("J1", "J2", "J3", "J4", "J5", "C1", "C2")
    print(f"RECOUNT_CAN_SP {'PASS' if all(items[k] for k in keys) else 'NOT_PASS'} " + " ".join(f"{k}={'ok' if items[k] else 'FAIL'}" for k in keys))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
