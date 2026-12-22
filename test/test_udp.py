# net.pe 의 UDP echo(RFC 862)와 닫힌 포트의 ICMP port unreachable 을 RFC 768/792/1122 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for the UDP part of firmware/net.pe (docs/net.md). Run from a private run
directory with COCOTB_TEST_MODULES=test_udp; NET_FW selects another firmware file
(controls).

The datagrams and the expected replies are built here field by field from the RFCs, not
from the firmware: RFC 768 (UDP header, the pseudo header of source address, destination
address, zero, protocol 17 and UDP length, a computed checksum of 0 sent as 0xFFFF, a
received 0 meaning no checksum), RFC 862 (the echo service on port 7 sends the data
back), RFC 792 (destination unreachable: type 3, code 3 for port unreachable, 4 unused
bytes, the original IP header and the first 64 bits of its data), RFC 1122 3.2.2 (that
header and data unchanged; no ICMP error to a source that is not one host), 4.1.3.1 (port
unreachable for a port without a listener) and 4.1.3.4 (a non-zero wrong checksum is
discarded silently). Every checksum of an expected reply is computed from scratch with
the RFC 1071 function of test_net.py. The reply is decoded from TD+/TD- by the Manchester
decoder of test_eth.py, which also checks the 50 ns cell grid and TP_IDL.
"""
import os
import struct
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_eth import LineRecorder  # noqa: E402
from test_net import (BCAST, IP_A, IP_B, MAC_A, MAC_B, PEER, PEER_IP, ipv4, net_exchange,  # noqa: E402
                      net_status, rfc1071)

FW = os.environ.get("NET_FW", os.path.join(HERE, "..", "firmware", "net.pe"))
CLK_NS = 20


def words():
    with open(FW, encoding="utf8") as f:
        return assemble(f.read())[0]


def udp(src_ip, dst_ip, sport, dport, data, csum=None, ulen=None, no_csum=False):
    """RFC 768 datagram. csum overrides the checksum, no_csum sends 0 (none computed)."""
    ulen = 8 + len(data) if ulen is None else ulen
    hdr = struct.pack("!HHHH", sport, dport, ulen, 0)
    if csum is None:
        pseudo = bytes(src_ip) + bytes(dst_ip) + struct.pack("!BBH", 0, 17, ulen)
        csum = 0 if no_csum else (rfc1071(pseudo + hdr + bytes(data)) or 0xFFFF)
    return hdr[:6] + struct.pack("!H", csum) + bytes(data)


def udp_frame(data, dport=7, sport=40000, dst_ip=IP_A, src_ip=PEER_IP, dst=MAC_A, ident=0x2B1C,
              ttl=64, frag=0x4000, **kw):
    return build_frame(dst, PEER, 0x0800, ipv4(src_ip, dst_ip, 17,
                                               udp(src_ip, dst_ip, sport, dport, data, **kw),
                                               ident=ident, ttl=ttl, frag=frag))


def echo_model(req, mac, ip):
    """RFC 862: the data back in an answering datagram, from this address and port to the
    request's source address and port; the IP fields the reply keeps are the request's
    (identification, flags, TTL, TOS: the firmware's choice); a request without a
    checksum gets none, otherwise the checksum is computed from scratch."""
    data = req[:-4]
    _, tos, tlen, ip_id, frag, ttl, _, _, sip, dip = struct.unpack("!BBHHHBBH4s4s", data[14:34])
    assert dip == ip
    sport, dport, ulen, c = struct.unpack("!HHHH", data[34:42])
    payload = data[42:14 + tlen]
    pkt = ipv4(ip, sip, 17, udp(ip, sip, dport, sport, payload, no_csum=(c == 0)), ident=ip_id,
               ttl=ttl, frag=frag, tos=tos)
    reply = data[6:12] + mac + b"\x08\x00" + pkt
    return reply + bytes(len(data) - len(reply))


def unreach_model(req, mac, ip):
    """RFC 792 port unreachable to the request's source. Free choices of the firmware
    (identification and flags of the request, TTL 64, TOS 0) are checked separately by
    check_unreach against the RFC rules only."""
    data = req[:-4]
    _, _, _, ip_id, frag, _, _, _, sip, dip = struct.unpack("!BBHHHBBH4s4s", data[14:34])
    assert dip == ip
    msg = struct.pack("!BBHI", 3, 3, 0, 0) + data[14:42]
    msg = msg[:2] + struct.pack("!H", rfc1071(msg)) + msg[4:]
    return data[6:12] + mac + b"\x08\x00" + ipv4(ip, sip, 1, msg, ident=ip_id, ttl=64,
                                                  frag=frag, tos=0)


def check_unreach(req, body, mac, ip):
    """The RFC rules alone: addresses, IPv4 header (IHL 5, not a fragment, TTL above 0,
    protocol 1, total length = the bytes, checksum), ICMP type 3 code 3, unused 0, checksum,
    and the request's IP header and first 8 data bytes unchanged (RFC 1122 3.2.2)."""
    assert body[:6] == req[6:12] and body[6:12] == mac and body[12:14] == b"\x08\x00"
    vihl, _, tlen, _, frag, ttl, proto, _, sip, dip = struct.unpack("!BBHHHBBH4s4s", body[14:34])
    assert vihl == 0x45 and frag & 0x3FFF == 0 and ttl > 0 and proto == 1
    assert tlen == len(body) - 14 == 56, tlen
    assert sip == ip and dip == req[26:30]
    assert rfc1071(body[14:34]) == 0, "IP header checksum"
    assert body[34:42] == bytes([3, 3]) + body[36:38] + bytes(4), body[34:42].hex()
    assert rfc1071(body[34:14 + tlen]) == 0, "ICMP checksum"
    assert body[42:70] == req[14:42], "original header and 8 data bytes changed"


def check_echo(req, body):
    """The reply's IP and UDP checksums verify (or the UDP one is 0, none sent)."""
    tlen = struct.unpack("!H", body[16:18])[0]
    assert rfc1071(body[14:34]) == 0, "IP header checksum"
    sport, dport, ulen, c = struct.unpack("!HHHH", body[34:42])
    assert (sport, dport) == struct.unpack("!HH", req[34:38])[::-1]
    assert ulen == tlen - 20
    if c:
        pseudo = body[26:34] + struct.pack("!BBH", 0, 17, ulen)
        assert rfc1071(pseudo + body[34:14 + tlen]) == 0, "UDP checksum"


async def start(b, w, mac, ip, port=0):
    """Stop, load, MAC/IP and the echo port (0: the firmware's default 7) with DATA_W,
    LINE_CFG 0x05 (10BASE-T on, chip FCS, as test/eth_pb_mode.py reads it), soft reset, run hart 0."""
    await b.xfer([0x01, 0])
    await b.load(w)
    await b.xfer([0x12, 0] + list(mac) + list(ip))
    await b.xfer([0x12, 0x0F, port >> 8, port & 0xFF])
    await b.xfer([0x42, 0x05])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await Timer(5, unit="us")


def zero_sum_data(n, sport, dport, src_ip, dst_ip):
    """n data bytes whose UDP checksum computes to 0 (sent as 0xFFFF, RFC 768)."""
    data = bytearray(range(1, n + 1))
    data[-2:] = b"\x00\x00"
    pseudo = bytes(src_ip) + bytes(dst_ip) + struct.pack("!BBH", 0, 17, 8 + n)
    s = ~rfc1071(pseudo + struct.pack("!HHHH", sport, dport, 8 + n, 0) + bytes(data)) & 0xFFFF
    data[-2:] = struct.pack("!H", ~s & 0xFFFF)
    return bytes(data)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_udp_echo(dut):
    """RFC 862 echo on port 7: even and odd data lengths, an empty datagram, the largest
    datagram that fits the buffer (128 bytes before the FCS), a request without a checksum
    (0), a request whose checksum computes to 0 (sent as 0xFFFF); then, on the same
    assembly, the echo port set to 5000 by DATA_W."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    w = words()
    await start(b, w, MAC_A, IP_A)
    zs = zero_sum_data(20, 40000, 7, PEER_IP, IP_A)
    cases = [
        ("text 18", udp_frame(b"hello from a host!")),
        ("odd 33", udp_frame(bytes(range(0x30, 0x51)), sport=1234)),
        ("empty", udp_frame(b"")),
        ("largest 128", udp_frame(bytes(range(86)), sport=65535)),
        ("no checksum", udp_frame(b"no sum", no_csum=True)),
        ("checksum 0xFFFF", udp_frame(zs)),
    ]
    assert struct.unpack("!H", cases[-1][1][40:42])[0] == 0xFFFF
    assert len(cases[3][1]) == 132
    times = []
    for name, req in cases:
        body = echo_model(req, MAC_A, IP_A)
        t, e = await net_exchange(b, rec, req, body, code=0x03)
        check_echo(req, body)
        times.append(t)
        dut._log.info(f"UDP echo {name}: {len(req) - 4} bytes, response {t:.0f} ns "
                      f"({t / CLK_NS:.0f} clocks), reply ends {e:.0f} ns")
        assert t < 40000
    assert await net_status(b) == [0x03, 0, len(cases), 0, 0]
    await start(b, w, MAC_A, IP_A, port=5000)
    req = udp_frame(b"port 5000", dport=5000)
    await net_exchange(b, rec, req, echo_model(req, MAC_A, IP_A), code=0x03)
    req = udp_frame(b"port 7 is closed now")
    await net_exchange(b, rec, req, unreach_model(req, MAC_A, IP_A), code=0x04)
    dut._log.info(f"UDP echo response times {min(times):.0f} to {max(times):.0f} ns")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_udp_port_unreachable(dut):
    """A datagram for a port without a service gets an ICMP port unreachable carrying its
    IP header and first 8 data bytes (RFC 792, RFC 1122 3.2.2, 4.1.3.1), checked against
    the RFC rules and byte for byte; a short and a long datagram, one without a checksum.
    No error goes to a source that is not one host (0.0.0.0, 127.0.0.1, 224.0.0.9,
    255.255.255.255): ignored with 0x55."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await start(b, words(), MAC_B, IP_B)
    reqs = [udp_frame(b"x", dport=9, dst_ip=IP_B, dst=MAC_B),
            udp_frame(bytes(range(80)), dport=53, sport=5353, dst_ip=IP_B, dst=MAC_B,
                      ident=0x0101, ttl=3, frag=0),
            udp_frame(b"no checksum here", dport=6, dst_ip=IP_B, dst=MAC_B, no_csum=True)]
    for req in reqs:
        body = unreach_model(req, MAC_B, IP_B)
        t, e = await net_exchange(b, rec, req, body, code=0x04)
        check_unreach(req, body, MAC_B, IP_B)
        dut._log.info(f"port unreachable for {len(req) - 4} bytes: response {t:.0f} ns "
                      f"({t / CLK_NS:.0f} clocks), reply ends {e:.0f} ns")
        assert t < 80000      # no RFC limit: a regression bound (two checksums, 28-byte copy)
    for src in ([0, 0, 0, 0], [127, 0, 0, 1], [224, 0, 0, 9], [255] * 4):
        await net_exchange(b, rec, udp_frame(b"abc", dport=9, dst_ip=IP_B, dst=MAC_B,
                                             src_ip=bytes(src)), None, code=0x55)
    assert await net_status(b) == [0x55, 0, 3, 0, 4]


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_udp_errors(dut):
    """Datagrams the firmware must drop without a reply: a wrong non-zero UDP checksum
    (RFC 1122 4.1.3.4, also on a closed port: no port unreachable), a UDP length above and
    below the IP payload length, a UDP length below 8; UDP to the broadcast MAC, to
    another IP, TCP. A good echo afterwards is answered."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await start(b, words(), MAC_A, IP_A)
    good = udp_frame(b"0123456789")
    gc = struct.unpack("!H", good[40:42])[0]
    cases = [
        ("bad checksum", udp_frame(b"0123456789", csum=gc ^ 0x0040), 0x86),
        ("bad checksum, closed port", udp_frame(b"0123456789", dport=9, csum=0x1234), 0x86),
        ("UDP length 2 above", udp_frame(b"0123456789", ulen=20), 0x85),
        ("UDP length 2 below", udp_frame(b"0123456789", ulen=16), 0x85),
        ("UDP length 4", udp_frame(b"", ulen=4), 0x85),
        ("broadcast MAC", udp_frame(b"0123456789", dst=BCAST), 0x40),
        ("other IP", udp_frame(b"0123456789", dst_ip=IP_B), 0x52),
        ("TCP", build_frame(MAC_A, PEER, 0x0800, ipv4(PEER_IP, IP_A, 6, bytes(20))), 0x51),
    ]
    for name, frame, code in cases:
        dut._log.info(f"{name}: expect code {code:#x}")
        await net_exchange(b, rec, frame, None, code=code)
    assert await net_status(b) == [0x51, 0, 0, 5, 3]
    await net_exchange(b, rec, good, echo_model(good, MAC_A, IP_A), code=0x03)
    assert await net_status(b) == [0x03, 0, 1, 5, 3]
