#!/usr/bin/env python3
# B4 기록(하드웨어 NSS 판 G474 VCP 줄과 보드 LONG 기록)을 읽어 여분 SCK edge 가 있어도 전송이 모두 맞는지 판정하는 도구
"""usage: python3 judge_nss.py <vcp log> <board log>

B4 of SPI24H_MISO12_ANALYSIS_20261123.md: the slave of g474_spi_nss_count.bin shifts only
while NSS (the chip's CS) is low, so SCK edges outside a transfer must not move any bit.
Prediction (written before the run):
  (a) every G474 line has the chip's 32 bytes (SU SPI 12.5 MHz from the PE chip);
  (b) the board has no LONG_BAD line and no TIMEOUT;
  (c) the number of G474 lines is at least the number of the board's transfers minus the
      lines the VCP logger can lose (reported, not judged).
Lines with extra > 0 are counted and listed: under NSS they are edges the slave ignored.
'NSS_JUDGE AGREES' when (a) and (b) hold, 'NSS_JUDGE DIFFERS' otherwise.
"""
import re
import sys

MSG = list(b"SU SPI 12.5 MHz from the PE chip")
LINE = re.compile(r"(\S+ \S+) .*?SPI (\d+) bytes:((?: [0-9a-f]{2})*) falls (\d+) extra (\d+)")


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    rows = []
    for line in open(argv[0], errors="replace"):
        m = LINE.search(line)
        if m:
            rows.append((m.group(1), [int(x, 16) for x in m.group(3).split()], int(m.group(4)), int(m.group(5))))
    bad, n_board, maps = [], 0, 0
    for line in open(argv[1]):
        if line.startswith("LONG_BAD"):
            bad.append(line.strip())
        if line.startswith("MAP d"):
            maps += 1
        m = re.match(r"LONG_END \S+ \S+ n=(\d+)", line)
        if m:
            n_board = int(m.group(1))
    wrong = [r for r in rows if r[1] != MSG]
    extra = [r for r in rows if r[3] > 0]
    print("G474 lines %d (board MAP %d + LONG %d transfers), wrong %d, lines with extra > 0: %d (extra %s)"
          % (len(rows), maps, n_board, len(wrong), len(extra), sorted(r[3] for r in extra)))
    for t, got, f, e in wrong:
        print("WRONG G474 %s: %s falls %d extra %d" % (t, " ".join("%02x" % b for b in got), f, e))
    for b in bad:
        print("WRONG board", b)
    ok = not wrong and not bad and n_board > 0
    print("NSS_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
