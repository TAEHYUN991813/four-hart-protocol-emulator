#!/usr/bin/env python3
# KD240 의 USB 시험 폴더를 저장소 증거 폴더와 receipt 로 옮기는 도구: 판정기 재실행 대조, 개인 문자열 가림
"""usage: python3 -B build_evidence.py <repository> <summary.md>"""
import hashlib, json, os, re, shutil, socket, subprocess, sys
J = "<work>"; REPO, SUMMARY = sys.argv[1:3]; NAME = "board_usb_kd240_f5010159_20261228"
D = J + "/GATE/v3v4_20261222/board_kd240_usb_sub2_20261226"; B = J + "/40_BOARD_EVIDENCE_20261119/usb_kd240_20261228_"; FB = J + "/02_FPGA_BUILD/kd240_chip_usb_v4_8c316b21"
TR = {"run": B + "1440"}; EV = f"{REPO}/evidence/{NAME}"; PP = EV + ".partial"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read(); orig = []
def refuse(w): print("EVIDENCE_REFUSED", w); sys.exit(2)
def put(s, d):
    d2 = f"{PP}/{d}"; os.makedirs(os.path.dirname(d2), exist_ok=True); shutil.copyfile(s, d2); orig.append((d, sha(rd(s))))
def write(d, s):
    os.makedirs(os.path.dirname(f"{PP}/{d}"), exist_ok=True); open(f"{PP}/{d}", "w", encoding="utf8").write(s)
judge = lambda d: subprocess.run([sys.executable, "-B", D + "/tools/judge_usbre2.py", d], capture_output=True, text=True).stdout
if os.path.exists(EV): refuse(EV + " exists")
shutil.rmtree(PP, ignore_errors=True); os.makedirs(PP)
for name, run in TR.items():
    if judge(run) != txt(run + "/judge.txt"): refuse(name + ": the judge's text differs")
    for r, ds, fs in os.walk(run):
        ds[:] = sorted(x for x in ds if x != "05_scripts")
        for f in sorted(fs):
            if not f.endswith(".ila") and f != "ila_check.csv": put(os.path.join(r, f), f"{name}/" + os.path.relpath(os.path.join(r, f), run))
for f in sorted(os.listdir(D + "/tools")):
    if f not in ("images_usbre.json", "make_images.py", "run_usbkd.sh") and os.path.isfile(f"{D}/tools/{f}"): put(f"{D}/tools/{f}", "tools/" + f)
put(os.path.abspath(__file__), "tools/build_evidence.py"); put(D + "/build_result.txt", "build/build_result.txt"); put(D + "/pl_pwrup_1228.txt", "build/pl_pwrup.txt")
put(FB + "/tree/fpga/kd240_chip/rxsel/kd240_chip_jtag_top.v", "build/kd240_chip_jtag_top.v")
bit = FB + "/out/kd240_chip_jtag_usbsel.bit"; md5 = hashlib.md5(rd(bit)).hexdigest()
if md5 != "f5010159278bc60a646799b0ba35da9e": refuse("bit")
write("bitstream.sha256", f"{sha(rd(bit))}  kd240_chip_jtag_usbsel.bit\n{md5}  kd240_chip_jtag_usbsel.bit (md5)\n")
write("original_files.sha256", "".join(f"{h}  ./{d}\n" for d, h in orig))
PC = socket.gethostname().encode(); A = b"auto" + b"nics"
SUBS = [(re.compile(a), b) for a, b in ((re.escape(J.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"), (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"),
        (rb"XFL1[0-9A-Z]+", b"<JTAG cable serial>"), (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (re.escape(PC), b"<pc>"), (re.escape(A), b"linux-mini"))]
LEFT = [re.compile(x) for x in (rb"/home" rb"/[A-Za-z0-9_]", re.escape(A), rb"/mnt" rb"/ext/", re.escape(PC), rb"XFL1[0-9A-Z]{4}")]
ids, red = {}, []
for run in TR.values():
    for f in ("usb_before.txt", "usb_last.txt", "usb_after.txt"):
        if os.path.exists(f"{run}/03_logs/{f}"):
            for x in re.findall(r"\b[0-9a-f]{4}:[0-9a-f]{4}\b", txt(f"{run}/03_logs/{f}")):
                if x != "1209:0001": ids.setdefault(x, "<id %02d>" % (len(ids) + 1))
for r, ds, fs in os.walk(PP):
    for f in sorted(fs):
        p = os.path.join(r, f); rel = os.path.relpath(p, PP); b = c = rd(p); n = 0
        if rel.endswith(".ots"): continue
        for rx, new in SUBS: c, k = rx.subn(new, c); n += k
        if re.search(r"usb_(before|last|after)\.txt$", rel):
            for x, lab in ids.items(): n += c.count(x.encode()); c = c.replace(x.encode(), lab.encode())
        if n: open(p, "wb").write(c); red.append(f"{rel}\t{sha(b)}\t{n}\t{sha(c)}\n")
write("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join(sorted(red)))
for name, run in TR.items():
    again = judge(f"{PP}/{name}")
    if again != txt(run + "/judge.txt").replace(PC.decode(), "<pc>"): print(again); refuse(name + ": the judge on the copy differs")
    write(f"{name}/rerun_judge.txt", again)
shutil.copyfile(SUMMARY, PP + "/summary.md")
files = sorted(os.path.relpath(os.path.join(r, f), PP) for r, _, fs in os.walk(PP) for f in fs)
left = [f"{f}: {x.group(0)[:40]}" for f in files if not f.endswith(".ots") for rx in LEFT for x in rx.finditer(rd(f"{PP}/{f}"))]
if left: print("\n".join(left[:20])); refuse(f"{len(left)} private strings left")
write("files.sha256", "".join(f"{sha(rd(f'{PP}/{f}'))}  ./{f}\n" for f in files)); os.rename(PP, EV); files.append("files.sha256")
rec = {"run": NAME, "claims": ["C7"], "proves": "The submitted RTL as an FPGA emulation on a KD240 board: a Linux PC finds the chip as a full-speed USB HID device in each of three runs and reads 2,001 reports in each, none lost.",
       "date": "2026-12-28", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": md5},
       "result": {"summary": txt(TR["run"] + "/judge.txt").strip().splitlines()[-1]},
       "reproduce": f"python3 evidence/{NAME}/tools/judge_usbre2.py evidence/{NAME}/run", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in sorted(files)}}
json.dump(rec, open(f"{REPO}/evidence/receipts/{NAME}.json", "w"), indent=1, ensure_ascii=False)
print("EVIDENCE_DONE", NAME, "files", len(files), "redacted", len(red), rec["result"]["summary"])
