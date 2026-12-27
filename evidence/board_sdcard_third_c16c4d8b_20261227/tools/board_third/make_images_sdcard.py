# 보드 시험의 칩 프로그램(truth 와 카드 셋)을 어셈블해 적재기가 읽는 images_sdcard.json 으로 묶는 스크립트
"""usage: python3 -B make_images_sdcard.py [--check]      writes images_sdcard.json beside this file, one line per program; --check writes nothing
and ends with 1 if the file is not what the sources give
An image with the meter (key ends in _m) has to have the words of harts 0, 1 and 2 of the image without it; if not, the script stops.
The list of images is in card_layout.tsv. The .pe files are taken from fw/ beside this file (copies of ../fw and of the template).
PEASM=<folder of peasm.py> chooses another assembler (default: the repository's tools/, the same file as in the template)."""
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FW, OUT = os.path.join(HERE, "fw"), os.path.join(HERE, "images_sdcard.json")
sys.path.insert(0, os.environ.get("PEASM", "<work>/07_WT/v4_demo_readme_director_20261225/tools"))
from peasm import assemble  # noqa: E402

rows = [x.rstrip("\n").split("\t") for x in open(os.path.join(HERE, "card_layout.tsv"), encoding="utf8") if x.strip() and not x.startswith("#")]
dump = [[int(r[1]), int(r[2], 0), int(r[3])] for r in rows if r[0] == "dump"]
img = {}
for r in rows:
    if r[0] != "image":
        continue
    _, key, c0, c1, equ, data, run = r
    over = {k: int(v, 0) for k, v in (a.split("=") for a in equ.split(","))} if equ != "-" else {}
    cores = {}
    for core, name in (("0", c0), ("1", c1)):
        if name == "-":
            continue
        text = open(os.path.join(FW, name), encoding="utf8").read()
        for k in over if core == "0" else ():
            if not any(x.split(",")[0].split() == [".equ", k] for x in text.splitlines()):
                sys.exit("%s has no .equ %s" % (name, k))       # a misspelt name would leave the control without its effect
        words, labels = assemble(text, over if core == "0" else {})
        cores[core] = {"source": name, "sha256": hashlib.sha256(text.encode()).hexdigest(), "equ": over if core == "0" else {}, "words": words,
                       "start2": labels.get("hart1" if core == "0" else "hart3", 0)}
    sets = [] if data == "-" else [[int(a.split(":")[0]), int(a.split(":")[1].split("=")[0], 0), int(a.split("=")[1], 0)] for a in data.split(",")]
    img[key] = {"cores": cores, "data": sets, "run": int(run, 0), "dump": dump if len(cores) > 1 else []}
    print("%-7s run %2d settings %s %s" % (key, int(run, 0), sets, "; ".join("core %s: %s %d words, sha256 %s%s" % (
        c, v["source"], len(v["words"]), v["sha256"][:16], ", " + str(v["equ"]) if v["equ"] else "") for c, v in cores.items())))
plain = {c: img["search"]["cores"][c]["words"] for c in "01"}
for key in [k for k in img if k.endswith("_m")]:
    c0, c1 = (img[key]["cores"][c]["words"] for c in "01")
    n = img[key]["cores"]["1"]["start2"]                    # hart 3 begins here
    if c1[:len(plain["1"])] != plain["1"] or any(c1[len(plain["1"]):n]) or key == "search_m" and c0 != plain["0"]:
        sys.exit("%s: harts 0, 1 and 2 have other words than without the meter" % key)
    print("%s: %s of hart 2 in core 1 word for word those of search, hart 3 behind them at %d" % (key, "all words of core 0 and" if c0 == plain["0"] else "core 0 is %s; the words" % img[key]["cores"]["0"]["sha256"][:16], n))
text = json.dumps(img, sort_keys=True)
if sys.argv[1:] == ["--check"]:
    same = os.path.exists(OUT) and open(OUT).read() == text
    print("images_sdcard.json " + ("is up to date" if same else "IS NOT what the sources give"))
    sys.exit(0 if same else 1)
open(OUT, "w").write(text)
