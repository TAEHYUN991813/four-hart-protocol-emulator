# tcp_echo 외부 판정기(tshark) 음성 대조용 캡처: 실패해도 프레임 덤프(pcap)를 남기는 짧은 세션 (블라인드 3 과제 tcp_echo, 펌웨어 세션 작성)
# SPDX-License-Identifier: Apache-2.0
"""A short session (handshake, echo of 5 and 33 bytes, close) whose frames are written to
tcp_echo_judgecap.pcap also when a check fails, so that the external judge can read the frames of
a planted-bug firmware (heldout/judge_rules_blind3.md, negative control 3). TCP_ECHO_FW selects the
firmware as in test_tcp_echo.py.
    make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo_judgecap
"""
import cocotb
from late_check import no_late_at_end
from test_tcp_echo import client, close, connect, echo, setup


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tcp_echo_judgecap(dut):
    b, link = await setup(dut)
    try:
        c = client(port=47000, iss=0x01020304)
        await connect(link, c)
        await echo(link, c, b"hello")
        await echo(link, c, bytes(range(0x40, 0x61)))
        await close(link, c)
    finally:
        link.save("judgecap")
