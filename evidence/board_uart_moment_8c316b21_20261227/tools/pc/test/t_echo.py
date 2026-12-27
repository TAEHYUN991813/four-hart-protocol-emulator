# um_echo.py 를 가짜 터미널(pty)에서 시험: 여러 속도 설정, 무작위 묶음으로 보낸 글자가 빠짐없이 그대로 돌아오는지, 끝줄의 글자 셈이 맞는지 (직렬 포트를 열지 않음)
"""usage: t_echo.py            last line T_ECHO PASS or FAIL"""
import os
import pty
import random
import select
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ok_all = True
for baud in (57600, 112941, 921600, 3000000):
    m, s = pty.openpty()
    name = os.ttyname(s)
    p = subprocess.Popen([sys.executable, "-B", os.path.join(HERE, "..", "um_echo.py"), name, str(baud), "--no-counters"], stdout=subprocess.PIPE, universal_newlines=True)
    ready = p.stdout.readline().strip()
    r = random.Random(baud)
    sent, got = bytearray(), bytearray()
    while len(got) < 20000:
        if len(sent) < 20000:
            b = bytes(r.choice((0xFF, 0xFE, 0xFC, 0xF8, 0xF0, 0xE0, 0xC0, 0x80, 0x00, 0x03, 0x04, 0x11, 0x13, 0x0D, 0x0A)) for _ in range(r.randint(1, 200)))
            os.write(m, b); sent += b
        end = time.time() + 1.0
        while len(got) < len(sent):
            if not select.select([m], [], [], max(0, end - time.time()))[0]:
                break
            got += os.read(m, 65536)
        if len(got) < len(sent):
            break
    p.send_signal(signal.SIGTERM)
    last = p.communicate(timeout=5)[0].strip().splitlines()[-1]
    f = dict(x.split("=", 1) for x in last.split()[1:])
    chars = {int(a, 16): int(b) for a, b in (x.split(":") for x in f["chars"].split(","))}
    ok = (ready.startswith("ECHO_READY baud=%d " % baud) and bytes(got) == bytes(sent) and p.returncode == 0 and int(f["in"]) == int(f["out"]) == len(sent)
          and chars == {c: sent.count(c) for c in set(sent)})
    ok_all &= ok
    print("%s %s | %d bytes there and back, %s reads, longest %s" % ("PASS" if ok else "FAIL", ready, len(got), f["reads"], f["longest"]))
    os.close(m); os.close(s)
print("T_ECHO " + ("PASS" if ok_all else "FAIL"))
sys.exit(0 if ok_all else 1)
