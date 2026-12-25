# 창 탐색 반복 시험의 독립 재계산: G474 가 보낸 원문(vcp.txt.gz)만 읽어, 등록된 판정기와 코드를 나누지 않고 탐색·판정 비트·끝 값·반복 읽기를 다시 셈
# usage: recount_rep.py <run folder> ...      (each holds run_main/seg*/vcp.txt.gz)
# The rule is the one written at the head of fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe.
import collections, glob, gzip, sys

RIGHT = "00 a5 5a c3 3c"
SC = lambda h: int(h, 16) - 256 * (int(h, 16) > 127)


def ends(ok):
    best, run = (16, 16), None
    for k in range(33):                                   # coarse: rounds 0 to 31 at (k - 16) * 4 clocks, longest run, the first on a tie
        if k < 32 and ok[k]:
            run = k if run is None else run
        elif run is not None:
            if k - 1 - run > best[1] - best[0] or not any(ok[:run]):
                best = (run, k - 1)
            run = None
    lo = (best[0] - 16) * 4 + 4                           # fine: rounds 39 down to 32 are 1 to 8 clocks below that
    for k in range(39, 31, -1):
        if not ok[k]:
            break
        lo -= 1
    hi = (best[1] - 16) * 4 - 4                           # rounds 40 to 47 start 3 clocks below the last coarse pass
    for k in range(40, 48):
        if not ok[k]:
            break
        hi += 1
    return lo, hi, (lo + hi) >> 1


tot = collections.Counter(); dist = {"6": collections.Counter(), "7": collections.Counter()}
for folder in sys.argv[1:]:
    c = collections.Counter(); first = last = None
    for f in sorted(glob.glob(folder + "/run_main/seg*/vcp.txt.gz")):
        for block in gzip.open(f, "rt", errors="replace").read().split("\n# ")[0:]:
            head, _, body = block.lstrip("# ").partition("\n"); w = head.split()
            if len(w) < 4 or w[2] != "send":
                c["not a search"] += 1; continue
            first = first or float(w[0]); last = float(w[0]); cmd = w[3]; br = cmd[-1]; flip = int(cmd[1:3]) if cmd[0] == "F" else None
            host, back, res, rep = [None] * 48, [None] * 48, None, None
            for l in body.splitlines():
                p = l.split()
                if l.startswith(f"AUTO2 BR{br} k="):
                    k = int(p[2][2:]); host[k] = " ".join(p[4:9]); back[k] = " ".join(p[10:15])
                elif l.startswith(f"AUTO2 BR{br} RESULT:"):
                    res = p[3:13]
                elif l.startswith(f"AUTO2 BR{br} REPEAT"):
                    rep = (int(p[3][2:]), int(p[4][5:]), p[6:16])
            c["searches"] += 1
            if None in host or None in back or res is None or len(res) != 10 or (cmd[-2:-1] == "R") != (rep is not None):
                c["unreadable"] += 1; continue
            word = sum(int(x, 16) << 8 * i for i, x in enumerate(res[1:7])); chip = [word >> k & 1 == 1 for k in range(48)]
            truth = [host[k] == RIGHT and k != flip for k in range(48)]
            same = sum(a == b for a, b in zip(chip, truth)); c["verdict bits"] += 48; c["verdict bits unlike the host's read"] += 48 - same
            c["write-back unlike the read"] += sum((host[k] != back[k]) != (k == flip) for k in range(48))
            got = tuple(SC(x) for x in res[7:]); bad = same != 48 or got != ends(truth) or res[0] != "00"
            if rep:
                c["repeat reads"] += rep[0]; c["repeat reads that differ"] += rep[1]; bad |= rep[1] != 0 or rep[2] != res
            if flip is None:
                dist[br][got] += 1; c["BR" + br] += 1
            else:
                c["controls"] += 1; c["controls caught"] += not chip[flip] and host[flip] == RIGHT and not bad
            c["wrong"] += bad
    c["seconds"] = round(last - first)
    print(folder.rstrip("/").split("/")[-1], dict(c)); tot += c
print("ALL", dict(tot))
for br, hz in (("6", 1_125_000), ("7", 562_500)):
    n = sum(dist[br].values()); print(f"{hz} Hz: {n} searches;", "; ".join(f"lo {a:+d} hi {b:+d} offset {o:+d}: {m} ({100 * m / n:.2f} %)" for (a, b, o), m in dist[br].most_common()))
bad = tot["wrong"] or tot["unreadable"] or tot["repeat reads that differ"] or tot["controls"] != tot["controls caught"] or tot["verdict bits unlike the host's read"]
print("RECOUNT", "DIFFERS" if bad else "OK"); sys.exit(bool(bad))
