# 호스트 바이트 간격을 바꾼 시뮬레이션 런들의 UART 프레임, I2C 거래를 예측(간격 없음)과 edge 마다 견주어 같음/다름과 첫 차이를 적는 도구
# usage: python3 sim/compare_gaps.py <prediction json> <name=run json> [<name=run json> ...]
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import judge_search_beside as J

pred = json.load(open(sys.argv[1]))["results"]
P = {k: J.units(v) for k, v in pred.items()}
for arg in sys.argv[2:]:
    name, path = arg.split("=", 1)
    res = json.load(open(path))["results"]
    for run, rec in res.items():
        u = J.units(rec)
        ref = "ctl_nop" if run == "ctl_nop" else ("solo_uart" if run == "solo_uart" else ("solo_i2c" if run == "solo_i2c" else "joint"))
        p = P[ref]
        same_u, same_i = u["uart"] == p["uart"], u["i2c"] == p["i2c"]
        dec = [J.i2c_decode(x) for x in u["i2c"]]
        line = "%s %s (against %s): UART frames %d same %s, I2C transactions %d same %s, decoded %s, late %#x %#x, traffic %s" % (
            name, run, ref, len(u["uart"]), same_u, len(u["i2c"]), same_i,
            [(k, " ".join("%02x%s" % (v, "N" if a else "A") for v, a in b)) for k, b in dec], rec["late0"], rec["late1"], rec["traffic_ok"])
        print(line)
        for n, (x, y) in enumerate(zip(u["i2c"], p["i2c"])):
            if x != y:
                j = next(i for i in range(min(len(x), len(y)) + 1) if i >= min(len(x), len(y)) or x[i] != y[i])
                print("    I2C transaction %d: %d edges against %d, START to STOP %d against %d clocks, first difference at edge %d: run %s prediction %s" % (
                    n, len(x), len(y), x[-1][0], y[-1][0], j, x[j:j + 2], y[j:j + 2]))
