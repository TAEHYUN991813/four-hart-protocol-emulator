#!/usr/bin/env python3
# 이전 기록에 기대는 18 행의 대조군: 깨끗한 사본에서 그 행의 저장소 시험을 다시 돌려 핀 기록을 sigrok 으로 읽고 한 비트 뒤집기를 보며, 심은 오류 펌웨어로 시험이 실패하는지 보는 스크립트
"""usage: python3 ctl18.py <row> [flip|bug|both]   (rules: PLAN_controls18.md; rows: controls18.tsv)
flip: the row's repository test (module, testcase) runs on firmware/<fw> in a clean copy of commit REF; the pins it recorded
      go to sigrok-cli as a VCD; the decoded list must not be empty; the record with the flip channel inverted over the middle
      quarter of the middle annotation must decode differently. Also reported: whether the list equals the earlier record.
bug:  the same test with fw/<row>_ctl_bug.pe copied over firmware/<fw> in the clean copy; the test must fail.
Output: runs_ctl18/<row>/ (sim logs, results, edges, ctl.json) and one line CTL18 <row> ..."""
import json, os, shutil, subprocess, sys, time, xml.etree.ElementTree as ET
S = os.path.dirname(os.path.abspath(__file__)); WT = os.path.dirname(os.path.dirname(S))
REPO = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/01_DESIGN_REPO"
GATE_EXPECT = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/allproto_board_20261216/expect"
REF = os.environ.get("CTL18_REF", "ff431522"); CORES = os.environ.get("CTL18_CORES", "5,6")
sys.path.insert(0, os.path.join(WT, "tools")); import sigrok_judge as sj
def row_spec(row):
    for l in open(os.environ.get("CTL18_TSV", os.path.join(S, "controls18.tsv"))):
        f = l.rstrip("\n").split("\t")
        if f[0] == row: return dict(zip(["row", "module", "testcase", "fw", "pd", "ann", "flip_ch", "need", "earlier"], f))
    sys.exit("no row " + row)
def clean_copy(dst):
    if os.path.exists(dst): shutil.rmtree(dst)
    os.makedirs(dst)
    r = subprocess.run(f"cd {REPO} && git archive {REF} src test firmware tools spec macro info.yaml | tar -x -C {dst}", shell=True, capture_output=True, text=True)
    if r.returncode: sys.exit("git archive failed: " + r.stderr)
def run_test(r, out, bug=None):
    base = f"/dev/shm/ctl18_{r['row']}_{'bug' if bug else 'rec'}_{os.getpid()}"; clean_copy(base)
    if bug: shutil.copy(bug, os.path.join(base, "firmware", r["fw"]))
    # AMEND_controls18_1: a test that builds its firmware from firmware/gen/<name>.json (pegen) gets the bug as a .json copy
    if bug and os.path.exists(bug[:-3] + ".json"): shutil.copy(bug[:-3] + ".json", os.path.join(base, "firmware", r["fw"][:-3] + ".json"))
    os.makedirs(out, exist_ok=True); t0 = time.time()
    p = subprocess.run(f"cd {base}/test && taskset -c {CORES} nice -n 19 make -s -B NODUMP=1 COCOTB_TEST_MODULES={r['module']} COCOTB_TESTCASE={r['testcase']} "
                       f"EDGE_LOG={out}/edges.log COCOTB_RESULTS_FILE={out}/results.xml", shell=True, capture_output=True, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    open(os.path.join(out, "sim.log"), "w").write(p.stdout + p.stderr); shutil.rmtree(base)
    n = ok = 0
    if os.path.exists(os.path.join(out, "results.xml")):
        for c in ET.parse(os.path.join(out, "results.xml")).getroot().iter("testcase"):
            if c.find("skipped") is not None: continue
            n += 1; ok += c.find("failure") is None and c.find("error") is None
    return {"tests": n, "passed": ok, "pass": n > 0 and ok == n, "wall_s": round(time.time() - t0)}
# AMEND_controls18_2: a row whose test runs on a shortened time base gets the VCD timescale multiplied (scale18.tsv)
SCALE = {l.split("\t")[0]: int(l.split("\t")[1]) for l in open(os.path.join(S, "scale18.tsv")) if not l.startswith("#")} if os.path.exists(os.path.join(S, "scale18.tsv")) else {}
# AMEND_controls18_3: the earlier record's annotation classes and input option for rows where the whole-decoder setting failed (decode18.tsv)
DEC = {l.split("\t")[0]: l.rstrip("\n").split("\t")[1:3] for l in open(os.path.join(S, "decode18.tsv")) if not l.startswith("#")} if os.path.exists(os.path.join(S, "decode18.tsv")) else {}
def results(out):
    n = ok = 0
    for c in ET.parse(os.path.join(out, "results.xml")).getroot().iter("testcase"):
        if c.find("skipped") is not None: continue
        n += 1; ok += c.find("failure") is None and c.find("error") is None
    return {"tests": n, "passed": ok, "pass": n > 0 and ok == n}
def vcd(out, path, flip=None, scale=1):
    t_to = sj.sim_end_clock(os.path.join(out, "results.xml"))
    samples = list(sj.edges_to_samples(sj.edge_records(os.path.join(out, "edges.log")), None, t_to))
    if flip:
        k = sj.EDGE_NAMES.index(flip[0]); a, b = flip[1], flip[2]; cuts = sorted({t for t, _ in samples} | {a, b}); res, cur, j = [], None, 0
        for t in cuts:
            while j < len(samples) and samples[j][0] <= t: cur = samples[j][1]; j += 1
            if cur is None: continue
            v = list(cur)
            if a <= t < b: v[k] ^= 1
            res.append((t, tuple(v)))
        samples = res
    sj.write_vcd(path, sj.EDGE_NAMES, samples, unit_ns=sj.VCD_UNIT_NS * scale, t_end=int((t_to + 1000) * sj.CLK_NS // sj.VCD_UNIT_NS))
def earlier(r):
    p = os.path.join(GATE_EXPECT, r["earlier"] + ".json")
    if not os.path.exists(p): return None
    d = json.load(open(p))["decoded"]; d = eval(d) if isinstance(d, str) else d
    return [x[-1] for x in d]
def flip_check(r, out, redecode=False):
    res = {"test": results(out) if redecode else run_test(r, out)}
    sc = SCALE.get(r["row"], 1); res["scale"] = sc
    if r["row"] in DEC: r = dict(r, ann=DEC[r["row"]][0], inp=DEC[r["row"]][1]); res["decode_setting"] = DEC[r["row"]]
    tmp = f"/dev/shm/ctl18_vcd_{r['row']}_{os.getpid()}"; os.makedirs(tmp, exist_ok=True)
    vcd(out, tmp + "/w.vcd", scale=sc); got = sorted(sj.decode(tmp + "/w.vcd", r["pd"], r["ann"], r.get("inp", ""))); texts = [t for *_x, t in got]
    res.update(decoded_n=len(texts), decoded_head=texts[:10], same_as_earlier=(texts == earlier(r)) if earlier(r) is not None else None, earlier_n=len(earlier(r) or []))
    if texts and r["flip_ch"] != "-":
        s, e, _d, t = got[len(got) // 2]; a = s + (e - s) * 3 // 8; b = max(a + 1, s + (e - s) * 5 // 8)
        vcd(out, tmp + "/f.vcd", (r["flip_ch"], a, b), scale=sc); ft = [t for *_x, t in sorted(sj.decode(tmp + "/f.vcd", r["pd"], r["ann"], r.get("inp", "")))]
        res.update(flip={"ch": r["flip_ch"], "from_ns": a * sj.VCD_UNIT_NS, "to_ns": b * sj.VCD_UNIT_NS, "annotation": t}, flip_differs=ft != texts,
                   flip_first_diff=next(([i, x, y] for i, (x, y) in enumerate(zip(texts, ft)) if x != y), None if len(ft) == len(texts) else ["length", len(texts), len(ft)]))
    shutil.rmtree(tmp)
    res["verdict3"] = "DETECTED" if res["test"]["pass"] and texts and res.get("flip_differs") else "NOT_DETECTED" if res["test"]["pass"] and texts else "NO_RECORD"
    return res
def bug_check(r, out):
    bug = os.path.join(S, "fw", r["row"] + "_ctl_bug.pe")
    if not os.path.exists(bug): return {"verdict4": "NO_BUG_FILE"}
    t = run_test(r, out, bug); return {"test": t, "verdict4": "CAUGHT" if t["tests"] and not t["pass"] else "NOT_CAUGHT" if t["tests"] else "NO_RESULT"}
def main():
    row = sys.argv[1]; mode = sys.argv[2] if len(sys.argv) > 2 else "both"; r = row_spec(row)
    out = os.path.join(S, "runs_ctl18", row); os.makedirs(out, exist_ok=True); jp = os.path.join(out, "ctl.json")
    res = json.load(open(jp)) if os.path.exists(jp) else {"row": row, "ref": REF, "spec": r}
    if mode in ("flip", "both"): res["flip"] = flip_check(r, os.path.join(out, "rec"))
    if mode == "redecode": res["flip_redecode"] = flip_check(r, os.path.join(out, "rec"), redecode=True); res["flip"] = res["flip_redecode"]
    if mode in ("bug", "both"): res["bug"] = bug_check(r, os.path.join(out, "bug"))
    res["finished"] = time.strftime("%F %T"); json.dump(res, open(jp, "w"), ensure_ascii=False, indent=1)
    print("CTL18 %s flip %s (decoded %s, same as earlier %s) bug %s" % (row, res.get("flip", {}).get("verdict3", "-") + (" (redecoded, scale %s)" % res["flip"].get("scale") if mode == "redecode" else ""), res.get("flip", {}).get("decoded_n", "-"),
          res.get("flip", {}).get("same_as_earlier", "-"), res.get("bug", {}).get("verdict4", "-")))
if __name__ == "__main__": main()
