# USB PD r3.3 의 물리 계층(5장)과 protocol 계층(6, 7장)으로 쓴 독립 source 모델로 usbpd_sink.pe 의 BMC, 4b5b, CRC-32, GoodCRC, Request 를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/usbpd.md), COCOTB_TEST_MODULES=test_usbpd;
USBPD_FW selects another firmware file (controls).

The source model is written from the Universal Serial Bus Power Delivery Specification,
Revision 3.3, Version 1.0 (October 2026), not from the firmware:
- 5.3.1.1: packet = preamble, SOP*, 4b5b payload, 4b5b CRC, EOP. 5.3.1.1.1: preamble of
  64 alternating bits starting with 0 and ending with 1, not 4b5b encoded. Table 5.2: the
  4b5b symbols and K-codes (b0 sent first, low nibble of each byte first, Figure 5.1).
  Table 5.3: SOP = Sync-1 Sync-1 Sync-1 Sync-2, SOP' = Sync-1 Sync-1 Sync-3 Sync-3.
- 5.3.1.1.4: CRC-32, polynomial 04C11DB7h, initial FFFFFFFFh, from byte 0 bit 0 to bit 7,
  remainder complemented; Figure 5.1: the GoodCRC payload 41h 02h has txCrc 46B50D97h.
- 5.3.3: BMC, a transition at the start of every unit interval and one more in the
  middle of a 1. 5.3.4 rules 2 to 6: the preamble starts low; the frame ends with a
  trailing edge; low after it: hold low tHoldLowBMC, release by tEndDriveBMC; high after
  it: high for 1 UI, then low tHoldLowBMC, release by tEndDriveBMC.
- Table 5.9: fBitRate 270 to 330 kbit/s. Table 5.10: pBitRate 0.25 % (against the
  average of the last 32 preamble bits, 5.3.4.8), tEndDriveBMC 23 us max, tHoldLowBMC
  1 us min, tInterFrameGap 25 us min.
- Table 6.2: Message Header (type 4..0, data role 5, revision 7..6 = 10b, power role 8,
  MessageID 11..9, number of data objects 14..12). Tables 6.4/6.5: GoodCRC 1, Accept 3,
  PS_RDY 6 (control); Source_Capabilities 1, Request 2 (data). Table 6.8: fixed PDO
  voltage 19..10 in 50 mV, maximum current 9..0 in 10 mA. Table 6.19: fixed RDO, object
  position 31..28, operating current 19..10, maximum operating current 9..0 (equal).
- 7.31.1: the receiver answers with GoodCRC within tTransmit (195 us, from the last bit of
  the EOP to the first bit of the GoodCRC preamble); the sender's CRCReceiveTimer is
  tReceive (0.9 to 1.1 ms) and it retries nRetryCount (2) times, each retry starting
  within tRetry (195 us) of the timer expiring (Tables 7.10, 7.12). 7.32.1: GoodCRC carries the MessageID of
  the Message; a Message with the stored MessageID is acknowledged and dropped.
- Table 5.11 / 5.3.4.9: the sink's receiver must accept the whole fBitRate range; the
  model sends at 270, 300 and 330 kbit/s.
Only the host interface (POS setting, event bytes, counter addresses) is taken from
docs/usbpd.md. Results are printed as 'PD ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("USBPD_FW", os.path.join(HERE, "..", "firmware", "usbpd_sink.pe"))
CC = 0
S_POS = 0x00
C_GOOD, C_BAD, C_DUP, C_RTRY = 0x10, 0x11, 0x12, 0x13
US = 1_000_000  # ps

# Table 5.2
ENC = [0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111,
       0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101]
SYNC1, SYNC2, SYNC3, RST1, RST2, EOP = 0b11000, 0b10001, 0b00110, 0b00111, 0b11001, 0b01101
SOP = [SYNC1, SYNC1, SYNC1, SYNC2]
SOP1 = [SYNC1, SYNC1, SYNC3, SYNC3]
DEC = {v: i for i, v in enumerate(ENC)}
# Tables 5.9, 5.10, 7.31
F_MIN, F_MAX = 270e3, 330e3
P_BITRATE = 0.25
T_HOLDLOW_MIN, T_ENDDRIVE_MAX, T_IFG_MIN = 1.0, 23.0, 25.0          # us
T_TRANSMIT_MAX, T_RECEIVE, T_RETRY_MAX = 195.0, (900.0, 1100.0), 195.0
N_RETRY = 2
GOODCRC, ACCEPT, PS_RDY = 1, 3, 6
SRC_CAP, REQUEST = 1, 2


def now_us():
    return get_sim_time("ps") / US


# ---------------------------------------------------------------- spec model
def crc32(data):
    """5.3.1.1.4 as a shift register: polynomial 04C11DB7h, initial FFFFFFFFh, byte 0 bit
    0 first, remainder complemented. Returns c31..c0."""
    c = 0xFFFFFFFF
    for byte in data:
        for i in range(8):
            fb = (c >> 31) ^ (byte >> i & 1)
            c = (c << 1) & 0xFFFFFFFF
            if fb:
                c ^= 0x04C11DB7
    return c ^ 0xFFFFFFFF


def tx_crc(data):
    """The CRC 'reformatted into LSB first order' (Figure 5.1 step 3): c31 is the first
    bit on the wire, so the value sent least significant bit first is c reversed."""
    c = crc32(data)
    return int(f"{c:032b}"[::-1], 2)


def header(mtype, ndo, mid, ppr, pdr, rev=2):
    return mtype | pdr << 5 | rev << 6 | ppr << 8 | mid << 9 | ndo << 12


def parse_header(h):
    return dict(type=h & 0x1F, pdr=h >> 5 & 1, rev=h >> 6 & 3, ppr=h >> 8 & 1,
                mid=h >> 9 & 7, ndo=h >> 12 & 7, ext=h >> 15)


def fixed_pdo(mv, ma, flags=0):
    """Table 6.8 / 6.10: fixed supply, voltage in 50 mV, maximum current in 10 mA."""
    return flags << 20 | (mv // 50) << 10 | ma // 10


def message(hdr, objs=()):
    return bytes(hdr.to_bytes(2, "little") + b"".join(o.to_bytes(4, "little") for o in objs))


def packet_bits(payload, sop=SOP, crc_xor=0, symbols=None):
    """Preamble, SOP*, payload and CRC as 4b5b symbols (low nibble first), EOP; each
    symbol b0 first."""
    bits = [i & 1 for i in range(64)]
    if symbols is None:
        data = bytes(payload) + (tx_crc(payload) ^ crc_xor).to_bytes(4, "little")
        symbols = list(sop) + [s for byte in data for s in (ENC[byte & 15], ENC[byte >> 4])] + [EOP]
    for s in symbols:
        bits += [s >> i & 1 for i in range(5)]
    return bits


def bmc_halves(bits):
    """BMC half-UI levels; the line starts low."""
    lv, out = 1, []
    for b in bits:
        lv ^= 1
        out.append(lv)
        if b:
            lv ^= 1
        out.append(lv)
    return out


def bmc_decode(ev, off):
    """ev: (clock, level) for the chip driving the line, first entry when it starts
    driving; off: clock at which it lets go. Rebuilds half cells from the edge times,
    decodes the bits, SOP, symbols up to the EOP, and checks the end of the frame."""
    t = [e[0] for e in ev]
    lv = [e[1] for e in ev]
    assert lv[0] == 0, "5.3.4 rule 2: the preamble starts low"
    h = (t[1] - t[0]) / 2               # preamble bit 0 is a 0: one UI without a middle edge
    cells, edge_at = [], {}
    for i in range(len(t) - 1):
        n = round((t[i + 1] - t[i]) / h)
        assert n >= 1, f"edge {t[i + 1] - t[i]} clocks after the last"
        edge_at[len(cells)] = (t[i], i)
        cells += [lv[i]] * n
    edge_at[len(cells)] = (t[-1], len(t) - 1)
    cells.append(lv[-1])

    def bit(k):
        assert 2 * k in edge_at, f"no transition at the start of bit {k}"
        return int(cells[2 * k] != cells[2 * k + 1])

    bits = [bit(k) for k in range(64)]
    assert bits == [k & 1 for k in range(64)], f"preamble {bits}"
    syms, k = [], 64
    while True:
        assert len(syms) < 100, "no EOP"
        s = sum(bit(k + i) << i for i in range(5))
        syms.append(s)
        k += 5
        if s == EOP:
            break
    nbits = k
    assert 2 * nbits in edge_at, "5.3.4 rule 4: no trailing edge after the last bit"
    t_end, i_end = edge_at[2 * nbits]
    start = [edge_at[2 * j][0] for j in range(nbits + 1)]
    ivals = [t[i + 1] - t[i] for i in range(i_end)]
    tail = ev[i_end:]
    if tail[0][1] == 0:
        assert len(tail) == 1, f"edges after the trailing edge {tail}"
        hold = (off - t_end) * CLK_PS / US
        high_ui = None
    else:
        assert len(tail) == 2 and tail[1][1] == 0, f"after a high trailing edge {tail}"
        high_ui = tail[1][0] - t_end
        hold = (off - tail[1][0]) * CLK_PS / US
    return dict(syms=syms, start=start, t0=t[0], t_end=t_end, off=off, ivals=ivals,
                hold_us=hold, high_ui=high_ui, enddrive_us=(off - t_end) * CLK_PS / US, h=h)


def frame_payload(syms):
    """SOP kind and payload bytes (CRC checked) from the symbols; None when not valid."""
    sop = syms[:4]
    data = []
    for s in syms[4:-1]:
        if s not in DEC:
            return None, None
        data.append(DEC[s])
    if len(data) % 2:
        return None, None
    by = bytes(data[i] | data[i + 1] << 4 for i in range(0, len(data), 2))
    payload, crc = by[:-4], int.from_bytes(by[-4:], "little")
    if tx_crc(payload) != crc:
        return sop, False
    return sop, payload


def check_timing(d, tag):
    """Bit rate (Table 5.9), drift against the preamble (5.3.4.8), the end of the frame
    (5.3.4 rules 4 to 6, Table 5.10). Returns the measurements."""
    s = d["start"]
    ui_ref = (s[64] - s[32]) / 32                       # clocks
    f_ref = 50e6 / ui_ref
    assert F_MIN <= f_ref <= F_MAX, f"{tag}: refBitRate {f_ref / 1e3:.1f} kbit/s"
    drift = max(abs(32 / (s[k + 32] - s[k]) * ui_ref - 1) * 100 for k in range(64, len(s) - 32))
    assert drift <= P_BITRATE, f"{tag}: pBitRate {drift:.3f} %"
    assert d["hold_us"] >= T_HOLDLOW_MIN, f"{tag}: low for {d['hold_us']:.2f} us before release"
    assert d["enddrive_us"] <= T_ENDDRIVE_MAX, f"{tag}: released {d['enddrive_us']:.2f} us after the last bit"
    if d["high_ui"] is not None:
        assert abs(d["high_ui"] - ui_ref) <= 1, f"{tag}: high {d['high_ui']} clocks after the trailing edge"
    return dict(ui=ui_ref, f=f_ref, drift=drift, ivals=sorted(set(d["ivals"])), hold=d["hold_us"],
                end=d["enddrive_us"], high=d["high_ui"])


# ---------------------------------------------------------------- bench
class ChipTx:
    """The chip's own transmissions on CC: from uio_oe[0] rising to falling, every level
    change with its clock number."""

    def __init__(self, dut):
        self.dut, self.frames, self.cur = dut, [], None
        cocotb.start_soon(self._run())

    async def _run(self):
        dut, oe0 = self.dut, 0
        while True:
            await First(Edge(dut.p0), Edge(dut.uio_oe))
            await ReadOnly()
            clk = round(get_sim_time("ps") / CLK_PS)
            oe, lv = int(dut.uio_oe.value) & 1, int(dut.p0.value)
            if oe and not oe0:
                self.cur = [(clk, lv)]
            elif oe and self.cur is not None and lv != self.cur[-1][1]:
                self.cur.append((clk, lv))
            elif not oe and oe0 and self.cur is not None:
                self.frames.append((self.cur, clk))
                self.cur = None
            oe0 = oe


class Source:
    """USB PD source (Port Power Role 1, DFP) on CC, written from chapters 5 to 7."""

    def __init__(self, b, mon, rate=300e3):
        self.b, self.mon, self.rate = b, mon, rate
        self.mid = 0
        self.seen = 0
        self.log = []
        self.meas = []

    async def send_bits(self, bits, rate=None):
        """BMC on CC; returns the time (us) of the trailing edge (end of the last bit)."""
        half = round(1e12 / (rate or self.rate) / 2)
        halves = bmc_halves(bits)
        segs = []
        for v in halves:
            if segs and segs[-1][0] == v:
                segs[-1][1] += 1
            else:
                segs.append([v, 1])
        for v, n in segs:
            self.b.drive(CC, v)
            await Timer(half * n, unit="ps")
        last = halves[-1] ^ 1                      # trailing edge
        t_end = now_us()
        self.b.drive(CC, last)
        if last:
            await Timer(2 * half, unit="ps")       # high for 1 UI
            self.b.drive(CC, 0)
        await Timer(2 * US, unit="ps")             # tHoldLowBMC
        self.b.drive(CC, None)
        return t_end

    async def send(self, payload, **kw):
        rate = kw.pop("rate", None)
        return await self.send_bits(packet_bits(payload, **kw), rate)

    async def next_chip(self, timeout_us):
        t0 = now_us()
        while len(self.mon.frames) <= self.seen:
            if now_us() - t0 > timeout_us:
                return None
            await Timer(2, unit="us")
        ev, off = self.mon.frames[self.seen]
        self.seen += 1
        d = bmc_decode(ev, off)
        d["t0_us"] = d["t0"] * CLK_PS / US
        d["tend_us"] = d["t_end"] * CLK_PS / US
        d["off_us"] = off * CLK_PS / US
        d["sop"], d["payload"] = frame_payload(d["syms"])
        return d

    def chip_msg(self, d, tag):
        assert d["sop"] == SOP, f"{tag}: SOP* {d['sop']}"
        assert d["payload"], f"{tag}: CRC or symbols wrong {d['syms']}"
        self.meas.append(check_timing(d, tag))
        h = parse_header(int.from_bytes(d["payload"][:2], "little"))
        assert h["rev"] == 2 and h["ppr"] == 0 and h["pdr"] == 0 and h["ext"] == 0, f"{tag}: header {h}"
        objs = [int.from_bytes(d["payload"][2 + 4 * i:6 + 4 * i], "little") for i in range(h["ndo"])]
        assert len(d["payload"]) == 2 + 4 * h["ndo"], f"{tag}: length"
        return h, objs

    async def expect_goodcrc(self, t_end, mid, tag):
        """The chip's GoodCRC for a Message whose last bit ended at t_end (us)."""
        d = await self.next_chip(T_RECEIVE[0])
        assert d is not None, f"{tag}: no GoodCRC within tReceive"
        h, _ = self.chip_msg(d, tag)
        assert (h["type"], h["ndo"], h["mid"]) == (GOODCRC, 0, mid), f"{tag}: {h}"
        gap = d["t0_us"] - t_end
        assert T_IFG_MIN <= gap <= T_TRANSMIT_MAX, f"{tag}: GoodCRC preamble {gap:.2f} us after the EOP"
        self.log.append((tag, gap))
        return d

    async def message(self, mtype, objs=(), retries=N_RETRY, tag="", **kw):
        """Send a Message and wait for its GoodCRC, retrying like 7.31.1 (the model waits
        the nominal tReceive). Returns the GoodCRC frame; the MessageID moves on."""
        hdr = header(mtype, len(objs), self.mid, 1, 1)
        for attempt in range(retries + 1):
            t_end = await self.send(message(hdr, objs), **kw)
            d = await self.next_chip(1000.0)
            if d is not None:
                break
            kw.pop("crc_xor", None)
        assert d is not None, f"{tag}: no GoodCRC after {retries} retries"
        h, _ = self.chip_msg(d, tag)
        assert (h["type"], h["ndo"], h["mid"]) == (GOODCRC, 0, self.mid), f"{tag}: {h}"
        gap = d["t0_us"] - t_end
        assert T_IFG_MIN <= gap <= T_TRANSMIT_MAX, f"{tag}: GoodCRC preamble {gap:.2f} us after the EOP"
        self.log.append((tag, gap))
        self.mid = (self.mid + 1) & 7
        return d, attempt

    async def goodcrc(self, d, mid):
        """Answer a chip Message with GoodCRC after tInterFrameGap."""
        await Timer(max(0, round((d["tend_us"] + 40 - now_us()) * US)), unit="ps")
        return await self.send(message(header(GOODCRC, 0, mid, 1, 1)))

    async def expect_request(self, t_prev_us, tag):
        d = await self.next_chip(15000.0)
        assert d is not None, f"{tag}: no Request within tReceiverResponse"
        h, objs = self.chip_msg(d, tag)
        assert (h["type"], h["ndo"]) == (REQUEST, 1), f"{tag}: {h}"
        assert d["t0_us"] - t_prev_us >= T_IFG_MIN, f"{tag}: Request {d['t0_us'] - t_prev_us:.2f} us after the GoodCRC"
        rdo = objs[0]
        return d, h, dict(pos=rdo >> 28, op=rdo >> 10 & 0x3FF, mx=rdo & 0x3FF, rest=rdo >> 20 & 0xFF)


async def boot(dut, settings=None):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, 0x00] + [0] * 32)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(dut.clk, 400)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def events(b):
    st = (await b.status())[3] & 7
    return (await b.xfer([0x21] + [0] * st))[1:] if st else []


async def late(b):
    st = (await b.status())[3]
    return st >> 3 & 1, st >> 7 & 1


def summary(meas):
    ivals = sorted({v for m in meas for v in m["ivals"]})
    return (f"edge intervals {ivals} clocks, bit rate {min(m['f'] for m in meas) / 1e3:.2f}.."
            f"{max(m['f'] for m in meas) / 1e3:.2f} kbit/s, drift <= {max(m['drift'] for m in meas):.3f} %, "
            f"low before release {min(m['hold'] for m in meas):.2f}..{max(m['hold'] for m in meas):.2f} us, "
            f"released {max(m['end'] for m in meas):.2f} us after the last bit at most, high after the trailing "
            f"edge {sorted({m['high'] for m in meas if m['high'] is not None})} clocks, {len(meas)} frames")


PDOS = [fixed_pdo(5000, 3000, flags=0x040), fixed_pdo(9000, 2000), fixed_pdo(15000, 1500)]


async def contract(src, b, pdos, pos_want, cur_want, tag, rate=None):
    """Source_Capabilities -> GoodCRC -> Request -> GoodCRC -> Accept -> GoodCRC ->
    PS_RDY -> GoodCRC; returns the Request fields."""
    kw = {"rate": rate} if rate else {}
    gc, _ = await src.message(SRC_CAP, pdos, tag=f"{tag} caps", **kw)
    d, h, rdo = await src.expect_request(gc["tend_us"], f"{tag} request")
    assert rdo["pos"] == pos_want and rdo["op"] == cur_want and rdo["mx"] == cur_want and rdo["rest"] == 0, f"{tag}: RDO {rdo}"
    pdo = pdos[pos_want - 1]
    assert rdo["op"] <= (pdo & 0x3FF), "operating current above the PDO maximum"
    await src.goodcrc(d, h["mid"])
    await Timer(1, unit="ms")
    await src.message(ACCEPT, tag=f"{tag} accept", **kw)
    await Timer(2, unit="ms")
    await src.message(PS_RDY, tag=f"{tag} ps_rdy", **kw)
    return rdo, h


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_pd_model(dut):
    """The model against the spec's own example and its own inverse."""
    assert tx_crc(bytes([0x41, 0x02])) == 0x46B50D97, hex(tx_crc(bytes([0x41, 0x02])))
    assert len(set(ENC)) == 16 and not set(ENC) & {SYNC1, SYNC2, SYNC3, RST1, RST2, EOP}
    for pay in (bytes([0x41, 0x02]), message(header(SRC_CAP, 3, 5, 1, 1), PDOS)):
        bits = packet_bits(pay)
        halves = bmc_halves(bits)
        ev, lvl = [], None
        tail = [halves[-1] ^ 1] * 2 + ([0] * 2 if halves[-1] == 0 else [])
        for i, v in enumerate(halves + tail):
            if v != lvl:
                ev.append((84 * i, v))
                lvl = v
        d = bmc_decode(ev, 84 * (len(halves) + len(tail)) + 50)
        sop, got = frame_payload(d["syms"])
        assert sop == SOP and got == pay
    dut._log.info("PD model: Figure 5.1 txCrc 46B50D97h, 4b5b table, BMC encode/decode round trip")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pd_contract(dut):
    """A fixed-supply contract at 300 kbit/s: three PDOs, POS 2 (9 V, 2 A). Every chip
    frame: preamble, SOP, CRC, bit rate, drift, trailing edge, hold and release; every
    GoodCRC between tInterFrameGap and tTransmit after the EOP."""
    b, words = await boot(dut, {S_POS: [2]})
    mon = ChipTx(dut)
    src = Source(b, mon)
    rdo, h = await contract(src, b, PDOS, 2, 200, "contract")
    await Timer(200, unit="us")
    ev = await events(b)
    assert ev == [0x31, 0x01, 0x03, 0x06], f"events {[hex(x) for x in ev]}"
    cnt = await mem(b, C_GOOD, 4)
    assert cnt == [4, 0, 0, 0], f"counters {cnt}"
    assert await late(b) == (0, 0)
    gaps = [g for _, g in src.log]
    dut._log.info(f"PD contract: Request object {rdo['pos']} at {rdo['op'] * 10} mA, MessageID {h['mid']}; events "
                  f"{[hex(x) for x in ev]}; GoodCRC {min(gaps):.2f}..{max(gaps):.2f} us after the EOP; "
                  f"{summary(src.meas)}; counters {cnt}; words {words}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_pd_rates(dut):
    """Source_Capabilities with seven PDOs (the longest SPR message) at the two ends of
    fBitRate, 270 and 330 kbit/s, and a whole contract at each; POS 7."""
    b, _ = await boot(dut, {S_POS: [7]})
    mon = ChipTx(dut)
    src = Source(b, mon)
    pdos = [fixed_pdo(5000, 3000)] + [fixed_pdo(5000 + 1000 * k, 3000 - 250 * k) for k in range(1, 7)]
    out = []
    for rate in (270e3, 330e3):
        rdo, h = await contract(src, b, pdos, 7, (3000 - 250 * 6) // 10, f"{rate / 1e3:.0f}k", rate=rate)
        await Timer(200, unit="us")
        ev = await events(b)
        assert ev == [0x71, 0x01, 0x03, 0x06], f"{rate}: events {[hex(x) for x in ev]}"
        out.append((rate, h["mid"]))
    assert [m for _, m in out] == [0, 1], f"Request MessageIDs {out}"
    assert await late(b) == (0, 0)
    gaps = [g for _, g in src.log]
    dut._log.info(f"PD rates: 7 PDOs at 270 and 330 kbit/s, contracts made, Request MessageIDs 0 and 1; "
                  f"GoodCRC {min(gaps):.2f}..{max(gaps):.2f} us after the EOP; {summary(src.meas)}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_pd_errors(dut):
    """A wrong CRC, SOP', a bad 5b symbol: no GoodCRC; a repeated MessageID: GoodCRC but
    dropped; no GoodCRC to the chip's Request: retries after tReceive with the same
    MessageID, nRetryCount of them, then the failure event."""
    b, _ = await boot(dut, {S_POS: [1]})
    mon = ChipTx(dut)
    src = Source(b, mon)
    caps = message(header(SRC_CAP, 3, 0, 1, 1), PDOS)
    # a wrong CRC: no answer; the retry with the same MessageID is answered
    t_end = await src.send(caps, crc_xor=0x00010000)
    assert await src.next_chip(T_RECEIVE[1]) is None, "GoodCRC to a wrong CRC"
    # SOP' and a frame with a 5b error symbol
    await src.send(caps, sop=SOP1)
    assert await src.next_chip(T_RECEIVE[1]) is None, "GoodCRC to SOP'"
    bad = packet_bits(caps)
    bad[64 + 20 + 5 * 3:64 + 20 + 5 * 4] = [0, 0, 0, 0, 0]
    await src.send_bits(bad)
    assert await src.next_chip(T_RECEIVE[1]) is None, "GoodCRC to a frame with symbol 00000"
    assert (await mem(b, C_BAD))[0] == 2, "the wrong CRC and the bad symbol are counted"
    gc, _ = await src.message(SRC_CAP, PDOS, tag="caps")
    # no GoodCRC to the first two attempts of the Request: two retries
    starts = []
    d, h, rdo = await src.expect_request(gc["tend_us"], "request")
    starts.append(d)
    for k in range(N_RETRY):
        d2 = await src.next_chip(2500.0)          # the retry starts within 1.295 ms and lasts 0.5 ms
        if d2 is None:
            st = await b.status()
            vars_ = await mem(b, 0, 0x17)
            assert False, f"retry {k + 1} missing; status {st}; vars {vars_}"
        h2, objs = src.chip_msg(d2, f"retry {k + 1}")
        assert (h2["type"], h2["mid"]) == (REQUEST, h["mid"]), f"retry {k + 1}: {h2}"
        starts.append(d2)
    waits = [s2["t0_us"] - s1["tend_us"] for s1, s2 in zip(starts, starts[1:])]
    for w in waits:
        assert T_RECEIVE[0] <= w <= T_RECEIVE[1] + T_RETRY_MAX, f"retry {w:.1f} us after the last EOP"
    await src.goodcrc(starts[-1], h["mid"])
    await Timer(1, unit="ms")
    # Accept, then the same Accept again as if the GoodCRC had been lost
    hdr = header(ACCEPT, 0, src.mid, 1, 1)
    t_end = await src.send(message(hdr))
    await src.expect_goodcrc(t_end, src.mid, "accept")
    await Timer(1100, unit="us")
    t_end = await src.send(message(hdr))
    await src.expect_goodcrc(t_end, src.mid, "accept again")
    src.mid = (src.mid + 1) & 7
    await Timer(1, unit="ms")
    await src.message(PS_RDY, tag="ps_rdy")
    await Timer(200, unit="us")
    ev = await events(b)
    assert ev == [0x31, 0x01, 0x03, 0x06], f"events {[hex(x) for x in ev]}"
    # new capabilities; the Request is never acknowledged: 1 + nRetryCount attempts
    gc, _ = await src.message(SRC_CAP, PDOS, tag="caps 2")
    d, h3, _ = await src.expect_request(gc["tend_us"], "request 2")
    assert h3["mid"] == (h["mid"] + 1) & 7
    n = 1
    while await src.next_chip(2500.0) is not None:
        n += 1
    assert n == 1 + N_RETRY, f"{n} attempts"
    ev = await events(b)
    assert ev == [0x31, 0x00], f"events {[hex(x) for x in ev]}"
    cnt = await mem(b, C_GOOD, 4)
    assert cnt[1:] == [2, 1, 4], f"counters {cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"PD errors: wrong CRC, SOP' and symbol 00000 not answered; the repeated Accept answered "
                  f"with MessageID {src.mid - 1} and dropped; Request retries {[round(w, 1) for w in waits]} us "
                  f"after the previous EOP; {n} attempts without GoodCRC then event 00h; counters {cnt}")
