# 펌웨어가 rxarm/rxwait/rxbytes/txframe 와 프레임 버퍼 ld/st 로 받은 프레임을 읽고 고쳐 다시 보내는 경로를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame  # noqa: E402
from test import Bench  # noqa: E402
from test_eth import LineRecorder, check_frame, crc32_bitwise, decode_frame, wait_idle  # noqa: E402
from test_eth_rx import drive_line, manchester, read_buffer, rx_status  # noqa: E402

MAC = bytes.fromhex("02aabbccddee")
PEER = bytes.fromhex("0a0b0c0d0e0f")


async def wait_armed(b):
    for _ in range(100):
        if (await rx_status(b))["own"]:
            return
        await ClockCycles(b.dut.clk, 20)
    raise AssertionError("firmware never armed the receiver")


async def play(b, frame):
    await wait_armed(b)
    await drive_line(b, manchester(frame))
    await Timer(2, unit="us")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fw_reads_received_frame(dut):
    """rxarm, rxwait (Z=0 for a good frame), rxbytes, and ld from the frame buffer at 0x20 +
    byte, both absolute and through a register."""
    b = Bench(dut)
    await b.start()
    frame = build_frame(MAC, PEER, 0x88B5, b"to the firmware")
    await b.run_program(text="""
        rxarm
        rxwait
        jz bad
        rxbytes r0
        txb r0
        ld r1, 0x20+12
        txb r1
        ld r1, 0x20+13
        txb r1
        ldi r2, 0x20+63
        ld r1, [r2]
        txb r1
        halt
bad:    ldi r0, 0xEE
        txb r0
        halt
""")
    await play(b, frame)
    assert await b.recv(4) == [64, 0x88, 0xB5, frame[63]]


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_fw_answers_in_place(dut):
    """The firmware swaps the two MAC addresses in the received frame and sends it back
    with txframe (length - 4, the chip appends the FCS), twice in a row, without the host."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await b.xfer([0x42, 0x05])  # 10BASE-T on, the chip's FCS (bits 0 and 2 as test/eth_pb_mode.py reads them)
    await b.run_program(text="""
loop:   rxarm
        rxwait
        jz loop
        ldi r1, 0x20
        ldi r2, 0x26
        ldi r3, 6
swap:   ld r4, [r1]
        ld r5, [r2]
        st r5, [r1]
        st r4, [r2]
        addi r1, 1
        addi r2, 1
        djnz r3, swap
        rxbytes r0
        addi r0, -4
        txframe r0
        jmp loop
""")
    for payload in (b"first", b"second, a longer one that still fits" * 2):
        frame = build_frame(MAC, PEER, 0x88B5, payload)
        n0 = len(rec.events)
        await play(b, frame)
        await Timer(5, unit="us")
        await wait_idle(b, timeout_us=400)
        await Timer(1, unit="us")
        body = PEER + MAC + frame[12:-4]
        res = decode_frame(rec.segments(t_from=rec.events[n0][0] - 1))
        check_frame(dut, res, body + crc32_bitwise(body).to_bytes(4, "little"))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fw_buffer_ownership(dut):
    """A frame buffer store lands while the buffer is free and is dropped while the
    receiver owns it; addresses 0xA0 and up read 0."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        ldi r0, 0x11
        st r0, 0x20
        rxarm
        ldi r0, 0x22
        st r0, 0x21
        ldi r1, 0xA5
        ld r2, [r1]
        txb r2
        halt
""")
    assert await b.recv(1) == [0]
    await b.xfer([0x43, 0])  # cancel the receive
    assert await read_buffer(b, 2) == bytes([0x11, 0x00])


# ---- firmware/net.pe: ARP (RFC 826) and ICMP echo (RFC 792) responder.
# Requests are built here field by field from the RFCs with struct and checked with an
# independent RFC 1071 checksum; the expected replies come from the same field model,
# with every checksum computed from scratch, not from the firmware's in-place rewrite.
import struct  # noqa: E402

from peasm import assemble  # noqa: E402
from test_eth_rx import BIT_PS  # noqa: E402

MAC_A, IP_A = MAC, bytes([192, 168, 10, 20])
MAC_B, IP_B = bytes.fromhex("0212345678ab"), bytes([10, 1, 2, 3])
PEER_IP = bytes([192, 168, 10, 1])
DEF_MAC, DEF_IP = bytes.fromhex("020000000001"), bytes([192, 168, 0, 2])  # .equ in net.pe
BCAST = b"\xff" * 6
NET_STATUS = 0x0A  # counters: ARP replies, echo replies, errors, ignored; then last code
LINUX_DATA = struct.pack("<QQ", 1762700000, 123456) + bytes(range(0x10, 0x38))  # 56 bytes
WINDOWS_DATA = b"abcdefghijklmnopqrstuvwabcdefghi"  # 32 bytes


def rfc1071(data):
    """Internet checksum: one's complement of the one's complement sum of 16-bit words."""
    data = bytes(data) + (b"\x00" if len(data) % 2 else b"")
    s = sum((data[i] << 8) | data[i + 1] for i in range(0, len(data), 2))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def rfc1624_eqn3(hc, m, m_new):
    """RFC 1624 eqn. 3: HC' = ~(~HC + ~m + m'), one's complement arithmetic."""
    s = (~hc & 0xFFFF) + (~m & 0xFFFF) + m_new
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def ipv4(src, dst, proto, payload, ident=0x1C46, ttl=64, frag=0x4000, tos=0, csum=None,
         tlen=None):
    """RFC 791 header (IHL 5) + payload; csum overrides the computed header checksum."""
    tlen = 20 + len(payload) if tlen is None else tlen
    hdr = struct.pack("!BBHHHBBH4s4s", 0x45, tos, tlen, ident, frag, ttl, proto, 0, src, dst)
    c = rfc1071(hdr) if csum is None else csum
    return hdr[:10] + struct.pack("!H", c) + hdr[12:] + bytes(payload)


def icmp(typ, code, ident, seq, data, csum=None):
    """RFC 792 echo / echo reply message (type, code, checksum, identifier, sequence)."""
    msg = struct.pack("!BBHHH", typ, code, 0, ident, seq) + bytes(data)
    c = rfc1071(msg) if csum is None else csum
    return msg[:2] + struct.pack("!H", c) + msg[4:]


def arp(op, sha, spa, tha, tpa, htype=1, ptype=0x0800):
    """RFC 826 packet for Ethernet / IPv4."""
    return struct.pack("!HHBBH6s4s6s4s", htype, ptype, 6, 4, op, sha, spa, tha, tpa)


def arp_request(tpa, dst=BCAST, op=1):
    return build_frame(dst, PEER, 0x0806, arp(op, PEER, PEER_IP, bytes(6), tpa))


def ping(dst_ip, data, dst=MAC_A, seq=1, ident=0x4D2, ttl=64, frag=0x4000, ip_id=0x1C46,
         **kw):
    ip_kw = {k: kw.pop(k) for k in ("csum_ip", "proto", "tlen") if k in kw}
    msg = icmp(kw.pop("typ", 8), 0, ident, seq, data, **kw)
    pkt = ipv4(PEER_IP, dst_ip, ip_kw.get("proto", 1), msg, ident=ip_id, ttl=ttl, frag=frag,
               csum=ip_kw.get("csum_ip"), tlen=ip_kw.get("tlen"))
    return build_frame(dst, PEER, 0x0800, pkt)


def arp_reply_model(req, mac, ip):
    """RFC 826: swap sender and target, opcode 2, sender = this MAC and IP; to the old
    sender; Ethernet minimum frame: padded with 0 to 60 bytes."""
    _, _, _, _, op, sha, spa, _, tpa = struct.unpack("!HHBBH6s4s6s4s", req[14:42])
    assert op == 1 and tpa == ip
    return (sha + mac + b"\x08\x06" + arp(2, mac, ip, sha, spa)).ljust(60, b"\x00")


def echo_reply_model(req, mac, ip):
    """RFC 792 / RFC 1122 3.2.2.6: echo reply from the request's destination address to its
    source, same identifier, sequence and data; both checksums computed from scratch."""
    data = req[:-4]
    _, tos, tlen, ip_id, frag, ttl, proto, _, sip, dip = struct.unpack(
        "!BBHHHBBH4s4s", data[14:34])
    assert dip == ip
    msg = data[34:14 + tlen]
    _, _, _, ident, seq = struct.unpack("!BBHHH", msg[:8])
    pkt = ipv4(ip, sip, proto, icmp(0, 0, ident, seq, msg[8:]), ident=ip_id, ttl=ttl,
               frag=frag, tos=tos)
    reply = data[6:12] + mac + b"\x08\x00" + pkt
    return reply + bytes(len(data) - len(reply))  # the request's padding (0 here)


async def net_status(b):
    """[last code, ARP replies, echo replies, errors, ignored], one DATA_R read. The
    code comes last in address order and the firmware stores it before the counter, so a
    read that sees a counter change also sees the new code."""
    r = (await b.xfer([0x13, NET_STATUS] + [0] * 5))[2:7]
    return [r[4]] + r[:4]


async def net_start(b, words, mac, ip, cfg=0x05, load=True):
    """Stop the harts, (load net.pe,) write MAC and IP with DATA_W, set LINE_CFG, soft
    reset, run hart 0. mac=ip=None writes zeros: the firmware takes its defaults."""
    await b.xfer([0x01, 0])
    if load:
        await b.load(words)
    await b.xfer([0x12, 0] + list(mac or bytes(6)) + list(ip or bytes(4)))
    await b.xfer([0x42, cfg])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await Timer(5, unit="us")  # defaults stored, counters cleared


def net_words():
    with open(os.path.join(HERE, "..", "firmware", "net.pe"), encoding="utf8") as f:
        words, _ = assemble(f.read())
    return words


async def net_exchange(b, rec, frame, expect=None, code=None, counted=True):
    """Play one request on the receive line. expect: the reply body (without FCS) the
    TD pins must carry, or None for no reply. code: the status code the firmware must
    report. Returns, in ns from the end of the request's last bit cell, the first edge
    of the reply (response time) and the end of its TP_IDL, when the transmitter is free
    and the firmware arms the receiver again (ready for the next frame)."""
    before = await net_status(b)
    n0 = len(rec.events)
    await wait_armed(b)
    t0 = cocotb.utils.get_sim_time("ps")
    await drive_line(b, manchester(frame))
    t_end = t0 + (8 + len(frame)) * 8 * BIT_PS
    st = before
    for _ in range(200 if counted else 10):
        st = await net_status(b)
        if st[1:] != before[1:]:
            break
        await Timer(1, unit="us")
    if not counted:  # dropped by the address filter: the firmware never sees it
        assert st == before, f"filtered frame reached the firmware: {before} -> {st}"
        assert len(rec.events) == n0
        return None
    assert st[1:] != before[1:], f"firmware did not count the frame: {st}"
    if code is not None:
        assert st[0] == code, f"status {st[0]:#x}, want {code:#x}"
    if expect is None:
        await Timer(5, unit="us")
        assert len(rec.events) == n0, "answered a frame it must ignore"
        return None
    await wait_idle(b, timeout_us=400)
    await Timer(1, unit="us")
    res = decode_frame(rec.segments(t_from=rec.events[n0][0] - 1))
    check_frame(dut=b.dut, res=res, frame=expect + crc32_bitwise(expect).to_bytes(4, "little"))
    assert (await rx_status(b))["own"], "receiver not armed again after the reply"
    return (rec.events[n0][0] - t_end) / 1000, (res["t_idle"] - t_end) / 1000


def check_echo_reply(req, body):
    """The reply's two checksums verify (RFC 1071 sum over them is 0) and the ICMP one is
    the RFC 1624 eqn. 3 update of the request's checksum for type 8 -> 0."""
    tlen = struct.unpack("!H", body[16:18])[0]
    assert rfc1071(body[14:34]) == 0, "IP header checksum"
    assert rfc1071(body[34:14 + tlen]) == 0, "ICMP checksum"
    hc = struct.unpack("!H", req[36:38])[0]
    assert struct.unpack("!H", body[36:38])[0] == rfc1624_eqn3(hc, 0x0800, 0x0000)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_net_arp(dut):
    """ARP request for the chip's IP (broadcast, then unicast to its MAC): RFC 826 reply,
    padded to 60 bytes, chip FCS. Requests for another IP and ARP replies are ignored."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await net_start(b, net_words(), MAC_A, IP_A)
    req = arp_request(IP_A)
    t, e = await net_exchange(b, rec, req, arp_reply_model(req, MAC_A, IP_A), code=0x01)
    dut._log.info(f"ARP: response time {t:.0f} ns, reply ends {e:.0f} ns after the request")
    assert t < 20000
    req = arp_request(IP_A, dst=MAC_A)
    await net_exchange(b, rec, req, arp_reply_model(req, MAC_A, IP_A), code=0x01)
    await net_exchange(b, rec, arp_request(IP_B), code=0x61)
    await net_exchange(b, rec, arp_request(IP_A, op=2), code=0x60)
    assert await net_status(b) == [0x60, 2, 0, 0, 2]


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_net_ping(dut):
    """ICMP echo requests answered in place: Linux default (98-byte frame), Windows default
    (74), the largest that fits the buffer (128 bytes before the FCS), an odd length,
    a short one padded to 60 bytes, and the RFC 1624 corner where the request checksum is
    0xF7FF (the reply must carry 0x0000, not 0xFFFF). One byte more than the buffer is
    ignored."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await net_start(b, net_words(), MAC_A, IP_A)
    cases = [
        ("Linux 98", ping(IP_A, LINUX_DATA, ip_id=0x3E5A, seq=1)),
        ("Windows 74", ping(IP_A, WINDOWS_DATA, ttl=128, frag=0, ip_id=0x6B21, ident=1,
                            seq=0x21)),
        ("largest 128", ping(IP_A, bytes(range(86)), seq=2)),
        ("odd 75", ping(IP_A, bytes(range(0x40, 0x61)), seq=3)),
        ("short 60", ping(IP_A, b"\x01\x02\x03", seq=4)),
        ("RFC 1624 corner", ping(IP_A, b"", ident=0x1234, seq=0xEDCB)),
    ]
    times = {}
    for name, req in cases:
        body = echo_reply_model(req, MAC_A, IP_A)
        t, e = await net_exchange(b, rec, req, body, code=0x02)
        check_echo_reply(req, body)
        times[name] = (t, e)
        dut._log.info(f"echo {name}: {len(req) - 4} bytes, response time {t:.0f} ns, "
                      f"reply ends {e:.0f} ns after the request")
        assert t < 40000
    assert struct.unpack("!H", cases[-1][1][36:38])[0] == 0xF7FF
    assert echo_reply_model(cases[-1][1], MAC_A, IP_A)[36:38] == b"\x00\x00"
    await net_exchange(b, rec, ping(IP_A, bytes(87)), code=0x41)
    assert await net_status(b) == [0x41, 0, 6, 0, 1]
    dut._log.info(f"(response, reply end) in ns: {times}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_net_ignores_and_errors(dut):
    """Frames that are damaged or not for the chip get no reply and a status code: bad FCS,
    runt, bad IP or ICMP checksum, total length beyond the frame, another IP, MAC or
    EtherType, a fragment, TCP, an ICMP type other than echo request, IP to the broadcast
    MAC. A good request afterwards is still answered. (UDP is served since the UDP echo
    was added; test_udp.py checks it.)"""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await net_start(b, net_words(), MAC_A, IP_A)
    good = ping(IP_A, WINDOWS_DATA)
    bad_fcs = bytearray(good)
    bad_fcs[50] ^= 0x04
    hdr_ok = rfc1071(ipv4(PEER_IP, IP_A, 1, icmp(8, 0, 0x4D2, 1, WINDOWS_DATA))[:20])
    icmp_ok = rfc1071(icmp(8, 0, 0x4D2, 1, WINDOWS_DATA))
    runt = bytes(arp_request(IP_A)[:42])
    runt += struct.pack("<I", crc32_bitwise(runt))
    cases = [
        ("bad FCS", bytes(bad_fcs), 0x80),
        ("runt 46", runt, 0x81),
        ("bad IP checksum", ping(IP_A, WINDOWS_DATA, csum_ip=hdr_ok ^ 0x0100), 0x83),
        ("bad ICMP checksum", ping(IP_A, WINDOWS_DATA, csum=icmp_ok ^ 0x0001), 0x84),
        ("total length too big", ping(IP_A, WINDOWS_DATA, tlen=20 + 8 + 32 + 2), 0x82),
        ("other IP", ping(IP_B, WINDOWS_DATA), 0x52),
        ("other MAC", ping(IP_A, WINDOWS_DATA, dst=MAC_B), 0x40),
        ("broadcast MAC", ping(IP_A, WINDOWS_DATA, dst=BCAST), 0x40),
        ("IPv6 EtherType", build_frame(MAC_A, PEER, 0x86DD, bytes(48)), 0x42),
        ("fragment", ping(IP_A, WINDOWS_DATA, frag=0x2000), 0x50),
        ("TCP", ping(IP_A, WINDOWS_DATA, proto=6), 0x51),
        ("ICMP timestamp", ping(IP_A, bytes(12), typ=13), 0x53),
    ]
    for name, frame, code in cases:
        dut._log.info(f"{name}: expect code {code:#x}")
        await net_exchange(b, rec, frame, None, code=code)
    assert await net_status(b) == [0x53, 0, 0, 5, 7]
    await net_exchange(b, rec, good, echo_reply_model(good, MAC_A, IP_A), code=0x02)
    assert await net_status(b) == [0x02, 0, 1, 5, 7]


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_net_settings(dut):
    """One assembly, three settings written with DATA_W: MAC/IP A, then B (requests for A
    are now ignored), then all zero (the firmware stores its .equ defaults). With the
    address filter on (LINE_CFG bit 3, RX_MATCH) frames for another MAC never reach it."""
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    words = net_words()
    await net_start(b, words, MAC_A, IP_A)
    req = arp_request(IP_A)
    await net_exchange(b, rec, req, arp_reply_model(req, MAC_A, IP_A), code=0x01)
    req = ping(IP_A, LINUX_DATA)
    await net_exchange(b, rec, req, echo_reply_model(req, MAC_A, IP_A), code=0x02)

    await net_start(b, words, MAC_B, IP_B, load=False)
    assert await net_status(b) == [0, 0, 0, 0, 0], "counters cleared at start"
    await net_exchange(b, rec, arp_request(IP_A), code=0x61)
    req = arp_request(IP_B)
    await net_exchange(b, rec, req, arp_reply_model(req, MAC_B, IP_B), code=0x01)
    await net_exchange(b, rec, ping(IP_A, LINUX_DATA, dst=MAC_A), code=0x40)
    req = ping(IP_B, LINUX_DATA, dst=MAC_B)
    await net_exchange(b, rec, req, echo_reply_model(req, MAC_B, IP_B), code=0x02)

    await net_start(b, words, None, None, load=False)
    got = (await b.xfer([0x13, 0] + [0] * 10))[2:12]
    assert bytes(got) == DEF_MAC + DEF_IP, f"defaults {bytes(got).hex()}"
    req = arp_request(DEF_IP)
    await net_exchange(b, rec, req, arp_reply_model(req, DEF_MAC, DEF_IP), code=0x01)

    await b.xfer([0x45] + list(MAC_B))
    await net_start(b, words, MAC_B, IP_B, cfg=0x0D, load=False)
    await net_exchange(b, rec, ping(IP_B, WINDOWS_DATA, dst=MAC_A), counted=False)
    req = ping(IP_B, WINDOWS_DATA, dst=MAC_B)
    await net_exchange(b, rec, req, echo_reply_model(req, MAC_B, IP_B), code=0x02)
    assert await net_status(b) == [0x02, 0, 1, 0, 0]
