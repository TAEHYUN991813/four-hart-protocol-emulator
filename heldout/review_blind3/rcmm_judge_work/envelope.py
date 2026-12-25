# 변조된 IR LED 선(P0) VCD 를 수신기(TSOP) 출력처럼 반송파를 걷어낸 포락선 VCD 로 바꾸는 진단 도구
"""usage: envelope.py in.vcd out.vcd   -- bursts: gap of more than 1.5 carrier periods (41.7 us) ends one;
mark = first rise .. last fall of a burst (+ the last pulse's off time is not added). Output active-high."""
import sys
src, dst = sys.argv[1:]
t, ev = 0, []
for ln in open(src):
    ln = ln.strip()
    if ln.startswith('#'): t = int(ln[1:])
    elif ln in ('02', '12'): ev.append((t, int(ln[0])))
rises = [t for t, v in ev if v == 1]; falls = [t for t, v in ev if v == 0]
GAP = int(41.7e6)  # ps
bursts, cur = [], None
for t, v in ev:
    if v == 1:
        if cur and t - cur[1] > GAP: bursts.append(cur); cur = None
        cur = [t, t] if cur is None else cur
    elif cur: cur[1] = t
if cur: bursts.append(cur)
with open(dst, 'w') as f:
    f.write('$timescale 1ps $end\n$scope module tb $end\n$var wire 1 2 p0 $end\n$upscope $end\n$enddefinitions $end\n#0\n02\n')
    for a, b in bursts: f.write(f'#{a}\n12\n#{b}\n02\n')
    f.write(f'#{ev[-1][0] + int(20e9)}\n02\n')
print(len(bursts), 'bursts;', ' '.join(f'{(b - a) / 1e6:.1f}' for a, b in bursts[:12]))
