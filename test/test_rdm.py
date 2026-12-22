# ANSI E1.20 RDM 의 2차 자료(OLA, Ja Rule 의 E1.20 표 인용)로 쓴 독립 controller 모델로 rdm.pe 응답기의 discovery, GET/SET, NACK, 응답 시간을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/rdm.pe. Run from a private run directory (docs/rdm.md),
COCOTB_TEST_MODULES=test_rdm; RDM_FW selects another firmware file (controls).

ANSI E1.20 (RDM) itself was not read (ESTA gives it out after a sign-in). The model
follows secondary sources that quote it (source table in docs/rdm.md):
- packet: START Code 0xCC, Sub-START Code 0x01, message length = slots before the
  checksum, destination UID, source UID, transaction number, port ID / response type,
  message count, sub-device, command class, parameter ID, PDL, parameter data, 16-bit
  additive checksum of every slot before it, high byte first (OLA RDMCommand.cpp);
- command classes 0x10/0x11, 0x20/0x21, 0x30/0x31; response types ACK 0, NACK_REASON 2;
  PIDs DISC_UNIQUE_BRANCH 0x0001, DISC_MUTE 0x0002, DISC_UN_MUTE 0x0003, DEVICE_INFO
  0x0060, DMX_START_ADDRESS 0x00F0, IDENTIFY_DEVICE 0x1000; NACK reasons 0x0000 unknown
  PID, 0x0001 format error, 0x0005 unsupported command class, 0x0006 data out of range,
  0x0009 sub-device out of range (OLA RDMEnums.h);
- DEVICE_INFO: 19 bytes, start address in bytes 12 and 13 (OLA ResponderHelper.cpp);
- DISC_UNIQUE_BRANCH response: up to 7 x 0xFE, 0xAA, each UID byte b as b | 0xAA,
  b | 0x55 from the manufacturer ID's high byte on, the 16-bit sum of those 12 bytes in
  the same encoding, no break (OLA DiscoveryAgent.cpp and its test helper);
- timing, E1.20 tables 3-1 to 3-4 as quoted by the Ja Rule firmware: a responder takes
  breaks of 88 us to 1 s, marks after break from 8 us and slots up to 2.1 ms apart; it
  answers 176 us to 2.0 ms after the request; a controller takes breaks of 88 to 352 us
  and marks after break up to 88 us; a whole DISC_UNIQUE_BRANCH response within 2.9 ms;
- no response to broadcasts except DISC_UNIQUE_BRANCH (Wikipedia, RDM).
Only the host interface (data memory addresses) comes from the firmware header. Results
are printed as 'RDM ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("RDM_FW", os.path.join(HERE, "..", "firmware", "rdm.pe"))
TX, RX, DE, ID = 0, 1, 2, 3
UIDA, ADRH, ADRL, IDENT, MUTE, RPKT, RCSE, ROTH, RACK, RNAK, RFRM = 0x00, *range(0x06, 0x10)
DINFO = 0xA0
BIT_PS = 4_000_000
BITCLK = 200
UID = [0x7A, 0x70, 0x12, 0x34, 0x56, 0x78]
CTRL = [0x4F, 0x4C, 0x00, 0x00, 0x00, 0x01]
DI = [0x01, 0x00, 0x12, 0x34, 0x01, 0x00, 0x00, 0x00, 0x00, 0x05, 0x00, 0x04, 0x00, 0x01, 0x01, 0x00,
      0x00, 0x00, 0x00]  # version 1.0, model 0x1234, category 0x0100, sw 5, footprint 4, 1/1, addr, 0, 0
DISC, DISC_R, GET, GET_R, SET, SET_R = 0x10, 0x11, 0x20, 0x21, 0x30, 0x31
DUB, MUTE_PID, UNMUTE_PID, DEVINFO, DMXADDR, IDENTIFY = 0x0001, 0x0002, 0x0003, 0x0060, 0x00F0, 0x1000


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- RDM model
def checksum(slots):
    s = sum(slots) & 0xFFFF
    return [s >> 8, s & 0xFF]


def packet(dest, cc, pid, pd=(), tn=0, port=1, sub=0, src=CTRL, mlen=None):
    body = [0xCC, 0x01, 0] + list(dest) + list(src) + [tn, port, 0, sub >> 8, sub & 0xFF, cc, pid >> 8,
                                                       pid & 0xFF, len(pd)] + list(pd)
    body[2] = len(body) if mlen is None else mlen
    return body + checksum(body)


def parse(slots):
    """A response's fields; checks the start codes, the length and the checksum."""
    assert slots[0] == 0xCC and slots[1] == 0x01, f"start codes {slots[:2]}"
    n = slots[2]
    assert len(slots) == n + 2, f"message length {n}, {len(slots)} slots"
    assert slots[n:] == checksum(slots[:n]), "checksum"
    assert slots[23] == n - 24, "PDL"
    return {"dest": slots[3:9], "src": slots[9:15], "tn": slots[15], "rt": slots[16], "mc": slots[17],
            "sub": slots[18] << 8 | slots[19], "cc": slots[20], "pid": slots[21] << 8 | slots[22],
            "pd": slots[24:n]}


def dub_encode(uid, preamble=7):
    e = [b | m for b in uid for m in (0xAA, 0x55)]
    cs = sum(e) & 0xFFFF
    return [0xFE] * preamble + [0xAA] + e + [(cs >> 8) | 0xAA, (cs >> 8) | 0x55, (cs & 0xFF) | 0xAA,
                                            (cs & 0xFF) | 0x55]


def dub_decode(slots):
    """The UID in a DISC_UNIQUE_BRANCH response, or None when it does not check."""
    k = 0
    while k < len(slots) and slots[k] == 0xFE:
        k += 1
    if k > 7 or k >= len(slots) or slots[k] != 0xAA or len(slots) - k - 1 != 16:
        return None
    e = slots[k + 1:k + 13]
    c = slots[k + 13:]
    if (c[0] & c[1]) << 8 | (c[2] & c[3]) != sum(e) & 0xFFFF:
        return None
    if any(e[2 * i] | 0xAA != e[2 * i] or e[2 * i + 1] | 0x55 != e[2 * i + 1] for i in range(6)):
        return None
    return [e[2 * i] & e[2 * i + 1] for i in range(6)]


class Controller:
    """Model controller: drives RX with breaks and slots; records TX and DE."""

    def __init__(self, b):
        self.b = b
        b.drive(RX, 1)
        self.etx, self.ede = Edges(b, TX), Edges(b, DE)
        self.tn = 0

    async def send(self, slots, brk_us=176, mab_us=12, gaps_us=None):
        self.b.drive(RX, 0)
        await Timer(round(brk_us * 1e6), unit="ps")
        self.b.drive(RX, 1)
        await Timer(round(mab_us * 1e6), unit="ps")
        for k, v in enumerate(slots):
            if gaps_us and k in gaps_us:
                await Timer(round(gaps_us[k] * 1e6), unit="ps")
            for lv in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]:
                self.b.drive(RX, lv)
                await Timer(BIT_PS, unit="ps")
        return now_clk()

    def response(self, since, until):
        """Decode TX between two clocks: (break us, mab us, slots, first edge, last edge).
        Break and MAB are None when the response has no break."""
        ev = [(c, v) for c, v in self.etx.ev if since < c <= until]
        if not ev:
            return None
        first = ev[0][0]
        lows = [(c, v) for c, v in ev]
        brk = mab = None
        t = first
        nxt = [c for c, v in lows if c > first]
        if nxt and nxt[0] - first >= 88 * 50:  # a low of 88 us or more: a break
            brk = (nxt[0] - first) / 50
            t = nxt[0]
            f2 = [c for c, v in lows if c > t and v == 0]
            mab = (f2[0] - t) / 50
            t = f2[0] - 1
        else:
            t = first - 1
        slots, starts = [], []
        while True:
            falls = [c for c, v in lows if v == 0 and c > t]
            if not falls:
                break
            s = falls[0]
            bits = [self.etx.level_at(s + i * BITCLK + BITCLK // 2) for i in range(11)]
            assert bits[0] == 0 and bits[9] == 1 and bits[10] == 1, f"slot framing at {s}: {bits}"
            slots.append(sum(bits[1 + i] << i for i in range(8)))
            starts.append(s)
            t = s + 10 * BITCLK + BITCLK // 2
        end = starts[-1] + 11 * BITCLK
        grid = sorted({(c - starts[0]) % BITCLK for c, _ in ev if c >= starts[0]})
        assert grid == [0], f"edges off the 4 us grid {grid}"
        return brk, mab, slots, first, end


async def counters(b):
    return tuple(await mem(b, RPKT, 6))


async def start(dut, addr=1, ident=0):
    b = Bench(dut)
    await b.start()
    ctl = Controller(b)
    data = {UIDA + i: v for i, v in enumerate(UID)}
    data.update({ADRH: addr >> 8, ADRL: addr & 0xFF, IDENT: ident, MUTE: 0})
    data.update({a: 0 for a in range(RPKT, RFRM + 1)})
    data.update({DINFO + i: v for i, v in enumerate(DI)})
    words, _ = await load(b, fw_text(), 1, data=data)
    await Timer(100, unit="us")
    return b, ctl, len(words)


async def transact(dut, b, ctl, name, pkt, expect, **kw):
    """Send a request; expect 'none', 'dub' or a dict of response fields. Checks the
    timing: turnaround 176 us to 2 ms, break 88 to 352 us (the responder sends 176 to
    352), MAB 12 to 88 us, bits on the 4 us grid, DE high only around the response."""
    n_de = len(ctl.ede.ev)
    end = await ctl.send(pkt, **kw)
    await Timer(2500, unit="us")
    r = ctl.response(end, now_clk())
    if expect == "none":
        assert r is None, f"{name}: a response to a request that needs none"
        assert len(ctl.ede.ev) == n_de, f"{name}: DE moved"
        dut._log.info(f"RDM {name}: no response")
        return None
    assert r is not None, f"{name}: no response"
    brk, mab, slots, first, last = r
    turn = (first - end) / 50
    assert 176 <= turn <= 2000, f"{name}: turnaround {turn} us"
    de = [(c, v) for c, v in ctl.ede.ev[n_de:]]
    assert len(de) == 2 and de[0][1] == 1 and de[1][1] == 0, f"{name}: DE {de}"
    assert de[0][0] <= first and de[1][0] >= last, f"{name}: DE not around the response"
    lag = de[1][0] - last
    if expect == "dub":
        assert brk is None, f"{name}: a break before the discovery response"
        uid = dub_decode(slots)
        assert uid == UID, f"{name}: DUB response {slots} decodes to {uid}"
        assert slots == dub_encode(UID), f"{name}: encoding"
        dur = (last - first) / 50
        assert dur + turn <= 2900, f"{name}: discovery response ends {dur + turn} us after the request"
        dut._log.info(f"RDM {name}: discovery response {len(slots)} slots, UID {bytes(uid).hex()}, "
                      f"{turn:.2f} us after the request, {dur:.0f} us long, DE off {lag} clocks after the "
                      f"last stop bit")
        return slots
    assert brk is not None and 176 <= brk <= 352, f"{name}: break {brk} us"
    assert mab is not None and 12 <= mab <= 88, f"{name}: MAB {mab} us"
    f = parse(slots)
    req = parse(pkt) if len(pkt) >= 26 else None
    assert f["dest"] == list(CTRL) and f["src"] == UID, f"{name}: UIDs {f}"
    assert f["tn"] == req["tn"] and f["sub"] == req["sub"] and f["pid"] == req["pid"], f"{name}: echo {f}"
    assert f["cc"] == req["cc"] + 1 and f["mc"] == 0, f"{name}: command class {f['cc']:#x}"
    for k, v in expect.items():
        assert f[k] == v, f"{name}: {k} = {f[k]} want {v}"
    dut._log.info(f"RDM {name}: rt {f['rt']} pd {bytes(f['pd']).hex()}; turnaround {turn:.2f} us, break "
                  f"{brk:.2f} us, MAB {mab:.2f} us, {len(slots)} slots on the 4 us grid, DE off {lag} clocks "
                  f"after the last stop bit")
    return f


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_rdm_model(dut):
    """The model alone: packet length and checksum, the DUB encoding of OLA's test helper
    (UID 7a70:12345678), decode of a response with fewer preamble bytes."""
    p = packet(UID, GET, DEVINFO)
    assert p[2] == 24 and len(p) == 26 and p[24:] == checksum(p[:24])
    e = dub_encode(UID)
    assert len(e) == 24 and e[7] == 0xAA and e[8:10] == [0x7A | 0xAA, 0x7A | 0x55]
    assert dub_decode(e) == UID and dub_decode(dub_encode(UID, 0)) == UID
    bad = list(e)
    bad[10] ^= 0x01
    assert dub_decode(bad) is None
    dut._log.info("RDM model: lengths, checksum, DUB encoding round trip")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_rdm_discovery(dut):
    """DISC_UNIQUE_BRANCH over the whole range, ranges just including and just excluding
    the UID (lower = UID, upper = UID, UID + 1, UID - 1), a binary search by the model
    controller, DISC_MUTE (ACK, then silent to DUB), broadcast DISC_UN_MUTE (no response,
    answers DUB again)."""
    b, ctl, nw = await start(dut)
    bc = [0xFF] * 6
    lo, hi = [0] * 6, [0xFF] * 6

    def u(v):
        return [(v >> (8 * (5 - i))) & 0xFF for i in range(6)]
    uidv = int.from_bytes(bytes(UID), "big")
    await transact(dut, b, ctl, "DUB 0..FFFFFFFFFFFF", packet(bc, DISC, DUB, lo + hi), "dub")
    await transact(dut, b, ctl, "DUB UID..UID", packet(bc, DISC, DUB, UID + UID), "dub")
    await transact(dut, b, ctl, "DUB UID+1..max", packet(bc, DISC, DUB, u(uidv + 1) + hi), "none")
    await transact(dut, b, ctl, "DUB 0..UID-1", packet(bc, DISC, DUB, lo + u(uidv - 1)), "none")
    # binary search as in E1.20's discovery: halve the range that answers. A controller
    # stops at the first response it can decode (one responder here: the first probe);
    # the test goes on for 8 halvings, so that bounds above and below the UID in its
    # upper bytes are compared too (transact requires silence when the UID is outside).
    a, z, steps, answered = 0, (1 << 48) - 1, 0, []
    while a < z and steps < 8:
        m = (a + z) // 2
        steps += 1
        r = await transact(dut, b, ctl, f"search {a:012x}..{m:012x}", packet(bc, DISC, DUB, u(a) + u(m)),
                           "dub" if a <= uidv <= m else "none")
        answered.append(r is not None)
        if r is not None:
            z = m
        else:
            a = m + 1
    assert steps == 8 and a <= uidv <= z and z - a == (1 << 40) - 1, f"search ended at {a:012x}..{z:012x}"
    assert answered.count(True) >= 2 and answered.count(False) >= 2, f"search answers {answered}"
    f = await transact(dut, b, ctl, "DISC_MUTE", packet(UID, DISC, MUTE_PID), {"rt": 0, "pd": [0, 0]})
    assert (await mem(b, MUTE))[0] == 1
    await transact(dut, b, ctl, "DUB while muted", packet(bc, DISC, DUB, lo + hi), "none")
    await transact(dut, b, ctl, "broadcast DISC_UN_MUTE", packet(bc, DISC, UNMUTE_PID), "none")
    assert (await mem(b, MUTE))[0] == 0
    await transact(dut, b, ctl, "DUB after un-mute", packet(bc, DISC, DUB, lo + hi), "dub")
    c = await counters(b)
    assert await late(b) == (0, 0)
    dut._log.info(f"RDM discovery: 8 halvings narrowed the range to {a:012x}..{z:012x}, counters (pkt, cs, other, resp, nack, frame) {c}, "
                  f"words {nw}")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_rdm_getset(dut):
    """GET DEVICE_INFO; GET/SET DMX_START_ADDRESS with 1, 512, 0, 513 and a 1-byte PDL;
    IDENTIFY_DEVICE on, GET, off and 2 (with the ID pin); an unknown PID, SET
    DEVICE_INFO, sub-device 1; a wrong checksum, another UID, a manufacturer broadcast
    SET, an all-devices broadcast SET, a DMX packet with start code 0; the transaction
    number echoed."""
    b, ctl, _ = await start(dut, addr=17)
    d = list(DI)
    d[12:14] = [0, 17]
    await transact(dut, b, ctl, "GET DEVICE_INFO", packet(UID, GET, DEVINFO, tn=5), {"rt": 0, "pd": d})
    await transact(dut, b, ctl, "GET DMX_START_ADDRESS", packet(UID, GET, DMXADDR, tn=6), {"rt": 0, "pd": [0, 17]})
    for v, rt, pd in ((1, 0, []), (512, 0, []), (0, 2, [0, 6]), (513, 2, [0, 6])):
        await transact(dut, b, ctl, f"SET DMX_START_ADDRESS {v}", packet(UID, SET, DMXADDR, [v >> 8, v & 0xFF]),
                       {"rt": rt, "pd": pd})
    assert await mem(b, ADRH, 2) == [2, 0]
    await transact(dut, b, ctl, "SET DMX_START_ADDRESS PDL 1", packet(UID, SET, DMXADDR, [1]),
                   {"rt": 2, "pd": [0, 1]})
    await transact(dut, b, ctl, "SET IDENTIFY 1", packet(UID, SET, IDENTIFY, [1]), {"rt": 0, "pd": []})
    assert b.level(ID) == 1
    await transact(dut, b, ctl, "GET IDENTIFY", packet(UID, GET, IDENTIFY), {"rt": 0, "pd": [1]})
    await transact(dut, b, ctl, "SET IDENTIFY 0", packet(UID, SET, IDENTIFY, [0]), {"rt": 0, "pd": []})
    assert b.level(ID) == 0
    await transact(dut, b, ctl, "SET IDENTIFY 2", packet(UID, SET, IDENTIFY, [2]), {"rt": 2, "pd": [0, 6]})
    await transact(dut, b, ctl, "GET unknown PID 0x0082", packet(UID, GET, 0x0082), {"rt": 2, "pd": [0, 0]})
    await transact(dut, b, ctl, "SET DEVICE_INFO", packet(UID, SET, DEVINFO), {"rt": 2, "pd": [0, 5]})
    await transact(dut, b, ctl, "GET sub-device 1", packet(UID, GET, DEVINFO, sub=1), {"rt": 2, "pd": [0, 9]})
    bad = packet(UID, GET, DEVINFO)
    bad[-1] ^= 1
    c0 = await counters(b)
    await transact(dut, b, ctl, "wrong checksum", bad, "none")
    other = list(UID)
    other[5] ^= 1
    await transact(dut, b, ctl, "another UID", packet(other, GET, DEVINFO), "none")
    await transact(dut, b, ctl, "manufacturer broadcast SET 100",
                   packet(UID[:2] + [0xFF] * 4, SET, DMXADDR, [0, 100]), "none")
    assert await mem(b, ADRH, 2) == [0, 100]
    await transact(dut, b, ctl, "broadcast SET 200", packet([0xFF] * 6, SET, DMXADDR, [0, 200]), "none")
    assert await mem(b, ADRH, 2) == [0, 200]
    await transact(dut, b, ctl, "broadcast SET IDENTIFY 1", packet([0xFF] * 6, SET, IDENTIFY, [1]), "none")
    assert b.level(ID) == 1
    await transact(dut, b, ctl, "DMX start code 0", [0] + [0x55] * 24, "none")
    await transact(dut, b, ctl, "GET DMX_START_ADDRESS after", packet(UID, GET, DMXADDR, tn=0xA5),
                   {"rt": 0, "pd": [0, 200], "tn": 0xA5})
    c = await counters(b)
    diff = [x - y for x, y in zip(c, c0)]
    assert diff == [4, 1, 1, 1, 0, 0], f"counters moved {diff}"
    assert await late(b) == (0, 0)
    dut._log.info(f"RDM getset: counters (pkt, cs, other, resp, nack, frame) {c}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_rdm_rx_timing(dut):
    """The receive windows: break 88 us with MAB 8 us (taken), break 80 us (not a break),
    slots 2.0 ms apart (taken), a slot 2.2 ms late (dropped, counted), bit time +-2 %."""
    b, ctl, _ = await start(dut)
    await transact(dut, b, ctl, "break 88 us, MAB 8 us", packet(UID, GET, DMXADDR), {"rt": 0}, brk_us=88, mab_us=8)
    await transact(dut, b, ctl, "break 80 us", packet(UID, GET, DMXADDR), "none", brk_us=80)
    await transact(dut, b, ctl, "slot 10 after 2.0 ms", packet(UID, GET, DMXADDR), {"rt": 0}, gaps_us={10: 2000})
    c0 = await counters(b)
    await transact(dut, b, ctl, "slot 10 after 2.2 ms", packet(UID, GET, DMXADDR), "none", gaps_us={10: 2200})
    c = await counters(b)
    assert c[5] == c0[5] + 1, f"inter-slot time-out not counted {c0} {c}"
    global BIT_PS
    for k in (1.02, 0.98):
        BIT_PS = round(4_000_000 * k)
        await transact(dut, b, ctl, f"bit time x {k}", packet(UID, GET, DMXADDR), {"rt": 0})
    BIT_PS = 4_000_000
    assert await late(b) == (0, 0)
