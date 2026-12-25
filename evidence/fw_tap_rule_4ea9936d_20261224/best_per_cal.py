# model_m1.py 의 M1 로 cal 12~45 마다 가장 좋은 정수 tap 쌍의 최악 오차를 적는 보조 도구 (sub3, 2026-12-23)
import contextlib, io, sys
src = open(sys.argv[1]).read().split("worst_best =")[0]
with contextlib.redirect_stdout(io.StringIO()):
    exec(src)
for c, v in sorted(best.items()):
    print(c, f"{v[0]:.3f}", v[1], v[2])
