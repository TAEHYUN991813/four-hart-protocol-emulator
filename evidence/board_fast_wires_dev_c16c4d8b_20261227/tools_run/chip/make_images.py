#!/usr/bin/env python3
# 심판을 받은 빠른 프로그램 셋(f2, fs, fp)과 심어 둔 결함 사본을 어셈블해 images_fast.json 을 만드는 스크립트. fs 는 핀 번호만 바꿈
"""usage: python3 make_images.py <repository>

Writes images_fast.json in the form of the slower test (key <id> or <id>_<bug>: {"core0": {"words", "hart1", "harts"}, "core1", "ctrl"}),
the list images_fast.txt, and the changed texts of fs (fs_wires*.pe). The judged programs are checked by their SHA-256.

fs was written for SEL P0, CLK P1, PD P2, ND P3. The chip can drive only P0 and P1 on the board, and P1 comes in 20 ns late, so here
CLK P0, ND P1, PD P2, SEL P3. The lines in FS are the only ones that hold a pin number; each must be there exactly once."""
import hashlib
import json
import os
import re
import sys

FS = [("0", ".equ SEL, 0", ".equ SEL, 3"),
      ("0", "ldi r0, 0xB2 ", "ldi r0, 0x92 "),        # PINS: rel_idle, txp 3 -> 1 (ND), rxp 2 (PD)
      ("0", "ldi r0, 0x81 ", "ldi r0, 0xB0 "),        # PIN2: sel_en, selp 0 -> 3 (SEL), ckp 1 -> 0 (CLK)
      ("1", ".equ SEL, 0", ".equ SEL, 3"),
      ("1", ".equ CLK, 1", ".equ CLK, 0")]
IDS = ("f2", "fs", "fp")
repo, out = os.path.abspath(sys.argv[1]), os.path.dirname(os.path.abspath(__file__))
base = os.path.join(repo, "heldout", "invented_fast")
sys.path.insert(0, os.path.join(repo, "tools"))
from peasm import assemble  # noqa: E402

SHA = {"inv_f2.pe": "a80021e2b39c393e20d8bf8431cfc6af49a1ef200849e7b47b9dbb287323872b", "inv_fp.pe": "3b7234b118069c83aeaedb63ae888371624e05b33a067258eb49aababc36da31",
       "inv_fp_core1.pe": "04049562339d6ba7aa973988f49e5386dddcc50c13fa26abffbf221fde6b917e", "inv_fs.pe": "f945c2ac8d473a8d735fb87af53f2f028183dc3ce1293bb0232ae17fed3bd5d0",
       "inv_fs_core1.pe": "ed25194e3d01178786c775e4dfd5af6c6012361c6975b055744f078d32d5e9f6"}     # the judged programs (judge.log of each)


def read(i, name, judged):
    path = os.path.join(base, "inv_" + i, name)
    raw = open(path, "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    if judged and sha != SHA[name]:
        sys.exit("%s is not the judged program" % path)
    return raw.decode("utf8"), sha


def wires(i, text, which):
    for core, old, new in FS if i == "fs" else ():
        if core == which:
            if text.count("\n" + old) + text.count("        " + old) != 1:
                sys.exit("fs: the text %r is not there exactly once" % old)
            text = text.replace(old, new)
    return text


def core(text, second):
    words, labels = assemble(text, None)
    return {"words": words, "hart1": labels.get(second, 0), "harts": 3 if second in labels else 1}


images, lines = {}, []


def add(key, t0, t1, shas):
    img = {"core0": core(t0, "hart1")}
    img["ctrl"] = img["core0"]["harts"]
    if t1:
        img["core1"] = core(t1, "hart3")
        img["ctrl"] |= img["core1"]["harts"] << 3
    images[key] = img
    n = sum(len(img[c]["words"]) for c in ("core0", "core1") if c in img)
    lines.append("%-22s %4d words  image %s  sources %s" % (key, n, hashlib.sha256(json.dumps(img, sort_keys=True).encode()).hexdigest()[:16], " ".join(shas)))


for i in IDS:
    t0, s0 = read(i, "inv_%s.pe" % i, True)
    t1, s1 = read(i, "inv_%s_core1.pe" % i, True) if os.path.exists(os.path.join(base, "inv_" + i, "inv_%s_core1.pe" % i)) else ("", "")
    w0, w1 = wires(i, t0, "0"), wires(i, t1, "1")
    add(i, w0, w1, [s for s in (s0, s1) if s])
    if i == "fs":
        open(os.path.join(out, "fs_wires.pe"), "w", encoding="utf8").write(w0)
        open(os.path.join(out, "fs_wires_core1.pe"), "w", encoding="utf8").write(w1)
    for name in sorted(os.listdir(os.path.join(base, "inv_" + i, "bugs"))):
        t, s = read(i, "bugs/" + name, False)
        second = name.endswith("_core1.pe")
        key = "%s_%s" % (i, re.sub("^(inv_%s_|bug_)" % i, "", name[:-3]))
        add(key, w0 if second else wires(i, t, "0"), wires(i, t, "1") if second else w1, [s])
with open(os.path.join(out, "images_fast.json"), "w") as f:
    json.dump(images, f, sort_keys=True)
with open(os.path.join(out, "images_fast.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
