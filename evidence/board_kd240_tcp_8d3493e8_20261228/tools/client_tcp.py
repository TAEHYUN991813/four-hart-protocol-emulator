#!/usr/bin/env python3
# 칩의 TCP echo 에 진짜 Linux 소켓으로 붙어 무작위 길이·내용을 보내고 돌아온 것을 바이트 단위로 비교하는 클라이언트(판정 1)
"""usage: client_tcp.py <out json> <seed> <connections> <max length> [--ip <private address>] [--port 7] [--rst-every K]
         [--closed-port 8] [--closed-tries N] [--timeout S] [--minlen N] [--rcvbuf B --read-delay S]
Each connection: connect, send a random length (1..max) of random bytes from the seed, read until as many bytes came
back, compare, then close: a FIN (shutdown, then wait for the chip's FIN) or, every K-th connection, an RST
(SO_LINGER 0). Then connects to a closed port N times and wants ECONNREFUSED. Prints one line per connection and
CLIENT_DONE <n ok> of <n> ...; the json holds every connection with the sha256 of what was sent and received."""
import argparse
import errno
import hashlib
import json
import random
import socket
import struct
import threading
import time

a = argparse.ArgumentParser()
a.add_argument("out"); a.add_argument("seed", type=int); a.add_argument("n", type=int); a.add_argument("maxlen", type=int)
a.add_argument("--ip", default="<private address>"); a.add_argument("--port", type=int, default=7)
a.add_argument("--rst-every", type=int, default=5); a.add_argument("--closed-port", type=int, default=8)
a.add_argument("--closed-tries", type=int, default=3); a.add_argument("--timeout", type=float, default=120)
a.add_argument("--minlen", type=int, default=1); a.add_argument("--rcvbuf", type=int, default=0); a.add_argument("--read-delay", type=float, default=0)
o = a.parse_args()
rng = random.Random(o.seed); recs = []; ok = 0
for i in range(o.n):
    n = rng.randint(o.minlen, o.maxlen); data = rng.randbytes(n); rst = o.rst_every > 0 and (i + 1) % o.rst_every == 0
    r = {"i": i, "len": n, "sent_sha256": hashlib.sha256(data).hexdigest(), "close": "rst" if rst else "fin"}
    t0 = time.time(); s = socket.socket(); s.settimeout(o.timeout)
    if o.rcvbuf:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, o.rcvbuf)   # a small window, so that the echo meets a closed window
    try:
        s.connect((o.ip, o.port)); r["connect_s"] = round(time.time() - t0, 3)
        if o.read_delay:   # send from a thread, read only after read_delay seconds (window test)
            th = threading.Thread(target=s.sendall, args=(data,), daemon=True); th.start(); time.sleep(o.read_delay)
        else:
            s.sendall(data)
        got = b""
        while len(got) < n:
            c = s.recv(65536)
            if not c:
                break
            got += c
        r["recv_len"] = len(got); r["recv_sha256"] = hashlib.sha256(got).hexdigest(); r["same"] = got == data
        if rst:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); s.close(); r["end"] = "rst sent"
        else:
            s.shutdown(socket.SHUT_WR); tail = s.recv(1); r["end"] = "fin back" if tail == b"" else "data after echo %r" % tail; s.close()
        r["ok"] = r["same"] and r["end"] in ("fin back", "rst sent")
    except OSError as e:
        r["error"] = "%s %s" % (type(e).__name__, e); r["ok"] = False; s.close()
    r["s"] = round(time.time() - t0, 3); recs.append(r); ok += r["ok"]
    print("CONN %d len %d %s %s %.2f s" % (i, n, "OK" if r["ok"] else "BAD", r.get("error", r.get("end", "")), r["s"]), flush=True)
    if rst:
        time.sleep(0.5)   # the chip must see the RST before the next SYN
closed = []
for k in range(o.closed_tries):
    s = socket.socket(); s.settimeout(o.timeout)
    try:
        s.connect((o.ip, o.closed_port)); closed.append("connected"); s.close()
    except ConnectionRefusedError:
        closed.append("refused")
    except OSError as e:
        closed.append("%s %s" % (type(e).__name__, errno.errorcode.get(e.errno, e.errno)))
json.dump({"seed": o.seed, "n": o.n, "maxlen": o.maxlen, "rcvbuf": o.rcvbuf, "read_delay": o.read_delay, "conns": recs, "closed_port": o.closed_port, "closed": closed}, open(o.out, "w"), indent=1)
print("CLIENT_DONE %d of %d connections ok, closed port %s" % (ok, o.n, ",".join(closed)))
