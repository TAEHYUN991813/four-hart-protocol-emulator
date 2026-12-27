#!/usr/bin/env python3
# 직렬 포트와 tun 장치 사이에서 IP 패킷을 옮기는 다리: SLIP 틀만 붙이고 떼며, 모든 패킷을 pcap 에 적음(TCP, 합, 페이지는 전혀 모름)
"""usage: slip_tun.py <serial port or descriptor number> <bit rate> <tun name> <pcap file> [flip=<n>:<seed>]
Copies packets between a tun device (made here; it needs no root inside `unshare -Urn`) and a serial line with SLIP (RFC 1055).
The pcap file has the link type "Linux cooked capture", which has a place for the direction: 4 = sent to the line, 0 = came from it.
flip=<n>:<seed> turns one bit in one of n packets on their way to the line (the pcap holds the packet as it was sent).
After SIGTERM no more packets are taken from Linux, and the program ends when the line has been silent for SETTLE seconds (0.5 if not set), so
the answer to the last packet is still written down. The end of the port ends it at once. The last line on stdout says how many packets went each way."""
import fcntl
import os
import random
import select
import signal
import struct
import sys
import termios
import time

END, ESC = 0xC0, 0xDB
TCGETS2, TCSETS2, TUNSETIFF = 0x802C542A, 0x402C542B, 0x400454CA


def open_port(name, rate):
    fd = int(name) if name.isdigit() else os.open(name, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    t = bytearray(44)
    fcntl.ioctl(fd, TCGETS2, t)
    v = list(struct.unpack("4I20B2I", t))
    v[0] = v[1] = v[3] = 0                                       # raw: no flow control, no characters with a meaning
    v[2] = termios.CS8 | termios.CREAD | termios.CLOCAL | 0o10000   # 8N1, the rate as a number (BOTHER)
    v[5 + termios.VMIN], v[5 + termios.VTIME] = 1, 0
    v[-1] = v[-2] = rate
    fcntl.ioctl(fd, TCSETS2, struct.pack("4I20B2I", *v))
    fcntl.ioctl(fd, TCGETS2, t)
    got = struct.unpack("4I20B2I", t)[-1]
    low = "not a USB converter"
    try:                                                         # short waits in the driver of the USB converter (a pseudo terminal has none)
        s = bytearray(72)
        fcntl.ioctl(fd, termios.TIOCGSERIAL, s)
        struct.pack_into("i", s, 16, struct.unpack_from("i", s, 16)[0] | 0x2000)      # ASYNC_LOW_LATENCY
        fcntl.ioctl(fd, termios.TIOCSSERIAL, s)
        fcntl.ioctl(fd, termios.TIOCGSERIAL, s)
        low = "on" if struct.unpack_from("i", s, 16)[0] & 0x2000 else "off"
    except OSError:
        pass
    termios.tcflush(fd, termios.TCIOFLUSH)
    os.set_blocking(fd, False)
    return fd, got, low


def main(argv):
    port, rate, name, pcap = argv[1], int(argv[2]), argv[3], open(argv[4], "wb", buffering=0)
    n, rnd = 0, None
    for a in argv[5:]:
        if a.startswith("flip="):
            n, seed = a[5:].split(":")
            n, rnd = int(n), random.Random(int(seed, 16))
    fd, got, low = open_port(port, rate)
    tun = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
    fcntl.ioctl(tun, TUNSETIFF, struct.pack("16sH", name.encode(), 0x1001))      # TUN, no extra header
    pcap.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 113))      # LINKTYPE_LINUX_SLL
    stop = []
    signal.signal(signal.SIGTERM, lambda *a: stop.append(1))
    signal.signal(signal.SIGINT, lambda *a: stop.append(1))
    print("SLIP_TUN ready, rate %d, low latency %s" % (got, low), flush=True)
    out, inp, esc = bytearray(), bytearray(), False
    to_line = from_line = flipped = refused = 0
    settle, last = float(os.environ.get("SETTLE", "0.5")), time.monotonic()

    def note(p, way):
        t = time.time()
        p = struct.pack(">HHH8xH", way, 256, 0, 0x0800) + p     # 256: ARPHRD_SLIP
        pcap.write(struct.pack("<IIII", int(t), int(t % 1 * 1e6), len(p), len(p)) + p)
    while not stop or out or time.monotonic() - last < settle:
        # a packet is taken from Linux only when the last one has gone to the driver: the queue stays where Linux can see it
        r, w, _ = select.select([fd] if out or stop else [fd, tun], [fd] if out else [], [], 0.05 if stop else 0.5)
        if r or w:
            last = time.monotonic()
        if fd in r:
            try:
                d = os.read(fd, 65536)
            except BlockingIOError:
                d = None
            except OSError:
                break
            if d == b"":
                break
            for c in d or b"":
                if c == END:
                    if inp:
                        p = bytes(inp)
                        note(p, 0)
                        from_line += 1
                        try:
                            os.write(tun, p)
                        except OSError:                          # not an IP packet at all
                            refused += 1
                        inp = bytearray()
                    esc = False
                elif esc:
                    inp.append(END if c == 0xDC else ESC if c == 0xDD else c)
                    esc = False
                elif c == ESC:
                    esc = True
                else:
                    inp.append(c)
        if tun in r:
            p = os.read(tun, 65536)
            if rnd and rnd.randrange(n) == 0:
                k = rnd.randrange(8 * len(p))
                p = bytearray(p)
                p[k // 8] ^= 1 << k % 8
                p = bytes(p)
                flipped += 1
            note(p, 4)
            to_line += 1
            out += b"\xC0" + p.replace(b"\xDB", b"\xDB\xDD").replace(b"\xC0", b"\xDB\xDC") + b"\xC0"
        if out:
            try:
                k = os.write(fd, out)
                del out[:k]
            except BlockingIOError:
                pass
    print("SLIP_TUN end: %d packets to the line (%d with a turned bit), %d from the line (%d refused by the kernel)" % (to_line, flipped, from_line, refused), flush=True)


if __name__ == "__main__":
    main(sys.argv)
