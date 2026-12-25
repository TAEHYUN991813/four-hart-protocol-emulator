#!/usr/bin/env python3
# 합성 넷리스트와 최종 넷리스트의 셀 종류별 개수를 기능 묶음으로 비교하는 도구
"""Usage: cell_count.py <synthesis netlist> <final netlist>"""
import collections, re, sys

def count(path):
    c = collections.Counter()
    for m in re.finditer(r'^\s*(sg13cmos5l_\w+|RM_\w+)\s+[\\\w]', open(path).read(), re.M):
        c[m.group(1)] += 1
    return c

def group(name):
    if re.search(r'fill|decap|antenna|tap', name): return 'fill, decap, antenna'
    if re.search(r'_buf_|dlygate|_inv_', name): return 'buffer, inverter, delay'
    if name.startswith('RM_'): return 'SRAM macro'
    if re.search(r'dfrbp|dllr|dlhq|sdfbb', name): return 'flip-flop'
    return 'other logic'

a, b = count(sys.argv[1]), count(sys.argv[2])
g = collections.defaultdict(lambda: [0, 0])
for n in set(a) | set(b):
    g[group(n)][0] += a[n]; g[group(n)][1] += b[n]
for k, (x, y) in sorted(g.items()):
    print(f"{k:26s} synthesis {x:6d}  final {y:6d}  difference {y - x:+6d}")
fn = collections.defaultdict(lambda: [0, 0])
for n in set(a) | set(b):
    if group(n) in ('flip-flop', 'other logic'):
        f = re.sub(r'_\d+$', '', n); fn[f][0] += a[n]; fn[f][1] += b[n]
print("functions of flip-flops and other logic with a different count:", [k for k, (x, y) in fn.items() if x != y])
print("cells of the same function at another drive strength:", sum(max(0, b[n] - a[n]) for n in set(a) | set(b) if group(n) in ('flip-flop', 'other logic') and not n.endswith('_1')))
