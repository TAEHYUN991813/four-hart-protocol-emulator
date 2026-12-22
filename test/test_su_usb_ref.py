# Protocol Block(pe_pblock)을 USB full speed 프리셋으로 설정해 보낸 패킷의 핀(D+, D-, oe)을 옛 pe_usb_fs 기준 파형과 half clock 단위로 맞대는 시험
"""G4 pin-exact comparison (PE_SU_ABSORB_PLAN 19.3): the old USB transmitter's traces
(docs/line_unit_record/usb_ref_trace_pe_usb_fs.json, test_usb_ref_trace.py) against pe_pblock
set up as USB full speed with generic settings only: table mode, differential lanes 0 and 1
(D+, D-), NRZI codes, one-segment bits of 25/3 half clocks (DIVI 8, k 1, M 3, finit 2, CLK
half-clock units), stuffing 'a 0 after six 1s', SYNC as the data byte 0x80.

Run: make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_usb_ref
Each half clock after the first K the pins (D+, D-, oe) are compared with the reference."""
import json
import os

import cocotb
from cocotb.triggers import Edge, ReadOnly, RisingEdge, Timer

from test_su import (CK, CLKC, CT, CTRL, DIVI, DIVK, DIVM, L2, LEN, LVL, M_TBL, PINS, SMP, STUF, TXD,
                     W00, W01, W10, W11, Su, clkc, ctrl, lens, pins, stuf)

HERE = os.path.dirname(os.path.abspath(__file__))
REF = json.load(open(os.path.join(HERE, "..", "docs", "line_unit_record", "usb_ref_trace_pe_usb_fs.json")))


def changes(rows):
    """(half clock, D+, D-, oe) rows -> the rows where a value changed, from the first K."""
    out, last = [], None
    for r in rows:
        if r[1:4] != last:
            out.append(r[:4])
            last = r[1:4]
    k = next(i for i, r in enumerate(out) if r[1] == 0 and r[2] == 1 and r[3] == 1)
    h0 = out[k][0]
    return [(r[0] - h0,) + tuple(r[1:]) for r in out], k


async def send(dut, su, data):
    rows, h = [], 0
    run = [True]

    async def sample():
        nonlocal h
        while run[0]:
            await Edge(dut.clk)
            await ReadOnly()
            po, oe = int(dut.pin_out.value), int(dut.pin_oe.value)
            rows.append((h, po & 1, (po >> 1) & 1, oe & 1, int(dut.dut.fine_tsel.value)))
            h += 1
    t = cocotb.start_soon(sample())
    await Timer(1, unit="ns")
    for reg, b in data:
        await su.w(reg, b)
    await su.idle()
    for _ in range(60):
        await RisingEdge(dut.clk)
    run[0] = False
    await Timer(1, unit="ns")
    t.kill()
    return rows


RAW = 31
# EOP: raw entries (lane values for one unit): SE0 restarting the fraction on the bit grid,
# SE0, J; the lanes are released at the end of the frame (PINS bit 7)
EOP = [(RAW, 0x80), (RAW, 0x00), (RAW, 0x01)]


async def compare(dut, su, name, data, pinsval):
    """Send data with PINS = pinsval; return (differences, got rows, reference rows) from the
    row where the pins are first enabled up to the EOP, times from the first K."""
    await su.cfg([(CTRL, 0), (PINS, pinsval), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                  (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                  (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                  (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
    for _ in range(20):
        await RisingEdge(dut.clk)
    rows = await send(dut, su, data)
    got, _ = changes(rows)
    ref, _ = changes([tuple(r[:4]) for r in REF[name]["trace"]])
    want = [r for r in ref if r[0] >= next(x[0] for x in ref if x[3] == 1)]
    e0 = next(x[0] for x in got if x[3] == 1)
    have = [r for r in got if r[0] >= e0][:len(want)]
    diff = [(a, b) for a, b in zip(have, want) if a != b] + ([("length", len(have), len(want))] if len(have) != len(want) else [])
    return diff, have, want


@cocotb.test()
async def test_su_usb_ack_vs_ref(dut):
    """ACK (SYNC, PID 0xD2) up to the EOP against the old unit, with PINS bit 7 (released
    between frames at the idle level) and bit 3 (enabled one clock before the first bit):
    without them, with bit 7 alone, and with both; only the last must match, up to the pins
    being released after the EOP."""
    su = Su(dut)
    await su.start()
    res = {}
    for label, pv in (("none", 0x00), ("bit7", 0x80), ("bit7+bit3", 0x88)):
        diff, have, want = await compare(dut, su, "ack", [(TXD, 0x80), (TXD, 0xD2)] + EOP, pv)
        res[label] = diff
        dut._log.info(f"SU USB ACK vs ref, PINS {pv:#04x} ({label}): {len(diff)} differences {diff[:4]}; "
                      f"got {have[:4]} ref {want[:4]}")
    assert not res["bit7+bit3"], res["bit7+bit3"][:6]


def crc16_usb(data):
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ (0xA001 if c & 1 else 0)
    return c ^ 0xFFFF


def packet(name):
    """The bytes after SYNC that the old unit sent for this reference case."""
    r = REF[name]
    if r["tx_len"] & 0x80:
        n = r["tx_len"] & 0x0F
        return [((~n & 0x0F) << 4) | n]
    data = r["data"]
    if r["crc_en"] and (data[0] & 3) == 3:
        c = crc16_usb(data[1:])
        return data + [c & 0xFF, c >> 8]
    return data


@cocotb.test()
async def test_su_usb_all_vs_ref(dut):
    """All six reference cases (three handshakes, DATA0 of 3 bytes, DATA0 with stuff bits,
    a DATA1 PID with an empty payload): SYNC, the bytes, CRC16 as data bytes, the EOP as raw
    entries; PINS bits 7 and 3. Every change of D+, D- and the enable from the first enable
    to the release must match the old unit to the half clock."""
    su = Su(dut)
    await su.start()
    bad = {}
    for name in REF:
        data = [(TXD, 0x80)] + [(TXD, b) for b in packet(name)] + EOP
        diff, have, want = await compare(dut, su, name, data, 0x88)
        dut._log.info(f"SU USB {name} vs ref: {len(want)} changes, {len(diff)} differences {diff[:3]}")
        if diff:
            bad[name] = diff[:4]
    assert not bad, bad


def tsel_changes(rows, k0, shift, lo, hi):
    """The tsel value at half clock lo (from the first K, after the shift) and every change
    after it up to hi: [(time, tsel)]."""
    pts = [(r[0] - k0 + shift, r[4]) for r in rows]
    first = [v for t, v in pts if t <= lo][-1]
    out, last = [(lo, first)], first
    for t, v in pts:
        if lo < t <= hi and v != last:
            out.append((t, v))
            last = v
    return out


@cocotb.test()
async def test_su_usb_tsel_vs_ref(dut):
    """The fine tap select against the old unit's tsel, every case: the same values at the
    same pad times. On the chip the pins of pe_pblock pass the pad register (one clock more than
    the old unit's) and fine_tsel does not, so here its changes are compared one clock (two
    half clocks) earlier than they appear on this bench."""
    su = Su(dut)
    await su.start()
    bad = {}
    for name in REF:
        data = [(TXD, 0x80)] + [(TXD, b) for b in packet(name)] + EOP
        await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x03), (DIVI, 8), (DIVK, 1),
                      (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                      (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                      (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
        for _ in range(20):
            await RisingEdge(dut.clk)
        rows = await send(dut, su, data)
        k = next(r[0] for r in rows if r[1] == 0 and r[2] == 1 and r[3] == 1)
        kr = next(r[0] for r in REF[name]["trace"] if r[1] == 0 and r[2] == 1 and r[3] == 1)
        end = max(r[0] for r in REF[name]["trace"]) - kr
        got = tsel_changes(rows, k, -2, -2, end)
        ref = tsel_changes(REF[name]["trace"], kr, 0, -2, end)
        i = next((j for j, (a, b) in enumerate(zip(got, ref)) if a != b), min(len(got), len(ref)))
        dut._log.info(f"SU USB {name} tsel vs ref: {len(got)}/{len(ref)} changes, first difference at {i}: "
                      f"got {got[max(0, i - 2):i + 4]} ref {ref[max(0, i - 2):i + 4]}")
        if got != ref:
            bad[name] = (got[:10], ref[:10])
    assert not bad, bad


@cocotb.test()
async def test_su_usb_raw_deadline(dut):
    """How late the hart may push the EOP's raw entries (they must be in the TX FIFO, two
    entries deep, one clock before the boundary where they are taken: the next bit is
    precomputed into a register): for every case the clock of each push, the clock its entry
    was taken, and the slack (taken - 1 - pushed) for the raw entries, in clocks."""
    su = Su(dut)
    await su.start()
    rep = {}
    for name in REF:
        await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                      (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                      (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                      (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
        for _ in range(20):
            await RisingEdge(dut.clk)
        pushes, pops, c, run = [], [], [0], [True]

        async def watch():
            while run[0]:
                await RisingEdge(dut.clk)
                await ReadOnly()
                c[0] += 1
                if int(dut.dut.tpush.value) and not int(dut.dut.fpush.value):
                    pushes.append((c[0], int(dut.sel.value)))
                if int(dut.dut.tpop.value):
                    pops.append(c[0])
        w = cocotb.start_soon(watch())
        await Timer(1, unit="ns")
        for reg, b in [(TXD, 0x80)] + [(TXD, b) for b in packet(name)] + EOP:
            await su.w(reg, b)
        await su.idle()
        run[0] = False
        await RisingEdge(dut.clk)
        w.kill()
        await Timer(1, unit="ns")
        raw = [(p, q) for (p, sel), q in zip(pushes, pops) if sel == RAW]
        rep[name] = [q - 1 - p for p, q in raw]
        dut._log.info(f"SU USB {name} raw entries: pushed at {[p for p, _ in raw]}, taken at {[q for _, q in raw]}, "
                      f"slack {rep[name]} clocks; TX FIFO depth 2")
    assert all(len(v) == 3 and min(v) >= 1 for v in rep.values()), rep   # in the FIFO one clock before


async def send_late(dut, su, name, raw_at):
    """One reference case with the EOP's raw entries pushed late: raw entry i is written at
    the first hart slot at or after clock raw_at[i] (counted from the clock of the first write;
    None = as early as possible). Returns (pin rows, [(pushed, taken)] of the raw entries, in
    the same clock count)."""
    await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                  (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                  (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                  (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
    for _ in range(20):
        await RisingEdge(dut.clk)
    await su.tick()
    t0 = su.clock_now()
    rows, pushes, pops, run, h = [], [], [], [True], [0]

    async def sample():
        while run[0]:
            await Edge(dut.clk)
            await ReadOnly()
            po, oe = int(dut.pin_out.value), int(dut.pin_oe.value)
            rows.append((h[0], po & 1, (po >> 1) & 1, oe & 1))
            h[0] += 1
            if int(dut.clk.value):
                c = su.clock_now() - t0
                if int(dut.dut.tpush.value) and not int(dut.dut.fpush.value):
                    pushes.append((c, int(dut.sel.value)))
                if int(dut.dut.tpop.value):
                    pops.append(c)
    t = cocotb.start_soon(sample())
    for reg, b in [(TXD, 0x80)] + [(TXD, b) for b in packet(name)]:
        await su.w(reg, b)
    for (reg, b), at in zip(EOP, raw_at):
        while at is not None and su.clock_now() - t0 < at - 1:
            await RisingEdge(dut.clk)
        await su.w(reg, b)
    await su.idle()
    for _ in range(60):
        await RisingEdge(dut.clk)
    run[0] = False
    await Timer(1, unit="ns")
    t.kill()
    raw = [(p, q) for (p, sel), q in zip(pushes, pops) if sel == RAW]
    return rows, raw


@cocotb.test()
async def test_su_usb_raw_late_push(dut):
    """G4 follow-up 2 (2), the deadline edge of the raw entries in the frozen-tap part (PE_SU_
    ABSORB_PLAN 22): each EOP raw entry is pushed at the latest hart slot that still leaves it
    in the TX FIFO one clock before the boundary where it is taken (slack taken - 1 - pushed
    of 1 or 2: hart slots are every second clock), and then one slot later (slack 0 or -1).
    On time, every pin change matches the old unit to the half clock; one slot late, the
    entry is not there one clock before its boundary, so the frame ends there (the lanes are
    released) and the pins differ from the reference: the deadline is the rule of docs/pblock.md,
    not a margin of the test."""
    su = Su(dut)
    await su.start()
    name = "data0_3"
    ref, _ = changes([tuple(r[:4]) for r in REF[name]["trace"]])
    want = [r for r in ref if r[0] >= next(x[0] for x in ref if x[3] == 1)]

    def diff_of(rows):
        got, _ = changes(rows)
        e0 = next(x[0] for x in got if x[3] == 1)
        have = [r for r in got if r[0] >= e0][:len(want)]
        return [(a, b) for a, b in zip(have, want) if a != b] + ([("length", len(have), len(want))] if len(have) != len(want) else [])

    rows, raw = await send_late(dut, su, name, [None, None, None])
    assert not diff_of(rows) and len(raw) == 3, (diff_of(rows)[:3], raw)
    taken = [q for _, q in raw]
    dut._log.info(f"SU USB late push {name}: early pushes {[p for p, _ in raw]}, taken at {taken}")
    for i in range(3):
        for late, ok in ((0, True), (2, False)):
            at = [None] * 3
            last = taken[i] - 2          # latest push clock: in the FIFO from taken - 1 (slack 1)
            at[i] = last - (last % 2) + late   # hart slots are the even clocks
            rows, r2 = await send_late(dut, su, name, at)
            d = diff_of(rows)
            slack = [q - 1 - p for p, q in r2]
            dut._log.info(f"SU USB late push entry {i} {'on time' if ok else 'one slot late'}: "
                          f"pushed/taken {r2}, slack {slack}, {len(d)} differences {d[:2]}")
            if ok:
                assert not d and 1 <= slack[i] <= 2, (i, r2, d[:3])
            else:
                assert d, (i, r2)


def unit_levels(rows):
    """The pins (D+, D-) in the middle of each 25/3 half-clock unit from the first enable, as
    J (1, 0), K (0, 1), 0 (0, 0) or 1 (1, 1), while the lanes are enabled."""
    e0 = next(i for i, r in enumerate(rows) if r[3])
    out, h = [], 4.0
    while e0 + int(h) < len(rows) and rows[e0 + int(h)][3]:
        r = rows[e0 + int(h)]
        out.append({(1, 0): "J", (0, 1): "K", (0, 0): "0", (1, 1): "1"}[(r[1], r[2])])
        h += 25 / 3
    return "".join(out)


@cocotb.test()
async def test_su_raw_then_code(dut):
    """G4 follow-up 2 (1), a raw entry in the middle of a frame (PE_SU_ABSORB_PLAN 22, director
    decision (B) 2026-11-25): after a raw entry the table code goes on from the lane 0 value
    the raw entry put on the pin. With the USB settings (NRZI: 0 = change, 1 = keep), SYNC,
    one raw entry with lanes (lane 0, lane 1) = 01, 10, 00 or 11, then the byte 0x00: the
    first bit after the raw unit is the other level of lane 0 (D+), and then the levels
    alternate. Before this rule the code went on as if the raw entry's data bit 0 were a
    coded bit, so after J (raw 0x01, data bit 0 = 1, keep) the next 0 was J again.
    Stuffing: a raw entry restarts the stuffing run (five 1s, raw, five 1s: no stuff bit)."""
    su = Su(dut)
    await su.start()
    bad = []
    for raw, lane0 in ((0x01, 1), (0x02, 0), (0x00, 0), (0x03, 1)):
        await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                      (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                      (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                      (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
        for _ in range(20):
            await RisingEdge(dut.clk)
        lv = unit_levels(await send(dut, su, [(TXD, 0x80), (RAW, raw), (TXD, 0x00)]))
        after = lv[9:17]
        first = "K" if lane0 else "J"
        want = "".join(first if i % 2 == 0 else ("J" if first == "K" else "K") for i in range(8))
        dut._log.info(f"SU raw 0x{raw:02x} then 0x00: units {lv} (after the raw unit {after}, want {want})")
        if lv[:8] != "KJKJKJKK" or after != want:
            bad.append((raw, lv))
    await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                  (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                  (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                  (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
    for _ in range(20):
        await RisingEdge(dut.clk)
    lv = unit_levels(await send(dut, su, [(TXD, 0xF8), (RAW, 0x01), (TXD, 0x1F)]))
    dut._log.info(f"SU raw between five 1s and five 1s: {len(lv)} units {lv}")
    if len(lv) != 17:   # 8 + raw + 8, no stuff bit
        bad.append(("stuff run", lv))
    assert not bad, bad


@cocotb.test()
async def test_su_raw_restart_mid_frame(dut):
    """G4 follow-up 2 (1), a raw entry with bit 7 (restart the fraction) that is not an EOP: in
    the middle of a frame (SYNC, three data bytes so the fraction is at another phase, then
    raw 0x81, then 0x00 0x00) the raw unit itself still has the running fraction's length,
    and the units after it are the units of a new frame from unit 1 (25/3 half clocks with
    finit 2: 9, 8, 8, 9, ...), measured as the gaps in half clocks between pin changes
    (every bit of 0x00 changes the line). The frame units come from a frame that starts with
    raw 0x01 (its first gap includes the one-clock lead of PINS bit 3, 2 half clocks).
    Without bit 7 (raw 0x01 in the middle) the units follow the running fraction and differ
    (a control that the comparison sees the phase)."""
    su = Su(dut)
    await su.start()

    async def gaps(data, skip):
        await su.cfg([(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
                      (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                      (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
                      (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))])
        for _ in range(20):
            await RisingEdge(dut.clk)
        rows = await send(dut, su, data)
        ch, last = [], None
        for r in rows:
            if r[3] and r[1:3] != last:
                ch.append(r[0])
            last = r[1:3] if r[3] else None
        return [b - a for a, b in zip(ch, ch[1:])][skip:skip + 16]

    head = [(TXD, 0x80), (TXD, 0x00), (TXD, 0x00), (TXD, 0x00)]
    # after SYNC (KJKJKJKK: 7 changes) and three 0x00 (24 changes) the raw unit starts
    ref = await gaps([(RAW, 0x01), (TXD, 0x00), (TXD, 0x00)], 0)
    mid = await gaps(head + [(RAW, 0x81), (TXD, 0x00), (TXD, 0x00)], 31)
    ctl = await gaps(head + [(RAW, 0x01), (TXD, 0x00), (TXD, 0x00)], 31)
    units = [ref[0] - 2] + ref[1:]          # the frame's units 1, 2, ... (lead removed)
    dut._log.info(f"SU raw restart: frame units {units}, after a mid-frame raw with bit 7 {mid[1:]}, "
                  f"without bit 7 {ctl[1:]} (raw units {mid[0]}, {ctl[0]})")
    assert mid[1:] == units[:15] and ctl[1:] != units[:15], (units, mid, ctl)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_usb_raw_hold(dut):
    """G7: a raw entry holds its lane values for 1 + wdata[6:2] units (PE_SU_ABSORB_PLAN 2,
    'set lane values + a hold length'). With the USB settings, the EOP as one SE0 entry held for
    two units (0x80 | 1 << 2) and J gives the same pins at every half clock as the three one-unit
    entries of EOP; an SE0 held for 32 units with the fraction restart lasts 267 half clocks
    (units 9, 8, 8 from finit 2: ten groups of 25 and 9 + 8); a hold does not restart the
    fraction again (the units after the first follow the running fraction)."""
    su = Su(dut)
    await su.start()
    cfg = [(CTRL, 0), (PINS, 0x88), (CLKC, clkc(didle=1) | 0x02), (DIVI, 8), (DIVK, 1),
           (DIVM, 3), (29, 2), (W00, 1), (W01, 0), (W10, 1), (W11, 0),
           (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, 6)), (SMP, 0x00),
           (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L2, lsb=1))]

    async def run(entries):
        await su.cfg(cfg)
        for _ in range(20):
            await RisingEdge(dut.clk)
        rows = await send(dut, su, entries)
        first = next(i for i, r in enumerate(rows) if r[3])
        return [r[1:4] for r in rows[first:]]

    old = await run([(TXD, 0x80), (TXD, 0xA5)] + EOP)
    new = await run([(TXD, 0x80), (TXD, 0xA5), (RAW, 0x80 | 1 << 2), (RAW, 0x01)])
    long = await run([(TXD, 0x80), (RAW, 0x80 | 31 << 2), (RAW, 0x01)])
    se0 = [i for i, r in enumerate(long) if r[0] == 0 and r[1] == 0 and r[2]]
    runs, start = [], se0[0] if se0 else None
    for a, b in zip(se0, se0[1:] + [None]):
        if b != a + 1:
            runs.append(a - start + 1)
            start = b
    dut._log.info(f"SU raw hold: EOP as one held entry equal to three entries {old == new} "
                  f"({len(old)} half clocks), SE0 held 32 units: runs {runs} half clocks")
    assert old == new, next(i for i, (a, b) in enumerate(zip(old, new)) if a != b)
    assert runs == [267], runs
