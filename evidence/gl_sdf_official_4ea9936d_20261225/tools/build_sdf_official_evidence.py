# 공식 배치 SDF 게이트 수준 시험 15 run 의 기록을 저장소 증거 폴더 모양으로 옮기고 개인 문자열을 바꾸는 도구: 결과 파일의 개수가 done.txt 줄과 같을 때만 만듦
# usage: build_sdf_official_evidence.py <run folder of the registration> <folder of the fetched run files> <evidence folder to write>
# The fetched folder holds, per run, results.xml, run.log, convert.txt, netlist.md5, portfix.txt and netlist_rename.txt
# copied read-only from the remote run folders, and remote_hashes.txt (md5sum of each annot.sdf and sha256sum of each
# run.log, made on the remote machine). Inputs are only read. Exit 0 done, 2 refused, 3 a private string remains
# outside registration/.
import gzip, hashlib, lzma, os, re, shutil, sys
import xml.etree.ElementTree as ET
sys.dont_write_bytecode = True
SRC, FETCH, OUT = (os.path.abspath(a) for a in sys.argv[1:4])
W = "/mnt" + "/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
SDF = W + "/GATE/v3v4_20261222/official_ci_v4_gdslogs_20261225/x/runs/wokwi/final/sdf"
CORNERS = {"fast": "nom_fast_1p32V_m40C", "typ": "nom_typ_1p20V_25C", "slow": "nom_slow_1p08V_125C"}
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.escape(W.encode()), b"<work>"), (rb"/mnt" rb"/ext/[A-Za-z0-9_.-]+", b"<other work>"),
        (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"),
        (rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b", b"<account>@<address>"),
        (rb"\b(?:10|100|172|192)\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", b"<private address>")]
PRIVATE = [rb"/ho" rb"me/", rb"/mn" rb"t/ext", rb"[A-Za-z0-9_.+-]@(?:\d{1,3}\.){3}\d{1,3}",
           rb"[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.(?:com|net|org|kr|ac\.kr)\b", rb"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"]


def refuse(why, rc=2):
    print("SDF_OFFICIAL_EVIDENCE_REFUSED", why); sys.exit(rc)


def redact(b):
    n = 0
    for rx, to in SUBS:
        b, k = re.subn(rx, to, b); n += k
    return b, n


orig, reds = [], []


def put(dst, data, keep=False):
    """keep: byte for byte (registration/); otherwise private strings replaced"""
    p = os.path.join(OUT, dst); os.makedirs(os.path.dirname(p), exist_ok=True)
    orig.append((dst, sha(data)))
    if not keep:
        new, n = redact(data)
        if n:
            reds.append((dst, sha(data), n, sha(new)))
        data = new
    open(p, "wb").write(data)


# 1. the registered files are the ones the run used
sums = {}
for line in open(SRC + "/SHA256SUMS_sdf_official_v4.txt"):
    h, f = line.split(None, 1); sums[f.strip()] = h
for f, h in sums.items():
    if sha(rd(os.path.normpath(os.path.join(SRC, f)))) != h:
        refuse(f"{f} is not the registered file")

# 2. the done lines against each results.xml
done = [l for l in open(SRC + "/done.txt") if " REMOTE_GL " in l]
if len(done) != 15:
    refuse(f"{len(done)} REMOTE_GL lines in done.txt, not 15")
summary = []
for l in done:
    m = re.match(r"(\S+) (\S+) REMOTE_GL (\S+) rc=(\d+) TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+) sdf_errors=(\d+) ", l)
    if not m:
        refuse("a done line has another form: " + l)
    run = m[3]; x = ET.parse(f"{FETCH}/{run}/results.xml").getroot()
    cases = x.findall(".//testcase"); fails = [c for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skips = [c for c in cases if c.find("skipped") is not None]
    # cocotb lists the tests the filter left out as skipped; the runner's TESTS counts only those that ran
    if (len(cases) - len(skips), len(fails)) != (int(m[5]), int(m[7])) or m[9] != "0":
        refuse(f"{run}: results.xml gives {len(cases) - len(skips)} tests run, {len(fails)} failures; done.txt {m[5]}, {m[7]}")
    summary.append(f"{l.split(' ', 2)[2].strip()} [done.txt {m[1]}, key {m[2]}]\n")

# 3. registration/: byte for byte
for f in ("PREREG_sdf_official_v4.md", "PREREG_sdf_official_v4.md.ots", "SHA256SUMS_sdf_official_v4.txt",
          "SHA256SUMS_sdf_official_v4.txt.ots", "started.txt", "done.txt", "RESULT_partial_0615.md",
          "RESULT_all15_0737.md", "NOTE_progress.md"):
    put("registration/" + f, rd(f"{SRC}/{f}"), keep=True)

# 4. tools, comparison, tap lines, queue logs (private strings replaced)
for f in ("remote_gl_tc_pf_v4.sh", "queue_off.sh", "wait_off.sh", "queue_off_list.txt", "nl_names_4ea9936d.py", "sdf_compare.py"):
    put("tools/" + f, rd(f"{SRC}/{f}"))
for f in ("sdf_compare_ours_vs_official.txt", "t1fix_ours_tap.txt", "t1fix_official_tap.txt"):
    put(f, rd(f"{SRC}/{f}"))
for f in sorted(os.listdir(SRC + "/logs")):
    put("queue_logs/" + f, rd(f"{SRC}/logs/{f}"))

# 5. runs: small files, run.log as xz -9 after the replacements
facts = []; rh = {}
for line in open(FETCH + "/remote_hashes.txt"):
    h, p = line.split(None, 1); rh[p.strip()] = h
for l in done:
    run = l.split()[3]
    for f in ("results.xml", "convert.txt", "netlist.md5", "portfix.txt", "netlist_rename.txt"):
        put(f"{run}/{f}", rd(f"{FETCH}/{run}/{f}"))
    log = rd(f"{FETCH}/{run}/run.log")
    if sha(log) != rh.get(run + "/run.log"):
        refuse(f"{run}/run.log differs from the hash made on the remote machine")
    facts.append(f"{sha(log)}  {len(log)}  {run}/run.log\n")
    new, n = redact(log); orig.append((f"{run}/run.log.xz", sha(log)))
    reds.append((f"{run}/run.log (inside run.log.xz)", sha(log), n, sha(new)))
    open(f"{OUT}/{run}/run.log.xz", "wb").write(lzma.compress(new, preset=9))
put("summary.txt", "".join(summary).encode())
put("log_facts.txt", "".join(facts).encode())

# 6. the official SDF files, gzip -9 without name and time, and the md5 of each run's converted SDF
src_lines = []
for c, d in CORNERS.items():
    f = f"tt_um_taehyun9999_protocol_emulator__{d}.sdf"; b = rd(f"{SDF}/{d}/{f}")
    if sha(b) not in sums.values():
        refuse(f"{f} is not the registered SDF")
    src_lines.append(f"{sha(b)}  {len(b)}  {d}/{f}\n")
    p = f"{OUT}/sdf/{d}/{f}.gz"; os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as o, gzip.GzipFile(filename="", mode="wb", fileobj=o, compresslevel=9, mtime=0) as g:
        g.write(b)
    orig.append((f"sdf/{d}/{f}.gz", sha(rd(p))))
put("sdf/source.sha256", "".join(src_lines).encode())
annot = [l for l in open(FETCH + "/remote_hashes.txt") if l.rstrip().endswith("/annot.sdf")]
for c in CORNERS:
    if len({l.split()[0] for l in annot if l.split()[1].startswith(c + "_")}) != 1:
        refuse(f"the {c} runs did not read one converted SDF")
put("sdf/annot_sdf.md5", "".join(annot).encode())

# 7. this tool, the lists, and the private-string check
put("tools/build_sdf_official_evidence.py", rd(os.path.abspath(__file__)))
open(f"{OUT}/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "".join(f"{a}\t{b}\t{n}\t{c}\n" for a, b, n, c in reds))
open(f"{OUT}/original_files.sha256", "w").write("".join(f"{h}  ./{p}\n" for p, h in sorted(orig)))
left = []
for root, _, fs in os.walk(OUT):
    for f in fs:
        p = os.path.join(root, f); rel = os.path.relpath(p, OUT)
        if rel.startswith("registration/") or rel == "files.sha256":
            continue
        b = lzma.decompress(rd(p)) if p.endswith(".xz") else gzip.decompress(rd(p)) if p.endswith(".gz") else rd(p)
        left += [f"{rel}: {rx.decode()}" for rx in PRIVATE if re.search(rx, b)]
files = sorted(os.path.relpath(os.path.join(r, f), OUT) for r, _, fs in os.walk(OUT) for f in fs if f != "files.sha256")
open(f"{OUT}/files.sha256", "w").write("".join(f"{sha(rd(os.path.join(OUT, p)))}  ./{p}\n" for p in files))
if left:
    print("\n".join(left)); refuse("a private string remains", 3)
print(f"SDF_OFFICIAL_EVIDENCE DONE {len(files) + 1} files, {len(reds)} files with replacements")
