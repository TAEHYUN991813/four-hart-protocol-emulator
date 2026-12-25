#!/usr/bin/env python3
# 호스트의 비트 길이와 읽는 순간을 봉인해 숨기고, 칩의 RTL 이 시뮬레이션에서 두 값을 찾게 한 뒤 봉인을 열어 견주는 시연
"""Hide two numbers from the chip and let it find them. RTL simulation, no hardware.

  python3 tools/sealed_demo.py                        the script picks the numbers and tells you only their seal
  python3 tools/sealed_demo.py --bit 1250 --read 700  you pick them (ns)

An SPI host sends one bit every BIT ns and reads the chip's reply READ ns after its clock falls. Both
numbers go to the simulated host only (the environment of the simulator, class Host below). The chip
runs fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe, the program of the board measurement: it
moves its reply in steps of one clock (20 ns), the host writes back what it read, and the chip keeps
the first and the last step that were read right. The answer is computed from these two steps and
two fixed delays of the simulation (DELAY, the mean of 24 other settings).

Needs what the main test needs (test/requirements.txt and Icarus Verilog).
"""
import argparse
import hashlib
import os
import random
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLOCK = 20.0                # ns, one clock of the chip
DELAY = (0.97, -0.77)       # clocks, of the first and of the last step


def limits(bit):
    """the READ values whose whole range lies inside the 64 steps to each side that the program tries"""
    return max(340.0, bit - 1180.0), min(bit - 110.0, 1280.0)


def answer(first, last):
    """(BIT, READ) in ns: the last step follows READ, the first step follows READ - BIT"""
    a, b = (first - DELAY[0]) * CLOCK, (last - DELAY[1]) * CLOCK
    return b - a, b


def seal(bit, read, salt):
    return hashlib.sha256(f"bit {bit} read {read} salt {salt}".encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Hide two numbers from the chip and let it find them (RTL simulation).")
    ap.add_argument("--bit", type=int, help="length of one bit of the host, ns (900 to 1700)")
    ap.add_argument("--read", type=int, help="when the host reads the reply, ns after its clock falls")
    a = ap.parse_args()
    rng = random.SystemRandom()
    bit = a.bit if a.bit is not None else rng.randrange(900, 1701)
    if not 900 <= bit <= 1700:
        ap.error("--bit must be 900 to 1700")
    lo, hi = limits(bit)
    read = a.read if a.read is not None else rng.randrange(int(lo), int(hi) + 1)
    if not lo <= read <= hi:
        ap.error(f"with --bit {bit}, --read must be {lo:.0f} to {hi:.0f}")
    salt = f"{rng.getrandbits(96):024x}"
    print("The host has two numbers: how long its bit is, and when it reads the chip's reply.")
    print("Their seal (SHA-256):", seal(bit, read, salt))
    print("The chip now answers this host 48 times, moving its reply. This takes a few minutes ...", flush=True)
    env = dict(os.environ, SEALED_DEMO=f"{bit},{read}",
               PYTHONPATH=os.pathsep.join([os.path.join(ROOT, "tools"), os.environ.get("PYTHONPATH", "")]))
    p = subprocess.run(["make", "-B", "-f", "Makefile", "NODUMP=1", "COCOTB_TEST_MODULES=sealed_demo"], cwd=os.path.join(ROOT, "test"), env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    m = re.search(r"SEALED first (-?\d+) last (-?\d+) map ([.#]{32})", p.stdout)
    if not m:
        sys.exit(p.stdout[-2000:] + "\nThe simulation gave no answer; its last lines are above.")
    first, last = int(m.group(1)), int(m.group(2))
    b, r = answer(first, last)
    print(f"\nReply moved from 64 steps early to 60 steps late, 4 steps at a time (# = the host read it right):\n  {m.group(3)}")
    print(f"Then one step at a time at both ends: read right from step {first} to step {last}.\n")
    print(f"The chip's answer:   a bit lasts {b:5.0f} ns, the host reads {r:5.0f} ns after its clock falls")
    print(f"The seal, opened:    a bit lasts {bit:5d} ns, the host reads {read:5d} ns after its clock falls")
    print(f"Off by {abs(b - bit):.0f} ns and {abs(r - read):.0f} ns (one step is 20 ns).")
    print(f"To check the seal:   echo -n 'bit {bit} read {read} salt {salt}' | sha256sum")
    return 0 if abs(b - bit) <= 2.5 * CLOCK and abs(r - read) <= 2.5 * CLOCK else 1


if __name__ != "__main__" and "SEALED_DEMO" in os.environ:   # cocotb imports this file inside the simulator
    import cocotb
    from cocotb.triggers import ClockCycles, Timer
    sys.path[:0] = [os.path.join(ROOT, "test"), os.path.join(ROOT, "tools")]
    from test import Bench
    MOSI, MISO, SCK, CS = 0, 1, 2, 3
    DATA = [0xA5, 0x5A, 0xC3, 0x3C]     # the four bytes that the program sends and expects back

    class Host:
        """SPI host, mode 0: the clock falls, rises half a bit later, and the reply is read READ ns after the fall"""
        def __init__(self, bench):
            self.b = bench
            self.bit, self.read = (float(x) for x in os.environ["SEALED_DEMO"].split(","))

        async def transfer(self, data):
            bits = [(byte >> k) & 1 for byte in data for k in range(7, -1, -1)]
            got, events = [0] * len(bits), []
            for i in range(len(bits)):
                t = i * self.bit
                events += [(t + self.bit / 2, 1, "rise", i), (t + self.read, 0, "read", i), (t + self.bit, 2, "fall", i)]
                if i:
                    events.append((t + 45, 3, "mosi", i))
            self.b.drive(MOSI, bits[0])
            self.b.drive(CS, 0)
            await Timer(3, unit="us")
            now = 0
            for t, _, what, i in sorted(events):
                ps = round(t * 1000)
                if ps > now:
                    await Timer(ps - now, unit="ps")
                    now = ps
                if what == "read":
                    got[i] = self.b.level(MISO)
                elif what == "mosi":
                    self.b.drive(MOSI, bits[i])
                else:
                    self.b.drive(SCK, 1 if what == "rise" else 0)
            await Timer(1500, unit="ns")
            self.b.drive(CS, 1)
            return [int("".join(map(str, got[8 * k:8 * k + 8])), 2) for k in range(len(bits) // 8)]

    @cocotb.test(timeout_time=100, timeout_unit="ms")
    async def sealed_demo(dut):
        b = Bench(dut)
        await b.start()
        for pin, v in ((CS, 1), (SCK, 0), (MOSI, 0)):
            b.drive(pin, v)
        with open(os.path.join(ROOT, "fpga", "zcu104_demo", "pel_auto", "spi_device_pel_auto2.pe"), encoding="utf8") as f:
            program = f.read()
        await b.xfer([0x01, 0])
        await b.run_program(text=program)
        await ClockCycles(dut.clk, 100)
        host = Host(b)
        await Timer(600, unit="us")
        await host.transfer([0x80, 0, 0, 0, 0])             # the chip learns the host's clock
        await Timer(20, unit="us")
        for _ in range(48):
            got = (await host.transfer([0x80, 0, 0, 0, 0]))[1:]
            await Timer(8, unit="us")
            await host.transfer([0x00] + got)               # the host writes back what it read
            await Timer(8, unit="us")
        r = await host.transfer([0x80] + [0] * 9)           # six bytes of the map, the first step, the last step, the middle
        first, last = (v - 256 if v > 127 else v for v in r[7:9])
        dots = "".join(".#"[r[1 + k // 8] >> (k % 8) & 1] for k in range(32))
        dut._log.info(f"SEALED first {first} last {last} map {dots}")

if __name__ == "__main__":
    sys.exit(main())
