# raw/ 의 SB 줄과 핀 edge 기록을 PLAN.md 의 규칙 1~7 과 대조 C1~C3 으로 판정해 tables/ 에 표를 쓰는 도구
# usage: judge.py <out folder>
import gzip
import os
import re
import sys

sys.dont_write_bytecode = True
outd = sys.argv[1]
raw, tab = os.path.join(outd, "raw"), os.path.join(outd, "tables")
os.makedirs(tab, exist_ok=True)


def lines(group):
    p = os.path.join(raw, group + ".txt")
    return [l.strip() for l in open(p)] if os.path.exists(p) else []


def parse(l):
    t = l.split()
    d = {"tag": t[1], "line": l}
    if "FAILED" in l:
        d["failed"] = True
        return d
    m = re.search(r"chip (\w+) host (\w+) lo (-?\d+) hi (-?\d+) off (-?\d+) n_diff (\d+)", l)
    d.update(chip=m[1], host=m[2], lo=int(m[3]), hi=int(m[4]), off=int(m[5]), ndiff=int(m[6]))
    d["T"], d["S"] = float(t[3]), float(t[5])
    for k in ("uart", "i2c", "dshot"):
        d[k] = re.search(rf" {k} (\w+)", l)[1] == "ok"
    m = re.search(r"late0 (\w+) late1 (\w+)", l)
    d["late0"], d["late1"] = int(m[1], 16), int(m[2], 16)
    m = re.search(r"replies a0 (\d+) ee (\d+) of (\d+)", l)
    d["a0"], d["ee"], d["nrd"] = int(m[1]), int(m[2]), int(m[3])
    m = re.search(r"search_end_us ([\d.]+) in_win (\d) tape (\d+)/(\d+) done (\d)", l)
    d["end_us"], d["in_win"], d["tape_ok"] = float(m[1]), m[2] == "1", m[3] == m[4] and m[5] == "1"
    m = re.search(r"dshot \w+ (\d+) frames", l)
    d["frames"] = int(m[1])
    return d


_cache = {}


def edges(tag, pins):
    if tag not in _cache:
        with gzip.open(os.path.join(raw, "edges", tag + ".txt.gz"), "rt") as f:
            _cache.clear()
            _cache[tag] = [tuple(int(x) for x in l.split()) for l in f]
    return [e for e in _cache[tag] if e[0] in pins]


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"edge {i}: {x} vs {y}"
    return f"counts {len(a)} vs {len(b)}" if len(a) != len(b) else "none"


P1, P47 = {1}, {4, 5, 6, 7}
others = parse(lines("others")[0])
e_others = edges("others", P47)
res, rows = {}, []
for grp in ("s37", "rand100"):
    L = {parse(l)["tag"]: parse(l) for l in lines(grp)}
    idx = sorted({k.rsplit("_", 1)[0] for k in L})
    for base in idx:
        a, t = L.get(base + "_alone"), L.get(base + "_together")
        if not a or not t or a.get("failed") or t.get("failed"):
            rows.append((base, "MISSING"))
            continue
        r = {}
        r[1] = (t["chip"], t["lo"], t["hi"]) == (a["chip"], a["lo"], a["hi"])
        ea, et = edges(base + "_alone", P1), edges(base + "_together", P1)
        r[2] = ea == et
        e47 = edges(base + "_together", P47)
        r[3] = e47 == e_others
        r[4] = t["uart"] and t["i2c"] and t["dshot"]
        r[5] = t["late0"] == 0 and t["late1"] & 0x80 == 0 and t["late1"] in (0, 0x08)
        r[7] = t["in_win"] and a["in_win"] and t["tape_ok"]
        notes = []
        if not r[2]:
            notes.append("P1 " + first_diff(ea, et))
        if not r[3]:
            notes.append("P4-7 " + first_diff(e47, e_others))
        res[base] = r
        rows.append((base, f"{a['T']:g}\t{a['S']:g}\t{a['lo']}\t{a['hi']}\t{t['lo']}\t{t['hi']}\t{a['off']}\t{t['off']}\t"
                     f"{a['chip']}\t{t['chip']}\t{a['ndiff']}\t{t['ndiff']}\t{len(ea)}\t{len(e47)}\t"
                     + "\t".join("yes" if r[k] else "NO" for k in (1, 2, 3, 4, 5, 7))
                     + f"\t{t['late0']:02x}/{t['late1']:02x}\t{t['end_us']:.0f}\t{'; '.join(notes)}"))

with open(os.path.join(tab, "per_setting.tsv"), "w") as f:
    f.write("setting\tT\tS\tlo_alone\thi_alone\tlo_together\thi_together\toff_alone\toff_together\tbitmap_alone\tbitmap_together\t"
            "chip_vs_host_bits_alone\tchip_vs_host_bits_together\tP1_edges\tP4_7_edges\trule1\trule2\trule3\trule4\trule5\trule7_valid\t"
            "late_core0/core1\tsearch_end_us\tfirst_difference\n")
    for base, txt in rows:
        f.write(f"{base}\t{txt}\n")

# controls
alone8 = {parse(l)["tag"]: parse(l) for l in lines("s8")}
ctl = {parse(l)["tag"]: parse(l) for l in lines("ctl")}
cres = {"C1": [], "C2": [], "C3": []}
cnotes = []
for i in range(8):
    a = alone8.get(f"s8_{i:03d}_alone")
    if not a:
        continue
    c1, c2, c3 = ctl.get(f"c1_{i:03d}"), ctl.get(f"c2_{i:03d}"), ctl.get(f"c3_{i:03d}")
    if c1:
        x, y = edges(f"s8_{i:03d}_alone", P1), edges(f"c1_{i:03d}", P1)
        cres["C1"].append(x != y)
        cnotes.append(f"C1 {i}: P1 {first_diff(y, x)}; lo/hi {c1['lo']}/{c1['hi']} vs {a['lo']}/{a['hi']}")
    if c2:
        y = edges(f"c2_{i:03d}", P47)
        cres["C2"].append(y != e_others)
        p7o = [e for e in e_others if e[0] == 7 and e[1] > 1_000_000]
        p7c = [e for e in y if e[0] == 7 and e[1] > 1_000_000]
        sh = sorted({(b[1] - a_[1]) // 20000 for a_, b in zip(p7o, p7c)})
        same456 = [e for e in y if e[0] != 7] == [e for e in e_others if e[0] != 7]
        cnotes.append(f"C2 {i}: P4-7 {first_diff(y, e_others)}; P7 edges after 1 us moved by {sh} clocks; P4-P6 unchanged {same456}")
    if c3:
        cres["C3"].append((c3["chip"], c3["lo"], c3["hi"]) != (a["chip"], a["lo"], a["hi"]))
        cnotes.append(f"C3 {i}: lo/hi {c3['lo']}/{c3['hi']} vs {a['lo']}/{a['hi']}")

# extra record outside the plan: no I2C target (NACK)
nk = {parse(l)["tag"]: parse(l) for l in lines("nack")}
nnotes = []
if "nack_others" in nk:
    eo = edges("nack_others", P47)
    o = nk["nack_others"]
    nnotes.append(f"nack_others: P4-7 edges {len(eo)} (P5 SCL / P6 SDA counts in line), replies 0xEE {o['ee']} of {o['nrd']}, "
                  f"0xA0 {o['a0']}, late core0/core1 {o['late0']:02x}/{o['late1']:02x}, uart {o['uart']}, dshot {o['dshot']}")
    for i in range(4):
        t = nk.get(f"nack_{i:03d}_together")
        if t:
            e = edges(f"nack_{i:03d}_together", P47)
            a = alone8.get(f"s8_{i:03d}_alone")
            same_res = a and (t["chip"], t["lo"], t["hi"]) == (a["chip"], a["lo"], a["hi"])
            same_p1 = a and edges(f"nack_{i:03d}_together", P1) == edges(f"s8_{i:03d}_alone", P1)
            nnotes.append(f"nack_{i:03d} T {t['T']:g} S {t['S']:g}: P4-7 same as nack_others {e == eo}; search result same as alone {same_res}; "
                          f"P1 same as alone {same_p1}; replies 0xEE {t['ee']} of {t['nrd']}; late {t['late0']:02x}/{t['late1']:02x}")

n = len(res)
cnt = {k: sum(1 for r in res.values() if r[k]) for k in (1, 2, 3, 4, 5, 7)}
with open(os.path.join(tab, "summary.txt"), "w") as f:
    f.write(f"settings judged: {n} (s37 {sum(1 for k in res if k.startswith('s37'))}, rand100 {sum(1 for k in res if k.startswith('rand100'))}); missing {sum(1 for _, t in rows if t == 'MISSING')}\n")
    names = {1: "rule 1 search result (bitmap, lo, hi) same as alone", 2: "rule 2 every P1 edge same as alone",
             3: "rule 3 every P4-P7 edge same as others", 4: "rule 4 UART, I2C, DShot receivers got the data",
             5: "rule 5 late flags as in test_four_protocols.py", 7: "rule 7 run valid (search in window, time table sent)"}
    for k in (1, 2, 3, 4, 5, 7):
        f.write(f"{names[k]}: {cnt[k]} of {n}\n")
    f.write(f"chip bitmap equals host record: alone {sum(1 for _, t in rows if t != 'MISSING' and t.split(chr(9))[10] == '0')} of {n}, "
            f"together {sum(1 for _, t in rows if t != 'MISSING' and t.split(chr(9))[11] == '0')} of {n}\n")
    f.write(f"others run: uart {others['uart']} i2c {others['i2c']} dshot {others['dshot']} ({others['frames']} frames), "
            f"replies 0xA0 {others['a0']} of {others['nrd']}, late {others['late0']:02x}/{others['late1']:02x}, P4-P7 edges {len(e_others)}\n")
    for c, v in cres.items():
        f.write(f"control {c}: comparison failed (as it must) in {sum(v)} of {len(v)}\n")
    f.write("\n".join(cnotes) + "\n\nextra, not in PLAN (no I2C target, NACK):\n" + "\n".join(nnotes) + "\n")
print(open(os.path.join(tab, "summary.txt")).read())
