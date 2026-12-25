#!/usr/bin/env python3
# PC 쪽 G5-a 구동기: G474(fd9d0a28) VCP 로 0x55(F<c> L, 세 속도)와 Manchester(M)를 보내고, ZCU104 의 g5a_board.py 가 읽은 칩 결과를 g5a.jsonl 로 남기는 도구
# usage: drive_g5a.py <vcp> <out dir> <repeats> [board dir, default pe_g5a]; env G5A_ONLY=sum8 or classify runs one test
import json, os, subprocess, sys, time, urllib.request
import serial
vcp, out, rep = sys.argv[1], sys.argv[2], int(sys.argv[3])
bdir = sys.argv[4] if len(sys.argv) > 4 else "pe_g5a"
os.makedirs(out, exist_ok=True)
rec = open(os.path.join(out, "g5a.jsonl"), "a"); vlog = open(os.path.join(out, "vcp.txt"), "ab")
CASES = ["1M_m2", "1M_0", "1M_p2"]          # clk_cases.json order: F a, F b, F c


def drand():
    try:
        r = json.loads(urllib.request.urlopen("https://api.drand.sh/public/latest", timeout=10).read().decode())
        return r.get("round")
    except Exception as e:
        return "unavailable: %s" % e


rec.write(json.dumps({"start": time.strftime("%F %T"), "drand": drand()}) + "\n")
s = serial.Serial(vcp, 115200, timeout=0.05)
p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", os.environ.get("ZCU_HOST", "xilinx@<private address>"),
                      "cd ~/%s && sudo env PE_PRESET=5 python3 g5a_board.py images_g5a.json" % bdir],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)


def board_until(tag):
    for l in p.stdout:
        if tag in l:
            return l.strip()
    raise SystemExit("board ended before " + tag)


def vcp_until(tag, send=b"", secs=5.0):
    if send:
        s.write(send)
    buf, t0 = b"", time.time()
    while time.time() - t0 < secs:
        d = s.read(256)
        if d:
            vlog.write(d); vlog.flush(); buf += d
            if tag.encode() in buf:
                return buf.decode(errors="replace")
    return buf.decode(errors="replace") + " [TIMEOUT %s]" % tag


board_until("BOARD_READY")
s.reset_input_buffer()
ONLY = os.environ.get("G5A_ONLY", "")
for r in range(rep):
    for img in ("sum8", "sum8_ri") if ONLY != "classify" else ():   # PINS 0x40 and 0x80 (rel_idle, txp = rxp)
        for k, name in enumerate(CASES):
            p.stdin.write("LOAD %s\n" % img); board_until("LOADED")
            t1 = vcp_until("CLK CASE %d" % k, b"F" + bytes([ord("a") + k]))
            t2 = vcp_until("UART IDLE", b"L")
            p.stdin.write("READ %s 2\n" % img); res = board_until("WORDS")
            rec.write(json.dumps({"test": "sum8", "img": img, "case": name, "rep": r, "board": res, "g474": t2[-400:]}) + "\n"); rec.flush()
            print(img, name, res, flush=True)
    if ONLY == "sum8":
        continue
    for img in ("classify", "classify_ri"):
        p.stdin.write("LOAD %s\n" % img); board_until("LOADED")
        t2 = vcp_until("MAN TX 5", b"M")
        p.stdin.write("READ %s 5\n" % img); res = board_until("WORDS")
        rec.write(json.dumps({"test": "classify", "img": img, "rep": r, "board": res, "g474": t2[-200:]}) + "\n"); rec.flush()
        print(img, res, flush=True)
p.stdin.write("END\n"); p.stdin.close(); p.wait()
print("DRIVE_G5A_END")
