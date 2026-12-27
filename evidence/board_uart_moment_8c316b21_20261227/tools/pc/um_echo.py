#!/usr/bin/env python3
# PC 쪽: USB 직렬 변환기의 포트에서 읽은 글자를 곧바로 되보내고, 끝날 때 글자별 개수와 드라이버의 오류 수를 적는 스크립트
"""usage: um_echo.py <port> <baud> [--no-counters]        ends with SIGTERM
The port is raw, 8 data bits, no parity, 1 stop bit, any baud rate (termios2). The driver is asked to hand over bytes after 1 ms
(ASYNC_LOW_LATENCY); the first line says which latency timer is in use. Closing the port sets it back.
  ECHO_READY baud=<as the driver took it> latency_timer=<ms> low_latency=<0|1>
  ECHO_END in=.. out=.. reads=.. longest=.. chars=<value:count,..> frame=.. overrun=.. parity=.. brk=.. buf_overrun=.. rx=.. tx=..
--no-counters: for the dry run, where the port is not one of a converter."""
import array
import fcntl
import os
import select
import signal
import struct
import sys

TCGETS2, TCSETSF2 = 0x802C542A, 0x402C542D
TIOCGSERIAL, TIOCSSERIAL, TIOCGICOUNT, TIOCEXCL = 0x541E, 0x541F, 0x545D, 0x540C
BOTHER, SPEEDS, CS8, CREAD, CLOCAL = 0o010000, 0o2003610017, 0o60, 0o200, 0o4000      # SPEEDS: CBAUD and CIBAUD
ASYNC_LOW_LATENCY = 0x2000
T2 = struct.Struct("4IB19s2I")                                # struct termios2


def raw(fd, baud):
    b = bytearray(T2.size)
    fcntl.ioctl(fd, TCGETS2, b)
    cc = bytearray(19)
    cc[6], cc[5] = 1, 0                                       # VMIN 1, VTIME 0
    fcntl.ioctl(fd, TCSETSF2, T2.pack(0, 0, BOTHER | CS8 | CREAD | CLOCAL, 0, 0, bytes(cc), baud, baud))
    fcntl.ioctl(fd, TCGETS2, b)
    f = T2.unpack(bytes(b))
    if f[0] or f[1] or f[3] or f[2] & ~SPEEDS != CS8 | CREAD | CLOCAL:
        raise SystemExit("the port did not take the settings: %r" % (f,))
    return f[7]


def low_latency(fd):
    b = array.array("i", [0] * 32)                            # struct serial_struct is smaller; flags is its fifth int
    fcntl.ioctl(fd, TIOCGSERIAL, b)
    b[4] |= ASYNC_LOW_LATENCY
    fcntl.ioctl(fd, TIOCSSERIAL, b)
    fcntl.ioctl(fd, TIOCGSERIAL, b)
    return int(bool(b[4] & ASYNC_LOW_LATENCY))


def timer(port):
    try:
        return open("/sys/bus/usb-serial/devices/%s/latency_timer" % os.path.basename(os.path.realpath(port))).read().strip()
    except OSError:
        return "?"


def counters(fd):
    """rx, tx, frame, overrun, parity, brk, buf_overrun of the driver since it was loaded"""
    return struct.unpack("20i", fcntl.ioctl(fd, TIOCGICOUNT, bytes(80)))[4:11]


def main(argv):
    port, baud, real = argv[1], int(argv[2]), "--no-counters" not in argv
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        if real:
            fcntl.ioctl(fd, TIOCEXCL)
        got = raw(fd, baud)
        low = low_latency(fd) if real else 0
        os.set_blocking(fd, True)
        a = counters(fd) if real else (0,) * 7
        print("ECHO_READY baud=%d latency_timer=%s low_latency=%d" % (got, timer(port), low), flush=True)
        n_in = n_out = reads = longest = 0
        chars = [0] * 256
        while not stop:
            if not select.select([fd], [], [], 0.05)[0]:
                continue
            b = os.read(fd, 65536)
            n_in += len(b); reads += 1; longest = max(longest, len(b))
            for c in b:
                chars[c] += 1
            while b:
                k = os.write(fd, b)
                n_out += k; b = b[k:]
        d = [y - x for x, y in zip(a, counters(fd))] if real else ["?"] * 7
        print("ECHO_END in=%d out=%d reads=%d longest=%d chars=%s frame=%s overrun=%s parity=%s brk=%s buf_overrun=%s rx=%s tx=%s" % (
            n_in, n_out, reads, longest, ",".join("%02x:%d" % (c, k) for c, k in enumerate(chars) if k) or "-", d[2], d[3], d[4], d[5], d[6], d[0], d[1]), flush=True)
    finally:
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
