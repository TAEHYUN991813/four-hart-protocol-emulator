# 보드 없이 beside_board.py 를 돌려 보는 가짜 pe_demo: 칩 대신 I2C target 레지스터 모형과 예측 파일의 capture 를 돌려줌(책상 시험 전용)
"""Fake of pe_demo for the desk test of beside_board.py. Only what beside_board.py and
beside_seq.py call is here. Environment:
  FAKE_PRED   prediction_beside_board.json: capture entries come from its runs
  FAKE_FAULT  one of: pads (PADS[15:8] reads 0x01), i2c (every 50th read reply has a wrong
              byte), late (core 0 late flag set at the end), stall (fifo_read times out once)
"""
import json
import os

R_PADS = 0x18
FAULT = os.environ.get("FAKE_FAULT", "")
PRED = json.load(open(os.environ["FAKE_PRED"]))["results"]


class HostTimeout(Exception):
    pass


class Io(object):
    def __init__(self):
        self.pads = 0x000000

    def rd(self, off):
        assert off == R_PADS
        return self.pads | (0x0100 if FAULT == "pads" else 0)


class Pins(object):
    def __init__(self):
        self.io = Io()
        self.calls = []

    def route_can(self, on): self.calls.append(("route_can", on))
    def usb_detach(self, on): self.calls.append(("usb_detach", on))
    def spi_out(self, on): self.calls.append(("spi_out", on))

    def spi_slave(self, on):
        self.calls.append(("spi_slave", on))
        self.io.pads = (self.io.pads & ~0x40000) | (0x40000 if on else 0)

    def uio_drive(self, oe, value):
        self.io.pads = (self.io.pads & ~0xFFFF) | ((oe & 0xFF) << 8) | (value & 0xFF)

    def wait(self, clocks): pass


class FakeChip(object):
    def __init__(self):
        self.p = Pins()
        self.prog = {0: [], 1: []}
        self.run = 0
        self.regs = [0xA5, 0x5A, 0xC3, 0x3C]
        self.ptr = 0
        self.inq, self.outq = {0: [], 1: []}, {0: [], 1: []}
        self.cap = None
        self.reads = 0
        self.ctl = False
        self.stalled = False

    def load(self, words, hart1=0, data=None, harts=1, core=0):
        self.run = 0
        self.prog[core] = list(words)
        if core == 1:
            self.ctl = len(words) == 213
        self._soft()
        if harts:
            self.run = harts

    def _soft(self):
        self.regs, self.ptr = [0xA5, 0x5A, 0xC3, 0x3C], 0
        self.inq, self.outq = {0: [], 1: []}, {0: [], 1: []}
        self.cap = None

    def verify(self, words, core=0):
        return -1 if self.prog[core][:len(words)] == list(words) else 0

    def ctrl(self, v):
        if v & 4:
            self._soft()
        self.run = v & 0x1B
        self._serve()

    def stop(self):
        self.run = 0

    def status_raw(self, n=16, core=0):
        s = [0] * 16
        if self.cap is not None:
            s[0] = 0
            s[7], s[8] = 0x80 | 0x40 | 2, 0
        if core == 0 and FAULT == "late":
            s[3] |= 0x08
        return s

    def fifo_write(self, data, core=0):
        if core == 0:
            return len(data)
        self.inq[1].append(list(data))
        self._serve()
        return len(data)

    def _serve(self):
        """I2C commands wait in the FIFO while hart 2 or hart 3 is stopped (beside_seq pause)."""
        while self.inq[1] and self.run & 24 == 24:
            self._i2c(self.inq[1].pop(0))

    def _i2c(self, d):
        if d[0] == 0x84:
            self.regs[d[2] % 4] = d[3]
            self.ptr = d[2] + 1
            self.outq[1].append(0xA0)
        elif d[0] == 0x85:
            self.reads += 1
            out = [0xA0]
            for i in range(d[1]):
                out.append(self.regs[(self.ptr + i) % 4])
            self.ptr += d[1]
            if FAULT == "i2c" and self.reads % 50 == 0:
                out[2] ^= 1
            self.outq[1] += out

    def fifo_read(self, n, polls=2000, gap=200, core=0):
        if FAULT == "stall" and not self.stalled and self.reads == 7:
            self.stalled = True
            raise HostTimeout("got 0 of %d bytes from the core" % n)
        if len(self.outq[core]) < n:
            raise HostTimeout("got %d of %d bytes" % (len(self.outq[core]), n))
        got, self.outq[core] = self.outq[core][:n], self.outq[core][n:]
        return got

    def cap_cfg(self, mask, prescale=0, deep=False, pre=0, trigger=None):
        self.cfg = (mask, prescale, deep, pre, trigger)

    def cap_arm(self):
        if self.run == 2:
            name = "solo_uart"
        elif self.run == 24:
            name = "solo_i2c"
        else:
            name = "ctl_nop" if self.ctl else "joint"
        e = [list(x) for x in PRED[name]["entries"]]
        # idle fillers up to 512, as the board's capture fills
        self.cap = e + [[e[-1][0], 255]] * (512 - len(e))

    def cap_wait(self, polls=2000, gap=200):
        return None

    def cap_stop(self):
        pass

    def cap_read_deep(self, n, start=0):
        return [tuple(e) for e in self.cap[start:start + n]]


def open_chip(release=True):
    return FakeChip()
