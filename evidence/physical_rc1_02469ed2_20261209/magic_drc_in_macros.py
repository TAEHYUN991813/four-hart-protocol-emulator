# 최종 run 의 Magic DRC 표식(drc.magic.lyrdb)이 SRAM 매크로 배치 상자 안에 있는지 표식마다 세는 판정 스크립트
import re, sys, collections, xml.etree.ElementTree as ET
lyrdb, deffile = sys.argv[1], sys.argv[2]
lefs = sys.argv[3:]
size = {}
for lef in lefs:                               # MACRO name ... SIZE w BY h
    name = None
    for line in open(lef):
        m = re.match(r"\s*MACRO\s+(\S+)", line)
        if m: name = m.group(1)
        m = re.match(r"\s*SIZE\s+([\d.]+)\s+BY\s+([\d.]+)", line)
        if m and name and name not in size: size[name] = (float(m.group(1)), float(m.group(2)))
unit = 1000.0
boxes = []
for line in open(deffile):
    m = re.match(r"\s*UNITS DISTANCE MICRONS (\d+)", line)
    if m: unit = float(m.group(1))
    m = re.match(r"\s*-\s+(\S+)\s+(RM_IHPSG13\S+)\s+\+\s+(?:FIXED|PLACED)\s+\(\s*(\d+)\s+(\d+)\s*\)\s+(\S+)", line)
    if m:
        inst, mac, x, y, ori = m.groups()
        w, h = size[mac]
        if ori in ("E", "W", "FE", "FW"): w, h = h, w
        x0, y0 = int(x) / unit, int(y) / unit
        boxes.append((inst, mac, ori, x0, y0, x0 + w, y0 + h))
num = re.compile(r"-?\d+(?:\.\d+)?")
def inside(pts):
    for b in boxes:
        if all(b[3] - 1e-6 <= x <= b[5] + 1e-6 and b[4] - 1e-6 <= y <= b[6] + 1e-6 for x, y in pts):
            return b[0]
    return None
n_item = n_mult = 0
per_box = collections.Counter(); per_cat_out = collections.Counter(); outside = []
for ev, el in ET.iterparse(lyrdb, events=("end",)):
    if el.tag != "item": continue
    mult = int(el.findtext("multiplicity") or 1)
    cat = (el.findtext("category") or "").strip("'")
    pts = []
    for v in el.iter("value"):
        t = v.text or ""
        if t.startswith(("polygon:", "box:", "edge:", "edge-pair:", "point:")):
            vals = [float(s) for s in num.findall(t.split(":", 1)[1])]
            pts += list(zip(vals[0::2], vals[1::2]))
    n_item += 1; n_mult += mult
    b = inside(pts) if pts else None
    if b: per_box[b] += 1
    else:
        per_cat_out[cat] += 1
        if len(outside) < 200: outside.append((cat, pts[:4]))
    el.clear()
print("macro boxes (um):")
for b in boxes: print(f"  {b[0]} {b[1]} {b[2]} ({b[3]:.3f},{b[4]:.3f})-({b[5]:.3f},{b[6]:.3f})")
print(f"items {n_item}, sum of multiplicity {n_mult}")
print(f"inside a macro box: {sum(per_box.values())}  outside: {n_item - sum(per_box.values())}")
for k, v in per_box.most_common(): print(f"  in {k}: {v}")
for k, v in per_cat_out.most_common(): print(f"  outside, category {k}: {v}")
for o in outside: print("  outside item", o)

# The rpt (magic's own listing, one box per line: x0 y0 x1 y1 in um) is what the metric
# magic__drc_error__count counts; give it as RPT=<path> in the environment to judge it too.
import os
rpt = os.environ.get("RPT")
if rpt:
    rule = None; n = 0; out = []; per = collections.Counter(); rules_out = collections.Counter()
    for line in open(rpt):
        s = line.strip()
        if not s or s.startswith("---"): continue
        if s.endswith("um") and re.fullmatch(r"(-?[\d.]+um\s+){3}-?[\d.]+um", s):
            x0, y0, x1, y1 = (float(v[:-2]) for v in s.split())
            n += 1
            b = inside([(x0, y0), (x1, y1)])
            if b: per[b] += 1
            else:
                rules_out[rule] += 1
                if len(out) < 200: out.append((rule, (x0, y0, x1, y1)))
        else:
            rule = s
    print(f"RPT boxes {n}; inside a macro box {sum(per.values())}; outside {n - sum(per.values())}")
    for k, v in per.most_common(): print(f"  rpt in {k}: {v}")
    for k, v in rules_out.most_common(): print(f"  rpt outside, rule {k}: {v}")
    for o in out: print("  rpt outside box", o)
