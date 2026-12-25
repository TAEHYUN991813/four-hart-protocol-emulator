# PREREG_board_clkfollow_ADD3.md 를 틀(ADD3_template.md)에서 만들고 파일 해시와 ADD2 의 결과 줄을 채우는 도구
"""usage: fill_add3.py <ADD2 evidence folder> <model_check output> <time string>"""
import hashlib, re, sys, os
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.dirname(H); E, M, T = sys.argv[1:]
s = open(H + "/ADD3_template.md", encoding="utf8").read(); r = open(E + "/judge_sweep.txt", encoding="utf8").read(); m = open(M, encoding="utf8").read()
last = [l for l in r.splitlines() if l.startswith("CF_SWEEP ")][-1]; assert last.startswith("CF_SWEEP DIFFERS"), last
g = lambda pat, src=m: re.search(pat, src)
v = dict(TIME=T, FOLDER=os.path.basename(E), LAST=last, BURSTS=g(r"SWEEP bursts (\d+)", r)[1],
         SIM_OLD="의 묶음 여덟 개가 모두 한도 밖(마지막 edge 가 14 ~ 32 clock 어긋남)입니다. -22 tick 뒤 두 개도 한도 밖이고, +22 tick 뒤 두 개는 새로 시작해 한도 안입니다")
far = re.search(r"^far: bursts (\d+), .*?largest \|measured\| ([0-9.]+); out (\d+)$", m, re.M); close = re.search(r"^close: bursts (\d+), .*?max ([0-9.]+) clock.*?largest \|measured\| ([0-9.]+); out (\d+)$", m, re.M)
rf = re.search(r"^far: largest \|d\|/bound registered ([0-9.]+) .*?strict ([0-9.]+)", m, re.M); ex = re.search(r"outside the bound (\d+), explained by the kept estimate (\d+)", m)
assert far[3] == "0" and ex[1] == ex[2], (far[3], ex[1], ex[2])      # the text says every burst outside is explained
v.update(FAR_N=far[1], FAR_MAX=far[2], FAR_OUT=far[3], CLOSE_N=close[1], CLOSE_DIFF=close[2], CLOSE_MAX=close[3], CLOSE_OUT=close[4], FAR_REG=rf[1], FAR_STRICT=rf[2], OUT=ex[1], EXPL=ex[2])
sha = lambda f: hashlib.sha256(open(os.path.join(D, f), "rb").read()).hexdigest()
s = re.sub(r"\{\{sha ([^}]+)\}\}", lambda k: sha(k[1]), s); s = re.sub(r"\{\{(\w+)\}\}", lambda k: str(v[k[1]]), s)
assert "{{" not in s; open(D + "/PREREG_board_clkfollow_ADD3.md", "w", encoding="utf8").write(s); print({k: x for k, x in v.items() if k != "LAST"}); print(last)
