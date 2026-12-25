# 정정문에 쓰는 숫자마다 그 숫자가 들어 있는 표 파일의 줄 번호를 찾아 적고, 표에서 다시 읽은 값과 같은지 확인하는 도구
# usage: numbers.py <folder with the tables> <numbers.tsv>      every entry: what, value as written in the draft, table file, pattern of the line (the value has to be in it)
import re, sys
T = sys.argv[1].rstrip("/") + "/"
A, L, B = "shortest_bit_two_harts.txt", "launcher_instructions_short_bits.txt", "read_moment_grid_two_harts.txt"
C, U, P = "clock_change.txt", "uneven_clock_two_harts.txt", "accuracy_board_delays.txt"
rows = [l.rstrip("\n").split("\t") for l in open(sys.argv[2])]
bad = 0
for what, value, f, pat, inside in rows:
    f = {"A": A, "L": L, "B": B, "C": C, "U": U, "P": P}[f]
    hit = [(i + 1, l.rstrip("\n")) for i, l in enumerate(open(T + f)) if re.search(pat, l)]
    if len(hit) != 1 or inside not in hit[0][1]: bad += 1; print(f"?? {what}: {value}: {len(hit)} lines of {f} match, or the value is not there: {hit[:2]}"); continue
    print(f"{what}: {value} -- {f}:{hit[0][0]}")
print(f"{len(rows)} numbers, {bad} not found")
