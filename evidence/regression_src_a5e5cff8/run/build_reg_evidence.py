#!/usr/bin/env python3
# 원격 세 곳의 5.2 회귀 결과(results.xml, 로그)를 기존 evidence 회귀 형식(summary.tsv + 두 xz 묶음)으로 만드는 도구
import hashlib, io, lzma, os, sys, tarfile, xml.etree.ElementTree as ET
fetch, out = sys.argv[1], sys.argv[2]
hosts = [("r52_mbcf_lm", "linux-mini"), ("r52_mbcf_lm2", "linux-mini"), ("r52_mbcf_wm", "window-mini")]
sha = lambda b: hashlib.sha256(b).hexdigest()
head = "module tests pass fail skip make_rc wall_s test_time_s start end tree_at_start changed_during_run log_sha256 results_xml_sha256 failed_tests skip_reasons".split()
rows, xmls, logs = [], {}, {}
for tag, host in hosts:
    d = os.path.join(fetch, "x_" + tag)
    for line in open(os.path.join(d, "summary.tsv")):
        r = line.rstrip("\n").split("\t")
        m, rc, wall = r[0], r[5], r[6]
        xb = open(os.path.join(d, "results", m + ".xml"), "rb").read()
        lb = open(os.path.join(d, "logs", m + ".log"), "rb").read()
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
        assert [str(n), str(p), str(f), str(s)] == r[1:5], (m, r[1:5], n, p, f, s)
        rows.append([m, n, p, f, s, rc, wall, f"{t:.0f}", "", "", f"src a5e5cff8 ({host}:{tag})", "", sha(lb), sha(xb), ",".join(failed), " | ".join(skips)])
        xmls[m + ".xml"], logs[m + ".log"] = xb, lb
rows.sort(key=lambda r: r[0])
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "summary.tsv"), "w") as fo:
    fo.write("\t".join(head) + "\n")
    for r in rows: fo.write("\t".join(str(x) for x in r) + "\n")
def pack(name, files):
    bio = io.BytesIO()
    with tarfile.open(fileobj=bio, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for k in sorted(files):
            ti = tarfile.TarInfo(k); ti.size = len(files[k]); ti.mtime = 0; ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(files[k]))
    open(os.path.join(out, name), "wb").write(lzma.compress(bio.getvalue(), preset=9))
pack("results_xml.tar.xz", xmls); pack("logs.tar.xz", logs)
tot = [sum(int(r[i]) for r in rows) for i in (1, 2, 3, 4)]
print(f"runs {len(rows)} tests {tot[0]} pass {tot[1]} fail {tot[2]} skip {tot[3]} nonzero_rc {sum(1 for r in rows if r[5] != '0')}")
