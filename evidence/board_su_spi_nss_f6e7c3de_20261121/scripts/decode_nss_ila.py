# 하드웨어 NSS 시험의 Vivado ILA CSV 에서 CS(pad 4) low 구간, 그 안팎의 SCK(pad 7) 상승 수, 상승마다 읽은 MOSI(pad 2)와 MISO(pad 3) 바이트를 푸는 도구
import csv, lzma, sys

def rows(path):
    op = lzma.open if path.endswith(".xz") else open
    with op(path, "rt") as fh:
        r = list(csv.reader(fh))
    head = r[0]
    i = head.index("pad_in[7:0]")
    return [int(x[i], 16) for x in r[2:]]

def bytes_of(bits):
    return [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits) - len(bits) % 8, 8)]

for path in sys.argv[1:]:
    p = rows(path)
    cs = [v >> 4 & 1 for v in p]
    sck = [v >> 7 & 1 for v in p]
    low = [k for k, c in enumerate(cs) if c == 0]
    rises = [k for k in range(1, len(p)) if sck[k - 1] == 0 and sck[k] == 1]
    inside = [k for k in rises if cs[k] == 0]
    mosi = bytes_of([p[k] >> 2 & 1 for k in rises])
    miso = bytes_of([p[k] >> 3 & 1 for k in rises])
    span = f"samples {low[0]} to {low[-1]} ({len(low)} samples, {len(low) * 0.02:.2f} us at 50 MHz)" if low else "never low"
    print(path.split("/")[-1])
    print(f"  samples {len(p)}; CS low: {span}; CS low runs: "
          f"{sum(1 for k in range(len(cs)) if cs[k] == 0 and (k == 0 or cs[k - 1] == 1))}")
    print(f"  SCK rising edges {len(rises)}, inside CS low {len(inside)}, outside {len(rises) - len(inside)}")
    print(f"  MOSI at the rises: {bytes(mosi)!r}")
    print(f"  MISO at the rises: {' '.join('%02x' % b for b in miso)}")
