#!/usr/bin/env python3
# v4 전체 회귀(네 PC, 189 모듈)의 results.xml·로그를 evidence 회귀 형식(summary.tsv + 두 xz 묶음)으로 만드는 도구 (sub2, v2 의 build_reg_evidence.py 를 v4 의 네 PC 폴더에 맞춤)
"""usage: build_reg_evidence_v4.py <out dir>
For each module of FINAL_summary.tsv the run used is the first host of its `runs` column (the
final judgement checked that every run of a module agrees). results.xml and the log come from
that host's folder; make_rc and wall_s from that host's summary.tsv when it has the module."""
import hashlib, io, lzma, os, sys, tarfile, xml.etree.ElementTree as ET

J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
R = J + "/GATE/v3v4_20261222/regress_v4/full"
WM = J + "/GATE/v3v4_20261222/docs_v4/wm_reg"
HOST = {"pc": (R + "/results", R + "/logs", R + "/summary.tsv"),
        "mini": (R + "/mini/results", R + "/mini/logs", R + "/mini/summary.tsv"),
        "taehyun": (R + "/th/results", R + "/th/logs", R + "/th/summary.tsv"),
        "window-mini": (R + "/wm/results", WM + "/logs", WM + "/summary.tsv")}
NAME = {"pc": "this PC (fpga-work)", "mini": "linux-mini", "taehyun": "taehyun", "window-mini": "window-mini (WSL)"}
TREE = "src 8c316b21 (commit 9cae4381, work tree regress_v4_a637e2c4), %s"
out = sys.argv[1]
sha = lambda b: hashlib.sha256(b).hexdigest()
head = "module tests pass fail skip make_rc wall_s test_time_s start end tree_at_start changed_during_run log_sha256 results_xml_sha256 failed_tests skip_reasons".split()
summ = {}
for h, (_, _, s) in HOST.items():
    summ[h] = {}
    if os.path.exists(s):
        for line in open(s):
            r = line.rstrip("\n").split("\t")
            if len(r) >= 7:
                summ[h][r[0]] = r
rows, xmls, logs, notes = [], {}, {}, []
for line in list(open(R + "/FINAL_summary.tsv"))[1:]:
    m, tests, p_, f_, s_, runs = line.rstrip("\n").split("\t")
    h = runs.split(",")[0]
    xd, ld, _ = HOST[h]
    xb = open(os.path.join(xd, m + ".xml"), "rb").read()
    lp = os.path.join(ld, m + ".log")
    lb = open(lp, "rb").read() if os.path.exists(lp) else b""
    if not lb:
        notes.append(f"{m}: no log from {NAME[h]}")
    n = p = f = s = 0; t = 0.0; failed = []; skips = []
    for tc in ET.fromstring(xb).iter("testcase"):
        n += 1; t += float(tc.get("time", 0))
        sk = tc.find("skipped")
        if sk is not None:
            s += 1; skips.append(f"{tc.get('name')}: {(sk.get('message') or '').strip()}")
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1; failed.append(tc.get("name"))
        else:
            p += 1
    assert [str(n), str(p), str(f), str(s)] == [tests, p_, f_, s_], (m, tests, p_, f_, s_, n, p, f, s)
    sr = summ[h].get(m)
    rc, wall = (sr[5], sr[6]) if sr else ("", "")
    if not sr:
        notes.append(f"{m}: no line in the summary of {NAME[h]} (make_rc and wall_s empty)")
    rows.append([m, n, p, f, s, rc, wall, f"{t:.0f}", "", "", TREE % NAME[h] + ("; also run on " + ", ".join(NAME[x] for x in runs.split(",")[1:]) + ", same result" if "," in runs else ""), "", sha(lb) if lb else "", sha(xb), ",".join(failed), " | ".join(skips)])
    xmls[m + ".xml"] = xb
    if lb:
        logs[m + ".log"] = lb
rows.sort(key=lambda r: r[0])
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "summary.tsv"), "w") as fo:
    fo.write("\t".join(head) + "\n")
    for r in rows:
        fo.write("\t".join(str(x) for x in r) + "\n")
def pack(name, files):
    bio = io.BytesIO()
    with tarfile.open(fileobj=bio, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for k in sorted(files):
            ti = tarfile.TarInfo(k); ti.size = len(files[k]); ti.mtime = 0; ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(files[k]))
    open(os.path.join(out, name), "wb").write(lzma.compress(bio.getvalue(), preset=9))
pack("results_xml.tar.xz", xmls); pack("logs.tar.xz", logs)
tot = [sum(int(r[i]) for r in rows) for i in (1, 2, 3, 4)]
for x in notes:
    print("NOTE " + x)
print(f"runs {len(rows)} tests {tot[0]} pass {tot[1]} fail {tot[2]} skip {tot[3]} nonzero_rc {sum(1 for r in rows if r[5] not in ('0', ''))} logs {len(logs)}")
