# 호스트 SPI로 펌웨어를 올리고 UART, SPI, I2C, JTAG, 자동 보율, 캡처를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402
from hart_slot import note_xfer  # noqa: E402
import late_check  # noqa: E402
from late_check import late_only_by_wait, no_late_at_end  # noqa: E402

CLK_PS = int(os.environ.get("CLK_PS", "20000"))  # 50 MHz; the SDF overclock control sets it
# High time of the clock in percent (docs/reset_clock.md). 50 uses cocotb's Clock as before;
# any other value, or CLK_HAND=1, drives clk from a coroutine with that high time.
CLK_DUTY = float(os.environ.get("CLK_DUTY", "50"))
CLK_HAND = os.environ.get("CLK_HAND", "") not in ("", "0")
UART_BIT = 50  # ticks per bit in uart.pe (500 kbaud at 50 MHz)
SPI_HALF = 5  # clocks per host SCK half period


# PE_CORE=1 runs a module on core 1 (harts 2 and 3, branch int5): Bench.xfer turns the
# commands for core 0 into those for core 1 (PROG_W/R, DATA_W/R, FIFO_W/R, START1 into
# START3, STATUS into STATUS2, which has the same layout, and STATUS2 into STATUS, so 0x05
# is always the core the bench does not run) and moves the run bits of CTRL to bits 3 and
# 4. Core 0 then never runs. uo_out[1] is core 0's data ready, so a module that reads it,
# or reads the RTL hierarchy of u_core, cannot run this way.
PE_CORE = os.environ.get("PE_CORE", "0") == "1"
CORE1_CMD = {0x02: 0x04, 0x03: 0x05, 0x05: 0x03, 0x10: 0x14, 0x11: 0x15, 0x12: 0x16, 0x13: 0x17,
             0x20: 0x22, 0x21: 0x23}


def to_core1(data):
    if not data:
        return data
    if data[0] == 0x01 and len(data) > 1:
        v = data[1]
        return [0x01, (v & 0x04) | ((v & 0x03) << 3)] + list(data[2:])
    return [CORE1_CMD.get(data[0], data[0])] + list(data[1:])


async def _hand_clock(sig, period_ps, high_ps):
    while True:
        sig.value = 1
        await Timer(high_ps, unit="ps")
        sig.value = 0
        await Timer(period_ps - high_ps, unit="ps")


_clocks = {}  # the generator start_clock started last on each clock


def start_clock(dut, period_ps=None, duty=None):
    """Start dut.clk. duty is the high time in percent (default CLK_DUTY). The generator of
    an earlier call is stopped first: two on one clock add their edges, and three with
    different phases give the chip more than one rising edge a period."""
    period_ps = CLK_PS if period_ps is None else period_ps
    duty = CLK_DUTY if duty is None else duty
    if dut.clk._path in _clocks:
        _clocks.pop(dut.clk._path).cancel()
    if duty == 50 and not CLK_HAND:
        task = cocotb.start_soon(Clock(dut.clk, period_ps, unit="ps").start())
    else:
        high_ps = round(period_ps * duty / 100)
        assert 0 < high_ps < period_ps, f"clock duty {duty} %"
        task = cocotb.start_soon(_hand_clock(dut.clk, period_ps, high_ps))
    _clocks[dut.clk._path] = task
    return task


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00000010  # CS_N high
        self.oe = 0
        self.out = 0
        self.soft_reset_ps = None  # end of the last soft reset transfer (hart_slot.py)
        # Late bits of every STATUS read so far: 0x08 and 0x80 the two harts of the core this
        # bench runs (harts 0 and 1, or 2 and 3 with PE_CORE=1), 0x0800 and 0x8000 those of
        # the other core (read by run_program only).
        self.late_seen = 0
        late_check.benches.append(self)  # no_late_at_end adds late_seen to its read at the end

    async def start(self):
        dut = self.dut
        start_clock(dut)
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.ext_oe.value = 0
        dut.ext_out.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)

    def drive(self, pin, level):
        """Drive a line from the test side. None releases it."""
        mask = 1 << pin
        if level is None:
            self.oe &= ~mask
        else:
            self.oe |= mask
            self.out = (self.out & ~mask) | (mask if level else 0)
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    def level(self, pin):
        return int(self.line(pin).value)

    async def _sck(self, level):
        self.ui = (self.ui & ~1) | level
        self.dut.ui_in.value = self.ui
        await ClockCycles(self.dut.clk, SPI_HALF)

    async def xfer(self, data):
        dut = self.dut
        if PE_CORE:
            data = to_core1(data)
        self.ui &= ~2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        rx = []
        for byte in data:
            value = 0
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                dut.ui_in.value = self.ui
                await ClockCycles(dut.clk, SPI_HALF)
                value = (value << 1) | (int(dut.uo_out.value) & 1)
                await self._sck(1)
                await self._sck(0)
            rx.append(value)
        self.ui |= 2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        note_xfer(self, data)
        return rx

    async def load(self, words):
        data = [0x10, 0]
        for w in words:
            data += [w >> 8, w & 0xFF]
        await self.xfer(data)

    async def run_program(self, name=None, text=None, defines=None, harts=1):
        if name:
            with open(os.path.join(HERE, "..", "firmware", name), encoding="utf8") as f:
                text = f.read()
        words, labels = assemble(text, defines)
        await self.xfer([0x01, 0])
        await self.load(words)
        # The harts are stopped; the soft reset below clears the late flags of the program
        # that ran until now on either core, so they are read first and kept in late_seen.
        await self.status()
        await self._late_other_core()
        h1 = labels.get("hart1", 0)
        # START1: one byte below 256, otherwise bit 8 first, then the low byte
        await self.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
        await self.xfer([0x01, 4])
        await self.xfer([0x01, harts])
        return words

    async def status(self):
        st = (await self.xfer([0x03, 0, 0, 0, 0, 0, 0]))[1:]
        self.late_seen |= st[3] & 0x88
        return st

    async def _late_other_core(self):
        """The late bits of the core this bench does not run (STATUS2, or STATUS with
        PE_CORE=1), into bits 15 to 8 of late_seen. A test can start its harts with CTRL
        bits 3 and 4 while the bench loads core 0."""
        st = (await self.xfer([0x05, 0, 0, 0, 0]))[1:]  # to_core1 makes it STATUS with PE_CORE=1
        self.late_seen |= (st[3] & 0x88) << 8

    async def no_late(self, what=""):
        """For the end of a test whose firmware must keep every period: no late bit in
        any STATUS read of this bench so far (send() and recv() read it all the time, so
        firmware loaded earlier in the test is covered while it ran) nor in one more read
        now. The chip clears the flags at a soft reset; this record is kept until the
        test sets late_seen to 0, which it does after a run that is meant to be late."""
        await self.status()
        assert self.late_seen == 0, f"{what}: late flag seen (STATUS byte 3 & 0x88 = {self.late_seen:#04x})"

    async def send(self, data):
        """Feed bytes to the core, waiting for FIFO space."""
        for b in data:
            while ((await self.status())[3] >> 4 & 7) >= 4:
                await ClockCycles(self.dut.clk, 20)
            await self.xfer([0x20, b])

    async def recv(self, n, timeout_ms=30):
        got = []
        deadline = cocotb.utils.get_sim_time("us") + timeout_ms * 1000
        while len(got) < n:
            assert cocotb.utils.get_sim_time("us") < deadline, f"timeout, got {got}"
            count = (await self.status())[3] & 7
            if count:
                got += (await self.xfer([0x21] + [0] * count))[1:]
            else:
                await ClockCycles(self.dut.clk, 100)
        return got


async def uart_send(bench, pin, byte, bit_ps):
    bench.drive(pin, 0)
    await Timer(bit_ps, unit="ps")
    for i in range(8):
        bench.drive(pin, (byte >> i) & 1)
        await Timer(bit_ps, unit="ps")
    bench.drive(pin, 1)
    await Timer(bit_ps, unit="ps")


async def uart_recv(bench, pin, bit_ps):
    line = bench.line(pin)
    while bench.level(pin):
        await FallingEdge(line)
    await Timer(bit_ps * 3 // 2, unit="ps")
    value = 0
    for i in range(8):
        value |= bench.level(pin) << i
        await Timer(bit_ps, unit="ps")
    assert bench.level(pin) == 1, "stop bit"
    return value


async def record_edges(line, store):
    """Append (clock, level) for every edge of a line; clock = simulation time in clocks,
    rounded to the nearest clock edge."""
    while True:
        await Edge(line)
        store.append((round(cocotb.utils.get_sim_time("ps") / CLK_PS), int(line.value)))


def uart_frame_offsets(edges, bit_clocks):
    """8N1 frames on a TX line that idles high: per frame, the offsets in clocks of its
    edges from the start bit's falling edge, up to the start of the stop bit (9 bits)."""
    frames, end = [], None
    for t, lvl in edges:
        if end is not None and t <= end:
            frames[-1].append(t - (end - 9 * bit_clocks))
        elif lvl == 0:
            assert end is None or t >= end + bit_clocks, f"stop bit shorter than a bit at {t}"
            frames.append([0])
            end = t + 9 * bit_clocks
    return frames


def assert_uart_bit_clocks(edges, bit_clocks, nframes):
    """Bit width to the clock: every edge of a frame is a whole number of bit times after
    its start edge, so the start bit and every data bit are exactly bit_clocks long."""
    frames = uart_frame_offsets(edges, bit_clocks)
    assert len(frames) == nframes, frames
    for f in frames:
        assert all(o % bit_clocks == 0 for o in f), f"edges off the {bit_clocks}-clock grid: {f}"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_program_readback(dut):
    b = Bench(dut)
    await b.start()
    assert (await b.status())[5] == (0x51 if PE_CORE else 0x50), "chip ID"  # STATUS2 answers 0x51
    await b.load([0x1234, 0xABCD, 0x0F0F, 0xF00F])
    rx = await b.xfer([0x11, 1] + [0] * 6)
    assert rx[2:] == [0xAB, 0xCD, 0x0F, 0x0F, 0xF0, 0x0F]


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_alu_and_branches(dut):
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        ldi r0, 200
        addi r0, 100        ; 44 with carry
        jnc bad
        txb r0
        ldi r1, 0x0F
        ldi r2, 0xF3
        and r2, r1          ; 03
        txb r2
        shl r2              ; 06
        xor r2, r1          ; 09
        txb r2
        ldi r3, 5
        ldi r4, 0
loop:   addi r4, 3
        djnz r3, loop       ; 15
        txb r4
        cmpi r4, 15
        jnz bad
        call sub1
        txb r5
        halt
sub1:   ldi r5, 0x77
        ret
bad:    ldi r0, 0xEE
        txb r0
        halt
    """)
    assert await b.recv(5) == [44, 3, 9, 15, 0x77]
    assert (await b.status())[0] & 0x40, "hart 0 halted"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_soft_reset_ignores_stale_ins(dut):
    """CTRL with run and soft reset in one byte must not execute the stale instruction."""
    b = Bench(dut)
    await b.start()
    # After a soft reset with both harts stopped, the fetched instruction is word 0.
    # Executed by mistake in the soft reset cycle, rxb.nb pops 0x77 into r2. Executed
    # normally after the reset, the FIFO is already cleared and r2 keeps its value 0.
    await b.xfer([0x01, 0])
    await b.load(assemble("""
        rxb.nb r2
        txb r2
        halt
    """)[0])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x20, 0x77])
    assert (await b.status())[3] >> 4 & 7 == 1, "byte waiting for the core"
    await b.xfer([0x01, 7])  # run both harts and soft reset in the same cycle
    got = await b.recv(2)
    status = await b.status()
    assert status[0] & 0xC0 == 0xC0, f"both harts halted: {status}"
    assert status[3] >> 4 & 7 == 0, f"in FIFO cleared: {status}"
    assert got == [0, 0], f"stale rxb.nb wrote r2 in the soft reset cycle: {got}"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_hart_timing_is_independent(dut):
    """Hart 0 toggles with a 10 tick period while hart 1 stalls and runs freely."""
    b = Bench(dut)
    await b.start()
    await b.run_program(harts=3, text="""
        tset 10
loop:   high 0
        twait
        low 0
        twait
        jmp loop
hart1:  ldi r0, 0
spin:   addi r0, 1
        rxb.nb r1
        jmp spin
    """)
    line = b.line(0)
    await RisingEdge(line)
    stamps = []
    for _ in range(8):
        await RisingEdge(line)
        stamps.append(cocotb.utils.get_sim_time("ps"))
    gaps = {y - x for x, y in zip(stamps, stamps[1:])}
    assert gaps == {20 * 2 * CLK_PS}, f"gaps {gaps}"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_uart_full_duplex(dut):
    b = Bench(dut)
    await b.start()
    b.drive(1, 1)
    tx_edges = []
    cocotb.start_soon(record_edges(b.line(0), tx_edges))
    await b.run_program("uart.pe", harts=3)
    bit_ps = UART_BIT * 2 * CLK_PS
    tx_msg = list(b"Hi!")
    rx_msg = list(b"OK")

    async def pc_to_chip():
        for c in rx_msg:
            await uart_send(b, 1, c, bit_ps)

    async def chip_to_pc():
        return [await uart_recv(b, 0, bit_ps) for _ in tx_msg]

    sender = cocotb.start_soon(pc_to_chip())
    receiver = cocotb.start_soon(chip_to_pc())
    await b.send(tx_msg)
    seen = await receiver
    await sender
    assert seen == tx_msg
    assert await b.recv(len(rx_msg)) == rx_msg
    assert_uart_bit_clocks(tx_edges, UART_BIT * 2, len(tx_msg))
    await b.no_late("uart.pe")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spi_master(dut):
    b = Bench(dut)
    await b.start()
    b.drive(2, 0)
    await b.run_program("spi_master.pe")
    reply = [0xC3, 0x5A, 0x81]
    seen = []
    rises, falls = [], []  # SCK edges in clocks

    def clocks():
        return round(cocotb.utils.get_sim_time("ps") / CLK_PS)

    async def slave():
        while b.level(3):
            await FallingEdge(b.line(3))
        falls.append(clocks())  # CS low with SCK low: the first low half starts here at the latest
        for byte in reply:
            value = 0
            for i in range(7, -1, -1):
                b.drive(2, (byte >> i) & 1)
                await RisingEdge(b.line(0))
                rises.append(clocks())
                value = (value << 1) | b.level(1)
                await FallingEdge(b.line(0))
                falls.append(clocks())
            seen.append(value)

    mosi = []  # MOSI changes in clocks

    async def watch_mosi():
        while True:
            await Edge(b.line(1))
            mosi.append(clocks())

    cocotb.start_soon(watch_mosi())
    task = cocotb.start_soon(slave())
    sent = [0x12, 0xFE, 0x70]
    await b.send([len(sent)] + sent)
    assert await b.recv(3) == reply
    await task
    assert seen == sent
    await ClockCycles(dut.clk, 40)
    assert b.level(3) == 1, "CS released"
    # Half periods (HALF = 10 ticks = 20 clocks). The hart waits for the host before the
    # transfer and between bytes; no half may come out shorter for that, and no twait late.
    # A data bit goes out two ticks after SCK falls, so it is on MOSI for HALF - 2 ticks
    # (16 clocks) before SCK rises, and the first bit of a byte for no less.
    high = [f - r for r, f in zip(rises, falls[1:])]
    low = [r - f for f, r in zip(falls, rises)]
    setup = [min(r for r in rises if r > m) - m for m in mosi if m < rises[-1]]
    assert set(high) == {20}, f"SCK high times {high} clocks"
    assert min(low) >= 20, f"SCK low times before each rise {low} clocks"
    assert setup and min(setup) >= 16, f"MOSI changes {setup} clocks before the next SCK rise"
    assert (await b.status())[3] & 0x88 == 0, "late flag"
    dut._log.info(f"SPI master: SCK high {sorted(set(high))} clocks, low before each rise {sorted(set(low))} "
                  f"clocks (the first from CS low), MOSI to SCK rise {sorted(set(setup))} clocks, late flags 0")


class I2cSlave:
    def __init__(self, bench, addr, read_data, stretch_ns=2000):
        self.b, self.addr, self.read_data = bench, addr, read_data
        self.written = []
        self.stretch_ns = stretch_ns
        self.stops = 0

    async def _bit(self):
        scl, sda = self.b.line(0), self.b.line(1)
        await RisingEdge(scl)
        level = self.b.level(1)
        trig = await First(FallingEdge(scl), RisingEdge(sda))
        if trig is not None and self.b.level(0) == 1:
            return None  # SDA rose while SCL high: stop
        return level

    async def _rx_byte(self):
        value = 0
        for _ in range(8):
            bit = await self._bit()
            if bit is None:
                return None
            value = (value << 1) | bit
        return value

    async def _ack(self, ok):
        scl = self.b.line(0)
        if ok:
            self.b.drive(1, 0)
        await RisingEdge(scl)
        await FallingEdge(scl)
        self.b.drive(1, None)

    async def run(self):
        b = self.b
        while True:
            while not (b.level(0) == 1 and b.level(1) == 0):
                await Edge(b.line(1))
            await FallingEdge(b.line(0))
            header = await self._rx_byte()
            match = (header >> 1) == self.addr
            await self._ack(match)
            if not match:
                await RisingEdge(b.line(1))
                self.stops += 1
                continue
            # Hold SCL low once after the address to test clock stretching.
            b.drive(0, 0)
            await Timer(self.stretch_ns, unit="ns")
            b.drive(0, None)
            if header & 1:
                for byte in self.read_data:
                    for i in range(7, -1, -1):
                        b.drive(1, (byte >> i) & 1)
                        await RisingEdge(b.line(0))
                        await FallingEdge(b.line(0))
                    b.drive(1, None)
                    await RisingEdge(b.line(0))
                    nack = b.level(1)
                    await FallingEdge(b.line(0))
                    if nack:
                        break
                await RisingEdge(b.line(1))
            else:
                while True:
                    byte = await self._rx_byte()
                    if byte is None:
                        break
                    self.written.append(byte)
                    await self._ack(True)
            self.stops += 1


@cocotb.test(timeout_time=40, timeout_unit="ms")
# i2c_master.pe waits for host bytes (rxb) with the period timer running
@late_only_by_wait
async def test_i2c_master(dut):
    b = Bench(dut)
    await b.start()
    slave = I2cSlave(b, 0x42, [0xDE, 0xAD])
    task = cocotb.start_soon(slave.run())
    await b.run_program("i2c_master.pe")

    await b.send([0x42 << 1, 2, 0x11, 0x22])
    assert await b.recv(1) == [0xA0]
    await b.send([(0x42 << 1) | 1, 2])
    assert await b.recv(3) == [0xA0, 0xDE, 0xAD]
    await b.send([0x33 << 1, 1])
    assert await b.recv(1) == [0xEE]
    assert slave.written == [0x11, 0x22]
    assert slave.stops == 3
    task.cancel()


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_jtag_idcode(dut):
    b = Bench(dut)
    await b.start()
    idcode = 0x1BA00477
    b.drive(3, 0)
    await b.run_program("jtag_idcode.pe")

    next_state = {
        "reset": ("idle", "reset"), "idle": ("idle", "select"), "select": ("capture", "ir"),
        "capture": ("shift", "exit"), "shift": ("shift", "exit"), "exit": ("idle", "idle"),
        "ir": ("ir", "reset"),
    }
    state = "reset"
    shift = idcode
    b.drive(3, shift & 1)
    tck = b.line(0)
    for _ in range(5 + 4 + 32):
        await RisingEdge(tck)
        tms = b.level(1)
        was_shift = state == "shift"
        state = next_state[state][tms]
        await FallingEdge(tck)
        if was_shift:
            shift >>= 1
            b.drive(3, shift & 1)
    got = await b.recv(4)
    assert sum(v << (8 * i) for i, v in enumerate(got)) == idcode


async def _autobaud(dut, ticks_per_bit):
    b = Bench(dut)
    await b.start()
    b.drive(1, 1)
    await b.run_program("autobaud.pe")
    bit_ps = ticks_per_bit * 2 * CLK_PS
    await ClockCycles(dut.clk, 50)
    await uart_send(b, 1, 0x55, bit_ps)
    head = await b.recv(2)
    measured = (head[0] << 8) | head[1]
    # the timer counts whole ticks between two pin changes: at most one tick off
    assert abs(measured - ticks_per_bit) <= 1, f"measured {measured}"
    # Idle long enough for the firmware to finish skipping the training byte.
    await Timer(bit_ps * 4, unit="ps")
    for c in b"A5":
        await uart_send(b, 1, c, bit_ps)
    assert await b.recv(2) == list(b"A5")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_autobaud_fast(dut):
    await _autobaud(dut, 25)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_autobaud_slow(dut):
    await _autobaud(dut, 300)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_event_capture(dut):
    b = Bench(dut)
    await b.start()
    await b.xfer([0x30, 0x03, 2])  # pins 0 and 1, tick = 4 clocks
    await b.xfer([0x31])
    b.drive(0, 0)
    await ClockCycles(dut.clk, 40)
    b.drive(2, 0)  # masked pin: no entry
    await ClockCycles(dut.clk, 40)
    b.drive(1, 0)
    await ClockCycles(dut.clk, 1200)  # one filler entry at dt=255
    b.drive(0, 1)
    await ClockCycles(dut.clk, 10)
    status = await b.status()
    assert status[4] == 4, f"entries {status[4]}"
    rx = (await b.xfer([0x32, 0] + [0] * 8))[2:]
    entries = [(rx[i], rx[i + 1]) for i in range(0, 8, 2)]
    dut._log.info(f"capture {entries}")
    assert [e[0] & 3 for e in entries] == [0b10, 0b00, 0b00, 0b01]
    # 80 clocks = 20 ticks; 1200 clocks = 300 ticks: a filler after 256 (dt 255), then 44
    assert entries[1][1] == 20, entries
    assert entries[2][1] == 255 and entries[3][1] == 44, entries
    await b.xfer([0x33])
    assert (await b.status())[0] & 3 == 0, "capture stopped"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_capture_tick_grid_follows_arm(dut):
    """The prescaler restarts at arm, so the same pin pattern after arm gives the same
    dt whatever the free-running clock phase was when the host armed the capture."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x30, 0x01, 2])  # pin 0 only, tick = 4 clocks
    level, dts = 1, []
    for delay in range(4):  # move the arm across every phase of the 4-clock tick
        await ClockCycles(dut.clk, delay)
        await b.xfer([0x31])
        await ClockCycles(dut.clk, 7)
        level ^= 1
        b.drive(0, level)
        # 41 clocks lie between the two writes: 10 or 11 ticks, depending on the grid phase
        await ClockCycles(dut.clk, 42)
        level ^= 1
        b.drive(0, level)
        await ClockCycles(dut.clk, 10)
        rx = (await b.xfer([0x32, 0] + [0] * 4))[2:]
        dts.append(rx[3])
        await ClockCycles(dut.clk, 13)  # leave the four arms at different distances apart
    dut._log.info(f"dt per arm phase {dts}")
    assert len(set(dts)) == 1 and dts[0] in (10, 11), dts


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_program_memory_256_words(dut):
    """Code, branch targets, the call return address and the hart 1 start all sit
    above word 127; PROG_R and the STATUS PC bytes see the full 8-bit address."""
    b = Bench(dut)
    await b.start()
    text = "        jmp far\n" + "        nop\n" * 150 + """
far:    ldi r0, 3
loop:   txb r0
        call sub
        djnz r0, loop
done:   halt
sub:    ldi r1, 0x80
        txb r1
        ret
""" + "        nop\n" * 60 + """
hart1:  ldi r2, 7
h1:     djnz r2, h1
h1end:  halt
"""
    words, labels = assemble(text)
    assert labels["far"] > 127 and labels["hart1"] > 200, labels
    await b.run_program(text=text, harts=3)
    assert await b.recv(6) == [3, 0x80, 2, 0x80, 1, 0x80]
    await ClockCycles(dut.clk, 50)
    status = await b.status()
    assert status[0] >> 6 == 3, f"both harts halted: {status}"
    assert status[1] == labels["done"] and status[2] == labels["h1end"], status
    await b.xfer([0x01, 0])  # stop both harts so the host may read the program
    hi = labels["hart1"]
    rx = await b.xfer([0x11, hi] + [0] * 4)
    assert rx[2:] == [words[hi] >> 8, words[hi] & 0xFF, words[hi + 1] >> 8, words[hi + 1] & 0xFF]


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_twait_late_flag(dut):
    """A loop of exactly P ticks keeps its period; one more tick makes every twait late.
    Each hart has its own sticky flag in STATUS byte 3, and soft reset clears both."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        tset 3
loop:   twait           ; twait, nop, jmp: 3 ticks, on time
        nop
        jmp loop
hart1:  tset 3
l1:     twait           ; 4 ticks for a 3-tick period: late
        nop
        nop
        jmp l1
""", harts=3)
    await ClockCycles(dut.clk, 200)
    status = await b.status()
    assert status[3] & 0x88 == 0x80, f"late flags {status[3]:#04x}"
    await b.xfer([0x01, 4])  # soft reset, both harts stopped
    status = await b.status()
    assert status[3] & 0x88 == 0, f"late flags after soft reset {status[3]:#04x}"
    b.late_seen = 0  # hart 1 was late on purpose; the flags are 0 again after the soft reset


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_data_memory_ld_st(dut):
    """Absolute and register addresses, and the contents survive the soft reset that
    loads the next program."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        .equ BUF, 4
        ldi r0, 0x11
        st r0, BUF
        ldi r1, 5
        ldi r0, 0x22
        st r0, [r1]
        ld r2, BUF
        txb r2
        ld r3, 5
        txb r3
        ldi r1, 4
        ld r4, [r1]
        txb r4
        halt
""")
    assert await b.recv(3) == [0x11, 0x22, 0x11]
    await b.run_program(text="""
        ld r0, 5
        txb r0
        halt
""")
    assert await b.recv(1) == [0x22]


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_data_memory_shared_by_harts(dut):
    """Hart 1 fills eight bytes and raises a flag byte; hart 0 waits for the flag and
    sends the bytes to the host."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        .equ FLAG, 31
wait:   ld r0, FLAG
        cmpi r0, 1
        jnz wait
        ldi r1, 0
        ldi r2, 8
send:   ld r3, [r1]
        txb r3
        addi r1, 1
        djnz r2, send
        halt
hart1:  ldi r1, 0
        ldi r2, 8
        ldi r3, 0xA0
fill:   st r3, [r1]
        addi r3, 3
        addi r1, 1
        djnz r2, fill
        ldi r0, 1
        st r0, FLAG
        halt
""", harts=3)
    assert await b.recv(8) == [0xA0 + 3 * i for i in range(8)]


def _crc_model(units, nb, poly, init, lsb):
    """Bit-by-bit model of the crc instruction (16-bit register)."""
    c = init
    for u in units:
        for i in (range(nb) if lsb else reversed(range(nb))):
            b = (u >> i) & 1
            if lsb:
                c = (c >> 1) ^ (poly if (c ^ b) & 1 else 0)
            else:
                c = ((c << 1) & 0xFFFF) ^ (poly if ((c >> 15) ^ b) & 1 else 0)
    return c


async def _crc_run(b, units, defines):
    await b.run_program("crc.pe", defines=defines)
    await b.send([len(units)] + list(units))
    hi, lo = await b.recv(2)
    return (hi << 8) | lo


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_crc_standard_check_values(dut):
    """firmware/crc.pe against the catalogue check values (CRC of "123456789")."""
    b = Bench(dut)
    await b.start()
    msg = list(b"123456789")
    # name, poly, init, LSB first, final: raw register -> CRC, check value
    cases = [
        ("CRC-16/CCITT-FALSE", 0x1021, 0xFFFF, 0, lambda r: r, 0x29B1),
        ("CRC-15/CAN", 0x4599 << 1, 0x0000, 0, lambda r: r >> 1, 0x059E),
        ("CRC-8/SMBUS", 0x07 << 8, 0x0000, 0, lambda r: r >> 8, 0xF4),
        ("CRC-16/USB", 0xA001, 0xFFFF, 1, lambda r: r ^ 0xFFFF, 0xB4C8),
        ("CRC-16/MODBUS", 0xA001, 0xFFFF, 1, lambda r: r, 0x4B37),
        ("CRC-5/USB", 0x14, 0x1F, 1, lambda r: r ^ 0x1F, 0x19),
    ]
    for name, poly, init, lsb, final, check in cases:
        defines = {"POLYH": poly >> 8, "POLYL": poly & 0xFF, "INITH": init >> 8,
                   "INITL": init & 0xFF, "LSB": lsb}
        raw = await _crc_run(b, msg, defines)
        dut._log.info(f"{name}: register {raw:#06x}, CRC {final(raw):#x}")
        assert final(raw) == check, f"{name}: {final(raw):#x} != {check:#x}"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_crc_bit_counts(dut):
    """Random units of 1, 3, 5 and 8 bits in both directions match the bit model, and a
    message fed one bit at a time gives the same CRC as the same message in bytes."""
    import random
    rng = random.Random(1110)
    b = Bench(dut)
    await b.start()
    for nb in (1, 3, 5, 8):
        for lsb in (0, 1):
            poly, init = rng.randrange(1, 1 << 16), rng.randrange(1 << 16)
            units = [rng.randrange(1 << nb) for _ in range(12)]
            defines = {"POLYH": poly >> 8, "POLYL": poly & 0xFF, "INITH": init >> 8,
                       "INITL": init & 0xFF, "LSB": lsb, "NB": nb}
            got = await _crc_run(b, units, defines)
            want = _crc_model(units, nb, poly, init, lsb)
            assert got == want, f"nb={nb} lsb={lsb}: {got:#06x} != {want:#06x}"
    # CRC-15/CAN over bits (as can.pe would feed them) equals the byte-wise result.
    data = [0x12, 0x34, 0x56]
    bits = [(x >> i) & 1 for x in data for i in reversed(range(8))]
    can = {"POLYH": 0x8B, "POLYL": 0x32, "INITH": 0, "INITL": 0, "LSB": 0}
    by_bit = await _crc_run(b, bits, dict(can, NB=1))
    by_byte = await _crc_run(b, data, can)
    assert by_bit == by_byte == _crc_model(data, 8, 0x8B32, 0, 0), (by_bit, by_byte)


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_host_data_memory(dut):
    """DATA_W sets bytes the firmware reads (settings without a new assembly); DATA_R
    reads what the firmware stored while it runs; DATA_W is ignored while a hart runs."""
    b = Bench(dut)
    await b.start()
    text = """
        ld r0, 3
        ld r1, 4
        add r0, r1
        st r0, 10
        ldi r2, 0x5A
        st r2, 31
wait:   rxb r3          ; stay running until the host sends a byte
        halt
"""
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 3, 0x21, 0x13])  # settings: [3] = 0x21, [4] = 0x13
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 50)
    assert (await b.xfer([0x13, 10, 0]))[2] == 0x34, "firmware result read while running"
    assert (await b.xfer([0x13, 30, 0, 0]))[2:] == [0x00, 0x5A], "auto increment"
    await b.xfer([0x12, 10, 0xEE])  # a hart runs: ignored
    assert (await b.xfer([0x13, 10, 0]))[2] == 0x34
    await b.xfer([0x20, 0])
    await b.xfer([0x01, 0])
    await b.xfer([0x12, 10, 0xEE])  # stopped: written
    assert (await b.xfer([0x13, 10, 0]))[2] == 0xEE
