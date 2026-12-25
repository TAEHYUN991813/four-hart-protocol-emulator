#!/usr/bin/env python3
# claims A 묶음 명령이 읽는 것(src·macro·test·firmware·gl·formal 트리, info.yaml, 명령이 부르는 tools 파일과 그 import)의 git 해시를 적고 두 커밋을 비교하는 검사 (sub3, 12-23)
"""usage: claims_fp.py write <repo> <commit> <out.txt>
       claims_fp.py compare <repo> <fp.txt> <commit>     exit 1 and DIFF lines if anything differs"""
import re, subprocess, sys
TREES = ["src", "macro", "test", "firmware", "gl", "formal", "info.yaml"]
ROOTS = ["tools/ci_shards.py", "tools/fw_controls.py", "tools/peasm.py"]
def g(repo, *a): return subprocess.check_output(["git", "-C", repo] + list(a), text=True)
def fp(repo, rev):
    out = {}
    for t in TREES:
        if t == "formal":   # formal/README.md is a document no A command reads (equiv_gl reads formal/*.sh, *.py, *.sv); 12-23 after the first compare
            lst = [l for l in g(repo, "ls-tree", "-r", "%s:formal" % rev).splitlines() if not l.endswith("\tREADME.md")]
            out["formal_without_README.md"] = __import__("hashlib").sha1("\n".join(lst).encode()).hexdigest()
            continue
        out[t] = g(repo, "rev-parse", "%s:%s" % (rev, t)).strip()
    tools = set(x.split("/", 1)[1][:-3] for x in g(repo, "ls-tree", "--name-only", rev, "tools/").split() if x.endswith(".py"))
    refs = subprocess.run(["git", "-C", repo, "grep", "-hoE", r"tools/[A-Za-z0-9_]+\.(py|sh)", rev, "--", "test", "formal/run_equiv_gl.sh"],
                          capture_output=True, text=True).stdout.split()
    todo, seen = list(ROOTS) + sorted(set(r.split(":", 1)[-1] for r in refs)), set()
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f)
        try: src = g(repo, "show", "%s:%s" % (rev, f))
        except subprocess.CalledProcessError: out[f] = "missing"; continue
        out[f] = g(repo, "rev-parse", "%s:%s" % (rev, f)).strip()
        if not f.endswith(".py"): continue
        for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", src, re.M):
            for name in (m.group(1) or m.group(2)).replace(" ", "").split(","):
                top = name.split(".")[0]
                if top in tools: todo.append("tools/%s.py" % top)
    return out
a = sys.argv[1:]
if a[0] == "write":
    d = fp(a[1], a[2]); open(a[3], "w").write("commit %s\n" % g(a[1], "rev-parse", a[2]).strip() + "".join("%s %s\n" % (k, v) for k, v in sorted(d.items())))
    print("CLAIMS_FP %d items written for %s" % (len(d), a[2]))
else:
    old = dict(l.split(" ", 1) for l in open(a[2]).read().splitlines()[1:]); old = {k: v.strip() for k, v in old.items()}
    new = fp(a[1], a[3]); bad = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    for k in bad: print("DIFF %s %s -> %s" % (k, old.get(k, "-")[:12], new.get(k, "-")[:12]))
    print("CLAIMS_FP %s (%d items, %d differ)" % ("SAME" if not bad else "DIFFER", len(new), len(bad)))
    sys.exit(1 if bad else 0)
