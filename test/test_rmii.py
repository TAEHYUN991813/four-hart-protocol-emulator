# RMII 1.2 규격에서 만든 PHY 모델과 송수신·net.pe 경우 함수(test_su_lmod 가 Protocol Block 에서 씀), 모델 자체의 규격 대조 시험
# SPDX-License-Identifier: Apache-2.0
"""RMII line unit (docs/rmii.md) against a PHY model written from the RMII Specification
Rev. 1.2 (RMII Consortium, 20 March 1998), not from the RTL:

- 5.1  REF_CLK is the reference for every signal; here it is the chip clock.
- 5.2  CRS_DV rises asynchronously; at the end of carrier it falls on the first dibit of a
       nibble and, while the PHY still has bits, toggles: low on the first dibit of each
       nibble, high on the second.
- 5.3  RXD is 00 after CRS_DV rises until the data is recovered, then the preamble (01).
       At 10 Mb/s each value is held ten REF_CLK cycles and "may be sampled every 10th
       cycle, regardless of the starting cycle within the group".
- 5.4/5.5  TX_EN rises with the first nibble of the preamble and falls before the first
       REF_CLK edge after the last dibit; TXD is 00 while TX_EN is low. At 10 Mb/s the
       same "every 10th cycle, any starting cycle" rule applies to TXD.
- 6.0  Frame <preamble><sfd><data>, each octet a dibit at a time, bit 0 on TXD[0]/RXD[0].
- IEEE 802.3 interframe gap 96 bit times (not part of RMII; checked between two frames).

Times are measured in REF_CLK cycles: the model samples TX_EN and TXD once per cycle (at
the falling edge, where the values the PHY takes at the next rising edge are settled) and
drives CRS_DV and RXD a chosen delay after a rising edge, as a PHY output would.
LINE_CFG[7:5] = 1 selects RMII at 10 Mb/s, 2 at 100 Mb/s (bit 2: append the FCS, bit 3:
address filter, as for 10BASE-T) in the cases' own words; on the chip RMII is firmware/rmii_pb.pe
on the Protocol Block since step 4 (pe_rmii removed), and test_su_lmod runs tx_cases, rx_cases
and net_cases there with these judges (test_su_lmod_tx, _rx, _net, _tx100, _rx100, _net100,
which replace this file's test_rmii_tx_10, _rx_10, _net_10, _tx_100, _rx_100, _net_100). Only
test_rmii_model runs here: the model against the specification text."""
import os
import random
import struct
import sys
import zlib

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402
from test_eth_rx import read_buffer, rx_status  # noqa: E402

FRAME_W, FRAME_TX, LINE_CFG, RX_ARM, RX_MATCH = 0x40, 0x41, 0x42, 0x43, 0x45
RMII10, RMII100 = 0x20, 0x40          # LINE_CFG[7:5] = 1, 2
FCS_ON, FILTER_ON = 0x04, 0x08
UI_CRS, UI_RXD0, UI_RXD1 = 5, 6, 7    # ui_in bits
UO_TXEN, UO_TXD0, UO_TXD1 = 5, 6, 7   # uo_out bits
MAC = bytes.fromhex("02aabbccddee")
PEER = bytes.fromhex("0a0b0c0d0e0f")


# ------------------------------------------------------------------ frame and dibits

def fcs(body):
    return struct.pack("<I", zlib.crc32(body))


def dibits_of(data):
    """Figure 5: each octet a dibit at a time, D0 first on TXD[0]/RXD[0], D1 on [1].
    A dibit is returned as the value {D1, D0} = {TXD[1], TXD[0]}."""
    out = []
    for byte in data:
        for k in range(4):
            out.append((byte >> (2 * k)) & 3)
    return out


def bytes_of(dibits):
    """Whole octets from dibits (a trailing partial octet is dropped)."""
    out = bytearray()
    for i in range(0, len(dibits) - 3, 4):
        out.append(dibits[i] | dibits[i + 1] << 2 | dibits[i + 2] << 4 | dibits[i + 3] << 6)
    return bytes(out)


PREAMBLE_SFD = dibits_of(b"\x55" * 7 + b"\xd5")    # 31 x 01, then 11


# ------------------------------------------------------------------ PHY model

class Phy:
    """Both directions of an RMII PHY at the pins of the chip."""

    def __init__(self, b, fast):
        self.b, self.dut, self.fast = b, b.dut, fast
        self.n = 1 if fast else 10        # REF_CLK cycles per dibit
        self.tx = []                      # (cycle, tx_en, txd) of every cycle, from the chip
        self.cycle = 0
        self.task = cocotb.start_soon(self._mon())
        self._set(0, 0)

    def _set(self, crs, rxd):
        b = self.b
        b.ui = (b.ui & 0x1F) | (crs << UI_CRS) | ((rxd & 1) << UI_RXD0) | ((rxd >> 1) << UI_RXD1)
        self.dut.ui_in.value = b.ui

    async def _mon(self):
        while True:
            await FallingEdge(self.dut.clk)
            uo = int(self.dut.uo_out.value)
            self.tx.append((self.cycle, uo >> UO_TXEN & 1, (uo >> UO_TXD0 & 1) | (uo >> UO_TXD1 & 1) << 1))
            self.cycle += 1

    # ---- PHY -> chip (5.2, 5.3)
    async def send(self, frame, pre=31, zeros=3, toggle=0, delay_ps=5000, crs_lead_ps=None,
                   rng=None, false_carrier=False):
        """Play one receive event. pre: 01 dibits before the final 11 of the SFD (31 for
        the whole preamble and SFD, fewer when the PHY drops part of the preamble);
        zeros: dibits of 00 after CRS_DV rises; toggle: nibbles the PHY still holds when
        carrier ends (CRS_DV toggles over them); delay_ps: PHY output delay after the
        REF_CLK rising edge; crs_lead_ps: CRS_DV rises this long before the first dibit
        (asynchronously, 5.2); false_carrier: 100 Mb/s bad SSD, RXD = 10 to the end."""
        rng = rng or random.Random(1)
        dib = [0] * zeros
        if false_carrier:
            dib += [2] * (8 + len(frame))
            crs = [1] * len(dib)
        else:
            data = dibits_of(frame)
            dib += [1] * pre + [3] + data
            crs = [1] * len(dib)
            # Carrier ends while the last `toggle` nibbles are still in the PHY: CRS_DV is
            # low on the first dibit and high on the second of each of those nibbles.
            for k in range(2 * toggle):
                crs[len(dib) - 2 * toggle + k] = 1 if k % 2 else 0
        clk = self.dut.clk
        await RisingEdge(clk)
        lead = crs_lead_ps if crs_lead_ps is not None else rng.uniform(0, self.n * CLK_PS)
        # CRS_DV is asynchronous: it rises `lead` before the first dibit's edge + delay.
        await ClockCycles(clk, int(lead // CLK_PS))
        sub = lead % CLK_PS
        # A fractional lead within 1 ps of a whole clock gives int(CLK_PS - sub) = 0, and
        # Timer(0) is an error: CRS_DV then rises at that edge (found 2026-11-24 by the
        # differential bench, test_line_diff rmii10 seed 76).
        if sub and int(CLK_PS - sub) > 0:
            await Timer(int(CLK_PS - sub), unit="ps")
        self._set(1, 0)
        await RisingEdge(clk)
        for d, c in zip(dib, crs):
            if delay_ps > 0:
                await Timer(delay_ps, unit="ps")
            self._set(c, d)
            await ClockCycles(clk, self.n)
        if delay_ps > 0:
            await Timer(delay_ps, unit="ps")
        self._set(0, 0)

    # ---- chip -> PHY (5.4, 5.5)
    def frames(self, since=0):
        """Decode every TX_EN pulse that started at or after cycle `since`. For each:
        start and end cycle, the dibits sampled every n-th cycle for each of the n start
        phases (5.5.2: any phase must give the same frame), and the cycles where TXD was
        not 00 while TX_EN was low."""
        out, start, idle_bad = [], None, []
        for cyc, en, d in self.tx:
            if cyc < since:
                continue
            if en and start is None:
                start = cyc
            elif not en and start is not None:
                out.append(self._decode(start, cyc))
                start = None
            if not en and d != 0:
                idle_bad.append(cyc)
        return out, idle_bad

    def _decode(self, s, e):
        cyc = {c: d for c, _, d in self.tx}
        width = e - s
        phases = []
        for ph in range(self.n):
            phases.append([cyc[c] for c in range(s + ph, e, self.n)])
        groups_ok = all(len({cyc[c] for c in range(g, g + self.n)}) == 1
                        for g in range(s, e - self.n + 1, self.n))
        return {"start": s, "end": e, "width": width, "dibits": phases[0],
                "phases_agree": all(p == phases[0] for p in phases), "groups_ok": groups_ok,
                "whole": width % self.n == 0}


def check_tx(f, n, body):
    """One transmitted frame against the model: preamble and SFD, the body (with its FCS),
    TX_EN exactly as long as the dibits, each dibit held n cycles."""
    want = PREAMBLE_SFD + dibits_of(body)
    assert f["whole"] and f["groups_ok"], f"dibit not held {n} cycles: {f['width']} cycles"
    assert f["phases_agree"], "sampling phases disagree"
    assert f["width"] == len(want) * n, f"TX_EN {f['width']} cycles, want {len(want) * n}"
    assert f["dibits"] == want, (f"frame {bytes_of(f['dibits'][32:]).hex()} want {body.hex()}")


async def setup(dut, cfg, mac=None):
    b = Bench(dut)
    await b.start()
    phy = Phy(b, fast=bool(cfg & RMII100))
    if mac:
        await b.xfer([RX_MATCH] + list(mac))
    await b.xfer([LINE_CFG, cfg])
    return b, phy


async def wait_not_busy(b, timeout_us):
    for _ in range(timeout_us):
        if not ((await b.status())[0] >> 3) & 1:
            return
        await Timer(1, unit="us")
    raise AssertionError("transmitter still busy")


async def host_send(b, frame):
    data = bytes(frame) + (b"\x00" if len(frame) % 2 else b"")
    await b.xfer([FRAME_W, 0] + list(data))
    await b.xfer([FRAME_TX, len(frame)])


# ------------------------------------------------------------------ tests

@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_rmii_model(dut):
    """The model against the specification text and zlib: Figure 4 (100 Mb/s transmission:
    preamble TXD[1:0] = 01, the SFD ends with 11), Figure 5 bit order, a frame with its
    FCS has the CRC-32 residue, dibits back to bytes."""
    assert PREAMBLE_SFD[:31] == [1] * 31 and PREAMBLE_SFD[31] == 3
    assert dibits_of(b"\xd5") == [1, 1, 1, 3]
    assert dibits_of(b"\x1b") == [3, 2, 1, 0]           # D1D0 = 11, D3D2 = 10, ...
    body = build_frame(MAC, PEER, 0x88B5, b"model")[:-4]
    assert zlib.crc32(body + fcs(body)) == 0x2144DF1C   # CRC-32 of a frame with its FCS
    assert bytes_of(dibits_of(body)) == body


async def tx_cases(dut, cfg):
    b, phy = await setup(dut, cfg | FCS_ON)
    n = phy.n
    rng = random.Random(cfg)
    lens = [60, 1, 127, 128]
    since = phy.cycle
    sent = []
    for k, ln in enumerate(lens):
        body = bytes(rng.randrange(256) for _ in range(ln))
        await host_send(b, body)
        sent.append(body)
        await wait_not_busy(b, 200)
        await ClockCycles(dut.clk, 2)
    # Host FCS (bit 2 off): the buffer holds the FCS.
    await b.xfer([LINE_CFG, cfg])
    hbody = build_frame(MAC, PEER, 0x88B5, b"host fcs")
    await host_send(b, hbody)
    await wait_not_busy(b, 200)
    await ClockCycles(dut.clk, 60 * n)
    frames, idle_bad = phy.frames(since)
    assert not idle_bad, f"TXD not 00 while TX_EN low at cycles {idle_bad[:5]}"
    assert len(frames) == len(lens) + 1, len(frames)
    for f, body in zip(frames, sent):
        check_tx(f, n, body + fcs(body))
    check_tx(frames[-1], n, hbody)
    gaps = [g["start"] - f["end"] for f, g in zip(frames, frames[1:])]
    dut._log.info(f"RMII TX {'100' if n == 1 else '10'} Mb/s: TX_EN widths "
                  f"{[f['width'] for f in frames]} cycles, gaps {gaps} cycles")
    # 96 bit times (48 dibits) between frames sent back to back.
    assert min(gaps) >= 48 * n, gaps
    # Two frames sent by firmware back to back (the second txframe waits while busy): the
    # second TX_EN rises exactly 96 bit times (48 dibits) after the first fell.
    since = phy.cycle
    await b.xfer([LINE_CFG, cfg | FCS_ON])
    await b.run_program(text="""
        ldi r0, 60
        txframe r0
        txframe r0
        halt
""")
    await ClockCycles(dut.clk, 2 * 300 * n + 600)
    await wait_not_busy(b, 200)
    await ClockCycles(dut.clk, 20)
    f2, _ = phy.frames(since)
    assert len(f2) == 2, len(f2)
    assert f2[1]["start"] - f2[0]["end"] == 48 * n, (f2[0]["end"], f2[1]["start"])
    assert f2[0]["width"] == f2[1]["width"] == (32 + 64 * 4) * n
    dut._log.info(f"RMII TX back to back by txframe: gap {f2[1]['start'] - f2[0]['end']} cycles")
    # Soft reset in the middle of a frame: TX_EN low from the next clock, no new frame.
    await b.xfer([LINE_CFG, cfg | FCS_ON])
    await host_send(b, bytes(range(100)))
    await ClockCycles(dut.clk, 300 * n // 10 + 50)
    cnt0 = len(phy.tx)
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 3)
    tail = phy.tx[cnt0:]
    # The soft reset is registered from the CTRL byte; find where TX_EN fell.
    fell = [c for (c, en, _), (_, en0, _) in zip(tail[1:], tail) if en0 and not en]
    assert fell, "TX_EN did not fall at the soft reset"
    await ClockCycles(dut.clk, 600)
    assert not any(en for _, en, _ in phy.tx[-600:]), "TX_EN after the soft reset"
    return phy

async def rx_one(b, phy, frame, **kw):
    await b.xfer([RX_ARM, 1])
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, f"not armed: {st}"
    await phy.send(frame, **kw)
    await ClockCycles(b.dut.clk, 30 * phy.n)
    return await rx_status(b)


async def rx_cases(dut, cfg):
    b, phy = await setup(dut, cfg)
    n = phy.n
    rng = random.Random(7 + cfg)
    good = build_frame(MAC, PEER, 0x88B5, b"rmii receive")
    results = []

    async def expect(frame, want_len, want_ok, name, **kw):
        st = await rx_one(b, phy, frame, rng=rng, **kw)
        results.append((name, st))
        assert st == {"own": 0, "done": 1, "fcs_ok": want_ok, "len": want_len}, (name, st)
        if want_ok:
            assert await read_buffer(b, min(want_len, 128)) == frame[:128], name

    # PHY output delays across the cycle (100 Mb/s: the chip samples once per cycle).
    for d in (1000, 5000, 10000, 15000, 19000):
        await expect(good, len(good), 1, f"delay {d / 1000:.0f} ns", delay_ps=d)
    # CRS_DV rising at any point of the first dibit; RXD = 00 for a while first (5.3).
    for lead in (0, 3, 7, 9):
        await expect(good, len(good), 1, f"lead {lead}", crs_lead_ps=lead * CLK_PS * n // 10 + 1300,
                     zeros=1 + lead)
    # Toggling CRS_DV at the end of carrier: 1, 2 and 3 nibbles (5.2).
    for t in (1, 2, 3):
        await expect(good, len(good), 1, f"toggle {t}", toggle=t)
    # Part of the preamble dropped by the PHY (at least 8 dibits of 01 must remain).
    await expect(good, len(good), 1, "short preamble", pre=12)
    # Longer than the buffer: the first 128 bytes stored, all counted, FCS checked.
    body = bytes(rng.randrange(256) for _ in range(296))
    big = body + fcs(body)
    await expect(big, 300, 1, "300 bytes")
    # A damaged frame: FCS bad.
    bad = bytearray(good)
    bad[20] ^= 0x10
    await expect(bytes(bad), len(good), 0, "bad FCS")
    # Too little preamble (fewer than 8 dibits of 01 before the 11): no start.
    await b.xfer([RX_ARM, 1])
    await phy.send(good, pre=4, rng=rng)
    await ClockCycles(dut.clk, 30 * n)
    st = await rx_status(b)
    assert st == {"own": 1, "done": 0, "fcs_ok": 0, "len": 0}, ("no SFD", st)
    if n == 1:
        # False carrier (5.3.1, Figure 3): RXD = 10 for the whole event, no frame.
        await phy.send(good, false_carrier=True, rng=rng)
        await ClockCycles(dut.clk, 30)
        st = await rx_status(b)
        assert st == {"own": 1, "done": 0, "fcs_ok": 0, "len": 0}, ("false carrier", st)
    # Still armed: the next good frame is taken.
    await phy.send(good, rng=rng)
    await ClockCycles(dut.clk, 30 * n)
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": len(good)}, ("after junk", st)
    # Address filter (LINE_CFG bit 3): another unicast address is dropped and the
    # receiver hunts on; a broadcast frame is taken.
    await b.xfer([RX_MATCH] + list(MAC))
    await b.xfer([LINE_CFG, cfg | FILTER_ON])
    other = build_frame(bytes.fromhex("02aabbccdd00"), PEER, 0x88B5, b"not for us")
    await b.xfer([RX_ARM, 1])
    await phy.send(other, rng=rng)
    await ClockCycles(dut.clk, 30 * n)
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, ("filtered", st)
    bc = build_frame(b"\xff" * 6, PEER, 0x0806, b"broadcast")
    await phy.send(bc, rng=rng)
    await ClockCycles(dut.clk, 30 * n)
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": len(bc)}, ("broadcast", st)
    dut._log.info(f"RMII RX {'100' if n == 1 else '10'} Mb/s: {results}")
    # Nothing was sent while receiving.
    frames, _ = phy.frames()
    assert not frames

# ------------------------------------------------------------------ net.pe on RMII

from test_net import (DEF_IP, IP_A, MAC_A, LINUX_DATA, WINDOWS_DATA, arp_reply_model,  # noqa: E402
                      arp_request, check_echo_reply, echo_reply_model, net_start, net_status,
                      net_words, ping)


async def net_exchange(b, phy, frame, expect=None, code=None):
    """One request through the PHY; the reply decoded from TX_EN/TXD. Returns the
    response time in ns from the end of the request (CRS_DV low) to TX_EN rising."""
    before = await net_status(b)
    for _ in range(200):
        if (await rx_status(b))["own"]:
            break
        await ClockCycles(b.dut.clk, 20)
    else:
        raise AssertionError("firmware never armed the receiver")
    since = phy.cycle
    await phy.send(frame)
    t_end = phy.cycle
    st = before
    for _ in range(300):
        st = await net_status(b)
        if st[1:] != before[1:]:
            break
        await Timer(1, unit="us")
    assert st[1:] != before[1:], f"firmware did not count the frame: {st}"
    if code is not None:
        assert st[0] == code, f"status {st[0]:#x}, want {code:#x}"
    if expect is None:
        await Timer(5, unit="us")
        assert not phy.frames(since)[0], "answered a frame it must ignore"
        return None
    await wait_not_busy(b, 400)
    await ClockCycles(b.dut.clk, 5)
    frames, idle_bad = phy.frames(since)
    assert not idle_bad and len(frames) == 1, (idle_bad[:3], len(frames))
    check_tx(frames[0], phy.n, expect + fcs(expect))
    return (frames[0]["start"] - t_end) * CLK_PS / 1000


async def net_cases(dut, cfg):
    b, phy = await setup(dut, cfg)
    # The same firmware binary as on 10BASE-T; only LINE_CFG differs (0x05 there).
    await net_start(b, net_words(), MAC_A, IP_A, cfg=cfg | 0x05)
    req = arp_request(IP_A)
    t_arp = await net_exchange(b, phy, req, arp_reply_model(req, MAC_A, IP_A), code=0x01)
    times = {"ARP": t_arp}
    for name, req in (("Linux 98", ping(IP_A, LINUX_DATA, ip_id=0x3E5A, seq=1)),
                      ("Windows 74", ping(IP_A, WINDOWS_DATA, ttl=128, frag=0, ip_id=0x6B21,
                                          ident=1, seq=0x21)),
                      ("largest 128", ping(IP_A, bytes(range(86)), seq=2))):
        body = echo_reply_model(req, MAC_A, IP_A)
        times[name] = await net_exchange(b, phy, req, body, code=0x02)
        check_echo_reply(req, body)
    await net_exchange(b, phy, arp_request(DEF_IP), code=0x61)
    assert await net_status(b) == [0x61, 1, 3, 0, 1]
    dut._log.info(f"RMII net.pe {'100' if phy.n == 1 else '10'} Mb/s: response times (ns) {times}")


