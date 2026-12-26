# 시험 목록(TSV)의 열과 값 범위, 칩 프로그램 이미지의 해시를 보드 없이 검사하는 도구
# usage: python3 -I check_plan.py <plan.tsv> <images.json>     (exit 0 = all rows are well formed and every image has its hash)
import hashlib, json, sys

KINDS = ("jraw", "jid", "jby", "swid", "star", "sdcr", "smcu", "creq", "cdat", "cnod")
img, ids = json.load(open(sys.argv[2])), set()
for k, i in img.items():
    assert hashlib.sha256(b"".join(w.to_bytes(2, "big") for w in i["words"])).hexdigest() == i["words_sha256"], "image " + k
for line in open(sys.argv[1]):
    if line.startswith("#") or not line.strip():
        continue
    f = line.rstrip("\n").split("\t")
    assert len(f) == 10, "not ten columns: " + line
    rid, kind, prog, half, idle, n, seed, tries, ntrst, role = f
    assert rid not in ids and all(c.isalnum() or c == "_" for c in rid), "row id " + rid
    assert kind in KINDS and prog in img and prog.startswith("jtag") == kind.startswith("j"), "kind or program: " + line
    assert role in ("alive", "pass", "count", "control") and ntrst in ("0", "1"), "role or nTRST: " + line
    assert 4 <= int(half) <= 5000 and 0 <= int(idle) < 256 and 0 < int(n) <= 20000 and 1 <= int(tries) <= 50, "a number out of range: " + line
    assert len(seed) == 8 and 0 < int(seed, 16) < 1 << 32, "seed: " + line
    ids.add(rid)
assert ids, "no row"
