# TCP echo 서버(tcp_echo 펌웨어)의 상대편 TCP 클라이언트를 RFC 9293/791/1071/862 원문에서 쓴 시험 모형: 프레임 생성, 해석, 조항 판정, pcap 기록, selftest
# SPDX-License-Identifier: Apache-2.0
"""Test model of the third blind round's pick `tcp_echo` (heldout/record.json, pick 2).

The chip is a TCP echo server (RFC 862: "Once a connection is established any data
received is sent back. This continues until the calling user terminates the
connection.") on one port, one connection at a time. This module is the other end: a
TCP client written from the sources recorded in docs/sources.tsv, not from any firmware.
It has no simulator in it (`python3 test/tcp_echo_model.py` runs its selftest); the
cocotb glue and the tests are in test/test_tcp_echo.py.

Rules the model checks on every frame the chip sends (the clause in brackets):
- Ethernet II: to the client's MAC, from the chip's MAC, type 0x0800. A frame shorter
  than 60 bytes before the FCS is an error; the padding after the IP datagram is ignored.
- IPv4 [RFC 791 3.1]: version 4, IHL >= 5, total length >= header and <= the frame,
  header checksum [RFC 791 3.1, RFC 1071] right, MF = 0 and fragment offset 0, TTL > 0,
  protocol 6, source the chip's address, destination the client's.
- TCP header [RFC 9293 3.1]: ports, data offset >= 5 and inside the datagram, the four
  reserved bits 0, checksum over the pseudo header (source, destination, zero, 6, TCP
  length) right, options well formed [3.2]; the MSS option only with SYN [3.2].
- Sequence and acknowledgment [3.3.1, 3.4]: arithmetic modulo 2^32; after the SYN every
  segment carries ACK [3.1 "Once a connection is established, this is always sent"];
  SND.UNA =< SEG.ACK =< SND.NXT of the client; data in order at RCV.NXT, or a
  retransmission of data already received (counted, not added twice); no segment longer
  than the client's MSS or past the client's window [3.7.1, 3.8.6].
- Connection states [3.5, 3.6, 3.10.7]: SYN,ACK acknowledges ISS+1; FIN only after the
  client's FIN has been acknowledged or with that ACK (the echo server closes when the
  client terminates, RFC 862); RST forms of 3.10.7.1 and 3.10.7.2 checked by
  `expect_rst`.
"""
import struct
import sys

ETH_IP = 0x0800
PROTO_TCP = 6
FIN, SYN, RST, PSH, ACK, URG = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
DEFAULT_MSS = 536          # RFC 9293 3.7.1: default send MSS for IPv4 without the option
MOD = 1 << 32


class ModelError(AssertionError):
    """A frame from the chip breaks a rule; the message names the clause."""


def rfc1071(data):
    """RFC 1071 section 1: one's complement of the one's complement sum of 16-bit words,
    an odd byte padded with zero."""
    data = bytes(data) + (b"\x00" if len(data) % 2 else b"")
    s = 0
    for i in range(0, len(data), 2):
        s += (data[i] << 8) | data[i + 1]
        s = (s & 0xFFFF) + (s >> 16)          # end-around carry, RFC 1071 4.1
    return ~s & 0xFFFF


def seq_add(a, n):
    return (a + n) % MOD


def seq_le(a, b):
    """a =< b modulo 2^32 (RFC 9293 3.4): b - a in [0, 2^31)."""
    return (b - a) % MOD < (1 << 31)


def seq_lt(a, b):
    return a != b and seq_le(a, b)


def ipv4(src, dst, payload, ident=0, ttl=64, frag=0x4000, tos=0, csum=None, tlen=None,
         proto=PROTO_TCP):
    """RFC 791 3.1 header without options (IHL 5) and the payload."""
    tlen = 20 + len(payload) if tlen is None else tlen
    hdr = struct.pack("!BBHHHBBH4s4s", 0x45, tos, tlen, ident, frag, ttl, proto, 0, src, dst)
    c = rfc1071(hdr) if csum is None else csum
    return hdr[:10] + struct.pack("!H", c) + hdr[12:] + bytes(payload)


def tcp(src_ip, dst_ip, sport, dport, seq, ack, flags, window, data=b"", mss=None,
        csum=None, csum_xor=0):
    """RFC 9293 3.1 segment; mss adds the 3.2 option kind 2 length 4 (SYN only);
    csum overrides the checksum, csum_xor spoils the computed one."""
    opts = struct.pack("!BBH", 2, 4, mss) if mss is not None else b""
    off = (20 + len(opts)) // 4
    hdr = struct.pack("!HHIIBBHHH", sport, dport, seq, ack, off << 4, flags, window, 0, 0) + opts
    seg = hdr + bytes(data)
    if csum is None:
        pseudo = bytes(src_ip) + bytes(dst_ip) + struct.pack("!BBH", 0, PROTO_TCP, len(seg))
        csum = rfc1071(pseudo + seg) ^ csum_xor
    return seg[:16] + struct.pack("!H", csum) + seg[18:]


def ethernet(dst, src, payload):
    """Ethernet II header and payload, padded with zero to 60 bytes (no FCS)."""
    return (bytes(dst) + bytes(src) + struct.pack("!H", ETH_IP) + bytes(payload)).ljust(60, b"\x00")


class Segment:
    """A parsed and checked TCP segment from the chip."""

    def __init__(self, seq, ack, flags, window, data, mss, ip_id, frame):
        self.seq, self.ack, self.flags, self.window = seq, ack, flags, window
        self.data, self.mss, self.ip_id, self.frame = data, mss, ip_id, frame

    @property
    def seg_len(self):
        """SEG.LEN (RFC 9293 3.3.1): data octets plus one for SYN and one for FIN."""
        return len(self.data) + (1 if self.flags & SYN else 0) + (1 if self.flags & FIN else 0)

    def __repr__(self):
        names = "".join(n for n, f in (("F", FIN), ("S", SYN), ("R", RST), ("P", PSH), ("A", ACK),
                                        ("U", URG)) if self.flags & f)
        return (f"<{names} seq={self.seq:#010x} ack={self.ack:#010x} win={self.window} "
                f"len={len(self.data)}{' mss=%d' % self.mss if self.mss is not None else ''}>")


def parse(frame, me_mac, chip_mac, me_ip, chip_ip, chip_port=None, me_port=None):
    """Check one Ethernet frame (FCS removed) against the rules in the module text and
    return its Segment. Raises ModelError naming the clause."""
    f = bytes(frame)
    if len(f) < 60:
        raise ModelError(f"Ethernet: {len(f)}-byte frame, the minimum is 60 before the FCS")
    if f[0:6] != bytes(me_mac) or f[6:12] != bytes(chip_mac):
        raise ModelError(f"Ethernet: addresses {f[0:6].hex()} <- {f[6:12].hex()}")
    if struct.unpack("!H", f[12:14])[0] != ETH_IP:
        raise ModelError(f"Ethernet: type {f[12:14].hex()}, want 0800")
    ip = f[14:]
    vihl, _, tlen, ip_id, frag, ttl, proto, _, src, dst = struct.unpack("!BBHHHBBH4s4s", ip[:20])
    ihl = (vihl & 15) * 4
    if vihl >> 4 != 4 or ihl < 20:
        raise ModelError(f"RFC 791 3.1: version/IHL byte {vihl:#04x}")
    if tlen < ihl + 20 or tlen > len(ip):
        raise ModelError(f"RFC 791 3.1: total length {tlen} with {len(ip)} bytes after the Ethernet header")
    if rfc1071(ip[:ihl]) != 0:
        raise ModelError("RFC 791 3.1: header checksum does not verify")
    if frag & 0x3FFF:
        raise ModelError(f"RFC 791 3.1: fragment (flags/offset {frag:#06x})")
    if ttl == 0 or proto != PROTO_TCP:
        raise ModelError(f"RFC 791 3.1: TTL {ttl}, protocol {proto}")
    if src != bytes(chip_ip) or dst != bytes(me_ip):
        raise ModelError(f"RFC 791 3.1: addresses {src.hex()} -> {dst.hex()}")
    seg = ip[ihl:tlen]
    sport, dport, seq, ack, offb, flags, window, csum, _ = struct.unpack("!HHIIBBHHH", seg[:20])
    off = (offb >> 4) * 4
    if off < 20 or off > len(seg):
        raise ModelError(f"RFC 9293 3.1: data offset {off} in a {len(seg)}-byte segment")
    if offb & 0x0F:
        raise ModelError(f"RFC 9293 3.1: reserved bits {offb & 0x0F:#x} not zero")
    pseudo = src + dst + struct.pack("!BBH", 0, PROTO_TCP, len(seg))
    if rfc1071(pseudo + seg) != 0:
        raise ModelError("RFC 9293 3.1: TCP checksum does not verify")
    if chip_port is not None and sport != chip_port:
        raise ModelError(f"RFC 9293 3.1: source port {sport}, want {chip_port}")
    if me_port is not None and dport != me_port:
        raise ModelError(f"RFC 9293 3.1: destination port {dport}, want {me_port}")
    mss, i, opts = None, 20, seg[20:off]
    i = 0
    while i < len(opts):
        kind = opts[i]
        if kind == 0:
            break
        if kind == 1:
            i += 1
            continue
        if i + 1 >= len(opts) or opts[i + 1] < 2 or i + opts[i + 1] > len(opts):
            raise ModelError(f"RFC 9293 3.2: option {kind} badly formed ({opts.hex()})")
        if kind == 2:
            if opts[i + 1] != 4:
                raise ModelError(f"RFC 9293 3.2: MSS option length {opts[i + 1]}")
            if not flags & SYN:
                raise ModelError("RFC 9293 3.2: MSS option in a segment without SYN")
            mss = struct.unpack("!H", opts[i + 2:i + 4])[0]
        i += opts[i + 1]
    return Segment(seq, ack, flags, window, seg[off:], mss, ip_id, f)


class Client:
    """The client side of one connection (RFC 9293 3.3.1 variables). Sans-IO: the
    methods return frames to send; `receive` checks a frame from the chip and moves the
    state. The test decides when to send what, so a lost or late segment is a test
    choice, not a model one."""

    def __init__(self, me_mac, chip_mac, me_ip, chip_ip, me_port, chip_port, iss, mss=1460,
                 window=4096):
        self.me_mac, self.chip_mac, self.me_ip, self.chip_ip = me_mac, chip_mac, me_ip, chip_ip
        self.me_port, self.chip_port = me_port, chip_port
        self.iss, self.mss, self.rcv_wnd = iss, mss, window
        self.snd_una = self.snd_nxt = iss
        self.irs = self.rcv_nxt = None
        self.snd_wnd, self.peer_mss = 0, None
        self.state = "CLOSED"
        self.sent = bytearray()        # data sent, from ISS+1 on
        self.echo = bytearray()        # data received in order
        self.dup_data = 0              # bytes received again (retransmissions)
        self.ip_id = 0x3000
        self.peer_fin = False
        self.acked, self.wnd_sent = 0, 0  # last ACK sent and the window it advertised
        self.log = []                  # (direction, Segment or description)

    # --- frames to send ---------------------------------------------------------------
    def frame(self, seq, ack, flags, data=b"", mss=None, window=None, **kw):
        self.ip_id = (self.ip_id + 1) & 0xFFFF
        if flags & ACK:
            self.acked, self.wnd_sent = ack, self.rcv_wnd if window is None else window
        t = tcp(self.me_ip, self.chip_ip, self.me_port, self.chip_port, seq, ack, flags,
                self.rcv_wnd if window is None else window, data, mss, **kw)
        f = ethernet(self.chip_mac, self.me_mac, ipv4(self.me_ip, self.chip_ip, t, ident=self.ip_id))
        self.log.append(("out", f"flags={flags:#04x} seq={seq:#010x} ack={ack:#010x} len={len(data)}"))
        return f

    def syn(self):
        """<SEQ=ISS><CTL=SYN> with the MSS option [3.5, 3.7.1]."""
        assert self.state in ("CLOSED", "SYN-SENT")
        self.state, self.snd_nxt = "SYN-SENT", seq_add(self.iss, 1)
        self.syn_window = self.rcv_wnd
        return self.frame(self.iss, 0, SYN, mss=self.mss)

    def ack(self, window=None):
        return self.frame(self.snd_nxt, self.rcv_nxt, ACK, window=window)

    def send(self, data, push=True):
        """Data at SND.NXT; it must fit the chip's MSS and window (the client respects
        both, 3.7.1 and 3.8.6)."""
        assert self.state == "ESTABLISHED", self.state
        limit = min(self.peer_mss, self.snd_wnd - (self.snd_nxt - self.snd_una) % MOD)
        assert len(data) <= limit, f"{len(data)} bytes, the chip allows {limit}"
        f = self.frame(self.snd_nxt, self.rcv_nxt, ACK | (PSH if push else 0), data)
        self.sent += data
        self.snd_nxt = seq_add(self.snd_nxt, len(data))
        return f

    def resend(self, start, n):
        """Data sent before, again, from offset start of the stream (a client retransmission)."""
        data = bytes(self.sent[start:start + n])
        return self.frame(seq_add(self.iss, 1 + start), self.rcv_nxt, ACK | PSH, data)

    def fin(self):
        """<SEQ=SND.NXT><ACK=RCV.NXT><CTL=FIN,ACK>: the client terminates [3.6]."""
        assert self.state in ("ESTABLISHED", "CLOSE-WAIT"), self.state
        f = self.frame(self.snd_nxt, self.rcv_nxt, FIN | ACK)
        self.snd_nxt = seq_add(self.snd_nxt, 1)
        self.state = "FIN-WAIT-1" if self.state == "ESTABLISHED" else "LAST-ACK"
        return f

    def rst(self):
        return self.frame(self.snd_nxt, 0, RST)

    # --- frames received ----------------------------------------------------------------
    def receive(self, frame):
        """Check one frame from the chip against the rules of the module text and the
        state of this connection; return the Segment."""
        s = parse(frame, self.me_mac, self.chip_mac, self.me_ip, self.chip_ip,
                  self.chip_port, self.me_port)
        self.log.append(("in", s))
        if s.flags & RST:
            raise ModelError(f"RFC 9293 3.10.7: unexpected RST {s} in {self.state}")
        if self.state == "SYN-SENT":
            if s.flags & (SYN | ACK) != SYN | ACK:
                raise ModelError(f"RFC 9293 3.5: want SYN,ACK in SYN-SENT, got {s}")
            if s.ack != self.snd_nxt:
                raise ModelError(f"RFC 9293 3.10.7.3: SYN,ACK acknowledges {s.ack:#x}, want ISS+1 {self.snd_nxt:#x}")
            if s.data or s.flags & FIN:
                raise ModelError(f"RFC 862: data or FIN in the SYN,ACK before any data {s}")
            self.irs, self.rcv_nxt = s.seq, seq_add(s.seq, 1)
            self.acked, self.wnd_sent = self.rcv_nxt, self.syn_window   # the SYN's window, from RCV.NXT
            self.snd_una = s.ack
            self.peer_mss = DEFAULT_MSS if s.mss is None else s.mss
            self.snd_wnd = s.window
            self.state = "ESTABLISHED"
            return s
        if s.flags & SYN:
            if seq_add(s.seq, 1) == self.rcv_nxt and s.flags & ACK and not s.data:
                self.dup_data += 1          # SYN,ACK again: our ACK was lost (3.5 recovery)
                return s
            raise ModelError(f"RFC 9293 3.10.7.4: SYN {s} in {self.state}")
        if not s.flags & ACK:
            raise ModelError(f"RFC 9293 3.1: ACK bit off after the SYN in {s}")
        if not (seq_le(self.snd_una, s.ack) and seq_le(s.ack, self.snd_nxt)):
            raise ModelError(f"RFC 9293 3.3.1: SEG.ACK {s.ack:#x} outside SND.UNA {self.snd_una:#x} "
                             f"..SND.NXT {self.snd_nxt:#x}")
        if len(s.data) > self.mss:
            raise ModelError(f"RFC 9293 3.7.1: {len(s.data)} data bytes, the client's MSS is {self.mss}")
        if s.data or s.flags & FIN:
            if s.seq == self.rcv_nxt:
                edge = seq_add(self.acked, self.wnd_sent)
                if not seq_le(seq_add(s.seq, len(s.data)), edge):
                    raise ModelError(f"RFC 9293 3.8.6: data up to {seq_add(s.seq, len(s.data)):#x} past the "
                                     f"client's window edge {edge:#x} (ACK {self.acked:#x} + window {self.wnd_sent})")
                self.echo += s.data
                self.rcv_nxt = seq_add(self.rcv_nxt, len(s.data))
                if s.flags & FIN:
                    if not self.state.startswith("FIN-WAIT") and self.state != "CLOSING":
                        raise ModelError(f"RFC 862: the server closed before the client terminated: {s}")
                    self.rcv_nxt = seq_add(self.rcv_nxt, 1)
                    self.peer_fin = True
            elif seq_lt(s.seq, self.rcv_nxt) and seq_le(seq_add(s.seq, s.seg_len), self.rcv_nxt):
                self.dup_data += len(s.data) or 1
            else:
                raise ModelError(f"RFC 9293 3.4: segment {s} not at RCV.NXT {self.rcv_nxt:#x}")
        elif s.seq != self.snd_una_peer():
            raise ModelError(f"RFC 9293 3.4: empty segment {s} at a sequence number other than the chip's SND.NXT {self.snd_una_peer():#x}")
        if seq_lt(self.snd_una, s.ack) or s.ack == self.snd_una:
            self.snd_una = s.ack
            self.snd_wnd = s.window
        if self.state == "FIN-WAIT-1" and self.snd_una == self.snd_nxt:
            self.state = "FIN-WAIT-2"
        if self.peer_fin and self.state in ("FIN-WAIT-1", "FIN-WAIT-2"):
            self.state = "TIME-WAIT" if self.state == "FIN-WAIT-2" else "CLOSING"
        if self.state == "CLOSING" and self.snd_una == self.snd_nxt:
            self.state = "TIME-WAIT"
        return s

    def snd_una_peer(self):
        """The sequence number the chip's next new octet takes, as the client knows it:
        RCV.NXT (an ACK-only segment carries SEQ = the sender's SND.NXT)."""
        return self.rcv_nxt


def expect_rst(frame, offending, me_mac, chip_mac, me_ip, chip_ip, chip_port, me_port):
    """RFC 9293 3.10.7.1 and 3.10.7.2: the reset for a segment that reached no
    connection. offending = (seq, ack, flags, data length) of the client's segment:
    with ACK, <SEQ=SEG.ACK><CTL=RST>; without, <SEQ=0><ACK=SEG.SEQ+SEG.LEN><CTL=RST,ACK>."""
    s = parse(frame, me_mac, chip_mac, me_ip, chip_ip, chip_port, me_port)
    seq, ack, flags, n = offending
    if not s.flags & RST or s.data or s.flags & (SYN | FIN):
        raise ModelError(f"RFC 9293 3.10.7.1: want a bare RST, got {s}")
    if flags & ACK:
        if s.seq != ack or s.flags & ACK:
            raise ModelError(f"RFC 9293 3.10.7.1: want <SEQ={ack:#x}><CTL=RST>, got {s}")
    else:
        seg_len = n + (1 if flags & SYN else 0) + (1 if flags & FIN else 0)
        if s.seq != 0 or not s.flags & ACK or s.ack != seq_add(seq, seg_len):
            raise ModelError(f"RFC 9293 3.10.7.1: want <SEQ=0><ACK={seq_add(seq, seg_len):#x}><CTL=RST,ACK>, got {s}")
    return s


def write_pcap(path, frames):
    """libpcap file, link type 1 (Ethernet), frames without FCS; frames = [(time ns, bytes)].
    Read by the external judge tshark (heldout/judge_rules_blind3.md)."""
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B23C4D, 2, 4, 0, 0, 65535, 1))   # ns resolution
        for t, fr in frames:
            t = int(t)
            f.write(struct.pack("<IIII", t // 1_000_000_000, t % 1_000_000_000, len(fr), len(fr)))
            f.write(bytes(fr))


# --- selftest: the model against the sources, no simulator -----------------------------------
def selftest(tshark=None):
    # RFC 1071 3: the example sum 00 01 f2 03 f4 f5 f6 f7 -> ddf2, checksum ~ddf2 = 220d
    assert rfc1071(bytes.fromhex("0001f203f4f5f6f7")) == 0x220D
    assert rfc1071(bytes.fromhex("0001f203f4f5f6f7220d")) == 0
    # modulo 2^32 comparisons (3.4)
    assert seq_lt(0xFFFFFFF0, 0x10) and not seq_lt(0x10, 0xFFFFFFF0) and seq_le(5, 5)
    me_mac, chip_mac = bytes.fromhex("0a0b0c0d0e0f"), bytes.fromhex("02aabbccddee")
    me_ip, chip_ip = bytes([192, 168, 10, 1]), bytes([192, 168, 10, 2])
    c = Client(me_mac, chip_mac, me_ip, chip_ip, 40000, 7, iss=0xFFFFFFF0)
    syn = c.syn()
    assert len(syn) == 60 and syn[14] == 0x45 and rfc1071(syn[14:34]) == 0
    # a SYN,ACK as a correct server would send it, built with the same functions but the roles swapped
    def chip_frame(seq, ack, flags, data=b"", mss=None, window=1024, xor=0, frm=chip_mac):
        t = tcp(chip_ip, me_ip, 7, 40000, seq, ack, flags, window, data, mss, csum_xor=xor)
        return ethernet(me_mac, frm, ipv4(chip_ip, me_ip, t, ident=1))
    s = c.receive(chip_frame(0x1000, 0xFFFFFFF1, SYN | ACK, mss=64))
    assert c.state == "ESTABLISHED" and c.peer_mss == 64 and c.rcv_nxt == 0x1001
    out = [syn, c.ack(), c.send(b"hello, wrap")]
    assert c.snd_nxt == (0xFFFFFFF1 + 11) % MOD          # the sequence wraps past 2^32
    c.receive(chip_frame(0x1001, c.snd_nxt, ACK | PSH, b"hello, wrap"))
    assert bytes(c.echo) == b"hello, wrap" and c.snd_una == c.snd_nxt
    c.receive(chip_frame(0x1001, c.snd_nxt, ACK | PSH, b"hello, wrap"))   # retransmission
    assert c.dup_data == 11 and bytes(c.echo) == b"hello, wrap"
    # each rule fails on its own changed frame (negative controls of the model)
    bad = {
        "checksum": chip_frame(0x100C, c.snd_nxt, ACK, xor=1),
        "ack past SND.NXT": chip_frame(0x100C, seq_add(c.snd_nxt, 1), ACK),
        "out of order": chip_frame(0x1010, c.snd_nxt, ACK | PSH, b"x"),
        "no ACK bit": chip_frame(0x100C, c.snd_nxt, PSH, b"x"),
        "MSS without SYN": chip_frame(0x100C, c.snd_nxt, ACK, mss=64),
        "FIN before the client": chip_frame(0x100C, c.snd_nxt, ACK | FIN),
        "wrong source MAC": chip_frame(0x100C, c.snd_nxt, ACK, frm=bytes(6)),
        "RST": chip_frame(0x100C, c.snd_nxt, RST | ACK),
    }
    for name, fr in bad.items():
        try:
            c.receive(fr)
        except ModelError:
            continue
        raise AssertionError(f"model accepted: {name}")
    short = chip_frame(0x100C, c.snd_nxt, ACK)[:54]
    try:
        c.receive(short)
        raise AssertionError("model accepted a 54-byte frame")
    except ModelError:
        pass
    out.append(c.fin())
    c.receive(chip_frame(0x100C, c.snd_nxt, ACK | FIN))
    assert c.state == "TIME-WAIT" and c.rcv_nxt == 0x100D
    out.append(c.ack())
    # RST forms of 3.10.7.1
    rst1 = chip_frame(0, 0x12345679, RST | ACK)
    expect_rst(rst1, (0x12345678, 0, SYN, 0), me_mac, chip_mac, me_ip, chip_ip, 7, 40000)
    rst2 = chip_frame(0xABCD, 0, RST)
    expect_rst(rst2, (5, 0xABCD, ACK, 3), me_mac, chip_mac, me_ip, chip_ip, 7, 40000)
    for wrong, off in ((rst1, (0x12345678, 0, SYN, 1)), (rst2, (5, 0xABCE, ACK, 3))):
        try:
            expect_rst(wrong, off, me_mac, chip_mac, me_ip, chip_ip, 7, 40000)
            raise AssertionError("expect_rst accepted a wrong reset")
        except ModelError:
            pass
    # window: a client that advertised 8 bytes refuses a 9-byte segment (3.8.6)
    w = Client(me_mac, chip_mac, me_ip, chip_ip, 40000, 7, iss=100, window=8)
    w.syn()
    w.receive(chip_frame(0x2000, 101, SYN | ACK, mss=64))
    w.ack()
    w.send(b"123456789"[:8])
    w.receive(chip_frame(0x2001, w.snd_nxt, ACK | PSH, b"1234"))
    try:
        w.receive(chip_frame(0x2005, w.snd_nxt, ACK | PSH, b"56789"))
        raise AssertionError("model accepted data past the window")
    except ModelError:
        pass
    if tshark:
        _tshark_check(tshark, [syn, out[1], out[2], chip_frame(0x1001, c.snd_nxt, ACK, window=512)],
                      [chip_frame(0x100C, c.snd_nxt, ACK, xor=1)])
    return "TCP_ECHO_MODEL SELFTEST PASS"


def _tshark_check(tshark, good, bad):
    """The model's frames read by tshark with checksum validation on: no error in the good
    ones, a TCP checksum error in each bad one (the judge's changed-byte control)."""
    import os
    import subprocess
    import tempfile
    d = tempfile.mkdtemp()
    for name, frames, want_err in (("good", good, False), ("bad", bad, True)):
        p = os.path.join(d, name + ".pcap")
        write_pcap(p, [(i * 1000, f) for i, f in enumerate(frames)])
        r = subprocess.run([tshark, "-r", p, "-o", "tcp.check_checksum:TRUE", "-o", "ip.check_checksum:TRUE",
                            "-T", "fields", "-e", "_ws.expert.message", "-e", "tcp.checksum.status",
                            "-e", "ip.checksum.status"], capture_output=True, text=True, check=True)
        rows = r.stdout.strip().splitlines()
        assert len(rows) == len(frames), r.stdout
        for row in rows:
            _, tcp_status, ip_status = row.split("\t")
            assert ip_status == "1", (name, row)              # 1 good, 0 bad, 2 not checked
            assert tcp_status == ("0" if want_err else "1"), (name, row)


if __name__ == "__main__":
    ts = None
    if "--tshark" in sys.argv:
        import shutil
        ts = shutil.which("tshark")
        assert ts, "tshark not found"
    print(selftest(ts))
