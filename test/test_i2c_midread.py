# I2C target 이 데이터를 보내는 도중에 컨트롤러가 새 START 나 STOP 을 낼 때의 동작을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""START and STOP inside a byte that firmware/i2c_target_gen.pe sends.

UM10204 Rev. 7.0, 3.1.10 note 4: a device resets its bus logic on a START or repeated
START, also when it is not placed according to the format. test_i2c.py checks that for the
bytes the target receives; its controller always ends a read with NACK and STOP. Here the
controller leaves a read after k data bits (k = 0 to 7) or in the clock of its own ACK,
with a repeated START or with STOP and START, and then reads again.

A START needs SDA to fall while SCL is high, so it can only be made in a clock in which the
target sends a 1 (or has released SDA for the ACK). While the target sends a 0 there is
nothing on the bus to see: the controller has to clock on until SDA is high
(3.1.16, bus clear), test_i2c_midread_held_low.

The value expected after the new address follows the pointer rule of the firmware
(docs/i2c.md): the pointer goes up when a register is loaded to be sent, at the ACK of the
address and at every ACK of the host, so a byte that was cut short counts as read.

Every case starts from a soft reset with its own registers, and every case of a test is run
and logged ('I2C midread ...' lines) before the test fails on any of them.
I2C_TARGET_FW selects another firmware file (planted-bug checks).
"""
import cocotb
from cocotb.triggers import ClockCycles, First, FallingEdge, RisingEdge, SimTimeoutError, Timer, with_timeout
from late_check import no_late_at_end

from test_i2c import (CTL_SHAPE, SPEC, TSCL, TSDA, Bench, Bus, Controller, Latency, Monitor, TARGET_FW,
                      align, boot, gpi, now_ns, t_set, t_sweep)

ADDR = 0x3C                                    # read form 0x79 = 0111 1001
REGS = [0xFF, 0xA6, 0x5C, 0x93]                # the byte that is cut short, then what follows
HOLD = {"Sm": 300, "Fm": 300, "Fm+": 40}
STRETCH = {"Sm": 0, "Fm": 0, "Fm+": 1}         # docs/i2c.md: Fm+ needs stretching


class Mid(Controller):
    """The controller of test_i2c.py, with a repeated START and a STOP that look at the
    line first: with SDA held low by the target neither can be put on the bus, and the
    clock is then a plain one (returns False)."""

    async def sr(self):
        await Timer(self.hold, unit="ns")
        self._sda(False)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.su_sta, unit="ns")
        if not self.bus.level(self.bus.sda):
            await Timer(self.high, unit="ns")
            self._scl(True)
            return False
        self._sda(True)
        await First(Timer(self.hd_sta, unit="ns"), FallingEdge(self.bus.line(self.bus.scl)))
        self._scl(True)
        return True

    async def p(self):
        await self.stop()
        return bool(self.bus.level(self.bus.sda))


def mid(bus, mode, su_sta=None, su_sto=None):
    sp = SPEC[mode]
    low, high = CTL_SHAPE[mode]
    return Mid(bus, low_ns=low, high_ns=high, hold_ns=HOLD[mode], su_sta=su_sta or sp["su_sta"],
               hd_sta=sp["hd_sta"], su_sto=su_sto or sp["su_sto"], buf=sp["buf"], name="host")


class Rises:
    """SDA at every SCL rise: the line, the chip's own pull, the host's pull."""

    def __init__(self, b, bus):
        self.b, self.bus, self.log = b, bus, []
        cocotb.start_soon(self._run())

    async def _run(self):
        dut, scl = self.b.dut, self.bus.line(TSCL)
        while True:
            await RisingEdge(scl)
            chip = (int(dut.uio_oe.value) & ~int(dut.uio_out.value)) >> TSDA & 1
            self.log.append((self.bus.level(TSDA), chip, int(bool(self.bus.pulls[TSDA]))))

    def text(self, n=9):
        """The first n clocks as host/chip/line: '1' released, '0' pulled."""
        rows = self.log[:n]
        return (f"host {''.join(str(1 - h) for _, _, h in rows)} chip {''.join(str(1 - c) for _, c, _ in rows)} "
                f"line {''.join(str(v) for v, _, _ in rows)}")


async def setup(dut):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, TSCL, TSDA)
    mon = Monitor(bus, chip_pins=True)
    rec = Rises(b, bus)
    gpi(b, 0)
    words = await boot(b, TARGET_FW, t_set(addr=ADDR))
    await ClockCycles(dut.clk, 100)             # the firmware reads its settings first
    dut._log.info(f"I2C midread firmware {TARGET_FW}, {words} words")
    return b, bus, mon, rec


async def rearm(b, bus, regs, stretch):
    """Let go of the bus, load settings and registers, soft reset, run."""
    for pin in (TSCL, TSDA):
        bus.pulls[pin].clear()
        b.drive(pin, None)
    await b.status()                            # keeps the late bits of the case before
    await b.xfer([0x01, 0])
    for a, d in t_set(addr=ADDR, stretch=stretch, regs=(list(regs) + [0x11] * 16)[:16]).items():
        await b.xfer([0x12, a] + list(d))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(b.dut.clk, 100)


async def new_read(c, rec, addr, n):
    """Address + R after a START, then n bytes, NACK, STOP. Returns (ack, data)."""
    rec.log.clear()
    ack = await c.write_byte((addr << 1) | 1)
    if c.lost:
        return "lost", []
    if not ack:
        await c.stop()
        return "NACK", []
    data = [await c.read_byte(i < n - 1) for i in range(n)]
    await c.stop()
    return "ACK", data


async def leave(c, k, how, ack_slot=None):
    """S, address + R, k data bits, then `how` in the next clock: 'Sr', or 'P' and a new
    S. ack_slot: go on to the clock of the host's ACK first (k = 8). When SDA is held low,
    'Sr' clocks on until it is high. Returns (bits read, clocks spent waiting, error)."""
    await c.start()
    if not await c.write_byte((ADDR << 1) | 1):
        return [], 0, "first address NACK"
    bits = [await c._clock(1, arb=False) for _ in range(k)]
    waited = 0
    if how == "Sr":
        while not await c.sr():
            waited += 1
            if waited > 9:
                return bits, waited, "SDA still low after 9 clocks"
    else:
        if not await c.p():
            return bits, waited, "SDA held low, no STOP"
        await c.start()
    return bits, waited, None


async def case(b, bus, rec, mode, k, how, parity=0, regs=REGS, want=None, addr=ADDR, su_sta=None, su_sto=None,
               again=False, waited=0):
    """One case; returns (ok, text). want: the bytes expected after the new address, or
    None when it is another device's address (no ACK, the chip never pulls SDA)."""
    await rearm(b, bus, regs, STRETCH[mode])
    await align(b, parity)
    c = mid(bus, mode, su_sta, su_sto)
    ack, data, more, w = "-", [], None, 0

    async def body():
        nonlocal ack, data, more, w
        bits, w, err = await leave(c, k, how)
        if err:
            return err
        first = [(regs[0] >> (7 - i)) & 1 for i in range(k)]
        if bits != first:
            return f"bits before the abort {bits}, expected {first}"
        ack, data = await new_read(c, rec, addr, len(want or [0]))
        if again and ack == "ACK":              # and once more through the register address
            more = await c.read(ADDR, 2, ptr=0)
        return None

    try:
        err = await with_timeout(body(), 3, "ms")
    except SimTimeoutError:
        err = "timeout 3 ms"
    except AssertionError as e:
        err = str(e)
    if want is None:
        ok = err is None and ack == "NACK" and not any(chip for _, chip, _ in rec.log[:9])
    else:
        ok = err is None and ack == "ACK" and data == want and w == waited
    if again and ok:
        ok = more == ([True] * 3, list(regs[:2]))
    text = (f"{mode} k={k} {how} hart phase {parity}: {'pass' if ok else 'FAIL'} new address {ack}"
            f"{' at clock ' + str(len(rec.log)) if ack == 'lost' else ''} data {[hex(x) for x in data]}"
            f"{'' if want is None else ' expected ' + str([hex(x) for x in want])}"
            f"{f', waited {w} clocks' if w or waited else ''}{f', then {more}' if more else ''}"
            f"{', ' + err if err else ''}; clocks 1.. {rec.text()}")
    return ok, text


async def run_cases(dut, tag, cases):
    """cases: keyword dicts for case(). Runs all, logs all, then judges."""
    b, bus, mon, rec = await setup(dut)
    bad = []
    for kw in cases:
        mon.clear()
        ok, text = await case(b, bus, rec, **kw)
        if mon.drive_high:
            ok, text = False, text + f"; chip drove a line high at {mon.drive_high[:2]}"
        dut._log.info(f"I2C midread {tag}: {text}")
        if not ok:
            bad.append(text)
    dut._log.info(f"I2C midread {tag}: {len(cases) - len(bad)} of {len(cases)} cases pass")
    assert not bad, f"{tag}: {len(bad)} of {len(cases)} cases fail, first: {bad[0]}"


# Every place of the START in a byte at Fm (both hart phases) and Fm+; two places at Sm.
PLACES = ([("Fm", k, p) for k in range(8) for p in (0, 1)] + [("Fm+", k, k & 1) for k in range(8)]
          + [("Sm", 3, 0), ("Sm", 7, 1)])


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_start(dut):
    """The target sends 0xFF; after k bits a repeated START and the same address + R: ACK,
    and the next registers (after k = 3 also a read through the register address)."""
    await run_cases(dut, "start", [dict(mode=m, k=k, how="Sr", parity=p, want=REGS[1:3], again=k == 3)
                                   for m, k, p in PLACES])


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_stop(dut):
    """The same places with STOP, bus free time, START."""
    await run_cases(dut, "stop", [dict(mode=m, k=k, how="P", parity=p, want=REGS[1:3], again=k == 3)
                                  for m, k, p in PLACES])


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_ack_slot(dut):
    """All 8 bits read, then START or STOP in the clock of the host's ACK. The START needs
    SDA high at the SCL rise (the target reads NACK), the STOP needs it low (the target
    reads ACK and loads the next register, which then counts as read)."""
    cases = []
    for m, p in (("Fm", 0), ("Fm", 1), ("Fm+", 0), ("Fm+", 1), ("Sm", 0)):
        cases.append(dict(mode=m, k=8, how="Sr", parity=p, want=REGS[1:3], again=True))
        cases.append(dict(mode=m, k=8, how="P", parity=p, want=REGS[2:4], again=True))
    await run_cases(dut, "ack_slot", cases)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_normal(dut):
    """Control: reads that end as the format says (NACK, then STOP or a repeated START), and
    a bus clear (nine clocks with SDA released, STOP) after k bits of a 0x00 byte."""
    b, bus, mon, rec = await setup(dut)
    bad = []
    for mode, parity in (("Fm", 0), ("Fm", 1), ("Fm+", 0), ("Fm+", 1), ("Sm", 0)):
        for how in ("NACK P", "NACK Sr", "clear"):
            regs = [0x00, 0xA6, 0x5C, 0x93] if how == "clear" else REGS
            await rearm(b, bus, regs, STRETCH[mode])
            await align(b, parity)
            c = mid(bus, mode)
            await c.start()
            first = await c.write_byte((ADDR << 1) | 1)
            if how == "clear":
                got = [await c._clock(1, arb=False) for _ in range(3 + 9)]
                first = first and got[:3] == [0, 0, 0]
                want = REGS[1:3]
            else:
                got = [await c.read_byte(True), await c.read_byte(False)]
                first = first and got == regs[:2]
                want = REGS[2:4]
            if how == "NACK Sr":
                sent = await c.sr()
            else:
                sent = await c.p()
                await c.start()
            ack, data = await new_read(c, rec, ADDR, 2)
            ok = bool(first and sent and ack == "ACK" and data == want)
            dut._log.info(f"I2C midread normal: {mode} {how} hart phase {parity}: {'pass' if ok else 'FAIL'} first {got} "
                          f"new address {ack} data {[hex(x) for x in data]} expected {[hex(x) for x in want]}")
            if not ok:
                bad.append((mode, how, parity, ack, data))
    assert not mon.drive_high and not bad, bad


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_held_low(dut):
    """The controller wants a START while the target sends a 0. No START can appear on the
    bus; the controller clocks on until it sees SDA high (at the latest the clock of its
    ACK, 3.1.16) and makes the START there. waited: the clocks it needs."""
    await run_cases(dut, "held_low", [
        dict(mode=m, k=k, how="Sr", parity=p, regs=[v] + REGS[1:], want=REGS[1:3], waited=n)
        for m, p in (("Fm", 0), ("Fm", 1), ("Fm+", 0))
        for v, k, n in ((0x0F, 1, 3), (0x01, 0, 7), (0x55, 2, 1), (0x00, 3, 5))])


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_other_address(dut):
    """After k bits a repeated START and the address of a device that is not there (0x42):
    no ACK, and the chip pulls SDA in none of the nine clocks."""
    await run_cases(dut, "other_address", [dict(mode="Fm", k=k, how=how, want=None, addr=0x42)
                                           for how in ("Sr", "P") for k in range(8)])


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_fmp_setup(dut):
    """Fast-mode Plus with stretching: tSU;STA (tSU;STO for the STOP) swept over 260 to
    450 ns in 10 ns steps, tHD;STA 260 ns, in the fourth data bit and in the ACK clock."""
    cases = []
    for k in (3, 8):
        for su in range(260, 460, 10):
            cases.append(dict(mode="Fm+", k=k, how="Sr", want=REGS[1:3], su_sta=su))
            cases.append(dict(mode="Fm+", k=k, how="P", want=REGS[2:4] if k == 8 else REGS[1:3], su_sto=su))
    await run_cases(dut, "fmp_setup", cases)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_host_hold(dut):
    """Control: a target that watches SDA while it sends must not take the host's own SDA
    changes next to an SCL fall for a START or STOP. The host pulls and releases its ACK
    1 to 80 ns after the SCL fall (tHD;DAT minimum 0, Table 11), with SCL HIGH swept over
    200 ns in 20 ns steps; four registers per read, bits before the ACK 1 and 0."""
    regs = [0xFF, 0x00, 0x01, 0xFE] * 4
    b, bus, mon, rec = await setup(dut)
    await rearm(b, bus, regs, 0)
    bad, n = [], 0
    for hold in (1, 20, 40, 80):
        for high in range(1200, 1400, 20):
            c = mid(bus, "Fm")
            c.high = high
            await c.start()
            ack = await c.write_byte((ADDR << 1) | 1)
            c.hold = hold
            data = [await c.read_byte(i < 3) for i in range(4)] if ack else []
            c.hold = HOLD["Fm"]
            await c.stop()
            n += 1
            if data != regs[:4]:
                bad.append((hold, high, ack, [hex(x) for x in data]))
                await rearm(b, bus, regs, 0)
    dut._log.info(f"I2C midread host_hold: {n - len(bad)} of {n} reads right, wrong {bad[:4]}")
    assert not bad, bad


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_i2c_midread_speed(dut):
    """What the target costs in time: the fastest symmetric SCL in finer steps than
    test_i2c_target_speed_and_stretch (its limits: 900 ns without, 500 ns with stretching),
    and SCL fall to SDA change of the address ACK, the first data bit, the other data bits and
    the release for the host's ACK, at Fm, without stretching, N = 0."""
    b, bus, mon, rec = await setup(dut)
    best0 = await t_sweep(dut, b, bus, range(900, 780, -20), 40, "no stretch")
    await boot(b, TARGET_FW, t_set(addr=ADDR, stretch=1))
    await ClockCycles(dut.clk, 100)
    pull = Latency(b, TSCL, pulls_only=True)
    best1 = await t_sweep(dut, b, bus, range(500, 440, -10), 40, "stretch")
    dut._log.info(f"I2C midread speed: no stretch {best0} ns, stretch {best1} ns, "
                  f"SCL fall to the chip's SCL pull max {max(pull.values()):.0f} ns")
    lat = Latency(b, TSDA)
    kinds = {"address ACK": [], "first data bit": [], "data bit": [], "release": []}
    for parity in (0, 1):
        for shift in (1, 5, 10, 15):
            await rearm(b, bus, [0x55, 0x55, 0xAA, 0xAA], 0)
            await align(b, parity)
            await Timer(shift, unit="ns")
            lat.clear()
            acks, got = await mid(bus, "Fm").read(ADDR, 4)
            assert acks == [True] and got == [0x55, 0x55, 0xAA, 0xAA], (acks, got)
            for t in lat.resp:
                n = sum(1 for f in lat.falls if f <= t) - 1       # 0: the fall of the START
                kind = ("address ACK" if n == 8 else "first data bit" if n % 9 == 0 else
                        "release" if n % 9 == 8 else "data bit")
                kinds[kind].append(t - lat.falls[n])
    for kind, v in kinds.items():
        dut._log.info(f"I2C midread tVD;DAT Fm {kind}: {min(v):.0f} to {max(v):.0f} ns ({len(v)} edges)" if v else
                      f"I2C midread tVD;DAT Fm {kind}: no edge")
    assert max(max(v) for v in kinds.values() if v) <= SPEC["Fm"]["vd_dat"]
    assert best0 is not None and best0 <= 900, best0
    assert best1 is not None and best1 <= 500, best1
