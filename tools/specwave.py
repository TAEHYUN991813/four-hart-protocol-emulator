# 사양표에서 정상과 위반을 섞은 I2C, UART, SPI 핀 파형을 seed 로 재현 가능하게 무작위 생성하는 생성기(세 판정기 교차 검증 입력)
# SPDX-License-Identifier: Apache-2.0
"""Random waveforms for the cross-check of the three judges (docs/spec_tables.md).

waves(table, meta, n, seed, witness) returns n waveforms, each a dict:
  pins     the protocol pins, in the order of the table's judges
  edges    [(t ns, levels)], the first entry the levels at t = 0, times on a 10 ns grid
  planted  the rule ids this waveform was built to break (empty: built clean)
  witness  True when every edge leaves the witness its handling time (see below)
Each waveform is built from intervals drawn on both sides of each table value, never
closer to it than a guard: 240 ns (the witness's 4-tick sampling and synchroniser) when
the witness judges it, else 30 ns. With `witness`, each edge also comes at least the
witness's handling time of the edge before it (meta['gaps'], counted from the generated
firmware by tools/specgen_fw.py, with the reports that edge makes), so the chip measures
every interval to its sampling; the one pair allowed closer is an SDA change and the SCL
rise after it, which the I2C witness times in its 24-tick window.

The planted list is what the generator meant; the judges decide what was broken.
"""
import random

GRID = 10
TICK = 40
# guard in ticks between a value and its table value when the witness judges it: the
# witness reads a time up to 4 ticks late or early (its poll) and each timer segment of a
# reading loses about a tick (tgetl, tset); tLOW, fSCL, tSU;STA and tSU;STO add up two or
# more segments (a first chip run read a 256-tick period as 248, docs/spec_tables.md)
WGUARD = {"tLOW": 10, "fSCL": 12, "tSU;STA": 10, "tSU;STO": 10}
WGUARD_DEFAULT = 8


def q(x):
    return int(round(x / GRID)) * GRID


class Wave:
    def __init__(self, pins, levels):
        self.pins = pins
        self.lv = list(levels)
        self.t = 0
        self.edges = [(0, tuple(levels))]
        self.kinds = [None]          # event kind of each edge (for the witness gaps)
        self.rep = [0]               # reports the edge makes
        self.planted = []

    def wait(self, d):
        assert d >= 0
        self.t += q(d)

    def set(self, kind=None, rep=0, **kw):
        for k, v in kw.items():
            self.lv[self.pins[k]] = v
        lv = tuple(self.lv)
        if self.edges[-1][0] == self.t:
            self.edges[-1] = (self.t, lv)
            self.kinds[-1] = kind or self.kinds[-1]
            self.rep[-1] += rep
        else:
            self.edges.append((self.t, lv))
            self.kinds.append(kind)
            self.rep.append(rep)

    def out(self, witness, end_pad):
        e = [(t, lv) for t, lv in self.edges]
        return {"edges": e, "end": self.t + end_pad, "planted": self.planted, "witness": witness}


def spaced(w, gaps, window=None):
    """Every edge at least the witness's handling time of the edge before it, with the
    reports it makes; an SDA change followed by an SCL rise inside the window is the one
    pair allowed closer."""
    for i in range(1, len(w.edges) - 1):
        k, rep = w.kinds[i], min(w.rep[i], 2)
        if k is None or k not in gaps:
            continue
        gap = w.edges[i + 1][0] - w.edges[i][0]
        if k == "SDA_LOW" and w.kinds[i + 1] == "SCL_RISE_WIN":
            if window and gap <= window:
                continue
        if gap < gaps[k][rep] * TICK:
            return False
    return True


# ------------------------------------------------------------------------------- I2C
def i2c_wave(rng, t, meta, witness, plant):
    """One or two transfers: START, bytes of 8 bits and an acknowledge, maybe a repeated
    START and one more byte, STOP. Each interval is drawn legal unless a rule of `plant`
    is placed on it; with `witness` the edges are spaced for the witness (spaced())."""
    T = {r["id"]: r["ns"] for r in t["rules"] if "ns" in r}
    gaps = meta.get("gaps", {}) if witness else {}
    WIN = 20 * TICK

    def gd(rule):
        return WGUARD.get(rule, WGUARD_DEFAULT) * TICK if witness else 30

    def G(k, rep=0):
        if k == "SCL_RISE" and k in gaps:
            return max(gaps["SCL_RISE"][min(rep, 2)], gaps["SCL_RISE_WIN"][min(rep, 2)]) * TICK
        return gaps[k][min(rep, 2)] * TICK if k in gaps else 20

    def legal(rule, lo=0, spread=0.3):
        a = max(T[rule] + gd(rule), lo)
        return rng.uniform(a, a + spread * T[rule] + 200)

    def bad(rule, lo=0):
        hi, lo = T[rule] - gd(rule), max(lo, 20)
        if lo > hi:
            raise ValueError(rule)
        return rng.uniform(lo, hi)

    pins = {"scl": t["pins"]["scl"], "sda": t["pins"]["sda"]}
    w = Wave(pins, [1] * 8)
    tvd = T["tVD;DAT"]

    def low_phase(bit, plant_low=False, plant_su=False, plant_vd=False, rep_fall=0, prev_high=None):
        """From an SCL fall to the SCL rise; SDA goes to `bit` on the way. Returns (low,
        kind of the rise, reports at the rise). A legal LOW also keeps the clock period
        (the HIGH before it and this LOW) legal."""
        lo_p = T["fSCL"] + gd("fSCL") - prev_high if prev_high is not None else 0
        change = bit != w.lv[pins["sda"]]
        if not change or (plant_low and witness):
            low = bad("tLOW", G("SCL_FALL", rep_fall)) if plant_low else legal("tLOW", max(G("SCL_FALL", rep_fall), lo_p))
            if change:                                   # with the fall itself: tVD 0
                w.set("SCL_FALL", 0, sda=bit)
            w.wait(low)
            return low, "SCL_RISE", int(plant_low)
        rep_sda, rep_rise, kind = 0, int(plant_low), "SCL_RISE"
        if plant_su:
            low = legal("tLOW", max(G("SCL_FALL", rep_fall) + 200 if witness else 0, lo_p))
            # the witness takes a rise within its sample of the SDA change as setup 0 and
            # one before its first look as "too fast" (docs/witness.md), so the guard is
            # the 30 ns of the exact judges here, and at most 4 ticks with the witness
            su = rng.uniform(0, max(10, min(T["tSU;DAT"] - 30, 4 * TICK if witness else 1e9)))
            vd = low - su
            kind = "SCL_RISE_WIN" if witness else kind
            rep_rise += 1
        elif plant_vd:
            vd = rng.uniform(tvd + gd("tVD;DAT"), tvd + gd("tVD;DAT") + 0.5 * tvd)
            su = rng.uniform(G("SDA_LOW", 1), G("SDA_LOW", 1) + 600) if witness else legal("tSU;DAT", 0, 2)
            low = max(vd + su, legal("tLOW", lo_p))
            su = low - vd
        elif witness:
            if rng.random() < 0.5 or tvd - gd("tVD;DAT") < G("SCL_FALL", rep_fall):
                low = legal("tLOW", max(G("SCL_FALL", rep_fall), lo_p))
                w.set("SCL_FALL", 0, sda=bit)            # SDA with the fall: tVD 0
                w.wait(low)
                return low, "SCL_RISE", 0
            vd = rng.uniform(G("SCL_FALL", rep_fall), tvd - gd("tVD;DAT"))
            su = rng.uniform(G("SDA_LOW"), G("SDA_LOW") + 600)
            low = vd + su
            if low < max(T["tLOW"] + gd("tLOW"), lo_p):
                su += max(T["tLOW"] + gd("tLOW"), lo_p) - low
                low = vd + su
        else:
            low = bad("tLOW", 0) if plant_low else legal("tLOW", lo_p)
            hi_vd = min(tvd - gd("tVD;DAT"), low - T["tSU;DAT"] - gd("tSU;DAT"))
            if hi_vd < 0:
                raise ValueError("low too short for a data change")
            vd = rng.uniform(0, hi_vd)
            su = low - vd
        if vd > tvd:
            rep_sda = 1
        w.wait(vd)
        w.set("SDA_LOW", rep_sda, sda=bit)
        w.wait(su)
        if kind == "SCL_RISE_WIN":
            rep_rise += rep_sda
        return low, kind, rep_rise

    def rise(kind, rep):
        w.set(kind, rep, scl=1)

    plan = list(plant)
    n_tr = 2 if "tBUF" in plan else rng.choice([1, 1, 2])
    w.wait(rng.uniform(2000, 4000))
    for tr in range(n_tr):
        if tr:
            if "tBUF" in plan:
                plan.remove("tBUF")
                w.wait(bad("tBUF", G("SDA_HIGH")))
                rep_start = 1
            else:
                w.wait(legal("tBUF", G("SDA_HIGH", 1)))
                rep_start = 0
        else:
            rep_start = 0
        w.set("SDA_HIGH", rep_start, sda=0)                       # START
        if "tHD;STA" in plan:
            plan.remove("tHD;STA")
            w.wait(bad("tHD;STA", G("SDA_HIGH", rep_start)))
            rep_fall = 1
        else:
            w.wait(legal("tHD;STA", G("SDA_HIGH", rep_start + 1)))
            rep_fall = 0
        w.set("SCL_FALL", rep_fall, scl=0)
        nbytes = rng.choice([1, 2, 2, 3]) if not witness else rng.choice([1, 2])
        seq = []
        for _ in range(nbytes):
            v = rng.randrange(256)
            seq += [(v >> (7 - k)) & 1 for k in range(8)] + [rng.choice([0, 0, 0, 1])]
        where = {}
        for r in ("tLOW", "tHIGH", "tSU;DAT", "tVD;DAT", "fSCL", "sda_twice"):
            if r in plan:
                where[r] = rng.randrange(1, len(seq))
        if "byte_break" in plan:
            where["byte_break"] = rng.choice([k for k in range(len(seq)) if k % 9])
        ended, prev_high = False, None
        for k, bit in enumerate(seq):
            if where.get("byte_break") == k:
                plan.remove("byte_break")
                low, kind, rep = low_phase(0, rep_fall=rep_fall, prev_high=prev_high)
                rise(kind, rep)
                w.wait(legal("tSU;STO", G("SCL_RISE", rep + 1)))
                w.set("SDA_HIGH", 1, sda=1)                       # STOP inside the byte
                ended = True
                break
            if where.get("sda_twice") == k:
                plan.remove("sda_twice")
                low, kind, rep = low_phase(1, rep_fall=rep_fall, prev_high=prev_high)
                rise(kind, rep)
                w.wait(legal("tSU;STA", G("SCL_RISE", rep + 1), 0.2))
                bb = 1 if k % 9 else 0
                w.set("SDA_HIGH", bb, sda=0)                      # Sr ...
                w.wait(rng.uniform(G("SDA_HIGH", bb + 1), G("SDA_HIGH", bb + 1) + 800))
                w.set("SDA_HIGH", 1, sda=1)                       # ... and P in one HIGH
                if bb:
                    w.planted.append("byte_break")
                ended = True
                break
            kw = {}
            if where.get("tLOW") == k:
                kw["plant_low"] = True
            if where.get("tSU;DAT") == k and bit != w.lv[pins["sda"]]:
                kw["plant_su"] = True
            if where.get("tVD;DAT") == k and bit != w.lv[pins["sda"]] and "plant_su" not in kw:
                kw["plant_vd"] = True
            if kw.get("plant_low") and kw.get("plant_su"):
                del kw["plant_su"]
            for key, rid in (("plant_low", "tLOW"), ("plant_su", "tSU;DAT"), ("plant_vd", "tVD;DAT")):
                if kw.get(key):
                    plan.remove(rid)
            if kw.get("plant_su"):
                w.planted.append("tVD;DAT")
            short = where.get("fSCL") == k and "fSCL" in plan and prev_high is not None and not kw
            if short:
                lo = T["fSCL"] - gd("fSCL") - prev_high - rng.uniform(0, 300)
                if lo >= max(T["tLOW"] + gd("tLOW"), G("SCL_FALL", rep_fall)):
                    plan.remove("fSCL")
                    if bit != w.lv[pins["sda"]]:
                        w.set("SCL_FALL", 0, sda=bit)           # with the fall
                    w.wait(lo)
                    rise("SCL_RISE", 1)
                    rep = 1
                else:
                    short = False
            if not short:
                low, kind, rep = low_phase(bit, rep_fall=rep_fall, prev_high=prev_high, **kw)
                if prev_high is not None and prev_high + low < T["fSCL"]:
                    rep += 1
                rise(kind, rep)
                if kind == "SCL_RISE_WIN":
                    kind = "SCL_RISE"
            if where.get("tHIGH") == k and "tHIGH" in plan:
                plan.remove("tHIGH")
                hi = bad("tHIGH", G("SCL_RISE", rep))
                rep_fall = 1
            elif where.get("fSCL") == k + 1 and "fSCL" in plan:
                hi = max(T["tHIGH"] + gd("tHIGH"), G("SCL_RISE", rep + 1)) + rng.uniform(0, 200)
                rep_fall = 0
            else:
                hi = legal("tHIGH", G("SCL_RISE", rep + 1))
                rep_fall = 0
            w.wait(hi)
            w.set("SCL_FALL", rep_fall, scl=0)
            prev_high = hi
        if ended:
            continue
        if (tr == 0 and rng.random() < 0.3) or "tSU;STA" in plan:
            low, kind, rep = low_phase(1, rep_fall=rep_fall, prev_high=prev_high)
            rise(kind, rep)
            if "tSU;STA" in plan:
                plan.remove("tSU;STA")
                w.wait(bad("tSU;STA", G("SCL_RISE", rep)))
                rep_sr = 1
            else:
                w.wait(legal("tSU;STA", G("SCL_RISE", rep + 1)))
                rep_sr = 0
            w.set("SDA_HIGH", rep_sr, sda=0)                      # repeated START
            w.wait(legal("tHD;STA", G("SDA_HIGH", rep_sr + 1)))
            w.set("SCL_FALL", 0, scl=0)
            rep_fall, prev_high = 0, None
            v = rng.randrange(256)
            for bit in [(v >> (7 - j)) & 1 for j in range(8)] + [1]:
                low, kind, rep = low_phase(bit, rep_fall=rep_fall, prev_high=prev_high)
                if prev_high is not None and prev_high + low < T["fSCL"]:
                    rep += 1
                rise(kind, rep)
                hi = legal("tHIGH", G("SCL_RISE", rep + 1))
                w.wait(hi)
                w.set("SCL_FALL", 0, scl=0)
                prev_high = hi
        low, kind, rep = low_phase(0, rep_fall=rep_fall, prev_high=prev_high)
        if prev_high is not None and prev_high + low < T["fSCL"]:
            rep += 1
        rise(kind, rep)
        if "tSU;STO" in plan:
            plan.remove("tSU;STO")
            w.wait(bad("tSU;STO", G("SCL_RISE", rep)))
            w.set("SDA_HIGH", 1, sda=1)
        else:
            w.wait(legal("tSU;STO", G("SCL_RISE", rep + 1)))
            w.set("SDA_HIGH", 0, sda=1)                           # STOP
    if plan:
        raise ValueError(f"not placed: {plan}")
    w.planted = list(plant) + [p for p in w.planted if p not in plant]
    w.wait(T["tBUF"] + 3000)
    return w


# ------------------------------------------------------------------------------- UART
def uart_wave(rng, t, meta, witness, plant):
    """2 to 5 frames, half of them with a baud error of up to 2 %. Every time that matters
    is placed against the receiver of the table (sample points half a bit, then one bit
    time, from the start edge, at the table's baud), never closer than the guard to a
    sample point or to the end of the stop window."""
    f = t["frame"]
    bit = 1e9 / f["baud"]
    par, stops = f["parity"], f["stop_bits"]
    nbits = 1 + 8 + (par != "none") + stops
    n1 = 9 + (par != "none")                     # sample index of the first stop bit
    win = stops - 1 + 0.25                       # stop window after that sample, bits
    pins = {"rx": f["pin"]}
    w = Wave(pins, [1] * 8)
    # the witness samples a few ticks after the true middle and rounds the bit time to
    # whole ticks: 12 ticks of guard
    guard = 12 * TICK if witness else 60
    w.wait(rng.uniform(2, 4) * bit)
    plan = list(plant)
    nfr = rng.randint(2, 5)
    where = {p: rng.randrange(nfr) for p in plan}
    for fi in range(nfr):
        here = [p for p, k in where.items() if k == fi]
        err = rng.uniform(-0.02, 0.02) if rng.random() < 0.5 else 0.0
        b = bit * (1 + err)
        if "start_glitch" in here:
            w.set(rx=0)
            w.wait(rng.uniform(0.1, 0.4) * bit)
            w.set(rx=1)
            w.wait(rng.uniform(2.0, 3.0) * nbits * bit)
            continue
        v = rng.randrange(256)
        bits = [0] + [(v >> k) & 1 for k in range(8)]
        if par != "none":
            p = bin(v).count("1") & 1
            if par == "odd":
                p ^= 1
            if "parity" in here:
                p ^= 1
            bits.append(p)
        t0 = w.t
        for k, lv in enumerate(bits):
            w.t = t0 + q(k * b)
            w.set(rx=lv)
        ts = t0 + q(len(bits) * b)               # the transmitter's first stop bit
        rs = t0 + (n1 + 0.5) * bit               # the receiver's sample of it
        w.t = ts
        if "framing" in here:
            w.set(rx=0)
            w.t = ts + q(rng.uniform(1.0, 1.4) * bit)
            w.set(rx=1)
            w.wait(rng.uniform(2.0, 3.0) * nbits * bit)
            continue
        w.set(rx=1)
        if "noise" in here:
            # a pulse between two sample points, away from both and from the bit edge. For
            # the witness the line then stays still for 36 ticks after the second change:
            # the witness reports noise before it watches the line again (30 ticks from its
            # noise branch to widle by specgen_fw.handling(), and its synchroniser), so it
            # would not take an edge sooner as the next start edge (docs/spec_tables.md, F8)
            still = 36 * TICK if witness else 0
            placed = False
            ks = list(range(1, n1 + 1))
            rng.shuffle(ks)
            if witness:                      # cells with no bit edge after them first
                lvls = bits + [1] * stops
                ks.sort(key=lambda k: (lvls[k - 1] != lvls[k]) + (k < len(lvls) - 1 and lvls[k] != lvls[k + 1]))
            for k in (ks * 3)[:20]:
                lo_t = t0 + (k - 0.5) * bit + max(guard, 0.3 * bit)
                hi_t = t0 + (k + 0.5) * bit - guard
                width = rng.uniform(0.08, 0.2) * bit
                bound = t0 + k * b
                if hi_t - lo_t <= width + 2 * GRID:
                    continue
                st = rng.uniform(lo_t, hi_t - width)
                edge_there = (bits + [1])[k - 1] != (bits + [1])[min(k, len(bits))]
                if edge_there and st - guard < bound < st + width + guard:
                    if bound + guard + width >= hi_t:
                        continue
                    st = bound + guard
                lvl = bits[k - 1] if st < bound else (bits[k] if k < len(bits) else 1)
                saved = (list(w.edges), list(w.kinds), list(w.rep))
                _insert_pulse(w, q(st), q(st + width), 1 - lvl, pins["rx"])
                ev, prev = [], None             # real changes of the line only
                for x in w.edges:
                    if prev is not None and x[1][pins["rx"]] != prev:
                        ev.append(x[0])
                    prev = x[1][pins["rx"]]
                inside = [x for x in ev if t0 + (k - 0.5) * bit < x <= t0 + (k + 0.5) * bit]
                after = [x for x in ev if len(inside) > 1 and x > inside[1]]
                if len(inside) > 1 and (not after or after[0] - inside[1] >= still):
                    placed = True
                    break
                w.edges, w.kinds, w.rep = saved
            if placed:
                w.t = max(w.t, ts)
            else:
                plan.remove("noise")
        if "stop" in here:
            # the next start edge inside the stop window: after the stop sample, before
            # the window ends
            lo, hi = max(rs + guard, ts + guard), rs + win * bit - guard
            if lo < hi:
                w.t = q(rng.uniform(lo, hi))
                continue
            plan.remove("stop")
        end = ts + q(stops * b)
        if here:
            end += q(rng.uniform(2.0, 3.0) * nbits * bit)
        elif rng.random() < 0.5:
            end += q(rng.uniform(0.3, 3.0) * bit)
        w.t = max(end, q(rs + win * bit + guard))   # clear of the window end
    w.planted = [p for p in plant if p in plan]
    w.wait(3 * nbits * bit)
    return w


def _insert_pulse(w, a, b, lvl, pin):
    """Insert a pulse of level lvl from a to b ns into an edge list built in time order."""
    ed = w.edges
    def level_at(t):
        lv = ed[0][1]
        for ti, l2 in ed:
            if ti > t:
                break
            lv = l2
        return lv
    before = level_at(a)
    after = level_at(b)
    new = [x for x in ed if not a <= x[0] <= b]
    la = list(before)
    la[pin] = lvl
    lb = list(after)
    new += [(a, tuple(la)), (b, tuple(lb))]
    new.sort(key=lambda x: x[0])
    w.edges = new
    w.kinds = [None] * len(new)
    w.rep = [0] * len(new)


# ------------------------------------------------------------------------------- SPI
def spi_wave(rng, t, meta, witness, plant):
    f = t["frame"]
    R = {r["id"]: r for r in t["rules"]}
    T = {k: r["ns"] for k, r in R.items() if "ns" in r}
    cpol, cpha = f["cpol"], f["cpha"]
    half = T["sck_half"]
    g = 10 * TICK if witness else 30          # the witness adds readings across data changes
    gaps = meta.get("gaps", {}) if witness else {}
    G = lambda k, rep=0: (gaps[k][min(rep, 2)] * TICK if k in gaps else 20)
    pins = {"cs": f["cs"], "sck": f["sck"], "mosi": f["mosi"], "miso": f["miso"]}
    lv = [1] * 8
    lv[pins["sck"]] = cpol
    w = Wave(pins, lv)
    w.wait(rng.uniform(3, 6) * half)
    plan = list(plant)
    nfr = rng.randint(1, 3)
    where = {p: rng.randrange(nfr) for p in plan}

    def legal(rule, lo=0, spread=0.4):
        a = max(T[rule] + g, lo)
        return rng.uniform(a, a + spread * T[rule])

    def bad(rule, lo):
        hi = T[rule] - g
        lo = max(lo, 20)
        if lo > hi:
            raise ValueError(rule)
        return rng.uniform(lo, hi)
    for fi in range(nfr):
        here = [p for p, k in where.items() if k == fi]
        if fi:
            w.wait(bad("t_idle", G("CS", 1)) if "t_idle" in here else legal("t_idle", G("CS", 1)))
        if "cpol_idle" in here:
            w.set("SCK", 0, sck=1 - cpol)       # SCK left active before the SS fall
            w.wait(legal("t_idle", G("CS", 1)))
        rep_cs = (1 if "t_idle" in here else 0) + (1 if "cpol_idle" in here else 0)
        nbits = 8 * rng.randint(1, 2)
        cut = None
        if "partial_byte" in here:
            cut = rng.randrange(1, nbits) if nbits > 1 else None
            if cut is None or cut % 8 == 0:
                cut = 3
        mo = [rng.randrange(2) for _ in range(nbits)]
        mi = [rng.randrange(2) for _ in range(nbits)]
        # SS fall; with CPHA 0 the first bit is on the lines at the fall (MISO from the
        # device as it is selected, MOSI set with it)
        if cpha == 0:
            w.set("CS", rep_cs, cs=0, mosi=mo[0], miso=mi[0])
        else:
            w.set("CS", rep_cs, cs=0)
        lead = bad("t_lead", G("CS", rep_cs)) if "t_lead" in here else legal("t_lead", G("CS", rep_cs + 1))
        w.wait(lead)
        n_edges = (cut if cut is not None else nbits) * 2
        if "cpol_idle" in here:
            n_edges -= 1                 # the first edge brings SCK back to idle
        bit_su = rng.randrange(1, nbits) if "t_su" in here else None
        bit_hold = rng.randrange(0, nbits) if "data_hold" in here else None
        bit_half = rng.randrange(1, max(2, n_edges - 1)) if "sck_half" in here else None
        sck = w.lv[pins["sck"]]
        bitn = 0
        for e in range(n_edges):
            sck = 1 - sck
            leading = sck != cpol
            latch = leading if cpha == 0 else not leading
            rep = 1 if e == 0 and "t_lead" in here else 0
            if e and bit_half == e:
                rep = 1
            if latch and bit_su is not None and bitn == bit_su:
                rep += 1
            kind = "LATCH" if latch else "SHIFT"
            w.set(kind, rep, sck=sck)
            if latch:
                bitn += 1
            # the next interval: half a period, or a planted short one
            if e + 1 < n_edges:
                h = bad("sck_half", G(kind, rep)) if (bit_half == e + 1) else legal("sck_half", G(kind, rep + 1), 0.2)
            else:
                h = None
            if not latch and bitn < nbits and h is not None:
                # a shifting edge: the next bit goes out now, or later in this half
                if bit_su is not None and bitn == bit_su:
                    su = bad("t_su", G("DATA", 0))
                    d = h - su
                    if d < G(kind, rep):
                        h = G(kind, rep) + su
                        d = h - su
                    w.wait(d)
                    mo[bitn] = 1 - w.lv[pins["mosi"]]          # MOSI changes late
                    w.set("DATA", 0, mosi=mo[bitn], miso=mi[bitn])
                    w.wait(su)
                    continue
                w.set(kind, rep, mosi=mo[bitn], miso=mi[bitn])
            if latch and bit_hold is not None and bitn - 1 == bit_hold and h is not None:
                # a data change in the half period after the latching edge
                d = rng.uniform(G(kind, rep), max(G(kind, rep) + 10, h - G("DATA", 1)))
                w.wait(d)
                w.set("DATA", 1, mosi=1 - w.lv[pins["mosi"]])
                w.wait(max(h - d, G("DATA", 1)))
                continue
            if h is not None:
                w.wait(h)
        rep_last = 0
        trail = bad("t_trail", G("LATCH", 1)) if "t_trail" in here else legal("t_trail", G("LATCH", 2))
        w.wait(trail)
        rep_rise = (1 if "t_trail" in here else 0) + (1 if cut is not None or "cpol_idle" in here else 0)
        w.set("CS", rep_rise, cs=1)
    w.planted = [p for p in plant]
    if "cpol_idle" in plant:
        w.planted.append("partial_byte")
    w.wait(4 * half)
    return w


# ---------------------------------------------------------------------------- 1-Wire
# guard in ticks with the witness: its reading is exact to about a tick (both edges are
# caught by waitp.frz); tRSTH and tSLOT add up several intervals, and the classification
# boundaries (a reset pulse, the presence window) get the larger guard too
OW_WGUARD = {"tRSTH": 10, "tSLOT": 10}
OW_WGUARD_DEFAULT = 8
OW_SLOT_RULES = ("tSLOT", "tLOW1", "tREC")


def onewire_wave(rng, t, meta, witness, plant):
    """A reset pulse and its presence pulse (or none), then time slots: write 0 (low 60 us
    or more), write 1 and read 1 (a short low), read 0 (a device holds the line low 15 to
    45 us); sometimes a second reset and more slots. Each time is drawn legal unless a rule
    of `plant` is placed on it. With `witness` every interval is either short (planted
    tLOW1 or tREC, inside the witness's short window, never two in a row) or at least the
    witness's handling time of the edge before it (meta['gaps'], or meta['gaps_short']
    after a short interval, with the reports of those edges); edge() refuses anything else
    and the waveform is drawn again."""
    f = t["frame"]
    T = {r["id"]: r["ns"] for r in t["rules"]}
    smax, win = f["slot_low_max_ns"], f["presence_window_ns"]
    w = Wave({"dq": f["pin"]}, [1] * 8)
    gaps = meta.get("gaps", {}) if witness else {}
    gaps_s = meta.get("gaps_short", {}) if witness else {}
    sh_lo, sh_hi = ((meta["short"][0] + 1) * TICK, (meta["short"][1] - 3) * TICK) if witness else (20, 0)
    gcls = 10 * TICK if witness else 30              # from the frame's two boundaries
    US = 1000

    def gd(rule):
        return OW_WGUARD.get(rule, OW_WGUARD_DEFAULT) * TICK if witness else 30

    last = {"t": None, "kind": None, "rep": 0, "short": False, "prep": 0}

    def need():
        """Shortest long interval after the last edge."""
        if not witness or last["kind"] is None:
            return 20
        if last["short"]:
            return gaps_s[last["kind"]][min(last["prep"] + last["rep"], 3)] * TICK
        return gaps[last["kind"]][min(last["rep"], 2)] * TICK

    def edge(level, rep=0):
        kind = "RISE" if level else "FALL"
        if last["t"] is not None:
            d = w.t - last["t"]
            short = witness and d < sh_hi
            if witness and short and (last["short"] or d < sh_lo):
                raise ValueError("two short intervals, or one too short to time")
            if witness and not short and d < need():
                raise ValueError("inside the witness's handling time")
            last["prep"], last["short"] = last["rep"], short
        w.set(kind, rep, dq=level)
        last.update(t=w.t, kind=kind, rep=rep)

    def span(a, b):
        if a > b:
            raise ValueError("no room")
        return rng.uniform(a, b)

    def low_ok(rule, lo, hi):            # legal against a minimum rule
        return span(max(lo, T[rule] + gd(rule)) if rule in T else lo, hi)

    def short_bad(rule):                 # below a 1 us minimum, inside the short window
        hi = T[rule] - gd(rule)
        return span(sh_lo if witness else 20, min(hi, sh_hi) if witness else hi)

    plan = list(plant)
    for p in plan:
        if p not in T:
            raise ValueError(p)
    slot_plan = [p for p in plan if p in OW_SLOT_RULES]
    two = rng.random() < 0.3
    n1 = rng.randint(3, 8 if witness else 10)
    n2 = rng.randint(1, 3) if two else 0
    # slots for the slot rules: tLOW1 and tREC never on the same or neighbouring slots
    # (two short intervals in a row), tREC on a write 0, tSLOT on a short low
    where, used = {}, set()
    for p in slot_plan:
        free = [k for k in range(n1 + n2 - 1) if k not in used]
        if not free:
            raise ValueError("slots")
        k = rng.choice(free)
        where[p] = k
        used |= {k - 1, k, k + 1}
    reset_plan = [p for p in plan if p not in OW_SLOT_RULES]
    hold = [0]                           # the master's next fall not before this (tRSTH)

    def next_rep(k):
        """Reports at the fall after slot k: the rules planted on slot k."""
        return int(where.get("tSLOT") == k) + int(where.get("tREC") == k)

    def reset_seq(rp, fall_rep):
        """From the fall of a reset pulse (at w.t): the pulse, its presence pulse, and the
        wait to the first slot, w.t then at its fall."""
        edge(0, fall_rep)
        if "tRSTL" in rp:
            low = span(max(smax + gcls, need()), T["tRSTL"] - gd("tRSTL"))
        else:
            low = low_ok("tRSTL", need(), T.get("tRSTL", 480 * US) + 60 * US)
        w.wait(low)
        edge(1, int("tRSTL" in rp))
        rst = w.t
        pd_rules = {"tPDHIGH_min", "tPDHIGH_max", "tPDLOW_min", "tPDLOW_max", "tRSTH"}
        presence = bool(pd_rules & set(rp)) or rng.random() < 0.85
        if presence:
            if "tPDHIGH_min" in rp:
                hi_t = span(need(), T["tPDHIGH_min"] - gd("tPDHIGH_min"))
            elif "tPDHIGH_max" in rp:
                hi_t = span(T["tPDHIGH_max"] + gd("tPDHIGH_max"), 150 * US)
            else:
                hi_t = low_ok("tPDHIGH_min", need(), T.get("tPDHIGH_max", 60 * US) - gd("tPDHIGH_max"))
            w.wait(hi_t)
            edge(0, int("tPDHIGH_min" in rp or "tPDHIGH_max" in rp))
            if "tPDLOW_min" in rp:
                lo_t = span(need(), T["tPDLOW_min"] - gd("tPDLOW_min"))
            elif "tPDLOW_max" in rp:
                lo_t = span(T["tPDLOW_max"] + gd("tPDLOW_max"), 330 * US)
            else:
                lo_t = low_ok("tPDLOW_min", need(), T.get("tPDLOW_max", 240 * US) - gd("tPDLOW_max"))
            w.wait(lo_t)
            edge(1, int("tPDLOW_min" in rp or "tPDLOW_max" in rp))
        rec = max(need(), T.get("tREC", 1000) + gd("tREC")) if presence else 0
        first = max(T.get("tRSTH", 480 * US) + gd("tRSTH"), win + gcls)
        hold[0] = rst + first
        if "tRSTH" in rp:                # the first slot inside the master's receive time
            w.t = q(span(w.t + rec, rst + T["tRSTH"] - gd("tRSTH")))
        else:
            w.t = q(max(w.t + rec, rst + span(first, first + 40 * US)))

    def slot(k, fall_rep):
        """One time slot from its fall (at w.t); leaves w.t at the next fall's time."""
        edge(0, fall_rep)
        t0 = w.t
        kind = rng.choice(["w0", "w1", "r1", "r0"])
        if where.get("tREC") == k:
            kind = "w0"
        if where.get("tSLOT") == k and kind in ("w0", "r0"):
            kind = "w1"
        if where.get("tLOW1") == k:
            low, rep = short_bad("tLOW1"), 1
        elif where.get("tREC") == k:     # the slot long enough without its recovery
            low, rep = span(max(T.get("tSLOT", 60 * US) + gd("tSLOT"), need()), smax - gcls), 0
        elif kind == "w0":
            low, rep = span(max(60 * US, need()), smax - gcls), 0
        elif kind == "r0":
            low, rep = span(max(15 * US, need()), 45 * US), 0
        else:
            low, rep = low_ok("tLOW1", need(), 15 * US), 0
        w.wait(low)
        edge(1, rep)
        if where.get("tREC") == k:
            hi = short_bad("tREC")
        else:
            hi = low_ok("tREC", need(), need() + 30 * US)
        if where.get("tSLOT") == k:
            nxt = span(w.t + hi, t0 + T["tSLOT"] - gd("tSLOT"))
            if nxt < hold[0]:
                raise ValueError("tSLOT inside tRSTH")
        elif where.get("tREC") == k:
            nxt = w.t + hi
            if nxt < hold[0]:
                raise ValueError("tREC inside tRSTH")
        else:
            nxt = max(w.t + hi, t0 + T.get("tSLOT", 60 * US) + gd("tSLOT") + rng.uniform(0, 20 * US), hold[0])
        w.t = q(nxt)

    w.wait(span(2 * US, 6 * US))
    reset_seq(reset_plan, 0)
    for k in range(n1):
        slot(k, (int("tRSTH" in reset_plan) if k == 0 else next_rep(k - 1)))
    if two:
        reset_seq([], next_rep(n1 - 1))
        for k in range(n1, n1 + n2):
            slot(k, 0 if k == n1 else next_rep(k - 1))
    edge(0, next_rep(n1 + n2 - 1))
    w.wait(span(max(need(), 70 * US), 100 * US))      # a last write 0 ends the waveform
    edge(1)
    w.wait(span(need(), need() + 20 * US) + 100 * US)
    w.planted = list(plant)
    return w


# ------------------------------------------------------------------------------- driver
BUILD = {"i2c": i2c_wave, "uart": uart_wave, "spi": spi_wave, "onewire": onewire_wave}
PINS = {"i2c": lambda t: [t["pins"]["scl"], t["pins"]["sda"]],
        "uart": lambda t: [t["frame"]["pin"]],
        "spi": lambda t: [t["frame"][k] for k in ("cs", "sck", "mosi", "miso")],
        "onewire": lambda t: [t["frame"]["pin"]]}


def plantable(t, meta, witness):
    """Rule ids a waveform may be built to break: all of them, or with the witness the
    ones it checks."""
    ids = [r["id"] for r in t["rules"]]
    if witness:
        ids = [i for i in ids if i in meta.get("rules", [])]
    return ids


def waves(t, meta, n, seed, witness):
    rng = random.Random(f"{t['table']}:{seed}:{int(witness)}")
    out = []
    ids = plantable(t, meta, witness)
    tries = 0
    while len(out) < n:
        tries += 1
        if tries > 200 * n:
            raise RuntimeError(f"{t['table']}: only {len(out)} of {n} waveforms after {tries} tries")
        k = len(out)
        if k % 4 == 0:
            plant = []
        else:
            plant = rng.sample(ids, min(len(ids), rng.choice([1, 1, 2])))
            if t["protocol"] == "i2c":
                plant = [p for p in plant if not (p == "tBUF")] or plant
            if t["protocol"] == "onewire" and len(plant) == 2 and plant[0].split("_")[0] == plant[1].split("_")[0]:
                plant = plant[:1]            # the minimum and the maximum of one time
        try:
            w = BUILD[t["protocol"]](rng, t, meta, witness, plant)
        except ValueError:
            continue
        if witness and t["protocol"] not in ("uart", "onewire") and not spaced(w, meta.get("gaps", {}), 20 * TICK):
            continue
        sel = PINS[t["protocol"]](t)
        edges = []
        last = None
        for tm, lv in w.edges:
            v = tuple(lv[p] for p in sel)
            if v != last:
                edges.append((tm, v))
                last = v
        out.append({"pins": sel, "edges": edges, "end": w.t, "planted": w.planted,
                    "witness": witness, "index": k})
    return out
