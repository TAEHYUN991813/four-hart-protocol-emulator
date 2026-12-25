# 파일의 SHA-256 을 OpenTimestamps 공개 calendar 두 곳에 보내고 응답을 모아 표준 .ots 파일을 쓰는 도구(ots 클라이언트 없이)
import hashlib, sys, urllib.request
HEADER = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
CALS = ["https://a.pool.opentimestamps.org", "https://b.pool.opentimestamps.org"]
for path in sys.argv[1:]:
    d = hashlib.sha256(open(path, "rb").read()).digest()
    parts = []
    for c in CALS:
        req = urllib.request.Request(c + "/digest", data=d, method="POST",
                                     headers={"Accept": "application/vnd.opentimestamps.v1", "User-Agent": "ots-stamp-script"})
        parts.append(urllib.request.urlopen(req, timeout=30).read())
    body = b"".join(b"\xff" + p for p in parts[:-1]) + parts[-1]
    open(path + ".ots", "wb").write(HEADER + b"\x01" + b"\x08" + d + body)
    print(path, d.hex(), [len(p) for p in parts])
