# Commodore serial bus(IEC) 장치 펌웨어(listener, talker, EOI, attention)를 C64 모형과 시간 표로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""make -B COCOTB_TEST_MODULES=test_cbm_iec

The chip is a device on the Commodore serial bus: a listener and a talker with one device
address. "Only the Commodore 64 can act as the controller" (Programmer's Reference Guide,
p. 362), so the controller is always the model. Sources, bus rules and the page of every
number: cbm_iec_model.py; the time limits are its TABLE, the table SERIAL BUS TIMING of
p. 365 with notes 4 and 5 for an external device.

What the tests expect of the firmware (an interface chosen here; the bus side is the source's)

  File     ../firmware/cbm_iec.pe, or the file named by CBM_IEC_FW. It runs on core 0: hart 0,
           and hart 1 as well if the file has the label hart1.
  Pins     P0 = ATN (the chip never drives it), P1 = CLK, P2 = DATA. Open collector: the chip
           pulls a line low or releases it, and never drives it high. All are released after
           the start.
  Host to chip (FIFO)
           The first byte after the start is the device address, 4 to 30. After it, two bytes
           for each byte the chip shall send as a talker: 0x00, or 0x01 for the last byte of a
           message (sent with EOI), then the byte. The host may queue them before or after the
           TALK command. While none is there the talker is not ready to send and keeps CLK low
           (TDA and TBB have no maximum).
  Chip to host (FIFO), two bytes per report
           0x00 b   data byte b received as a listener
           0x01 b   the same, received with EOI
           0x02 b   secondary address b after a LISTEN for this device
           0x03 b   secondary address b after a TALK for this device
           0x80 b   frame error: the listener did not accept byte b
           A secondary address is any command byte outside $20 to $5F that follows the LISTEN or
           TALK while ATN is still low; b is the byte as it was on the bus ($60, $E0 or $F0 +
           channel). LISTEN, TALK, UNLISTEN and UNTALK are not reported, nor is anything that is
           for another device, nor a byte cut short by ATN. After a frame error the chip sends
           nothing until the next TALK.
  A host that does not read may hold up ready for data (TH has no maximum), but not data accepted
  (TF) or the answer to ATN (TAT).
  Not judged: the order of a report and of data accepted on the bus, and what becomes of queued
  bytes that were not sent when ATN or a frame error ended a message (the tests start the
  firmware again before they use the talker after that).

Each test_cbm_iec_<name> runs case_<name> with the chip as the device. test_cbm_iec_model runs
all cases with the model device instead, without the chip, at typical times and at both ends of
the table; test_cbm_iec_model_controls plants one error at a time in the model device and each
must fail its case. Results are printed as 'IEC ...' lines: the measured times and the bytes on
the bus (c = under attention, e = with EOI).

External judge (heldout/judge_rules_blind3.md): the decoder `iec` of DSView commit 3b027abe on
the pins of the simulation, for test_cbm_iec_session:
  sigrok-cli -I vcd -i <tb.vcd> -P iec:data=p2:clk=p1:atn=p0 -A iec
Signals tb.p0 = ATN, tb.p1 = CLK, tb.p2 = DATA. Expected: SESSION below, for each byte the three
annotations items, gpib and eoi (eoi is a blank where SESSION has ""). That decoder takes
self.matched as a bit mask, as DSView's library gives it; the library of sigrok-cli 0.7.2 gives a
tuple, so there it runs in a subclass whose property `matched` returns sum(1 << i for the i that
matched). It needs a time between the rise of CLK (ready to send) and that of DATA (ready for
data), which every chip has and the model device at TH = 0 has not. CBM_IEC_VCD=<folder> writes
the three lines of every case as such a VCD.
"""
import os
import sys
from dataclasses import replace

import cocotb
from cocotb.triggers import FallingEdge, First, ReadOnly, Timer
from late_check import late_only_by_wait, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from cbm_iec_model import (LISTEN, R_DATA, R_EOI, R_FRAME_ERROR, R_LISTEN_SA, R_TALK_SA,  # noqa: E402
                           SA_CLOSE, SA_OPEN, SECONDARY, TALK, US, VCD_DIR, Bus, Controller, Device, HostLink,
                           c64, external, now)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("CBM_IEC_FW", os.path.join(HERE, "..", "firmware", "cbm_iec.pe"))
DEV = 8       # G p. 363: 8 is the VIC-1541 disk drive
PRINTER = 4   # G p. 363: 4 or 5 is the VIC-1525 printer; here the second device on the bus
PATTERN = [0x00, 0xFF, 0x55, 0x01, 0xCA]

# The Commodore 64 at both ends of the table. Where the table has no maximum the slow value is
# a choice; where it has one, the slow value stays 1 to 10 us inside it.
FAST = dict(ATN_WAIT=100, TH=1, TNE=5, TS=20, TV=20, TF=1, TR=20, TBB=100, TYE=200, TEI=60, TRY=1, TTK=20)
SLOW = dict(ATN_WAIT=1000, CLK_AFTER_ATN=200, TH=1000, TNE=195, TS=100, TV=60, TF=990, TR=100, TBB=300, TYE=600,
            TEI=300, TRY=59, TTK=99)

# test_cbm_iec_session on the bus: byte, and what the decoder prints for it (items, gpib, eoi).
SESSION = [
    (0x28, "28", "L8", ""),     # LISTEN 8
    (0xF2, "F2", "O2", ""),     # open channel 2
    (0x48, "48", "H", ""),
    (0x49, "49", "I", "EOI"),
    (0x3F, "3F", "UNL", ""),    # UNLISTEN
    (0x48, "48", "T8", ""),     # TALK 8
    (0x62, "62", "R2", ""),     # secondary address 2
    (0x4F, "4F", "O", ""),
    (0x4B, "4B", "K", ""),
    (0x0D, "0D", "CR", "EOI"),
    (0x5F, "5F", "UNT", ""),    # UNTALK
    (0x28, "28", "L8", ""),     # LISTEN 8
    (0xE2, "E2", "C2", ""),     # close channel 2
    (0x3F, "3F", "UNL", ""),    # UNLISTEN
]


def data_reports(data):
    """What a listener reports for a message whose last byte has EOI."""
    return [(R_EOI if k == len(data) - 1 else R_DATA, b) for k, b in enumerate(data)]


# ------------------------------------------------------------------ the device under test


class Rig:
    """The bus with the Commodore 64 model and the device under test, `who`."""

    def __init__(self, log, who):
        self.log, self.who = log, who
        self.bus = Bus()
        self.ctl = Controller(self.bus, who)
        self.others = []
        self.pos = 0

    async def start(self, addr):
        """(Re)start the device under test with this address, the bus idle."""
        self.ctl.release()
        self.ctl.t_quiet = None
        self.host = await self.start_device(addr)
        self.pos = 0
        await self.bus.wait(300)
        self.ctl.t_quiet = now()

    def other(self, addr, **kw):
        """A second (model) device on the bus."""
        follow = kw.pop("follow", None)
        d = Device(self.bus, f"dev{addr}", HostLink(self.bus, addr), external(**kw), follow=follow)
        self.others.append(d)
        self.ctl.devices.append(d.who)
        return d

    async def expect(self, want, what, ms=5):
        """The next reports of the device under test are these."""
        end = now() + ms * 1000 * US
        while len(self.host.rx) - self.pos < len(want) and now() < end:
            await self.bus.wait(50)
        got = self.host.rx[self.pos:self.pos + len(want)]
        assert got == want, f"{what}: reports {show(got)}, expected {show(want)}; {self.ctl.errors}"
        self.pos += len(want)

    async def finish(self, name):
        await self.bus.wait(500)
        self.ctl.check_quiet()
        self.log.info(f"IEC {name}: us {self.ctl.summary()}")
        self.log.info(f"IEC {name}: bus " + " ".join(f"{b:02X}{'c' * a}{'e' * e}" for b, a, e in self.ctl.wire))
        if VCD_DIR:
            self.bus.write_vcd(os.path.join(VCD_DIR, f"{self.who}_{name}.vcd"))
        assert self.host.rx[self.pos:] == [], f"reports nobody caused: {show(self.host.rx[self.pos:])}"
        assert not self.bus.ATN.moves(self.who, -1), "the device drives ATN; only the controller does (G p. 365)"
        assert not self.ctl.errors, f"{len(self.ctl.errors)} errors: {self.ctl.errors[:6]}"


def show(reports):
    return " ".join(f"{t:02x}:{v:02x}" for t, v in reports) or "none"


class ModelRig(Rig):
    """The model device in the chip's place. tm: its times; fault, lossy: planted errors."""

    def __init__(self, log, tm=None, fault=None):
        super().__init__(log, "dev")
        self.tm, self.fault, self.device = tm, fault, None

    async def start_device(self, addr):
        self.stop()
        link = HostLink(self.bus, addr)
        link.lossy = self.fault == "lossy"
        self.device = Device(self.bus, self.who, link, self.tm, self.fault)
        return link

    def stop(self):
        if self.device:
            self.device.stop()


class ChipHost:
    """The host side of the chip: one task on the SPI link that reads reports and feeds bytes."""

    def __init__(self, b, addr):
        self.b, self.raw, self.tx = b, [], [addr]
        self.paused, self.stopping = False, False
        self.task = cocotb.start_soon(self._serve())

    @property
    def rx(self):
        return list(zip(self.raw[0::2], self.raw[1::2]))

    def pause(self, on):
        """Do not read reports; bytes to send still go out."""
        self.paused = on

    def queue(self, data, eoi=True):
        for k, byte in enumerate(data):
            self.tx += [int(eoi and k == len(data) - 1), byte]

    async def stop(self):
        self.stopping = True
        await self.task

    async def _serve(self):
        b = self.b
        while not self.stopping:
            st = (await b.status())[3]
            n, room = st & 7, 4 - (st >> 4 & 7)
            if n and not self.paused:
                self.raw += (await b.xfer([0x21] + [0] * n))[1:]
            for _ in range(min(room, len(self.tx))):
                await b.xfer([0x20, self.tx.pop(0)])
            await Timer(40, unit="us")


class ChipRig(Rig):
    """The chip with the firmware under test. The lines of the Bus are wired to P0 to P2."""

    def __init__(self, dut):
        super().__init__(dut._log, "chip")
        self.b = Bench(dut)
        self.host = None
        self.low = [False] * 3   # what the models pull, as driven on the pins
        self.high = []           # (us, line) each time the chip drives a line high

    async def boot(self):
        assert os.path.isfile(FW), f"no firmware file {FW}"
        with open(FW, encoding="utf8") as f:
            self.text = f.read()
        self.harts = 3 if "hart1" in assemble(self.text)[1] else 1
        await self.b.start()
        self.bus.align = self._align
        self.bus.on_change = self._drive
        cocotb.start_soon(self._tap())

    async def _align(self):
        await FallingEdge(self.b.dut.clk)

    def _drive(self):
        for pin, line in enumerate(self.bus.lines):
            low = any(w != self.who for w in line.since)
            if low != self.low[pin]:
                self.low[pin] = low
                self.b.drive(pin, 0 if low else None)

    async def _tap(self):
        """The chip's own pin drivers, seen as one more side of the bus."""
        dut = self.b.dut
        while True:
            await ReadOnly()
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            for pin, line in enumerate(self.bus.lines):
                line.pull(self.who, (oe & ~out) >> pin & 1)
                if (oe & out) >> pin & 1:
                    self.high.append((now() / US, line.name))
            await First(dut.uio_oe.value_change, dut.uio_out.value_change)

    async def start_device(self, addr):
        if self.host:  # the program is loaded: stop, soft reset, run (as in Bench.run_program)
            await self.host.stop()
            for ctrl in (0, 4, self.harts):
                await self.b.xfer([0x01, ctrl])
        else:
            await self.b.run_program(text=self.text, harts=self.harts)
        return ChipHost(self.b, addr)

    async def finish(self, name):
        await super().finish(name)
        await self.host.stop()
        assert len(self.host.raw) % 2 == 0, f"half a report at the end: {self.host.raw[-1]:02x}"
        assert not self.high, f"the chip drives a line high (open collector, G schematic): {self.high[:4]}"


# ------------------------------------------------------------------ the cases


async def case_attention(rig):
    c = rig.ctl
    c.tm = c64(**FAST)
    for addr in (DEV, 30):
        await rig.start(addr)
        await c.listen(addr, SECONDARY | 15)
        await rig.expect([(R_LISTEN_SA, SECONDARY | 15)], f"LISTEN {addr}, secondary address 15")
        await c.unlisten(watch=True)
        for other in (addr ^ 0x02, addr ^ 0x10):  # one address bit away
            await c.off(LISTEN | other, watch=True)
            await c.off(TALK | other, watch=True)
        await c.listen(addr, SECONDARY)
        await rig.expect([(R_LISTEN_SA, SECONDARY)], f"LISTEN {addr}, secondary address 0")
        await c.unlisten(watch=True)
        await c.untalk(watch=True)
        assert rig.host.rx[rig.pos:] == [], f"reports nobody caused: {show(rig.host.rx[rig.pos:])}"


async def case_listen(rig):
    c = rig.ctl
    await rig.start(DEV)
    await c.listen(DEV, SECONDARY | 2)
    await c.write(PATTERN)
    await c.unlisten()
    await rig.expect([(R_LISTEN_SA, SECONDARY | 2)] + data_reports(PATTERN), "message")
    await c.listen(DEV)  # the secondary address is optional (G p. 279)
    await c.write([0x0D])
    await c.unlisten()
    await rig.expect(data_reports([0x0D]), "message of one byte, no secondary address")


async def case_listen_range(rig):
    c = rig.ctl
    await rig.start(DEV)
    for name, times in (("fast", FAST), ("slow", SLOW)):
        c.tm = c64(**times)
        await c.listen(DEV, SECONDARY | 1)
        await c.write([0xA5, 0x3C])
        await c.unlisten()
        await rig.expect([(R_LISTEN_SA, SECONDARY | 1)] + data_reports([0xA5, 0x3C]), f"{name} talker")


async def case_listen_holdoff(rig):
    c = rig.ctl
    c.tm = c64(**FAST)
    data = [0x31, 0x32, 0x33, 0x34, 0x35, 0x36]
    await rig.start(DEV)
    await c.listen(DEV)
    rig.host.pause(True)
    talker = cocotb.start_soon(c.write(data))
    await rig.bus.wait(6000)
    rig.host.pause(False)
    await talker
    await c.unlisten()
    await rig.expect(data_reports(data), "message to a slow host")


async def case_talk(rig):
    c = rig.ctl
    await rig.start(DEV)
    rig.host.queue(PATTERN)
    await c.talk(DEV, SECONDARY | 2)
    got = await c.read()
    assert got == [(b, k == len(PATTERN) - 1) for k, b in enumerate(PATTERN)], (got, c.errors)
    await c.untalk()
    await rig.expect([(R_TALK_SA, SECONDARY | 2)], "TALK")
    await c.talk(DEV)  # nothing to send yet
    await rig.bus.wait(1000)
    rig.host.queue([0x0D])
    got = await c.read()
    assert got == [(0x0D, True)], (got, c.errors)
    await c.untalk()


async def case_talk_range(rig):
    c = rig.ctl
    await rig.start(DEV)
    for name, times in (("fast", FAST), ("slow", SLOW)):
        c.tm = c64(**times)
        rig.host.queue([0xA5, 0x3C])
        await c.talk(DEV, SECONDARY | 1)
        got = await c.read()
        assert got == [(0xA5, False), (0x3C, True)], (name, got, c.errors)
        await c.untalk()
        await rig.expect([(R_TALK_SA, SECONDARY | 1)], f"{name} listener")


async def case_frame_error(rig):
    c = rig.ctl
    c.tm = c64(**FAST)
    await rig.start(DEV)
    rig.host.queue([0x41, 0x42, 0x43])
    await c.talk(DEV, SECONDARY)
    assert await c.get() == (0x41, False), c.errors
    assert await c.get(accept=False) == (0x42, False), c.errors
    await rig.expect([(R_TALK_SA, SECONDARY), (R_FRAME_ERROR, 0x42)], "byte that is not accepted")
    t0 = now()
    await rig.bus.wait(1500)
    pulls = [t for t, low in rig.bus.CLK.moves(rig.who, t0) if low]
    assert not pulls, f"the talker clocks on after the frame error at {pulls[0] / US:.1f} us"
    await c.untalk()
    await c.listen(DEV)
    await c.write([0x44])
    await c.unlisten()
    await rig.expect(data_reports([0x44]), "message after the frame error")


async def case_not_addressed(rig):
    c = rig.ctl
    c.tm = c64(**FAST)
    await rig.start(DEV)
    printer = rig.other(PRINTER, TDA=1200)  # not ready to send before the chip has to be off the bus
    await c.listen(PRINTER, SECONDARY | 7, judge=[True, False])
    await c.gone(rig.bus.ATN.log[-1][0])
    data = [0x50, 0x28, 0x48]  # data that look like LISTEN 8 and TALK 8
    await c.write(data, judge=False)
    await c.unlisten()
    assert printer.link.rx == [(R_LISTEN_SA, SECONDARY | 7)] + data_reports(data), show(printer.link.rx)
    printer.link.queue([0x28, 0x99])
    await c.talk(PRINTER, SECONDARY | 7, judge=[True, False])
    await c.gone(rig.bus.ATN.log[-1][0])
    got = await c.read(talker=printer.who)
    assert got == [(0x28, False), (0x99, True)], (got, c.errors)
    await c.untalk()
    await c.listen(DEV)
    await c.write([0x21])
    await c.unlisten()
    await rig.expect(data_reports([0x21]), "only the message for this device")


async def case_two_listeners(rig):
    c = rig.ctl
    data = [0x4A, 0xB7]
    await rig.start(DEV)
    # ready for data 100 us after CLK, so that EOI counted from the chip's own release and not
    # from the rise of DATA passes too: G does not say which it is with two listeners
    printer = rig.other(PRINTER, TH=100, follow=rig.who)
    c.co = [printer.who]
    await c.listen(PRINTER, SECONDARY | 7, judge=[True, False])
    await c.listen(DEV, SECONDARY | 2)
    await c.write(data)
    await c.unlisten()
    await rig.expect([(R_LISTEN_SA, SECONDARY | 2)] + data_reports(data), "message to two listeners")
    assert printer.link.rx == [(R_LISTEN_SA, SECONDARY | 7)] + data_reports(data), show(printer.link.rx)


async def case_listen_to_device(rig):
    c = rig.ctl
    data = [0x4A, 0xB7]
    await rig.start(DEV)
    printer = rig.other(PRINTER, TBB=1200)  # after the slowest data accepted of the chip
    printer.link.queue(data)
    c.tm = c64(TH=100)
    await c.listen(DEV, SECONDARY | 2)
    await c.talk(PRINTER, SECONDARY | 7, judge=[True, False])
    got = await c.read(talker=printer.who, co=rig.who)
    assert got == [(b, k == len(data) - 1) for k, b in enumerate(data)], (got, c.errors)
    await c.unlisten()
    await c.untalk()
    await rig.expect([(R_LISTEN_SA, SECONDARY | 2)] + data_reports(data), "message from another device")


async def case_atn_interrupts(rig):
    c = rig.ctl
    c.tm = c64(**FAST)
    for cut in ("gap", "ready", 3):  # the chip is the talker
        await rig.start(DEV)
        rig.host.queue([0x00, 0x00, 0x00, 0x00])
        await c.talk(DEV, SECONDARY)
        assert await c.get() == (0x00, False), c.errors
        if cut == "gap":
            await rig.bus.wait(30)
        else:
            await c.get(cut=cut)
        await c.untalk(watch=True)
        await c.listen(DEV, SECONDARY | 1)
        await rig.expect([(R_TALK_SA, SECONDARY), (R_LISTEN_SA, SECONDARY | 1)], f"ATN at {cut}")
    await rig.start(DEV)  # the chip is a listener
    await c.listen(DEV, SECONDARY | 1)
    await c.put(0x11)
    await c.put(0x22, cut=3)
    await c.listen(DEV, SECONDARY | 2)
    await c.write([0x33])
    await c.unlisten()
    await rig.expect([(R_LISTEN_SA, SECONDARY | 1), (R_DATA, 0x11), (R_LISTEN_SA, SECONDARY | 2), (R_EOI, 0x33)],
                     "ATN after bit 2 of a byte to the chip")


async def case_session(rig):
    c = rig.ctl
    c.tm = c64(ATN_WAIT=1000)  # K W1MS
    await rig.start(DEV)
    await c.listen(DEV, SA_OPEN | 2)  # K open OPENI
    await c.write(list(b"HI"))
    await c.unlisten()
    rig.host.queue(b"OK\r")
    await c.talk(DEV, SECONDARY | 2)
    got = await c.read()
    assert got == [(0x4F, False), (0x4B, False), (0x0D, True)], (got, c.errors)
    await c.untalk()
    await c.listen(DEV, SA_CLOSE | 2)  # K save CLSEI
    await c.unlisten()
    await rig.expect([(R_LISTEN_SA, 0xF2), (R_DATA, 0x48), (R_EOI, 0x49), (R_TALK_SA, 0x62), (R_LISTEN_SA, 0xE2)],
                     "session")
    assert [b for b, _, _ in c.wire] == [row[0] for row in SESSION], c.wire
    assert [e for _, _, e in c.wire] == [row[3] == "EOI" for row in SESSION], c.wire


CASES = {f.__name__[5:]: f for f in (
    case_attention, case_listen, case_listen_range, case_listen_holdoff, case_talk, case_talk_range,
    case_frame_error, case_not_addressed, case_two_listeners, case_listen_to_device, case_atn_interrupts,
    case_session)}


# ------------------------------------------------------------------ the model alone


async def run_model(dut, name, tm=None, fault=None, label=None):
    rig = ModelRig(dut._log, tm, fault)
    try:
        await CASES[name](rig)
        await rig.finish(label or name)
    finally:
        rig.stop()
        for d in rig.others:
            d.stop()


# The model device at the ends of the table (external device: notes 4 and 5)
DEVICE_TIMES = {
    "typical": {},
    "fast": dict(TAT=0, TH=0, TNE=0, TS=20, TV=60, TF=0, TBB=100, TYE=200, TEI=80, TRY=0, TDC=0, TDA=80, TFR=60),
    "slow": dict(TAT=1000, TH=3000, TNE=200, TS=200, TV=200, TF=1000, TBB=2000, TYE=1500, TEI=500, TRY=60, TDC=2000,
                 TDA=3000, TFR=500),
}


# With a second listener DATA rises later than the device releases it. G does not say from which
# TYE counts, so a device that counts from its own release passes too.
VARIANTS = [("own_eoi", "two_listeners"), ("own_eoi", "listen_to_device"), ("own_release", "two_listeners")]


@cocotb.test(timeout_time=20000, timeout_unit="ms")
@no_late_at_end
async def test_cbm_iec_model(dut):
    """The two sides of the model without the chip (no clock runs): the Commodore 64 and the
    model device pass every case, the device at typical, shortest and longest times, and with the
    other reading of TYE where two devices listen."""
    for label, times in DEVICE_TIMES.items():
        for name in CASES:
            await run_model(dut, name, external(**times), label=f"{label}_{name}")
    for variant, name in VARIANTS:
        await run_model(dut, name, external(TYE=200), variant, label=f"{variant}_{name}")


# One planted error of the model device and the case that must fail with it
CONTROLS = [
    ("msb_first", {}, "listen"), ("msb_first_sent", {}, "talk"), ("late_sample", {}, "listen"),
    ("no_eoi_response", {}, "listen"), ("eoi_not_reported", {}, "listen"), ("no_eoi_sent", {}, "talk"),
    ("any_address", {}, "attention"), ("no_unlisten", {}, "attention"), ("deaf_talker", {}, "atn_interrupts"),
    ("no_turnaround", {}, "talk"), ("data_with_clock", {}, "talk"), ("no_frame_error", {}, "frame_error"),
    ("own_release", {}, "listen_to_device"), ("lossy", {}, "listen_holdoff"),
    (None, dict(TAT=1010), "attention"), (None, dict(TF=1010), "listen"), (None, dict(TYE=190), "listen"),
    (None, dict(TYE=190), "listen_range"), (None, dict(TEI=60), "listen"), (None, dict(TFR=50), "listen"),
    (None, dict(TS=19), "talk"), (None, dict(TV=59), "talk"), (None, dict(TBB=99), "talk"),
    (None, dict(TNE=201), "talk"), (None, dict(TRY=61), "talk"), (None, dict(TDA=79), "talk"),
    (None, dict(TFR=59), "talk"),
]


@cocotb.test(timeout_time=20000, timeout_unit="ms")
@no_late_at_end
async def test_cbm_iec_model_controls(dut):
    """The cases can fail: each planted error of the model device fails the case named for it."""
    passed = []
    for fault, times, name in CONTROLS:
        label = fault or " ".join(f"{k}={v}" for k, v in times.items())
        try:
            await run_model(dut, name, replace(external(), **times), fault, label=f"control_{name}")
        except AssertionError as e:
            dut._log.info(f"IEC control {label} fails {name}: {str(e).splitlines()[0][:170]}")
        else:
            passed.append((label, name))
    assert not passed, f"planted errors that no check sees: {passed}"


# ------------------------------------------------------------------ the chip
# late_only_by_wait: every step of this bus waits for the other side or for the host, so the
# firmware's period timer runs on through those waits; the times are judged at the pins.


async def run_chip(dut, name):
    rig = ChipRig(dut)
    await rig.boot()
    await CASES[name](rig)
    await rig.finish(name)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_attention(dut):
    """A correct chip pulls DATA low within 1000 us of every ATN low, accepts the command bytes,
    reports a secondary address only after a LISTEN for its own address (8, then 30), and is off
    the bus after UNLISTEN, UNTALK and commands for addresses one bit away."""
    await run_chip(dut, "attention")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_listen(dut):
    """A correct chip, once addressed as a listener, takes bytes LSB first while CLK is high,
    accepts each within 1000 us, answers the late CLK of the last byte with the EOI response
    (after 200 us or more, for 80 us or more) and reports that byte with EOI."""
    await run_chip(dut, "listen")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_listen_range(dut):
    """A correct chip receives the same message from a talker at the shortest times of the table
    (20 us set-up, 20 us valid) and from a slow one that starts 195 us after ready for data, which
    is not yet EOI."""
    await run_chip(dut, "listen_range")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_listen_holdoff(dut):
    """A correct chip whose host does not read for 6 ms accepts each byte it was ready for in
    time and then holds DATA low (listener hold-off, no maximum) until there is room, so that no
    byte is lost."""
    await run_chip(dut, "listen_holdoff")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_talk(dut):
    """A correct chip takes over CLK after the controller has released ATN and CLK, holds it 80 us
    or more, sends the queued bytes LSB first with 20 us or more set-up and 60 us or more valid,
    keeps CLK high for the last one until the listener has given its EOI response, and waits with
    CLK low while the host has nothing to send."""
    await run_chip(dut, "talk")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_talk_range(dut):
    """A correct chip as a talker waits for the listener's edges and not for fixed times, so it
    works with a listener at the shortest times of the table and with one that is ready after 1 ms,
    accepts after 990 us and answers EOI after 600 us."""
    await run_chip(dut, "talk_range")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_frame_error(dut):
    """A correct chip as a talker that sees no data accepted within 1000 us reports a frame error
    with that byte, sends nothing more, and still answers the next attention."""
    await run_chip(dut, "frame_error")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_not_addressed(dut):
    """A correct chip leaves CLK and DATA alone and reports nothing while the Commodore 64 writes
    to and reads from another device, even for data bytes equal to its own LISTEN and TALK."""
    await run_chip(dut, "not_addressed")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_two_listeners(dut):
    """A correct chip that listens together with another device receives the whole message although
    DATA rises only when the slower of the two is ready."""
    await run_chip(dut, "two_listeners")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_listen_to_device(dut):
    """A correct chip stays a listener when another device is told to talk, does not take the
    clock edges of the turnaround (DATA is still low) for bits, and receives that device's message."""
    await run_chip(dut, "listen_to_device")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_atn_interrupts(dut):
    """A correct chip lets go of CLK and pulls DATA low within 1000 us when ATN falls while it
    talks (between bytes, ready to send, after 3 bits) or listens (after 3 bits), drops the cut
    byte and follows the new commands."""
    await run_chip(dut, "atn_interrupts")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@late_only_by_wait
async def test_cbm_iec_session(dut):
    """A correct chip goes through open, name, read and close of a channel as the KERNAL does them;
    the bytes on the bus are those of SESSION, which the external decoder must read as well."""
    await run_chip(dut, "session")
