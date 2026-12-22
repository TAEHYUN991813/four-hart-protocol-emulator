# 다이오드 없는 4x4 키 행렬의 전기 모델(눌린 키로 이어진 행·열 연결, 튐)로 keypad.pe 의 스캔, debounce, ghost 판정, 사건 보고를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/keypad.pe. Run from a private run directory (docs/keypad.md),
COCOTB_TEST_MODULES=test_keypad; KP_FW selects another firmware file (controls).

The keypad model is the circuit, not the firmware: 16 switches between rows P0..P3 and
columns P4..P7, no diodes, pull-ups on every line (the bench's released lines float
high). A line is low when a pressed switch path connects it to a row that the chip
drives low; so three pressed corners of a rectangle pull the fourth corner's column low
too (ghosting). Contact bounce is a burst of random open/close changes before the key
settles. The scan's settle and row times are measured from the pins. Only the event
format and the data memory addresses come from the firmware header. Results are printed
as 'KP ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("KP_FW", os.path.join(HERE, "..", "firmware", "keypad.pe"))
EVN, EVL, GHST, SCN, STAB = 0, 1, 2, 3, 0x18


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


class Keypad:
    """Switch matrix: pressed[(r, c)]. Recomputes the line levels whenever the chip's
    drive or a switch changes."""

    def __init__(self, b):
        self.b, self.dut = b, b.dut
        self.pressed = set()
        self.oe = []            # (clock, uio_oe) of every change of the chip's drive
        cocotb.start_soon(self._watch())

    def chip_low_rows(self):
        oe, out = int(self.dut.uio_oe.value), int(self.dut.uio_out.value)
        return {r for r in range(4) if (oe >> r) & 1 and not (out >> r) & 1}

    def update(self):
        low = {("r", r) for r in self.chip_low_rows()}
        seen, todo = set(low), list(low)
        while todo:
            kind, n = todo.pop()
            for (r, c) in self.pressed:
                nb = ("c", c) if kind == "r" and r == n else ("r", r) if kind == "c" and c == n else None
                if nb and nb not in seen:
                    seen.add(nb)
                    todo.append(nb)
        driven = self.chip_low_rows()
        for r in range(4):
            if r not in driven:
                self.b.drive(r, 0 if ("r", r) in seen else None)
        for c in range(4):
            self.b.drive(4 + c, 0 if ("c", c) in seen else None)

    async def _watch(self):
        while True:
            await Edge(self.dut.uio_oe)
            self.oe.append((now_clk(), int(self.dut.uio_oe.value)))
            self.update()

    async def set(self, key, down, bounce_us=0, rng=None):
        r, c = key // 4, key % 4
        if bounce_us:
            t = 0
            while t < bounce_us:
                d = rng.uniform(bounce_us / 20, bounce_us / 5)
                (self.pressed.add if rng.random() < 0.5 else self.pressed.discard)((r, c))
                self.update()
                await Timer(round(d * 1e6), unit="ps")
                t += d
        (self.pressed.add if down else self.pressed.discard)((r, c))
        self.update()


async def start(dut, defines):
    b = Bench(dut)
    await b.start()
    kp = Keypad(b)
    rows = [Edges(b, r) for r in range(4)]
    words, _ = await load(b, fw_text(), 1, defines, data={a: 0 for a in list(range(4)) + list(range(0x10, 0x1C))})
    h = Host(b)
    return b, kp, rows, h, len(words)


async def stable(h):
    raw = await h.mem(STAB, 4)
    return {4 * r + c for r in range(4) for c in range(4) if (raw[r] >> c) & 1}


def scan_times(kp):
    """From the chip's drive: shortest and longest time a row is driven low, and the
    scan period (row 0 to row 0), in clocks."""
    ev = kp.oe
    lows = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] & 0x0F]
    r0 = [c for c, v in ev if v & 1]
    per = [b - a for a, b in zip(r0, r0[1:])]
    return min(lows), max(lows), min(per), max(per)


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_keypad_scaled(dut):
    """Scan at 1/10 of the default times (row 100 us, scan 0.4 ms, debounce 5 scans):
    single keys with bounce (corners and middle), two keys at once in different rows and
    columns, three keys on a rectangle's corners (the ghost: no event for the third key
    while all three are down), release of one of them (then the third key's press), all
    released."""
    b, kp, rows, h, nw = await start(dut, {"ROWH": 0x09, "ROWL": 0xC4})
    rng = random.Random(10)
    events = []

    async def act(key, down, want, settle_ms=4):
        n0 = len(h.got)
        await kp.set(key, down, bounce_us=300, rng=rng)
        await Timer(settle_ms, unit="ms")
        got = h.got[n0:]
        events.append(got)
        assert got == want, f"key {key} {'down' if down else 'up'}: events {got} want {want}"

    for k in (0, 5, 10, 15, 3, 12):
        await act(k, True, [k])
        await act(k, False, [0x80 | k])
        assert await stable(h) == set()
    dut._log.info("KP single keys 0, 5, 10, 15, 3, 12 with 300 us of bounce: one press and one release each")
    await act(1, True, [1])
    await act(6, True, [6])          # row 1 col 2: no rectangle with key 1 (row 0 col 1)
    assert await stable(h) == {1, 6}
    g0 = (await h.mem(GHST))[0]
    await act(2, True, [])           # 1, 2, 6: corners of rows 0/1, columns 1/2 -> 5 reads pressed
    g1 = (await h.mem(GHST))[0]
    assert g1 > g0, "ghost scans not counted"
    assert await stable(h) == {1, 6}
    await act(1, False, [0x81, 2])   # rectangle gone: 1 released and 2 pressed, column order
    assert await stable(h) == {2, 6}
    await act(2, False, [0x82])
    await act(6, False, [0x86])
    assert await stable(h) == set()
    await h.stop()
    lo_min, lo_max, per, per_max = scan_times(kp)
    sc = (await mem(b, SCN))[0]
    assert (await mem(b, EVL))[0] == 0
    assert await late(b) == (0, 0)
    dut._log.info(f"KP two keys (1, 6) reported, third key 2 on the rectangle held back for {g1 - g0} ghost scans "
                  f"and reported with the release of 1; a row is driven low {lo_min}..{lo_max} clocks, scan period "
                  f"{per}..{per_max} clocks ({per / 50:.1f} us), {sc} scans; words {nw}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_keypad_realtime(dut):
    """Default times (row 1 ms, scan 4 ms, debounce 5 scans): one key with 5 ms of bounce;
    the press event comes 5 to 6 scans after the bounce ends, once."""
    b, kp, rows, h, _ = await start(dut, {})
    rng = random.Random(11)
    await Timer(10, unit="ms")
    await kp.set(9, True, bounce_us=5000, rng=rng)
    t0 = now_clk()
    while not h.got:
        await Timer(100, unit="us")
        assert now_clk() - t0 < 50 * 50000
    dt = (now_clk() - t0) / 50000
    await Timer(30, unit="ms")
    assert h.got == [9]
    await kp.set(9, False, bounce_us=5000, rng=rng)
    await Timer(40, unit="ms")
    assert h.got == [9, 0x89]
    await h.stop()
    lo_min, lo_max, per, per_max = scan_times(kp)
    assert 14 <= dt <= 26, f"press reported {dt} ms after the bounce"
    dut._log.info(f"KP realtime: key 9 with 5 ms of bounce reported once, {dt:.1f} ms after the bounce ended; "
                  f"a row is driven low {lo_min}..{lo_max} clocks ({lo_min / 50:.2f} us), scan period {per}..{per_max} "
                  f"clocks ({per / 50000:.3f} ms)")
