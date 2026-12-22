#!/usr/bin/env python3
# 타이밍 사양표(spec/*.json) 하나에서 칩 위 witness 펌웨어, cocotb 판정기, sigrok 판정기를 함께 생성하는 생성기
# SPDX-License-Identifier: Apache-2.0
"""Three judges from one timing table (docs/spec_tables.md).

Usage:
  specgen.py fw     spec/T.json [-o out.pe]     witness firmware for hart 1
  specgen.py cocotb spec/T.json [-o out.py]     cocotb judge (judge(rec) on recorded pins)
  specgen.py sigrok spec/T.json [-o out.py]     sigrok judge (a VCD and sigrok-cli's decoder)
  specgen.py all    [spec/T.json ...]           the three for each table, into firmware/gen,
                                                test/judges and tools/judges (default: all tables)
  specgen.py check                              regenerate every table, compare with the files
  specgen.py info   spec/T.json                 rules, what the witness checks, handling ticks

A table is one protocol and one speed. Each rule has an id, a witness code, a kind and the
clause or table of the source it comes from. Kinds:
  min, max   an interval: from the latest `from` event to the `to` event, at least / at
             most `ns`; `when` a state at the `to` event, `after` events the `from` event
             must be later than, `unless` events that void the interval
  order      an event of `events` while the state `forbid` holds
  count      more than `max` `event`s since the last of `reset`
  UART       framing, stop (bits), start_glitch, noise, parity: frame checks at the sample
             points (one frame model, see the table's source_note)
The three backends share only the table. The cocotb judge walks the recorded edges as
one ordered event stream; the sigrok judge takes the protocol structure (START, STOP,
bits, frames, sampling edges) from sigrok-cli's own decoder where it has one and finds the
rest in the VCD by bisection; the witness checks the rules on the chip while it runs.

SPECGEN_MUTANT=<name> plants one bug in one backend (the controls in docs/spec_tables.md).
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import specgen_fw as FW  # noqa: E402

MUTANT = os.environ.get("SPECGEN_MUTANT", "")
MUTANTS = {
    "cocotb_min_flip": "cocotb judge: a min rule reports when the interval is at least the minimum (inequality reversed)",
    "cocotb_unless_ignored": "cocotb judge: `unless` events do not void an interval",
    "sigrok_after_ignored": "sigrok judge: `after` events are not checked",
    "sigrok_max_as_min": "sigrok judge: a max rule is checked as a min rule",
    "fw_min_flip": "witness: min checks branch on the opposite carry",
    "fw_max_flip": "witness: the tVD;DAT max check branches on the opposite carry",
    "fw_tick50": "witness: thresholds and bit times converted with 50 ns ticks instead of 40 ns",
    "fw_parity_sense": "witness: parity expected with the opposite sense",
    "fw_cpha": "witness: the SPI latching edge of the other CPHA",
    "fw_uart_window": "witness: the UART stop window without the 6 (4) ticks before it starts (as first generated)",
    "fw_cs_data": "witness: a data change in the sample of the SS fall not seen (as first generated)",
    "cocotb_parity_sense": "cocotb judge: parity expected with the opposite sense",
    "py_edge_order": "both Python judges: SCK_EDGE before LATCH/SHIFT at one edge (the order first written)",
    "sigrok_cpha": "sigrok judge: the decoder told the other CPHA",
    "fw_ow_no_low_report": "witness (1-Wire): the tLOW1 check reports nothing (its call of the report removed)",
}

VOCAB = {
    "i2c": {"events": {"SCL_RISE", "SCL_FALL", "SDA_LOW", "SDA_HIGH", "START", "SR", "STOP"},
            "preds": {"busy", "in_byte"}},
    "spi": {"events": {"CS_FALL", "CS_RISE", "SCK_EDGE", "LATCH", "SHIFT", "DATA"},
            "preds": {"frame", "latch_phase", "sck_active", "partial"}},
    "onewire": {"events": {"FALL", "RISE", "SLOT_FALL", "SLOT_RISE", "RST_RISE", "PD_FALL", "PD_RISE"},
                "preds": set()},
}
ONEWIRE_FRAME = ("pin", "slot_low_max_ns", "presence_window_ns")
UART_KINDS = {"framing", "stop", "start_glitch", "noise", "parity"}


class SpecError(Exception):
    pass


def lst(v):
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


def load(path):
    with open(path, encoding="utf8") as f:
        raw = f.read()
    t = json.loads(raw)
    t["_sha"] = hashlib.sha256(raw.encode()).hexdigest()
    t["_path"] = os.path.relpath(os.path.abspath(path), ROOT)
    p = t.get("protocol")
    if p == "onewire":
        f = t.get("frame", {})
        for k in ONEWIRE_FRAME:
            if not isinstance(f.get(k), int) or f[k] < 0 or (k != "pin" and f[k] == 0):
                raise SpecError(f"{t['table']}: frame needs {k}, an integer (ns > 0)")
        if not 0 <= f["pin"] <= 7:
            raise SpecError(f"{t['table']}: pin {f['pin']} is not P0 to P7")
        if f["slot_low_max_ns"] >= f["presence_window_ns"]:
            raise SpecError(f"{t['table']}: slot_low_max_ns must be shorter than presence_window_ns")
    ids = set()
    for r in t["rules"]:
        for k in ("id", "code", "kind", "src", "text"):
            if k not in r:
                raise SpecError(f"{t['table']}: rule without {k}: {r}")
        if r["id"] in ids:
            raise SpecError(f"{t['table']}: rule {r['id']} twice")
        ids.add(r["id"])
        if p == "uart":
            if r["kind"] not in UART_KINDS:
                raise SpecError(f"{r['id']}: kind {r['kind']} is not a UART kind")
            continue
        v = VOCAB[p]
        if r["kind"] in ("min", "max"):
            if "ns" not in r or r["ns"] <= 0:
                raise SpecError(f"{r['id']}: a time rule needs ns > 0")
            names = lst(r["from"]) + [r["to"]] + lst(r.get("after")) + lst(r.get("unless"))
        elif r["kind"] == "order":
            names = lst(r["events"])
            if r["forbid"] not in v["preds"]:
                raise SpecError(f"{r['id']}: unknown state {r['forbid']}")
        elif r["kind"] == "count":
            names = [r["event"]] + lst(r.get("reset"))
        else:
            raise SpecError(f"{r['id']}: unknown kind {r['kind']}")
        for n in names:
            if n not in v["events"]:
                raise SpecError(f"{r['id']}: unknown event {n}")
        if r.get("when") is not None and r["when"] not in v["preds"]:
            raise SpecError(f"{r['id']}: unknown state {r['when']}")
    return t


# ============================================================================ cocotb judge
def head(t, what):
    return [f"# {t['table']}: tools/specgen.py 가 사양표 {t['_path']} 에서 생성한 {what}(손으로 고치지 말 것)",
            "# SPDX-License-Identifier: Apache-2.0",
            f'"""Generated from {t["_path"]} (sha256 {t["_sha"][:16]}) by tools/specgen.py; docs/spec_tables.md.',
            f"{t['title']}. Source: {t['source']}.", '"""']


def rules_doc(t):
    out = ["RULES = {"]
    for r in t["rules"]:
        out.append(f"    {r['id']!r}: ({r['code']}, {r['kind']!r}, {r.get('ns', r.get('bits'))!r}, {r['src']!r}),")
    out.append("}")
    return out


def interval_check(r, L, ind, mut_min, mut_unless):
    """Code for one min/max rule at the current event (i, t, name, st); `last` maps an
    event name to the index of its latest occurrence before i, `tt` index -> time."""
    p = " " * ind
    frm, after, unless = lst(r["from"]), lst(r.get("after")), lst(r.get("unless"))
    cond = f"name == {r['to']!r}"
    if r.get("when"):
        cond += f" and st[{r['when']!r}]"
    L.append(f"{p}# {r['id']}: {r['kind']} {r['ns']} ns from {'/'.join(frm)} to {r['to']}"
             + (f" when {r['when']}" if r.get("when") else "")
             + (f", after {'/'.join(after)}" if after else "")
             + (f", unless {'/'.join(unless)}" if unless else "") + f"  [{r['src']}]")
    L.append(f"{p}if {cond}:")
    L.append(f"{p}    f = max((last[e] for e in {tuple(frm)!r} if e in last), default=None)")
    tests = ["f is not None"]
    for a in after:
        tests.append(f"f > last.get({a!r}, -1)")
    if not mut_unless:
        for u in unless:
            tests.append(f"last.get({u!r}, -1) < f")
    L.append(f"{p}    if {' and '.join(tests)}:")
    L.append(f"{p}        d = t - tt[f]")
    if r["kind"] == "min":
        op = ">=" if mut_min else "<"
    else:
        op = ">"
    L.append(f"{p}        if d {op} {r['ns']}:")
    L.append(f"{p}            out.append(({r['code']}, {r['id']!r}, t, d))")


def stream_judge(t, extractor, preds):
    """judge() over an event stream for the interval protocols (I2C, SPI)."""
    L = []
    L.append("def judge(rec):")
    L.append('    """Violations (code, rule, time ns, value) in time order; value in ns for the')
    L.append('    interval rules, else the count or position named by the rule."""')
    L.append("    ev = events(rec)")
    L.append("    last, tt, cnt, out = {}, [], {}, []")
    L.append("    for i, (t, name, st) in enumerate(ev):")
    L.append("        tt.append(t)")
    for r in t["rules"]:
        if r["kind"] in ("min", "max"):
            interval_check(r, L, 8, MUTANT == "cocotb_min_flip" and r["kind"] == "min",
                           MUTANT == "cocotb_unless_ignored")
        elif r["kind"] == "order":
            L.append(f"        # {r['id']}: {'/'.join(lst(r['events']))} while {r['forbid']}  [{r['src']}]")
            L.append(f"        if name in {tuple(lst(r['events']))!r} and st[{r['forbid']!r}]:")
            L.append(f"            out.append(({r['code']}, {r['id']!r}, t, st['value_{r['forbid']}']))")
        elif r["kind"] == "count":
            L.append(f"        # {r['id']}: more than {r['max']} {r['event']} since {'/'.join(lst(r['reset']))}  [{r['src']}]")
            L.append(f"        if name == {r['event']!r}:")
            L.append(f"            cnt[{r['id']!r}] = cnt.get({r['id']!r}, 0) + 1")
            L.append(f"            if cnt[{r['id']!r}] > {r['max']}:")
            L.append(f"                out.append(({r['code']}, {r['id']!r}, t, cnt[{r['id']!r}]))")
            L.append(f"        if name in {tuple(lst(r['reset']))!r}:")
            L.append(f"            cnt[{r['id']!r}] = 0")
    L.append("        last[name] = i")
    L.append("    return out")
    return L


I2C_EXTRACT = '''
def events(rec):
    """rec: [(t ns, (scl, sda)), ...] -> [(t, event, state before the event)].
    Changes in one record: an SDA change with an SCL rise is in the LOW before it (setup
    0), with an SCL fall in the LOW after it."""
    out = []
    s, d = rec[0][1]
    busy, pulses = False, None          # pulses: None after a START until the first fall

    def st():
        ib = busy and pulses is not None and 1 <= pulses <= 8
        return {"busy": busy, "in_byte": ib, "value_in_byte": pulses}
    for t, (s2, d2) in rec[1:]:
        if s and s2 and d2 != d:
            out.append((t, "SDA_HIGH", st()))
            if d2 == 0:
                out.append((t, "SR" if busy else "START", st()))
                busy, pulses = True, None
            else:
                out.append((t, "STOP", st()))
                busy, pulses = False, None
        elif s2 != s and s2:
            if d2 != d:
                out.append((t, "SDA_LOW", st()))
            out.append((t, "SCL_RISE", st()))
        elif s2 != s:
            out.append((t, "SCL_FALL", st()))
            if busy:
                pulses = 0 if pulses is None else (pulses + 1) % 9
            if d2 != d:
                out.append((t, "SDA_LOW", st()))
        elif d2 != d:
            out.append((t, "SDA_LOW", st()))
        s, d = s2, d2
    return out


def counts(rec):
    """Bytes (nine pulses) and STARTs (with repeated STARTs), as the witness counts them."""
    n_b = n_s = 0
    for _, name, st in events(rec):
        if name in ("START", "SR"):
            n_s += 1
        if name == "SCL_FALL" and st["busy"] and st["value_in_byte"] == 8:
            n_b += 1
    return {"bytes": n_b, "starts": n_s}
'''


SPI_EXTRACT = '''
def events(rec):
    """rec: [(t ns, (cs, sck, mosi, miso)), ...] -> [(t, event, state before it)].
    Changes in one record: a SS fall comes first and a SS rise last (a data change with
    the rise is outside the transfer); a data change comes before a latching edge and after
    a shifting edge. LATCH or SHIFT comes before the SCK_EDGE of the same edge, so that
    `after: SCK_EDGE` names the edge before it."""
    out = []
    cs, sck, mo, mi = rec[0][1]
    edges, latched = 0, False

    def st():
        return {"frame": cs == 0, "latch_phase": latched, "value_latch_phase": edges,
                "sck_active": sck != CPOL, "value_sck_active": sck,
                "partial": edges % 16 != 0, "value_partial": edges}
    for t, (cs2, sck2, mo2, mi2) in rec[1:]:
        data = (mo2, mi2) != (mo, mi)
        if cs2 != cs and cs2 == 0:
            cs = 0
            out.append((t, "CS_FALL", st()))
            edges, latched = 0, False
        rising_cs = cs2 != cs and cs2 == 1
        if cs == 0:
            if sck2 != sck:
                lead = sck2 != CPOL
                latch = lead if CPHA == 0 else not lead
                if data and latch and not rising_cs:
                    out.append((t, "DATA", st()))
                sck = sck2
                if EDGE_FIRST:
                    out.append((t, "SCK_EDGE", st()))
                out.append((t, "LATCH" if latch else "SHIFT", st()))
                if not EDGE_FIRST:
                    out.append((t, "SCK_EDGE", st()))
                edges += 1
                latched = latch
                if data and not latch and not rising_cs:
                    out.append((t, "DATA", st()))
            elif data and not rising_cs:
                out.append((t, "DATA", st()))
        sck = sck2
        if rising_cs:
            out.append((t, "CS_RISE", st()))
            cs, latched = 1, False
        mo, mi = mo2, mi2
    return out


def counts(rec):
    return {"transfers": sum(1 for _, n, _ in events(rec) if n == "CS_RISE")}
'''


ONEWIRE_EXTRACT = '''
def events(rec):
    """rec: [(t ns, (dq,)), ...] -> [(t, event, state before it)]. Every edge is FALL or
    RISE, followed at the same time by its kind. The first low that starts less than
    PRESENCE_WINDOW ns after the rise of a reset pulse is a presence pulse (PD_FALL,
    PD_RISE); every other low is the master's (SLOT_FALL), and its rise is RST_RISE when
    the low lasted more than SLOT_LOW_MAX ns (a reset pulse), else SLOT_RISE. A record that
    begins low has no kind for its first rise."""
    out = []
    lv = rec[0][1][0]
    rst = None            # time of the last reset pulse's rise
    window = False        # after that rise, no low yet
    low, fall = None, None

    for t, (v,) in rec[1:]:
        if v == lv:
            continue
        if v == 0:
            out.append((t, "FALL", {}))
            if window and t - rst < PRESENCE_WINDOW:
                out.append((t, "PD_FALL", {}))
                low = "pd"
            else:
                out.append((t, "SLOT_FALL", {}))
                low = "slot"
            window, fall = False, t
        else:
            out.append((t, "RISE", {}))
            if low == "pd":
                out.append((t, "PD_RISE", {}))
            elif low == "slot" and t - fall > SLOT_LOW_MAX:
                out.append((t, "RST_RISE", {}))
                rst, window = t, True
            elif low == "slot":
                out.append((t, "SLOT_RISE", {}))
            low = None
        lv = v
    return out


def counts(rec):
    """Reset pulses, presence pulses and time slots (master lows that are not resets)."""
    n = {"RST_RISE": 0, "PD_FALL": 0, "SLOT_RISE": 0}
    for _, name, _ in events(rec):
        if name in n:
            n[name] += 1
    return {"resets": n["RST_RISE"], "presence": n["PD_FALL"], "slots": n["SLOT_RISE"]}
'''


UART_JUDGE = '''
def _walk(rec):
    """rec: [(t ns, (level,)), ...] -> (good frames, violations). The frame model of the
    table: a start edge, samples in the middle of each bit (half a bit, then one bit
    time), the parity bit if any, the first stop bit. After a false start the next fall
    after the rise starts a frame; after noise or a framing error the line must be high,
    then a fall starts one; after a short stop the fall that cut it starts the next frame."""
    ev = [(t, v[0]) for t, v in rec]
    out, frames = [], 0

    def level(x):
        lv = ev[0][1]
        for ti, v in ev:
            if ti > x:
                break
            lv = v
        return lv

    def edges(a, b):                    # edge times in (a, b]
        return [ti for ti, _ in ev[1:] if a < ti <= b]

    def fall_after(x):
        return next((ti for ti, v in ev[1:] if ti > x and v == 0), None)

    def high_then_fall(x):
        if level(x) == 0:
            x = next((ti for ti, v in ev[1:] if ti > x and v == 1), None)
            if x is None:
                return None
        return fall_after(x)
    t0 = fall_after(ev[0][0]) if ev[0][1] == 1 else high_then_fall(ev[0][0])
    while t0 is not None:
        mid0 = t0 + BIT / 2
        e0 = edges(t0, mid0)
        if e0:                              # high again before the middle of the start bit
            if START_GLITCH:
                out.append((START_GLITCH, "start_glitch", e0[0], 0))
            t0 = fall_after(e0[0])
            continue
        bad, ones = None, 0
        for k in range(1, N1 + 1):          # data bits, parity, the first stop bit
            tk = mid0 + k * BIT
            ek = edges(tk - BIT, tk)
            if len(ek) > 1:
                bad = (k, ek[1])
                break
            if k <= 8:
                ones += level(tk)
            elif PARITY and k == 9 and (ones + level(tk)) % 2 != PARITY_ODD and PARITY_CODE:
                out.append((PARITY_CODE, "parity", tk, 9))
        if bad:
            if NOISE:
                out.append((NOISE, "noise", bad[1], bad[0]))
            t0 = high_then_fall(bad[1])
            continue
        ts = mid0 + N1 * BIT
        if level(ts) == 0:
            if FRAMING:
                out.append((FRAMING, "framing", ts, N1))
            t0 = high_then_fall(ts)
            continue
        f = fall_after(ts)
        if f is not None and f <= ts + STOP_WINDOW * BIT:
            if STOP_CODE:
                out.append((STOP_CODE, "stop", f, N1 + STOPS - 1))
            t0 = f
        else:
            frames += 1
            t0 = fall_after(ts + STOP_WINDOW * BIT)
    return frames, out


def judge(rec):
    """Violations (code, rule, time ns, bit at the sample point) in time order."""
    return _walk(rec)[1]


def counts(rec):
    return {"frames": _walk(rec)[0]}
'''


def gen_cocotb(t):
    p = t["protocol"]
    L = head(t, "cocotb 판정기")
    L += ["", f"TABLE = {t['table']!r}", f"TABLE_SHA256 = {t['_sha']!r}"]
    L += rules_doc(t)
    if p == "i2c":
        L += [f"PINS = ({t['pins']['scl']}, {t['pins']['sda']})   # scl, sda"]
        L += I2C_EXTRACT.splitlines()
        L += [""]
        L += stream_judge(t, None, None)
    elif p == "spi":
        f = t["frame"]
        L += [f"PINS = ({f['cs']}, {f['sck']}, {f['mosi']}, {f['miso']})   # cs, sck, mosi, miso",
              f"CPOL, CPHA = {f['cpol']}, {f['cpha']}",
              f"EDGE_FIRST = {MUTANT == 'py_edge_order'}"]
        L += SPI_EXTRACT.splitlines()
        L += [""]
        L += stream_judge(t, None, None)
    elif p == "onewire":
        f = t["frame"]
        L += [f"PINS = ({f['pin']},)   # dq",
              f"SLOT_LOW_MAX = {f['slot_low_max_ns']}       # ns: a longer master low is a reset pulse",
              f"PRESENCE_WINDOW = {f['presence_window_ns']}   # ns after a reset pulse's rise"]
        L += ONEWIRE_EXTRACT.splitlines()
        L += [""]
        L += stream_judge(t, None, None)
    else:
        f = t["frame"]
        R = {r["kind"]: r for r in t["rules"]}
        par = f["parity"]
        odd = 1 if par == "odd" else 0
        if MUTANT == "cocotb_parity_sense" and par != "none":
            odd ^= 1
        L += [f"PINS = ({f['pin']},)",
              f"BIT = {1e9 / f['baud']!r}             # ns, {f['baud']} bit/s",
              f"PARITY = {par != 'none'}",
              f"PARITY_ODD = {odd}                  # {par}",
              f"STOPS = {f['stop_bits']}",
              f"N1 = {9 + (par != 'none')}                         # sample index of the first stop bit",
              f"STOP_WINDOW = {R['stop']['bits'] if 'stop' in R else 0}           # bits after the first stop sample"]
        for k, name in (("framing", "FRAMING"), ("stop", "STOP_CODE"), ("start_glitch", "START_GLITCH"),
                        ("noise", "NOISE"), ("parity", "PARITY_CODE")):
            L.append(f"{name} = {R[k]['code'] if k in R else 0}" + (f"   # {R[k]['src']}" if k in R else ""))
        L += UART_JUDGE.splitlines()
    return "\n".join(L) + "\n"


# ============================================================================ sigrok judge
SIGROK_PRELUDE = '''
import bisect
import json
import os
import re
import subprocess
import sys

SIGROK = os.environ.get("SIGROK_CLI", "sigrok-cli")


def read_vcd(path):
    """1-bit wires p0..p7 of a VCD: (unit ns, {pin: [(sample, level), ...]}, last sample).
    A sample is one VCD time step from the first time stamp, as sigrok numbers them."""
    ids, unit, t, first, ch = {}, 1.0, 0, None, {}
    with open(path) as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "$timescale":
                m = re.search(r"(\\d+)\\s*(ns|us|ps)", line)
                unit = int(m.group(1)) * {"ns": 1, "us": 1000, "ps": 0.001}[m.group(2)]
            elif w[0] == "$var" and w[4].startswith("p"):
                ids[w[3]] = int(w[4][1:])
            elif w[0][0] == "#":
                t = int(w[0][1:])
                if first is None:
                    first = t
            elif w[0][0] in "01" and w[0][1:] in ids:
                p = ids[w[0][1:]]
                lv = int(w[0][0])
                s = ch.setdefault(p, [])
                if not s or s[-1][1] != lv:
                    s.append((t - first, lv))
    return unit, ch, t - (first or 0)


def changes(ch, pin):
    """(rises, falls) sample lists of one pin (the first entry is the initial level)."""
    seq = ch.get(pin, [(0, 1)])
    return [s for s, v in seq[1:] if v == 1], [s for s, v in seq[1:] if v == 0]


def level_at(ch, pin, s):
    seq = ch.get(pin, [(0, 1)])
    i = bisect.bisect_right([x for x, _ in seq], s) - 1
    return seq[max(i, 0)][1]


def decode(vcd, pd, ann):
    """sigrok-cli annotations [(start sample, end sample, text)] of decoder stack pd."""
    cmd = [SIGROK, "-i", vcd, "-I", "vcd", "-P", pd, "-A", ann, "--protocol-decoder-samplenum"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"sigrok-cli failed: {r.stderr.strip()}")
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"(\\d+)-(\\d+) \\S+: (.*)", line)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), m.group(3).strip()))
    return out


def latest(arr, key):
    """Index into arr (sorted keys) of the last element < key, or None."""
    i = bisect.bisect_left(arr, key) - 1
    return arr[i] if i >= 0 else None
'''

SIGROK_MAIN = '''

def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} file.vcd")
    v, c = judge(sys.argv[1])
    print(json.dumps({"table": TABLE, "violations": v, "counts": c}))


if __name__ == "__main__":
    main()
'''

SIGROK_I2C = '''
def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of SCL/SDA.
    START, repeated START and STOP are those of sigrok's i2c decoder, and those it does not
    look for are added from the VCD: libsigrokdecode 0.5.3 i2c/pd.py waits only for an SCL
    rise while it collects an address byte and the acknowledge bit (states FIND ADDRESS and
    FIND ACK), so a START or STOP there is not reported (docs/spec_tables.md, found by this
    cross-check). The SCL falls, the SDA changes in a LOW and the pulses of a byte come from
    the VCD; the decoder's ACK/NACK give the byte count it sees."""
    unit, ch, end = read_vcd(vcd)
    scl, sda = PINS
    ann = decode(vcd, f"i2c:scl=p{scl}:sda=p{sda}", "i2c=start:repeat-start:stop:ack:nack:bit")
    rises, falls = changes(ch, scl)
    rise_s, fall_s = set(rises), set(falls)
    sda_seq = ch.get(sda, [(0, 1)])
    dec = {s: {"Start": "START", "Start repeat": "SR", "Stop": "STOP"}[x]
           for s, _, x in ann if x in ("Start", "Start repeat", "Stop")}
    acks = sorted(s for s, _, x in ann if x in ("ACK", "NACK"))
    RANK = {"SCL_FALL": 0, "SDA_LOW": 1, "SCL_RISE": 2, "SDA_HIGH": 3, "START": 4, "SR": 4, "STOP": 4}
    keys = {k: [] for k in RANK}
    for s in rises:
        keys["SCL_RISE"].append((s, RANK["SCL_RISE"]))
    for s in falls:
        keys["SCL_FALL"].append((s, RANK["SCL_FALL"]))
    busy, added, cond = False, 0, []
    for s, lv in sda_seq[1:]:
        if s not in rise_s and s not in fall_s and level_at(ch, scl, s) == 1:
            n = "STOP" if lv else ("SR" if busy else "START")
            if s not in dec:
                added += 1
            cond.append((s, n))
            keys["SDA_HIGH"].append((s, RANK["SDA_HIGH"]))
            keys[n].append((s, RANK[n]))
            busy = not lv
        else:
            keys["SDA_LOW"].append((s, RANK["SDA_LOW"]))
    for k in keys:
        keys[k].sort()
    busy_iv, b0 = [], None
    for s, n in cond:
        if n in ("START", "SR") and b0 is None:
            b0 = s
        elif n == "STOP" and b0 is not None:
            busy_iv.append((b0, s))
            b0 = None
    if b0 is not None:
        busy_iv.append((b0, end + 1))

    def busy_at(key):
        """Between a START (or Sr) and the STOP after it, the STOP itself included."""
        return any((a, RANK["START"]) < key <= (b, RANK["STOP"]) for a, b in busy_iv)

    def pulses(key):
        """SCL falls since the byte began (the first fall after the START or Sr, then every
        ninth); None before that first fall."""
        st = latest(sorted(keys["START"] + keys["SR"]), key)
        if st is None:
            return None
        fl = [f for f in keys["SCL_FALL"] if st < f < key]
        if not fl:
            return None
        return (len(fl) - 1) % 9

    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
            if when == "busy" and not busy_at(key):
                continue
            f = latest(fr, key)
            if f is None:
                continue
            if any((latest(keys[a], key) or (-1, 0)) > f for a in after) and not MUT_AFTER:
                continue
            if any((latest(keys[u], key) or (-1, 0)) > f for u in unless):
                continue
            d = (key[0] - f[0]) * unit
            if (d < ns) if (kind == "min" or MUT_MAX) else (d > ns):
                out.append((code, rid, key[0] * unit, d, key))
    for r in ORDER_RULES:
        code, rid, events, forbid = r
        for e in events:
            for key in keys[e]:
                p = pulses(key)
                if forbid == "in_byte" and busy_at(key) and p is not None and 1 <= p <= 8:
                    out.append((code, rid, key[0] * unit, p, key))
    for r in COUNT_RULES:
        code, rid, event, mx, reset = r
        rs = sorted(k for e in reset for k in keys[e])
        ks = keys[event]
        for i, key in enumerate(ks):
            z = latest(rs, key)
            n = sum(1 for k in ks[:i + 1] if z is None or k > z)
            if n > mx:
                out.append((code, rid, key[0] * unit, n, key))
    out.sort(key=lambda x: x[4])
    n_bytes = 0
    for a, b in busy_iv:
        st = [k for k in keys["SCL_FALL"] if (a, 0) < k < (b, RANK["STOP"])]
        n_bytes += max(0, len(st) - 1) // 9
    return [list(x[:4]) for x in out], {"bytes": n_bytes, "starts": len(keys["START"]) + len(keys["SR"]),
                                         "decoder_bytes": len(acks), "conditions_added": added}
'''


def sigrok_rule_tables(t):
    L = ["TIME_RULES = ["]
    for r in t["rules"]:
        if r["kind"] in ("min", "max"):
            L.append(f"    ({r['code']}, {r['id']!r}, {r['kind']!r}, {r['ns']}, {tuple(lst(r['from']))!r}, "
                     f"{r['to']!r}, {r.get('when')!r}, {tuple(lst(r.get('after')))!r}, "
                     f"{tuple(lst(r.get('unless')))!r}),   # {r['src']}")
    L.append("]")
    L.append("ORDER_RULES = [")
    for r in t["rules"]:
        if r["kind"] == "order":
            L.append(f"    ({r['code']}, {r['id']!r}, {tuple(lst(r['events']))!r}, {r['forbid']!r}),   # {r['src']}")
    L.append("]")
    L.append("COUNT_RULES = [")
    for r in t["rules"]:
        if r["kind"] == "count":
            L.append(f"    ({r['code']}, {r['id']!r}, {r['event']!r}, {r['max']}, {tuple(lst(r['reset']))!r}),   # {r['src']}")
    L.append("]")
    L.append(f"MUT_AFTER = {MUTANT == 'sigrok_after_ignored'}")
    L.append(f"MUT_MAX = {MUTANT == 'sigrok_max_as_min'}")
    return L


def gen_sigrok(t):
    p = t["protocol"]
    L = ["#!/usr/bin/env python3"] + head(t, "sigrok 판정기")
    L += SIGROK_PRELUDE.splitlines()
    L += ["", f"TABLE = {t['table']!r}", f"TABLE_SHA256 = {t['_sha']!r}"]
    if p == "i2c":
        L += [f"PINS = ({t['pins']['scl']}, {t['pins']['sda']})   # scl, sda"]
        L += sigrok_rule_tables(t)
        L += SIGROK_I2C.splitlines()
    elif p == "spi":
        f = t["frame"]
        cpha = f["cpha"] ^ (1 if MUTANT == "sigrok_cpha" else 0)
        L += [f"PINS = ({f['cs']}, {f['sck']}, {f['mosi']}, {f['miso']})   # cs, sck, mosi, miso",
              f"CPOL, CPHA = {f['cpol']}, {cpha}",
              f"EDGE_FIRST = {MUTANT == 'py_edge_order'}"]
        L += sigrok_rule_tables(t)
        L += SIGROK_SPI.splitlines()
    elif p == "onewire":
        f = t["frame"]
        L += [f"PIN = {f['pin']}   # dq",
              f"SLOT_LOW_MAX = {f['slot_low_max_ns']}       # ns: a longer master low is a reset pulse",
              f"PRESENCE_WINDOW = {f['presence_window_ns']}   # ns after a reset pulse's rise"]
        L += sigrok_rule_tables(t)
        L += SIGROK_ONEWIRE.splitlines()
    else:
        f = t["frame"]
        R = {r["kind"]: r for r in t["rules"]}
        L += [f"PIN = {f['pin']}", f"BAUD = {f['baud']}", f"PARITY = {f['parity']!r}",
              f"STOPS = {f['stop_bits']}", f"N1 = {9 + (f['parity'] != 'none')}",
              f"STOP_WINDOW = {R['stop']['bits'] if 'stop' in R else 0}"]
        for k, name in (("framing", "FRAMING"), ("stop", "STOP_CODE"), ("start_glitch", "START_GLITCH"),
                        ("noise", "NOISE"), ("parity", "PARITY_CODE")):
            L.append(f"{name} = {R[k]['code'] if k in R else 0}" + (f"   # {R[k]['src']}" if k in R else ""))
        L += SIGROK_UART.splitlines()
    L += SIGROK_MAIN.splitlines()
    return "\n".join(L) + "\n"

SIGROK_SPI = '''
def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of SS, SCK, MOSI and
    MISO. The latching edges are where sigrok's spi decoder (told CPOL and CPHA) sampled
    a bit; SS changes, the other SCK edges and the data changes come from the VCD."""
    unit, ch, end = read_vcd(vcd)
    cs, sck, mosi, miso = PINS
    ann = decode(vcd, f"spi:cs=p{cs}:clk=p{sck}:mosi=p{mosi}:miso=p{miso}:cpol={CPOL}:cpha={CPHA}",
                 "spi=mosi-bits:mosi-data:warnings")
    latch_s = sorted({s for s, _, x in ann if x in ("0", "1")})
    cs_r, cs_f = changes(ch, cs)
    k_r, k_f = changes(ch, sck)
    sck_all = sorted(k_r + k_f)
    data = sorted({s for p in (mosi, miso) for s, _ in ch.get(p, [(0, 1)])[1:]})

    def in_frame(s):                       # SS low just after sample s
        return level_at(ch, cs, s) == 0

    # ranks within one sample: SS fall, data before a latching edge, the edge, data after
    # a shifting edge, SS rise
    RANK = {"CS_FALL": 0, "DATA_L": 1, "LATCH": 2, "SHIFT": 2, "SCK_EDGE": 3, "DATA_S": 4, "CS_RISE": 5}
    if EDGE_FIRST:
        RANK.update({"SCK_EDGE": 2, "LATCH": 3, "SHIFT": 3})
    keys = {k: [] for k in ("CS_FALL", "CS_RISE", "SCK_EDGE", "LATCH", "SHIFT", "DATA")}
    for s in cs_f:
        keys["CS_FALL"].append((s, RANK["CS_FALL"]))
    for s in cs_r:
        keys["CS_RISE"].append((s, RANK["CS_RISE"]))
    latch_set = set(latch_s)
    for s in sck_all:
        if level_at(ch, cs, s) == 0 and s not in cs_r:
            keys["SCK_EDGE"].append((s, RANK["SCK_EDGE"]))
            keys["LATCH" if s in latch_set else "SHIFT"].append((s, RANK["LATCH"]))
    sck_set = set(sck_all)
    for s in data:
        if level_at(ch, cs, s) == 0 and s not in cs_r:
            r = RANK["DATA_L"] if s in latch_set else (RANK["DATA_S"] if s in sck_set else RANK["DATA_L"])
            keys["DATA"].append((s, r))
    for k in keys:
        keys[k].sort()

    def frame_of(key):
        """(SS fall, SS rise) keys around key, or None."""
        f = latest(keys["CS_FALL"], (key[0], key[1] + 1))
        if f is None:
            return None
        r = latest(keys["CS_RISE"], key)
        if r is not None and r > f:
            return None
        return f

    def edges_in(f, key):
        return sum(1 for k in keys["SCK_EDGE"] if f < k < key)

    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
            if when == "frame" and frame_of(key) is None:
                continue
            f = latest(fr, key)
            if f is None:
                continue
            if any((latest(keys[a], key) or (-1, 0)) > f for a in after) and not MUT_AFTER:
                continue
            if any((latest(keys[u], key) or (-1, 0)) > f for u in unless):
                continue
            d = (key[0] - f[0]) * unit
            if (d < ns) if (kind == "min" or MUT_MAX) else (d > ns):
                out.append((code, rid, key[0] * unit, d, key))
    for r in ORDER_RULES:
        code, rid, events, forbid = r
        for e in events:
            for key in keys[e]:
                if forbid == "latch_phase":
                    last_edge = latest(keys["SCK_EDGE"], key)
                    f = frame_of(key)
                    if f is not None and last_edge is not None and last_edge > f and \\
                            last_edge[0] in latch_set:
                        out.append((code, rid, key[0] * unit, edges_in(f, key), key))
                elif forbid == "sck_active":
                    lv = level_at(ch, sck, key[0])
                    if lv != CPOL:
                        out.append((code, rid, key[0] * unit, lv, key))
                elif forbid == "partial":
                    f = latest(keys["CS_FALL"], key)
                    n = edges_in(f, key) if f is not None else 0
                    words = sum(1 for s, _, x in ann if x not in ("0", "1") and f is not None
                                and f[0] <= s <= key[0] and re.fullmatch(r"[0-9A-F]{2}", x))
                    if n != 16 * words:
                        out.append((code, rid, key[0] * unit, n, key))
    out.sort(key=lambda x: x[4])
    return [list(x[:4]) for x in out], {"transfers": len(keys["CS_RISE"])}
'''

SIGROK_UART = '''
def segment(vcd, ch, start, path, end):
    """The VCD from sample `start` to `end` (the levels at start, the later changes, and a
    last time stamp: without it the decoder stops before the last frame)."""
    with open(vcd) as f:
        hdr = []
        for line in f:
            hdr.append(line)
            if line.startswith("$enddefinitions"):
                break
    ids = {}
    for line in hdr:
        w = line.split()
        if w and w[0] == "$var":
            ids[int(w[4][1:])] = w[3]
    ev = sorted((s, p, v) for p, seq in ch.items() for s, v in seq if s > start)
    with open(path, "w") as f:
        f.writelines(hdr)
        f.write(f"#{start}\\n")
        for p, i in ids.items():
            f.write(f"{level_at(ch, p, start)}{i}\\n")
        for s, p, v in ev:
            f.write(f"#{s}\\n{v}{ids[p]}\\n")
        f.write(f"#{end}\\n")


def judge(vcd):
    """Violations [(code, rule, time ns, bit)] and counts from a VCD of one UART line.
    The frames, their sample points (an annotation starts half a bit, rounded down, before
    the point: uart/pd.py putg), parity errors and framing errors are sigrok's uart
    decoder's; the edges between sample points and in the stop window come from the VCD.
    The decoder has no notion of noise and finishes a noisy frame; where the table's
    receiver starts over (the first fall once the line is high after the noise), the
    decoder is run again on the VCD from there (docs/spec_tables.md, found by this
    cross-check)."""
    unit, ch, end = read_vcd(vcd)
    seq = ch.get(PIN, [(0, 1)])
    edges = [s for s, _ in seq[1:]]
    falls = [s for s, v in seq[1:] if v == 0]
    rises = [s for s, v in seq[1:] if v == 1]
    bitw = 1e9 / BAUD / unit                     # samples per bit
    half = int(bitw / 2)
    pd = f"uart:rx=p{PIN}:baudrate={BAUD}:data_bits=8:parity={PARITY}:stop_bits={STOPS}"
    A = "uart=rx-start:rx-data-bits:rx-parity-ok:rx-parity-err:rx-stop:rx-warnings"

    def annotate(start):
        if start <= 0:
            a = decode(vcd, pd, A)
        else:
            tmp = vcd + f".from{start}.vcd"
            segment(vcd, ch, start, tmp, end)
            a = [(x + start, y + start, z) for x, y, z in decode(tmp, pd, A)]
            os.remove(tmp)
        a.sort(key=lambda v: (v[0], v[1]))
        pts = lambda name: sorted(v[0] + half for v in a if v[2] == name)
        stops, fe = pts("Stop bit"), pts("Frame error")
        st = sorted(pts("Start bit") + [x for x in fe if x not in stops])
        return a, stops, fe, st

    def high_then_fall(x):
        if level_at(ch, PIN, x) == 0:
            x = next((r for r in rises if r > x), None)
            if x is None:
                return None
        return next((f for f in falls if f > x), None)
    ann, stops, fe, starts = annotate(0)
    out, frames, pos, runs = [], 0, -1, 1
    while True:
        left = [s for s in starts if s > pos]
        if not left:
            break
        s0 = left[0]
        pos = s0
        nxt = left[1] if len(left) > 1 else end + 1
        f0 = latest(falls, s0 + 1)                   # the start edge
        if f0 is None:
            continue
        e0 = [e for e in edges if f0 < e <= s0]
        if e0:                                       # high again before the middle
            if START_GLITCH:
                out.append((START_GLITCH, "start_glitch", e0[0] * unit, 0))
            continue
        pt = lambda v: v[0] + half
        bits = sorted(pt(v) for v in ann if v[2] in ("0", "1") and s0 < pt(v) < nxt)
        par = sorted(pt(v) for v in ann if v[2] in ("Parity bit", "Parity error") and s0 < pt(v) < nxt)
        stp = [x for x in stops if s0 < x < nxt][:1]
        pts = [s0] + bits + par + stp
        noise = None
        for k in range(1, len(pts)):
            between = [e for e in edges if pts[k - 1] < e <= pts[k]]
            if len(between) > 1:
                noise = (k, between[1])
                break
        if noise:
            if NOISE:
                out.append((NOISE, "noise", noise[1] * unit, noise[0]))
            r = high_then_fall(noise[1])
            if r is None:
                break
            if not any(latest(falls, s + 1) == r for s in starts if s > r):
                ann, stops, fe, starts = annotate(r - 1)
                runs += 1
            pos = r - 1
            continue
        if PARITY_CODE and any(v[2] == "Parity error" and s0 < pt(v) < nxt for v in ann):
            out.append((PARITY_CODE, "parity", par[0] * unit, 9))
        if not stp:
            continue
        ts = stp[0]
        if ts in fe:
            if FRAMING:
                out.append((FRAMING, "framing", ts * unit, N1))
            continue
        f = next((x for x in falls if x > ts), None)
        if f is not None and f <= ts + STOP_WINDOW * bitw:
            if STOP_CODE:
                out.append((STOP_CODE, "stop", f * unit, N1 + STOPS - 1))
        else:
            frames += 1
    out.sort(key=lambda v: v[2])
    return out, {"frames": frames, "decoder_runs": runs}
'''

SIGROK_ONEWIRE = '''
def judge(vcd):
    """Violations [(code, rule, time ns, value)] and counts from a VCD of DQ. The reset
    and presence pulses are those of sigrok's onewire_link decoder ("Reset", matched by the
    fall at the start of its annotation; "Presence: true", or "Slave presence detected" when
    a low comes before the end of the decoder's presence window, by the reset pulse's rise at
    the start of its annotation, or the presence pulse's own rise when that pulse outlasts
    the decoder's RSTH minimum: onewire_link's pd.py starts it at its "rise" mark), plus
    those the decoder does not report, found in the VCD with the table's
    classification (every master low longer than SLOT_LOW_MAX is a reset pulse, the first
    low that starts within PRESENCE_WINDOW of its rise the presence pulse): the decoder
    works with fixed standard-speed windows of its own, which need not be the table's, for
    example for a reset pulse too short or a presence pulse too late. Every fall and rise
    and every time comes from the VCD. The counts say how many pulses the decoder gave and
    how many were added; "decoder_only" counts decoder resets and presence pulses that the
    table classifies otherwise, "decoder_bits" the decoder's "Bit: 0" and "Bit: 1". The
    annotation texts are those tools/sigrok_judge.py reads from the same decoder
    (docs/sigrok.md, 1-Wire case); where the presence annotation starts was read from the
    decoder's source after the first run with sigrok-cli 0.7.2 (docs/spec_tables.md)."""
    unit, ch, end = read_vcd(vcd)
    seq = ch.get(PIN, [(0, 1)])
    ann = decode(vcd, f"onewire_link:owr=p{PIN}", "onewire_link")
    d_rst = [s for s, _, x in ann if x == "Reset"]
    d_pd = [s for s, _, x in ann
            if x.startswith("Presence: true") or x.startswith("Slave presence detected")]

    def near(s, xs):
        return any(abs(s - x) <= 1 for x in xs)

    smax, win = SLOT_LOW_MAX / unit, PRESENCE_WINDOW / unit
    # ranks within one sample: the edge, then its kind
    RANK = {"FALL": 0, "RISE": 0, "SLOT_FALL": 1, "PD_FALL": 1, "SLOT_RISE": 1, "RST_RISE": 1, "PD_RISE": 1}
    keys = {k: [] for k in RANK}
    c = {"resets": 0, "presence": 0, "slots": 0, "decoder_resets": 0, "added_resets": 0,
         "decoder_presence": 0, "added_presence": 0, "decoder_only": 0,
         "decoder_bits": sum(1 for _, _, x in ann if x.startswith("Bit: "))}
    rst, window, low, fall = None, False, None, None
    rst_falls, pd_marks = [], []
    for s, v in seq[1:]:
        if v == 0:
            keys["FALL"].append((s, 0))
            if window and (near(rst, d_pd) or s - rst < win):
                keys["PD_FALL"].append((s, 1))
                low = "pd"
                c["presence"] += 1
            else:
                keys["SLOT_FALL"].append((s, 1))
                low = "slot"
            window, fall = False, s
        else:
            keys["RISE"].append((s, 0))
            if low == "pd":
                keys["PD_RISE"].append((s, 1))
                pd_marks += [rst, s]
                c["decoder_presence" if near(rst, d_pd) or near(s, d_pd) else "added_presence"] += 1
            elif low == "slot" and (near(fall, d_rst) or s - fall > smax):
                keys["RST_RISE"].append((s, 1))
                rst, window = s, True
                rst_falls.append(fall)
                c["resets"] += 1
                c["decoder_resets" if near(fall, d_rst) else "added_resets"] += 1
            elif low == "slot":
                keys["SLOT_RISE"].append((s, 1))
                c["slots"] += 1
            low = None
    c["decoder_only"] = (sum(1 for x in d_rst if not near(x, rst_falls))
                         + sum(1 for x in d_pd if not near(x, pd_marks)))
    out = []
    for r in TIME_RULES:
        code, rid, kind, ns, frm, to, when, after, unless = r
        fr = sorted(k for e in frm for k in keys[e])
        for key in keys[to]:
            f = latest(fr, key)
            if f is None:
                continue
            if any((latest(keys[a], key) or (-1, 0)) > f for a in after) and not MUT_AFTER:
                continue
            if any((latest(keys[u], key) or (-1, 0)) > f for u in unless):
                continue
            d = (key[0] - f[0]) * unit
            if (d < ns) if (kind == "min" or MUT_MAX) else (d > ns):
                out.append((code, rid, key[0] * unit, d, key))
    for r in COUNT_RULES:
        code, rid, event, mx, reset = r
        rs = sorted(k for e in reset for k in keys[e])
        ks = keys[event]
        for i, key in enumerate(ks):
            z = latest(rs, key)
            n = sum(1 for k in ks[:i + 1] if z is None or k > z)
            if n > mx:
                out.append((code, rid, key[0] * unit, n, key))
    out.sort(key=lambda x: x[4])
    return [list(x[:4]) for x in out], c
'''


# ============================================================================ witness
GUARD = FW.POLL + 2      # ticks a witness time can be off: the poll and the synchroniser
FROM_ENTRY = {"i2c": {"SCL_FALL": "SCL_FALL", "SCL_RISE": "SCL_RISE", "START": "SDA_HIGH",
                      "SR": "SDA_HIGH", "STOP": "SDA_HIGH", "SDA_HIGH": "SDA_HIGH"},
              "spi": {"CS_FALL": "CS", "CS_RISE": "CS", "SCK_EDGE": "LATCH"}}


def fw_select(t):
    """[(rule, check)] the witness template knows, and {rule id: reason} for the others."""
    p = t["protocol"]
    known, skipped = [], {}
    for r in t["rules"]:
        if p == "uart":
            known.append((r, r["kind"]))
            continue
        shapes = {"i2c": FW.I2C_SHAPES, "spi": FW.SPI_SHAPES, "onewire": FW.ONEWIRE_SHAPES}[p]
        name = shapes.get(FW.sig(r))
        if name is None:
            skipped[r["id"]] = "the witness template has no check of this shape"
        else:
            known.append((r, name))
    return known, skipped


def build_fw(t, rules):
    p = t["protocol"]
    fn = {"i2c": FW.i2c_witness, "uart": FW.uart_witness, "spi": FW.spi_witness,
          "onewire": FW.onewire_witness}[p]
    return fn(t, rules)


def ow_fit(t, rules, skipped):
    """The 1-Wire rules the witness can show violated, its text and meta with the gaps.
    tLOW1 and tREC (OW_SHORT) are timed in the short window after an edge: their
    thresholds, less the guard, must leave room for an interval of OW_SHORT_MIN ticks. The
    others are timed in the long phase, which starts when the witness has handled the edge
    that opens the interval: a threshold, less the guard, below that handling time (no
    report) cannot be shown violated."""
    text, meta = build_fw(t, rules)
    g = FW.ow_gaps(text)
    keep = []
    for r, name in rules:
        thr = FW.ow_ticks(r)
        if name in FW.OW_SHORT:
            if thr - GUARD < FW.OW_SHORT_MIN or thr + 8 > FW.OW_SP_MAX:
                skipped[r["id"]] = (f"{thr} ticks: the short window times intervals of {FW.OW_SHORT_MIN} "
                                    f"to {FW.OW_SP_MAX} ticks, with the guard of {GUARD}")
                continue
        else:
            edge = FW.OW_FROM[name]
            need = g["gaps"][edge][0]
            if thr - GUARD < need:
                skipped[r["id"]] = (f"{thr} ticks: the witness needs {need} ticks after a {edge.lower()} "
                                    f"to measure it")
                continue
        keep.append((r, name))
    if not keep:
        raise SpecError(f"{t['table']}: the witness cannot judge any rule ({skipped})")
    if len(keep) != len(rules):
        text, meta = build_fw(t, keep)
        g = FW.ow_gaps(text)
    meta.update(g)
    return keep, text, meta


def gen_fw(t):
    """(text, meta): the witness for the rules the template knows and can judge at this
    speed. A min rule whose threshold, less the guard, is shorter than the witness takes to
    handle its `from` event cannot be shown violated on the chip and is left out; so is a
    max rule shorter than the handling of its `from` event (every legal value would read
    long). The table is refused when the witness cannot follow its legal traffic at all."""
    p = t["protocol"]
    rules, skipped = fw_select(t)
    if not rules:
        raise SpecError(f"{t['table']}: no rule the witness template knows")
    text, meta = build_fw(t, rules)
    if p == "onewire":
        rules, text, meta = ow_fit(t, rules, skipped)
    elif p != "uart":
        g = FW.gaps(text, meta)
        keep = []
        for r, name in rules:
            if r["kind"] in ("min", "max") and name not in ("sudat",):
                frm = lst(r["from"])
                ent = [FROM_ENTRY[p].get(e) for e in frm]
                if p == "spi" and frm == ["DATA"]:
                    ent = ["DATA"]
                need = max(g[e][0] for e in ent if e)
                if name == "period":            # a HIGH and a LOW: two edges to handle
                    need = g["SCL_RISE"][0] + g["SCL_FALL"][0]
                thr = FW.ticks_min(r["ns"]) if r["kind"] == "min" else FW.ticks_max(r["ns"])
                if thr - GUARD < need:
                    skipped[r["id"]] = (f"{thr} ticks: the witness needs {need} ticks after {'/'.join(frm)} "
                                        f"to measure it")
                    continue
            keep.append((r, name))
        if not keep:
            raise SpecError(f"{t['table']}: the witness cannot judge any rule at this speed ({skipped})")
        if len(keep) != len(rules):
            text, meta = build_fw(t, keep)
            g = FW.gaps(text, meta)
        rules = keep
        meta["gaps"] = g
    words, labels = FW.assemble(text)
    if skipped:
        note = "; Not checked by this witness (the cocotb and sigrok judges check them):\n"
        note += "".join(f";   {k}: {v}\n" for k, v in skipped.items())
        lines = text.split("\n")
        i = next(k for k, ln in enumerate(lines) if ln.startswith(".equ"))
        text = "\n".join(lines[:i]) + "\n" + note + "\n".join(lines[i:])
    meta.update({"table": t["table"], "sha256": t["_sha"], "words": len(words),
                 "hart1": labels["hart1"], "rules": [r["id"] for r, _ in rules],
                 "skipped": skipped, "codes": {r["id"]: r["code"] for r, _ in rules}})
    if p == "uart":
        meta["gaps"] = {}
    return text, meta


# ============================================================================ files
def out_paths(t):
    n = t["table"]
    return {"fw": os.path.join(ROOT, "firmware", "gen", f"witness_{n}.pe"),
            "meta": os.path.join(ROOT, "firmware", "gen", f"witness_{n}.json"),
            "cocotb": os.path.join(ROOT, "test", "judges", f"{n}.py"),
            "sigrok": os.path.join(ROOT, "tools", "judges", f"sigrok_{n}.py")}


def generate_all(t):
    """{kind: text} for the files of one table; a table without a witness gets none."""
    files = {"cocotb": gen_cocotb(t), "sigrok": gen_sigrok(t)}
    try:
        text, meta = gen_fw(t)
        files["fw"] = text
        files["meta"] = json.dumps(meta, indent=1, sort_keys=True) + "\n"
    except (SpecError, FW.FwError) as e:
        files["no_fw"] = str(e)
    return files


def tables():
    d = os.path.join(ROOT, "spec")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fw", "cocotb", "sigrok", "all", "check", "info"])
    ap.add_argument("spec", nargs="*")
    ap.add_argument("-o", "--output")
    ap.add_argument("--only", help="fw: comma-separated rule ids to keep (the others are left out)")
    a = ap.parse_args()
    if a.cmd in ("fw", "cocotb", "sigrok"):
        t = load(a.spec[0])
        if a.only:
            keep = a.only.split(",")
            t["rules"] = [r for r in t["rules"] if r["id"] in keep]
        if a.cmd == "fw":
            text, meta = gen_fw(t)
            if a.output:
                with open(os.path.splitext(a.output)[0] + ".json", "w") as f:
                    f.write(json.dumps(meta, indent=1, sort_keys=True) + "\n")
        else:
            text = gen_cocotb(t) if a.cmd == "cocotb" else gen_sigrok(t)
        if a.output:
            with open(a.output, "w", encoding="utf8") as f:
                f.write(text)
        else:
            sys.stdout.write(text)
        return
    paths = [p for p in (a.spec or tables())]
    bad = 0
    for p in paths:
        t = load(p)
        files = generate_all(t)
        op = out_paths(t)
        if a.cmd == "info":
            print(f"{t['table']}: {len(t['rules'])} rules")
            if "no_fw" in files:
                print(f"  witness: none ({files['no_fw']})")
            else:
                m = json.loads(files["meta"])
                print(f"  witness: {m['words']} words, checks {', '.join(m['rules'])}")
                for k, v in m["skipped"].items():
                    print(f"    not {k}: {v}")
                for k, v in m.get("gaps", {}).items():
                    print(f"    gap after {k}: {v} ticks (0, 1, 2 reports)")
                if "short" in m:
                    print(f"    short window: an interval of {m['short'][0]} to {m['short'][1]} ticks after an edge "
                          f"caught in the long phase is timed at once")
                for k, v in m.get("gaps_short", {}).items():
                    print(f"    gap after a {k} that ended a short interval: {v} ticks (0 to 3 reports on the two edges)")
            continue
        for kind, text in files.items():
            if kind == "no_fw":
                print(f"{t['table']}: no witness: {text}")
                continue
            path = op[kind]
            if a.cmd == "all":
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf8") as f:
                    f.write(text)
                if kind == "sigrok":
                    os.chmod(path, 0o755)
            else:
                try:
                    old = open(path, encoding="utf8").read()
                except OSError:
                    old = None
                if old != text:
                    print(f"{os.path.relpath(path, ROOT)}: differs from {t['_path']}")
                    bad += 1
        if a.cmd == "all":
            print(f"{t['table']}: " + ", ".join(os.path.relpath(op[k], ROOT) for k in files if k in op))
    if a.cmd == "check":
        print(f"check: {len(paths)} tables, {bad} files out of date")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
