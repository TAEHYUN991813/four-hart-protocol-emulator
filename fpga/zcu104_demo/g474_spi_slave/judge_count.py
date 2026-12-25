#!/usr/bin/env python3
# B2 기록(G474 VCP 의 falls/extra 줄과 보드 LONG 기록)을 읽어 여분 SCK edge 와 MOSI/MISO 비트 밀림이 짝지어지는지 판정하는 도구
"""usage: python3 judge_count.py <vcp log> <board log>

vcp log: PC-timestamped lines of g474_spi_count.bin, 'SPI 32 bytes: xx ... falls F extra E'.
board log: su_spi_weekend.py output (MAP lines, LONG and LONG_BAD lines).

For every G474 line the MOSI bytes are compared with the chip's message; a wrong line is
explained when its 256 bits are the message delayed by k bits (k junk bits first: the slave
shifted k SCK cycles before the transfer). For every LONG_BAD line of the board, k is the
advance of the G474's MISO byte stream 00 01 02 ... (as in SPI24H_MISO12_ANALYSIS).

Verdicts (prediction of H1, written before the run):
  (a) every G474 line whose MOSI is delayed by k > 0 has extra == k;
  (b) every G474 line with extra > 0 has MOSI delayed by exactly extra bits;
  (c) the number of LONG_BAD lines equals the number of G474 lines with extra > 0 after the
      first LONG transfer, and their k values are the same multiset;
  (d) every G474 line is either right or explained (no other kind of wrong line).
'COUNT_JUDGE H1_SUPPORTED' when (a) to (d) hold and some transfer had extra > 0;
'COUNT_JUDGE NO_EVENT' when every line is right and every extra is 0 (extend the run);
'COUNT_JUDGE H1_CONTRADICTED' otherwise, with the lines that break it.
"""
import re
import sys
from collections import Counter

MSG = list(b"SU SPI 12.5 MHz from the PE chip")
LINE = re.compile(r"(\S+ \S+) .*?SPI (\d+) bytes:((?: [0-9a-f]{2})*) falls (\d+) extra (\d+)")


def bits(bs):
    return "".join("%08d" % int(bin(b)[2:]) for b in bs)


def delay_of(got, ref):
    g, r = bits(got), bits(ref)
    ks = [k for k in range(1, 64) if g[k:] == r[:len(g) - k]]
    return ks[0] if ks else None


def advance_of(got):
    stream = bits(range(64))
    g = bits(got)
    ks = [k for k in range(1, 64) if stream[k:k + len(g)] == g]
    return ks[0] if ks else None


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    vcp, board = argv
    rows = []
    for line in open(vcp, errors="replace"):
        m = LINE.search(line)
        if m:
            got = [int(x, 16) for x in m.group(3).split()]
            rows.append((m.group(1), got, int(m.group(4)), int(m.group(5))))
    long_start = None
    bad = []
    n_board = 0
    for line in open(board):
        if line.startswith("LONG_START"):
            long_start = line.split(None, 1)[1].strip()
        m = re.match(r"LONG_BAD (\S+) n=(\d+) (.*)", line)
        if m:
            got = [int(x, 16) for x in m.group(3).split()] if "TIMEOUT" not in line else []
            bad.append((m.group(1), int(m.group(2)), advance_of(got) if got else None))
        m = re.match(r"LONG_END \S+ \S+ n=(\d+)", line)
        if m:
            n_board = int(m.group(1))
    problems, events = [], []
    right = 0
    for t, got, falls, extra in rows:
        if got == MSG:
            right += 1
            k = 0
        else:
            k = delay_of(got, MSG) if len(got) == len(MSG) else None
        if k is None:
            problems.append("%s: MOSI wrong and not a delay: %s" % (t, " ".join("%02x" % b for b in got)))
            continue
        if k or extra:
            events.append((t, k, falls, extra))
            if k != extra:
                problems.append("%s: MOSI delayed by %d bits, extra edges %d (falls %d)" % (t, k, extra, falls))
    g_extra = [e for _, _, _, e in events if e]
    b_k = [k for _, _, k in bad]
    if Counter(g_extra) != Counter(b_k):
        problems.append("G474 extra counts %s, board LONG_BAD k %s" % (sorted(g_extra), sorted(b_k)))
    print("G474 lines %d, MOSI right %d, with extra or delay %d; board LONG transfers %d, LONG_BAD %d (k %s); LONG from %s"
          % (len(rows), right, len(events), n_board, len(bad), sorted(b_k), long_start))
    for t, k, falls, extra in events:
        print("  %s MOSI delay %d, falls %d, extra %d" % (t, k, falls, extra))
    for b in bad:
        print("  board %s n=%d MISO advance %s" % b)
    for p in problems:
        print("WRONG", p)
    if problems:
        verdict = "H1_CONTRADICTED"
    elif not events and not bad:
        verdict = "NO_EVENT"
    else:
        verdict = "H1_SUPPORTED"
    print("COUNT_JUDGE", verdict)
    return 0 if verdict != "H1_CONTRADICTED" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
