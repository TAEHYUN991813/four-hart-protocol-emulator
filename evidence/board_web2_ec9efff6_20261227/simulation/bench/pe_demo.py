# 함께 시뮬레이션 쪽의 pe_demo: 보드의 pe_demo.py 를 그대로 읽어 들이고, 레지스터 블록에 닿는 Mmio 만 websim 의 소켓(WEB_HOST)으로 바꿈
"""board/web_board.py runs unchanged with this module in place of the board's own pe_demo.py (PE_DEMO_REAL is the path of that file)."""
import importlib.util
import os
import socket
import sys

sys.path.insert(0, os.environ["PEHOST"])                   # the folder that holds pehost/
_spec = importlib.util.spec_from_file_location("pe_demo_real", os.environ["PE_DEMO_REAL"])
_real = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_real)


class SockMmio:
    def __init__(self, base=0, size=0):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(os.environ["WEB_HOST"])
        self.f = self.s.makefile("r")

    def ask(self, line):
        self.s.sendall((line + "\n").encode())
        return self.f.readline().strip()

    def rd(self, off):
        return int(self.ask("R %x" % off), 16)

    def wr(self, off, value):
        self.ask("W %x %x" % (off, value & 0xFFFFFFFF))


_real.Mmio = SockMmio
open_chip = _real.open_chip
