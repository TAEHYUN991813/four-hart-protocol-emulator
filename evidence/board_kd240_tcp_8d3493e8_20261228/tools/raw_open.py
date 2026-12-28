# /usr/local/bin/python3-raw(cap_net_raw) 로 랜 카드의 AF_PACKET 소켓 하나만 열고(무차별 수신), 권한 없는 unshare -Urn 으로 넘어가 그 안의 스크립트에 소켓 번호를 넘기는 문지기
"""usage: sg wireshark -c "/usr/local/bin/python3-raw raw_open.py <iface> <script> [args...]"
Opens one AF_PACKET socket bound to <iface> with PACKET_MR_PROMISC (the frames of the chip go to the address of the
tap inside the namespace, not to the card's), then replaces itself by `unshare -Urn bash <script> args...`
with RAW_FD set. exec drops the capabilities; only this socket stays open. Nothing else of the system changes:
no address, no route, no link state of the card."""
import os
import socket
import struct
import sys

iface, script = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0003))
s.bind((iface, 0))
idx = socket.if_nametoindex(iface)
s.setsockopt(263, 1, struct.pack("iHH8s", idx, 1, 0, bytes(8)))   # SOL_PACKET, PACKET_ADD_MEMBERSHIP, PACKET_MR_PROMISC
fd = s.detach(); os.set_inheritable(fd, True)
os.environ["RAW_FD"] = str(fd); os.environ["RAW_IFACE"] = iface
os.execvp("unshare", ["unshare", "-Urn", "bash", script] + sys.argv[3:])
