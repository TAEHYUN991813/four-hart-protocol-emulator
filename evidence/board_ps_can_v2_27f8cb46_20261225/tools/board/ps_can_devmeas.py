#!/usr/bin/env python3
# CAN v2 개발 측정(도장 전, 칩·버스 없음): CAN0 를 내부 loopback 모드로 ps_can_bm 에 올려 125·250 kbit/s 에서 프레임 10 개씩 보내고 받으며, 보드에서 aarch64 프로그램·비트 타이밍이 도는지 보는 스크립트(zcu_exec mmio 로 root 실행)
"""usage: python3 ps_can_devmeas.py <can0_ref Hz> <out file>
First access: one ps_can_bm start in a child with a 5 s timeout (CfgInitialize, loopback, quit). Then per rate:
10 frames (even: standard, odd: extended IDs, 0..8 bytes), each sent and received back in loopback mode
(XCANPS_MODE_LOOPBACK: no bus, no chip), then SR / ECR."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ps_can_board as v1                           # noqa: E402  frames() only
BM = os.path.join(HERE, "ps_can_bm")


def main(ref, out):
    f = open(out, "a")
    w = lambda s: (f.write(s + "\n"), f.flush(), print(s, flush=True))  # noqa: E731
    try:
        r = subprocess.run([BM, str(ref), "125", "loopback"], input="status\nquit\n", stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, timeout=5)
        w("CANDEV first access rc %d: %s" % (r.returncode, " | ".join(r.stdout.strip().splitlines())))
        if r.returncode != 0 or "BM_INIT OK" not in r.stdout:
            w("CANDEV_STOP first access failed")
            return 3
    except subprocess.TimeoutExpired:
        w("CANDEV_STOP first access timed out")
        return 3
    for kb in (125, 250):
        cmds, want = [], []
        for ident, ide, data in v1.frames(10, kb):
            cmds += ["send %x %d %s" % (ident, ide, bytes(data).hex()), "recv 200"]
            want.append((ident, ide, data))
        cmds += ["status", "quit"]
        r = subprocess.run([BM, str(ref), str(kb), "loopback"], input="\n".join(cmds) + "\n", stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, timeout=20)
        lines = r.stdout.strip().splitlines()
        f.write("\n".join("CANDEV raw %d: %s" % (kb, l) for l in lines) + "\n")
        sent = [l for l in lines if l.startswith("BM_SENT")]
        got = []
        for l in lines:
            if l.startswith("BM_RECV") and not l.startswith("BM_RECV none"):
                p = l.split()
                got.append((int(p[1], 16), int(p[2]), list(bytes.fromhex(p[4])) if len(p) > 4 else []))
        right = sum(1 for a, b in zip(got, want) if a == b)
        st = [l for l in lines if l.startswith("BM_STATUS")]
        w("CANDEV %d kbit/s loopback: init '%s'; sent ok %d/10; received right %d/10; last status %s; rc %d" % (
            kb, lines[0] if lines else "", sum(1 for l in sent if l.split()[1] == "ok"), right, st[-1] if st else "-", r.returncode))
    w("CANDEV_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), sys.argv[2]))
