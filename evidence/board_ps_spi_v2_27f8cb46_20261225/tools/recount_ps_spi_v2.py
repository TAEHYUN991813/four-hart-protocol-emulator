# PS SPI v2 보드 시험의 원문(main.raw, run_sweep*/raw, spread*.raw, c3/wire.raw, clk, current, ILA csv)만 읽어 판정기 없이 숫자를 다시 세는 독립 재계산
"""Independent recount of the PS SPI v2 board run (K3b self search against the PS SPI0 + spips host).

Reads only the raw files of the run folder; imports nothing of the judges (judge_auto2.py,
sweep_judge_k3b.py, make_prediction.py, wiring_judge_r3.py). Rules taken from the registration
(PREREG_ps_spi_v2.md and the first registration it refers to):
  - a read is right when it is 00 a5 5a c3 3c (the wiring check pattern);
  - stage 1: an offset passes when all 48 rounds of its file are right; the window of a rate is the
    run of passing offsets that contains 0 (lo = lowest, hi = highest);
  - stage 2: the chip's RESULT line holds 10 bytes: 0, the 32-round coarse map (4 bytes, round k = bit k,
    least significant first), the 16-round fine map (2 bytes), lo, hi, offset (signed bytes).
usage: recount_ps_spi_v2.py <run folder> [<G474 prediction json for C2>]
The stage-1 files are read from run_sweep6/raw/ and run_sweep7/raw/ of the run folder, or, in the evidence
folder, from the archives run_sweep6.tar.xz and run_sweep7.tar.xz (read with tarfile, not extracted).
"""
import csv, glob, json, os, re, sys, tarfile

RUN = sys.argv[1]
G474 = sys.argv[2] if len(sys.argv) > 2 else None
L = os.path.join(RUN, "03_logs")
RIGHT = "00 a5 5a c3 3c"
s8 = lambda v: v - 256 if v > 127 else v


def rounds_text(text, br):
    """{k: read} of the 'AUTO2 BR<br> k=NN R: ..' lines of a raw text"""
    rx = re.compile(r"^AUTO2 BR%d k=(\d+) R: ((?:[0-9a-f]{2} ?){5})" % br, re.M)
    return {int(k): r.strip() for k, r in rx.findall(text)}


def rounds(path, br):
    return rounds_text(open(path, errors="replace").read(), br)


def sweep_files(br):
    """(offset, text) of every stage-1 raw file of one rate, from the folder or from its archive"""
    pat = re.compile(r"(?:^|/)raw/br%d_off_(-?\d+)\.raw\.txt$" % br)
    files = glob.glob(os.path.join(RUN, "run_sweep%d" % br, "raw", "br%d_off_*.raw.txt" % br))
    if files:
        for f in files:
            yield int(pat.search(f).group(1)), open(f, errors="replace").read()
        return
    with tarfile.open(os.path.join(RUN, "run_sweep%d.tar.xz" % br)) as t:
        for mem in t.getmembers():
            mo = pat.search(mem.name)
            if mo and mem.isfile():
                yield int(mo.group(1)), t.extractfile(mem).read().decode(errors="replace")


def decode(hexs):
    b = [int(x, 16) for x in hexs.split()]
    coarse = b[1] | b[2] << 8 | b[3] << 16 | b[4] << 24
    fine = b[5] | b[6] << 8
    cm = "".join("1" if coarse >> k & 1 else "0" for k in range(32))
    fm = "".join("1" if fine >> k & 1 else "0" for k in range(16))
    ks = [k for k in range(32) if coarse >> k & 1]
    return dict(lo=s8(b[7]), hi=s8(b[8]), off=s8(b[9]), cmap=cm, fmap=fm, k=(min(ks), max(ks)) if ks else None, b0=b[0])


out = []
# ---- stage 1: host sweep at fixed offsets
win = {}
for br in (6, 7):
    res = {}
    for o, text in sweep_files(br):
        r = rounds_text(text, br)
        res[o] = sum(1 for k in range(48) if r.get(k) == RIGHT) if sorted(r) == list(range(48)) else None
    lo = hi = 0
    for o in sorted((o for o in res if o < 0), reverse=True):
        if res[o] == 48: lo = o
        else: break
    for o in sorted(o for o in res if o > 0):
        if res[o] == 48: hi = o
        else: break
    gaps = [o for o in res if res[o] == 48 and (o < lo or o > hi)]
    nofull = sum(1 for o in res if res[o] is None)
    win[br] = (lo, hi)
    out.append("STAGE1 BR%d offsets %d (%+d..%+d), window lo %+d hi %+d, passing outside the window %d, files without 48 rounds %d"
               % (br, len(res), min(res), max(res), lo, hi, len(gaps), nofull))

# ---- stage 2: the chip's own search, main.raw.txt
main = open(os.path.join(L, "main.raw.txt"), errors="replace").read().split("\n")
seq, flip, rep = [], False, []
for l in main:
    if l.startswith("FLIP round"):
        flip = int(l.split()[2])
    m = re.match(r"AUTO2 BR(\d) RESULT: ((?:[0-9a-f]{2} ?){10})", l)
    if m:
        d = decode(m.group(2)); d["br"] = int(m.group(1)); d["flip"] = flip; flip = False
        seq.append(d)
    m = re.match(r"AUTO2 BR(\d) REPEAT n=(\d+) diff=(\d+) first: ((?:[0-9a-f]{2} ?){10})", l)
    if m:
        rep.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4).strip()))
agree = True
for d in seq:
    tag = "BR%d" % d["br"] + (" FLIP %d" % d["flip"] if d["flip"] else "")
    out.append("STAGE2 %-12s lo %+d hi %+d offset %+d coarse k %d..%d map %s %s" % (tag, d["lo"], d["hi"], d["off"], d["k"][0], d["k"][1], d["cmap"], d["fmap"]))
    if d["flip"]:
        k = d["flip"]
        bit = d["cmap"][k] if k < 32 else d["fmap"][k - 32]
        out.append("STAGE2 FLIP round %d reads %s in the chip's map (the host answered wrong on purpose there)" % (k, bit))
        if bit != "0": agree = False
    else:
        lo, hi = win[d["br"]]
        ok = abs(d["lo"] - lo) <= 1 and abs(d["hi"] - hi) <= 1
        agree &= ok
        out.append("STAGE2 %-12s against the host's window %+d/%+d (+-1 clock): %s" % (tag, lo, hi, "same" if ok else "DIFFERENT"))
for br, n, diff, first in rep:
    out.append("STAGE2 BR%d repeat reads %d, different %d" % (br, n, diff))
    agree &= n >= 1000 and diff == 0
pp = os.path.join(RUN, "prediction_ps.json")
if os.path.isfile(pp):                      # offset and coarse run: against the stage-1 file as written (not recomputed here)
    P = json.load(open(pp))
    for d in seq:
        if d["flip"]: continue
        p = P[str(d["br"])]
        ok = abs(d["off"] - p["offset"]) <= p["tol_clk"] and abs(d["k"][0] - p["coarse_lo_k"]) <= p["tol_k"] and abs(d["k"][1] - p["coarse_hi_k"]) <= p["tol_k"]
        agree &= ok
        out.append("STAGE2 BR%d offset %+d coarse %d..%d against prediction_ps.json (offset %+d, coarse %d..%d): %s"
                   % (d["br"], d["off"], d["k"][0], d["k"][1], p["offset"], p["coarse_lo_k"], p["coarse_hi_k"], "same" if ok else "DIFFERENT"))
out.append("RECOUNT stage 2 against stage 1: %s" % ("AGREES" if agree else "DIFFERS"))

# ---- controls
if G474:
    G = json.load(open(G474)); bad = 0
    for d in seq:
        if d["flip"]: continue
        p = G[str(d["br"])]
        bad += not (abs(d["lo"] - p["lo"]) <= p["tol_clk"] and abs(d["hi"] - p["hi"]) <= p["tol_clk"] and abs(d["off"] - p["offset"]) <= p["tol_clk"])
    out.append("C2 against the G474 prediction (%s): %d of %d results outside -> %s" % (os.path.basename(G474), bad, sum(1 for d in seq if not d["flip"]), "DIFFERS" if bad else "AGREES"))
for name in ("wire", "c3"):
    r = rounds(os.path.join(L, name + ".raw.txt"), 6)
    if not r:
        r = rounds(os.path.join(L, name + ".raw.txt"), 7)
    right = sum(1 for k in range(48) if r.get(k) == RIGHT)
    first = next((k for k in range(48) if r.get(k) != RIGHT), None)
    out.append("%s rounds %d, right %d/48%s" % ("WIRING" if name == "wire" else "C3", len(r), right, "" if first is None else ", first bad round %d read %s" % (first, r.get(first))))

# ---- information: spread
for br in (6, 7):
    v = [decode(m) for m in re.findall(r"^AUTO2 BR%d RESULT: ((?:[0-9a-f]{2} ?){10})" % br, open(os.path.join(L, "spread%d.raw.txt" % br), errors="replace").read(), re.M)]
    for key in ("lo", "hi", "off"):
        c = {}
        for d in v: c[d[key]] = c.get(d[key], 0) + 1
        out.append("SPREAD BR%d n=%d %s %s" % (br, len(v), key, " ".join("%+d x%d" % (x, c[x]) for x in sorted(c))))

# ---- information: clock tree, current, SCK
a = open(os.path.join(L, "clk_start.txt"), errors="replace").read().split("\n")
b = open(os.path.join(L, "clk_after_run.txt"), errors="replace").read().split("\n")
def clocks(t):                               # clk_summary rows: name, enable count, prepare count, protect count, rate, ...
    return {w[0]: w[4] for w in (x.split() for x in t) if len(w) >= 5 and w[1].isdigit() and w[4].isdigit()}
ca, cb = clocks(a), clocks(b)
out.append("CLK start vs after run: file %s; clock rows %d %d, rates %s" % ("byte for byte the same" if a == b else "DIFFERENT", len(ca), len(cb), "same" if ca == cb else "DIFFERENT"))
cur = [l.split("\t") for l in open(os.path.join(L, "current.tsv"), errors="replace").read().split("\n") if l.strip()]
out.append("CURRENT 3.3 V mA: %s (%d samples %s to %s)" % (sorted({int(c[3]) for c in cur}), len(cur), cur[0][1], cur[-1][1]))
rows = list(csv.reader(open(os.path.join(RUN, "04_capture_data", "sck_edges.csv"))))
hdr = rows[0]
ic = next(n for n, h in enumerate(hdr) if h.startswith("ila_oe_or_ps"))   # the PS side of the EMIO glue: bit 3 = CS, bit 2 = SCK
v = [int(r[ic], 16) for r in rows[2:] if len(r) > ic]
cs = lambda t: v[t] >> 3 & 1
sck = lambda t: v[t] >> 2 & 1
i = next(t for t in range(len(v)) if not cs(t))
j = next((t for t in range(i, len(v)) if cs(t)), len(v))
falls = [t for t in range(i + 1, j) if sck(t - 1) and not sck(t)]
iv = [y - x for x, y in zip(falls, falls[1:])]
out.append("SCK falls %d in the first CS-low window of the ILA capture; intervals (samples = clocks) min %d max %d" % (len(falls), min(iv), max(iv)))
print("\n".join(out))
