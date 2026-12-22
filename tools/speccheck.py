#!/usr/bin/env python3
# 같은 파형에 대한 세 판정기(칩 위 witness, cocotb, sigrok)의 판정을 사건 단위로 대조하고 표로 보고하는 교차 검증 도구
# SPDX-License-Identifier: Apache-2.0
"""Cross-check of the three judges generated from one table (docs/spec_tables.md).

  speccheck.py offline [TABLE ...] [--n N] [--seed S]
        generate waveforms, judge them with the cocotb and the sigrok judge without a
        simulation (the generated edges are the record); a quick check of the two
  speccheck.py records RUN_DIR [...]
        the records written by test/test_spec.py (spec_<table>.jsonl): the sigrok judge on
        the same pins, three-way comparison, per table and per rule
  speccheck.py mutants RUN_DIR [...]
        regenerate the cocotb and sigrok judges with each planted generator bug
        (SPECGEN_MUTANT) and judge the same records again: a bug must split the judges

Comparison, per waveform. The cocotb and the sigrok judge both see exact edge times:
their violations must match one to one in order (the same code and rule, times within
10 ns, values within 10 ns or equal). The witness reports (code, value) pairs in its log
and counts per code: its counters must equal the cocotb judge's count per code, and its
log the cocotb judge's last eight violations, compared group by group (violations of the
same moment in any order), values within the witness's tolerance.
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import specgen  # noqa: E402
import specwave  # noqa: E402

TICK = 40
# times of a violation: exact for I2C and SPI (both judges place an event on an edge);
# a UART sample point is a fraction of a bit from the start edge in the cocotb judge and a
# whole sample (10 ns) in sigrok's decoder
TOL = {"i2c": 10, "spi": 10, "uart": 20, "onewire": 10}


def load_module(name, text, folder):
    path = os.path.join(folder, name + ".py")
    with open(path, "w", encoding="utf8") as f:
        f.write(text)
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m, path


def write_vcd(rec, pins, path, end):
    """One wire p<pin> per pin, 10 ns per step, starting at #0 (sample 0)."""
    ids = [chr(33 + i) for i in range(len(pins))]
    with open(path, "w") as f:
        f.write("$timescale 10 ns $end\n$scope module chip $end\n")
        for i, p in zip(ids, pins):
            f.write(f"$var wire 1 {i} p{p} $end\n")
        f.write("$upscope $end\n$enddefinitions $end\n")
        last = None
        for t, lv in rec:
            f.write(f"#{int(round(t / 10))}\n")
            for k, v in enumerate(lv):
                if last is None or v != last[k]:
                    f.write(f"{v}{ids[k]}\n")
            last = lv
        f.write(f"#{int(round(end / 10))}\n")


def sigrok_env():
    """sigrok-cli from SIGROK_CLI, or from SIGROK_ROOT (the Ubuntu packages unpacked as in
    docs/sigrok.md), or else on PATH."""
    env = dict(os.environ)
    r = os.environ.get("SIGROK_ROOT")
    if r and "SIGROK_CLI" not in env:
        env["SIGROK_CLI"] = os.path.join(r, "usr/bin/sigrok-cli")
        env["LD_LIBRARY_PATH"] = os.path.join(r, "usr/lib/x86_64-linux-gnu")
        env["SIGROKDECODE_DIR"] = os.path.join(r, "usr/share/libsigrokdecode/decoders")
    return env


def run_sigrok_judge(script, vcd):
    r = subprocess.run([sys.executable, script, vcd], capture_output=True, text=True, env=sigrok_env())
    if r.returncode:
        raise RuntimeError(f"{script}: {r.stderr.strip()[-400:]}")
    d = json.loads(r.stdout)
    return [tuple(x) for x in d["violations"]], d["counts"]


def cmp_bc(b, c, tol=10):
    """Exact edge judges: same violations in the same order. Returns a list of
    differences (empty when they agree)."""
    diffs = []
    for i in range(max(len(b), len(c))):
        x = b[i] if i < len(b) else None
        y = c[i] if i < len(c) else None
        if x is None or y is None:
            diffs.append(("missing", x, y))
            continue
        if x[0] != y[0] or x[1] != y[1] or abs(x[2] - y[2]) > tol or abs(x[3] - y[3]) > tol:
            diffs.append(("differs", x, y))
    return diffs


def wit_ok(code, rule_kind, w, v, meta_tol):
    """A witness value w against a judge value v (ns for times, else a count or bit). A
    witness that logs a time in units of u ticks (meta_tol "units", the 1-Wire witness)
    logs it shifted down: the tolerance grows by one unit."""
    if rule_kind in ("min", "max"):
        if rule_kind == "min" and code == meta_tol.get("sudat_code") and w <= 11:
            return v <= (w + 4) * TICK          # too fast to time, or the same sample
        u = meta_tol.get("units", {}).get(code, 1)
        return abs(w * u * TICK - v) <= (6 + u) * TICK or (w == 255 and v >= 250 * u * TICK)
    return w == v


def cmp_witness(events, wlog, wcnt, kinds, codes, sudat_code=None, pairs=None, units=None):
    """events: the cocotb judge's [(code, rule, t, value)]; wlog: [(code, value)] oldest
    first (at most 8); wcnt: {code: count}; units: {code: ticks per logged unit} (default
    1). Returns differences; with `pairs` (a list) each matched (rule, witness value in
    ticks, judge value) is appended to it."""
    units = {int(k): v for k, v in (units or {}).items()}
    diffs = []
    for c in codes:
        n = sum(1 for e in events if e[0] == c)
        if wcnt.get(c, 0) != min(n, 255):
            diffs.append(("count", c, wcnt.get(c, 0), n))
    tail = events[-8:]
    if len(events) > 8:
        # the first moment may be cut by the ring: drop the judge's events of a moment
        # the log does not hold whole
        k = len(wlog)
        tail = events[-k:]
    groups, cur = [], []
    for e in tail:
        if cur and e[2] != cur[-1][2]:
            groups.append(cur)
            cur = []
        cur.append(e)
    if cur:
        groups.append(cur)
    pos = 0
    for gr in groups:
        part = list(wlog[pos:pos + len(gr)])
        pos += len(gr)
        left = list(part)
        for e in gr:
            hit = next((x for x in left if x[0] == e[0] and wit_ok(e[0], kinds.get(e[1]), x[1], e[3],
                                                                    {"sudat_code": sudat_code, "units": units})), None)
            if hit is None:
                diffs.append(("log", e, part))
                break
            left.remove(hit)
            if pairs is not None:
                pairs.append((e[1], hit[1] * units.get(e[0], 1), e[3]))
    if pos != len(wlog):
        diffs.append(("log length", len(wlog), len(tail)))
    return diffs


# ---------------------------------------------------------------------------------- offline
def offline(names, n, seed, verbose):
    tmp = tempfile.mkdtemp(prefix="speccheck_")
    total = {"waves": 0, "agree": 0, "viol": 0}
    for name in names:
        t = specgen.load(os.path.join(ROOT, "spec", name + ".json"))
        files = specgen.generate_all(t)
        meta = json.loads(files["meta"]) if "meta" in files else {}
        jb, _ = load_module("jb_" + name, files["cocotb"], tmp)
        _, sc = load_module("jc_" + name, files["sigrok"], tmp)
        sets = [False] + ([True] if meta else [])
        agree = cnt = viol = 0
        per_rule = {}
        for wit in sets:
            for w in specwave.waves(t, meta, n, seed, wit):
                rec = w["edges"]
                vb = jb.judge(rec)
                vcd = os.path.join(tmp, f"{name}_{int(wit)}_{w['index']}.vcd")
                write_vcd(rec, w["pins"], vcd, w["end"])
                vc, cc = run_sigrok_judge(sc, vcd)
                d = cmp_bc(vb, vc, TOL[t["protocol"]])
                cnt += 1
                viol += len(vb)
                for e in vb:
                    per_rule[e[1]] = per_rule.get(e[1], 0) + 1
                if not d:
                    agree += 1
                elif verbose:
                    print(f"  {name} wave {w['index']} (witness {wit}) planted {w['planted']}:")
                    print(f"    cocotb {vb}")
                    print(f"    sigrok {vc}")
                    print(f"    vcd {vcd}")
        total["waves"] += cnt
        total["agree"] += agree
        total["viol"] += viol
        print(f"{name}: {cnt} waveforms, cocotb = sigrok on {agree}, {viol} violations "
              f"({', '.join(f'{k} {v}' for k, v in sorted(per_rule.items()))})")
    print(f"total: {total['waves']} waveforms, {total['agree']} agree, {total['viol']} violations; files in {tmp}")


# ---------------------------------------------------------------------------------- records
def read_records(run_dirs):
    out = {}
    for d in run_dirs:
        for f in sorted(os.listdir(d)):
            if f.startswith("spec_") and f.endswith(".jsonl"):
                with open(os.path.join(d, f)) as fh:
                    for line in fh:
                        r = json.loads(line)
                        out.setdefault(r["table"], []).append(r)
    return out


def check_records(run_dirs, mutant=None, quiet=False):
    """Returns {table: stats}; prints the table of results."""
    recs = read_records(run_dirs)
    tmp = tempfile.mkdtemp(prefix="speccheck_rec_")
    if mutant:
        os.environ["SPECGEN_MUTANT"] = mutant
        specgen.MUTANT = mutant
    stats = {}
    for name, rows in sorted(recs.items()):
        tpath = rows[0].get("table_path") or os.path.join("spec", name + ".json")
        if not os.path.isabs(tpath):
            tpath = os.path.join(ROOT, tpath)
        t = specgen.load(tpath)
        jb, _ = load_module(f"jb_{name}_{mutant or 'x'}", specgen.gen_cocotb(t), tmp)
        _, sc = load_module(f"jc_{name}_{mutant or 'x'}", specgen.gen_sigrok(t), tmp)
        kinds = {r["id"]: r["kind"] for r in t["rules"]}
        s = {"waves": 0, "witness_waves": 0, "bc_agree": 0, "aw_agree": 0, "aw_c_agree": 0,
             "events": 0, "rules": {}, "diffs": [], "err": {}, "rejudged_differs": 0, "bad": []}
        for r in rows:
            rec = [(e[0], tuple(e[1])) for e in r["edges"]]
            vb = [tuple(x) for x in jb.judge(rec)]
            if not mutant and [list(x) for x in vb] != [list(x) for x in r["cocotb"]]:
                s["rejudged_differs"] += 1          # the generator changed since the run
            vcd = os.path.join(tmp, f"{name}_{r['index']}_{int(r['witness'])}.vcd")
            write_vcd(rec, r["pins"], vcd, r["end"])
            vc, cc = run_sigrok_judge(sc, vcd)
            if t["protocol"] == "onewire":           # how much of the structure the decoder gave
                for k, v in cc.items():
                    s.setdefault("sigrok_counts", {})[k] = s.get("sigrok_counts", {}).get(k, 0) + v
            s["waves"] += 1
            s["events"] += len(vb)
            for e in vb:
                s["rules"][e[1]] = s["rules"].get(e[1], 0) + 1
            d = cmp_bc(vb, vc, TOL[t["protocol"]])
            if not d:
                s["bc_agree"] += 1
            else:
                s["bad"].append(("bc", r["index"], r["witness"]))
                s["diffs"].append({"index": r["index"], "witness": r["witness"], "planted": r["planted"],
                                   "cocotb": vb, "sigrok": vc, "vcd": vcd, "what": "cocotb-sigrok"})
            if r["witness"]:
                s["witness_waves"] += 1
                wl = [tuple(x) for x in r["wlog"]]
                wc = {int(k): v for k, v in r["wcount"].items()}
                codes = sorted({int(k) for k in r["wcount"]})
                sud = next((x["code"] for x in t["rules"] if x["id"] == "tSU;DAT"), None)
                own = [e for e in vb if e[0] in codes]
                pr = []
                dw = cmp_witness(own, wl, wc, kinds, codes, sud, pr, r.get("wunits"))
                un = {int(k): v for k, v in (r.get("wunits") or {}).items()}
                code_of = {x["id"]: x["code"] for x in t["rules"]}
                for rid, wv, jv in pr:
                    u = un.get(code_of[rid], 1)
                    odd = wv // u == 255 or (not un and wv in (0, 11))   # saturated, tSU;DAT readings
                    if kinds.get(rid) in ("min", "max") and not odd:
                        s["err"].setdefault(rid, []).append(wv - jv / TICK)
                if not dw:
                    s["aw_agree"] += 1
                    if not d:
                        s["aw_c_agree"] += 1
                else:
                    s["bad"].append(("aw", r["index"], True))
                    s["diffs"].append({"index": r["index"], "witness": True, "planted": r["planted"],
                                       "cocotb": vb, "wlog": wl, "wcount": wc, "what": "witness-cocotb",
                                       "d": [str(x) for x in dw]})
        stats[name] = s
        if not quiet:
            print(f"{name}: {s['waves']} waveforms ({s['witness_waves']} with the witness), {s['events']} violations; "
                  f"cocotb = sigrok {s['bc_agree']}/{s['waves']}, witness = cocotb {s['aw_agree']}/{s['witness_waves']}, "
                  f"all three {s['aw_c_agree']}/{s['witness_waves']}"
                  + (f"; {s['rejudged_differs']} records judged differently now" if s["rejudged_differs"] else ""))
            print("   " + ", ".join(f"{k} {v}" for k, v in sorted(s["rules"].items())))
            if s.get("sigrok_counts"):
                print("   sigrok judge counts: " + ", ".join(f"{k} {v}" for k, v in sorted(s["sigrok_counts"].items())))
            if s["err"]:
                print("   witness reading - exact (ticks): " + ", ".join(
                    f"{k} {min(v):+.2f}..{max(v):+.2f} (n {len(v)})" for k, v in sorted(s["err"].items())))
            for dd in s["diffs"][:6]:
                print("   DIFF", json.dumps(dd)[:900])
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["offline", "records", "mutants"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", default="1")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.cmd == "offline":
        names = a.args or [os.path.basename(p)[:-5] for p in specgen.tables()]
        offline(names, a.n, a.seed, a.v)
    elif a.cmd == "records":
        st = check_records(a.args)
        if a.json:
            with open(a.json, "w") as f:
                json.dump(st, f, indent=1)
    else:
        res = {}
        base = check_records(a.args, quiet=True)
        b0 = {(k, x) for k, s in base.items() for x in s["bad"]}
        print(f"baseline: {len(b0)} differing comparisons")
        for m in sorted(specgen.MUTANTS):
            if m.startswith("fw_"):
                continue
            st = check_records(a.args, mutant=m, quiet=True)
            new = {(k, x) for k, s in st.items() for x in s["bad"]} - b0
            bc = sum(1 for k, x in new if x[0] == "bc")
            aw = sum(1 for k, x in new if x[0] == "aw")
            tabs = sorted({k for k, x in new})
            res[m] = {"cocotb_sigrok": bc, "witness_cocotb": aw, "tables": tabs}
            print(f"{m}: newly differing: cocotb/sigrok {bc}, witness/cocotb {aw} waveforms "
                  f"({', '.join(tabs) or 'none'})  [{specgen.MUTANTS[m]}]")
        if a.json:
            with open(a.json, "w") as f:
                json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
