#!/usr/bin/env python3
# 3 차 재생 묶음(board3)을 만드는 도구: 1·2 차에 없고, 파이프라인이 끝나 READY 이며, 시뮬레이션에서 공유 핀 동시 구동(값이 다른 겹침)이 0 인 행만 모음 (sub2, 12-25)
"""usage: assemble_board3.py <board_rest folder> [--dry]
Sources: table_a.tsv (READY), the overlap screen (fetch/wm/overlap.tsv and overlap_local.tsv), the pipeline outputs in . and fetch/*.
A row goes in when it is READY, its overlap line says differ 0, and it is in neither board1 nor board2. Its input control goes in
only if it is the one-bit kind (try 0). Writes board3/{replay,boardtab,play,plan,rexp,log} and rows_rest3_summary.tsv; prints
the rows left out with the reason."""
import csv, json, os, re, shutil, sys

B = os.path.abspath(sys.argv[1]); dry = "--dry" in sys.argv; os.chdir(B)
SRC = [".", "fetch/lm", "fetch/wm"]
T = {r["job"]: r for r in csv.DictReader(open("table_a.tsv"), delimiter="\t")}
J = {r["job"]: r for r in csv.DictReader(open("jobs.tsv"), delimiter="\t")}
ov = {}
for f in ("fetch/wm/overlap.tsv", "overlap_local.tsv"):
    if os.path.exists(f):
        for l in open(f):
            j, r = l.rstrip("\n").split("\t", 1); p = r.split()
            if p[:1] == ["OVERLAP"] and len(p) > 5: ov[j] = int(p[5])
done = set()
for b, rf in (("board1", "rest1_rows.tsv"), ("board2", "rest2_rows.tsv"), ("board2", "rest2_diag_rows.tsv")):
    for l in open("%s/replay/%s" % (b, rf)):
        if "\town" in l: done.add(l.split("\t")[0].split("__in")[0])


def src_of(j):
    for s in SRC:
        p = "%s/log/%s.pipe.txt" % (s, j)
        if os.path.exists(p) and "PIPE_DONE" in open(p, errors="replace").read(): return s, open(p, errors="replace").read()
    return None, ""


take, left = [], []
for j, r in T.items():
    if j in done or r["status"].startswith("SKIP"): continue
    if r["status"] != "READY": left.append((j, r["status"][:110])); continue
    if j not in ov: left.append((j, "no overlap result yet")); continue
    if ov[j] > 0: left.append((j, "shared pin driven by both sides at once with different values in %d clocks (the limit of the five FAIL rows of the first set)" % ov[j])); continue
    take.append(j)
print("TAKE", len(take), " ".join(take))
for j, why in left: print("LEFT", j, why)
if dry: sys.exit(0)
D = "board3"
for d in ("replay", "boardtab", "play", "plan", "rexp", "log"): os.makedirs("%s/%s" % (D, d), exist_ok=True)
own, inn = [], []
for j in take:
    s, t = src_of(j); fw = J[j]["firmware"]
    try0 = bool(re.search(r"^NEG_INPUT \S+ load.*top bit", t, re.M))
    for k in [j] + ([j + "__in"] if try0 else []):
        shutil.copy("%s/boardtab/%s.tsv" % (s, k), "%s/boardtab/" % D); shutil.copy("%s/play/%s.json" % (s, k), "%s/play/" % D)
        x = json.load(open("%s/plan/%s.json" % (s, k))); x["play_json"] = "nf/play/%s.json" % k; json.dump(x, open("%s/plan/%s.json" % (D, k), "w"))
    for f in [j + ".json", j + "_neg.json"] + ([j + "__in.predict"] if try0 else []): shutil.copy("%s/rexp/%s" % (s, f), "%s/rexp/" % D)
    shutil.copy("%s/log/%s.pipe.txt" % (s, j), "%s/log/" % D)
    own.append((j, fw)); inn += [(j, fw)] if try0 else []
L = ["# 남은 펌웨어 3 차 행 표(12-25, sub2): 대조 055·000, own 행(기대값 음성 <기대값>_neg.json), ownin 행(1 bit 판만)", "job\tfirmware\tkind\tplay\tref\tila_pos",
     "055_jtag_idcode\tjtag_idcode.pe\tsigrok\tadd14c/boardtab/055_jtag_idcode.tsv\texpect/055_jtag_idcode.json\t1024", "000_abz\tabz.pe\tsigrok\tadd14c/boardtab/000_abz.tsv\texpect/000_abz.json\t1024"]
L += ["%s\t%s\town\tnf/boardtab/%s.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f in own]
L += ["%s__in\t%s\townin\tnf/boardtab/%s__in.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f in inn]
open("%s/replay/rest3_rows.tsv" % D, "w").write("\n".join(L) + "\n")
with open("%s/rows_rest3_summary.tsv" % D, "w") as o:
    o.write("job\tfirmware\tclocks\ttable_rows\twindows\tinput_control\n")
    for j, f in own:
        d = json.load(open("%s/plan/%s.json" % (D, j))); n = sum(1 for _ in open("%s/boardtab/%s.tsv" % (D, j)))
        pr = open("%s/rexp/%s__in.predict" % (D, j)).read().split()[1] if (j, f) in inn else "-"
        o.write("%s\t%s\t%s\t%d\t%d\t%s\n" % (j, f, d["end_clk"], n, len(d["windows"]), pr))
print("BOARD3 own %d ownin %d" % (len(own), len(inn)))
