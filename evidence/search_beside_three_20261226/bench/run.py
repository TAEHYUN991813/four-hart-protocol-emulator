# 시험대 sb_sim 을 묶음(others, s37, rand100, s8, ctl, nack)별로 차례로 돌려 SB 줄과 핀 edge 기록(gz)을 raw/ 에 남기는 실행기
# usage: run.py <sb_sim> <images dir: img_base, img_nop_pel, img_nop_dshot> <out folder> <group ...>
import gzip
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
sim, imgs, outd = sys.argv[1], sys.argv[2], sys.argv[3]
groups = sys.argv[4:]
here = os.path.dirname(os.path.abspath(__file__))
sets_dir = os.path.join(here, "..", "sets")
raw = os.path.join(outd, "raw")
os.makedirs(os.path.join(raw, "edges"), exist_ok=True)


def sets(name):
    return [tuple(float(x) for x in p.split(",")) for p in open(os.path.join(sets_dir, name)).read().strip().split(";")]


def img(kind):
    d = os.path.join(imgs, "img_" + kind)
    st = dict(kv.split("=") for kv in open(os.path.join(d, "starts.txt")).read().split())
    return [f"fw0={d}/core0.hex", f"h1={st['h1']}", f"fw1={d}/core1.hex", f"h3={st['h3']}"]


def one(group, tag, kind, args):
    ef = os.path.join(raw, "edges", tag + ".txt")
    r = subprocess.run([sim] + img(kind) + args + [f"tag={tag}", f"edges={ef}"], capture_output=True, text=True)
    line = [l for l in r.stdout.splitlines() if l.startswith("SB ")]
    if r.returncode or len(line) != 1:
        line = [f"SB {tag} FAILED rc {r.returncode} {r.stderr.strip()[-200:]}"]
    with open(ef, "rb") as f, gzip.GzipFile(ef + ".gz", "wb", mtime=0) as g:
        shutil.copyfileobj(f, g)
    os.remove(ef)
    with open(os.path.join(raw, group + ".txt"), "a") as f:
        f.write(line[0] + "\n")
    print(line[0][:160], flush=True)


ALONE = ["run0=1", "run1=0", "search=1", "tape=0"]
TOGETHER = ["run0=3", "run1=3", "search=1", "tape=1"]
OTHERS = ["run0=2", "run1=3", "search=0", "tape=1"]
for g in groups:
    if g == "others":
        one(g, "others", "base", OTHERS + ["jit=1"])
    elif g in ("s37", "rand100", "s8"):
        for i, (t, s) in enumerate(sets(g + ".txt")):
            jit = 1 if g != "rand100" else 1000 + i
            st = f"T={t:g} S={s:g} jit={jit}".split()
            one(g, f"{g}_{i:03d}_alone", "base", ALONE + st)
            if g != "s8":
                one(g, f"{g}_{i:03d}_together", "base", TOGETHER + st)
    elif g == "ctl":
        for i, (t, s) in enumerate(sets("s8.txt")):
            st = f"T={t:g} jit=1".split()
            one(g, f"c1_{i:03d}", "nop_pel", TOGETHER + st + [f"S={s:g}"])
            one(g, f"c2_{i:03d}", "nop_dshot", TOGETHER + st + [f"S={s:g}"])
            one(g, f"c3_{i:03d}", "base", TOGETHER + st + [f"S={s + 2 * 144 / 50:g}"])
    elif g == "nack":
        one(g, "nack_others", "base", OTHERS + ["jit=1", "i2ctgt=0"])
        for i, (t, s) in enumerate(sets("s8.txt")[:4]):
            one(g, f"nack_{i:03d}_together", "base", TOGETHER + f"T={t:g} S={s:g} jit=1 i2ctgt=0".split())
    else:
        sys.exit(f"unknown group {g}")
