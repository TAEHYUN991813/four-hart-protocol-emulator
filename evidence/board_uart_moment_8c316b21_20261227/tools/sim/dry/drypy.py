#!/usr/bin/env python3
# 마른 시험용 python3: 보드 스크립트를 고치지 않고, /dev/mem 접근과 시간 함수 자리에 시뮬레이터(유닉스 소켓)를 끼워 실행함
"""usage: drypy.py [-B] <script | -c code> [arguments]       in the folder with the copied board files; env DRY_SOCKET: the socket of um_dry
Only pe_demo.Mmio, time.time and time.sleep are replaced. The clock is the simulated one."""
import os
import runpy
import socket
import sys
import time

sys.dont_write_bytecode = True
sys.path[0] = os.getcwd()
import pe_demo  # noqa: E402

s = socket.socket(socket.AF_UNIX)
s.connect(os.environ["DRY_SOCKET"])
f = s.makefile("rw")


def cmd(line):
    f.write(line + "\n")
    f.flush()
    a = f.readline()
    if not a:
        raise RuntimeError("the simulator ended")
    return a.strip()


class SimMmio:
    def __init__(self, base=0, size=0):
        pass

    def rd(self, off):
        return int(cmd("R %x" % off), 16)

    def wr(self, off, value):
        cmd("W %x %x" % (off, value & 0xFFFFFFFF))


pe_demo.Mmio = SimMmio
time.time = lambda: int(cmd("N")) * 20e-9
time.sleep = lambda t: cmd("T %d" % int(t * 50e6))
args = [a for a in sys.argv[1:] if a != "-B"]
if args[0] == "-c":
    exec(compile(args[1], "-c", "exec"), {"__name__": "__main__"})
else:
    sys.argv = args
    runpy.run_path(args[0], run_name="__main__")
