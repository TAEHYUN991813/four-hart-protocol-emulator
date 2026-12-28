# 시뮬레이션에서 녹화한 칩 설정에서 eth_pb.pe 의 CFG(DATA_W 0x18 의 첫 바이트)의 bit 0(링크 펄스)만 켠 설정을 만드는 도구
import glob, json, os, sys
src, dst = sys.argv[1:3]
for f in sorted(glob.glob(src + "/setup_*.json")):
    d = json.load(open(f)); n = 0
    for x in d["xfers"]:
        b = x[1]
        if b[:2] == [0x12, 0x18]: assert len(b) == 9 and b[2] == 0, (f, b); b[2] = 1; n += 1
    assert n >= 1, f; json.dump(d, open(os.path.join(dst, os.path.basename(f)), "w")); a = json.load(open(f))
    diff = [(i, j) for i, (p, q) in enumerate(zip(a["xfers"], d["xfers"])) for j, (u, v) in enumerate(zip(p[1], q[1])) if u != v]
    print(os.path.basename(f), a["fw"], "CFG writes", n, "bytes changed", len(diff), {k: a[k] == d[k] for k in a if k != "xfers"})
