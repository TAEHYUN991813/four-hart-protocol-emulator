# Verilator coverage.dat 를 읽어 src/ 파일별로 line·toggle 점 수와 맞은 수를 세는 요약기 (여러 .dat 는 점마다 합침)
import re, sys, collections
pts = collections.defaultdict(int)
for fn in sys.argv[1:]:
    for ln in open(fn, encoding="latin-1"):
        if not ln.startswith("C '"):
            continue
        key, cnt = ln[3:].rsplit("' ", 1)
        key = re.sub(r"(^|\x01)f(\x02)?[^\x01]*/(src|macro|test)/", lambda m: m.group(1) + "f" + (m.group(2) or "") + "/" + m.group(3) + "/", key)
        pts[key] += int(cnt)
agg = collections.defaultdict(lambda: [0, 0])
for key, cnt in pts.items():
    f = {}
    for part in key.split("\x01"):
        if part:
            f[part[0]] = part[2:] if part[1:2] == "\x02" else part[1:]
    path = f.get("f", ""); typ = (f.get("t") or "").strip()
    m = re.search(r"(?:^|/)src/(\w+\.v)$", path)
    if not m:
        continue
    page = f.get("p", "")
    kind = "toggle" if "toggle" in page or typ == "toggle" else ("line" if typ in ("line", "block", "if", "else", "case", "elsif") or "v_line" in page else typ or page)
    a = agg[(m.group(1), kind)]; a[0] += 1; a[1] += cnt > 0
tot = collections.defaultdict(lambda: [0, 0])
files = sorted({k[0] for k in agg})
print("file\tline_hit\tline_pts\tline_%\ttoggle_hit\ttoggle_pts\ttoggle_%")
for fl in files:
    row = [fl]
    for kind in ("line", "toggle"):
        n, h = agg.get((fl, kind), [0, 0]); tot[kind][0] += n; tot[kind][1] += h
        row += [str(h), str(n), f"{100.0 * h / n:.1f}" if n else "-"]
    print("\t".join(row))
row = ["ALL src/"]
for kind in ("line", "toggle"):
    n, h = tot[kind]; row += [str(h), str(n), f"{100.0 * h / n:.1f}" if n else "-"]
print("\t".join(row))
print("kinds:", sorted({k[1] for k in agg}), file=sys.stderr)
