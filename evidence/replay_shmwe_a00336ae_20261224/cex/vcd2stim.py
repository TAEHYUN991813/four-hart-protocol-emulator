#!/usr/bin/env python3
# 시뮬레이션 VCD(fst2vcd 출력)를 miter.map 의 입력 번호로 step 벡터 파일로 바꾸는 도구 (sub2, 12-23 미결정 변이 재생): 한 step = clock 구간 하나, 값은 그 구간이 끝나기 직전의 값
"""usage: fst2vcd tb.fst | vcd2stim.py <miter.map> <n_inputs> <out.stim> [max_steps]
Signals: tb.clk, rst_n, ena, ui_in, uio_in and the five SRAM A_DOUT (tb.user_project.<path>.A_DOUT
named <path>.A_DOUT in the map). x or z is written 0 and counted. Inputs not in the map are 0."""
import sys
mp, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
maxs = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
idx = {}
for line in open(mp):
    f = line.split()
    if f and f[0] == "input":
        idx[(f[3], int(f[2]))] = int(f[1])
want = {"tb.clk": "clk", "tb.rst_n": "rst_n", "tb.ena": "ena", "tb.ui_in": "ui_in", "tb.uio_in": "uio_in"}
for p in ("u_prog.u_sram", "u_prog1.u_sram", "u_capmem.u_sram", "u_shm.u_sram.u_sram", "u_shm1.u_sram.u_sram"):
    want["tb.user_project." + p + ".A_DOUT"] = p + ".A_DOUT"
code, width, scope = {}, {}, []
state, nx = {}, 0
fo = open(out, "w"); steps = 0; xs = 0; clk_code = None
def emit(st):
    global steps, xs
    v = ["0"] * n
    for c, name in code.items():
        val = st.get(c, "0" * width[c]).rjust(width[c], "0")
        for b in range(width[c]):
            ch = val[width[c] - 1 - b]
            if ch not in "01": xs += 1; ch = "0"
            k = (name, b)
            if k in idx: v[idx[k]] = ch
    fo.write("".join(v) + "\n"); steps += 1
pend = {}
for line in sys.stdin:
    t = line.split()
    if not t: continue
    if t[0] == "$scope": scope.append(t[2]); continue
    if t[0] == "$upscope": scope.pop(); continue
    if t[0] == "$var":
        full = ".".join(scope + [t[4]])
        if full in want: code[t[3]] = want[full]; width[t[3]] = int(t[2]); clk_code = t[3] if full == "tb.clk" else clk_code
        continue
    if t[0][0] == "#":
        if clk_code in pend and pend[clk_code] != state.get(clk_code):
            if clk_code in state: emit(state)
        state.update(pend); pend = {}
        if steps >= maxs: break
        continue
    if t[0][0] in "bB": c = t[1]; val = t[0][1:]
    elif t[0][0] in "01xzXZ": c = t[0][1:]; val = t[0][0]
    else: continue
    if c in code: pend[c] = val.lower()
fo.close()
print(f"{steps} steps written, {xs} x/z bits written as 0, signals {sorted(set(code.values()))}")
