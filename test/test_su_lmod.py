# Protocol Block 의 LMOD 설정(2 lane, 프레임 enable 핀, 2 unit 비트, 프레임 유효 lane)과 rmii_pb.pe 를 test_rmii 의 RMII PHY 모델과 판정기로 판정하는 시험
# SPDX-License-Identifier: Apache-2.0
"""LMOD (docs/pblock.md, page 2 sel 26) with firmware/rmii_pb.pe: RMII 10 Mbit/s on the generic
Protocol Block, judged by the PHY model of test_rmii.py (written from the RMII Specification
Rev. 1.2) and its tx_cases, rx_cases and net_cases, imported unchanged. Only the pins (PhyPB)
and the host procedure (setup_pb and the Bench adapter below) differ from test_rmii.

- test_su_lmod_tx100, _rx100, _net100 (4f): the same cases at 100 Mbit/s (rmii_pb.pe CFG bit 2).
- test_su_lmod_tx, _rx, _net: test_rmii's cases on the Protocol Block pins. tx also judges the
  soft reset (the chip releases TX_EN and TXD) and that TX_EN and TXD stay driven between frames
  outside the host's boot windows. net prints the turnaround of every exchange.
- test_su_lmod_preamble_len: 5 to 9 dibits of 01 before the SFD's 11; 7, 8 and 9 are taken.
- test_su_lmod_zero_len: a frame that ends right after the SFD and a 4-dibit preamble give no
  receive event; the receive stays armed (frame rule line 1 of rmii_pb.pe).
- test_su_lmod_feeder_late: the feeder one clock late at buffer word boundaries gives the same
  frame; a 120-clock stall (control) breaks it, so the judge can fail.
- test_su_lmod_rw: a read gives {LMOD bits 7..4, frame rule hits}; bits 3..0 are write only."""
import os
import random
import zlib
import sys

import cocotb
from cocotb.handle import Force, Release
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from late_check import no_late_at_end  # noqa: E402
import test_rmii  # noqa: E402
from eth_frame import build_frame  # noqa: E402
from test import Bench  # noqa: E402
from test_eth_rx import rx_status  # noqa: E402
from test_rmii import (LINE_CFG, RX_MATCH, RX_ARM, FCS_ON, MAC, PEER, RMII10, RMII100, Phy, check_tx, fcs,  # noqa: E402
                       host_send, net_cases, rx_cases, tx_cases, wait_not_busy)
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402

FW = os.path.join(HERE, "..", "firmware", "rmii_pb.pe")
PB = {"TXEN": 0, "TXD": 1, "RXD": 4, "CRS": 6}     # rmii_pb.pe: P0 TX_EN (clock pin), P1/P2 TXD, P4/P5 RXD, P6 CRS_DV
LINE_W, DATA_W, SU_OWN = 0x47, 0x12, 0x46
IFG_NS = 9600                                         # 96 bit times at 10 Mbit/s
PB_IN_DELAY_CLOCKS, CLK_NS = 3, 20                    # docs/pblock.md: 2 synchronizer clocks + 1 retiming clock


def pb_fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def line_settings(fcs_on):
    """Host line settings: CRC-32 (width 32, generator 0xEDB88320 reflected, residue 0xDEBB20E3),
    TXBASE 0 with rx_lock (bit 6), prefix 7 x 0x55 + 0xD5, no tail; LCFG fb_tx, fb_rx, crc_rx,
    init 1, inverted output, prefix on (+ crc_tx)."""
    poly, res = 0xEDB88320, 0xDEBB20E3
    seq = ([LINE_W, 1, 31] + list(poly.to_bytes(4, "little")) + list(res.to_bytes(4, "little"))
           + [0x40, 0x70, 0x55, 0xD5, 0x00])
    return [seq, [LINE_W, 0, 0xDE | (0x20 if fcs_on else 0)]]


# ------------------------------------------------------------------ host procedure (adapter)
# Active only on a Bench with _rmii_pb (made by setup_pb); other Benches are not touched
# (eth_pb_mode's 10BASE-T adapter keeps its own _pb, so a module may import both).
# test_rmii's cases write the unit settings (FCS bit 2, address filter bit 3 with the station
# address) and soft resets. Here bit 2 goes to crc_tx and bit 3 with the address to the address
# rule; the chip gets only bits 3..2 (no line unit selected). After every such write and every
# soft reset the host runs rmii_pb.pe on hart 1 again (a soft reset clears the unit and the
# line settings) and writes the line settings.

_xfer, _load = Bench.xfer, Bench.load


async def _pb_boot(b):
    s = b._rmii_pb
    s["busy"] = True
    try:
        cfg, mac = s["cfg"], s["mac"]
        flt = bool(cfg & 8 and mac)
        data = [(2 if flt else 0) | (4 if cfg & RMII100 else 0)] + list(mac if flt else bytes(6))
        if not s["loaded"]:
            await start_fw(b, pb_fw(), data=[(0x18, data)], owner=1, harts=2)
            s["loaded"] = True
        else:
            await b.xfer([0x01, 0])
            await b.xfer([DATA_W, 0x18] + data)
            await b.xfer([SU_OWN, 1])
            await b.xfer([0x02, 0x02, 0x00])      # hart 1 at 512
            await b.xfer([0x01, 4])
            await b.xfer([0x01, 2])
        await wait_halt(b, mask=0x80)
        await b.xfer([SU_OWN, 0])                 # hart 0 (net.pe, test programs) reaches txframe/rxarm
        for t in line_settings(bool(cfg & FCS_ON)):
            await b.xfer(t)
        s["boots"] += 1
    finally:
        s["busy"] = False


async def _xfer_pb(self, data, *a, **kw):
    s = getattr(self, "_rmii_pb", None)
    if s is None or s["busy"] or not data:
        return await _xfer(self, data, *a, **kw)
    if data[0] == RX_MATCH:
        s["mac"] = bytes(data[1:7])
    phy = s.get("phy")
    c0 = phy.cycle if phy else 0
    if data[0] == LINE_CFG and len(data) > 1:
        s["cfg"] = data[1]
        r = await _xfer(self, [LINE_CFG, data[1] & 0x0C], *a, **kw)
        await _pb_boot(self)
        s["boot_win"].append((c0, phy.cycle if phy else 0))
        return r
    r = await _xfer(self, data, *a, **kw)
    if data[0] == 0x01 and len(data) > 1 and data[1] & 4:
        s["soft_resets"] += 1
        await _pb_boot(self)
        s["boot_win"].append((c0, phy.cycle if phy else 0))
    return r


async def _load_pb(self, words, *a, **kw):
    s = getattr(self, "_rmii_pb", None)
    if s is not None and not s["busy"]:
        from peasm import assemble
        pbw = assemble(pb_fw())[0]
        assert len(words) <= 512, f"a program of {len(words)} words reaches rmii_pb.pe at 512"
        words = list(words) + [0] * (512 - len(words)) + pbw[512:]
    return await _load(self, words, *a, **kw)


Bench.xfer, Bench.load = _xfer_pb, _load_pb


class PhyPB(Phy):
    """The same PHY model on the Protocol Block's pins. TX_EN and TXD are read as uio_out & uio_oe:
    a pin the chip releases reads 0 (the PHY's TX_EN input has a pull-down, DP83848C SNLS266E
    p. 6 "I, PD"; docs/bringup.md, RP2 pull-down); test/tb.v's bus pull-up is not used.
    oe_log keeps the enables of TX_EN and TXD (soft reset judgement)."""

    def _set(self, crs, rxd):
        b = self.b
        b.drive(PB["CRS"], crs)
        b.drive(PB["RXD"], rxd & 1)
        b.drive(PB["RXD"] + 1, rxd >> 1)

    async def _mon(self):
        d = self.dut
        self.oe_log = []
        self.idle_rel = []      # cycles with TX_EN low and not all three outputs enabled
        while True:
            await FallingEdge(d.clk)
            oe = int(d.uio_oe.value)
            bus = int(d.uio_out.value) & oe
            oe3 = (oe >> PB["TXEN"] & 1) | (oe >> PB["TXD"] & 3) << 1
            if not self.oe_log or self.oe_log[-1][1] != oe3:
                self.oe_log.append((self.cycle, oe3))
            en = bus >> PB["TXEN"] & 1
            if not en and oe3 != 7 and len(self.idle_rel) < 100000:
                self.idle_rel.append(self.cycle)
            txd = (bus >> PB["TXD"] & 1) | (bus >> (PB["TXD"] + 1) & 1) << 1
            self.tx.append((self.cycle, en, txd))
            self.cycle += 1


async def setup_pb(dut, cfg, mac=None):
    b = Bench(dut)
    await b.start()
    b._rmii_pb = {"cfg": cfg, "mac": mac, "busy": False, "loaded": False, "boots": 0, "soft_resets": 0,
             "boot_win": []}
    phy = PhyPB(b, fast=bool(cfg & RMII100))
    b._rmii_pb["phy"] = phy
    if mac:
        await b.xfer([RX_MATCH] + list(mac))
    await b.xfer([LINE_CFG, cfg])
    return b, phy


async def run_case(dut, fn, cfg=RMII10):
    """A test_rmii case function with PhyPB and setup_pb (test_rmii's module globals are swapped
    for the call only; the asserts stay those of test_rmii). net_exchange is wrapped to print the
    turnaround line of every exchange."""
    saved = test_rmii.Phy, test_rmii.setup, test_rmii.net_exchange
    orig_ne = saved[2]

    async def ne(b, phy, frame, expect=None, code=None):
        t = await orig_ne(b, phy, frame, expect, code)
        if t is not None:
            # last input change (CRS_DV, RXD to 0 after the request) -> first TX_EN of the reply
            ifg = IFG_NS // 10 if cfg & RMII100 else IFG_NS     # 96 bit times
            ok = t >= ifg
            dut._log.info(f"TURNAROUND rmii{100 if cfg & RMII100 else 10} pb: {t:.1f} ns; PB input delay budget "
                          f"{PB_IN_DELAY_CLOCKS} clocks ({PB_IN_DELAY_CLOCKS * CLK_NS} ns); limit min {ifg} ns "
                          f"IEEE 802.3 4.4.2 interFrameGap [unverified]: {'inside' if ok else 'OUTSIDE'}")
            assert ok, t
        return t
    test_rmii.Phy, test_rmii.setup, test_rmii.net_exchange = PhyPB, setup_pb, ne
    try:
        return await fn(dut, cfg)
    finally:
        test_rmii.Phy, test_rmii.setup, test_rmii.net_exchange = saved


def lmod_test(ms):
    return lambda f: cocotb.test(timeout_time=ms, timeout_unit="ms")(no_late_at_end(f))


@lmod_test(20)
async def test_su_lmod_tx(dut):
    phy = await run_case(dut, tx_cases)
    # soft reset: the chip released TX_EN and TXD (OE 0) after it had driven them (the soft
    # reset of tx_cases); the host's reboot drives them again
    log = phy.oe_log
    first = next(i for i, (_, v) in enumerate(log) if v)
    assert any(v == 0 for _, v in log[first:]), f"TX_EN/TXD never released: {log[:8]}"
    dut._log.info(f"PB TX_EN/TXD enables (cycle, oe): {log}")
    # outside the host's boot windows (reset, unit setting writes, soft resets) the chip drives
    # TX_EN and TXD between frames (TXD 00 driven, not left to the pull-down; the PHY model reads
    # a released pin as 0, so the frame judge alone cannot see it)
    wins = phy.b._rmii_pb["boot_win"]
    t0 = log[first][0]
    stray = [c for c in phy.idle_rel if c > t0 and not any(a <= c <= z for a, z in wins)]
    assert not stray, f"TX_EN/TXD released between frames at cycles {stray[:5]}"
    dut._log.info(f"PB idle drive: released only inside {len(wins)} boot windows")


@lmod_test(60)
async def test_su_lmod_rx(dut):
    await run_case(dut, rx_cases)


@lmod_test(80)
async def test_su_lmod_net(dut):
    await run_case(dut, net_cases)


@lmod_test(20)
async def test_su_lmod_tx100(dut):
    """100 Mbit/s transmit (4f: rmii_pb.pe CFG bit 2, DIVI 1 + SLNK seg1, a dibit one clock):
    test_rmii's tx_cases at RMII100 with the same PHY model and judge (every dibit one REF_CLK)."""
    await run_case(dut, tx_cases, RMII100)


@lmod_test(60)
async def test_su_lmod_rx100(dut):
    """100 Mbit/s receive (EDGE emode 3, a bit of one unit = 1 clock, llan, vln): test_rmii's
    rx_cases at RMII100 (the 4d path that the 4f probe measured, now with rmii_pb.pe's own setting)."""
    await run_case(dut, rx_cases, RMII100)


@lmod_test(80)
async def test_su_lmod_net100(dut):
    """100 Mbit/s both ways with net.pe: test_rmii's net_cases at RMII100."""
    await run_case(dut, net_cases, RMII100)


@lmod_test(20)
async def test_su_lmod_preamble_len(dut):
    """For 5 to 9 dibits of 01 before the SFD's 11: is the frame taken? rmii_pb.pe ends the sync
    at the second 01 and its start pattern takes 01 x5 + 11, so 7, 8 and 9 are taken."""
    b, phy = await setup_pb(dut, RMII10)
    good = build_frame(MAC, PEER, 0x88B5, b"rmii receive")
    rng = random.Random(3)
    taken = {}
    for pre in (5, 6, 7, 8, 9):
        await b.xfer([RX_ARM, 1])
        await phy.send(good, pre=pre, rng=rng)
        await ClockCycles(dut.clk, 300)
        st = await rx_status(b)
        taken[pre] = int(st["done"] == 1 and st["fcs_ok"] == 1 and st["len"] == len(good))
        if not st["done"]:
            assert st["own"] == 1 and st["len"] == 0, (pre, st)
    dut._log.info(f"PREAMBLE pb: taken by 01 dibits before the 11 {taken}")
    assert taken == {5: 0, 6: 0, 7: 1, 8: 1, 9: 1}, taken


@lmod_test(20)
async def test_su_lmod_zero_len(dut):
    """After an arm: (1) the whole preamble and SFD, then carrier ends (no data byte); (2) a frame
    with only 4 preamble dibits. Neither is a receive event: not done, still armed, len 0."""
    b, phy = await setup_pb(dut, RMII10)
    good = build_frame(MAC, PEER, 0x88B5, b"rmii receive")
    out = {}
    for name, frame, pre in (("sfd_then_end", b"", 31), ("pre4", good, 4)):
        await b.xfer([RX_ARM, 1])
        await phy.send(frame, pre=pre, rng=random.Random(5))
        await ClockCycles(dut.clk, 300)
        out[name] = st = await rx_status(b)
        assert st["done"] == 0 and st["own"] == 1 and st["len"] == 0, (name, st)
    dut._log.info(f"ZEROLEN pb: {out}")


# ------------------------------------------------------------------ feeder one clock late

async def feeder_late(dut, b, phy, hold, at_words):
    """Send a 128-byte frame with the chip's FCS while fb_hit is held 0 for `hold` clocks at the
    given buffer word reads of the feeder (u_pblock.fb_raddr steps). Returns (frames, idle_bad, body)."""
    su = dut.user_project.u_pblock
    body = bytes(random.Random(hold).randrange(256) for _ in range(128))
    since = phy.cycle

    async def lag():
        last = None
        seen = 0
        while True:
            await RisingEdge(dut.clk)
            a = int(su.fb_raddr.value)
            if int(su.fst.value) == 3 and a != last:
                last = a
                if seen in at_words:
                    su.fb_hit.value = Force(0)
                    await ClockCycles(dut.clk, hold)
                    su.fb_hit.value = Release()
                seen += 1
    task = cocotb.start_soon(lag())
    await host_send(b, body)
    await wait_not_busy(b, 400)
    await ClockCycles(dut.clk, 20)
    task.cancel()
    frames, idle_bad = phy.frames(since)
    return frames, idle_bad, body


@lmod_test(80)
async def test_su_lmod_feeder_late(dut):
    """The feeder one clock late at buffer word boundaries (fb_hit 0 for one clock at words 1, 2,
    31, 32, 63) gives the same frame: no gap (TX_EN one pulse, every dibit 10 clocks), CRC right.
    Control: fb_hit 0 for 120 clocks at word 10 (longer than the two TX FIFO entries, 2 x 40
    clocks) must break the frame, so the judge can fail."""
    b, phy = await setup_pb(dut, RMII10 | FCS_ON)
    frames, idle_bad, body = await feeder_late(dut, b, phy, 1, {1, 2, 31, 32, 63})
    assert not idle_bad and len(frames) == 1, (idle_bad[:3], len(frames))
    check_tx(frames[0], 10, body + fcs(body))
    dut._log.info(f"one clock late at 5 word boundaries: one frame, {frames[0]['width']} cycles")
    frames, _, body = await feeder_late(dut, b, phy, 120, {10})
    broken = len(frames) != 1
    if not broken:
        try:
            check_tx(frames[0], 10, body + fcs(body))
        except AssertionError:
            broken = True
    dut._log.info(f"control, 120 clocks late: {len(frames)} TX_EN pulses, frame broken: {broken}")
    assert broken, "control: a 120-clock stall left the frame intact (the judge cannot fail)"


# ------------------------------------------------------------------ LMOD read/write

LMOD_FW = """
        ; data memory below 0x20 (0x20 + byte is the frame buffer window of ld/st)
        ldi r0, 0x08            ; page 2
        pbwrite LEN, r0
        ldi r0, 0xFF
        pbwrite 26, r0
        pbread r1, 26
        st r1, 0x10
        ldi r0, 0x0F            ; only the low (write-only) half: reads 0 there
        pbwrite 26, r0
        pbread r1, 26
        st r1, 0x11
        ldi r0, 0xA5
        pbwrite 26, r0
        pbread r1, 26
        st r1, 0x12
        pbread r1, LEN             ; the page register itself (0x08): the read path works
        st r1, 0x13
        ldi r0, 0
        pbwrite 26, r0
        pbwrite LEN, r0
        halt
"""


@lmod_test(80)
async def test_su_lmod_rw(dut):
    """LMOD (page 2 sel 26): a read gives {LMOD[7:4], fr_hit}. Bits 3..0 of a write (4d+: k,
    rtail) are write only. Writes 0xFF, 0x0F, 0xA5 read back 0xF0, 0x00, 0xA0 (fr_hit 0: no
    frame rule hit), so the written low half is not visible to a read and does not reach fr_hit."""
    b = Bench(dut)
    await b.start()
    await start_fw(b, LMOD_FW, owner=0, harts=1)
    await wait_halt(b, mask=0x40)
    got = list(await mem(b, 0x10, 4))
    dut._log.info(f"LMOD read back {[hex(v) for v in got]} (last: LEN)")
    assert got[3] == 0x08, f"LEN read {got[3]:#x}: the program did not run as written"
    assert got[:3] == [0xF0, 0x00, 0xA0], [hex(v) for v in got]



async def crc_done_race(dut, n, seg1):
    """crc_ok in the clock the line-mode done rises (as net.pe and rxwait read it), for an EDGE emode 3
    receive with bits of n clocks (rmii_pb.pe's 100 Mbit/s settings with DIVI 1 for n = 1 or 2n half
    clocks, SLNK seg1 as given), against an independent reference: zlib's CRC-32 says which frame is
    good. Two frames, the right FCS and one with only the last nibble on the line wrong (the high
    nibble of the FCS's last byte), each at PHY output delays 1, 5, 10, 15, 19 ns and two CRS_DV
    leads. Per case at the done: crc_ok, cac, whether rx_len is already the frame's length (the
    last byte loaded before the done; a done in the clock of the last byte's load would not be seen
    by crc_fin, which holds one nibble), and the clocks from the last byte's load to the done.
    The CRS_DV (vln) end acts one clock after the valid-low stop (v_lo2_q), so at one clock a dibit
    the done comes one clock after the last load, with the absorber free (cac 0). Returns the rows."""
    base = pb_fw()
    fw = base.replace("        ldi r0, 1               ; a unit = 1 clock",
                      f"        ldi r0, {1 if n == 1 else 2 * n}               ; a unit = 1 clock")
    fw = fw.replace("        ldi r0, 0x20            ; SLNK seg1", f"        ldi r0, {0x20 if seg1 else 0}            ; SLNK seg1")
    globals()["pb_fw"] = lambda: fw
    rows = []
    try:
        good = build_frame(MAC, PEER, 0x88B5, b"crc at the done" * 4)   # header, payload, FCS
        bad = good[:-1] + bytes([good[-1] ^ 0x80])          # the last nibble on the line flipped
        assert zlib.crc32(good[:-4]).to_bytes(4, "little") == good[-4:]
        b, phy = await setup_pb(dut, RMII100)
        phy.n = n
        su_done = dut.user_project.su_done
        su = dut.user_project.u_pblock
        for name, frame, want in (("good", good, 1), ("last nibble", bad, 0)):
            for dly in (1000, 5000, 10000, 15000, 19000):
                for lead in (0, n * CLK_NS * 1000 // 2):
                    await b.xfer([RX_ARM, 1])
                    seen = []

                    async def watch():
                        prev = 0; last = -1; since = 0
                        while True:
                            await RisingEdge(dut.clk)
                            d = int(su_done.value)
                            ln = int(su.rx_len.value)
                            since = 0 if ln != last else since + 1   # clocks since the last byte was loaded
                            last = ln
                            if d and not prev:
                                seen.append((int(su.crc_ok.value), int(su.cac.value), ln, since))
                                return
                            prev = d
                    w = cocotb.start_soon(watch())
                    await phy.send(frame, delay_ps=dly, crs_lead_ps=lead)
                    await ClockCycles(dut.clk, 40 * n)
                    w.cancel()
                    assert seen, (name, dly, lead, "no done")
                    ok, cac, ln, since = seen[0]
                    rows.append((name, dly, lead, want, ok, cac, ln == len(frame), since))
    finally:
        globals()["pb_fw"] = lambda: base
    wrong = [r for r in rows if r[4] != r[3]]
    at_cac1 = sum(1 for r in rows if r[5] == 1)
    short = [r for r in rows if not r[6]]
    dut._log.info(f"CRC DONE RACE n {n} seg1 {seg1}: {len(rows)} receives; crc_ok at the done not the reference "
                  f"{len(wrong)} {wrong[:4]}; done with cac 1 {at_cac1}; done before the last byte was loaded "
                  f"{len(short)}; clocks from the last load to the done {sorted(set(r[7] for r in rows))}")
    return rows, wrong, at_cac1, short


for _n, _s in ((1, 1), (1, 0), (2, 0), (3, 0), (4, 0)):
    def _mk(n=_n, seg1=_s):
        async def t(dut):
            rows, wrong, at_cac1, short = await crc_done_race(dut, n, seg1)
            assert not wrong, f"crc_ok at the done differs from the zlib reference: {wrong}"
            assert not short, f"a done came before the last byte was loaded: {short}"
            if n == 1:   # the vln end comes one clock after the last load: the absorber is free at the done
                gaps = sorted(set(r[7] for r in rows))
                assert gaps == [1] and not at_cac1, f"n 1: clocks from the last load to the done {gaps}, done with cac 1 {at_cac1}"
        t.__name__ = t.__qualname__ = f"test_su_lmod_crc_race_n{n}_seg1_{seg1}"
        return t
    globals()[f"test_su_lmod_crc_race_n{_n}_seg1_{_s}"] = lmod_test(20)(_mk())
