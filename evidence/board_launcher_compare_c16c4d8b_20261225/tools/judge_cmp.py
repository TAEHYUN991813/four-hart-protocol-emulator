# 발사기가 있는 펌웨어(L)와 없는 펌웨어(E)를 번갈아 잰 원문(run_<k>_<L|E>/vcp.txt.gz)을 처음부터 다시 읽어, 두 펌웨어의 맞은 비율과 읽는 순간 오차를 견주고 판정 한 줄을 내는 도구
# usage: judge_cmp.py [--trials N per block, 1250] [--order "L E E L L E E L"] <evidence folder>
import collections, gzip, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ka_common as K

args, trials, order = sys.argv[1:], 1250, "L E E L L E E L"
while args and args[0].startswith("--"):
    if args[0] == "--trials": trials = int(args[1])
    elif args[0] == "--order": order = args[1]
    else: sys.exit("unknown option " + args[0])
    args = args[2:]
order = order.split()
MISS_MAX = 0.001        # a firmware finds the window when at most this share of its trials misses (see miss below)
SAME_NS = 1.0           # the two mean reading-moment errors count as the same up to this difference
LOST_MAX = 0.001        # unreadable trials
ns = lambda ticks: ticks * 1000 / 144
mean = lambda v: sum(v) / len(v)
sd = lambda v: (sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)) ** 0.5


def read_run(path):
    """one block: (constants, complete hidden trials, sealed trials, list of what is wrong with the record)"""
    clk, rows, const, bad, tr, opened = None, [], None, [], {}, {}
    for l in gzip.open(path, "rt", errors="replace"):
        l = l.rstrip("\n")
        if l.startswith("# "):
            if m := K.CONST.match(l):
                if const or tr: bad.append("constants written twice or after a hidden trial")
                const = (float(m.group(1)), float(m.group(2)))
            elif (m := K.GUESS.match(l)) and int(m.group(1)) in tr:
                t = tr[int(m.group(1))]
                if "env" in t: bad.append("trial %s: guess written after the envelope" % m.group(1))
                t["guess"] = (float(m.group(2)), float(m.group(3)))
            elif l.endswith(" send H") and const is None: bad.append("a hidden trial started before the constants were written")
        elif m := K.ID.match(l): clk = m.group(1) if int(m.group(2)) == K.SCK_SPEED else "speed " + m.group(2)
        elif K.SPEED.match(l): bad.append("the speed of the SCK pin was changed")
        elif m := K.SET.match(l): opened[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
        elif m := K.SEAL.match(l): tr[int(m.group(1))] = {"seal": m.group(2)}
        elif m := K.CHIP.match(l):
            i = int(m.group(1)); a = K.chip_answer(m)
            if i in tr: tr[i].update(ans=a, err=int(m.group(4)))
            elif i in opened: rows.append((*opened[i], a[0], a[1], a[3] and m.group(4) == "0"))
        elif (m := K.ENV.match(l)) and int(m.group(1)) in tr:
            t = tr[int(m.group(1))]
            if "guess" not in t: bad.append("trial %s: the envelope was opened before the guess" % m.group(1))
            t["env"], t["hash"] = K.open_envelope(m, t["seal"]); t["used"] = (int(m.group(3)), int(m.group(4)))
    if clk != "HSE24": bad.append("host clock %s" % clk)
    if const is None or not rows: return None, {}, tr, bad + ["no open settings or no constants"]
    if K.constants([r[:4] for r in rows]) != const: bad.append("the constants differ from a new calculation")
    if [r[:2] for r in rows] != K.open_settings() or not all(r[4] for r in rows): bad.append("the 64 open settings are not the registered list or had a read error")
    full = {i: t for i, t in tr.items() if "used" in t and t.get("err") == 0}
    for i, t in full.items():
        lo, hi, off, same = t["ans"]
        if not t["hash"]: bad.append("trial %d: the hash does not fit" % i)
        if not (K.allowed(*t["env"]) and K.allowed(*t["used"])): bad.append("trial %d: a setting outside the range" % i)
        if t.get("guess") != K.guess(lo, hi, const): bad.append("trial %d: the guess is not the one of the answer" % i)
    return const, full, tr, bad


F = {f: collections.defaultdict(list) for f in "LE"}; wrong, short = [], []
for k, f in enumerate(order, 1):
    p = os.path.join(args[0], "run_%d_%s" % (k, f), "vcp.txt.gz")
    if not os.path.exists(p): short.append("block %d (%s) is missing" % (k, f)); continue
    c, full, tr, bad = read_run(p)
    wrong += ["block %d: %s" % (k, b) for b in bad]
    if len(tr) < trials: short.append("block %d (%s) has %d of %d trials" % (k, f, len(tr), trials))
    d = F[f]; d["sealed"].append(len(tr)); d["read"].append(len(full)); e_block, miss_block = [], 0
    for t in full.values():
        # miss: a true envelope with an end beyond 2.5 clocks, a false envelope that matches, or a chip's map that is not the host's
        lo, hi, off, same = t["ans"]; hit, true = K.matches(t["env"], lo, hi, c), t["env"] == t["used"]
        el, eh = K.errors(t["used"], lo, hi, c)
        if hit != true or not same: miss_block += 1; d["miss"].append((k, t["used"], el, eh, "true" if true else "false", "equal" if same else "NOT equal"))
        if not true: d["false_noticed" if not hit else "false_missed"].append(1); continue
        d["true_in"].append(hit); d["el"].append(el); d["eh"].append(eh)
        s_lo = t["used"][0] + (lo - c[0]) / K.RHO - t["used"][1]; s_hi = (hi - c[1]) / K.RHO - t["used"][1]
        d["s_lo"].append(ns(s_lo)); d["s_hi"].append(ns(s_hi)); d["set"].append(t["used"]); e_block.append(abs(ns(s_hi)))
    if c and e_block: print("block %d %s: c_lo %+.2f c_hi %+.2f, trials %d, misses %d, mean |error| %.2f ns" % (k, f, *c, len(full), miss_block, mean(e_block)))
R = {}
for f, name in (("L", "with the launcher"), ("E", "without the launcher")):
    d = F[f]
    if len(d["el"]) < 2: short.append("no trials %s" % name); continue
    n = len(d["el"]); a = [abs(x) for x in d["s_hi"]]; b = [abs(x) for x in d["s_lo"]]
    R[f] = (mean(a), sd(a) / n ** 0.5, len(d["miss"]) / sum(d["read"]), mean(b))
    print("%s (%s): hidden trials %d, misses %d; true envelopes %d (%d different settings), both ends within 2.5 clocks %d; false envelopes noticed %d of %d; chip's map not the host's %d; unreadable %d" % (
        f, name, sum(d["read"]), len(d["miss"]), n, len(set(d["set"])), sum(d["true_in"]), len(d["false_noticed"]), len(d["false_noticed"]) + len(d["false_missed"]),
        sum(m[5] != "equal" for m in d["miss"]), sum(d["sealed"]) - sum(d["read"])))
    print("   reading moment, from the upper end: mean |error| %.2f ns (standard error %.2f), largest %.1f ns; from the lower end: %.2f, %.1f ns" % (mean(a), R[f][1], max(a), mean(b), max(b)))
    print("   distance from the line [clock]: lower end %+.2f to %+.2f, sd %.2f; upper end %+.2f to %+.2f, sd %.2f" % (min(d["el"]), max(d["el"]), sd(d["el"]), min(d["eh"]), max(d["eh"]), sd(d["eh"])))
    for m in d["miss"][:10]: print("   miss: block %d setting T %d S %d, lower %+.2f, upper %+.2f, %s envelope, maps %s" % (m[0], *m[1], *m[2:]))
    if sum(d["sealed"]) - sum(d["read"]) > LOST_MAX * sum(d["sealed"]): wrong.append("%s: too many unreadable trials" % name)
for x in (wrong + short)[:30]: print("  ", x)
if len(R) < 2: print("CMP_JUDGE INVALID (a firmware has no trials)"); sys.exit(1)
diff = R["E"][0] - R["L"][0]; se = (R["E"][1] ** 2 + R["L"][1] ** 2) ** 0.5
finds = {f: R[f][2] <= MISS_MAX for f in "LE"}
print("difference of the means, without minus with: %+.2f ns (95 %% interval %+.2f to %+.2f); from the lower end %+.2f ns" % (diff, diff - 1.96 * se, diff + 1.96 * se, R["E"][3] - R["L"][3]))
v = "INVALID" if wrong else "TOO_FEW" if short else \
    "SAME" if finds["L"] and finds["E"] and abs(diff) <= SAME_NS else \
    "LAUNCHER_BETTER" if finds["L"] and (not finds["E"] or diff > SAME_NS) else \
    "EDGE_BETTER" if finds["E"] and (not finds["L"] or diff < -SAME_NS) else "NEITHER"
print("CMP_JUDGE %s: misses %d of %d with the launcher, %d of %d without; mean |error| %.2f and %.2f ns" % (
    v, len(F["L"]["miss"]), sum(F["L"]["read"]), len(F["E"]["miss"]), sum(F["E"]["read"]), R["L"][0], R["E"][0]))
sys.exit(0 if v in ("SAME", "LAUNCHER_BETTER", "EDGE_BETTER") else 1)
