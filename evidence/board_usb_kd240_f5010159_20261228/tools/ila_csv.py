#!/usr/bin/env python3
# Vivado ILA CSV 에서 probe 열을 '이름 + 폭' 으로 골라, 이름이 같아도 폭이 다르면(ilax 비트의 pad_in 처럼) 멈추는 공용 함수
"""Shared reader for ILA CSVs written by write_hw_ila_data -csv_file.

column(header, name, width) returns the index of the one column named `name` with `width` bits:
"name[w-1:0]" (bus) or "name" / "name[k]" (one bit). Anything else stops with the columns that
share the name, so a probe renamed by Vivado (the ilax bit: the J55 pads are pad_in_1[7:0] and
pad_in is the one bit pad_in[4]) cannot be read as another column without an error.
    python3 ila_csv.py <csv> <name> <width>   prints the column index or stops (exit 3)"""
import csv, re, sys


def width_of(col, name):
    if col == name:
        return 1
    m = re.fullmatch(re.escape(name) + r"\[(\d+):(\d+)\]", col)
    if m:
        return abs(int(m.group(1)) - int(m.group(2))) + 1
    if re.fullmatch(re.escape(name) + r"\[\d+\]", col):
        return 1
    return None


def column(header, name, width):
    same = [(i, c, width_of(c, name)) for i, c in enumerate(header) if width_of(c, name) is not None]
    hit = [i for i, c, w in same if w == width]
    if len(hit) != 1:
        raise SystemExit("ILA_CSV_COLUMN_MISMATCH: want %s with %d bits, found %s (all columns: %s)"
                         % (name, width, [(c, w) for _, c, w in same] or "none", header))
    return hit[0]


def spec(probe):
    """'pad_in[7:0]' -> ('pad_in', 8); 'run' -> ('run', 1)."""
    m = re.fullmatch(r"(.+)\[(\d+):(\d+)\]", probe)
    return (m.group(1), abs(int(m.group(2)) - int(m.group(3))) + 1) if m else (probe, 1)


def load(path):
    rows = list(csv.reader(open(path)))
    return rows[0], rows[2:]


if __name__ == "__main__":
    h, _ = load(sys.argv[1])
    try:
        print(column(h, sys.argv[2], int(sys.argv[3])))
    except SystemExit as e:
        print(e, file=sys.stderr); sys.exit(3)
