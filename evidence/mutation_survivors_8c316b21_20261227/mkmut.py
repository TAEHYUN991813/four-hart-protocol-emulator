# 변이 기록(mutants.json)의 edits 를 원본 src 사본에 적용해 변이 src 폴더를 만들고 바뀐 줄을 보이는 도구
"""usage: mkmut.py <repo copy> <mutants.json> <out dir> <mutant id> [...]
Writes <out dir>/<id>/src (a full copy of <repo>/src with that one edit). The offsets in
mutants.json count characters of the UTF-8 text, not bytes. Every edit is checked against the
recorded old text or line before it is applied; the changed line is printed."""
import json
import os
import shutil
import sys

repo, mjson, out, ids = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
recs = json.load(open(mjson, encoding="utf-8"))
recs = recs if isinstance(recs, list) else recs.get("mutants", recs)
by_id = {m["id"]: m for m in recs} if isinstance(recs, list) else recs
for i in ids:
    m = by_id[i]
    src = os.path.join(out, i, "src")
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(os.path.join(repo, "src"), src)
    path = os.path.join(src, os.path.basename(m["file"]))
    text = open(path, encoding="utf-8", newline="").read()
    old = text
    for (a, b, new), was in sorted(zip(m["edits"], m["olds"]), reverse=True):
        assert text[a:b] == was, (i, text[a:b], was)
        text = text[:a] + new + text[b:]
    open(path, "w", encoding="utf-8", newline="").write(text)
    diff = [(n + 1, x, y) for n, (x, y) in enumerate(zip(old.split("\n"), text.split("\n"))) if x != y]
    assert diff and all(n == m["line"] for n, _, _ in diff), (i, m["line"], diff[:3])
    for n, x, y in diff:
        print(f"{i}\t{os.path.basename(path)}:{n}\t- {x.strip()}\n\t\t+ {y.strip()}")
