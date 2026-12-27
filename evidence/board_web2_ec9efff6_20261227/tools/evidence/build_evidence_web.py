#!/usr/bin/env python3
# 웹 시험의 실행 폴더, 개발 폴더, 등록문으로 저장소의 증거 폴더, facts.json, receipt, evidence/README.md 의 표 한 줄을 만드는 도구 (build_evidence_dap.py 의 꼴)
"""usage: python3 -B build_evidence_web.py <repository> <run folder> <folders of the development runs, joined by commas, or -> [first=<run folder of a first attempt that a tool ended>]
The verdict may be FAIL: the folder is made all the same and names every row that did not pass. A run whose judge did not speak to the end is
no evidence of a result: the tool stops with exit code 2 and writes nothing."""
import datetime
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile

sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(H)
a = [x for x in sys.argv[1:] if not x.startswith("first=")]
first = [os.path.abspath(x[6:]) for x in sys.argv[1:] if x.startswith("first=")]
if len(a) != 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
PRE = "PREREG_web.md"


def rd(p):
    with open(p, "rb") as f:
        return f.read()


def txt(p):
    return rd(p).decode("utf8", "replace")


def sha(b):
    return hashlib.sha256(b).hexdigest()


need = [run + "/judge.txt", run + "/RESULT_lines.txt", run + "/plan.tsv", run + "/05_scripts/judge_web.py", KIT + "/" + PRE, KIT + "/" + PRE + ".ots", KIT + "/notes/notes_public.txt", KIT + "/sim/results/judge_sim.txt"] + [d + "/judge.txt" for d in devs]
lost = [x for x in need if not os.path.exists(x)]
if not lost and not re.search(r"^WEB_JUDGE (PASS|FAIL) ", txt(run + "/judge.txt"), re.M):
    lost = [run + "/judge.txt: the line WEB_JUDGE"]
if lost:
    print("STOP: missing", lost, "- nothing was written")
    sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]
NAME, DATE = "board_web2_ec9efff6_" + DAY, "%s-%s-%s" % (DAY[:4], DAY[4:6], DAY[6:])
EV = "%s/evidence/%s" % (repo, NAME)
if os.path.exists(EV):
    shutil.rmtree(EV)
SUBS = [(re.compile(p), r) for p, r in (
    (rb"<board home>", b"<board home>"), (rb"xilinx@[0-9.]+", b"<board>"), (rb"192\.168\.2\.\d+", b"<board address>"), (rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+", rb"\1<JTAG cable serial>"),
    (rb"(JTAG\+3Serial_)[0-9A-Za-z]+", rb"\1<serial>"), (rb"<bench PC>", b"<bench PC>"), (rb"<second PC>", b"<second PC>"), (rb"<home>\b", b"<home>"),
    (rb"<work>", b"<work>"), (rb"<tmp>", b"<tmp>"))]
orig, red = [], []


def clean(src, dst, where=""):
    """The bytes without addresses and serial numbers; the hash of the original goes into the list."""
    b = c = rd(src)
    n = 0
    if not src.endswith((".pcap", ".png")):
        for p, r in SUBS:
            c, k = p.subn(r, c)
            n += k
    if n and dst.startswith("registration/"):
        sys.exit("STOP: %s holds a string that must not be shown, and a stamped text cannot be changed" % src)
    orig.append("%s  ./%s%s" % (sha(b), dst, where if b else "   (empty: not copied)"))
    if n:
        red.append("%s\t%s\t%d\t%s" % (dst, sha(b), n, sha(c)))
    return c


def put(src, dst):
    c = clean(src, dst)
    if c:
        os.makedirs(os.path.dirname(EV + "/" + dst), exist_ok=True)
        with open(EV + "/" + dst, "wb") as f:
            f.write(c)


def pack(base, parts, dst):
    """Raw records of a run in one archive, always the same bytes for the same files."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for part in parts:
            for d, dirs, fs in os.walk(base + "/" + part):
                dirs.sort()
                for f in sorted(fs):
                    rel = os.path.relpath(os.path.join(d, f), base)
                    c = clean(os.path.join(d, f), os.path.dirname(dst) + "/" + rel, "   (in %s)" % os.path.basename(dst))
                    i = tarfile.TarInfo(rel)
                    i.size = len(c)
                    tar.addfile(i, io.BytesIO(c))
    os.makedirs(os.path.dirname(EV + "/" + dst), exist_ok=True)
    with open(EV + "/" + dst, "wb") as f:
        f.write(lzma.compress(out.getvalue(), preset=9))


def folder(base, dst):
    for f in ("plan.tsv", "images_web.json", "RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(base + "/" + f):
            put(base + "/" + f, dst + "/" + f)
    pack(base, ("run_main", "03_logs"), dst + "/records.tar.xz")


# ---- the copy
for f in (PRE, PRE + ".ots"):
    put(KIT + "/" + f, "registration/" + f)
folder(run, "run")
for f in ("chrome_1.png", "chrome_2.png", "chrome_dom.txt"):
    if os.path.exists(run + "/run_main/chrome_3M/" + f):
        put(run + "/run_main/chrome_3M/" + f, "run/" + f)
for d in first:
    folder(d, "first_attempt")
for d in devs:
    folder(d, "development/" + os.path.basename(d))
for d, dirs, fs in os.walk(run + "/05_scripts"):
    dirs.sort()
    for f in sorted(fs):
        put(os.path.join(d, f), "tools/" + os.path.relpath(os.path.join(d, f), run + "/05_scripts"))
put(KIT + "/make_prereg.py", "tools/make_prereg.py")
for f in ("build_evidence_web.py", "apply_web_docs.py", "fig_web.py"):
    put(H + "/" + f, "tools/evidence/" + f)
for f in sorted(os.listdir(KIT + "/sim")):
    if os.path.isfile(KIT + "/sim/" + f):
        put(KIT + "/sim/" + f, "simulation/bench/" + f)
for f in sorted(os.listdir(KIT + "/sim/results")):
    put(KIT + "/sim/results/" + f, "simulation/" + f)
put(KIT + "/notes/notes_public.txt", "simulation/notes.txt")

# ---- the judge once more, on this copy
J = txt(run + "/judge.txt")
os.makedirs(EV + "/rerun")
with tarfile.open(EV + "/run/records.tar.xz") as tar:
    work = EV + "/rerun/work"
    tar.extractall(work)
for f in ("plan.tsv", "images_web.json"):
    shutil.copy(EV + "/run/" + f, work + "/" + f)
again = subprocess.run([sys.executable, "-B", EV + "/tools/judge_web.py", work], stdout=subprocess.PIPE, universal_newlines=True).stdout
shutil.rmtree(work)
SAME = again == J
with open(EV + "/rerun/judge.txt", "w") as f:
    f.write(again)

# ---- the registration against the files that ran
BIT = "<work>/02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227/uart/zcu104_demo_p1_strip.bit"
bit = rd(BIT)
MD5 = hashlib.md5(bit).hexdigest()
assert MD5.startswith("ec9efff6")
with open(EV + "/bitstream.sha256", "w") as f:
    f.write("%s  zcu104_demo_p1_strip.bit\n%s  zcu104_demo_p1_strip.bit (md5)\n" % (sha(bit), MD5))
tab, ok, out = re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", txt(KIT + "/" + PRE), re.M), 0, []
for n, h in tab:
    q = run + "/05_scripts/" + n
    got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h
    out.append("%s %s  %s" % ("OK " if got == h else "BAD", h, n))
with open(EV + "/registration/check.txt", "w") as f:
    f.write("# %d of %d files of the registration are the ones that ran\n%s\n" % (ok, len(tab), "\n".join(out)))


# ---- what the judge said: every number below comes from its lines
def said(judge, plan, folder=None):
    def turned(name):
        """All packets in which the bridge turned a bit; the judge's line leaves out the bare ACKs among them, because the chip does not count those."""
        x = re.search(r"\((\d+) with a turned bit\)", txt("%s/run_main/%s/slip_tun.txt" % (folder, name))) if folder else None
        return int(x[1]) if x else 0
    lines = plan.splitlines()
    rows = [dict(zip(lines[0].split("\t"), x.split("\t"))) for x in lines[1:]]
    for r in rows:
        m = re.search(r"^WEB_ROW %s +(PASS|FAIL)  (.*)$((?:\n    .*)*)" % re.escape(r["name"]), judge, re.M)
        r["verdict"], l = (m[1], m[2]) if m else ("no verdict", "")
        r["why"] = (m[3].strip().split("\n")[0].strip() if m and m[3] else "")

        def num(pattern):
            x = re.search(pattern, l)
            return float(x[1]) if x and "." in x[1] else int(x[1]) if x else 0
        r.update(to=num(r"packets to the chip (\d+)"), came=num(r"from the chip (\d+)"), drop=num(r"no room (\d+)"), broken=num(r"broken (\d+)"), again=num(r"sent again (\d+)"),
                 pages=num(r"pages (\d+)"), pings=num(r"pings (\d+)"), median=num(r"median ([\d.]+) ms"), longest=num(r"longest ([\d.]+) ms"))
        r["turned"] = turned(r["name"])
        k = r["kind"].split()
        if k[0] == "ping":                                          # ping prints no time for the smallest sizes, so the amount comes from the plan
            r["pings"] = len(range(int(k[2]), int(k[3]) + 1, int(k[4]))) * int(k[1])
    return rows


rows = said(J, txt(run + "/plan.tsv"), run)
good, ctl = [r for r in rows if not r["name"].startswith("ctl_")], [r for r in rows if r["name"].startswith("ctl_")]
SAID = re.search(r"^WEB_JUDGE (\w+)", J, re.M)[1]
REV = bool(re.search(r"^RTL_REV 0x10$", txt(run + "/RESULT_lines.txt"), re.M))
missed = [(r["name"], r["why"] or r["verdict"]) for r in rows if r["verdict"] != "PASS"]
missed += [] if REV else [("circuit", "it did not report version 0x10")]
missed += [] if SAME else [("copy", "the judge run again on the copy prints other lines")]
missed += [] if ok == len(tab) else [("registration", "%d of its %d files are not the ones that ran" % (len(tab) - ok, len(tab)))]
VERDICT = "FAIL" if missed or SAID != "PASS" else "PASS"
F = {"name": NAME, "verdict": VERDICT, "date": DATE, "words": len(json.loads(txt(run + "/images_web.json"))["web"]["words"]), "pages": sum(r["pages"] for r in good), "pings": sum(r["pings"] for r in good), "turned": sum(r["turned"] for r in good),
     "no_room": sum(r["drop"] for r in good), "controls": [sum(r["verdict"] == "PASS" for r in ctl), len(ctl)], "missed": ["%s: %s" % x for x in missed], "rows": rows}
with open(EV + "/facts.json", "w", encoding="utf8") as f:
    f.write(json.dumps(F, indent=1) + "\n")

# ---- the text
n_ = "{:,}".format
if VERDICT == "PASS":
    HEAD = "The chip answered %s page requests of curl and %s pings of an unchanged Linux, none wrong, and Chrome showed its page." % (n_(F["pages"]), n_(F["pings"]))
else:
    HEAD = "The registered test failed: %d of %d rows passed. What went wrong is listed below." % (sum(r["verdict"] == "PASS" for r in rows), len(rows))
TABLE = "\n".join("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (
    r["name"], n_(int(r["rate"])), "%s pages" % n_(r["pages"]) if r["pages"] else "%s pings" % n_(r["pings"]) if r["pings"] else "Chrome", n_(r["to"]), n_(r["came"]), n_(r["turned"]), n_(r["drop"]),
    "%s / %s" % (r["median"], r["longest"]) if r["median"] else "-", r["verdict"]) for r in good)
images = json.loads(txt(run + "/images_web.json"))
CONTROLS = "\n".join("| `%s` | %s | %s |" % (r["name"], images[r["key"]]["what"], "noticed" if r["verdict"] == "PASS" else "**not as expected**") for r in ctl)
FAILS = "" if not missed else "## What did not pass\n\n%s\n\n" % "\n".join("- `%s`: %s" % x for x in missed)


def earlier(d):
    r = said(txt(d + "/judge.txt"), txt(d + "/plan.tsv"))
    bad = [x["name"] for x in r if x["verdict"] != "PASS"]
    return "| `%s` | %d of %d%s |" % (os.path.basename(d), len(r) - len(bad), len(r), " (not: %s)" % ", ".join(bad) if bad else "")


BEFORE = "" if not devs else "## What ran on the board before\n\nThese runs came before the registration. No number of theirs is used for a claim.\n\n| Folder in `development/` | Rows that passed |\n|---|---|\n%s\n\n" % "\n".join(earlier(d) for d in sorted(devs))


def when(p, form):
    return datetime.datetime.fromtimestamp(os.stat(p).st_mtime).strftime(form)


FAILED_RUN = "web_ec9efff6_20261227_1743"                       # the first registration; its evidence is board_web_ec9efff6_20261227
beside = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"web_ec9efff6_\d{8}_\d{4}", d) and d != os.path.basename(run) and d != FAILED_RUN and d not in [os.path.basename(x) for x in first]]
with open(EV + "/README.md", "w", encoding="utf8") as f:
    f.write(f"""# {NAME}

**{HEAD}** The chip was the submitted design in an FPGA, not silicon.

**The question.** Do the network stack of Linux, ping, curl and Chrome, all unchanged, accept a program of the chip as a web server, without one wrong byte?

**The chip's side.** [`web.pe`](tools/chip/web.pe), {len(images["web"]["words"])} words in one core, does everything from the bits of the serial line up to the page: UART, SLIP, IPv4, ping, TCP and HTTP. After the start nothing else speaks to the chip.

**The partner.** Everything on the PC is code of others, except one small script. It adds and removes the SLIP frame, writes down every packet, and turns single bits in the rows that ask for it.

**What counts.** The rows, their amounts and the rules were [registered](registration/{PRE}) before the run. The judge says `WEB_JUDGE {SAID}`; the verdict of the run is **{VERDICT}**.

**A run before this one failed.** It asked the same with the same amounts and rules, and 14 of its 15 rows were right ([its evidence, with the cause](../board_web_ec9efff6_20261227/README.md)). Our script `slip_tun.py` had ended before the last answer was recorded. It was corrected, and the plan got new seeds; nothing else that takes part in the test has changed. The two runs are not joined.

## What was counted

| Row | Bit rate | Amount | Packets to the chip | From the chip | With a turned bit | No room | Median / longest wait, ms | Verdict |
|---|---|---|---|---|---|---|---|---|
{TABLE}

- **Every packet** from the chip was compared, byte for byte, with the answer that a second description of the rules gives ([`web_model.py`](tools/web_model.py)).
- **Every page** from curl was compared in the same way. In the rows with several clients some requests ask for a page that is not there; the right answer is then a short 404, and it is counted here too. The page shows the number of the visit, counted in the chip, and this number went up by one from page to page.
- **With a turned bit**: the script turned one bit in some packets to the chip. The chip must not answer them, and Linux sends them again.
- **No room**: the chip keeps about four requests. When more come at once it drops them, and Linux sends them again.
- **Chrome** opened the page in a window and clicked the link that sets a pin of the chip ([before](run/chrome_1.png), [after](run/chrome_2.png)).

## The controls

In a control the chip runs a copy of the program with one planted mistake. Linux has to refuse the first four; the judge has to find the last one.

| Row | The mistake | Result |
|---|---|---|
{CONTROLS}

{FAILS}{BEFORE}## What this run does not show

- One PC, one kernel, one serial converter and one FPGA were used.
- This is not a full TCP. The chip keeps no table of connections, its first sequence number is the client's own (RFC 9293 does not allow that), it never sends again by itself, and it closes after one answer. A bare ACK to a closed port gets no reset.
- A repeated request keeps its visit number only while it is among the last 32.
- The bits were turned before the packets went to the serial line. Errors on the wire itself were not made.
- The pin that the page sets does not leave the FPGA in this build; its level was read from a register.

## How it was done

- The time stamp of the [registration](registration/{PRE}) was made at {when(KIT + "/" + PRE + ".ots", "%H:%M:%S on %Y-%m-%d")}; the bit was loaded at {when(run + "/03_logs/load.txt", "%H:%M") if os.path.exists(run + "/03_logs/load.txt") else "?"} and the judge spoke at {when(run + "/judge.txt", "%H:%M")} (KST). {"Not the only run (not copied here: %s)" % ", ".join(beside) if beside else "Run once under this registration"}{", after a first attempt that a tool ended (`first_attempt/`)" if first else ""}.
- The same scripts ran before with the simulated chip and the same Linux ([the judge's lines](simulation/judge_sim.txt), [notes, with what failed](simulation/notes.txt)).
- The judge run again on this copy prints {"the same lines" if SAME else "**other lines**"} ([`rerun/judge.txt`](rerun/judge.txt)). {ok} of {len(tab)} files of the registration are the ones that ran ([check](registration/check.txt)).

Count again, in this folder: `mkdir /tmp/web && tar xJf run/records.tar.xz -C /tmp/web && cp run/plan.tsv run/images_web.json /tmp/web && python3 tools/judge_web.py /tmp/web`. The archive holds the pcap file of every row, which Wireshark opens. Addresses, home folders and serial numbers in text files were replaced (`redactions.tsv`; `original_files.sha256` has the hashes from before). The bit is not copied (`bitstream.sha256`).
""")
with open(EV + "/original_files.sha256", "w") as f:
    f.write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n")
with open(EV + "/redactions.tsv", "w") as f:
    f.write("file\tsha256_before\treplacements\tsha256_after\n" + "".join(x + "\n" for x in red))

# ---- receipt, and one row in evidence/README.md
fl = sorted(os.path.relpath(os.path.join(d, x), EV) for d, _, fs in os.walk(EV) for x in fs)
SHORT = "%s page requests of curl and %s pings, up to 3,000,000 bit/s; %d of %d rows passed; %d of %d controls noticed" % (n_(F["pages"]), n_(F["pings"]), sum(r["verdict"] == "PASS" for r in rows), len(rows), *F["controls"])
WHY = "; ".join(F["missed"])
rec = {"run": NAME, "claims": ["C7"], "date": DATE, "proves": ("" if VERDICT == "PASS" else "Verdict FAIL. ") + "The chip (the submitted RTL as an FPGA emulation) as a small web server on a serial line; the partner is the network stack of Linux with ping, curl and Chrome, unchanged: " + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": MD5},
       "result": {"summary": "%s: %s%s" % (VERDICT, re.search(r"^WEB_JUDGE .*$", J, re.M)[0], " (%s)" % WHY[:600] if WHY else "")},
       "reproduce": "tools/run_web.sh with the registered files; tools/judge_web.py on run/records.tar.xz (README.md of the folder)", "outside": [], "notes": "The partner, not written by us: Linux, iputils ping, curl and Google Chrome (versions in run/records.tar.xz, 03_logs/versions.txt).",
       "files": {NAME + "/" + x: sha(rd(EV + "/" + x)) for x in fl}}
with open("%s/evidence/receipts/%s.json" % (repo, NAME), "w", encoding="utf8") as f:
    f.write(json.dumps(rec, indent=1, ensure_ascii=False))
row = "| `%s` | C7 | The chip as a small web server on a serial line, for the unchanged network stack of Linux with ping, curl and Chrome; rows, amounts and rules registered before the run | bit `ec9efff6`, `src/` `8c316b21` | %s. %s |" % (NAME, VERDICT, SHORT)
L = [x for x in txt(repo + "/evidence/README.md").split("\n") if not x.startswith("| `%s` |" % NAME)]
at = [i for i, x in enumerate(L) if x.startswith("| `board_parts_8c316b21_")]
L.insert(at[-1] + 1, row)
with open(repo + "/evidence/README.md", "w", encoding="utf8") as f:
    f.write("\n".join(L))
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(EV + "/" + x) for x in fl), "redacted", len(red), "verdict", VERDICT, "rerun_same", "yes" if SAME else "NO", "registration %d/%d" % (ok, len(tab)), "missed", len(missed), "over 1 MB:", [x for x in fl if os.path.getsize(EV + "/" + x) > 1000000] or "none")
