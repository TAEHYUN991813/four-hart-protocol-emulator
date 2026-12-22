# 같은 펌웨어를 hart 0 과 hart 1 에서 따로 돌려 핀 trace, 출력 FIFO, data memory 가 한 clock 이동만 빼고 같은지 보는 hart 대칭성 시험
# SPDX-License-Identifier: Apache-2.0
"""Hart swap symmetry (docs/verification.md, section 2).

The two harts share one set of next-state logic and differ only in the clock they own
(`slot`) and in their start address (hart 0 at word 0, hart 1 at START1). So a program run
by hart 1 alone must do at the pins exactly what it does when hart 0 runs it alone, one
clock later or earlier, and nothing else may differ.

Each test runs one firmware twice, from a chip reset each time, with the same host
transfers except the run bits of the last CTRL byte:

  run A: PROG_W of the program at word 0, START1 = 0, soft reset, FIFO_W of the input
         bytes, CTRL run = 1 (hart 0 starts at word 0)
  run B: the same, CTRL run = 2 (hart 1 starts at START1 = 0, the same words)

No line is driven by the test: every pin the chip does not drive floats high, so the input
the firmware sees depends only on its own outputs, and no host transfer happens while it
runs. After WINDOW clocks the harts are stopped (CTRL run = 0) and the host reads the out
FIFO, STATUS and the 128 data memory bytes (DATA_R of addresses 0x00 to 0xFF).

Judged: every change of uio_oe, uio_out and uo_out[7:1] (time in clocks from the end of
the run transfer) in run B equals the same change in run A moved by one constant d with
|d| = 1 clock, the out FIFO bytes are equal, the data memory is equal, and the late flag
of the running hart (STATUS byte 3 bit 3 for hart 0, bit 7 for hart 1) is equal. Changes
in the last MARGIN clocks of the window are left out, since a move of one clock can push
one across the end. A firmware that changes no pin and writes nothing fails as vacuous.

The controls are RTL copies that break one hart only (test/controls_symmetry.sh): hart 1
reads hart 0's timer period, Z flag or CRC register. Each must fail here.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

MARGIN = 4  # clocks at the end of the window left out of the comparison


async def reset(b):
    """Chip reset, as Bench.start() does it, with the clock already running."""
    dut = b.dut
    b.ui, b.oe, b.out = 0b00000010, 0, 0
    dut.ui_in.value = b.ui
    dut.ext_oe.value = 0
    dut.ext_out.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


def now_clock():
    return round(cocotb.utils.get_sim_time("ps") / CLK_PS)


async def watch(sig, name, mask, log):
    while True:
        await Edge(sig)
        v = str(sig.value)
        if "x" not in v.lower() and "z" not in v.lower():
            v = int(v, 2) & mask
        log.append((now_clock(), name, v))


async def one_run(b, words, fifo, harts, window):
    """Load, start one hart, record the pins for `window` clocks. Returns the record."""
    dut = b.dut
    await reset(b)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, 0])           # START1 = 0: hart 1 runs the same words as hart 0
    await b.xfer([0x01, 4])           # soft reset
    for x in fifo:                    # input bytes, before the hart starts (4 at most)
        await b.xfer([0x20, x])
    sigs = {"oe": (dut.uio_oe, 0xFF), "out": (dut.uio_out, 0xFF), "uo": (dut.uo_out, 0xFE)}
    # Time 0 is the start of the run transfer: the hart starts inside it.
    t0 = now_clock()
    last = {n: int(s.value) & m for n, (s, m) in sigs.items()}
    log = []
    tasks = [cocotb.start_soon(watch(s, n, m, log)) for n, (s, m) in sigs.items()]
    await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, window - (now_clock() - t0))
    await b.xfer([0x01, 0])           # stop the hart
    for t in tasks:
        t.cancel()
    # Changes in the last MARGIN clocks of the window are left out. uo_out bit 0 (MISO,
    # the host's own line) is masked out, so its changes repeat the last value and drop.
    events = []
    for t, name, v in log:
        if t - t0 <= window - MARGIN and last[name] != v:
            events.append((t - t0, name, v))
        last[name] = v
    st = await b.status()
    fifo_out = []
    while (count := (await b.status())[3] & 7):
        fifo_out += (await b.xfer([0x21] + [0] * count))[1:]
    # DATA_R of addresses 0x00 to 0xFF: the 128 data memory bytes at 0x00..0x1F and
    # 0xA0..0xFF (the frame buffer addresses in between read as 0).
    dmem = (await b.xfer([0x13, 0] + [0] * 256))[2:]
    late = (st[3] >> (3 if harts == 1 else 7)) & 1
    return {"events": events, "fifo": fifo_out, "dmem": dmem, "late": late}


async def symmetric(dut, fw, fifo=(), defines=None, window=4000, min_events=4):
    b = Bench(dut)
    await b.start()
    with open(os.path.join(HERE, "..", "firmware", fw), encoding="utf8") as f:
        words, _ = assemble(f.read(), defines)
    a = await one_run(b, words, list(fifo), 1, window)
    c = await one_run(b, words, list(fifo), 2, window)
    ea, eb = a["events"], c["events"]
    dut._log.info(f"SYM {fw}: hart 0 {len(ea)} pin changes, hart 1 {len(eb)}, "
                  f"fifo {[hex(x) for x in a['fifo']]} / {[hex(x) for x in c['fifo']]}, "
                  f"late {a['late']} / {c['late']}")
    assert len(ea) >= min_events or a["fifo"], f"{fw}: vacuous run (no pin change, no output)"
    assert ea and eb, f"{fw}: one run changed no pin ({len(ea)}, {len(eb)})"
    d = eb[0][0] - ea[0][0]
    dut._log.info(f"SYM {fw}: shift d = {d} clock(s), first change at {ea[0][0]}")
    assert abs(d) == 1, f"{fw}: first pin change moved by {d} clocks, not one"
    # Compare in hart 0's time: a hart 1 change at t is a hart 0 change at t - d. Both runs
    # recorded every change up to window - MARGIN, so up to lim both lists are complete.
    lim = window - MARGIN - 1
    sa = [(t, n, v) for t, n, v in ea if t <= lim]
    sb = [(t - d, n, v) for t, n, v in eb if t - d <= lim]
    if sa != sb:
        k = next(i for i, (x, y) in enumerate(zip(sa + [None], sb + [None])) if x != y)
        raise AssertionError(f"{fw}: pin traces differ at change {k}: hart 0 "
                             f"{sa[k] if k < len(sa) else None}, hart 1 moved by {-d} "
                             f"{sb[k] if k < len(sb) else None}")
    assert a["fifo"] == c["fifo"], f"{fw}: out FIFO {a['fifo']} vs {c['fifo']}"
    assert a["dmem"] == c["dmem"], f"{fw}: data memory differs"
    assert a["late"] == c["late"], f"{fw}: late flag {a['late']} vs {c['late']}"
    dut._log.info(f"SYM {fw}: PASS, {len(sa)} pin changes equal after a move of {d}")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_uart(dut):
    """UART 8N1 transmitter (uart.pe hart 0 part), four bytes from the FIFO."""
    await symmetric(dut, "uart.pe", [0x55, 0xA3, 0x00, 0xFF], window=5000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_spi_master(dut):
    """SPI master mode 0, three bytes out, MISO floats high."""
    await symmetric(dut, "spi_master.pe", [3, 0x12, 0xFE, 0x70], window=3000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_i2c_master(dut):
    """I2C master write to 0x42; no target, so the address is not acknowledged."""
    await symmetric(dut, "i2c_master.pe", [0x42 << 1, 1, 0x5A], window=4000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_ws2812(dut):
    """WS2812B one LED (G, R, B) through the frame buffer, latch time and answer."""
    await symmetric(dut, "ws2812.pe", [3, 0x12, 0x34, 0x56], window=17000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_jtag_idcode(dut):
    """JTAG TAP reset and IDCODE read (TDO floats high)."""
    await symmetric(dut, "jtag_idcode.pe", window=5000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_swd_host(dut):
    """SWD line reset, JTAG-to-SWD, DPIDR read with no target (ACK 7)."""
    await symmetric(dut, "swd_host.pe", window=12000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_dshot(dut):
    """DShot600 frame for value 0x5A3 (throttle with telemetry bit)."""
    await symmetric(dut, "dshot.pe", [0x05, 0xA3], window=2500)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_usb_ls(dut):
    """USB low-speed ACK handshake packet (SYNC, PID, EOP)."""
    await symmetric(dut, "usb_ls.pe", [1, 0xD2], window=3000)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_sym_onewire(dut):
    """1-Wire reset with no device, then one byte (Skip ROM) written."""
    await symmetric(dut, "onewire.pe", [0x01, 0x02, 0x01, 0xCC], window=90000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_wiegand(dut):
    """Wiegand 26-bit reader message, short pulses (PW 1 us, period 4 us), CRC as parity."""
    await symmetric(dut, "wiegand.pe", [3, 0x12, 0x34, 0x56],
                    defines={"PW": 25, "PER": 4, "GAP": 3}, window=8000)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sym_crc(dut):
    """CRC-16/CCITT of "123" with the crc instruction; no pin, two bytes out."""
    await symmetric(dut, "crc.pe", [3, 0x31, 0x32, 0x33], window=1000, min_events=1)
