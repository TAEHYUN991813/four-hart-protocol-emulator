# cbm_iec 펌웨어를 원문이 허용하는 시간 범위의 끝과 ATN 이 끼어드는 모든 단계에서 판정하는 경계 시험
# SPDX-License-Identifier: Apache-2.0
"""Edge tests of ../firmware/cbm_iec.pe with the frozen models of test_cbm_iec.py.

G = Commodore 64 Programmer's Reference Guide, 1982; the limits are the table on p. 365. Every case
runs with the chip (test_cbm_iec_edge_<name>) and, all in one test, with the reference device of the
frozen model (test_cbm_iec_edge_model), which shows that a case asks for nothing the model cannot do
(one case excepted, see there).
"""
import os

import cocotb
import test_cbm_iec as base
from cbm_iec_model import (LISTEN, R_DATA, R_EOI, R_FRAME_ERROR, R_LISTEN_SA, R_TALK_SA, SA_CLOSE, SECONDARY,
                           TALK, UNLISTEN, UNTALK, US, c64, external, now)
from late_check import late_only_by_wait, no_late_at_end

DEV, PRINTER = base.DEV, base.PRINTER

# G p. 365, every row the controller sets, at its minimum and at its maximum (where the table has none, long)
MIN = dict(ATN_WAIT=100, CLK_AFTER_ATN=1, TH=0, TNE=0, TS=20, TV=20, TF=0, TR=20, TBB=100, TYE=200, TEI=60, TRY=0,
           TTK=20)
MAX = dict(ATN_WAIT=1000, CLK_AFTER_ATN=200, TH=3000, TNE=200, TS=400, TV=400, TF=1000, TR=1000, TBB=2000,
           TYE=1500, TEI=1500, TRY=60, TTK=100)
FAST = base.FAST


async def case_listen_limits(rig):
    """Listener with the talker at both ends of TNE (200 is not yet EOI), TS, TV, TBB, TRY and TR."""
    c = rig.ctl
    await rig.start(DEV)
    for name, times, data in (("min", MIN, [0x80, 0x01, 0xFF, 0x00]), ("max", MAX, [0x7F, 0xFE])):
        c.tm = c64(**times)
        await c.listen(DEV, SECONDARY | 3)
        await c.write(data)
        await c.unlisten()
        await rig.expect([(R_LISTEN_SA, SECONDARY | 3)] + base.data_reports(data), f"talker at {name}")


async def case_talk_limits(rig):
    """Talker with the listener at both ends of TH, TF (1000 is not yet a frame error), TYE, TEI and TTK.
    TS is at least 60 us as well, which the mark of note 4 asks for where its text says TV."""
    c = rig.ctl
    await rig.start(DEV)
    for name, times, data in (("min", MIN, [0x80, 0x01, 0xFF, 0x00]), ("max", MAX, [0x7F, 0xFE])):
        c.tm = c64(**times)
        if name == "max" and isinstance(rig, base.ModelRig):
            c.tm.TF = 999  # the reference device gives up at 1000 us sharp, a tie with the listener
        rig.host.queue(data)
        await c.talk(DEV, SECONDARY | 3)
        got = await c.read()
        assert got == [(b, k == len(data) - 1) for k, b in enumerate(data)], (name, got, c.errors)
        await c.untalk()
        await rig.expect([(R_TALK_SA, SECONDARY | 3)], f"listener at {name}")
    assert min(c.stats["TS"]) >= 60, f"TS {min(c.stats['TS'])} us: below 60 by the mark of note 4"


async def case_frame_error_time(rig):
    """The talker gives the listener its whole 1000 us (note 3), after a last bit 0 and a last bit 1."""
    c = rig.ctl
    c.tm = c64(**FAST)
    for byte in (0x42, 0xC2):
        await rig.start(DEV)
        rig.host.queue([byte])
        await c.talk(DEV)
        assert await c.get(accept=False) == (byte, True), c.errors
        t0 = rig.bus.CLK.log[-1][0]
        assert await rig.bus.until(lambda: rig.bus.CLK.level, 2000), "CLK is still low 2 ms after the last bit"
        us = (now() - t0) / US
        rig.log.info(f"IEC frame error after {us:.1f} us")
        assert 1000 <= us < 1100, f"the talker gives up after {us:.1f} us, the listener has 1000 us"
        await rig.expect([(R_FRAME_ERROR, byte)], "frame error")
        await c.untalk()


async def case_talk_cut(rig):
    """ATN in every phase of a byte the chip sends: the byte that was not accepted comes first after the
    next TALK, and none is lost or sent twice. A controller that reads one byte per TALK cuts at
    "ready" every time."""
    c = rig.ctl
    c.tm = c64(**FAST)
    cuts = ["ready", 0, 1, 2, 3, 4, 5, 6, 7, "unaccepted", "eoi"]
    await rig.start(DEV)
    data = [0xA0 | k for k in range(len(cuts))]
    rig.host.queue(data)
    for k, cut in enumerate(cuts):
        await c.talk(DEV, SECONDARY)
        if cut == "unaccepted":
            assert await c.get(accept=False) == (data[k], False), c.errors
        elif cut == "eoi":  # the last byte: ATN while the listener gives its EOI response
            await c.get(cut="ready")
            rig.bus.DATA.pull(c.me, False)
            await rig.bus.wait(210)
            rig.bus.DATA.pull(c.me, True)
            await rig.bus.wait(20)
        else:
            await c.get(cut=cut)
        await c.untalk(watch=True)
        await rig.expect([(R_TALK_SA, SECONDARY)], f"TALK, cut at {cut}")
        await c.talk(DEV, SECONDARY)
        assert await c.get() == (data[k], k == len(cuts) - 1), (cut, c.errors)
        await rig.bus.wait(30)
        await c.untalk(watch=True)
        await rig.expect([(R_TALK_SA, SECONDARY)], f"TALK after the cut at {cut}")


async def case_listen_cut(rig):
    """ATN in every phase of a byte the chip receives: nothing of it is reported, the next message is whole."""
    c = rig.ctl
    c.tm = c64(**FAST)
    bus = rig.bus
    await rig.start(DEV)
    for cut in ("ready", 0, 1, 2, 3, 4, 5, 6, 7, "eoi", "after_eoi"):
        await c.listen(DEV, SECONDARY | 1)
        await rig.expect([(R_LISTEN_SA, SECONDARY | 1)], f"LISTEN before the cut at {cut}")
        if cut in ("ready", "eoi", "after_eoi"):
            await bus.wait_since(c.t_acc, c.tm.TBB)
            bus.CLK.pull(c.me, False)
            assert await bus.until(lambda: bus.DATA.level, 5000), "no ready for data"
            if cut == "ready":
                await bus.wait(50)
            else:
                assert await bus.until(lambda: not bus.DATA.level, 5000), "no EOI response"
                if cut == "eoi":
                    await bus.wait(30)
                else:
                    assert await bus.until(lambda: bus.DATA.level, 5000), "the EOI response does not end"
                    await bus.wait(5)
        else:
            await c.put(0x5A, cut=cut)
        await c.listen(DEV, SECONDARY | 2)
        await c.write([0x33])
        await c.unlisten()
        await rig.expect([(R_LISTEN_SA, SECONDARY | 2), (R_EOI, 0x33)], f"message after the cut at {cut}")


async def case_host_asleep(rig):
    """A host that does not read for 5 ms while attentions come and go: no report is lost, and a
    ready to send that came while the chip waited for the host is still answered."""
    c = rig.ctl
    c.tm = c64(**FAST)
    await rig.start(DEV)
    rig.host.pause(True)
    want = []

    async def closes():
        for k in range(5):
            await c.listen(DEV, SA_CLOSE | k)
            want.append((R_LISTEN_SA, SA_CLOSE | k))
            await c.unlisten()

    task = cocotb.start_soon(closes())
    await rig.bus.wait(9000)
    assert not task.done(), "five reports fit into the chip"
    rig.host.pause(False)
    await task
    await rig.expect(want, "secondary addresses")
    rig.host.pause(True)
    for k in range(2):  # fill the FIFO, so that the report of the TALK has to wait
        await c.listen(DEV, SA_CLOSE | k)
        await c.unlisten()
    rig.host.queue([0x5C])
    task = cocotb.start_soon(c.talk(DEV, SECONDARY | 4))
    await rig.bus.wait(5000)
    rig.host.pause(False)
    await task
    assert await c.get() == (0x5C, True), c.errors
    await c.untalk()
    await rig.expect([(R_LISTEN_SA, SA_CLOSE), (R_LISTEN_SA, SA_CLOSE | 1), (R_TALK_SA, SECONDARY | 4)], "TALK")


async def case_byte_values(rig):
    """A single 1 and a single 0 in every bit place, both ways."""
    c = rig.ctl
    c.tm = c64(**FAST)
    data = [1 << k for k in range(8)] + [0xFF ^ 1 << k for k in range(8)]
    await rig.start(DEV)
    await c.listen(DEV)
    await c.write(data)
    await c.unlisten()
    await rig.expect(base.data_reports(data), "listener")
    rig.host.queue(data)
    await c.talk(DEV)
    got = await c.read()
    assert got == [(b, k == len(data) - 1) for k, b in enumerate(data)], (got, c.errors)
    await c.untalk()


async def case_addresses(rig):
    """The lowest address, 4, and both sides of bit 4 of the address: only its own commands count."""
    c = rig.ctl
    c.tm = c64(**FAST)
    for addr in (4, 15, 16):
        await rig.start(addr)
        await c.listen(addr, SECONDARY | 9)
        await c.write([addr])
        await c.unlisten()
        for bit in (1, 4, 8):
            await c.off(LISTEN | addr ^ bit, watch=True)
        rig.host.queue([0x40 | addr])
        await c.talk(addr, SECONDARY | 9)
        assert await c.get() == (0x40 | addr, True), c.errors
        await c.untalk()
        await rig.expect([(R_LISTEN_SA, SECONDARY | 9), (R_EOI, addr), (R_TALK_SA, SECONDARY | 9)], f"address {addr}")


async def case_talker_cut_by_atn(rig):
    """The chip listens to another device, which ATN cuts while it holds CLK low; that device lets go of CLK
    `slow` us after ATN and the controller takes CLK later still (G Figure 6-4: both inside TAT, no number). The
    rise of CLK in between is no ready to send."""
    c, bus = rig.ctl, rig.bus
    await rig.start(DEV)
    printer = rig.other(PRINTER, TBB=1200)

    async def let_go(us):  # the model device lets go of CLK at once, so its CLK is held on for it
        await bus.until(lambda: not bus.ATN.level)
        await bus.wait(us)
        bus.CLK.pull("cut", False)

    for slow, after in ((5, 20), (50, 200)):
        c.tm = c64(CLK_AFTER_ATN=after, TH=100)
        printer.link.queue([0x4A, 0xB7])
        await c.listen(DEV, SECONDARY | 2)
        await c.talk(PRINTER, SECONDARY | 7, judge=[True, False])
        await c.get(talker=printer.who, co=rig.who, cut=3)
        bus.CLK.pull("cut", True)
        cocotb.start_soon(let_go(slow))
        await c.attention([UNTALK, LISTEN | DEV, SECONDARY | 5])
        bus.ATN.pull(c.me, False)
        await c.write([0x66])
        await c.unlisten()
        await rig.expect([(R_LISTEN_SA, SECONDARY | 2), (R_LISTEN_SA, SECONDARY | 5), (R_EOI, 0x66)],
                         f"CLK let go {slow} us and taken {after} us after ATN")
        del printer.link.tx[:]


async def case_two_listeners_eoi(rig):
    """The other listener gives its EOI response on its own: at the shortest times of the table (200 and
    80 us) and after the chip has begun (300 us). The talker must see one EOI response."""
    c = rig.ctl
    await rig.start(DEV)
    for tye, addr in ((200, PRINTER), (300, PRINTER + 1)):
        printer = rig.other(addr, TYE=tye, TEI=80)
        c.co = [printer.who]
        await c.listen(addr, SECONDARY | 7, judge=[True, False])
        await c.listen(DEV, SECONDARY | 2)
        await c.write([0x4A, 0xB7])
        await c.unlisten()
        want = base.data_reports([0x4A, 0xB7])
        await rig.expect([(R_LISTEN_SA, SECONDARY | 2)] + want, f"other listener with TYE {tye}")
        assert printer.link.rx == [(R_LISTEN_SA, SECONDARY | 7)] + want, base.show(printer.link.rx)


async def case_one_attention(rig):
    """Several commands under one ATN: LISTEN for the chip and then for another device, whose secondary
    address is not the chip's (G p. 362: any number of devices can listen); and TALK for the chip and then
    for another device (only one can talk)."""
    c = rig.ctl
    c.tm = c64(**FAST)
    bus = rig.bus
    await rig.start(DEV)
    printer = rig.other(PRINTER, TDA=1200)
    c.co = [printer.who]
    await c.attention([LISTEN | DEV, SECONDARY | 1, LISTEN | PRINTER, SECONDARY | 2])
    bus.ATN.pull(c.me, False)
    await c.write([0x61, 0x62])
    await c.unlisten()
    await rig.expect([(R_LISTEN_SA, SECONDARY | 1), (R_DATA, 0x61), (R_EOI, 0x62)], "two LISTEN under one ATN")
    assert printer.link.rx == [(R_LISTEN_SA, SECONDARY | 2), (R_DATA, 0x61), (R_EOI, 0x62)], printer.link.rx
    c.co = []
    rig.host.queue([0x11])
    printer.link.queue([0x77])
    await c.attention([TALK | DEV, SECONDARY | 3])
    await c.talk(PRINTER, SECONDARY | 4, judge=[True, False])
    await c.gone(bus.ATN.log[-1][0])
    assert await c.get(talker=printer.who) == (0x77, True), c.errors
    await c.untalk()
    await c.attention([UNLISTEN, UNTALK, TALK | DEV])
    bus.DATA.pull(c.me, True)
    bus.ATN.pull(c.me, False)
    await bus.wait(c.tm.TTK)
    bus.CLK.pull(c.me, False)
    t0 = now()
    assert await bus.until(lambda: not bus.CLK.level, 5000), "no turnaround"
    c.check("TDC", now() - t0)
    c.t_clk_low = now()
    assert await c.get() == (0x11, True), c.errors
    await c.untalk()
    await rig.expect([(R_TALK_SA, SECONDARY | 3)], "TALK")


CASES = {f.__name__[5:]: f for f in (
    case_listen_limits, case_talk_limits, case_frame_error_time, case_talk_cut, case_listen_cut, case_host_asleep,
    case_byte_values, case_addresses, case_talker_cut_by_atn, case_two_listeners_eoi, case_one_attention)}


@cocotb.test(timeout_time=20000, timeout_unit="ms")
@no_late_at_end
async def test_cbm_iec_edge_model(dut):
    """The reference device of the frozen model passes every edge case but one: in host_asleep it waits for its
    host in _commands() and does not see the controller's ready to send that comes meanwhile."""
    for name, case in CASES.items():
        if name == "host_asleep":
            continue
        rig = base.ModelRig(dut._log, external(TAT=5) if name == "talk_cut" else external())
        try:
            await case(rig)
            await rig.finish(f"edge_{name}")
        finally:
            rig.stop()
            for d in rig.others:
                d.stop()


def trace(rig):
    """The end of a failed run: the bytes on the bus, the raw reports and the last moves of every side."""
    log = rig.log.info
    log("TRACE bus " + " ".join(f"{b:02X}{'c' * a}{'e' * e}" for b, a, e in rig.ctl.wire))
    log("TRACE reports " + " ".join(f"{b:02x}" for b in rig.host.raw) + f", not sent {rig.host.tx}")
    moves = sorted((t, ln.name, who, low) for ln in rig.bus.lines for t, who, low in ln.who)
    for t, name, who, low in moves[-int(os.environ.get("CBM_IEC_TRACE", "60")):]:
        log(f"TRACE {t / US:10.2f} {name:4} {who:5} {'low' if low else 'release'}")


@cocotb.test(timeout_time=400, timeout_unit="ms", skip="CBM_IEC_CASE" not in os.environ)
@late_only_by_wait
async def test_cbm_iec_edge_debug(dut):
    """Not a test: the frozen case CBM_IEC_CASE with a trace when it fails."""
    await _run_chip(dut, os.environ["CBM_IEC_CASE"], base.CASES[os.environ["CBM_IEC_CASE"]])


async def _run_chip(dut, name, case):
    rig = base.ChipRig(dut)
    await rig.boot()
    try:
        await case(rig)
        await rig.finish(name)
    except AssertionError:
        trace(rig)
        raise


def _chip_test(name, case):
    @cocotb.test(name=f"test_cbm_iec_edge_{name}", timeout_time=400, timeout_unit="ms")
    @late_only_by_wait
    async def run(dut):
        await _run_chip(dut, f"edge_{name}", case)
    run.__doc__ = case.__doc__
    return run


for _name, _case in CASES.items():
    globals()[f"test_cbm_iec_edge_{_name}"] = _chip_test(_name, _case)
