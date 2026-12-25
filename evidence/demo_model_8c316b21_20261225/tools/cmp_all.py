#!/usr/bin/env python3
# 기록된 시험의 재생표를 모두 같은 꼴로 바꿔 RTL 시뮬레이터와 JavaScript 칩 모형에 넣고, 출력이 반 clock 마다 같은지 견주는 도구
"""usage: cmp_all.py list | run <simulator command> <tag> [i/n]
Table times are clocks (v4 play files: rows with real times); normalised here to half clocks (2 T + h)."""
import json, os, subprocess, sys, time

J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
A = J + "/GATE/allproto_board_20261216/"
BV = J + "/GATE/v3v4_20261222/board_v4/"
W = "/dev/shm/jane_web/cmp/"


def tables():
    seen, out = set(), []
    for f in ("v4B_all_rows.tsv", "v4B_2nd_rows.tsv"):
        L = [l.rstrip("\n").split("\t") for l in open(BV + "replay/" + f, encoding="utf8") if l.strip()]
        for r in L[1:]:
            d = dict(zip(L[0], r))
            if d["play"] not in seen:
                seen.add(d["play"]); out.append((d["job"], A + d["play"]))
    for n in ("v4_dummy", "v4_pel_host", "v4_pel_rate"):
        out.append((n, BV + "play/" + n + ".json"))
    return out


def rows(path):
    """[(half clock, ui, drive, enable)] in order, repeat rows expanded"""
    if path.endswith(".json"):
        d = json.load(open(path))
        return [(round(2 * float(t)), int(u), int(d), int(e)) for t, u, d, e in (d["rows"] if isinstance(d["rows"], list) else d["table"])]
    R, rep = [], []
    for l in open(path):
        if l[0] == "#" or not l.strip():
            continue
        t, u, d, e = (int(x, 16) for x in l.split())
        v = u | d << 8 | e << 16
        if t >> 30 & 1:
            assert not t >> 31, l
            rep.append((t & 0x1FFFFFF, t >> 25 & 31, v & 255, v >> 8 & 255, v >> 16 & 255))
        else:
            R.append((2 * (t & 0x3FFFFFFF) + (t >> 31), v))
    if rep:                                                   # the pulses of the repeat rows drive one bit, the normal rows the others
        ev = {}
        for S, b, P, H, N in rep:
            for k in range(N):
                ev.setdefault(2 * (S + k * P), []).append((b, 1))
                ev.setdefault(2 * (S + k * P + H), []).append((b, 0))
        end = {}
        for S, b, P, H, N in rep:
            end.setdefault(2 * (S + (N - 1) * P + H), []).append(b)
        norm = dict(R); T = sorted(set(norm) | set(ev)); cur = 0; force = {}; out = []
        for t in T:
            cur = norm.get(t, cur)
            for b in end.get(t, ()):
                force.pop(b, None)                            # from the last fall on the normal rows' value holds again
            for b, x in ev.get(t, ()):
                if x or b not in end.get(t, ()):
                    force[b] = x
            v = cur
            for b, x in force.items():
                v = v & ~(1 << b) | x << b
            out.append((t, v))
        R = out
    return [(t, v & 255, v >> 8 & 255, v >> 16 & 255) for t, v in R]


def main():
    L = tables()
    if sys.argv[1] == "list":
        n = 0
        for job, p in L:
            R = rows(p); last = max(r[0] for r in R)
            assert all(a[0] <= b[0] for a, b in zip(R, R[1:])), job
            with open(W + "norm/" + job + ".txt", "w") as o:
                o.write("".join("%x %x %x %x\n" % r for r in R))
            with open(W + "norm/" + job + ".end", "w") as o:
                o.write("%d\n" % (last + 400))
            n += last / 2 + 200
        print(len(L), "tables", int(n), "clocks")
        return
    sim, tag = sys.argv[2].split(), sys.argv[3]
    k, m = (int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "0/1").split("/"))
    res = open(W + "result_%s_%d.tsv" % (tag, k), "a")
    done = {l.split("\t")[0] for l in open(res.name)}
    for i, (job, _) in enumerate(L):
        if i % m != k or job in done:
            continue
        t, e = W + "norm/" + job + ".txt", open(W + "norm/" + job + ".end").read().strip()
        a, b = W + "out/%s.%s" % (job, tag), W + "out/%s.js" % job
        t0 = time.time()
        subprocess.run(sim + ["+table=" + t, "+end=" + e, "+out=" + a], check=True, stdout=subprocess.DEVNULL)
        t1 = time.time()
        if not os.path.exists(b):
            subprocess.run(["node", W + "play_half.js", "/dev/shm/jane_web/chip.js", t, e, b], check=True, stdout=subprocess.DEVNULL)
        x, y = open(a).read(), open(b).read()
        res.write("%s\t%s\t%d\t%d\t%.1f\t%.1f\n" % (job, "SAME" if x == y else "DIFFERENT", int(e) // 2, x.count("\n"), t1 - t0, time.time() - t1))
        res.flush()


main()
