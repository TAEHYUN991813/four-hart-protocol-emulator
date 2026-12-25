# 대체 규칙(BR7 한 속도)용: K3b 의 make_prediction.py 함수(entry, rounds, window)를 바꾸지 않고 불러 BR7 만 담은 예측 파일을 만드는 도구
"""usage: make_prediction_one.py <run_sweep dir> <out.json>   (run from the K3b folder or with it on sys.path)
Same rule and refusals as make_prediction.py, for BR7 alone (registration 2a fallback)."""
import glob, json, os, re, sys
sys.path.insert(0, "<work>/GATE/v3v4_20261222/board_k3b_v4_20261224")
from make_prediction import entry  # noqa: E402
from sweep_judge_k3b import rounds, window  # noqa: E402
d, out = sys.argv[1], sys.argv[2]
res = {}
for f in glob.glob(os.path.join(d, "br7_off_*.txt")):
    res[int(re.search(r"_off_(-?\d+)\.txt$", f).group(1))] = rounds(open(f, errors="replace").read(), 7)
if not res or None in res.values():
    raise SystemExit("PREDICTION_REFUSED BR7 not measured or not readable")
lo, hi, note = window(res)
if lo is None or note:
    raise SystemExit("PREDICTION_REFUSED BR7 %s" % note)
r = {"7": entry(562500, lo, hi)}
open(out, "w").write(json.dumps(r, indent=1) + "\n")
print("PREDICTION BR7 lo %+d hi %+d offset %+d (one rate, fallback)" % (lo, hi, r["7"]["offset"]))
