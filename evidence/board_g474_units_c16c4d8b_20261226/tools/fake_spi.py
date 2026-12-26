#!/usr/bin/env python3
# g474_spi_unit 의 명령에 답하는 가짜 직렬 포트: 칩의 레지스터 128개를 흉내 내어 spi_pc.py 를 하드웨어 없이 끝까지 돌리고, 보드 기록도 같은 꼴로 만듦
"""usage: fake_spi.py <out folder> <name> <mode> <br> <seed> <rounds> <fault>
fault: none | mode (every byte read is one bit late) | byte (one byte read wrong once) | crc (the planted wrong CRC is not noticed) | reg (one register changed at the end)"""
import json, os, pty, subprocess, sys, threading, tty
HERE = os.path.dirname(os.path.abspath(__file__)); UN = os.path.dirname(HERE)
out, name, mode, br, seed, rounds, fault = sys.argv[1:8]
v = json.load(open(UN + "/images_spi.json"))["spi_l0"]
mem = list(v["core0"]["data"]["0"]) + list(v["frame"])
m, s = pty.openpty(); tty.setraw(s); tty.setraw(m)
count = [0]


def xs(x):
    x ^= x << 13 & 0xFFFFFFFF; x ^= x >> 17; return x ^ (x << 5 & 0xFFFFFFFF)


def crc(d, poly, w):
    c = 0
    for b in d:
        c ^= b << w - 8
        for _ in range(8): c = (c << 1 ^ (poly if c >> w - 1 & 1 else 0)) & (1 << w) - 1
    return c


def answer(c):
    a = c.split(); count[0] += 1
    if a[0] == "sstat": return "S_STAT cr1=0x0000 cr2=0x0000 sr=0x0002 on=0"
    if a[0] == "soff": return "S_OFF ok"
    if a[0] == "spi": answer.w = int(a[3]); return "S_CFG ok mode=%s br=%s crc=%s cr1=0x2300 cr2=0x1700 sr=0x0002" % tuple(a[1:4])
    at, n, x, w = int(a[1], 16), int(a[2]), int(a[3], 16), answer.w
    poly, k = (7, 1) if w == 8 else (0x8005, 2)
    if a[0] == "swrite":
        d = []
        for _ in range(n): x = xs(x); d.append(x & 255)
        q = crc([at] + d, poly, w); mem[at:at + n + k] = d + list(q.to_bytes(k, "big"))
        return "S_WRITE n=%d miso_nonzero=0 crcerr=0 ovr=0 modf=0 txcrc=0x%04X rxcrc=0x0000" % (n, q)
    d, q = mem[at:at + n], mem[at + n:at + n + k]
    if fault == "mode": d = [(b << 1 | 1) & 255 for b in d]
    if fault == "byte" and count[0] == 9: d = [d[0] ^ 4] + d[1:]
    e = int(crc([0] + d, poly, w) != int.from_bytes(bytes(q), "big"))
    if fault == "crc": e = 0
    bad = 0
    for b in d: x = xs(x); bad += b != x & 255
    return "S_READ n=%d cmd=00 bad=%d first_bad=%d crc=%s crcerr=%d ovr=0 modf=0 rxcrc=0x0000 txcrc=0x0000 data=%s" % (n, bad, 0 if bad else -1, bytes(q).hex().upper(), e, bytes(d).hex().upper())


def serve():
    buf = b""
    while True:
        try: buf += os.read(m, 256)
        except OSError: return
        while b"\n" in buf:
            l, buf = buf.split(b"\n", 1); os.write(m, (answer(l.decode()) + "\r\n").encode())


threading.Thread(target=serve, daemon=True).start()
os.makedirs(out + "/run_main", exist_ok=True); os.makedirs(out + "/03_logs", exist_ok=True)
p = "%s/run_main/%s.txt" % (out, name)
if os.path.exists(p): os.remove(p)
subprocess.run([sys.executable, "-B", UN + "/pc/spi_pc.py", os.ttyname(s), p, mode, br, seed, rounds], timeout=60)
if fault == "reg": mem[0x7E] ^= 1
open("%s/03_logs/board_%s.txt" % (out, name), "w").write("1.0 READY spi_l0 75 words, level 00, registers read back same\n2.0 WATCH 00:%s\n2.0 FIFO %s\n2.0 STATUS 00\n2.0 LATE 0 0 0 0\n2.0 END after 1.0 s (END file)\n" % (bytes(mem).hex(), "e3" if fault == "mode" else "-"))
