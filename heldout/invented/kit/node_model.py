# 칩 자리에 노드 모형을 세우는 node.py 의 대역: ./run model 이 node.py 대신 씀
"""The two functions of node.py for ./run model: class Node of node_<id>.py speaks in the place of the chip, on the pins
of model_chip.v, and the tests of the chip run on it unchanged. A test that this node cannot pass is wrong before any
program of the chip exists."""
import importlib
import os

from cocotb.triggers import ClockCycles
from test import Bench
from wires import Computer, driven


class ChipSide:
    """drive, line, level and other for the node model, on the pins of the chip."""

    def __init__(self, bench):
        self.bench, self.oe, self.out = bench, 0, 0
        self._put()

    def _put(self):
        chip = self.bench.dut.user_project
        chip.m_oe.value, chip.m_out.value = self.oe, self.out

    def drive(self, pin, level):
        m = 1 << pin
        self.oe = self.oe & ~m if level is None else self.oe | m
        self.out = (self.out & ~m) | (m if level else 0)
        self._put()

    def line(self, pin):
        return self.bench.line(pin)

    def level(self, pin):
        return self.bench.level(pin)

    def other(self, pin):
        return driven(self.bench.dut.ext_oe, self.bench.dut.ext_out, pin)


async def start_node(dut):
    b = Bench(dut)
    b.other = lambda pin: driven(dut.uio_oe, dut.uio_out, pin)
    side = ChipSide(b)
    await b.start()
    pc = Computer()
    b.xfer = pc.raw                         # the tests may use the link of the bench while they hold pc.lock
    importlib.import_module("node_" + os.environ["INV_ID"]).Node(side, pc)
    await ClockCycles(dut.clk, 2500)
    return b, pc


async def end_node(b, pc):
    await pc.stop()
