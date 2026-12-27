#!/usr/bin/env python3
# ADD9e ③ BOARD_OWN_JUDGE 기대값(own_replay_expect.py 사본): 클럭 사이(호스트 구동) 변화를 재생기와 같이 floor 클럭에 두는 판
"""usage: own_replay_expect.py <tb.vcd> <job> <out.json>
Clock 0 = the rise of tb.rst_n (row 0 of the replay table, vcd2play.py); clock period measured from tb.clk.
steps: [[clock, 'UUBB'], ...] = the state (tb.uo_out, tb.bus) from that clock on (a change between clock edges is
given its floor clock (ADD9e 3, as the player applies host rows); an on-grid change keeps its clock); end_clk = the last clock of the run."""
import hashlib, json, sys
vcd, job, out = sys.argv[1:4]
h = hashlib.sha256()
with open(vcd, "rb") as f:
    for b in iter(lambda: f.read(1 << 20), b""):
        h.update(b)
UNIT = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.0, "ps": 1e-3, "fs": 1e-6}
ids, scale, depth = {}, 1.0, 0
cur = {"uo_out": 0, "bus": 0xFF, "rst_n": 0, "clk": 0}
t, t0, rises, ev = 0, None, [], []
with open(vcd) as f:
    for l in f:
        if l.startswith("$timescale"):
            s = l.replace("$timescale", "").replace("$end", "").strip() or next(f).strip()
            s = s.replace("$end", "").replace(" ", "")
            n = "".join(c for c in s if c.isdigit()); scale = int(n) * UNIT[s[len(n):]]
        if l.startswith("$scope"):
            depth += 1
        if l.startswith("$upscope"):
            depth -= 1
        if l.startswith("$var") and depth == 1:
            p = l.split()
            if p[4] in cur:
                ids[p[3]] = p[4]
        if l.startswith("$enddefinitions"):
            break
    for l in f:
        c = l[0]
        if c == "#":
            t = int(l[1:]) * scale
        elif c == "b":
            v, k = l[1:].split()
            n = ids.get(k)
            if n:
                cur[n] = int(v.replace("x", "0").replace("z", "1"), 2)
                if t0 is not None:
                    ev.append((t, (cur["uo_out"] << 8) | cur["bus"]))
        elif c in "01xz":
            n = ids.get(l[1:].strip())
            if n == "clk" and c == "1" and len(rises) < 64:
                rises.append(t)
            if n == "rst_n":
                if c == "1" and not cur["rst_n"] and t0 is None:
                    t0 = t
                    ev.append((t, (cur["uo_out"] << 8) | cur["bus"]))
                cur["rst_n"] = 1 if c == "1" else 0
per = min(b - a for a, b in zip(rises, rises[1:]))
steps = []
for tt, s in ev:
    q = (tt - t0) / per
    k = round(q) if abs(q - round(q)) <= 1e-6 else int(q // 1)  # inv6g 12-27: the tolerance was 0.01, so an input less than 0.2 ns before an edge went one clock later than in the replay table. ADD9e 3: on-grid -> that clock, between edges (host) -> floor, as the player applies it
    st = "%04x" % s
    if steps and steps[-1][0] == k:
        steps[-1][1] = st
    elif not steps or steps[-1][1] != st:
        steps.append([int(k), st])
json.dump({"job": job, "vcd": vcd, "vcd_sha256": h.hexdigest(), "clk_period_ns": per, "t_rst_ns": t0,
           "end_clk": int((t - t0) // per), "n_steps": len(steps), "steps": steps}, open(out, "w"))
print("OWN_REPLAY_EXPECT", job, "period", per, "steps", len(steps), "end_clk", int((t - t0) // per))
