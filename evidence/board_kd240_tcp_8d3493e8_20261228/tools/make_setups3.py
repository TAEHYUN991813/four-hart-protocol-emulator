# 링크 펄스를 켠 설정에서 TCP 단계들의 프로그램 적재를 tcp_echo3.pe(와 그 심은 오류 사본)로 바꾸는 도구
"""usage: make_setups2.py <tree with tools/peasm.py and firmware/tcp_echo.pe> <setups in> <fw folder> <setups out>"""
import hashlib, json, os, sys
tree, src, fw, out = sys.argv[1:5]; sys.path.insert(0, os.path.join(tree, "tools"))
from peasm import assemble  # noqa: E402
words = lambda p: list(assemble(open(p, encoding="utf8").read())[0]); old = words(os.path.join(tree, "firmware/tcp_echo.pe"))
load = lambda x: [x[k] << 8 | x[k + 1] for k in range(2, len(x), 2)] if x[:2] == [0x10, 0] else None
base = json.load(open(src + "/setup_tcp.json")); hit = [i for i, (_, x) in enumerate(base["xfers"]) if load(x) and load(x)[:len(old)] == old and not any(load(x)[len(old):512])]; assert len(hit) == 1
for name, f in [("tcp", "tcp_echo3.pe")] + [("ctl_" + c, f"tcp_echo3_{c}.pe") for c in ("txsum", "nopseudo", "nowindow", "nodouble")]:
    w = words(os.path.join(fw, f)); assert len(w) <= 512; d = json.loads(json.dumps(base)); all_ = w + [0] * (512 - len(w)) + load(base["xfers"][hit[0]][1])[512:]
    d["xfers"][hit[0]][1] = [0x10, 0] + sum(([v >> 8, v & 255] for v in all_), []); d["fw"] = f; json.dump(d, open(f"{out}/setup_{name}.json", "w")); print(f"setup_{name}.json", f, len(w), "words", hashlib.sha256(json.dumps(w).encode()).hexdigest()[:16])
