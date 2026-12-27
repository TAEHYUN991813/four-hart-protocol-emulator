# 스펙 fp 의 예제를 목록 파일 셋으로 쓰는 스크립트
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim/selftest"))
import replay
replay.make("fp", Path(sys.argv[4]), {"f2": 130, "fs": 340, "fp": 150}["fp"])
