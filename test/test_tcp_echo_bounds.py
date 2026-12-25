# tcp_echo 펌웨어 경계 시험: 설정한 포트·다른 포트, 데이터와 FIN 이 한 세그먼트, 창 가득(64) 두 번 연속 (블라인드 3 과제 tcp_echo, 펌웨어 세션 작성)
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/tcp_echo.pe written by the firmware session (the test model
test_tcp_echo.py and tcp_echo_model.py are used as they are, not changed). Run like the module tests:
    make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo_bounds
"""
import cocotb
from late_check import no_late_at_end
from tcp_echo_model import ACK, FIN, PSH, SYN, expect_rst
from test_tcp_echo import (CHIP_IP, CHIP_MAC, PEER_IP, PEER_MAC, client, close, connect, echo,
                           parse_any, setup)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_port_setting(dut):
    """Bytes 10 and 11 = 9000: a SYN to 7 gets <SEQ=0><ACK=SEG.SEQ+1><CTL=RST,ACK> [RFC 9293
    3.10.7.1]; a connection to 9000 echoes and closes."""
    b, link = await setup(dut, port=9000)
    o = client(port=44000, iss=77, chip_port=7)
    await link.send(o.syn())
    got = await link.collect()
    assert len(got) == 1, [parse_any(x) for _, x in got]
    expect_rst(got[0][1], (77, 0, SYN, 0), PEER_MAC, CHIP_MAC, PEER_IP, CHIP_IP, 7, 44000)
    c = client(port=44001, iss=0x80000000, chip_port=9000)
    await connect(link, c)
    await echo(link, c, b"port 9000")
    await close(link, c)
    link.save("bounds_port")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_data_with_fin(dut):
    """Data and FIN in one segment [RFC 9293 3.10.7.4, eighth check; RFC 862]: the chip echoes
    the data, acknowledges data and FIN, and sends its FIN only after that (model rule: no FIN
    before the client's FIN is acknowledged); then the client's ACK closes."""
    b, link = await setup(dut)
    c = client(port=45000, iss=0xFFFFFFFE)
    await connect(link, c)
    await echo(link, c, b"first")
    data = b"last words"
    f = c.frame(c.snd_nxt, c.rcv_nxt, FIN | ACK | PSH, data)
    c.sent += data
    c.snd_nxt = (c.snd_nxt + len(data) + 1) % (1 << 32)
    c.state = "FIN-WAIT-1"
    await link.send(f)
    for _ in range(4):
        got = await link.collect()
        for _, fr in got:
            c.receive(fr)
        if c.peer_fin:
            break
        assert got, f"no answer, state {c.state}, echo {bytes(c.echo)!r}"
        await link.send(c.ack())
    assert bytes(c.echo) == b"first" + data, bytes(c.echo)
    assert c.peer_fin and c.state == "TIME-WAIT", c.state
    await link.send(c.ack())
    await link.silent(150)
    link.save("bounds_fin")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_full_window_twice(dut):
    """Two segments of 64 bytes (the whole window each) back to back, the second sent before the
    echo of the first is acknowledged: both come back in order, no segment over 64 bytes."""
    b, link = await setup(dut)
    c = client(port=46000, iss=0x7FFFFFC0)
    await connect(link, c)
    a = bytes((i * 3) & 0xFF for i in range(64))
    await link.send(c.send(a))
    got = await link.collect()
    for _, fr in got:
        c.receive(fr)
    second = bytes((i * 5 + 1) & 0xFF for i in range(64))
    await link.send(c.send(second))      # the model checks it fits the chip's window
    for _ in range(6):
        got = await link.collect()
        for _, fr in got:
            c.receive(fr)
        if len(c.echo) >= 128 and c.snd_una == c.snd_nxt:
            break
        await link.send(c.ack())
    assert bytes(c.echo) == a + second, bytes(c.echo)
    await link.send(c.ack())
    await link.silent(150)
    await close(link, c)
    link.save("bounds_window64")
