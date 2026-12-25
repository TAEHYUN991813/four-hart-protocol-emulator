# 칩 SPI device 시험의 Vivado ILA CSV 에서 CS(pad 4) low 구간, SCK(pad 7) 상승 수와 간격, 상승마다 읽은 MOSI(pad 2)·MISO(pad 3) 바이트, pad 마다 1 샘플 펄스를 푸는 도구
import csv, lzma, sys

def rows(path):
    op = lzma.open if path.endswith(".xz") else open
    with op(path, "rt") as fh:
        r = list(csv.reader(fh))
    i = r[0].index("pad_in[7:0]")
    return [int(x[i], 16) for x in r[2:]]

def bytes_of(bits):
    return bytes(int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits) - len(bits) % 8, 8))

for path in sys.argv[1:]:
    p = rows(path)
    bit = lambda n: [v >> n & 1 for v in p]
    cs, sck = bit(4), bit(7)
    low = [k for k, c in enumerate(cs) if c == 0]
    rises = [k for k in range(1, len(p)) if sck[k - 1] == 0 and sck[k] == 1]
    gaps = sorted({b - a for a, b in zip(rises, rises[1:])})
    print(path.split("/")[-1])
    print(f"  CS low from sample {low[0]} to {low[-1]}" if low else "  CS never low")
    print(f"  SCK rising edges {len(rises)}, inside CS low {sum(cs[k] == 0 for k in rises)}; distances between rises (samples): {gaps}")
    print(f"  MOSI at the rises: {bytes_of([p[k] >> 2 & 1 for k in rises])!r}")
    print(f"  MISO at the rises: {bytes_of([p[k] >> 3 & 1 for k in rises])!r}")
    for n, name in ((2, "pad 2 MOSI"), (3, "pad 3 MISO"), (4, "pad 4 CS"), (7, "pad 7 SCK")):
        s = bit(n)
        one = [k for k in range(1, len(s) - 1) if s[k] != s[k - 1] and s[k] != s[k + 1]]
        where = []
        for k in one:
            near = [r for r in range(k - 2, k + 3) if 0 < r < len(sck) and sck[r] != sck[r - 1]]
            where.append(f"{k} (level {s[k]}, SCK edge at {near})" if near else f"{k} (level {s[k]})")
        print(f"  one-sample pulses on {name}: {len(one)} {where}")
