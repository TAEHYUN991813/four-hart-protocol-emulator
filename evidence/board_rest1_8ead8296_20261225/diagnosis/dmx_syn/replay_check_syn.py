#!/usr/bin/env python3
# ADD14c 재생 검증(같은 시각 변화 합치기 판): 밀린 재생표를 보드 모형 벤치에 넣어, 같은 시각의 출력 변화를 마지막 상태 하나로 합친 뒤 시뮬 원본과 비교
"""usage: replay_check.py <play.json> <original tb.vcd> <tree> <workdir> <out.json>
tree: the tree the original ran (src/, macro/ as test/Makefile: -DFUNCTIONAL, -I src, macro models).
Compares uo_out, uio_oe and uio_out & uio_oe (the driven bits) as step functions of the time from the
reset release, over the original run (from clock 0 to its last clock). Raw uio_out is compared too.
The vvp is compiled once per tree into workdir."""
import hashlib, json, os, subprocess, sys

play, vcd, tree, work, out = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v".split()
M = tree + "/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/"
MODELS = [M + "RM_IHPSG13_1P_core_behavioral_bm_bist.v", M + "RM_IHPSG13_1P_512x16_c2_bm_bist.v",
          tree + "/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"]
os.makedirs(work, exist_ok=True)
tag = hashlib.sha256((tree + open(HERE + "/tb_replay_board.v").read()).encode()).hexdigest()[:12]
vvp = os.path.join(work, "replay_%s.vvp" % tag)
if not os.path.exists(vvp):
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSYNTHESIS", "-I", tree + "/src", "-s", "tb_replay_board", "-o", vvp]
                   + MODELS + [tree + "/src/" + s for s in SRC] + [HERE + "/tb_replay_board.v"], check=True)

p = json.load(open(play))
t_rst, per = p["t_rst_ns"], p["clk_period_ns"]
# original outputs
ids, depth, scale, cur, t, ev = {}, 0, 1.0, {}, 0, []
names = {"uo_out": "uo", "uio_out": "uio", "uio_oe": "oe"}
with open(vcd, errors="replace") as f:
    for line in f:
        if line.startswith("$timescale"):
            ts = line.split()[1:]
            if not ts or ts[0] == "$end":
                ts = next(f).split()
            u = "".join(x for x in ts if x != "$end")
            num = int("".join(c for c in u if c.isdigit()) or 1)
            scale = num * {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1, "ps": 1e-3, "fs": 1e-6}[u.lstrip("0123456789")]
        elif line.startswith("$scope"):
            depth += 1
        elif line.startswith("$upscope"):
            depth -= 1
        elif line.startswith("$var") and depth == 1 and line.split()[4] in names:
            ids[line.split()[3]] = names[line.split()[4]]
        elif line.startswith("$enddefinitions"):
            break
    for k in names.values():
        cur[k] = "x" * 8
    for line in f:
        c = line[0]
        if c == "#":
            t = int(line[1:])
            continue
        if c != "b":
            continue
        v, k = line[1:].split()
        n = ids.get(k)
        if n:
            cur[n] = v.rjust(8, "0")[-8:]
            ev.append((round(t * scale - t_rst, 3), cur["uo"], cur["uio"], cur["oe"]))
t_end = t * scale - t_rst
endclk = int(t_end // per)


def steps(evs):
    """step function from (t, uo, uio, oe): state at 0 then changes for t > 0; also the driven-bit view"""
    s0, ch = None, []
    m = []
    for e in evs:  # one state per time: VCD/log order of same-time changes is arbitrary
        if m and m[-1][0] == e[0]:
            m[-1] = e
        else:
            m.append(e)
    evs = m
    for e in evs:
        if e[0] <= 0.001:
            s0 = e[1:]
        elif e[0] <= t_end:
            ch.append(e)
    def drv(s):
        if s is None or "x" in "".join(s) or "z" in "".join(s):
            return s
        return (s[0], format(int(s[1], 2) & int(s[2], 2), "08b"), s[2])
    raw, eff = [], []
    for e in ch:
        if not raw or raw[-1][1:] != e[1:]:
            raw.append(e)
        d = drv(e[1:])
        if (eff[-1][1:] if eff else drv(s0)) != d:
            eff.append((e[0],) + tuple(d))
    return drv(s0), eff, s0, raw

tab = os.path.join(work, p["job"] + ".hex")
with open(tab, "w") as o:
    for r in p["table"]:
        o.write("%08x%02x%02x%02x\n" % (int(r[0] // 1), r[1], r[2], r[3]))
log = os.path.join(work, p["job"] + ".out.txt")
rr = subprocess.run(["vvp", "-n", vvp, "+table=" + tab, "+rows=%d" % len(p["table"]), "+end=%d" % endclk,
                     "+out=" + log], capture_output=True, text=True)
rev = []
for line in open(log):
    a = line.split()
    rev.append((round(float(a[0]), 3), a[1], a[2], a[3]))
o0, oe_, os0, oraw = steps(ev)
r0, re_, rs0, rraw = steps(rev)
first = None
for k, (x, y) in enumerate(zip(oe_, re_)):
    if x != y:
        first = [k, x, y]
        break
if first is None and len(oe_) != len(re_):
    first = [min(len(oe_), len(re_)), oe_[len(re_)] if len(oe_) > len(re_) else None, re_[len(oe_)] if len(re_) > len(oe_) else None]
same = o0 == r0 and first is None
res = {"job": p["job"], "verdict": "SAME" if same else "DIFF", "rows": len(p["table"]), "end_clk": endclk,
       "orig_changes": len(oe_), "replay_changes": len(re_), "init": [o0, r0], "first_diff": first,
       "raw_same": oraw == rraw and os0 == rs0, "clk_high_ns": p.get("clk_high_ns"), "rst_phase_ns": p.get("rst_phase_ns"),
       "table_sha256": hashlib.sha256(open(tab, "rb").read()).hexdigest(),
       "play_json_sha256": hashlib.sha256(open(play, "rb").read()).hexdigest(), "vvp_rc": rr.returncode}
json.dump(res, open(out, "w"))
os.remove(log)
print("REPLAY %s %s rows=%d end=%d changes=%d/%d raw_same=%s first=%s" % (p["job"], res["verdict"], res["rows"], endclk,
      len(oe_), len(re_), res["raw_same"], str(first)[:160]))
