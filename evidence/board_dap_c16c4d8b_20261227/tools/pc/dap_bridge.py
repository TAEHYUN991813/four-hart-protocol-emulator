#!/usr/bin/env python3
# OpenOCD(cmsis-dap 드라이버의 TCP 쪽)와 G474 의 직렬 선 사이에서 DAP 명령 묶음을 그대로 옮기고 모두 적는 다리. 명령의 뜻은 보지 않음
"""usage: python3 -B dap_bridge.py <serial port> <TCP port on 127.0.0.1> <log>       runs until its standard input is closed

OpenOCD -> here: header 'DAP\\0', length (2 bytes, low first), type 1, 0, then one CMSIS-DAP command. Back: the same with type 2.
Here <-> G474: g474/dap_main.c. Log, one line each:  C <n> <time>   connection n opened
  Q <time> <command, hex> R <clocks of 1/144 us that it took> <answer, hex>      X <time> <what went wrong>
  W <time> <00: SWCLK on S0 | 01: SWCLK on S2> R 0 <the same>"""
import binascii
import socket
import struct
import sys
import threading
import time


class Probe:
    """The serial line of the G474: one command, one answer."""

    def __init__(self, port, log, patience=5.0):
        import serial
        self.s = serial.Serial(port, 115200, timeout=patience, write_timeout=patience)
        time.sleep(0.2)
        self.s.reset_input_buffer()
        self.log, self.errors, self.n = log, 0, 0

    def fail(self, why):
        self.errors += 1
        self.log.write("X %.6f %s\n" % (time.time(), why))
        self.log.flush()
        self.s.reset_input_buffer()

    def swclk(self, wire):
        """which wire the next SWD port uses for SWCLK: 0 S0, 1 S2 (a setting of the image's pins, no DAP command)"""
        return self.command(bytes([wire]), b"DW")

    def command(self, q, kind=b"DQ"):
        """answer and clocks, or None (then the log has a line X)"""
        n = struct.pack("<H", len(q))
        t = time.time()
        self.s.write(kind + n + q + struct.pack("<H", binascii.crc_hqx(n + q, 0xFFFF)))
        h = self.s.read(4)
        if len(h) < 4 or h[:1] != b"D" or h[1:2] not in b"RE":
            return self.fail("no answer to %s: %s" % (q.hex(), h.hex()))
        k = struct.unpack("<H", h[2:])[0]
        b = self.s.read(k + 2)
        if len(b) != k + 2 or k < 4 or struct.unpack("<H", b[k:])[0] != binascii.crc_hqx(h[2:] + b[:k], 0xFFFF):
            return self.fail("broken answer to %s: %s" % (q.hex(), (h + b).hex()))
        clocks = struct.unpack("<I", b[:4])[0]
        if h[1:2] == b"E":
            return self.fail("the G474 got a broken frame (%d so far): %s" % (clocks, q.hex()))
        self.log.write("%s %.6f %s R %d %s\n" % (kind[1:].decode(), t, q.hex(), clocks, b[4:k].hex()))
        self.n += 1
        return b[4:k], clocks


def whole(c, n):
    b = b""
    while len(b) < n:
        d = c.recv(n - len(b))
        if not d:
            return None
        b += d
    return b


def serve(probe, srv, log):
    n = 0
    while True:
        c, _ = srv.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        n += 1
        log.write("C %d %.6f\n" % (n, time.time()))
        while True:
            h = whole(c, 8)
            q = whole(c, struct.unpack("<H", h[4:6])[0]) if h and h[:4] == b"DAP\0" and h[6] == 1 else None
            if not q:
                break
            a = probe.command(q)
            if a:
                try:
                    c.sendall(b"DAP\0" + struct.pack("<HBB", len(a[0]), 2, 0) + a[0])
                except OSError:
                    break
        c.close()
        log.flush()


def main():
    log = open(sys.argv[3], "a")
    probe = Probe(sys.argv[1], log)
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", int(sys.argv[2])))
    srv.listen(1)
    threading.Thread(target=serve, args=(probe, srv, log), daemon=True).start()
    print("BRIDGE_READY", flush=True)
    sys.stdin.read()
    log.flush()
    print("BRIDGE_END commands %d errors %d" % (probe.n, probe.errors))


if __name__ == "__main__":
    main()
