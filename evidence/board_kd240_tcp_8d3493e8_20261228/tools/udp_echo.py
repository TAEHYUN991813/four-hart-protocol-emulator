# net.pe 의 UDP echo(port 7)에 무작위 길이·내용 데이터그램을 보내고 돌아온 것을 비교하는 클라이언트
"""usage: udp_echo.py <out json> <count> [seed]   prints UDP_DONE <same> of <count>"""
import hashlib, json, os, random, socket, sys
out, n = sys.argv[1], int(sys.argv[2]); r = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 7)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(float(os.environ.get("UDP_TIMEOUT", "2"))); recs = []; ok = 0
for i in range(n):
    d = r.randbytes(r.randint(1, 60)); s.sendto(d, ("<private address>", 7))
    try:
        g, a = s.recvfrom(2048); same = g == d and a == ("<private address>", 7)
    except OSError as e:
        g, same = b"", False
    ok += same; recs.append({"i": i, "len": len(d), "sent_sha256": hashlib.sha256(d).hexdigest(), "got_len": len(g), "same": same})
json.dump({"n": n, "same": ok, "recs": recs}, open(out, "w"), indent=1)
print("UDP_DONE %d of %d" % (ok, n))
