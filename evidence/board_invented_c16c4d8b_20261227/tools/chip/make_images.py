#!/usr/bin/env python3
# 심판을 받은 여덟 프로그램과 심어 둔 결함 사본을 저장소의 peasm.py 로 어셈블해 images_inv.json 을 만드는 스크립트. fd 는 핀 번호 넷만 바꿈
"""usage: python3 make_images.py <repository> [<folder of the results, default: the folder of this file>]

Writes images_inv.json: key <id> = the judged program heldout/invented/inv_<id>/inv_<id>.pe (its SHA-256 is checked below), key
<id>_<bug name> = the same with one planted bug (bugs/<file>.pe, name without "inv_<id>_"). Also the list images_inv.txt with the
SHA-256 of every source, the number of words and of the image, and for fd the changed texts fd_wires*.pe.

One image: {"core0": {"words": [...], "hart1": start address, "harts": run bits of harts 0 and 1}, "core1": the same for harts 2
and 3 (only dp), "ctrl": the byte for the CTRL command that starts everything} as heldout/invented/kit/node.py starts a program:
a second hart runs if the program has the label hart1 (core 0) or hart3 (core 1).

fd: the program was written for SEL P0, CK P1, PD P2, ND P3. On the board only P0 and P1 can be driven by the chip, so the four
.equ lines of the pins become SEL P3, CK P1, PD P2, ND P0. Every other line stays, and the script checks that."""
import hashlib
import json
import os
import re
import sys

SHA = {
    "cb": "ed40da61bbed172cc2049bac08bf24ccd6275b03a62ad781c5b0b3ff69a5b347",
    "cd": "464e4e5aed7aaaf4ce66a65bf4e3678af7b7a5a0f9284ca070ce97715f063d9f",
    "dp": "9c5236e5863f319ca9c56d23befa235b67beff6c09bf0eedabe5b4a26b3b96b4",
    "dp_core1": "f116fdaf83947094698a890983e55e48f294ccca11c22bf52aefffdac9965c1b",
    "ds": "9d93f8ff326fe76af7180659c20292942d18a366e62b7794045bf68f0079b218",
    "fd": "0df2c0adcca5bc8b1621fd3b276d9e326d9673bafcac0dd3af9380d2445f37ca",
    "od": "06b6e83c42ca8d6a8e8d33cdf59909cac45d29eccf1009c1195827688e84ac79",
    "w1": "ff8998b8627e2fcba98a4abdd33737c725875677765b9ea9c3d5634c53e045a1",
    "w2": "454a58974236c49c4f214d73b5fd0595a495504d700ce029dd35998873e8ce99",
}
IDS = ("w1", "w2", "cd", "od", "cb", "dp", "ds", "fd")
FD_PINS = (("SEL", 0, 3), ("CK", 1, 1), ("PD", 2, 2), ("ND", 3, 0))

repo = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble  # noqa: E402


def read(path):
    with open(path, "rb") as f:
        raw = f.read()
    return raw.decode("utf8"), hashlib.sha256(raw).hexdigest()


def fd_wires(text):
    """The four pin lines changed, and nothing else."""
    for name, old, new in FD_PINS:
        text, n = re.subn(r"(?m)^\.equ %s, %d$" % (name, old), ".equ %s, %d" % (name, new), text)
        if n != 1:
            sys.exit("fd: the line .equ %s, %d is there %d times" % (name, old, n))
    return text


def core(text, second):
    words, labels = assemble(text, None)
    return {"words": words, "hart1": labels.get(second, 0), "harts": 3 if second in labels else 1}


def image(text0, text1=None):
    img = {"core0": core(text0, "hart1")}
    img["ctrl"] = img["core0"]["harts"]
    if text1 is not None:
        img["core1"] = core(text1, "hart3")
        img["ctrl"] |= img["core1"]["harts"] << 3
    return img


images, lines = {}, []


def add(key, img, sources):
    images[key] = img
    n = len(img["core0"]["words"]) + (len(img["core1"]["words"]) if "core1" in img else 0)
    blob = json.dumps(img, sort_keys=True).encode()
    lines.append("%-28s %4d words  image %s  %s" % (key, n, hashlib.sha256(blob).hexdigest()[:16],
                                                    "  ".join("%s %s" % (os.path.relpath(p, repo), s) for p, s in sources)))


for i in IDS:
    base = os.path.join(repo, "heldout", "invented", "inv_" + i)
    main = os.path.join(base, "inv_%s.pe" % i)
    text, sha = read(main)
    if sha != SHA[i]:
        sys.exit("%s is not the judged program (%s)" % (main, sha))
    second, second_src = None, []
    if i == "dp":
        path = os.path.join(base, "inv_dp_core1.pe")
        second, sha1 = read(path)
        if sha1 != SHA["dp_core1"]:
            sys.exit("%s is not the judged program (%s)" % (path, sha1))
        second_src = [(path, sha1)]
    change = fd_wires if i == "fd" else (lambda t: t)
    add(i, image(change(text), second), [(main, sha)] + second_src)
    if i == "fd":
        with open(os.path.join(out, "fd_wires.pe"), "w", encoding="utf8") as f:
            f.write(change(text))
    bugs = os.path.join(base, "bugs")
    for name in sorted(os.listdir(bugs)):
        if not name.endswith(".pe"):
            continue
        path = os.path.join(bugs, name)
        t, s = read(path)
        key = "%s_%s" % (i, re.sub("^inv_%s_" % i, "", name[:-3]))
        if name.endswith("_core1.pe"):
            add(key, image(text, t), [(main, sha), (path, s)])
        else:
            add(key, image(change(t), second), [(path, s)] + second_src)
        if i == "fd":
            with open(os.path.join(out, "fd_wires_%s.pe" % name[:-3]), "w", encoding="utf8") as f:
                f.write(change(t))
with open(os.path.join(out, "images_inv.json"), "w") as f:
    json.dump(images, f, sort_keys=True)
with open(os.path.join(out, "images_inv.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
print("IMAGES %d keys" % len(images))
