# 스펙 fp 의 예제 재생을 replay.py 로 판정하고 실행기가 읽는 한 줄을 적는 스크립트
import re, subprocess, sys
from pathlib import Path
n = len(__import__("json").loads(Path(sys.argv[1]).read_text())["want"])
r = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parents[1] / "sim/selftest/replay.py"), "judge", str(Path(sys.argv[1]).parent)], stdout=subprocess.PIPE, universal_newlines=True)
print("INV fp good %s exchanges=%d right=%d outside=%d" % ("FAIL" if r.returncode else "PASS", n, 0 if r.returncode else n, r.returncode))
print(r.stdout)
sys.exit(r.returncode)
