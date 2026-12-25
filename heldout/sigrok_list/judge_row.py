#!/usr/bin/env python3
# sigrok 목록 한 행의 판정: 시험이 남긴 핀 기록(edges.log)을 VCD 로 바꿔 sigrok 디코더가 expect.json 의 글자를 그대로 내는지, 비트 하나를 뒤집은 기록은 달라지는지 봄
"""usage: python3 judge_row.py <row or runs/<tag> folder> [--quiet]
Reads runs/<tag>/edges.log, results.xml and expect.json (RULES_for_agents.md). Prints one line ROW_JUDGE <tag> AGREES | DIFFERS | NO_RECORD.
sigrok-cli and the decoders are the system ones (sigrok-cli 0.7.2-1, libsigrokdecode4 0.5.3-2ubuntu1; PLAN_sigrok_list.md section 2)."""
import json, os, sys
S = os.path.dirname(os.path.abspath(__file__)); WT = os.path.dirname(os.path.dirname(S))
sys.path.insert(0, os.path.join(WT, "tools")); import sigrok_judge as sj
def vcd(rec_dir, e, path, flip=None):
    scale = float(e.get("samplerate_scale", 1)); unit = sj.VCD_UNIT_NS
    t_from = e.get("t_from_ns"); t_to = e.get("t_to_ns")
    t_from = None if t_from is None else int(t_from // sj.CLK_NS); t_to = sj.sim_end_clock(os.path.join(rec_dir, "results.xml")) if t_to is None else int(t_to // sj.CLK_NS)
    samples = list(sj.edges_to_samples(sj.edge_records(os.path.join(rec_dir, "edges.log")), t_from, t_to))
    if flip:
        k = sj.EDGE_NAMES.index(flip["ch"]); a = flip["t_ns"] / unit; b = (flip["t_ns"] + flip["dur_ns"]) / unit
        cuts = sorted({t for t, _ in samples} | {int(a), int(b)}); out, cur, j = [], None, 0
        for t in cuts:
            while j < len(samples) and samples[j][0] <= t: cur = samples[j][1]; j += 1
            if cur is None: continue
            v = list(cur)
            if a <= t < b: v[k] ^= 1
            out.append((t, tuple(v)))
        samples = out
    ts = unit * scale; ts = int(ts) if ts == int(ts) else ts      # "10 ns", not "10.0 ns": sigrok-cli 0.7.2 cannot parse a float timescale (batch A report)
    sj.write_vcd(path, sj.EDGE_NAMES, samples, unit_ns=ts, t_end=int(((t_to or 0) + e.get("pad_clocks", 1000)) * sj.CLK_NS // unit))
VIA = {}
def texts(path, e):
    """Decode the VCD; if sigrok-cli 0.7.2 cannot even start the session (a decoder that reads the samplerate in start(), e.g. swim:
    the VCD input passes it on too late, batch C report), convert the same VCD to srzip and decode that. VIA records which way was taken."""
    try:
        r = sorted(sj.decode(path, e["pd"], e["ann"])); VIA[path] = "vcd"
    except RuntimeError as x:
        if "Failed to start decode session" not in str(x): raise
        sr = path[:-4] + ".sr"; c = sj.subprocess.run([sj.SIGROK, "-i", path, "-I", "vcd", "-o", sr, "-O", "srzip"], capture_output=True, text=True)
        if c.returncode: raise
        o = sj.subprocess.run([sj.SIGROK, "-i", sr, "-P", e["pd"], "-A", e["ann"], "--protocol-decoder-samplenum"], capture_output=True, text=True)
        if o.returncode: raise RuntimeError(o.stderr)
        r = sorted((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)) for m in (sj.re.match(r"(\d+)-(\d+) (\S+): (.*)", l) for l in o.stdout.splitlines()) if m); VIA[path] = "srzip"
    return [t for _s, _e, _d, t in r]
def main(a):
    tag = os.path.basename(a[0].rstrip("/")); d = a[0] if os.path.isdir(a[0]) else os.path.join(S, "runs", tag)
    if not all(os.path.exists(os.path.join(d, f)) for f in ("edges.log", "expect.json", "results.xml")):
        print("ROW_JUDGE %s NO_RECORD (%s)" % (tag, d)); return 2
    e = json.load(open(os.path.join(d, "expect.json"))); tmp = "/dev/shm/sigrok_judge_%s_%d" % (tag, os.getpid()); os.makedirs(tmp, exist_ok=True)
    vcd(d, e, tmp + "/w.vcd"); got = texts(tmp + "/w.vcd", e)
    vcd(d, e, tmp + "/f.vcd", e.get("flip")); flipped = texts(tmp + "/f.vcd", e) if e.get("flip") else got
    ok, fl = got == e["expect"], flipped != e["expect"]
    rep = {"row": tag, "pd": e["pd"], "ann": e["ann"], "speed": e.get("speed"), "expect_n": len(e["expect"]), "decoded_n": len(got),
           "match": ok, "flip_differs": fl, "decoded_via": VIA.get(tmp + "/w.vcd"), "first_diff": next(([i, x, y] for i, (x, y) in enumerate(zip(got, e["expect"])) if x != y), None), "decoded_head": got[:12]}
    json.dump(rep, open(os.path.join(d, "judge.json"), "w"), ensure_ascii=False, indent=1)
    v = "AGREES" if ok and fl else "DIFFERS"
    print("ROW_JUDGE %s %s (decoded %d of %d expected, match %s, flipped record differs %s, via %s)" % (tag, v, len(got), len(e["expect"]), ok, fl, VIA.get(tmp + "/w.vcd")))
    for f in os.listdir(tmp): os.remove(os.path.join(tmp, f))
    os.rmdir(tmp); return 0 if v == "AGREES" else 1
if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
