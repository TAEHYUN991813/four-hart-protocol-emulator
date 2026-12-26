# 시뮬레이션 예측 파일에서 런마다 UART 프레임, I2C 거래의 edge clock 과 디코드, late 플래그, 런끼리의 같음/다름을 사람이 읽는 요약으로 적는 도구
# usage: python3 sim/summarize.py <prediction_beside_board.json> > prediction_summary.txt
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import judge_search_beside as J

pred = json.load(open(sys.argv[1]))["results"]
U = {k: J.units(v) for k, v in pred.items()}
print("prediction %s" % os.path.basename(sys.argv[1]))
for k, r in pred.items():
    u = U[k]
    print("\n== %s: %d entries (capture stopped by the host 6,000 clocks after the round), late core0 %#x core1 %#x, traffic ok %s, i2c ok %d bad %s" % (
        k, r["cap_count"], r["late0"], r["late1"], r["traffic_ok"], r["i2c_ok"], r["i2c_bad"]))
    st = [s for s, x in J.uart_units([tuple(e) for e in r["entries"]])]
    for n, (s, f) in enumerate(zip(st, u["uart"])):
        b, stop = J.uart_byte(f)
        print("  UART frame %d at clock %d: byte %02x stop %d, edges (clock from start bit, level) %s" % (n, s, b, stop, f))
    it = [s for s, x in J.i2c_units([tuple(e) for e in r["entries"]])]
    for n, (s, f) in enumerate(zip(it, u["i2c"])):
        kind, by = J.i2c_decode(f)
        print("  I2C transaction %d at clock %d: %s %s, %d edges, START to STOP %d clocks" % (
            n, s, kind, " ".join("%02x%s" % (v, "N" if a else "A") for v, a in by), len(f), f[-1][0]))
        print("    edges (clock from START, pin, level): %s" % f)
print("\n== comparisons (units: UART frames and I2C transactions, edge for edge)")
for a, b in (("joint", "solo_uart"), ("joint", "solo_i2c"), ("joint", "joint_d1"), ("joint", "joint_r2"), ("joint", "ctl_nop")):
    print("  %s vs %s: UART same %s, I2C same %s" % (a, b, U[a]["uart"] == U[b]["uart"], U[a]["i2c"] == U[b]["i2c"]))
for n, (x, y) in enumerate(zip(U["joint"]["i2c"], U["ctl_nop"]["i2c"])):
    moved = [(p, q) for p, q in zip(x, y) if p != q]
    print("  ctl_nop I2C transaction %d: %d of %d edges differ; first %s" % (n, len(moved), len(x), moved[:4]))
