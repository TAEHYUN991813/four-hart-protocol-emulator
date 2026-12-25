#!/usr/bin/env python3
# USB 재열거 보드 시험의 실행 폴더를 저장소 증거 폴더와 receipt 로 옮기는 도구: 등록 해시 대조, 판정기 재실행 대조(사본에서도), 개인 문자열 가림
"""usage: python3 -B build_usb_evidence.py <run folder> <registration folder> <PREREG file> <judge file> <summary.md> <claims line file> <output dir> [cause folder]
   Writes <output dir>/evidence/<name>/ and <output dir>/evidence/receipts/<name>.json. <claims line file>: one JSON object with name, proves, bit."""
import hashlib, json, os, re, shutil, socket, subprocess, sys
J = "<work>"
RUN, REG, PRE, JUDGE, SUMMARY, META, OUT = (sys.argv[1:4] + sys.argv[4:8]); CAUSE = sys.argv[8] if len(sys.argv) > 8 else None
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
meta = json.load(open(META)); NAME = meta["name"]; EV = OUT + "/evidence/" + NAME; PP = EV + ".partial"


def refuse(why):
    print("EVIDENCE_REFUSED", why); sys.exit(2)


if os.path.exists(EV):
    refuse(EV + " exists")
shutil.rmtree(PP, ignore_errors=True); os.makedirs(PP); orig = []
judge = lambda d: subprocess.run([sys.executable, "-B", REG + "/" + JUDGE, d], capture_output=True, text=True).stdout
again = judge(RUN)
if again != txt(RUN + "/judge.txt"):
    refuse("the judge's text differs from judge.txt")
table = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", txt(REG + "/" + PRE), re.M)
here = lambda n: J + n[1:] if n.startswith("J/") else os.path.join(REG, "../board_usb_reenum_20261225", n[2:]) if n.startswith("A/") else REG + "/" + n[2:]
bad = [n for n, h in table if sha(rd(here(n))) != h]
ran = [n for n, h in table if os.path.isfile(RUN + "/05_scripts/" + os.path.basename(n)) and sha(rd(RUN + "/05_scripts/" + os.path.basename(n))) != h]
if len(table) < 14 or bad or ran:
    refuse("registered files: %d, changed since %s, not the ones that ran %s" % (len(table), bad, ran))
if rd(RUN + "/05_scripts/" + PRE) != rd(REG + "/" + PRE) or os.stat(REG + "/" + PRE + ".ots").st_mtime > os.stat(RUN + "/03_logs/load.txt").st_mtime:
    refuse("the registration is not the stamped one, or the stamp is later than the load")


def put(src, dst):
    d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(src, d); orig.append((dst, sha(rd(src))))


def write(dst, s):
    d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); open(d, "w", encoding="utf8").write(s)


for f in (PRE, PRE + ".ots"):
    put(REG + "/" + f, "registration/" + f)
write("registration_check.txt", "# %d of %d files of the registration's table are the same at build time, and the ones that ran are the same\n" % (len(table), len(table)) + "".join("OK  %s  %s\n" % (h, n) for n, h in table))
for r, ds, fs in os.walk(RUN):
    ds[:] = sorted(x for x in ds if x != "05_scripts")
    for f in sorted(fs):
        put(os.path.join(r, f), "run/" + os.path.relpath(os.path.join(r, f), RUN))
put(REG + "/runner_stdout.txt", "run/runner_stdout.txt")
for n, h in table:
    if not n.endswith((".bit", ".ltx", ".out", ".txt", ".md")):
        put(here(n), "tools/" + ("selftest/" if "selftest" in n else "build/" if "02_FPGA_BUILD" in n else "") + os.path.basename(n))
if CAUSE:
    for r, ds, fs in os.walk(CAUSE):
        for f in sorted(fs):
            if not f.endswith(".pyc"):
                put(os.path.join(r, f), "cause/" + os.path.relpath(os.path.join(r, f), CAUSE))
put(os.path.abspath(__file__), "tools/build_usb_evidence.py")
bit = next(here(n) for n, h in table if n.endswith(".bit"))
if hashlib.md5(rd(bit)).hexdigest() != meta["bit"]:
    refuse("bit md5")
write("bitstream.sha256", "%s  %s\n%s  %s (md5)\n" % (sha(rd(bit)), os.path.basename(bit), meta["bit"], os.path.basename(bit)))
write("original_files.sha256", "".join("%s  ./%s\n" % (h, d) for d, h in orig))
# private strings: the rules of the CAN evidence, the PC's name, and the USB ids of the PC's other devices (a label per id, the same in every list)
PC = socket.gethostname().encode(); A = b"auto" + b"nics"; ADDR = rb"(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}"
SUBS = [(re.compile(a), b) for a, b in ((re.escape(J.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"), (rb"/home" rb"/xilinx\b", b"<board home>"),
        (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"), (rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b", b"<account>@<address>"), (rb"\b" + ADDR + rb"\b", b"<private address>"),
        (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (re.escape(PC), b"<pc>"), (re.escape(A), b"linux-mini"))]
LEFT = [re.compile(x) for x in (rb"/home" rb"/[A-Za-z0-9_]", re.escape(A), rb"@(?:\d{1,3}\.){3}\d{1,3}", rb"\b" + ADDR + rb"\b", rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/", re.escape(PC))]
ids = {}
for f in ("usb_before.txt", "usb_last.txt", "usb_after.txt"):
    for x in re.findall(r"\b[0-9a-f]{4}:[0-9a-f]{4}\b", txt(RUN + "/03_logs/" + f)):
        if x != "1209:0001":
            ids.setdefault(x, "<id %02d>" % (len(ids) + 1))
red = []
for r, ds, fs in os.walk(PP):
    for f in sorted(fs):
        p = os.path.join(r, f); rel = os.path.relpath(p, PP)
        if rel.startswith("registration/"):
            continue
        b = rd(p); c = b; n = 0
        for rx, new in SUBS:
            c, k = rx.subn(new, c); n += k
        if re.search(r"usb_(before|last|after)\.txt$", rel):
            for x, lab in ids.items():
                n += c.count(x.encode()); c = c.replace(x.encode(), lab.encode())
        if n:
            open(p, "wb").write(c); red.append("%s\t%s\t%d\t%s\n" % (rel, sha(b), n, sha(c)))
write("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join(sorted(red)))
if [x.replace(PC.decode(), "<pc>") for x in again.splitlines()] != judge(PP + "/run").splitlines():
    print(judge(PP + "/run")); refuse("the judge on the copy differs")
write("rerun/judge.txt", judge(PP + "/run"))
shutil.copyfile(SUMMARY, PP + "/summary.md")
files = sorted(os.path.relpath(os.path.join(r, f), PP) for r, _, fs in os.walk(PP) for f in fs)
left = ["%s: %r" % (f, x.group(0)[:40]) for f in files if not f.startswith("registration/") for rx in LEFT for x in rx.finditer(rd(PP + "/" + f))]
if left:
    print("\n".join(left[:20])); refuse("%d private strings left" % len(left))
write("files.sha256", "".join("%s  ./%s\n" % (sha(rd(PP + "/" + f)), f) for f in files)); os.rename(PP, EV); files.append("files.sha256")
rec = {"run": NAME, "claims": ["C7"], "proves": meta["proves"], "date": "2026-12-25",
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"},
       "artifact": {"kind": "FPGA board run", "bit": meta["bit"]}, "result": {"summary": again.strip().splitlines()[-1]},
       "reproduce": meta["reproduce"], "outside": [], "files": {"%s/%s" % (NAME, f): sha(rd(EV + "/" + f)) for f in sorted(files)}}
os.makedirs(OUT + "/evidence/receipts", exist_ok=True)
json.dump(rec, open(OUT + "/evidence/receipts/" + NAME + ".json", "w"), indent=1, ensure_ascii=False)
print("EVIDENCE_DONE", EV, "files", len(files), "redacted", len(red), again.strip().splitlines()[-1])
