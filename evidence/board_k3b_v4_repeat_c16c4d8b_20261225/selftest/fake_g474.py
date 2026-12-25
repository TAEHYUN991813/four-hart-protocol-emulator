# 반복 시험 도구의 자가 시험용 가짜 G474: 12-24 오전의 실제 기록(vcp.txt)을 명령마다 되돌려주고, 정한 번호에 결함을 넣음
# 사용: fake_g474.py <pty 이름을 쓸 파일> [번호=결함 ...]   결함: lo(결과의 lo 를 바꿈) diff(반복 읽기 하나가 다름) drop(판정 줄 셋이 빠짐) mute(답이 없음) round(칩의 판정 한 비트가 호스트와 다름)
import os, pty, re, sys, tty
E = "<work>/40_BOARD_EVIDENCE_20261119/k3b_v4_c16c4d8b_20261224_1119/run_main/vcp.txt"
part, cur = {}, None
for l in open(E):
    if l.startswith("# "):
        cur = len(part); part[cur] = []
    else:
        part[cur].append(l.rstrip("\n"))
blk = {k: [l for l in v if l.startswith("AUTO2")] for k, v in part.items()}
runs = {("6", True): blk[5], ("7", True): blk[7], ("6", "F"): blk[3]}
fault = {int(a.split("=")[0]): a.split("=")[1] for a in sys.argv[2:]}
m, s = pty.openpty(); tty.setraw(m); tty.setraw(s)
open(sys.argv[1], "w").write(os.ttyname(s))
n, flip, armed, pend = 0, None, False, b""
while True:
    pend += os.read(m, 64)
    while pend:
        c = chr(pend[0])
        if c == "F":
            if len(pend) < 3:
                break
            flip = int(pend[1:3]); pend = pend[3:]; os.write(m, b"FLIP round %02d armed\r\n" % flip); continue
        pend = pend[1:]
        if c == "R":
            armed = True; os.write(m, b"REPEAT armed\r\n"); continue
        if c not in "67":
            continue
        t = list(runs[(c, "F" if flip is not None else True)]); f = fault.get(n); n += 1
        if f == "lo":
            t = [re.sub(r"(RESULT: (?:[0-9a-f]{2} ){7})([0-9a-f]{2})", lambda x: x.group(1) + "%02x" % (int(x.group(2), 16) ^ 2), l) for l in t]
        if f == "round":
            t = [re.sub(r"(RESULT: 00 [0-9a-f]{2} )([0-9a-f]{2})", lambda x: x.group(1) + "%02x" % (int(x.group(2), 16) ^ 0x10), l) for l in t]
        if f == "diff":
            t = [l.replace("diff=0", "diff=1") for l in t] + ["AUTO2 BR%s REPEAT first diff at 512: 00 00 fc 0f 00 f0 7f e8 0f ff" % c]
        if f == "drop":
            t = t[:7] + t[10:]
        if f != "mute":
            os.write(m, "".join(l + "\r\n" for l in t).encode())
        flip, armed = None, False
