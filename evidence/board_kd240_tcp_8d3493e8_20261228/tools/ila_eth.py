# ILA 녹화(csv, 표본 20 ns)의 한 핀에서 10BASE-T 프레임을 Manchester 로 풀어 시작·끝 표본, 길이, FCS 결과, 종류를 돌려주는 도구
"""ila_eth.py <recording.csv or .csv.xz> <bit> [bit ...]      bits of pin_in: 1 = TD+ of the chip, 7 = the receive line (J2-8)"""
import csv, lzma, re, sys, zlib


def bits(table, bit):
    with (lzma.open(table, "rt", newline="") if table.endswith(".xz") else open(table, newline="")) as fh:
        rows = csv.reader(fh); col = [k for k, n in enumerate(next(rows)) if n.startswith("pin_in")][0]
        base = 2 if next(rows)[col] == "BINARY" else 16                  # the second line names the radix
        return [int(r[col], base) >> bit & 1 for r in rows if r and re.fullmatch(r"\d+", r[0])]


def kind(f):
    if f[12:14] == b"\x08\x06": return "ARP " + {1: "request", 2: "reply"}.get(f[21], "?")
    if f[12:14] != b"\x08\x00": return "type " + f[12:14].hex()
    if f[23] == 1: return "ping " + {8: "request", 0: "reply"}.get(f[34], "?")
    if f[23] == 17: return "UDP"
    if f[23] == 6:
        n = int.from_bytes(f[16:18], "big") - 20 - (f[46] >> 4) * 4; fl = f[47]
        return "TCP " + ",".join(t for m, t in ((2, "SYN"), (1, "FIN"), (4, "RST"), (16, "ACK")) if fl & m) + (f" {n} bytes" if n else "")
    return "IP"


def frames(v):
    e = [k for k in range(1, len(v)) if v[k] != v[k - 1]]; out, i = [], 0
    while i < len(e):
        j = i
        while j + 1 < len(e) and e[j + 1] - e[j] < 12: j += 1          # no edge for 240 ns ends a frame
        run = e[i:j + 1]; i = j + 1
        if len(run) < 100: continue
        b, t = [], run[0]
        for x in run[1:]:
            if x - t >= 4: b.append(v[x]); t = x                         # an edge 80 ns or more after a middle edge is the next one
        s = "".join(map(str, b)); k = s.find("10101011")
        if k < 0 or k > 80: continue
        d = b[k + 8:]; raw = bytes(sum(d[8 * n + m] << m for m in range(8)) for n in range(len(d) // 8))
        for cut in (len(raw), len(raw) - 1):                             # the end of the frame can add one bit
            body = raw[:cut]
            if len(body) >= 64 and zlib.crc32(body[:-4]) == int.from_bytes(body[-4:], "little"): break
        else: body = b""
        out.append({"start": run[0], "end": run[-1], "bytes": len(body) - 4 if body else len(raw), "fcs": bool(body), "kind": kind(body) if body else "not read", "body": body[:-4].hex()})
    return out


if __name__ == "__main__":
    for b in map(int, sys.argv[2:]):
        v = bits(sys.argv[1], b); print("bit", b, "samples", len(v), "level at the start", v[0])
        for f in frames(v): print("  %6d-%6d  %8.2f us  %4d bytes  FCS %s  %s" % (f["start"], f["end"], (f["end"] - f["start"]) * .02, f["bytes"], f["fcs"], f["kind"]))
