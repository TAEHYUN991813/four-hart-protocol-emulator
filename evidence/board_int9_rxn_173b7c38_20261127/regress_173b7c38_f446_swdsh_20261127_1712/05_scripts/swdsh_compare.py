#!/usr/bin/env python3
# swd_ila_edges.py 출력의 캡처별 host 쪽 비트열을 예측 모형(correct, fall, rise)과 대조해 어느 모형과 맞는지 적는 도구
"""usage: python3 swdsh_compare.py <ila_edges.txt> <swdsh_prediction.json>"""
import json, sys
pred = json.load(open(sys.argv[2]))
cap = None
for l in open(sys.argv[1]):
    if l.startswith("== "):
        cap = l[3:].strip().split("/")[-1]
    if l.startswith("released-phase bits at the rises"):
        bits = l.split(":", 1)[1].strip()[:37]
        hit = [k for k in ("correct", "fall", "rise") if pred[k][:len(bits)] == bits]
        print("%-20s %s -> %s" % (cap, bits, ", ".join(hit) if hit else "NO MODEL (first difference from each: %s)" % {
            k: next((i for i, (a, b) in enumerate(zip(bits, pred[k])) if a != b), None) for k in ("correct", "fall", "rise")}))
