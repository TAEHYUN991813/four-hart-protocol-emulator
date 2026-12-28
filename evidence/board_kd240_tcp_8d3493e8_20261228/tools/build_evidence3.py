#!/usr/bin/env python3
# KD240 Ethernet 등록 실행 폴더를 저장소 증거 폴더와 receipt 로 옮기는 도구: 사본에서 판정기 재실행 대조, 다른 송신자의 프레임 제외, 개인 문자열 가림
"""usage: python3 -B build_evidence3.py <repository> <run folder> <summary.md> [name]"""
import hashlib, json, lzma, os, re, shutil, socket, subprocess, sys
J = "<work>"; REPO, RUN, SUMMARY = (os.path.abspath(x) for x in sys.argv[1:4])
MD5 = "8d3493e88c8da9e4be963efd42dcbbef"; NAME = sys.argv[4] if len(sys.argv) > 4 else "board_kd240_tcp_8d3493e8_20261228"
D = os.path.dirname(os.path.abspath(__file__)); SQ = J + "/02_FPGA_BUILD/kd240_chip_v4_8c316b21_sq"; EV = f"{REPO}/evidence/{NAME}"; PP = EV + ".partial"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read(); orig, other = [], []
def refuse(w): print("EVIDENCE_REFUSED", w); sys.exit(2)
def write(d, s):
    os.makedirs(os.path.dirname(f"{PP}/{d}"), exist_ok=True); open(f"{PP}/{d}", "w", encoding="utf8").write(s)
OURS = (bytes.fromhex("02aabbccddee"), bytes.fromhex("0a0b0c0d0e0f"))
def only_ours(b):
    out, off, n = [b[:24]], 24, 0
    while off + 16 <= len(b):
        ln = int.from_bytes(b[off + 8:off + 12], "little"); fr = b[off + 16:off + 16 + ln]
        if fr[6:12] in OURS or fr[:6] in OURS: out.append(b[off:off + 16 + ln])
        else: n += 1
        off += 16 + ln
    return b"".join(out), n
def put(s, d):
    b = c = rd(s); os.makedirs(os.path.dirname(f"{PP}/{d}"), exist_ok=True); orig.append((d, sha(b)))
    if d.endswith(".pcap"):
        c, n = only_ours(b); other.append(f"{d}\t{n}\n")
        if len(c) > 400_000: d += ".xz"; c = lzma.compress(c)
    elif d.endswith("bridge_wall.txt") and len(c) > 400_000: d += ".xz"; c = lzma.compress(c)
    open(f"{PP}/{d}", "wb").write(c)
def judge(folder):
    r = subprocess.run([sys.executable, "-B", D + "/board/judge_kd240_tcp.py", folder], capture_output=True, text=True, env=dict(os.environ, TSHARK_JUDGE=f"{REPO}/heldout/judge_tcp_echo_tshark.py")); return r.stdout
norm = lambda s, f: re.sub(r"(\d+) frames \((\d+) from the chip", r"\2 from the chip (", re.sub(r"; \d+ spoiled client frames reported bad", "", re.sub(r", \d+ of other senders ?(\{[^}]*\})?", "", s.replace(f + "/", ""))))
if os.path.exists(EV): refuse(EV + " exists")
if os.path.basename(RUN).startswith("kd240_tcp_dev_") and "TEST" not in NAME: refuse("a development run")
if MD5 not in txt(RUN + "/md5.txt").split("\n")[0]: refuse("bit")
tab = {l.split(None, 1)[1].strip(): l.split()[0] for l in txt(D + "/SHA256SUMS_kd240_tcp.txt").splitlines() if l.strip()}   # the stamped table against the files that ran
same, bad = 0, []
for p, h in tab.items():
    ran = f"{RUN}/board_tools/{os.path.basename(p)}" if p.startswith(("board/", "sim/")) else f"{RUN}/setups/{os.path.basename(p)}" if p.startswith("setups/") else None
    if ran and os.path.exists(ran): (bad.append(p) if sha(rd(ran)) != h else None); same += sha(rd(ran)) == h
if bad: refuse("not the registered files: " + " ".join(bad))
shutil.rmtree(PP, ignore_errors=True); os.makedirs(PP)
for r, ds, fs in os.walk(RUN):
    ds[:] = sorted(x for x in ds if x not in (".Xil", "board_tools", "setups", "ila", "__pycache__"))
    for f in sorted(fs):
        rel = os.path.relpath(os.path.join(r, f), RUN)
        if f.endswith((".pid", ".ila")) or f.startswith(("chip_stop_", "PREREG", "ila.csv")) or f == "card_ipv4.txt": continue
        put(os.path.join(r, f), "run/" + rel)
for f in sorted(os.listdir(RUN + "/board_tools")):
    if os.path.isfile(f"{RUN}/board_tools/{f}") and f not in ("gen_setups.py", "mix_host_frames.py"): put(f"{RUN}/board_tools/{f}", "tools/" + f)
for f in sorted(os.listdir(RUN + "/setups")): put(f"{RUN}/setups/{f}", "setups/" + f)
for f in ("make_setups.py", "make_setups3.py"): put(f"{D}/{f}", "tools/" + f)
put(os.path.abspath(__file__), "tools/build_evidence3.py")
for f in sorted(os.listdir(D + "/fw")): put(f"{D}/fw/{f}", "firmware/" + f)
for f in sorted(os.listdir(D + "/screens")): put(f"{D}/screens/{f}", "screens/" + f)      # recorded after the run: gui/gui_run2.sh and pictures/wireshark_shot.sh
for f in ("ila_eth.py", "grab.py"): put(f"{D}/gui/{f}", "tools/" + f)
put(D + "/build_result.txt", "build/build_result.txt")
for f in ("rx_squelch.v", "kd240_chip_jtag_top.v"): put(f"{D}/rxsq/{f}", "build/" + f)
bit = SQ + "/out/kd240_chip_jtag_rxsq.bit"
if hashlib.md5(rd(bit)).hexdigest() != MD5: refuse("bit file")
write("bitstream.sha256", f"{sha(rd(bit))}  kd240_chip_jtag_rxsq.bit\n{MD5}  kd240_chip_jtag_rxsq.bit (md5)\n")
write("original_files.sha256", "".join(f"{h}  ./{d}\n" for d, h in orig))
write("other_senders.tsv", "capture\tframes of other senders left out (the PC's own traffic on the same wire)\n" + "".join(other))
PC = socket.gethostname().encode(); A = b"auto" + b"nics"
SUBS = [(re.compile(a), b) for a, b in ((re.escape(J.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"), (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"),
        (rb"XFL1[0-9A-Z]{6,}", b"<JTAG cable serial>"), (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (rb"enx[0-9a-f]{12}", b"<network card>"), (rb"00:e0:4c:[0-9a-f:]{8}", b"<card MAC>"),
        (rb"inet 192\.168\.2\.\d+/\d+", b"inet <card address>"), (re.escape(PC), b"<pc>"), (re.escape(A), b"linux-mini"))]
LEFT = [re.compile(x) for x in (rb"/home" rb"/[A-Za-z0-9_]", re.escape(A), rb"/mnt" rb"/ext/", re.escape(PC), rb"XFL1[0-9A-Z]{4}", rb"enx[0-9a-f]{12}", rb"(?i)00:?e0:?4c:?(36|68)")]
red = []
for r, ds, fs in os.walk(PP):
    for f in sorted(fs):
        p = os.path.join(r, f); rel = os.path.relpath(p, PP); b = c = rd(p); n = 0
        if rel.endswith((".pcap", ".xz", ".png")): continue
        for rx, new in SUBS: c, k = rx.subn(new, c); n += k
        if n: open(p, "wb").write(c); red.append(f"{rel}\t{sha(b)}\t{n}\t{sha(c)}\n")
write("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join(sorted(red)))
tmp = PP + ".judge"; shutil.rmtree(tmp, ignore_errors=True); shutil.copytree(PP + "/run", tmp)
for r, _, fs in os.walk(tmp):
    for f in fs:
        if f.endswith(".xz"): open(os.path.join(r, f[:-3]), "wb").write(lzma.decompress(rd(os.path.join(r, f)))); os.remove(os.path.join(r, f))
again = judge(tmp); shutil.rmtree(tmp); first = txt(RUN + "/judge.txt")
if norm(again, tmp) != norm(first, RUN):
    for x, y in zip(norm(first, RUN).split("\n"), norm(again, tmp).split("\n")):
        if x != y: print("-", x[:300]); print("+", y[:300])
    refuse("the judge on the copy differs")
write("run/rerun_judge.txt", again.replace(tmp + "/", "")); shutil.copyfile(SUMMARY, PP + "/summary.md")
files = sorted(os.path.relpath(os.path.join(r, f), PP) for r, _, fs in os.walk(PP) for f in fs)
left = [f"{f}: {x.group(0)[:40]}" for f in files for rx in LEFT for x in rx.finditer(lzma.decompress(rd(f"{PP}/{f}")) if f.endswith(".xz") else rd(f"{PP}/{f}"))]
left = [x for x in left if not x.startswith("tools/build_evidence3.py")]
if left: print("\n".join(left[:20])); refuse(f"{len(left)} private strings left")
net = [f for f in files if not f.endswith((".png", ".pcap")) and re.search(rb"192\.168\.10\.[12](?![0-9])", lzma.decompress(rd(f"{PP}/{f}")) if f.endswith(".xz") else rd(f"{PP}/{f}"))]
write("scan_kept.txt", "# These files hold the made-up addresses of the test network: one for the PC's network namespace and one for the chip.\n" + "".join(f + "\n" for f in net)); files.append("scan_kept.txt"); files.sort()
write("files.sha256", "".join(f"{sha(rd(f'{PP}/{f}'))}  ./{f}\n" for f in files)); os.rename(PP, EV); files.append("files.sha256")
last = [l for l in first.splitlines() if l.startswith("KD_TCP_JUDGE")][-1]
rec = {"run": NAME, "claims": ["C7"], "proves": "The submitted RTL as an FPGA emulation on a KD240 board, on a real 10BASE-T cable: the TCP/IP of an unchanged Linux PC pings it, sends it UDP and uses its TCP echo server, also with frames dropped on purpose.",
       "date": "2026-12-28", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": MD5}, "result": {"summary": last},
       "reproduce": f"unpack the .xz captures, then TSHARK_JUDGE=heldout/judge_tcp_echo_tshark.py python3 evidence/{NAME}/tools/judge_kd240_tcp.py evidence/{NAME}/run", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in sorted(files)}}
json.dump(rec, open(f"{REPO}/evidence/receipts/{NAME}.json", "w"), indent=1, ensure_ascii=False)
print("EVIDENCE_DONE", NAME, "files", len(files), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in files), "redacted", len(red), "registered files that ran", same, last)
