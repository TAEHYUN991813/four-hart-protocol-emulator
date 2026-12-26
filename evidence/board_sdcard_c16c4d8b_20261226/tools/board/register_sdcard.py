#!/usr/bin/env python3
# SD 카드 보드 시험: 개발 측정 폴더를 다시 판정하고, 등록문의 빈칸 셋과 파일 표를 채우고, 사전 점검을 한 뒤 본 실행의 대기열 항목을 만드는 도구(보드와 도장은 건드리지 않음)
"""usage: python3 -B register_sdcard.py <development folder> [--changed "<text>"] [--out <folder, default: out_register beside this file>]
last line: REGISTERED <PREREG> <sha256> <queue item>   or   REGISTER_STOP <reason>
Nothing of the kit may have changed since the development run: the files that it used (05_scripts) are compared with those of today. If something
was changed because of the development run, make another development run with the changed kit first. If there is more than one development folder,
all of them are named in the registration, and --changed has to say what was changed after the earlier ones and why."""
import datetime
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys

KR = os.path.dirname(os.path.abspath(__file__))
SD = os.path.dirname(KR)
PRE, PLAN, MAIN = KR + "/PREREG_sdcard.md", KR + "/plan_dev.tsv", KR + "/plan_main.tsv"
arg = sys.argv[1:]
out, changed = KR + "/out_register", None
for name in ("--out", "--changed"):
    if name in arg:
        k = arg.index(name)
        if name == "--out":
            out = os.path.abspath(arg[k + 1])
        else:
            changed = arg[k + 1]
        del arg[k:k + 2]
if len(arg) != 1:
    sys.exit(__doc__)
dev = os.path.abspath(arg[0])


def stop(why):
    print("REGISTER_STOP " + why)
    sys.exit(2)


def run(cmd, **env):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **env))
    return p.returncode, p.stdout


def plan_rows(path):
    return [x.rstrip("\n").split("\t") for x in open(path) if x.strip() and not x.startswith("#")]


if os.path.exists(PRE + ".ots"):
    stop("the registration has its time stamp already")
others = sorted(os.path.basename(d) for d in glob.glob(os.path.dirname(dev) + "/sdcard_dev_*") if os.path.abspath(d) != dev)
if others and not changed:
    stop("there are other development runs (%s): say with --changed what was changed after them and why" % ", ".join(others))
# 1. the development run ended well
res = open(dev + "/RESULT_lines.txt").read()
rows = [r[0] for r in plan_rows(PLAN)]
for need in (r"^SDCARD_DONE \S+ development \(the judge would say PASS\)$", r"^G474_RESTORE OK", r"^G474_HELLO TUNE ERR hello$", r"^RTL_REV 0x10$", r"^COUNTS_AGREE yes$"):
    if not re.search(need, res, re.M):
        stop("RESULT_lines.txt has no line " + need)
for r in rows:
    if not re.search(r"^ROW_RUN %s rc 0 " % re.escape(r), res, re.M):
        stop("row %s did not end with rc 0" % r)
# 2. judged again, counted again
_, j = run([sys.executable, "-B", KR + "/judge_sdcard.py", PLAN, dev + "/run_main"])
_, c = run(["perl", KR + "/recount_sdcard.pl", PLAN, dev + "/run_main"])
if [x for x in j.splitlines() if x.startswith("COUNT ")] != [x for x in c.splitlines() if x.startswith("COUNT ")]:
    stop("the two counts differ")
if "RECOUNT_END trouble 0" not in c.splitlines():
    stop("the second count has trouble: " + " | ".join(x for x in c.splitlines() if x.startswith("RECOUNT"))[:400])
got = {m.group(1): (m.group(3), m.group(4)) for m in re.finditer(r"^ROW (\S+) \[(\w+)\] (PASS|FAIL): (.*)$", j, re.M)}
if set(got) != set(rows):
    stop("rows without a line of the judge: " + " ".join(sorted(set(rows) ^ set(got))))
bad = ["%s: %s" % (r, got[r][1]) for r in rows if got[r][0] != "PASS"]
if bad:
    stop("rows that miss their rule in the development run, look at them first: " + " | ".join(bad)[:900])
# 3. the files of the development run are those of today; the plans differ on purpose, and the main plan may use more host images
_, table = run(["bash", KR + "/run_sdcard.sh"], PRINT_HASHES="1")
if "SDCARD_STOP" in table:
    stop("PRINT_HASHES: " + table.strip()[-300:])
for line in table.strip().splitlines():
    s, n = line.split(None, 1)
    if n.endswith(".bit") or n == "board/plan_main.tsv":
        continue
    used = os.path.join(dev, "05_scripts", n)
    if not os.path.exists(used):
        if n.startswith("host/images/"):
            continue
        stop("the development run did not use " + n)
    if hashlib.sha256(open(used, "rb").read()).hexdigest() != s:
        stop("the development run used another " + n)
used = os.path.join(dev, "05_scripts", "board", "plan_dev.tsv")
if not os.path.exists(used) or open(used, "rb").read() != open(PLAN, "rb").read():
    stop("the development run used another plan_dev.tsv")
# 4. the three blanks and the table
seen = "; ".join("`%s`: %s" % (r, got[r][1]) for r in rows)
now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
t = open(PRE, encoding="utf8").read()
for a, b in (("# Registration (draft): a card that finds out when its host reads", "# Registration: a card that finds out when its host reads"),
             ("written before a card program of this kit has run on a board. After the stamp neither",
              "written before a card program of this kit had run on a board; only the title, the three lines below and the table of files were filled in after the development run. After the stamp neither"),
             ("- Time of the registration (from `date`): `____`", "- Time of the registration (from `date`): %s KST" % now),
             ("- Development run before it (folder; what was seen; \"none\" if there was none): `____`",
              "- Development run before it: `%s`, the %d rows of `plan_dev.tsv`. What was seen, all of it: %s. No row missed its rule.%s" % (os.path.basename(dev), len(rows), seen, " Earlier development runs, kept in the same place: %s." % ", ".join("`%s`" % d for d in others) if others else "")),
             ("- What was changed because of it (files, reason; then the table of files at the end is made again): `____`",
              "- What was changed because of it: nothing. The files that the development run used are those of the table at the end." + (" After the earlier ones: " + changed if others else ""))):
    if t.count(a) != 1:
        stop("found %d times in the registration: %s" % (t.count(a), a[:60]))
    t = t.replace(a, b)
head, rest = t[:t.index("\n## Files")], t[t.index("\n## Files"):]
rest, n = re.subn(r"^```\n.*?^```", lambda m: "```\n" + table.strip() + "\n```", rest, count=1, flags=re.S | re.M)
if n != 1:
    stop("no table under \"## Files\"")
if "____" in head + rest:
    stop("a blank is left in the registration")
os.makedirs(out, exist_ok=True)
shutil.copy2(PRE, out + "/PREREG_sdcard.before.md")
with open(PRE, "w", encoding="utf8") as f:
    f.write(head + rest)
# 5. the runner's own check, without the board
rc, p = run(["bash", KR + "/run_sdcard.sh"], PRECHECK_ONLY="1")
if rc or "PRECHECK_PASS" not in p:
    shutil.copy2(out + "/PREREG_sdcard.before.md", PRE)
    stop("precheck (the registration was put back): " + p.strip()[-300:])
item = out + "/sdcard_main.sh"
with open(item, "w") as f:
    f.write("""# SD 카드 보드 시험의 본 실행(등록 시험) %d줄: PREREG_sdcard.md 도장 뒤에만
cd %s && [ -s board/PREREG_sdcard.md.ots ] || { echo "SDCARD_STOP not stamped"; exit 2; }
SDCARD_GO=1 bash board/run_sdcard.sh
""" % (len(plan_rows(MAIN)), SD))
print(p.strip().splitlines()[-1])
print("\n".join("SEEN %s: %s" % (r, got[r][1][:200]) for r in rows))
print("REGISTERED %s %s %s" % (PRE, hashlib.sha256(open(PRE, "rb").read()).hexdigest(), item))
