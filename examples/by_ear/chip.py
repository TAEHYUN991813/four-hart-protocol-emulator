# 시뮬레이션 속 칩 하나를 호스트 SPI 명령만으로 다루는 도구: 프로그램 싣기, 바이트 주고받기, 핀 변화 기록 꺼내기
# SPDX-License-Identifier: Apache-2.0
"""The chip in the simulation of bench/, as a host computer sees it.

Everything goes through the host link and the eight pins; nothing looks inside the circuit.
Times are in ns (float) on the outside and in ps (int) on the pipe to the simulation.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
from peasm import assemble  # noqa: E402

SIM = os.environ.get("BY_EAR_SIM", os.path.join(HERE, "bench", "build", "by_ear_sim"))
CLK_NS = 20


class Record:
    """What the capture of the chip kept of one stretch of time."""

    def __init__(self, entries, trigger, prescale):
        self.entries = entries      # [(pins, dt)], oldest first, as docs/capture.md defines them
        self.trigger = trigger      # index of the first change in entries, None if nothing changed
        self.prescale = prescale    # one tick of dt is 2**prescale clocks of 20 ns
        self.full = len(entries) >= 512   # the memory was full: the end of the message may be missing


class Chip:
    def __init__(self):
        self.p = subprocess.Popen([SIM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.log = []               # every change of the wires so far: (t_ns, levels of P7..P0, pins that the chip drives)

    def ask(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        r = self.p.stdout.readline().rstrip("\n")
        if r.startswith("error"):
            raise ValueError(r)
        return r

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.write("Q\n")
            self.p.stdin.flush()
            self.p.wait()

    # time and wires
    def now(self):
        return int(self.ask("T")) / 1000

    def wait(self, ns):
        """Let ns pass."""
        self.ask(f"R {int(self.ask('T')) + round(ns * 1000)}")

    def until(self, t_ns):
        self.ask(f"R {max(round(t_ns * 1000), int(self.ask('T')))}")

    def device(self, changes):
        """The device on the wires will make these changes: [(t_ns, pin, level)], level 0, 1 or None (lets go)."""
        for t, pin, level in changes:
            self.ask(f"E {round(t * 1000)} {pin} {'z' if level is None else level}")

    def changes(self):
        """The changes of the wires since the last call, also appended to self.log."""
        new = []
        for e in self.ask("L").split():
            t, bus, drv = e.split(":")
            new.append((int(t) / 1000, int(bus, 16), int(drv, 16)))
        self.log += new
        return new

    # host link
    def x(self, *data):
        """One transaction; returns the bytes that came back."""
        return [int(b, 16) for b in self.ask("X " + " ".join(f"{b & 255:02x}" for b in data)).split()]

    def load(self, core0="halt\n", core1="halt\n", harts=0b1111):
        """Stops all harts, loads a program into each core, soft reset, runs the harts of the mask that the programs have.

        Hart 1 starts at the label hart1 of core0, hart 3 at the label hart3 of core1; without the label it stays off.
        Returns the number of words of the two programs."""
        run, sizes = 0, []
        self.x(0x01, 0)
        for text, prog, start, label, first in ((core0, 0x10, 0x02, "hart1", 0), (core1, 0x14, 0x04, "hart3", 2)):
            words, labels = assemble(text)
            sizes.append(len(words))
            self.x(prog, 0, *[b for w in words for b in (w >> 8, w & 255)])
            run |= 1 << first
            if label in labels:
                self.x(start, labels[label] >> 8, labels[label] & 255)
                run |= 2 << first
        self.has = run
        self.run(harts)
        return sizes

    def run(self, harts=0b1111):
        """Soft reset (every pin let go, the queues empty, the programs stay), then runs these harts from their start."""
        run = self.has & harts
        self.x(0x01, 4)
        self.x(0x01, (run & 3) | (run >> 2) << 3)

    def queues(self, core=0):
        """(bytes waiting for the core, bytes waiting for the host, late flags of its two harts). A queue holds 4."""
        c = self.x(0x05 if core else 0x03, *[0] * 4)[4]
        return c >> 4 & 7, c & 7, (c >> 3 & 1) | (c >> 6 & 2)

    def send(self, data, core=0, patience_ns=1e6):
        """Bytes for a core, never more than its queue has room for; gives up if it takes none for patience_ns."""
        data, t0 = list(data), self.now()
        while data:
            room = 4 - self.queues(core)[0]
            if room:
                self.x(0x22 if core else 0x20, *data[:room])
                data, t0 = data[room:], self.now()
            elif self.now() - t0 > patience_ns:
                raise TimeoutError(f"core {core} takes no bytes")

    def read(self, core=0, most=4):
        """The bytes that wait for the host."""
        n = min(self.queues(core)[1], most)
        return self.x(0x23 if core else 0x21, *[0] * n)[1:] if n else []

    def get(self, n, core=0, patience_ns=1e6):
        """n bytes from a core; fewer if none comes for patience_ns."""
        got, t0 = [], self.now()
        while len(got) < n and self.now() - t0 < patience_ns:
            new = self.read(core, n - len(got))
            if new:
                got, t0 = got + new, self.now()
            else:
                self.wait(1000)
        return got

    # capture
    def listen(self, prescale):
        """Arms the capture on all eight pins, one tick = 2**prescale clocks, and waits until it knows the levels at rest."""
        self.x(0x30, 0xFF, 0x30 | prescale)      # deep, 64 entries kept from before the first change
        self.x(0x31)
        self.wait(300 * CLK_NS * 2 ** prescale)

    def heard(self, prescale):
        """Stops the capture and reads what it kept."""
        self.x(0x33)
        s = self.x(0x03, *[0] * 11)
        n, trig = (s[8] & 3) << 8 | s[9], (s[10] & 1) << 8 | s[11] if s[8] & 0x80 else None
        d = self.x(0x32, 0x80, 0, *[0] * (2 * n))[3:]
        return Record([(d[2 * i], d[2 * i + 1]) for i in range(n)], trig, prescale)
