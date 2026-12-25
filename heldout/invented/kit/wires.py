# 상대 장치 모형과 노드 모형을 칩 없이 맞붙일 때 쓰는 도구: 선 접근(Side)과 노드 뒤의 컴퓨터(Computer)
"""One side of the eight wires of tb_wires.v, and a computer for the node model.

A model written against drive(pin, level or None), line(pin), level(pin) and other(pin) runs unchanged on the chip's
bench, whose Bench object has the same four functions. Computer has the names and the pace of the computer of node.py."""
import cocotb
from cocotb.triggers import Lock, Timer
from cocotb.utils import get_sim_time


def driven(oe, out, pin):
    """What an output drives on a wire: 0, 1 or None."""
    return int(out.value[pin]) if oe.value[pin] == 1 else None


class Stamped(list):
    """A list that keeps in .at the time (us) at which each item came."""

    def __init__(self):
        super().__init__()
        self.at = []

    def __iadd__(self, more):
        more = list(more)
        self.extend(more)
        self.at += [get_sim_time("us")] * len(more)
        return self


class Side:
    def __init__(self, dut, name):          # name "a" = partner, "b" = node
        self.dut, self._oe, self._out = dut, getattr(dut, name + "_oe"), getattr(dut, name + "_out")
        self._others = [getattr(dut, ("b" if name == "a" else "a") + end) for end in ("_oe", "_out")]
        self.oe = self.out = self._oe.value = self._out.value = 0

    def drive(self, pin, level):
        m = 1 << pin
        self.oe = self.oe & ~m if level is None else self.oe | m
        self.out = (self.out & ~m) | (m if level else 0)
        self._oe.value, self._out.value = self.oe, self.out

    def other(self, pin):
        return driven(*self._others, pin)

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)


def start(dut):
    return Side(dut, "a"), Side(dut, "b")


class Computer:
    """out, got, lock, wait_got, wait_sent, stop as the computer of node.py has them: it looks at the two queues of the chip
    every 17 to 25 us and moves what it can; each queue holds four bytes. The node model uses take() and give()."""

    def __init__(self):
        self.out, self.got, self.on, self.lock = [], Stamped(), True, Lock()
        self._in, self._back = [], []                           # the two queues of the chip
        self.task = cocotb.start_soon(self._run())

    # ---- for the node model
    async def take(self):
        """The next byte from the computer; waits for it."""
        while not self._in:
            await Timer(40, "ns")
        return self._in.pop(0)

    async def give(self, data):
        """Hands bytes to the computer; waits while four are waiting already."""
        for b in data:
            while len(self._back) >= 4:
                await Timer(40, "ns")
            self._back.append(b)

    # ---- the link, with the commands that the tests use: 03 or 05 status, 20 byte in, 21 bytes out
    async def raw(self, data):
        await Timer(200 + 2400 * len(data), "ns")
        if data[0] == 0x20:
            assert len(self._in) < 4, "the computer writes into a full queue"
            self._in.append(data[1])
        if data[0] == 0x21:
            n = min(len(data) - 1, len(self._back))
            taken, self._back[:n] = self._back[:n], []
            return [0] + taken + [0] * (len(data) - 1 - n)
        back = [0] * len(data)
        if data[0] == 0x03 and len(data) > 4:
            back[4] = len(self._in) << 4 | len(self._back)
        return back

    async def xfer(self, data):
        async with self.lock:
            return await self.raw(data)

    async def _run(self):
        while self.on:
            async with self.lock:
                counts = (await self.raw([0x03] + [0] * 6))[4]
                if counts & 7:
                    self.got += (await self.raw([0x21] + [0] * (counts & 7)))[1:]
                if self.out and counts >> 4 < 4:
                    await self.raw([0x20, self.out.pop(0)])
            if not counts & 7 and not self.out:
                await Timer(4, "us")

    # ---- for the tests
    async def _until(self, done, timeout_us, what):
        t0 = get_sim_time("us")
        while not done():
            assert get_sim_time("us") - t0 < timeout_us, what()
            await Timer(10, "us")

    async def wait_got(self, n, timeout_us):
        await self._until(lambda: len(self.got) >= n, timeout_us, lambda: f"host got {len(self.got)} of {n} bytes: {self.got}")

    async def wait_sent(self, timeout_us):
        await self._until(lambda: not self.out, timeout_us, lambda: "host bytes not taken")

    async def stop(self):
        self.on = False
        await self.task
