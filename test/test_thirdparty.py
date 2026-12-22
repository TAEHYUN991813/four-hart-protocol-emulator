# 공개 cocotb 확장(cocotbext-uart, cocotbext-spi, cocotbext-i2c)의 장치 모델을 상대로 UART, SPI, I2C 펌웨어를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Third-party device models as the other side of the bus (docs/thirdparty.md).

The models come from PyPI and are not copied into this repository:
  cocotbext-uart 0.1.4 (UartSource, UartSink), cocotbext-i2c 0.1.2 (I2cMemory, I2cMaster),
  cocotbext-spi 0.6.2 (SpiMaster, SpiSlaveLoopback). Install them into a virtual environment
  with `pip install -r requirements-thirdparty.txt` and run this module with that
  environment first in PATH: make -B COCOTB_TEST_MODULES=test_thirdparty NODUMP=1

Nothing here decodes a protocol: the test hands bytes to the firmware or to the model and
compares what arrives on the other side. The only glue is `Pin`, which lets a model that
writes `signal.value` drive a line of test/tb.v (the bench drives lines through the
ext_out / ext_oe vectors; the bus level is read from the wire pN).

Every positive test has a control with a planted fault that the same model must reject.
"""
import os
import random
import sys
from types import SimpleNamespace

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import late_only_by_wait, no_late_at_end

try:
    from cocotbext.i2c import I2cMaster, I2cMemory
    from cocotbext.spi import SpiBus, SpiConfig, SpiMaster
    from cocotbext.spi.devices.generic import SpiSlaveLoopback
    from cocotbext.uart import UartSink, UartSource
    HAVE = True
except ImportError as e:   # the models are optional: without them every test is skipped
    HAVE, I2cMemory = False, object
    cocotb.log.warning(f"3P SKIPPED: {e}; pip install -r requirements-thirdparty.txt")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench  # noqa: E402
from fw_host import Edges, late  # noqa: E402

FW = os.path.join(HERE, "..", "firmware")


def fw_text(name):
    with open(os.path.join(FW, name), encoding="utf8") as f:
        return f.read()


def planted(text, old, new, count=1):
    """The firmware with one planted fault; the text to replace must be there."""
    assert text.count(old) >= count, f"{old!r} not in the firmware"
    return text.replace(old, new)


class Pin:
    """One protocol line as the signal a third-party model writes. Reads, edges and the
    path come from the bus wire of tb.v; a write drives the test side of the line.
    open_drain: writing 1 releases the line (the pull-up of tb.v makes it high)."""

    def __init__(self, bench, pin, open_drain=False):
        self._b, self._pin, self._od = bench, pin, open_drain
        self._h = bench.line(pin)

    @property
    def value(self):
        return self._h.value

    @value.setter
    def value(self, v):
        v = int(bool(v))
        self._b.drive(self._pin, None if self._od and v else v)

    def setimmediatevalue(self, v):
        self.value = v

    def __getattr__(self, name):   # _path, value_change, ...
        return getattr(self._h, name)


# ------------------------------------------------------------------------------- UART
async def uart_both_ways(dut, baud, defines=None, text=None, n=12, seed=1):
    """uart.pe: hart 0 sends host bytes on P0, hart 1 passes bytes from P1 to the host.
    A UartSink receives P0 and a UartSource drives P1, both at `baud`. The host FIFOs hold
    four bytes, so the source sends four at a time; the first four arrive while hart 0 is
    sending. Returns (bench, sent to the line, sink got, source sent, host got)."""
    b = Bench(dut)
    await b.start()
    sink = UartSink(b.line(0), baud=baud, bits=8)
    source = UartSource(Pin(b, 1), baud=baud, bits=8)
    await ClockCycles(dut.clk, 10)
    await b.run_program(None if text else "uart.pe", text=text, defines=defines, harts=3)
    await ClockCycles(dut.clk, 50)
    rng = random.Random(seed)
    tx = [0x00, 0xFF, 0x55, 0xAA, 0x80, 0x01] + [rng.randrange(256) for _ in range(n - 6)]
    rx = [0xFF, 0x00, 0xA5, 0x5A, 0x7F, 0xFE] + [rng.randrange(256) for _ in range(n - 6)]
    frame = Timer(int(12e9 / baud), unit="ns")
    host = []
    source.write_nowait(rx[:4])
    await b.send(tx)
    for i in range(0, len(rx), 4):
        if i:
            source.write_nowait(rx[i:i + 4])
        await source.wait()
        await frame
        count = (await b.status())[3] & 7
        if count:
            host += (await b.xfer([0x21] + [0] * count))[1:]
    await frame                                     # the last frame on P0
    got = list(sink.read_nowait())
    return b, tx, got, rx, host


async def uart_ok(dut, baud, bit):
    b, tx, got, rx, host = await uart_both_ways(dut, baud, {"BIT": bit, "BIT15": bit * 3 // 2})
    assert got == tx, f"{baud}: sink got {got}, firmware sent {tx}"
    assert host == rx, f"{baud}: host got {host}, source sent {rx}"
    assert await late(b) == (0, 0)
    dut._log.info(f"3P UART {baud} baud: UartSink got {len(got)} bytes as sent, "
                  f"UartSource {len(host)} bytes reached the host, late flags 0")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_uart_cocotbext_500k(dut):
    """500 kbaud (BIT 50 ticks): the third-party sink reads every byte hart 0 sends, and
    the bytes its source sends reach the host through hart 1."""
    await uart_ok(dut, 500000, 50)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_uart_cocotbext_115200(dut):
    """115200 baud with BIT 217 ticks (115207 baud, 0.006 % off)."""
    await uart_ok(dut, 115200, 217)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_uart_cocotbext_control_slow(dut):
    """Planted fault: a bit time 10 % long (BIT 55 against 500 kbaud models)."""
    b, tx, got, rx, host = await uart_both_ways(dut, 500000, {"BIT": 55, "BIT15": 82})
    assert got != tx, "a 10 % slow transmitter was read without an error"
    assert host != rx, "a 10 % slow receiver took every byte"
    dut._log.info(f"3P UART control: 10 % slow firmware misread, sink {sum(a != b for a, b in zip(got, tx))} "
                  f"of {len(tx)} bytes wrong, host {sum(a != b for a, b in zip(host, rx))} of {len(rx)}")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_uart_cocotbext_control_msb(dut):
    """Planted fault: the transmitter sends MSB first."""
    text = planted(fw_text("uart.pe"), "shout.lsb r0, TX", "shout r0, TX")
    b, tx, got, rx, host = await uart_both_ways(dut, 500000, text=text)
    rev = [int(f"{v:08b}"[::-1], 2) for v in tx]
    assert got != tx and got == rev, f"MSB-first transmitter: sink got {got}"
    assert host == rx
    dut._log.info("3P UART control: MSB-first transmitter read as bit-reversed bytes")


# -------------------------------------------------------------------------------- SPI
async def spi_master_frames(dut, text=None, cpha=False):
    """spi_master.pe (P0 SCK, P1 MOSI, P2 MISO, P3 CS_N, mode 0, 3 bytes per CS frame)
    against SpiSlaveLoopback, which answers each frame with the MOSI word of the frame
    before (0 for the first). Returns (frames sent, replies the host got, last word the
    slave holds)."""
    b = Bench(dut)
    await b.start()
    bus = SpiBus(SimpleNamespace(sclk=b.line(0), mosi=b.line(1), miso=Pin(b, 2), cs=b.line(3)),
                 cs_name="cs")
    await b.run_program(None if text else "spi_master.pe", text=text)
    await ClockCycles(dut.clk, 20)                  # CS_N high before the slave watches it
    slave = SpiSlaveLoopback(bus, SpiConfig(word_width=24, cpol=False, cpha=cpha, msb_first=True))
    frames = [[0x12, 0xFE, 0x70], [0xA5, 0x00, 0xFF], [0x80, 0x01, 0x5A], [0x3C, 0xC3, 0x99]]
    replies = []
    for f in frames:
        await b.send([len(f)] + f)
        replies.append(await b.recv(len(f)))
        await ClockCycles(dut.clk, 60)
    last = await slave.get_contents()
    return b, frames, replies, last


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_spi_master_cocotbext(dut):
    """Four 24-bit frames: the loopback slave returns each frame's MOSI word in the next
    frame, so every reply the host reads is the frame before it, bit for bit."""
    b, frames, replies, last = await spi_master_frames(dut)
    assert replies == [[0, 0, 0]] + frames[:-1], f"replies {replies}"
    assert last == int.from_bytes(bytes(frames[-1]), "big"), f"slave holds {last:06x}"
    dut._log.info(f"3P SPI master: SpiSlaveLoopback returned {len(frames) - 1} frames as sent, "
                  f"last word {last:06x}")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_spi_master_cocotbext_control_late_mosi(dut):
    """Planted fault: MOSI changes one tick after the SCK rise instead of in the low half."""
    text = planted(fw_text("spi_master.pe"),
                   "bit:    shout r0, MOSI\n        twait\n        high SCK\n",
                   "bit:    twait\n        high SCK\n        shout r0, MOSI\n")
    b, frames, replies, last = await spi_master_frames(dut, text=text)
    assert replies != [[0, 0, 0]] + frames[:-1], "late MOSI was read as right"
    dut._log.info(f"3P SPI master control: late MOSI gave {replies[1]} for {frames[0]}")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_spi_master_cocotbext_control_cpha(dut):
    """Control on the model's side: a CPHA = 1 slave against the mode 0 firmware."""
    b, frames, replies, last = await spi_master_frames(dut, cpha=True)
    assert replies != [[0, 0, 0]] + frames[:-1], "a CPHA = 1 slave agreed with mode 0"
    dut._log.info(f"3P SPI master control: CPHA 1 slave gave {replies[1]} for {frames[0]}")


async def spi_device_rw(dut, text=None):
    """spi_device.pe (P2 SCK, P3 MOSI, P4 MISO, P5 CS_N) under the third-party SpiMaster:
    one 40-bit word per CS frame, 1 MHz. Reads the reset values, writes four bytes, reads
    them back. Returns the two read words (low 32 bits)."""
    b = Bench(dut)
    await b.start()
    bus = SpiBus(SimpleNamespace(sclk=Pin(b, 2), mosi=Pin(b, 3), miso=b.line(4), cs=Pin(b, 5)),
                 cs_name="cs")
    master = SpiMaster(bus, SpiConfig(word_width=40, sclk_freq=1e6, cpol=False, cpha=False,
                                      msb_first=True, frame_spacing_ns=20000))
    await b.run_program(None if text else "spi_device.pe", text=text)
    await ClockCycles(dut.clk, 50)
    await master.write([0x80 << 32])
    first = (await master.read(1))[0] & 0xFFFFFFFF
    await master.write([0x00DEADBEEF])
    await master.read(1)
    await master.write([0x80 << 32])
    second = (await master.read(1))[0] & 0xFFFFFFFF
    return first, second


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_spi_device_cocotbext(dut):
    first, second = await spi_device_rw(dut)
    assert first == 0xA55AC33C, f"reset values read as {first:08x}"
    assert second == 0xDEADBEEF, f"read back {second:08x}"
    dut._log.info(f"3P SPI device: SpiMaster read {first:08x}, wrote DEADBEEF, read {second:08x}")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_spi_device_cocotbext_control(dut):
    """Planted fault: the device shifts MISO out LSB first."""
    text = planted(fw_text("spi_device.pe"), "shout r0, MISO", "shout.lsb r0, MISO", 4)
    first, second = await spi_device_rw(dut, text=text)
    # The reset values A5 5A C3 3C read the same in both bit orders; DE AD BE EF do not.
    assert first == 0xA55AC33C and second == 0x7BB57DF7, f"{first:08x} {second:08x}"
    dut._log.info(f"3P SPI device control: LSB-first MISO read as {first:08x}, {second:08x}")


# -------------------------------------------------------------------------------- I2C
STRETCH_NS = 6000


class StretchingMemory(I2cMemory):
    """cocotbext-i2c's memory, holding SCL low for STRETCH_NS after every byte written
    to it (the model keeps SCL low while handle_write runs)."""

    async def handle_write(self, data):
        await Timer(STRETCH_NS, unit="ns")
        await super().handle_write(data)


async def i2c_master_session(dut, text=None, cls=I2cMemory):
    """i2c_master.pe (P0 SCL, P1 SDA, HALF 30 ticks) with a 256-byte I2cMemory at 0x50.
    Host commands: address byte, length, data. Returns (memory, replies)."""
    b = Bench(dut)
    await b.start()
    mem = cls(sda=b.line(1), sda_o=Pin(b, 1, True), scl=b.line(0), scl_o=Pin(b, 0, True),
              addr=0x50, size=256)
    await b.run_program(None if text else "i2c_master.pe", text=text)
    scl = Edges(b, 0)
    out = {}
    payload = [0x11, 0x22, 0x33, 0x44, 0x80, 0xFF, 0x00, 0x7E]
    await b.send([0xA0, 1 + len(payload), 0x10] + payload)       # write at pointer 0x10
    out["write"] = await b.recv(1, timeout_ms=60)
    await b.send([0xA0, 1, 0x10])                                # set the pointer again
    out["ptr"] = await b.recv(1, timeout_ms=60)
    await b.send([0xA1, len(payload)])                           # read them back
    out["read"] = await b.recv(1 + len(payload), timeout_ms=60)
    await b.send([0xA2, 1, 0x00])                                # address 0x51: nobody there
    out["absent"] = await b.recv(1, timeout_ms=60)
    out["scl_low_ns"] = max(e - s for s, e in scl.pulses(level=0)) * 20
    return b, mem, payload, out


async def i2c_master_ok(dut, cls):
    b, mem, payload, out = await i2c_master_session(dut, cls=cls)
    assert out["write"] == [0xA0] and out["ptr"] == [0xA0], out
    assert list(mem.read_mem(0x10, len(payload))) == payload, "the model stored other bytes"
    assert out["read"] == [0xA0] + payload, out
    assert out["absent"] == [0xEE], out
    # The longest SCL low: the firmware's own (two half periods) or the model's stretch.
    assert (out["scl_low_ns"] >= STRETCH_NS) == (cls is StretchingMemory), out
    dut._log.info(f"3P I2C master with {cls.__name__}: 8 bytes stored and read back, "
                  f"absent address NACKed, longest SCL low {out['scl_low_ns']} ns")


@cocotb.test(timeout_time=300, timeout_unit="ms", skip=not HAVE)
# i2c_master.pe waits for host bytes (rxb) and for a stretched SCL (waitp) with the period timer running
@late_only_by_wait
async def test_i2c_master_cocotbext(dut):
    """Write 8 bytes, read them back through the bus and from the model's own storage; an
    address without a device gets a NACK."""
    await i2c_master_ok(dut, I2cMemory)


@cocotb.test(timeout_time=300, timeout_unit="ms", skip=not HAVE)
# i2c_master.pe waits for host bytes (rxb) and for a stretched SCL (waitp) with the period timer running
@late_only_by_wait
async def test_i2c_master_cocotbext_stretch(dut):
    """The same with the memory holding SCL low for 6 us after every byte written."""
    await i2c_master_ok(dut, StretchingMemory)


@cocotb.test(timeout_time=300, timeout_unit="ms", skip=not HAVE)
# i2c_master.pe waits for host bytes (rxb) and for a stretched SCL (waitp) with the period timer running
@late_only_by_wait
async def test_i2c_master_cocotbext_control(dut):
    """Planted fault: the controller sends its bytes LSB first, so the memory sees address
    0x02 instead of 0x50, does not answer, and stores nothing."""
    text = planted(fw_text("i2c_master.pe"), "shout.od r0, SDA", "shout.lsb.od r0, SDA")
    b = Bench(dut)
    await b.start()
    mem = I2cMemory(sda=b.line(1), sda_o=Pin(b, 1, True), scl=b.line(0), scl_o=Pin(b, 0, True),
                    addr=0x50, size=256)
    await b.run_program(text=text)
    await b.send([0xA0, 2, 0x10, 0x77])
    assert await b.recv(1, timeout_ms=60) == [0xEE]
    assert list(mem.read_mem(0x10, 1)) == [0]
    dut._log.info("3P I2C master control: LSB-first controller got no ACK from I2cMemory")


async def i2c_target_session(dut, text=None, speed=400e3):
    """i2c_target.pe (P6 SCL, P7 SDA, address 0x42, four registers) under the third-party
    I2cMaster. Returns (reset values, values read back, ACK flags)."""
    b = Bench(dut)
    await b.start()
    m = I2cMaster(sda=b.line(7), sda_o=Pin(b, 7, True), scl=b.line(6), scl_o=Pin(b, 6, True),
                  speed=speed)
    await b.run_program(None if text else "i2c_target.pe", text=text)
    await ClockCycles(dut.clk, 100)
    await m.write(0x42, [0x00])                  # pointer 0
    first = list(await m.read(0x42, 4))          # repeated START, four registers
    await m.send_stop()
    await m.write(0x42, [0x00, 0xDE, 0xAD, 0xBE, 0xEF])
    await m.send_stop()
    await m.write(0x42, [0x02])
    second = list(await m.read(0x42, 4))         # from register 2, wrapping
    await m.send_stop()
    await m.send_start()
    nack_other = await m.send_byte(0x43 << 1)    # another address: no ACK
    await m.send_stop()
    await m.send_start()
    nack_own = await m.send_byte(0x42 << 1)
    await m.send_stop()
    return first, second, nack_other, nack_own


@cocotb.test(timeout_time=300, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_i2c_target_cocotbext(dut):
    first, second, nack_other, nack_own = await i2c_target_session(dut)
    assert first == [0xA5, 0x5A, 0xC3, 0x3C], first
    assert second == [0xBE, 0xEF, 0xDE, 0xAD], second
    assert nack_other and not nack_own
    dut._log.info(f"3P I2C target: I2cMaster read {bytes(first).hex()}, wrote deadbeef, "
                  f"read {bytes(second).hex()} from register 2; address 0x43 not ACKed")


@cocotb.test(timeout_time=300, timeout_unit="ms", skip=not HAVE)
@no_late_at_end
async def test_i2c_target_cocotbext_control(dut):
    """Planted fault: the target answers address 0x43 instead of 0x42."""
    text = planted(fw_text("i2c_target.pe"), ".equ ADDRW, 0x84", ".equ ADDRW, 0x86")
    b = Bench(dut)
    await b.start()
    m = I2cMaster(sda=b.line(7), sda_o=Pin(b, 7, True), scl=b.line(6), scl_o=Pin(b, 6, True),
                  speed=400e3)
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 100)
    await m.send_start()
    nack = await m.send_byte(0x42 << 1)
    await m.send_stop()
    got = list(await m.read(0x42, 4))
    await m.send_stop()
    assert nack and got == [0xFF] * 4, (nack, got)
    dut._log.info("3P I2C target control: wrong address in the firmware: NACK and FFh data")
