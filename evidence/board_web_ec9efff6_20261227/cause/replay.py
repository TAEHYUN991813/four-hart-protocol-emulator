# 실패한 행(broken_3M)의 마지막 연결 패킷을 pcap 의 바이트 그대로 모사한 칩에 다시 보내, 마지막 FIN 에 칩이 답하는지 보는 스크립트
"""usage: replay.py <kit> <folder of the row> <folder with the development helpers web.py and lib.py> <first packet of the pcap file>"""
import json
import sys
K, F, DEV, A = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sys.path[:0] = [K, DEV]
import judge_web as j
from web_model import Chip
import web
im = json.load(open(F + "/../../images_web.json"))
ch = Chip(bytes.fromhex(im["page"]), bytes.fromhex(im["t404"]))
P = j.read_pcap(open(F + "/line.pcap", "rb").read())
j.match(ch, P[:A])                                          # the visits and the pin before the first packet that is sent here
old = web.settings
web.settings = lambda b, **k: {**old(b, **k), 0xE0: list(b"%06d%d" % (ch.visits, ch.pin)) + [0]}
s = web.start(3000000, "w3.pe", name="replay")
print("before: visits %d pin %d; packets %d to %d of the pcap file" % (ch.visits, ch.pin, A, len(P) - 1))
bad = 0
for i in range(A, len(P)):
    t, to, p = P[i]
    if to:
        s.send(web.enc(p))
        print("%d -> %d bytes %s" % (i, len(p), ch.kind(p)))
        if ch.wants(p):
            g = s.recv(1, 30)
            a = ch.answer(p)
            on_board = next((k for k in range(i + 1, len(P)) if not P[k][1] and P[k][2] == a), None)
            same = bool(g) and g[0] == a
            bad += not same
            print("   simulated chip: %s; on the board: %s" % ("the right answer, %s" % g[0].hex()[:80] if same else "NO OR WRONG ANSWER", "the same bytes, packet %d" % on_board if on_board else "no answer recorded"))
print("counters", web.counters(s), "wrong", bad)
s.close()
