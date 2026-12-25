# 공개된 발사기 펌웨어 spi_device_pel_fast.pe 의 고리 안 기다림이 CS 도 보게 고친 판을 만드는 스크립트(비트를 하나 놓쳐도 다음 전송에서 다시 맞음)
# usage: make_pel_fast_cs.py <spi_device_pel_fast.pe> <out.pe>
import sys
s = open(sys.argv[1], encoding="utf8").read(); i = s.index(".org 512"); a, t = s[:i], s[i:]
old = "        par r0, r3\n        waitp SCK, 1\n        waitp SCK, 0\n"      # loop L2: waitp2 writes C, so it has to come before par
assert t.count(old) == 1; t = t.replace(old, "        waitp2 SCK, 1, CS, 1\n        par r0, r3\n        waitp SCK, 0\n")
assert t.count("        waitp SCK, 1\n") == 6; t = t.replace("        waitp SCK, 1\n", "        waitp2 SCK, 1, CS, 1\n")                    # loop L3
a = a.replace("\n", "\n; As spi_device_pel_fast.pe, but every wait for the rise of SCK inside a byte also ends when CS goes high: a loop that has missed\n; an edge runs out at the end of the transfer instead of staying one bit behind in all the transfers that follow. Same number of words.\n", 1)
open(sys.argv[2], "w", encoding="utf8").write(a + t)
