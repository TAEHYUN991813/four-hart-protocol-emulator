#!/usr/bin/env python3
# induction 으로만 잡힌 변이를 리셋부터 다시 찾은 결과(int8, c74b)를 표(tsv)와 증거 폴더로 모으는 조립 스크립트
import os, re, shutil, sys, lzma

S = os.path.dirname(os.path.abspath(__file__))
A = S + "/indaudit/tree/formal"     # c74b3267 copy
B = S + "/indaudit8/tree/formal"    # int8 (src cd2dce25) copy
out = sys.argv[1]

C74B_LOGS = ["pel_deep_20261120_024248", "pel_ctl_20261120_092944", "eth_rx_deep_20261120_090108",
             "eth_rx_ctl_deep_20261120_092939", "mbist_deep_20261119_184949", "mbist_ctl_20261120_104057",
             "mbist_col2_deep_20261120_105445"]
C74B_SCRIPTS = ["run_formal_pel_deep.sh", "run_formal_pel_ctl.sh", "run_formal_eth_rx_deep.sh", "run_formal_eth_rx_ctl.sh",
                "run_formal_mbist_deep.sh", "run_formal_mbist_ctl.sh", "run_formal_mbist_col2_deep.sh"]
INT8_SCRIPTS = ["run_formal_iso_deep.sh", "run_formal_iso_ctl.sh", "run_formal_su_deep.sh", "run_formal_su_ctl.sh",
                "run_formal_por_mut.sh", "run_formal_por_ctl.sh"]
int8_logs = sorted(d for d in os.listdir(B + "/logs") if re.match(r"(iso_deep|iso_ctl_deep|su_deep|su_ctl|por_mut|por_ctl)_20261120_1[4-9]", d))

rows = []   # block, mutant, rtl, search, result, depth, seconds, log
ctl = []    # block, no-op mutant, path, depth, result, seconds, log

def logdir(base, prefix, start):
    """folder of base/logs whose name starts with prefix and holds m<start>.*"""
    for d in sorted(os.listdir(base + "/logs")):
        if d.startswith(prefix) and any(f.startswith("m%s." % start) for f in os.listdir(base + "/logs/" + d)):
            return d
    raise SystemExit("no log for %s m%s" % (prefix, start))

def frames_done(path):
    """last frame bmc3 -v finished in a log cut by the timeout"""
    n = None
    for line in open(path, errors="replace"):
        m = re.match(r"\s*(\d+) \+ :", line)
        if m:
            n = int(m.group(1))
    return n

# int8
for line in open(S + "/indaudit8/results.txt"):
    m = re.match(r"(iso|su) MUTANT (\d+) reset trace \(smtbmc BMC, Checking assertions in step (\d+), (\d+) s\)", line)
    if m:
        b, i, st, t = m.groups()
        rows.append((b, i, "int8", "smtbmc BMC from reset", "trace", "step %s" % st, t, "int8/" + logdir(B, b + "_deep", i)))
        continue
    m = re.match(r"por[ZWV]? MUTANT (\d+) ABC bmc3 to (\d+): (.*) \((\d+) s\)", line)
    if m:
        i, rd, what, t = m.groups()
        d = logdir(B, "por_mut", i)
        if what.startswith("trace of"):
            k = re.match(r"trace of (\d+) clocks", what).group(1)
            rows.append(("por", i, "int8", "ABC bmc3 from reset (POR AIG)", "trace", "%s clocks" % k, t, "int8/" + d))
        else:
            f = frames_done("%s/logs/%s/m%s.bmc3.log" % (B, d, i))
            rows.append(("por", i, "int8", "ABC bmc3 from reset (POR AIG)", "none", "none within %s clocks" % f, t, "int8/" + d))
        continue
    m = re.match(r"CTL_(\w+?)_\S+ MUTANT (\d+) (smtbmc BMC to (\d+): PASS|no reset trace \(No output asserted in (\d+) frames)[^(]*?\(?(\d+)? ?s?\)?$", line.strip())
    m1 = re.match(r"CTL_(\w+?)_\S+ MUTANT (\d+) smtbmc BMC to (\d+): PASS \((\d+) s\)", line)
    m2 = re.match(r"CTL_(\w+?)_\S+ MUTANT (\d+) no reset trace \(No output asserted in (\d+) frames.*; (\d+) s\)", line)
    m3 = re.match(r"CTL_(\w+?)_\S+ MUTANT (\d+) ABC bmc3 to (\d+): (.*) \((\d+) s\)", line)
    pre = {"iso": "iso_ctl_deep", "su": "su_ctl", "por": "por_ctl"}
    if m1:
        b, i, k, t = m1.groups()
        ctl.append((b, i, "smtbmc BMC from reset", "%s steps" % k, "no trace (PASS)", t, "int8/" + logdir(B, pre[b], i)))
    elif m2 and int(m2.group(3)) > 1:
        b, i, k, t = m2.groups()
        ctl.append((b, i, "own AIG + ABC bmc3", "%s clocks" % k, "no trace", t, "int8/" + logdir(B, pre[b], i)))
    elif m3:
        b, i, k, what, t = m3.groups()
        ctl.append((b, i, "ABC bmc3 from reset (POR AIG)", "%s clocks" % k, "no trace" if what.startswith("no trace") else "TRACE: " + what, t, "int8/" + logdir(B, pre[b], i)))

# c74b3267: the four blocks whose script and every file it reads are the same in int8
for line in open(S + "/indaudit/results.txt"):
    m = re.match(r"A2 pel MUTANT (\d+) reset trace \((smtbmc BMC, Checking assertions in step (\d+)|ABC bmc3, (\d+) clocks), (\d+) s\)", line)
    if m:
        i, _, st, k, t = m.groups()
        rows.append(("pel", i, "c74b3267", "smtbmc BMC from reset" if st else "own AIG + ABC bmc3", "trace",
                     "step %s" % st if st else "%s clocks" % k, t, "c74b/pel_deep_20261120_024248"))
        continue
    m = re.match(r"A3 eth_rx MUTANT (\d+) reset trace \(smtbmc BMC, Checking assertions in step (\d+), (\d+) s\)", line)
    if m:
        i, st, t = m.groups()
        rows.append(("eth_rx", i, "c74b3267", "smtbmc BMC from reset", "trace", "step %s" % st, t, "c74b/eth_rx_deep_20261120_090108"))
        continue
    m = re.match(r"A3 eth_rx MUTANT (\d+) reset trace \(ABC bmc3, 0 clocks", line)
    if m:
        i = m.group(1)
        rows.append(("eth_rx", i, "c74b3267", "smtbmc BMC from reset (the bmc3 path is void here)", "none", "none within 40 steps", "",
                     "c74b/eth_rx_deep_20261120_090108"))
        continue
    m = re.match(r"(mbist|mbist_col2) MUTANT (\d+) (reset trace \(ABC bmc3, (\d+) clocks, (\d+) s\)|no reset trace \(No output asserted in (\d+) frames.*; (\d+) s\))", line)
    if m:
        b, i, _, k, t1, f, t2 = m.groups()
        d = "mbist_deep_20261119_184949" if b == "mbist" else "mbist_col2_deep_20261120_105445"
        rows.append(("mbist" if b == "mbist" else "mbist_col2", i, "c74b3267", "own AIG + ABC bmc3 (after BMC 40)",
                     "trace" if k else "none", "%s clocks" % k if k else "none within %s clocks" % f, t1 or t2, "c74b/" + d))
        continue
    m = re.match(r"CTL (eth_rx|pel|mbist)_\S+ MUTANT (\d+) smtbmc BMC to (\d+): PASS \((\d+) s\)", line)
    if m:
        b, i, k, t = m.groups()
        d = {"eth_rx": "eth_rx_ctl_deep_20261120_092939", "pel": "pel_ctl_20261120_092944", "mbist": "mbist_ctl_20261120_104057"}[b]
        ctl.append((b, i, "smtbmc BMC from reset", "%s steps" % k, "no trace (PASS)", t, "c74b/" + d))
        continue
    m = re.match(r"CTL (pel|mbist)_\S+ MUTANT (\d+) no reset trace \(No output asserted in (\d+) frames.*; (\d+) s\)", line)
    if m:
        b, i, k, t = m.groups()
        d = {"pel": "pel_ctl_20261120_092944", "mbist": "mbist_ctl_20261120_104057"}[b]
        ctl.append((b, i, "own AIG + ABC bmc3", "%s clocks" % k, "no trace", t, "c74b/" + d))
        continue
    m = re.match(r"CTL eth_rx_\S+ MUTANT (\d+) reset trace \(ABC bmc3, 0 clocks", line)
    if m:
        ctl.append(("eth_rx", m.group(1), "own AIG + ABC bmc3", "0 clocks", "TRACE at frame 0 without a change: path void", "0",
                    "c74b/eth_rx_ctl_deep_20261120_092939"))

order = ["iso", "su", "por", "pel", "eth_rx", "mbist", "mbist_col2"]
rows.sort(key=lambda r: (order.index(r[0]), int(r[1])))
ctl.sort(key=lambda r: order.index(r[0]))

os.makedirs(out, exist_ok=True)
with open(out + "/reset_traces.tsv", "w") as f:
    f.write("block\tmutant\trtl\tsearch\tresult\tdepth\tseconds\tlog\n")
    for r in rows:
        f.write("\t".join(r) + "\n")
with open(out + "/controls.tsv", "w") as f:
    f.write("block\tno_op_mutant\tpath\tdepth\tresult\tseconds\tlog\n")
    for r in ctl:
        f.write("\t".join(r) + "\n")

def cp(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.getsize(src) > 1_000_000:
        with open(src, "rb") as a, lzma.open(dst + ".xz", "wb", preset=9) as b:
            b.write(a.read())
    else:
        shutil.copy2(src, dst)

for d in C74B_LOGS:
    for fn in os.listdir("%s/logs/%s" % (A, d)):
        cp("%s/logs/%s/%s" % (A, d, fn), "%s/logs/c74b/%s/%s" % (out, d, fn))
for d in int8_logs:
    for fn in os.listdir("%s/logs/%s" % (B, d)):
        cp("%s/logs/%s/%s" % (B, d, fn), "%s/logs/int8/%s/%s" % (out, d, fn))
for s in C74B_SCRIPTS:
    cp("%s/%s" % (A, s), "%s/scripts/c74b/%s" % (out, s))
for s in INT8_SCRIPTS:
    cp("%s/%s" % (B, s), "%s/scripts/int8/%s" % (out, s))
cp(S + "/indaudit/results.txt", out + "/results_c74b.txt")
cp(S + "/indaudit8/results.txt", out + "/results_int8.txt")
print(len(rows), "rows,", len(ctl), "controls;", sum(r[4] == "trace" for r in rows), "traces,", sum(r[4] == "none" for r in rows), "none")
