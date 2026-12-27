# 함께 시뮬레이션 쪽의 pe_demo: 보드의 pe_demo.py 와 같은 이름의 open_chip() 을 주되, 레지스터 블록 대신 dapsim 의 소켓(DAP_HOST)으로 칩에 말함
"""board/dap_board.py runs unchanged with this module instead of the board's own pe_demo.py: the class Chip is the same (host/pehost of the
chip's repository), only the pins are the socket of sim/dapsim.cpp."""
import os
import socket
import sys

sys.path.insert(0, os.environ["PEHOST"])                   # the folder that holds pehost/
from pehost.chip import Chip  # noqa: E402


class SimPins:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.f = self.s.makefile("r")

    def ask(self, line):
        self.s.sendall((line + "\n").encode())
        return self.f.readline().strip()

    def ui(self, value):
        self.ask("U %d" % (value >> 3 & 15))

    def uo(self):
        return int(self.ask("O"))

    def reset(self, active):
        self.ask("R %d" % (0 if active else 1))

    def wait(self, clocks):
        self.ask("W %.2f" % (clocks / 50))

    def nothing(self, *a):
        pass

    route_can = usb_detach = spi_out = spi_slave = uio_drive = nothing


class SimChip(Chip):
    def xfer(self, data, gpi_at=None):
        return list(bytes.fromhex(self.p.ask("X " + bytes(data).hex())))


def open_chip():
    c = SimChip(SimPins(os.environ["DAP_HOST"]))
    c.hard_reset()
    return c
