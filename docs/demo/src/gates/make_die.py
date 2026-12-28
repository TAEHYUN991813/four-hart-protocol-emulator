#!/usr/bin/env python3
# 최종 배치(DEF)와 셀 크기(LEF)를 읽어 셀마다 놓인 자리를 적은 작은 파일(die.json)을 만드는 도구: 네 번째 시연 쪽(gates.html)의 바닥 그림 자료
"""Write docs/demo/src/gates/die.json: where every cell of the final layout stands.

  python3 docs/demo/src/gates/make_die.py <final.def> <sg13cmos5l_stdcell.lef>

The DEF and the LEF of the PDK are not in this repository, so the result is committed; it holds the md5 of all files
that were read. The cells are in the order in which gl/ lists them, without the fillers. A row of the layout has no
gap: between two cells stand fillers, always the widest that fits first. The page puts them back with that rule, and
this tool checks that the rule gives exactly the fillers of the DEF.
"""
import base64
import collections
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
NETLIST = "gl/tt_um_taehyun9999_protocol_emulator.v"
MACROS = ["RM_IHPSG13_1P_512x16_c2_bm_bist", "RM_IHPSG13_1P_1024x16_c2_bm_bist"]
SITE, ROW = 480, 3780                                      # nm
FILL = ["decap_8", "decap_4", "fill_2", "fill_1"]          # widest first


def md5(path):
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


def sizes(path):
    """cell name -> (width, height) in nm"""
    out, name = {}, None
    with open(path, encoding="utf8") as f:
        for line in f:
            m = re.match(r"\s*(MACRO\s+(\S+)|SIZE\s+([\d.]+)\s+BY\s+([\d.]+))", line)
            if m and m[2]:
                name = m[2].replace("sg13cmos5l_", "")
            elif m and name:
                out[name] = (round(float(m[3]) * 1000), round(float(m[4]) * 1000))
    return out


def fillers(width, size):
    """the fillers of a gap, in sites"""
    out = []
    for k in FILL:
        while width >= size[k]:
            out.append(k)
            width -= size[k]
    return out


def main():
    de, lef = sys.argv[1:3]
    macro_lef = [os.path.join(ROOT, "macro", m, m + ".lef") for m in MACROS]
    size = sizes(lef)
    for p in macro_lef:
        size.update(sizes(p))
    with open(de, encoding="utf8") as f:
        text = f.read()
    assert re.search(r"^UNITS DISTANCE MICRONS 1000 ;", text, re.M)
    die = [int(v) for v in re.search(r"^DIEAREA \( 0 0 \) \( (\d+) (\d+) \) ;", text, re.M).groups()]
    spans = collections.defaultdict(list)                  # (first site, last site + 1) -> rows
    for x, y, n in re.findall(r"^ROW \S+ CoreSite (\d+) (\d+) \S+ DO (\d+) BY 1 STEP 480 0 ;", text, re.M):
        spans[int(x) // SITE, int(x) // SITE + int(n)].append(int(y) // ROW)
    place, macros, row = {}, {}, collections.defaultdict(list)
    part = text[text.index("\nCOMPONENTS"):text.index("\nEND COMPONENTS")]
    for name, kind, x, y in re.findall(r"^\s*- (\S+) (\S+) [^;]*?(?:PLACED|FIXED) \( (\d+) (\d+) \) \S+", part, re.M):
        name, kind, x, y = name.replace("\\", ""), kind.replace("sg13cmos5l_", ""), int(x), int(y)
        if kind in MACROS:
            macros[name] = [x, y, *size[kind]]
            continue
        assert x % SITE == 0 and y % ROW == 0 and size[kind][0] % SITE == 0 and size[kind][1] == ROW, name
        place[name] = (kind, x // SITE, y // ROW)
        row[y // ROW].append((x // SITE, kind))
    width = {k: w // SITE for k, (w, h) in size.items() if h == ROW}

    # every row again: the cells, and between them the fillers that the rule gives
    again = collections.defaultdict(list)
    for (a, b), rows in spans.items():
        for y in rows:
            at = a
            for x, kind in sorted(c for c in row[y] if a <= c[0] < b and c[1] not in FILL) + [(b, None)]:
                assert x >= at, "two cells on one place"
                for k in fillers(x - at, width):
                    again[y].append((at, k))
                    at += width[k]
                if kind:
                    again[y].append((x, kind))
                    at += width[kind]
    assert {y: sorted(c) for y, c in row.items()} == {y: sorted(c) for y, c in again.items()}, "the rule does not give the fillers of the DEF"

    with open(os.path.join(ROOT, NETLIST), encoding="utf8") as f:
        order = [n.strip().lstrip("\\") for k, n in re.findall(r"^ sg13cmos5l_(\w+) (\\\S+ |\w+)\s*\(", f.read(), re.M) if k not in FILL]
    assert sorted(order) == sorted(n for n, c in place.items() if c[0] not in FILL), "the DEF and the netlist have different cells"
    pack = lambda values, size: base64.b64encode(b"".join(v.to_bytes(size, "little") for v in values)).decode()
    used = collections.Counter(c[0] for c in place.values())
    out = {
        "about": "made by docs/demo/src/gates/make_die.py: do not edit",
        "md5": {"def": md5(de), "stdcell_lef": md5(lef), **{os.path.relpath(p, ROOT): md5(p) for p in macro_lef}, NETLIST: md5(os.path.join(ROOT, NETLIST))},
        "die_nm": die, "site_nm": SITE, "row_nm": ROW,
        "spans": [[a, b, min(r), max(r)] for (a, b), r in sorted(spans.items())],
        "width": {k: width[k] for k in sorted(used)},
        "fill": FILL,
        "count": dict(sorted(used.items())),
        "macros": macros,
        "cells": len(order),
        "x": pack([place[n][1] for n in order], 2),
        "y": pack([place[n][2] for n in order], 1),
    }
    assert all(b - a + 1 == len(r) for (_, r), (_, _, a, b) in zip(sorted(spans.items()), out["spans"])), "a row is missing"
    path = os.path.join(ROOT, "docs/demo/src/gates/die.json")
    with open(path, "w", encoding="utf8") as f:
        f.write(json.dumps(out, indent=1, separators=(",", ": ")).replace("\n   ", " ").replace("\n  ]", " ]") + "\n")
    print(f"{len(place)} cells in rows, {len(place) - len(order)} of them fillers, {len(macros)} memories; {os.path.getsize(path)} bytes")


if __name__ == "__main__":
    main()
