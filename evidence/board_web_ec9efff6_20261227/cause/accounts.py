# 실패한 행의 셈을 pcap 과 칩의 카운터로 맞춰 보고, 모사한 칩이 준 마지막 답 하나만 더하면 어긋남이 남는지 보는 스크립트
"""usage: accounts.py <registered kit> <run folder>"""
import json
import sys
K, F = sys.argv[1], sys.argv[2]
sys.path.insert(0, K)
sys.dont_write_bytecode = True
import judge_web as j
from web_model import Chip
im = json.load(open(F + "/images_web.json"))
new = lambda: Chip(bytes.fromhex(im["page"]), bytes.fromhex(im["t404"]))
P = j.read_pcap(open(F + "/run_main/broken_3M/line.pcap", "rb").read())
c, end = new(), j.chip_end(open(F + "/run_main/broken_3M/board.txt").read())
to = [p for _, w, p in P if w]
print("turned bits: %d packets that the chip counts as wrong, %d bare ACKs" % (sum(c.kind(p) == "bad" for p in to), sum(c.kind(p) == "ack" and j.tcp_broken(p) for p in to)))
print("right packets on the line %d, chip: right %d, no room %d, wrong %d" % (sum(c.kind(p) == "good" for p in to), end["good"], end["drop"], end["bad"]))
pr, n, done, lost = j.match(new(), P)
print("as recorded: %d wrong answers, %d packets without an answer" % (len(pr), len(lost)), [P.index((t, True, p)) for t, p in lost], "of", len(P))
last = bytes.fromhex("45000028000040004006ab7cc0a80702c0a807010050ade6a89def3ca89dedbc5010200024150000")
pr, n, done, lost = j.match(new(), P + [(P[-1][0] + 0.001, False, last)])
print("with the answer of the simulated chip added: %d wrong answers, %d packets without an answer" % (len(pr), len(lost)))
