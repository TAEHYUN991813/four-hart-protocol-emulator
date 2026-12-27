# 찾는 프로그램(spi_device_selftune.pe)의 한 줄만 바꿔, 탐색 결과와 상관없이 늘 정해진 offset 으로 답하는 비교용 사본을 만드는 스크립트
"""usage: python3 -B make_fixed.py [<offset in chip clocks, default -4> [<out file>]]        writes spi_device_fixed.pe beside this file
Two lines differ from spi_device_selftune.pe: the title, and the one line that takes the offset for the next reply. Everything else is the same text:
the same commands, the same search and record, the same number of words, so that only the chosen moment of the reply is different."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FROM = os.path.join(HERE, "spi_device_selftune.pe")
SHA = "c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad"      # the program of the registered run of 2026-12-26
off = int(sys.argv[1]) if len(sys.argv) > 1 else -4
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "spi_device_fixed.pe")
raw = open(FROM, "rb").read()
if hashlib.sha256(raw).hexdigest() != SHA:
    sys.exit("spi_device_selftune.pe is not the program of the earlier run")
lines = raw.decode("utf8").split("\n")
old = "pwork:  ld   r2, OFF1"
new = f"pwork:  ldi  r2, 0x{off & 0xFF:02X}            ; FIXED: always {off} clocks from the fall, whatever a search says (spi_device_selftune.pe has: ld r2, OFF1)"
if lines.count(old) != 1:
    sys.exit("the line to change was not found exactly once")
lines[lines.index(old)] = new
lines[0] = f"; 비교용: spi_device_selftune.pe 와 한 줄만 다른 사본. 탐색이 무엇을 찾든 응답을 늘 하강 {-off} 클록 전에 바꿈" if off < 0 else f"; 비교용: spi_device_selftune.pe 와 한 줄만 다른 사본. 탐색이 무엇을 찾든 응답을 늘 하강 {off} 클록 뒤에 바꿈"
lines[1] = "; Made by make_fixed.py from spi_device_selftune.pe."
open(out, "w", encoding="utf8").write("\n".join(lines))
print(f"{os.path.basename(out)}: offset {off}, sha256 {hashlib.sha256(open(out, 'rb').read()).hexdigest()}")
