#!/usr/bin/env python3
# 칩이 어떤 패킷에 무엇을 답해야 하는지 문서(RFC 791, 792, 1071, 9293 과 web.pe 머리말)만 보고 다시 쓴 모델: 판정기가 줄 위의 모든 답을 한 바이트씩 견줄 때 씀
"""The rules of the web program once more, in Python, for the judge. Nothing here is taken from the assembler text or from a run.

Chip(page, t404).kind(p) says what the program makes of a packet:
  good   right checksums: counted as right, may get an answer
  bad    a wrong checksum or a wrong length: counted as wrong, no answer
  other  right header checksum, but not for this chip or not a kind that it knows: counted as other, no answer
  ack    40 bytes, TCP, the ACK flag and no other: forgotten at once, not counted
Chip.wants(p) says whether a packet has to be answered, Chip.answer(p) gives the answer, byte for byte, and counts the visit."""
import struct

ME, PC = bytes([192, 168, 7, 2]), bytes([192, 168, 7, 1])
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16
LONGEST = 245                                              # an ICMP packet is kept as a whole up to this length


def ones_sum(b):
    """RFC 1071: the ones' complement sum of 16 bit words."""
    b = bytes(b) + (b"\0" if len(b) & 1 else b"")
    t = sum(struct.unpack(">%dH" % (len(b) // 2), b))
    while t >> 16:
        t = (t & 0xFFFF) + (t >> 16)
    return t


def ip_packet(src, dst, proto, data):
    h = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(data), 0, 0x4000, 64, proto, 0, src, dst)
    return h[:10] + struct.pack(">H", 0xFFFF - ones_sum(h)) + h[12:] + data


def tcp_sum(src, dst, seg):
    return ones_sum(src + dst + struct.pack(">HH", 6, len(seg)) + seg)


def tcp_packet(src, dst, sport, dport, seq, ack, flags, options=b"", data=b"", ack_plus=0):
    seg = struct.pack(">HHIIBBHHH", sport, dport, seq & 0xFFFFFFFF, (ack + ack_plus) & 0xFFFFFFFF, (20 + len(options)) << 2, flags, 8192, 0, 0) + options + data
    return ip_packet(src, dst, 6, seg[:16] + struct.pack(">H", 0xFFFF - tcp_sum(src, dst, seg)) + seg[18:])


class Tcp:
    """The fields of a TCP packet that the rules need."""
    def __init__(self, p):
        self.sport, self.dport, self.seq, self.ack, off, self.flags = struct.unpack(">HHIIBB", p[20:34])
        self.head = (off >> 4) * 4
        self.data = p[20 + self.head:]
        self.ok = self.head >= 20 and 20 + self.head <= len(p)
        self.len = len(self.data) + (self.flags & SYN != 0) + (self.flags & FIN != 0)


class Chip:
    def __init__(self, page, t404, plant=None):
        self.page, self.t404, self.plant = page, t404, plant or {}
        self.num, self.pinat = page.index(b"<b>000000</b>") + 3, page.index(b"Pin P2 is <b>") + 13
        self.visits, self.pin = 0, 0
        self.last = []                                     # the sequence numbers of the last 32 counted requests, the newest first

    def text(self, number, pin):
        """The answer to a request: header and page with this visit number and this level of the pin."""
        p = bytearray(self.page)
        p[self.num:self.num + 6] = b"%06d" % (number % 1000000)
        p[self.pinat] = 48 + pin
        return bytes(p)

    def kind(self, p):
        if len(p) == 40 and p[9] != 1 and p[33] == ACK:
            return "ack"
        if ones_sum(p[:20].ljust(20, b"\0")) != 0xFFFF:
            return "bad"
        if p[0] != 0x45:
            return "other"
        if struct.unpack(">H", p[2:4])[0] != len(p):
            return "bad"
        if struct.unpack(">H", p[6:8])[0] & 0x3FFF or p[16:20] != ME or p[9] not in (1, 6):
            return "other"
        if p[9] == 1:
            return "long" if len(p) > LONGEST else "good" if len(p) >= 28 and ones_sum(p[20:]) == 0xFFFF else "bad"
        return "good" if len(p) >= 34 and tcp_sum(p[12:16], p[16:20], p[20:]) == 0xFFFF else "bad"

    def wants(self, p):
        if self.kind(p) != "good":
            return False
        if p[9] == 1:
            return p[20:22] == b"\x08\x00"                 # an echo request
        t = Tcp(p)
        if not t.ok or t.flags & RST:
            return False
        if t.dport != 80 or t.flags & SYN:
            return True
        return bool(t.flags & ACK and t.len)

    def answer(self, p):
        """The answer to a packet for which wants() is true. Counts the visit and moves the pin if it is a new request."""
        src = p[12:16]
        if p[9] == 1:
            a = b"\0\0\0\0" + p[24:]
            s = 0xFFFF - ones_sum(a)                       # the reply holds the same data; the checksum is made as RFC 1624 does, from the old one
            old = struct.unpack(">H", p[22:24])[0] + 0x0800
            new = (old & 0xFFFF) + (old >> 16)
            if new % 0xFFFF == s % 0xFFFF:                 # 0 and 0xFFFF are the same number in this sum
                s = new
            return self.planted(ip_packet(ME, src, 1, b"\0\0" + struct.pack(">H", s) + p[24:]))
        t = Tcp(p)

        def tcp(flags, seq, options=b"", data=b""):
            return self.planted(tcp_packet(ME, src, t.dport, t.sport, seq, t.seq + t.len, flags, options, data, self.plant.get("ack", 0)))
        if t.dport != 80 or t.flags & (SYN | ACK) == SYN | ACK:
            return tcp(RST, t.ack) if t.flags & ACK else tcp(RST | ACK, 0)
        if t.flags & SYN:
            t.len = 1 + (t.flags & FIN != 0)               # data in a SYN are not taken
            return tcp(SYN | ACK, t.seq, b"\x02\x04\x05\xB4")
        if t.seq != t.ack:
            return tcp(ACK, t.ack)                         # not the first data of the connection
        if not t.data:
            return tcp(FIN | ACK, t.ack)                   # the client closes and has asked for nothing
        return tcp(FIN | PSH | ACK, t.ack, b"", self.request(t))

    def request(self, t):
        path = t.data[4:7]
        if t.head != 20 or t.data[:5] != b"GET /" or not (path[1:2] == b" " or path[1:3] in (b"0 ", b"1 ")):
            return self.t404
        if t.seq in self.last:
            back = self.last.index(t.seq)                  # the same request once more: its old number
        else:
            back = 0
            self.last = [t.seq] + self.last[:31]
            self.visits += 1
            if path[1:2] != b" ":
                self.pin = path[1] - 48
        return self.text(self.visits - back, self.pin)

    def planted(self, a):
        """The mistakes of the controls, as they must be seen on the line."""
        a = bytearray(a)
        if "ipsum" in self.plant:
            a[11] = (a[11] + 1) & 255
        if "tcpsum" in self.plant and a[9] == 6:
            a[37] = (a[37] + 1) & 255
        if "char" in self.plant and len(a) > 40 + self.plant["char"]:
            a[40 + self.plant["char"]] = ord("?")
        return bytes(a)
