#!/usr/bin/env python3
# 줄마다 재기 전에 세지 않는 글자를 조금 주고받아, 변환기에 남은 앞 줄의 오류 표시가 이번 줄에 세어지지 않게 하는 스크립트
"""usage: uart2_warm.py <port> <baud> <format> <seed>
The converter reports the state of the last character with each packet, so an error at the end of one row can be counted once more
at the start of the next. Three bursts of 64 characters go to the chip and back before the count of a row begins. What the
driver counts for them is printed here and is not part of the row."""
import sys
import time
import uart2_pc


def main(argv):
    port, baud, fmt, seed = argv[1], int(argv[2]), argv[3], argv[4]
    p = uart2_pc.Port(port, baud, fmt)
    try:
        a, got = p.counts(), 0
        for k in range(3):
            p.write(uart2_pc.stream("%s/warm%d" % (seed, k), 64, int(fmt[0])))
            t = time.time()
            while time.time() - t < 0.05:              # a fixed time: in some controls nothing comes back
                got += len(p.read())
        d = [y - x for x, y in zip(a, p.counts())]
    finally:
        p.close()
    print("sent 192 got %d frame %d overrun %d parity %d brk %d" % (got, d[2], d[3], d[4], d[5]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
