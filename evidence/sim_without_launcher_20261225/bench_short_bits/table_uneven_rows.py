# table_uneven.py 의 출력(표준 입력)을 증거 문서의 표와 같은 일곱 줄로 묶어 펌웨어마다 맞은 탐색 수를 세는 도구
# usage: table_uneven.py ... | table_uneven_rows.py
import re, sys
ROWS = [("every bit up to 2 ticks longer or shorter", ["bit length +-2 ticks, start +-0"]), ("up to 4 ticks", ["bit length +-4 ticks, start +-0"]), ("up to 8 ticks", ["bit length +-8 ticks, start +-0"]),
        ("every edge up to 8 ticks off an even grid", ["bit length +-0 ticks, start +-8"]), ("one bit in eight 10 ticks longer", ["10 ticks longer, 12.5 % of bits"]),
        ("one bit in forty 50, 200 or 1,000 ticks longer", ["50 ticks longer, 2.5 % of bits", "200 ticks longer, 2.5 % of bits", "1000 ticks longer, 2.5 % of bits"]),
        ("one bit in eight 50 or 200 ticks longer", ["50 ticks longer, 12.5 % of bits", "200 ticks longer, 12.5 % of bits"])]
D, names = {}, []
for l in sys.stdin:
    if m := re.match(r"(.{34}) (\S+) +\d+ .* (\d+) of (\d+) ", l):
        D[m[1].strip(), m[2]] = int(m[3]), int(m[4])
        if m[2] not in names: names.append(m[2])
tot = {n: [0, 0] for n in names}
for title, keys in ROWS:
    if not all((k, names[0]) in D for k in keys): continue
    out = []
    for n in names:
        a, b = (sum(D[k, n][i] for k in keys) for i in (0, 1)); tot[n][0] += a; tot[n][1] += b; out.append(f"{n} {a} of {b}")
    print(f"{title:48} " + "   ".join(f"{x:22}" for x in out))
print(f"{'all rows':48} " + "   ".join(f"{f'{n} {a} of {b}':22}" for n, (a, b) in tot.items()))
