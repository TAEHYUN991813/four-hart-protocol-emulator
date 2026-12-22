# RTL 없이 모델만 돌릴 때 핀 토글과 호스트 FIFO 송수신을 흉내 내는 자극 발생기
"""Stimulus for runs of the model alone (no RTL): toggles the ext pins and ui[7:3] and
plays a host that offers bytes to the input FIFO and pops the output FIFO, at the rates in
Program.stim. Used to check that generated programs end (see docs/iss.md). The
differential test does not use it: there the host is the real SPI link of the RTL and the
model gets the host events the RTL saw.
"""
import random


class SoftEnv:
    def __init__(self, prog, seed=None):
        self.rng = random.Random(prog.seed if seed is None else seed)
        self.p = prog.stim
        self.ext_oe = prog.ext_pins
        self.ext_out = self.rng.randrange(256) & prog.ext_pins
        self.ui = self.rng.randrange(32)
        self.push_wait = self.read_wait = 0

    def __call__(self, m):
        r, p = self.rng, self.p
        for pin in range(8):
            if self.ext_oe >> pin & 1 and r.random() < p["ext_toggle"][pin]:
                self.ext_out ^= 1 << pin
        if r.random() < p["gpi_toggle"]:
            self.ui ^= 1 << r.randrange(5)
        kw = {"ext_out": self.ext_out, "ext_oe": self.ext_oe, "gpi": self.ui}
        # The SPI host needs about 80 clocks per byte, so a push or pop at most that often.
        if self.push_wait > 0:
            self.push_wait -= 1
        else:
            kw["host_push"] = r.randrange(256)
            self.push_wait = 80 + r.randrange(p["push_gap"] + 1)
        if self.read_wait > 0:
            self.read_wait -= 1
        elif m.out_fifo:
            kw["host_pop"] = True
            self.read_wait = 80 + r.randrange(p["read_gap"] + 1)
        return kw
