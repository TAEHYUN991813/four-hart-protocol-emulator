# 보드 스크립트를 고치지 않고 시뮬레이션에 붙이는 층: /dev/mem 접근과 시간 함수를 Verilator 시험대의 파이프 명령으로 바꿈
"""The board scripts run as they are. Only pe_demo.Mmio, time.time and time.sleep are replaced (the clock is the simulated one)."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
R = "<work>"
sys.dont_write_bytecode = True
for p in (os.path.join(HERE, "..", "board"), R + "/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset", R + "/07_WT/v4_pelper_20261222/host"):
    sys.path.insert(0, os.path.abspath(p))


class Sim:
    def __init__(self, exe, *plus):
        self.p = subprocess.Popen([exe] + list(plus), stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True, bufsize=1)

    def cmd(self, s):
        self.p.stdin.write(s + "\n"); self.p.stdin.flush()
        a = self.p.stdout.readline()
        if not a:
            raise RuntimeError("the simulator ended")
        return a.strip()

    def close(self):
        self.p.stdin.write("Q\n"); self.p.stdin.close(); self.p.wait()


class SimMmio:
    sim = None

    def __init__(self, base=0, size=0):
        pass

    def rd(self, off):
        return int(self.sim.cmd("R %x" % off), 16)

    def wr(self, off, value):
        self.sim.cmd("W %x %x" % (off, value & 0xFFFFFFFF))


def attach(sim):
    import pe_demo
    SimMmio.sim = sim
    pe_demo.Mmio = SimMmio
    time.time = lambda: int(sim.cmd("N")) * 20e-9
    time.sleep = lambda s: sim.cmd("T %d" % int(s * 50e6))
