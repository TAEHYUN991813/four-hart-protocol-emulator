# 이름 공간 안의 시험 명령: 실패한 행의 마지막 두 패킷을 pcap 의 바이트 그대로, 그때와 같은 간격으로 명령이 끝난 뒤에 보내는 스크립트
"""usage (inside ns.sh): late_packet.py <kit> <folder of the row>
On the board the last curl ended at 17:52:53.958; the last two packets to the chip came 0.201 s and 0.609 s after that."""
import os
import socket
import sys
import time
sys.path.insert(0, sys.argv[1])
sys.dont_write_bytecode = True
import judge_web as j
P = [p for _, to, p in j.read_pcap(open(sys.argv[2] + "/line.pcap", "rb").read()) if to][-2:]
s = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_RAW)
if os.fork() == 0:
    os.setsid()
    t = time.monotonic()
    for p, at in zip(P, (0.201, 0.609)):
        time.sleep(max(0, t + at - time.monotonic()))
        s.sendto(p, ("<private address>", 0))
