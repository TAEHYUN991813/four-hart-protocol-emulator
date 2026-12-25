# TCP echo 서버 펌웨어(tcp_echo.pe)를 RFC 9293/862/6298 원문에서 쓴 클라이언트 모형으로 10BASE-T 선로에서 판정하는 cocotb 시험(블라인드 3 과제 tcp_echo)
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/tcp_echo.pe, the third blind round's pick `tcp_echo`. Run with the
10BASE-T line on the Protocol Block, like test_net and test_udp:
    make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo
(test/eth_pb_mode.py runs firmware/eth_pb.pe on hart 1 after every soft reset; the firmware
under test runs on hart 0). TCP_ECHO_FW selects another firmware file (planted-bug
controls).

The client side is test/tcp_echo_model.py, written from RFC 9293, 862, 791, 1071 and
6298 (docs/sources.tsv), not from the firmware. Frames reach the chip on the 10BASE-T
receive line and leave it on TD+/TD- (the line helpers of test_eth.py and test_eth_rx.py
check preamble, SFD, the 50 ns cell grid, TP_IDL and the FCS of every frame the chip
sends). Each test writes the frames of both directions to tcp_echo_<test>.pcap in the run
directory for the external judge (tshark, heldout/judge_rules_blind3.md).

What the firmware is given (the host procedure of `start`):
- the firmware loaded into core 0 and run on hart 0, LINE_CFG 0x05 (10BASE-T on, the
  chip appends and checks the FCS);
- data memory with DATA_W before the run: bytes 0 to 5 the chip's MAC address, 6 to 9
  its IPv4 address, 10 and 11 the echo port (big endian; 0 means 7, RFC 862), 12 and 13
  the retransmission time-out in milliseconds (big endian; 0 means 1000, the initial RTO
  and lower bound of RFC 6298 2.1 and 2.4). The chip learns the client's MAC from the
  frames it receives; there is no ARP in this pick.

What the tests require (clauses in the model's text and in each test):
- one connection at a time on the echo port; data received is sent back in order; the
  server closes after the client's FIN (RFC 862); then it listens again;
- the RST forms of RFC 9293 3.10.7.1 and 3.10.7.2, the acknowledgment of an unacceptable
  segment (3.10.7.4 first check), segments with a bad checksum dropped silently;
- retransmission after the RTO set in bytes 12 and 13 and doubling on each repeat
  (RFC 6298 5.4 to 5.6), for the SYN,ACK and for echoed data;
- an answer (a reply segment, or the next segment of the echo) within REPLY_US of the end
  of the client's frame. RFC 9293 3.8.6.3 allows a delayed ACK of up to 0.5 s; these
  tests wait REPLY_US and treat a later answer as none, to keep the simulation inside the
  shard budget (docs/flexibility.md 4).
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from tcp_echo_model import (ACK, FIN, PSH, RST, SYN, Client, ModelError, ethernet, expect_rst,  # noqa: E402
                            ipv4, parse, seq_add, tcp, write_pcap)
from test import Bench  # noqa: E402
from test_eth import HALF_PS, LineRecorder, crc32_bitwise, decode_frame  # noqa: E402
from test_eth_rx import drive_line, manchester, rx_status  # noqa: E402

FW = os.environ.get("TCP_ECHO_FW", os.path.join(HERE, "..", "firmware", "tcp_echo.pe"))
CHIP_MAC, CHIP_IP = bytes.fromhex("02aabbccddee"), bytes([192, 168, 10, 2])
PEER_MAC, PEER_IP = bytes.fromhex("0a0b0c0d0e0f"), bytes([192, 168, 10, 1])
REPLY_US = 2000          # longest wait for an answer
QUIET_US = 150           # no new frame for this long ends a burst of answers
SILENT_US = 1000         # no answer for this long: the segment was dropped


def words():
    with open(FW, encoding="utf8") as f:
        return assemble(f.read())[0]


async def start(b, w, port=0, rto_ms=0, mac=CHIP_MAC, ip=CHIP_IP):
    """Stop, load, settings with DATA_W (module text), LINE_CFG 0x05, soft reset, run hart 0."""
    await b.xfer([0x01, 0])
    await b.load(w)
    await b.xfer([0x12, 0] + list(mac) + list(ip) + [port >> 8, port & 0xFF, rto_ms >> 8, rto_ms & 0xFF])
    await b.xfer([0x42, 0x05])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await Timer(20, unit="us")


class Link:
    """The client's end of the cable: sends model frames on the receive line when the
    chip's receiver is armed, decodes every frame the chip sends on TD+/TD-, keeps both
    for the pcap file."""

    def __init__(self, dut, b, rec):
        self.dut, self.b, self.rec = dut, b, rec
        self.cursor = 0          # ps: frames that start before this were taken
        self.pcap = []           # (ns, frame without FCS)
        self.t_sent = 0.0        # ps: end of the last frame sent

    async def send(self, frame):
        for _ in range(REPLY_US // 10):
            if (await rx_status(self.b))["own"]:
                break
            await Timer(10, unit="us")
        else:
            raise AssertionError(f"the chip's receiver was not armed for {REPLY_US} us")
        full = bytes(frame) + crc32_bitwise(frame).to_bytes(4, "little")
        t0 = get_sim_time("ps")
        self.pcap.append((t0 / 1000, bytes(frame)))
        await drive_line(self.b, manchester(full))
        self.t_sent = t0 + (8 + len(full)) * 16 * HALF_PS
        await Timer(1, unit="us")

    def _new_frames(self):
        """Frames on TD+/TD- that started after the cursor and have ended (line back at 0
        for 2 us). A positive pulse shorter than 2 us is a link pulse, not a frame."""
        now = get_sim_time("ps")
        segs = self.rec.segments(t_from=self.cursor)
        out, i = [], 0
        while i < len(segs):
            if segs[i][1] == 0:
                i += 1
                continue
            j = i
            while j < len(segs) and segs[j][1] != 0:
                j += 1
            if j == len(segs) or now - segs[j][0] < 2_000_000:
                break
            if segs[j][0] - segs[i][0] >= 2_000_000:
                res = decode_frame(segs[i:j + 1])
                out.append((segs[i][0], self._body(res)))
            self.cursor = segs[j][0] + 1
            i = j
        return out

    def _body(self, res):
        data = res["bytes"]
        assert len(res["bits"]) % 8 == 0, f"{len(res['bits'])} bits is not whole bytes"
        assert data[:7] == [0x55] * 7 and data[7] == 0xD5, f"preamble/SFD {bytes(data[:8]).hex()}"
        assert min(res["dev"]) == 0 and max(res["dev"]) == 0, "edge off the 50 ns grid"
        assert res["soi_hold"] == 300000 and res["soi_high"] >= 250000, "TP_IDL"
        body = bytes(data[8:])
        assert len(body) >= 64, f"{len(body)}-byte frame with FCS, the minimum is 64"
        assert crc32_bitwise(body[:-4]) == int.from_bytes(body[-4:], "little"), "FCS"
        self.pcap.append((res["t0"] / 1000, body[:-4]))
        return body[:-4]

    async def collect(self, done=None, wait_us=REPLY_US, quiet_us=QUIET_US):
        """Frames the chip sends from now on: until done(frames) is true and the line has
        been quiet for quiet_us, or wait_us with no frame at all, or quiet_us after the
        last frame when done is None. Returns [(ps, frame)]."""
        got, t_start = [], get_sim_time("us")
        t_last = None
        while True:
            await Timer(10, unit="us")
            new = self._new_frames()
            now = get_sim_time("us")
            if new:
                got += new
                t_last = now
            if t_last is None:
                if now - t_start >= wait_us:
                    return got
                continue
            if now - t_last >= quiet_us and (done is None or done(got)):
                return got
            if now - t_last >= wait_us:
                return got

    async def silent(self, us=SILENT_US):
        got = await self.collect(wait_us=us)
        assert got == [], f"answered a segment it must drop: {[parse_any(f) for _, f in got]}"

    def save(self, name):
        write_pcap(f"tcp_echo_{name}.pcap", sorted(self.pcap))


def parse_any(frame):
    try:
        return parse(frame, PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP)
    except ModelError as e:
        return f"bad frame ({e})"


async def setup(dut, **kw):
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    await start(b, words(), **kw)
    return b, Link(dut, b, rec)


def client(port=40000, iss=0xFFFFFFF0, chip_port=7, **kw):
    return Client(PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, port, chip_port, iss, **kw)


async def connect(link, c):
    """Three-way handshake [RFC 9293 3.5, Figure 6]: SYN, SYN,ACK checked by the model, ACK."""
    await link.send(c.syn())
    got = await link.collect(lambda g: len(g) >= 1)
    assert got, "no SYN,ACK"
    s = c.receive(got[0][1])
    assert len(got) == 1, f"more than the SYN,ACK: {[parse_any(f) for _, f in got]}"
    await link.send(c.ack())
    return s


async def echo(link, c, data, push=True):
    """Send data; take the chip's segments, acknowledging each burst, until the whole
    data has come back; return the segments."""
    n0 = len(c.echo)
    await link.send(c.send(data, push))
    segs = []
    for _ in range(1 + len(data)):
        got = await link.collect()
        for _, f in got:
            segs.append(c.receive(f))
        if len(c.echo) - n0 >= len(data) and c.snd_una == c.snd_nxt:
            if any(s.data for s in segs):
                await link.send(c.ack())
            break
        assert got, f"echo stopped after {len(c.echo) - n0} of {len(data)} bytes: {segs}"
        await link.send(c.ack())
    assert bytes(c.echo[n0:]) == bytes(data), f"echo {bytes(c.echo[n0:])!r} != {bytes(data)!r}"
    await link.silent(QUIET_US)
    return segs


async def close(link, c):
    """The client terminates [3.6, Figure 12 case 1]: FIN; the chip acknowledges it and,
    the echo user having nothing left (RFC 862), sends its FIN; the client acknowledges."""
    await link.send(c.fin())
    for _ in range(3):
        got = await link.collect()
        for _, f in got:
            c.receive(f)
        if c.peer_fin:
            break
        assert got, f"no answer to the FIN in {c.state}"
    assert c.peer_fin and c.state == "TIME-WAIT", c.state
    await link.send(c.ack())
    await link.silent(QUIET_US)


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_tcp_echo_model(dut):
    """The model alone against its sources (RFC 1071 example, modulo-2^32 comparisons, the
    RST forms, one negative control per rule); no firmware involved."""
    from tcp_echo_model import selftest
    dut._log.info(selftest())


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_session(dut):
    """Handshake from ISS 0xFFFFFFF0 (the client's sequence wraps past 2^32 during the
    data, 3.4), echo of 5, 1, 33 (odd) and the largest segment the chip accepts
    (min of its MSS, 536 without the option, and its window), close; then a second
    connection from another port with another ISS works the same way, and its ISS on the
    chip's side differs from the first (3.4.1)."""
    b, link = await setup(dut)
    isss = []
    for port, iss in ((40000, 0xFFFFFFF0), (40123, 0x12345678)):
        c = client(port=port, iss=iss)
        s = await connect(link, c)
        isss.append(s.seq)
        big = min(c.peer_mss, c.snd_wnd)
        assert big >= 1, f"the chip offers MSS {c.peer_mss} and window {c.snd_wnd}"
        for data in (b"hello", b"!", bytes(range(0x40, 0x61)), bytes((i * 7 + 3) & 0xFF for i in range(big))):
            if len(data) <= big:
                await echo(link, c, data)
        await close(link, c)
        dut._log.info(f"tcp_echo: connection from {port}: chip ISS {s.seq:#010x}, MSS {s.mss}, window "
                      f"{s.window}; {len(c.sent)} bytes echoed, largest segment {big}")
    assert isss[0] != isss[1], f"the same ISS {isss[0]:#x} for two connections (RFC 9293 3.4.1)"
    link.save("session")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_window(dut):
    """A client that advertises an 8-byte window [3.8.6]: the chip never has more than 8
    unacknowledged bytes out (the model checks each segment against the right edge of the
    window last advertised); the client opens the window with each ACK; the whole echo
    arrives in order."""
    b, link = await setup(dut)
    c = client(window=8)
    await connect(link, c)
    data = bytes(range(0x61, 0x61 + min(20, c.peer_mss, c.snd_wnd)))
    segs = await echo(link, c, data)
    sizes = [len(s.data) for s in segs if s.data]
    assert max(sizes) <= 8, sizes
    await close(link, c)
    dut._log.info(f"tcp_echo window 8: {len(data)} bytes came back as segments of {sizes}")
    link.save("window")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_retransmit(dut):
    """RTO 2 ms (bytes 12 and 13). (a) The client does not answer the SYN,ACK: the chip
    sends it again no sooner than 2 ms and no later than 4 ms after the first, then again
    no sooner than 4 ms after that (RFC 6298 5.5 doubles the RTO). (b) The client takes
    the echo of 6 bytes but does not acknowledge it: the same data again after >= 2 ms,
    then after >= 4 ms. (c) The client sends its 6 bytes again as if its ACK had been
    lost: the chip acknowledges with ACK = RCV.NXT and sends no data twice [3.10.7.4]."""
    rto = 2
    b, link = await setup(dut, rto_ms=rto)
    c = client()
    await link.send(c.syn())
    got = await link.collect(lambda g: len(g) >= 3, wait_us=5 * rto * 1000, quiet_us=500)
    assert len(got) >= 3, f"{len(got)} SYN,ACK frames in {6 * rto} ms"
    segs = [parse(f, PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 40000) for _, f in got[:3]]
    assert all(s.flags & (SYN | ACK) == SYN | ACK and s.seq == segs[0].seq for s in segs), segs
    t = [p / 1e9 for p, _ in got[:3]]               # ps to ms
    g1, g2 = t[1] - t[0], t[2] - t[1]
    assert rto <= g1 <= 2 * rto and 2 * rto <= g2 <= 4 * rto, (g1, g2)
    c.receive(got[0][1])
    await link.send(c.ack())
    await link.silent(QUIET_US)
    # (b) echo not acknowledged
    await link.send(c.send(b"resend"))
    got = await link.collect(lambda g: sum(1 for _, f in g if getattr(parse_any(f), "data", b"")) >= 3,
                             wait_us=5 * rto * 1000, quiet_us=500)
    data_frames = [(p, f) for p, f in got if c.receive(f).data]
    assert len(data_frames) >= 3, f"{len(data_frames)} data segments: {[parse_any(f) for _, f in got]}"
    td = [p / 1e9 for p, _ in data_frames[:3]]      # ps to ms
    h1, h2 = td[1] - td[0], td[2] - td[1]
    assert rto <= h1 <= 2 * rto and 2 * rto <= h2 <= 4 * rto, (h1, h2)
    assert bytes(c.echo) == b"resend" and c.dup_data >= 12, (bytes(c.echo), c.dup_data)
    await link.send(c.ack())
    await link.silent(4 * rto * 1000)
    # (c) the client's data again
    n_echo, rcv = len(c.echo), c.rcv_nxt
    await link.send(c.resend(0, 6))
    got = await link.collect()
    assert len(got) == 1, [parse_any(f) for _, f in got]
    s = c.receive(got[0][1])
    assert not s.data and s.ack == c.snd_nxt and s.seq == rcv and len(c.echo) == n_echo, s
    await close(link, c)
    dut._log.info(f"tcp_echo RTO {rto} ms: SYN,ACK again after {g1:.3f} and {g2:.3f} ms, data again "
                  f"after {h1:.3f} and {h2:.3f} ms; a repeated segment got only an ACK")
    link.save("retransmit")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_resets(dut):
    """RFC 9293 3.10.7: a SYN to a port with no listener gets <SEQ=0><ACK=SEG.SEQ+1>
    <CTL=RST,ACK>; an ACK-bearing segment on the listening port without a connection gets
    <SEQ=SEG.ACK><CTL=RST>; a RST there gets nothing. While a connection is open, a SYN
    from another client port finds no connection and is reset (one connection at a time).
    A RST from the client at RCV.NXT closes the connection silently [3.10.7.4 second
    check]; its next data segment then gets <SEQ=SEG.ACK><CTL=RST>; a new connection
    works."""
    b, link = await setup(dut)
    o = client(port=41000, iss=1000, chip_port=8)
    f = o.syn()
    await link.send(f)
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    expect_rst(got[0][1], (1000, 0, SYN, 0), PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 8, 41000)
    stray = client(port=41001, iss=5000)
    stray.state, stray.rcv_nxt, stray.snd_nxt = "ESTABLISHED", 0x7777, 5001
    await link.send(stray.frame(5001, 0x7777, ACK | PSH, b"stray"))
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    expect_rst(got[0][1], (5001, 0x7777, ACK, 5), PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 41001)
    await link.send(stray.frame(5001, 0, RST))
    await link.silent()
    c = client(port=42000, iss=0x40000000)
    await connect(link, c)
    await echo(link, c, b"first")
    other = client(port=42001, iss=0x50000000)
    await link.send(other.syn())
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    expect_rst(got[0][1], (0x50000000, 0, SYN, 0), PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 42001)
    await echo(link, c, b"still open")
    await link.send(c.rst())
    await link.silent()
    old = c.snd_nxt
    await link.send(c.frame(old, c.rcv_nxt, ACK | PSH, b"after reset"))
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    expect_rst(got[0][1], (old, c.rcv_nxt, ACK, 11), PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 42000)
    n = client(port=42002, iss=0x60000000)
    await connect(link, n)
    await echo(link, n, b"new connection")
    await close(link, n)
    link.save("resets")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_errors(dut):
    """On an open connection: a segment with a wrong TCP checksum and one with a wrong IP
    header checksum are dropped without an answer [RFC 9293 3.1, RFC 791 3.1]; a segment
    to another IP address is not answered; a data segment far outside the window gets
    <SEQ=SND.NXT><ACK=RCV.NXT><CTL=ACK> and no echo [3.10.7.4 first check]; a SYN gets a
    challenge ACK of the same form or a RST [3.10.7.4 fourth check]; after each, the next
    good segment is echoed."""
    b, link = await setup(dut)
    c = client(port=43000, iss=0x0A0B0C0D)
    await connect(link, c)
    await echo(link, c, b"one")
    await link.send(c.frame(c.snd_nxt, c.rcv_nxt, ACK | PSH, b"bad tcp sum", csum_xor=0x0100))
    await link.silent()
    good = c.frame(c.snd_nxt, c.rcv_nxt, ACK | PSH, b"bad ip sum")
    bad_ip = bytearray(good)
    bad_ip[24] ^= 0x01                         # IP header checksum, high byte
    await link.send(bytes(bad_ip))
    await link.silent()
    other_ip = bytes([192, 168, 10, 3])
    seg = tcp(PEER_IP, other_ip, 43000, 7, c.snd_nxt, c.rcv_nxt, ACK | PSH, 4096, b"other address")
    elsewhere = ethernet(CHIP_MAC, PEER_MAC, ipv4(PEER_IP, other_ip, seg, ident=0x4444))
    await link.send(bytes(elsewhere))
    await link.silent()
    await echo(link, c, b"two")
    rcv, snd = c.rcv_nxt, c.snd_nxt
    await link.send(c.frame(seq_add(snd, 0x10000), rcv, ACK | PSH, b"far away"))
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    s = parse(got[0][1], PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 43000)
    assert s.flags & (ACK | RST | SYN | FIN) == ACK and not s.data and s.ack == snd and s.seq == rcv, s
    await echo(link, c, b"three")
    await link.send(c.frame(seq_add(c.snd_nxt, 5), 0, SYN))
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    s = parse(got[0][1], PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 43000)
    if s.flags & RST:
        assert not s.data, s
        n = client(port=43001, iss=0x0B0C0D0E)
        await connect(link, n)
        c, how = n, "RST, then a new connection"
    else:
        assert s.flags & (ACK | SYN | FIN) == ACK and s.ack == c.snd_nxt and s.seq == c.rcv_nxt, s
        how = "challenge ACK"
    await echo(link, c, b"four")
    await close(link, c)
    dut._log.info(f"tcp_echo errors: bad TCP and IP checksums and another address dropped; far "
                  f"segment acknowledged; SYN on the connection: {how}")
    link.save("errors")
