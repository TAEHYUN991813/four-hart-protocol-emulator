# host 라이브러리를 PC 에서 모의 핀 계층으로 검사하는 pytest(모의 bring-up, 결함 대조군, 이미지 최신 여부, ttboard 대역 위의 TTPins)
# SPDX-License-Identifier: Apache-2.0
"""pytest host/test_pehost.py

Quick checks on a PC, without a simulator: the bring-up sequence on the CPython model of
pehost/pins_mock.py, the controls of run_mock.py, the generated images against their
sources, and pins_ttboard.TTPins on a stand-in for the `ttboard` SDK. The stand-in has
only the names TTPins calls, with the behaviour the SDK source shows for them (a ui pin
that reads high when the mode is set stays an input; protocol lines are pulled down
unless a pull-up is set); it checks this repository's code, not the SDK.

The same for pins_stm32.STM32Pins on a stand-in for MicroPython's `machine.Pin` (the
names and the behaviour read in ports/stm32/pin.c and mphalport.h), wired to the model as
the NUCLEO-G474RE is wired to the FPGA build, with the controls: a broken wire, a line
that is missing without the library being told, a host output held by a short.

The check against the RTL is test/test_host_bringup.py.
"""
import os
import subprocess
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_mock  # noqa: E402
from pehost.bringup import FAIL, PASS, SKIP, STEPS, Bringup  # noqa: E402
from pehost.chip import Chip, entry_times, pin_edges, uart_decode  # noqa: E402
from pehost.pins import FaultPins, PartialPins  # noqa: E402
from pehost.pins_mock import MockPins  # noqa: E402


def test_images_are_up_to_date():
    subprocess.run([sys.executable, os.path.join(HERE, "build_images.py"), "--check"], check=True)


def test_bringup_on_model():
    ok, b, mock, pins = run_mock.run(STEPS, out=lambda line: None)
    assert ok
    assert [r[1] for r in b.results] == [SKIP] + [PASS] * (len(STEPS) - 1)


@pytest.mark.parametrize("control", run_mock.CONTROLS, ids=[c[0] for c in run_mock.CONTROLS])
def test_control(control):
    name, pin_args, images, must_fail = control
    _, b, _, _ = run_mock.run(STEPS, out=lambda line: None, images=images() if images else None, **pin_args)
    failed = b.failed()
    assert all(s in failed for s in must_fail), failed
    if must_fail[0] != "id" and "prog" not in name:
        assert set(failed) == set(must_fail), failed


def test_capture_helpers():
    # 0xA3 at 100 clocks per bit, with a filler entry (dt 255, pins unchanged) in the gap
    entries = [(0xFE, 0), (0xFF, 99), (0xFE, 199), (0xFE, 255), (0xFF, 43), (0xFE, 99), (0xFF, 99)]
    assert [t for t, _ in entry_times(entries)] == [0, 100, 300, 556, 600, 700, 800]
    edges = pin_edges(entries, 0, 1)
    assert edges == [(0, 0), (100, 1), (300, 0), (600, 1), (700, 0), (800, 1)]
    assert uart_decode(edges, 100) == ([0xA3], 0)
    assert uart_decode([(0, 0), (960, 1)], 100)[1] == 1  # stop bit low: framing error


# ---------------------------------------------------------------------- ttboard stand-in
class FakeBoard:
    """What pins_ttboard.TTPins calls, over the chip model of MockPins."""

    def __init__(self, dip=0):
        self.mock = MockPins()
        self.dip = dip           # ui pins held high by the board's input switches
        self.ui_out = 0          # ui pins the RP2 drives (set when the mode is chosen)
        self.ui_val = 0
        self.uio_oe = self.uio_val = 0
        self.pull_up = 0
        self.calls = []

    def ui_pins(self):
        return (self.ui_val & self.ui_out) | (self.dip & ~self.ui_out & 0xFF)

    def uio_pins(self):
        self.mock.uio_drive(self.uio_oe, self.uio_val)
        return self.mock.uio()


def install_fake_ttboard(board):
    class Pin:
        def __init__(self, i):
            self.i = i

        @property
        def pull(self):
            return 1 if (board.pull_up >> self.i) & 1 else 2

        @pull.setter
        def pull(self, value):
            board.calls.append(("pull", self.i, value))
            board.pull_up = (board.pull_up & ~(1 << self.i)) | ((1 << self.i) if value == 1 else 0)
            board.mock.pullups(board.pull_up)

    class BoardPins:
        PULL_UP, PULL_DOWN = 1, 2

        def __init__(self):
            for i in range(8):
                setattr(self, "uio%d" % i, Pin(i))

    class Design:
        def enable(self):
            board.calls.append(("enable",))

    class Shuttle:
        tt_um_taehyun9999_protocol_emulator = Design()

    class DemoBoard:
        _one = None

        def __init__(self):
            self.shuttle, self.pins, self._mode = Shuttle(), BoardPins(), 0

        @classmethod
        def get(cls):
            cls._one = cls._one or cls()
            return cls._one

        @property
        def mode(self):
            return self._mode

        @mode.setter
        def mode(self, value):
            board.calls.append(("mode", value))
            self._mode = value
            # begin_asiconboard: a ui pin that reads high now is left as an input
            board.ui_out = ~board.dip & 0xFF if value == 1 else 0

        def clock_project_PWM(self, hz):
            board.calls.append(("clock", hz))
            board.mock.clock(hz)

        def clock_project_stop(self):
            board.mock.clock(0)

        def reset_project(self, active):
            board.mock.reset(active)

    def write_ui(v):
        board.ui_val = v & 0xFF
        board.mock.ui(board.ui_pins())

    def write_uio(v):
        board.uio_val = v & 0xFF

    def write_uio_oe(v):
        board.uio_oe = v & 0xFF
        board.uio_pins()

    platform = types.ModuleType("ttboard.util.platform")
    platform.write_ui_in_byte = write_ui
    platform.read_ui_in_byte = board.ui_pins
    platform.read_uo_out_byte = lambda: board.mock.uo()
    platform.read_uio_byte = board.uio_pins
    platform.write_uio_byte = write_uio
    platform.write_uio_outputenable = write_uio_oe
    mods = {"ttboard": types.ModuleType("ttboard"), "ttboard.util": types.ModuleType("ttboard.util"),
            "ttboard.util.platform": platform, "ttboard.demoboard": types.ModuleType("ttboard.demoboard"),
            "ttboard.mode": types.ModuleType("ttboard.mode"), "ttboard.pins": types.ModuleType("ttboard.pins"),
            "ttboard.pins.pins": types.ModuleType("ttboard.pins.pins")}
    mods["ttboard.demoboard"].DemoBoard = DemoBoard
    mods["ttboard.mode"].RPMode = types.SimpleNamespace(SAFE=0, ASIC_RP_CONTROL=1, ASIC_MANUAL_INPUTS=2)
    mods["ttboard.pins.pins"].Pins = BoardPins
    mods["ttboard.util"].platform = platform
    sys.modules.update(mods)
    sys.modules.pop("pehost.pins_ttboard", None)
    if not hasattr(__import__("time"), "sleep_us"):
        __import__("time").sleep_us = lambda us: board.mock.wait(max(1, us * (board.mock.hz or 0) // 1000000))
    import pehost.pins_ttboard as mod
    return mod


def ttboard_run(dip, steps):
    board = FakeBoard(dip)
    mod = install_fake_ttboard(board)
    pins = mod.TTPins()
    pins.clock(50000000)
    b = Bringup(Chip(pins), out=lambda line: None)
    b.run(steps)
    return board, {r[0]: r[1] for r in b.results}, b


def test_ttpins_on_stand_in():
    board, got, b = ttboard_run(0, STEPS)
    assert got == {s: PASS for s in STEPS}, b.results
    assert board.calls[:3] == [("enable",), ("mode", 1), ("clock", 50000000)]
    assert ("pull", 0, 1) in board.calls and ("pull", 1, 1) in board.calls


def test_ttpins_dip_switch_on_is_reported():
    # ui[4] held high by a switch: the SDK leaves it an input, the board step says so
    board, got, b = ttboard_run(0x10, ("board", "id", "gpio"))
    assert got["board"] == FAIL and "ui[4]" in b.results[0][2], b.results
    assert got["id"] == PASS and got["gpio"] == FAIL, b.results


# ---------------------------------------------------------------------- lines without a wire
J55_ONLY = dict(ui=0x0F, uo=0x07, uio=0x00)


def partial_run(steps, declare=True, **faults):
    pins = PartialPins(MockPins(pulldown=0), declare=declare, **J55_ONLY)
    pins = FaultPins(pins, **faults) if faults else pins
    pins.clock(50000000)
    lines = []
    b = Bringup(Chip(pins), out=lines.append)
    b.run(steps)
    return {r[0]: r[1] for r in b.results}, b, lines


def test_partial_lines_are_skipped():
    got, b, lines = partial_run(STEPS)
    want = {s: PASS for s in STEPS}
    want["board"] = want["uio_in"] = SKIP
    assert got == want, b.results
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio", "uio_out"], b.skipped
    assert sum(1 for line in lines if line.startswith("       skip: ")) == 3, lines
    assert lines[-1] == "bring-up: 14 PASS, 0 FAIL, 2 SKIP; 3 check(s) inside other steps skipped (lines not wired)"


def test_partial_control_not_declared():
    # the same missing wires, the library not told: the steps that use them fail
    got, b, _ = partial_run(("id", "fifo", "gpio", "uio_out", "uio_in", "uart"), declare=False)
    assert got == {"id": PASS, "fifo": PASS, "gpio": FAIL, "uio_out": FAIL, "uio_in": FAIL, "uart": PASS}, b.results
    assert not b.skipped


@pytest.mark.parametrize("fault,want", [
    (dict(stuck_ui=(0x08, 0x08)), FAIL),   # gpi0, wired: seen
    (dict(stuck_uo=(0x04, 0x00)), FAIL),   # gpo0, wired: seen
    (dict(stuck_ui=(0x20, 0x20)), PASS),   # gpi2, no wire: cannot be seen
    (dict(stuck_uo=(0x80, 0x00)), PASS),   # gpo5, no wire: cannot be seen
], ids=["gpi0_stuck_high", "gpo0_stuck_low", "gpi2_unwired", "gpo5_unwired"])
def test_partial_control_wired_lines_still_checked(fault, want):
    got, b, _ = partial_run(("id", "gpio"), **fault)
    assert got == {"id": PASS, "gpio": want}, b.results


# ---------------------------------------------------------------------- machine.Pin stand-in
class FakeNucleo:
    """A NUCLEO-G474RE wired to the FPGA build, over the chip model: what
    pins_stm32.STM32Pins calls of machine.Pin, with the behaviour of the stm32 port
    (value() reads the pin's input register in every mode; value(x) writes the output
    register, which reaches the pin only in Pin.OUT mode; a pull defaults to none).

    cut: host outputs whose wire does not reach the FPGA (the FPGA pin then sits at its
    own pull). short: pins held at a level whatever the Nucleo drives or the chip sends."""

    HOST_OUT = {"D2": 0x01, "D4": 0x02, "D5": 0x04, "D9": 0x08}
    HOST_IN = {"D6": 0x01, "D8": 0x02, "D10": 0x04}
    UIO = ("A0", "A1", "A2", "A3", "A4", "A5", "D11", "D12")
    FPGA_PULL = 0x02  # zcu104_pe_ext.xdc: CS_N pulled up, SCK, MOSI, gpi0 pulled down

    def __init__(self, cut=(), short=None):
        self.mock = MockPins(pulldown=0)   # the FPGA pulls P0..P7 up
        self.mock.clock(50000000)
        self.cut, self.short = set(cut), dict(short or {})
        self.mode, self.pull, self.latch = {}, {}, {}
        self.ui_seen = self.FPGA_PULL
        self.events = []                   # (name, level) for each level change of a host output
        self.pull_calls = []

    def level(self, name):
        """The level at the Nucleo's pin."""
        if name in self.short:
            return self.short[name]
        if self.mode.get(name) == 1:
            return self.latch.get(name, 0)
        if name in self.HOST_IN:
            return 1 if self.mock.uo() & self.HOST_IN[name] else 0
        if name in self.UIO:
            return (self.mock.uio() >> self.UIO.index(name)) & 1
        return 0

    def apply(self, name):
        if name in self.HOST_OUT:
            ui = 0
            for n, bit in self.HOST_OUT.items():
                driven = self.mode.get(n) == 1 and n not in self.cut
                level = self.level(n) if driven else (1 if self.FPGA_PULL & bit else 0)
                ui |= bit if level else 0
            if ui != self.ui_seen:
                self.events.append((name, 1 if ui & self.HOST_OUT[name] else 0))
                self.ui_seen = ui
                self.mock.ui(ui)
        elif name == "D7":
            level = self.level(name) if self.mode.get(name) == 1 else 1
            self.events.append((name, level))
            self.mock.reset(not level)
        elif name in self.UIO:
            oe = value = pulled = 0
            for i, n in enumerate(self.UIO):
                if self.mode.get(n) == 1:
                    oe |= 1 << i
                    value |= self.latch.get(n, 0) << i
                elif self.pull.get(n) == 1:
                    pulled |= 1 << i
            self.mock.pullups(pulled)
            self.mock.uio_drive(oe, value)


def install_fake_machine(monkeypatch, nucleo):
    import time
    names = set(nucleo.HOST_OUT) | set(nucleo.HOST_IN) | set(nucleo.UIO) | {"D7"}

    class Pin:
        IN, OUT, OPEN_DRAIN = 0, 1, 17
        PULL_UP, PULL_DOWN = 1, 2

        def __init__(self, name, mode=None, pull=None):
            if name not in names:
                raise ValueError("Pin(%s) doesn't exist" % name)
            self.name = name
            if mode is not None:
                self.init(mode, pull)

        def init(self, mode, pull=None):
            assert mode in (Pin.IN, Pin.OUT) and pull in (None, Pin.PULL_UP)
            nucleo.mode[self.name], nucleo.pull[self.name] = mode, pull
            if pull is not None:
                nucleo.pull_calls.append((self.name, pull))
            nucleo.apply(self.name)

        def value(self, *args):
            if not args:
                return nucleo.level(self.name)
            nucleo.latch[self.name] = 1 if args[0] else 0
            nucleo.apply(self.name)

    machine = types.ModuleType("machine")
    machine.Pin = Pin
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.delitem(sys.modules, "pehost.pins_stm32", raising=False)
    monkeypatch.setattr(time, "sleep_us", lambda us: nucleo.mock.wait(max(1, us * 50)), raising=False)
    import pehost.pins_stm32 as mod
    return mod


def stm32_run(monkeypatch, steps, uio=False, declare=True, **board):
    nucleo = FakeNucleo(**board)
    mod = install_fake_machine(monkeypatch, nucleo)
    lines = []
    pins = mod.STM32Pins(uio=uio, out=lines.append)
    nucleo.setup_events = list(nucleo.events)
    if not declare:
        pins.UI_MASK = pins.UO_MASK = pins.UIO_MASK = 0xFF
    made = pins.clock(50000000)
    b = Bringup(Chip(pins), out=lines.append)
    b.run(steps)
    return nucleo, pins, {r[0]: r[1] for r in b.results}, b, lines, made


def test_stm32pins_j55_only(monkeypatch):
    nucleo, pins, got, b, lines, made = stm32_run(monkeypatch, STEPS)
    want = {s: PASS for s in STEPS}
    want["uio_in"] = SKIP
    assert got == want, b.results
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio", "uio_out"], b.skipped
    assert made is False and any("clock() does nothing" in line for line in lines)
    # while the pins were set up the chip saw CS_N high, SCK low and no reset
    assert nucleo.setup_events and all(e == ("D7", 1) for e in nucleo.setup_events), nucleo.setup_events
    assert not nucleo.pull_calls and all(n not in nucleo.mode for n in nucleo.UIO)


def test_stm32pins_with_uio(monkeypatch):
    nucleo, pins, got, b, lines, _ = stm32_run(monkeypatch, STEPS, uio=True)
    assert got == {s: PASS for s in STEPS}, b.results
    assert sorted(s for s, _ in b.skipped) == ["gpio", "gpio"], b.skipped
    assert ("A0", 1) in nucleo.pull_calls and ("A1", 1) in nucleo.pull_calls   # step i2c
    assert all(nucleo.mode[n] == 0 and nucleo.pull[n] is None for n in nucleo.UIO)  # released at the end


def test_stm32pins_sck_edge_order(monkeypatch):
    nucleo = FakeNucleo()
    pins = install_fake_machine(monkeypatch, nucleo).STM32Pins(out=lambda line: None)
    del nucleo.events[:]
    pins.ui(0x0D)   # CS_N low, MOSI, gpi0 and SCK high in one call: SCK rises last
    assert nucleo.events[-1] == ("D2", 1) and len(nucleo.events) == 4, nucleo.events
    del nucleo.events[:]
    pins.ui(0x02)   # SCK falls first
    assert nucleo.events[0] == ("D2", 0) and len(nucleo.events) == 4, nucleo.events
    pins.ui(0xF2)   # ui[7:4] have no wire: nothing changes
    assert len(nucleo.events) == 4 and nucleo.ui_seen == 0x02
    assert pins.uio() == 0 and pins.pullups(0x03) is False


STM32_CONTROLS = (
    ("miso_wire_open", dict(short={"D6": 0}), ("board", "id"), {"board": PASS, "id": FAIL}),
    ("sck_wire_open", dict(cut=("D2",)), ("board", "id"), {"board": PASS, "id": FAIL}),
    ("ready_wire_open", dict(short={"D8": 0}), ("id", "fifo"), {"id": PASS, "fifo": FAIL}),
    ("gpi0_wire_open", dict(cut=("D9",)), ("id", "gpio"), {"id": PASS, "gpio": FAIL}),
    ("gpo0_wire_open", dict(short={"D10": 0}), ("id", "gpio"), {"id": PASS, "gpio": FAIL}),
    ("mosi_shorted_low", dict(short={"D5": 0}), ("board",), {"board": FAIL}),
    ("p3_wire_open", dict(short={"A3": 0}, uio=True), ("id", "uio_out"), {"id": PASS, "uio_out": FAIL}),
    ("lines_not_declared", dict(declare=False), ("id", "gpio", "uio_out", "uio_in"),
     {"id": PASS, "gpio": FAIL, "uio_out": FAIL, "uio_in": FAIL}),
)


@pytest.mark.parametrize("control", STM32_CONTROLS, ids=[c[0] for c in STM32_CONTROLS])
def test_stm32pins_control(monkeypatch, control):
    name, args, steps, want = control
    _, _, got, b, _, _ = stm32_run(monkeypatch, steps, **args)
    assert got == want, b.results
    if name == "mosi_shorted_low":
        assert "ui[2]" in b.results[0][2] and "ui[3]" not in b.results[0][2].split("(")[0], b.results
