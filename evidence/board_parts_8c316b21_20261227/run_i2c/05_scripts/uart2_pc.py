#!/usr/bin/env python3
# PC 쪽: FT4232H 채널 D 의 직렬 포트로 난수 바이트를 보내고 칩이 되돌려 보낸 바이트와 견주어 틀린 수와 드라이버의 오류 수(TIOCGICOUNT)를 적는 스크립트
"""usage: uart2_pc.py <port> <result file> <baud> <format, 8N1 8E1 8O1 7E1 8N2 ...> <bytes> <seed> [block]
The bytes come from SHA-256 of the seed, so a run can be repeated. The echo comes back while the block is still being sent:
both directions run at the same time. After each block the script waits until all its bytes are back or nothing more comes.
One result line: UART2 baud .. format .. sent .. got .. bad .. first_bad .. driver rx .. frame .. parity .. overrun .. brk .. buf_overrun .. s .."""
import fcntl
import hashlib
import struct
import sys
import time

TIOCGICOUNT = 0x545D
QUIET = 0.5                        # s without a byte: the rest of the block is lost


def stream(seed, n, bits):
    out, k = bytearray(), 0
    while len(out) < n:
        out += hashlib.sha256(("%s/%d" % (seed, k)).encode()).digest(); k += 1
    return bytes(b & ((1 << bits) - 1) for b in out[:n])


class Port:
    """The Linux serial driver (ftdi_sio) through pyserial, without waiting in read or write."""

    def __init__(self, name, baud, fmt):
        import serial
        self.s = serial.Serial(name, baud, bytesize=int(fmt[0]), parity=fmt[1], stopbits=int(fmt[2]), timeout=0, write_timeout=0,
                               xonxoff=False, rtscts=False, dsrdtr=False, exclusive=True)
        time.sleep(0.2)
        self.s.reset_input_buffer()

    def write(self, b):
        import serial
        try:
            return self.s.write(b) or 0
        except serial.SerialTimeoutException:
            return 0

    def read(self):
        """What has come so far. A call without a byte waits about a millisecond."""
        b = self.s.read(65536)
        if not b:
            time.sleep(0.001)
        return b

    def counts(self):
        """rx, tx, frame, overrun, parity, brk, buf_overrun as the driver counts them."""
        r = fcntl.ioctl(self.s.fileno(), TIOCGICOUNT, bytes(80))
        return struct.unpack("20i", r)[4:11]

    def close(self):
        self.s.close()


def run(port, data, block):
    """Send data in blocks, collect the echo. Returns the bytes received."""
    got = bytearray()
    for i in range(0, len(data), block):
        part, base, k, last = data[i:i + block], len(got), 0, time.time()
        while True:
            if k < len(part):
                k += port.write(part[k:k + 4096])
            b = port.read()
            if b:
                got += b; last = time.time()
            elif k >= len(part) and time.time() - last > QUIET:
                break
            if k >= len(part) and len(got) - base >= len(part):
                break
    t = time.time()                                    # anything more than was sent
    while time.time() - t < 0.05:
        got += port.read()
    return bytes(got)


def measure(port, baud, fmt, n, seed, block):
    data = stream(seed, n, int(fmt[0]))
    a, t0 = port.counts(), time.time()
    got = run(port, data, block)
    dt = time.time() - t0
    d = [y - x for x, y in zip(a, port.counts())]
    bad = [i for i in range(max(len(data), len(got))) if i >= len(data) or i >= len(got) or data[i] != got[i]]
    return "UART2 baud %d format %s sent %d got %d bad %d first_bad %d driver rx %d frame %d overrun %d parity %d brk %d buf_overrun %d s %.2f seed %s" % (
        baud, fmt, len(data), len(got), len(bad), bad[0] if bad else -1, d[0], d[2], d[3], d[4], d[5], d[6], dt, seed)


def main(argv):
    name, res, baud, fmt, n, seed = argv[1], argv[2], int(argv[3]), argv[4], int(argv[5]), argv[6]
    port = Port(name, baud, fmt)
    try:
        line = measure(port, baud, fmt, n, seed, int(argv[7]) if len(argv) > 7 else 4096)
    finally:
        port.close()
    with open(res, "w") as f:
        f.write(line + "\n")
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
