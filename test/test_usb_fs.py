# Protocol Block 위의 USB full-speed HID 장치 펌웨어(usb_fs_pb.pe)를 USB 2.0 사양서로 쓴 full-speed 호스트 모델로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_usb_fs

Reference model, written from the USB 2.0 specification (usb_20.pdf, usb.org) and
independent of the RTL and the firmware:
  line coding imported from test_usb.py, checked there against the crcdes.pdf examples:
    NRZI 7.1.8, bit stuffing 7.1.9, SYNC 7.1.10, CRC5 / CRC16 8.3.5, token format 8.4.1;
  full speed, in this file: levels Table 7-2 (J = D+ high, D- low), rate 7.1.11
    (TFDRATE 12 Mb/s +-0.25 %), source jitter 7.1.13.1.1 and Table 7-9 (TDJ1, TDJ2,
    TFDEOP, TFEOPT), receiver jitter 7.1.15.1, Table 7-4 and Table 7-9 (TJR1 18.5 ns,
    TJR2 9 ns), EOP 7.1.13.2.1 (TFEOPR 82 ns), dribble 7.1.9.1, turnaround 7.1.18.1
    (TIPD 2, TRSPIPD1 6.5 bit times), host timeout 7.1.19.1 (16 to 18 bit times), reset
    7.1.7.5 (TDETRST 2.5 us), PIDs Table 8-1, handshakes 8.4.6, toggles 8.6, control
    transfers 8.5.3, requests 9.3 and 9.4, HID 1.11 class requests.
The device side is judged at the pins only: the receiver below decodes the chip's packets
from the edge times with the +-1/4 bit window of 7.1.15.1 and measures their jitter.
The descriptors are the documented interface of usb_fs_pb.pe (docs/usb_fs.md).
Results are printed as 'USBFS ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, First, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_usb import SYNC_BITS, bits_lsb, crc16, data_packet, decode, encode, token  # noqa: E402

T_BIT = 1e12 / 12e6                      # 83333.33 ps, 7.1.11
J, K, SE0 = "J", "K", "0"
LEVELS = {J: (1, 0), K: (0, 1), SE0: (0, 0)}   # (D+, D-), Table 7-2, full speed
# PIDs, Table 8-1 (the 4-bit field; the byte on the wire adds the check nibble)
P_OUT, P_IN, P_SOF, P_SETUP = 0x1, 0x9, 0x5, 0xD
P_DATA0, P_DATA1, P_ACK, P_NAK, P_STALL = 0x3, 0xB, 0x2, 0xA, 0xE
NAMES = {0x2: "ACK", 0xA: "NAK", 0xE: "STALL", 0x3: "DATA0", 0xB: "DATA1"}
# Table 7-9 and Table 7-4, ns
TDJ1, TDJ2, TJR1, TJR2 = 3.5, 4.0, 18.5, 9.0
TFEOPT = (160.0, 175.0)
TFDEOP = (-2.0, 5.0)
TRSPIPD1, TIPD = 6.5, 2.0
QUANT = 20.0 / 3       # the clock grid's bound: 10 ns steps, edges 0 to 6.67 ns late (docs/usb_fs.md)
# Gate level with SDF delays (test/run_sdf_gl.sh sets SDF_CORNER): D+ and D- may change a few
# ps apart; the receiver below takes an SE0 or SE1 shorter than TFST inside a J/K transition
# as part of the transition (Host._record).
SDF_CORNER = os.environ.get("SDF_CORNER", "none")
SDF = SDF_CORNER != "none"
TFST_PS = 14000        # width of SE0 during a differential transition, full speed
# With SDF the delays from the clock to D+ and D- also differ between the rising-edge and
# the falling-edge flip-flops and between rise and fall of the pad path (pin P0: 0.06 ns
# between rise and fall in the slow corner of the final netlist d5e01a4c, test_sdf.py), so the bounds of
# the zero-delay grid (QUANT, SE0 of 170 ns) get 0.2 ns more; report_tx prints the excess.
SDF_SPREAD = 0.2 if SDF else 0.0
# Host SPI commands (docs/architecture.md)
FRAME_W, FRAME_TX, LINE_CFG, RX_ARM, RX_STATUS, CAP_R = 0x40, 0x41, 0x42, 0x43, 0x44, 0x32

# The device's descriptors as documented in docs/usb_fs.md (the test's own copy).
DEVICE = bytes([18, 1, 0x00, 0x02, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01,
                0, 0, 0, 1])
CONFIG = bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50,
                9, 4, 0, 0, 1, 3, 0, 0, 0,
                9, 0x21, 0x11, 0x01, 0, 1, 0x22, 21, 0,
                7, 5, 0x81, 3, 2, 0, 10])
REPORT = bytes([0x06, 0x00, 0xFF, 0x09, 0x01, 0xA1, 0x01, 0x15, 0x00, 0x26, 0xFF, 0x00,
                0x75, 0x08, 0x95, 0x02, 0x09, 0x01, 0x81, 0x02, 0xC0])


def pid_byte(p):
    return p | ((~p & 0xF) << 4)


def handshake(p):
    return [pid_byte(p)]


def setup_bytes(rtype, req, value, index, length):
    """Device request, 9.3: bmRequestType, bRequest, wValue, wIndex, wLength (LE)."""
    return [rtype, req, value & 0xFF, value >> 8, index & 0xFF, index >> 8,
            length & 0xFF, length >> 8]


def check_descriptors():
    """Chapter 9 structure of the documented descriptors (9.6.1, 9.6.3, 9.6.5, 9.6.6, HID 6.2.1)."""
    assert DEVICE[0] == len(DEVICE) == 18 and DEVICE[1] == 1 and DEVICE[7] in (8, 16, 32, 64)
    assert CONFIG[1] == 2 and CONFIG[2] | CONFIG[3] << 8 == len(CONFIG)
    i, kinds = 0, []
    while i < len(CONFIG):
        kinds.append(CONFIG[i + 1])
        i += CONFIG[i]
    assert i == len(CONFIG) and kinds == [2, 4, 0x21, 5], kinds
    hid = CONFIG[18:27]
    assert hid[6] == 0x22 and hid[7] | hid[8] << 8 == len(REPORT)
    ep = CONFIG[27:34]
    assert ep[2] == 0x81 and ep[3] == 3   # EP1 IN, interrupt


check_descriptors()


# ---------------------------------------------------------------- line model
def bus_state(dut):
    v = int(dut.uio_in.value)
    return {(1, 0): J, (0, 1): K, (0, 0): SE0}.get((v & 1, (v >> 1) & 1), "1")


def analyse(ch):
    """Decode one chip packet from its bus changes [(ps, state)], first one the SOP (J to K),
    ending with the J after the SE0. Each J/K interval must be n bit times within the
    +-1/4 bit window of 7.1.15.1; the bits go through test_usb.decode (SYNC, stuffing,
    whole bytes). Returns the bytes and the timing in ns."""
    assert ch[0][1] == K, f"SOP {ch[0]}"
    k = next(i for i, (_, s) in enumerate(ch) if s == SE0)
    assert ch[k + 1][1] == J and k + 2 == len(ch), f"EOP {ch[k:]}"
    tr = ch[:k]
    states, nxt, pair = [], [], []
    for i in range(1, len(tr)):
        dt = tr[i][0] - tr[i - 1][0]
        n = round(dt / T_BIT)
        err = dt - n * T_BIT
        assert n >= 1 and abs(err) < T_BIT / 4, f"interval {dt} ps is not n bits"
        states += [tr[i - 1][1]] * n
        nxt.append(err / 1000)
        if i >= 2:
            d2 = tr[i][0] - tr[i - 2][0]
            pair.append((d2 - round(d2 / T_BIT) * T_BIT) / 1000)
    dt = ch[k][0] - tr[-1][0]
    n = round(dt / T_BIT)
    states += [tr[-1][1]] * n
    eop = (dt - n * T_BIT) / 1000
    se0 = (ch[k + 1][0] - ch[k][0]) / 1000
    pkt, nstuff = decode(states + [SE0, SE0, J])
    pkt = bytes(pkt)
    # grid error: every edge against SOP + N bit times
    grid = [((t - tr[0][0]) - round((t - tr[0][0]) / T_BIT) * T_BIT) / 1000 for t, _ in tr + [ch[k]]]
    return pkt, {"next": nxt, "pair": pair, "eop": eop, "se0": se0, "grid": grid,
                 "nstuff": nstuff, "bits": len(states)}


class Host:
    """Full-speed host on P0 (D+) and P1 (D-). The bus idles as the pull resistors leave
    it: J when the chip drives P2 high (its 1.5 kOhm D+ pull-up), else SE0 (the host's
    15 kOhm pull-downs). attached=True keeps J for line tests without firmware."""

    def __init__(self, b, rate=0.0, dcd_ns=0.0, jit_ns=0.0, seed=1, gap_bits=TIPD,
                 attached=None):
        self.b, self.dut = b, b.dut
        self.bit = T_BIT / (1 + rate)
        self.dcd = dcd_ns * 1000
        self.jit = jit_ns * 1000
        self.rng = random.Random(seed)
        self.gap = gap_bits
        self.forced = attached
        self.driving = False
        self.changes = []
        self.skew = 0              # longest SE0 or SE1 inside a J/K transition, ps (SDF runs)
        self.last_end = 0          # SE0-to-J time of the last packet on the bus
        self.turn = {}             # answer kind -> turnaround in bit times
        self.turn_rows = []        # (kind, host SE0-to-J ps, chip first OE ps, chip SOP ps), turn_judge
        self.tx = {"next": [], "pair": [], "eop": [], "se0": [], "grid": [], "packets": 0}
        self.log = []
        self.idle()
        cocotb.start_soon(self._record())
        cocotb.start_soon(self._follow_pullup())

    def attached(self):
        if self.forced is not None:
            return self.forced
        return bool(int(self.dut.uio_oe.value) >> 2 & int(self.dut.uio_out.value) >> 2 & 1)

    def drive(self, state):
        dp, dm = LEVELS[state]
        self.b.oe |= 3
        self.b.out = (self.b.out & ~3) | dp | (dm << 1)
        self.dut.ext_oe.value = self.b.oe
        self.dut.ext_out.value = self.b.out

    def idle(self):
        self.drive(J if self.attached() else SE0)

    async def _follow_pullup(self):
        while True:
            await First(self.dut.uio_oe.value_change, self.dut.uio_out.value_change)
            if not self.driving:
                self.idle()

    async def _record(self):
        last = bus_state(self.dut)
        while True:
            await First(self.dut.p0.value_change, self.dut.p1.value_change)
            t = get_sim_time("ps")
            await Timer(1, unit="ps")          # both lines settled
            s = bus_state(self.dut)
            if SDF and last in (J, K) and s in (SE0, "1"):
                # With SDF delays D+ and D- reach the pins through different cells, so in a
                # J/K transition one line moves before the other. An SE0 or SE1 that ends in
                # J or K within TFST (14 ns, docs/usb_fs.md) is that transition and is
                # recorded at its first edge; a longer one is a line state of its own.
                end = t + TFST_PS
                while s in (SE0, "1") and get_sim_time("ps") < end:
                    await First(self.dut.p0.value_change, self.dut.p1.value_change,
                                Timer(int(end - get_sim_time("ps")), unit="ps"))
                    await Timer(1, unit="ps")
                    s = bus_state(self.dut)
                if s in (J, K):
                    self.skew = max(self.skew, get_sim_time("ps") - 1 - t)
            if s != last:
                self.changes.append((t, s))
                last = s

    async def wait_attach(self, us=200):
        for _ in range(us):
            if self.attached():
                return
            await Timer(1, unit="us")
        raise AssertionError("device did not attach (P2 pull-up)")

    async def bus_reset(self, us=20):
        self.driving = True
        self.drive(SE0)
        await Timer(int(us * 1e6), unit="ps")
        self.drive(J)
        self.driving = False
        self.last_end = get_sim_time("ps")

    async def send_states(self, states, se0_ps=None, t_start=None):
        """One bus state per host bit time, from SYNC to the J after EOP. A J/K transition
        moves by +dcd (to K) or -dcd (to J) and by uniform jitter. Returns the SE0-to-J time."""
        now = get_sim_time("ps")
        t0 = max(now, t_start if t_start is not None else self.last_end + self.gap * self.bit)
        if t0 > now:
            await Timer(int(round(t0 - now)), unit="ps")
        t0 = get_sim_time("ps")
        self.driving = True
        prev, t_se0, t_eop = J, None, None
        for i, s in enumerate(states):
            if s == prev:
                continue
            t = t0 + i * self.bit
            if i and prev in (J, K) and s in (J, K):
                t += (self.dcd if s == K else -self.dcd) + self.rng.uniform(-self.jit, self.jit)
            if s == SE0:
                t_se0 = t
            if s == J and prev == SE0 and se0_ps is not None:
                t = t_se0 + se0_ps
            wait = int(round(t - get_sim_time("ps")))
            if wait > 0:
                await Timer(wait, unit="ps")
            self.drive(s)
            if s == J and prev == SE0:
                t_eop = get_sim_time("ps")
            prev = s
        await Timer(int(round(t0 + len(states) * self.bit - get_sim_time("ps"))), unit="ps")
        self.driving = False
        self.idle()
        self.last_end = t_eop
        return t_eop

    async def send(self, packet, **kw):
        return await self.send_states(encode(packet), **kw)

    async def recv(self, t_eop, label=None, timeout_bits=17):
        """The chip's answer: SOP within the host timeout (17 bit times after SE0-to-J,
        7.1.19.1), then the packet until the chip releases the bus. None on timeout."""
        dut = self.dut
        deadline = t_eop + timeout_bits * T_BIT
        while not int(dut.uio_oe.value) & 1:
            now = get_sim_time("ps")
            if now >= deadline:
                return None
            await First(dut.uio_oe.value_change, Timer(int(deadline - now) + 1, unit="ps"))
        t_oe = get_sim_time("ps")      # the chip's first output enable of D+ after the host's EOP
        while int(dut.uio_oe.value) & 1:
            await dut.uio_oe.value_change
        ch = [(t, s) for t, s in self.changes if t > t_eop]
        assert ch and ch[0][1] == K, f"no SOP after the chip enabled its driver: {ch[:3]}"
        t_sop = ch[0][0]
        assert t_sop <= deadline, "answer after the host timeout"
        turn = (t_sop - t_eop) / T_BIT
        pkt, tm = analyse(ch)
        self.last_end = ch[-1][0]
        for key in ("next", "pair", "grid"):
            self.tx[key] += tm[key]
        self.tx["eop"].append(tm["eop"])
        self.tx["se0"].append(tm["se0"])
        self.tx["packets"] += 1
        assert pkt[0] >> 4 == (~pkt[0] & 0xF), f"PID check {pkt[0]:#x}"
        pid = pkt[0] & 0xF
        if label is not None:
            kind = NAMES.get(pid, hex(pid))
            if pid in (P_DATA0, P_DATA1):
                kind = f"{label} DATA {len(pkt) - 3}"
            else:
                kind = f"{label} {kind}"
            self.turn.setdefault(kind, []).append(turn)
            self.turn_rows.append((kind, t_eop, t_oe, t_sop))
        return pid, pkt

    # ---- transactions (chapter 8)
    async def in_tr(self, addr, ep, label, ack=True, bad_ack=False):
        """IN token, the chip's answer; ACK a good DATA (8.4.6.1). Returns ('DATA', pid,
        payload), 'NAK', 'STALL' or 'TIMEOUT'."""
        t = await self.send(token(P_IN, addr, ep))
        r = await self.recv(t, label)
        if r is None:
            return "TIMEOUT"
        pid, pkt = r
        if pid in (P_DATA0, P_DATA1):
            payload = pkt[1:-2]
            assert pkt[-2:] == bytes(crc_bytes(payload)), "CRC16 of the chip's DATA"
            if ack:
                await self.send(handshake(P_ACK) if not bad_ack else [0xD3])
            return ("DATA", pid, bytes(payload))
        assert pid in (P_NAK, P_STALL) and len(pkt) == 1, f"answer to IN: {pkt.hex()}"
        return NAMES[pid]

    async def out_tr(self, addr, ep, pid, payload, label, setup=False, bad_crc=False):
        t = await self.send(token(P_SETUP if setup else P_OUT, addr, ep))
        dp = data_packet(pid, payload)
        if bad_crc:
            dp[-1] ^= 0x01
        t = await self.send(dp)
        r = await self.recv(t, label)
        if r is None:
            return "TIMEOUT"
        hp, pkt = r
        assert len(pkt) == 1 and hp in (P_ACK, P_NAK, P_STALL), f"handshake {pkt.hex()}"
        return NAMES[hp]

    async def sof(self, frame):
        await self.send(token(P_SOF, frame & 0x7F, frame >> 7))

    async def setup_stage(self, addr, req):
        for _ in range(3):        # three errors end the transfer (8.7.1)
            r = await self.out_tr(addr, 0, P_DATA0, req, "SETUP", setup=True)
            if r == "ACK":
                return
            assert r == "TIMEOUT", f"SETUP answered {r}"
        raise AssertionError("SETUP not taken")

    async def control_read(self, addr, req, maxpkt, label):
        await self.setup_stage(addr, req)
        wlen = req[6] | req[7] << 8
        data, tog, naks = b"", P_DATA1, 0
        while True:
            r = await self.in_tr(addr, 0, label)
            if r == "NAK":
                naks += 1
                assert naks < 50, "endless NAK"
                continue
            if r == "STALL":
                return "STALL"
            assert r != "TIMEOUT", f"{label}: no answer to IN"
            _, pid, payload = r
            if pid != tog:          # a retransmission: ACKed and discarded (8.6.4)
                continue
            tog ^= P_DATA0 ^ P_DATA1
            data += payload
            assert len(payload) <= maxpkt
            if len(payload) < maxpkt or len(data) >= wlen:
                break
        r = await self.out_tr(addr, 0, P_DATA1, b"", "status OUT")
        assert r == "ACK", f"{label}: status stage {r}"
        return data

    async def control_nodata(self, addr, req, label):
        await self.setup_stage(addr, req)
        for _ in range(50):
            r = await self.in_tr(addr, 0, label)
            if r == "NAK":
                continue
            if r == "STALL":
                return "STALL"
            assert r != "TIMEOUT", f"{label}: no answer to the status IN"
            _, pid, payload = r
            assert pid == P_DATA1 and payload == b"", f"{label}: status packet {r}"
            return "OK"
        raise AssertionError("endless NAK")


def stuff_error(packet):
    """Bus states of the packet with its first stuffed 0 left out: seven 1s in a row, a bit
    stuffing error (7.1.9.1). The packet must have a 1 after that point."""
    out, ones, cut = [], 0, None
    for b in SYNC_BITS + bits_lsb(packet):
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            if cut is None:
                cut = len(out)
            else:
                out.append(0)
            ones = 0
    # cut < len(out) first: without it a packet that ends on the sixth 1 raised IndexError
    # instead of this message (found 2026-11-24 by the differential bench, seed 26).
    assert cut is not None and cut < len(out) and out[cut] == 1, "no seventh 1 after the first six"
    assert out[cut - 7:cut + 1] == [1] * 8 or out[cut - 6:cut + 1] == [1] * 7
    state, states = J, []
    for b in out:
        if b == 0:
            state = K if state == J else J
        states.append(state)
    return states + [SE0, SE0, J]


def crc_bytes(payload):
    """CRC16 field of a DATA packet, as bytes on the wire (8.3.5.2, sent LSB first)."""
    bits = crc16(bits_lsb(payload))
    return [sum(bits[8 * i + j] << j for j in range(8)) for i in range(2)]


# Input delay budget of the turnaround (PE_SU_ABSORB_PLAN 31.4, 4b): pin to the unit's logic.
# Protocol Block (pe_pblock): su_pin_*, 2 synchronizer clocks + 1 realign clock = 3 clocks (60 ns,
# 0.72 bit; 21645a1d).
IN_DELAY_CLK = {"pb": 3}
CLK_NS = 20.0


def turn_judge(rows, lo=TIPD, hi=TRSPIPD1):
    """The turnaround rule (USB 2.0 7.1.18.1), one function for every device under test.
    rows: (kind, host SE0-to-J ps, chip first OE ps, chip SOP ps) per answer, at the pins.
    Rule: SOP - EOP (the host's SE0-to-J to the chip's first J-to-K) in [TIPD 2, TRSPIPD1 6.5]
    bit times; the chip's output enable rises after the host's EOP and not after its SOP.
    Returns (stats, faults): stats {kind: (n, min, max) of SOP - EOP and of OE - EOP in bit
    times}, faults a list of (kind, what, value)."""
    stats, faults = {}, []
    for kind, t_eop, t_oe, t_sop in rows:
        s = (t_sop - t_eop) / T_BIT
        o = (t_oe - t_eop) / T_BIT
        # in ps, half a ps of tolerance: sim times are whole ps, a bit time is not
        if t_sop - t_eop < lo * T_BIT - 0.5:
            faults.append((kind, "SOP before TIPD", round(s, 3)))
        if t_sop - t_eop > hi * T_BIT + 0.5:
            faults.append((kind, "SOP after TRSPIPD1", round(s, 3)))
        if t_oe <= t_eop:
            faults.append((kind, "OE not after the host EOP", round(o, 3)))
        if t_oe > t_sop:
            faults.append((kind, "OE after SOP", round(o - s, 3)))
        n, a, b, oa, ob = stats.get(kind, (0, s, s, o, o))
        stats[kind] = (n + 1, min(a, s), max(b, s), min(oa, o), max(ob, o))
    return stats, faults


def turn_check(h, prefix="USBFS", unit="pb"):
    """turn_judge on everything this host received with a label, logged, then asserted;
    plus its controls: answers planted in a copy of the record must be caught exactly at
    the bounds. Returns (lowest, highest) SOP - EOP in bit times."""
    rows = h.turn_rows
    assert rows, "no answer recorded"
    stats, faults = turn_judge(rows)
    for kind in sorted(stats):
        n, a, b, oa, ob = stats[kind]
        cocotb.log.info(f"{prefix} TURNJ {kind:24s} n={n:3d} EOP->SOP {a:.2f}..{b:.2f} "
                        f"EOP->OE {oa:.2f}..{ob:.2f} bit times")
    lo = min(v[1] for v in stats.values())
    hi = max(v[2] for v in stats.values())
    kind, t_eop, t_oe, t_sop = rows[0]
    caught = {}
    for label, sop_bits, oe_ps in (("SOP 6.51", 6.51, None), ("SOP 1.99", 1.99, None),
                                   ("OE at EOP", None, 0), ("SOP 6.50", 6.50, None),
                                   ("SOP 2.00", 2.00, None)):
        sop = t_eop + round(sop_bits * T_BIT) if sop_bits is not None else t_sop
        oe = t_eop + oe_ps if oe_ps is not None else min(t_oe, sop)
        caught[label] = bool(turn_judge([(kind, t_eop, oe, sop)])[1])
    in_ns = IN_DELAY_CLK[unit] * CLK_NS
    cocotb.log.info(f"{prefix} TURNJ {unit}: {len(rows)} answers, EOP->SOP {lo:.2f}..{hi:.2f} bit times "
                    f"(limit {TIPD:g}..{TRSPIPD1:g}, USB 2.0 7.1.18.1), margin {TRSPIPD1 - hi:.2f} bit "
                    f"= {(TRSPIPD1 - hi) * T_BIT / 1000:.1f} ns; input delay {IN_DELAY_CLK[unit]} clocks "
                    f"({in_ns:g} ns, {in_ns * 1000 / T_BIT:.2f} bit; pb: 2 synchronizer + 1 realign, "
                    f"21645a1d); faults {faults}; controls (True = caught) {caught}")
    assert caught == {"SOP 6.51": True, "SOP 1.99": True, "OE at EOP": True,
                      "SOP 6.50": False, "SOP 2.00": False}, caught
    assert faults == [], faults
    return lo, hi


def report_turn(h, prefix="USBFS"):
    worst = 0.0
    for kind in sorted(h.turn):
        v = h.turn[kind]
        worst = max(worst, max(v))
        cocotb.log.info(f"{prefix} TURN {kind:24s} n={len(v):3d} {min(v):.2f}..{max(v):.2f} bit times")
    return worst


def report_tx(h, prefix="USBFS"):
    tx = h.tx
    nx = max(abs(e) for e in tx["next"])
    pr = max(abs(e) for e in tx["pair"])
    gr = (min(tx["grid"]), max(tx["grid"]))
    cocotb.log.info(f"{prefix} TXJIT packets={tx['packets']} transitions={len(tx['next'])} "
                    f"next={nx:.3f} ns paired={pr:.3f} ns grid {gr[0]:.3f}..{gr[1]:.3f} ns "
                    f"(source TDJ1 {TDJ1}, TDJ2 {TDJ2}; receiver TJR1 {TJR1}, TJR2 {TJR2})")
    cocotb.log.info(f"{prefix} TXEOP SE0 {min(tx['se0']):.1f}..{max(tx['se0']):.1f} ns "
                    f"(TFEOPT 160..175), last transition to SE0 {min(tx['eop']):.2f}.."
                    f"{max(tx['eop']):.2f} ns (TFDEOP -2..5)")
    if SDF:
        cocotb.log.info(f"{prefix} TXSKEW longest SE0 or SE1 inside a J/K transition {h.skew} ps "
                        f"(TFST {TFST_PS / 1000:g} ns); jitter over the zero-delay bound "
                        f"next {nx - QUANT:.3f} ns, paired {pr - QUANT:.3f} ns; SE0 "
                        f"{min(tx['se0']) - 170:.3f}..{max(tx['se0']) - 170:.3f} ns from 170 ns")
    return nx, pr


# ---------------------------------------------------------------- chip side
async def rx_status(b):
    r = await b.xfer([RX_STATUS, 0, 0])
    hi, lo = r[1], r[2]
    return {"own": hi >> 7 & 1, "done": hi >> 6 & 1, "ok": hi >> 5 & 1, "len": (hi & 7) << 8 | lo}


async def read_rx(b, nbytes):
    nwords = (nbytes + 1) // 2
    r = await b.xfer([CAP_R, 0] + [0] * (2 * nwords))
    return bytes(r[2:2 + 2 * nwords])[:nbytes]


async def play(h, packet=None, states=None, **kw):
    """Play one packet (or bus states) on the line and wait four bit times after its EOP."""
    await h.send_states(states if states is not None else encode(packet), **kw)
    await Timer(int(4 * T_BIT), unit="ps")


async def bench(dut, **kw):
    b = Bench(dut)
    await b.start()
    h = Host(b, **kw)
    await ClockCycles(dut.clk, 5)
    return b, h


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_model(dut):
    """The model's own checks: CRC fields against crcdes.pdf (test_usb.py), descriptor layout,
    and the quantization bound of the design computed from the bit pattern."""
    from fractions import Fraction as F
    T = F(1000, 12)
    edges = [-((-k * T) // 10) * 10 for k in range(0, 300)]   # 10 ns grid, ceil
    err = [e - k * T for k, e in enumerate(edges)]
    pp = max(err) - min(err)
    assert pp == F(20, 3), pp
    lens = sorted({edges[k + 1] - edges[k] for k in range(len(edges) - 1)})
    assert lens == [80, 90], lens
    assert sum(edges[k + 1] - edges[k] for k in range(3)) == 250
    cocotb.log.info(f"USBFS MODEL bit lengths {lens} ns, edge error p-p {float(pp):.3f} ns, "
                    f"3 bits = 250 ns; descriptors {len(DEVICE)}/{len(CONFIG)}/{len(REPORT)} bytes")


async def enumerate_device(h, b, label="", sofs=True):
    """Linux-like enumeration (USB 2.0 9.1.2, 8.5.3): reset, GET_DESCRIPTOR(device, 64) at
    address 0, reset, SET_ADDRESS, descriptors, SET_CONFIGURATION, HID requests."""
    frame = [100]

    async def tick():
        if sofs:
            frame[0] += 1
            await h.sof(frame[0])

    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    d = await h.control_read(0, setup_bytes(0x80, 6, 0x0100, 0, 64), 64, "dev64")
    assert d == DEVICE[:8], d.hex()
    maxpkt = d[7]
    await h.bus_reset(20)
    await Timer(10, unit="us")
    assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
    await tick()
    r = await h.in_tr(0, 0, None)
    assert r == "TIMEOUT", f"address 0 still answers: {r}"
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0100, 0, 18), maxpkt, "dev18")
    assert d == DEVICE, d.hex()
    await tick()
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, 9), maxpkt, "cfg9")
    assert d == CONFIG[:9], d.hex()
    total = d[2] | d[3] << 8
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, total), maxpkt, "cfg")
    assert d == CONFIG, d.hex()
    await tick()
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, 255), maxpkt, "cfg255")
    assert d == CONFIG, d.hex()
    r = await h.control_read(7, setup_bytes(0x80, 6, 0x0300, 0, 255), maxpkt, "string")
    assert r == "STALL", r
    r = await h.in_tr(7, 1, "EP1 unconfigured")
    assert r == "NAK", f"EP1 before SET_CONFIGURATION: {r}"
    # a control write with a data stage (HID SET_REPORT) is not supported: STALL (9.2.7)
    await h.setup_stage(7, setup_bytes(0x21, 0x09, 0x0200, 0, 2))
    r = await h.out_tr(7, 0, P_DATA1, [0x12, 0x34], "SET_REPORT data")
    assert r == "STALL", f"SET_REPORT data stage: {r}"
    assert await h.control_nodata(7, setup_bytes(0x00, 9, 1, 0, 0), "SET_CONFIG") == "OK"
    d = await h.control_read(7, setup_bytes(0x80, 8, 0, 0, 1), maxpkt, "GET_CONFIG")
    assert d == bytes([1]), d.hex()
    d = await h.control_read(7, setup_bytes(0x80, 0, 0, 0, 2), maxpkt, "GET_STATUS")
    assert d == bytes(2), d.hex()
    await tick()
    r = await h.control_nodata(7, setup_bytes(0x21, 0x0A, 0, 0, 0), "SET_IDLE")
    assert r == "STALL", r
    d = await h.control_read(7, setup_bytes(0x81, 6, 0x2200, 0, len(REPORT) + 64), maxpkt, "report")
    assert d == REPORT, d.hex()
    cocotb.log.info(f"USBFS ENUM{label} configured: device, configuration and report descriptors match")
    return maxpkt


async def poll_reports(h, b, n, label=""):
    """Interrupt IN on EP1: reports {sequence, gpi} with DATA0, DATA1, ... (8.6, 5.7)."""
    tog, seq, got, prev = P_DATA0, None, [], None
    for i in range(n):
        gpi = (i * 7 + 3) & 0x1F
        b.ui = (b.ui & 0x07) | (gpi << 3)
        b.dut.ui_in.value = b.ui
        for _ in range(20):
            r = await h.in_tr(7, 1, "EP1 IN")
            if r != "NAK":
                break
        assert isinstance(r, tuple), f"EP1: {r}"
        _, pid, payload = r
        assert pid == tog and len(payload) == 2, (pid, payload.hex())
        if seq is not None:
            assert payload[0] == (seq + 1) & 0xFF, (seq, payload.hex())
            assert payload[1] == prev, (prev, payload.hex())   # gpi when it was staged
        seq, prev = payload[0], gpi
        got.append(payload)
        tog ^= P_DATA0 ^ P_DATA1
        await Timer(2, unit="us")       # the report is staged with the gpi of that time
    cocotb.log.info(f"USBFS EP1{label} {n} reports: {' '.join(p.hex() for p in got)}")
    return got


@cocotb.test(skip=not SDF, timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_fw_fine_sdf_pb(dut):
    """The device firmware as it is (usb_fs_pb.pe, whose first lines turn the fine edges on)
    at gate level with SDF delays (test/run_sdf_gl.sh with a corner): after two
    calibration rounds the firmware starts, the host model resets the bus and reads the
    device descriptor (GET_DESCRIPTOR(device, 64) at address 0: the chip sends its handshakes
    and three DATA packets), and the chip's transitions are measured at the pins: consecutive
    and paired interval errors (TDJ1 3.5 ns, TDJ2 4 ns), SE0 width (TFEOPT 160 to 175 ns), last
    transition to SE0 (TFDEOP -2 to 5 ns). Without the fine lines the clock grid gives about
    6.7 ns."""
    b, h = await bench(dut)
    await ClockCycles(dut.clk, 140)          # two calibration rounds
    nwords = await UsbPB().start(b)
    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    d = await h.control_read(0, setup_bytes(0x80, 6, 0x0100, 0, 64), 64, "dev64")
    assert d == DEVICE[:8], d.hex()
    nx, pr = report_tx(h, prefix=f"USBFS FW FINE SDF {SDF_CORNER}")
    se0, eop = h.tx["se0"], h.tx["eop"]
    cocotb.log.info(f"USBFS FW FINE SDF {SDF_CORNER}: {nwords} words, {h.tx['packets']} packets, "
                    f"{len(h.tx['next'])} transitions: next {nx:.3f} ns, paired {pr:.3f} ns; SE0 "
                    f"{min(se0):.3f}..{max(se0):.3f} ns; last transition to SE0 {min(eop):.3f}..{max(eop):.3f} ns")
    assert nx <= 1.0 and pr <= 1.0, (nx, pr)
    assert all(160.0 <= v <= 175.0 for v in se0) and all(-2.0 <= v <= 5.0 for v in eop), (se0, eop)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_rate_jitter_pb(dut):
    """Enumeration and reports with the host off by +-0.25 % (TFDRATE) and edge jitter at
    the receiver limits: duty-cycle distortion of +-9.25 ns (consecutive transitions
    18.5 ns apart from nominal, TJR1) and uniform +-4.5 ns per edge (paired 9 ns, TJR2)."""
    unit = UsbPB()
    points = [(+0.0025, 9.25, 0.0), (-0.0025, 9.25, 0.0), (+0.0025, 0.0, 4.5),
              (-0.0025, 0.0, 4.5), (-0.0025, 7.0, 2.25)]
    b = Bench(dut)
    await b.start()
    for i, (rate, dcd, jit) in enumerate(points):
        h = Host(b, rate=rate, dcd_ns=dcd, jit_ns=jit, seed=10 + i)
        await ClockCycles(dut.clk, 5)
        await unit.start(b)
        await h.wait_attach()
        await h.bus_reset(20)
        await Timer(10, unit="us")
        assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
        d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, 34), 8, "cfg")
        assert d == CONFIG, d.hex()
        assert await h.control_nodata(7, setup_bytes(0x00, 9, 1, 0, 0), "SET_CONFIG") == "OK"
        await poll_reports(h, b, 3, f" rate {rate * 100:+.2f}% dcd {dcd} jit {jit}")
        worst = report_turn(h, f"USBFS RJ{i}")
        assert worst <= TRSPIPD1, worst
        turn_check(h, f"USBFS RJ{i} {unit.name}", unit.name)
        cocotb.log.info(f"USBFS RJ{i} rate {rate * 100:+.2f} % dcd +-{dcd} ns uniform +-{jit} ns: PASS")
        h.driving = True                  # this host stops; the next one restarts the chip
        await b.xfer([0x01, 4])


async def errors_run(dut, unit):
    """Damaged packets get no answer and leave the device working: IN with a bad CRC5 or
    a bad PID check, SETUP DATA0 with a bad CRC16 or a stuffing error, ACK with a bad PID."""
    b, h = await bench(dut)
    await unit.start(b)
    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
    t = token(P_IN, 7, 0)
    t[2] ^= 0x20
    assert await h.recv(await h.send(t)) is None, "answer to a bad CRC5"
    t = token(P_IN, 7, 0)
    t[0] ^= 0x80
    assert await h.recv(await h.send(t)) is None, "answer to a bad PID check"
    req = setup_bytes(0x80, 6, 0x0100, 0, 18)
    r = await h.out_tr(7, 0, P_DATA0, req, "SETUP", setup=True, bad_crc=True)
    assert r == "TIMEOUT", f"bad CRC16 DATA answered {r}"
    await h.send(token(P_SETUP, 7, 0))
    states = stuff_error(data_packet(P_DATA0, [0xFF] * 8))
    assert await h.recv(await h.send_states(states)) is None, "stuffing error answered"
    cocotb.log.info("USBFS ERR bad CRC5, PID check, CRC16 and stuffing: no answer")
    # a lost ACK in a control read: the device sends the same packet again, the host
    # ACKs and discards it by its toggle, and the transfer completes (8.6.4)
    await h.setup_stage(7, req)
    r1 = await h.in_tr(7, 0, "dev18", bad_ack=True)
    r2 = await h.in_tr(7, 0, "dev18")
    assert r1 == r2 and r1[1] == P_DATA1, (r1, r2)
    data = r2[2]
    tog = P_DATA0
    while len(data) < 18:
        r = await h.in_tr(7, 0, "dev18")
        if r == "NAK":
            continue
        assert r[1] == tog, r
        tog ^= P_DATA0 ^ P_DATA1
        data += r[2]
    assert await h.out_tr(7, 0, P_DATA1, b"", "status OUT") == "ACK"
    assert data == DEVICE, data.hex()
    cocotb.log.info("USBFS ERR damaged ACK: same packet again, transfer completes")
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, 34), 8, "cfg")
    assert d == CONFIG
    # reads that end on a full packet: wLength 8 and 16 (no zero-length packet, 8.5.3.2)
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0100, 0, 8), 8, "dev8")
    assert d == DEVICE[:8], d.hex()
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0200, 0, 16), 8, "cfg16")
    assert d == CONFIG[:16], d.hex()
    # SET_ADDRESS whose status ACK is lost: the host goes on at the new address, and the
    # device takes it at the next SETUP to that address (9.4.6)
    await h.bus_reset(20)
    await Timer(10, unit="us")
    await h.setup_stage(0, setup_bytes(0x00, 5, 9, 0, 0))
    r = await h.in_tr(0, 0, "SET_ADDRESS", bad_ack=True)
    assert r[1] == P_DATA1 and r[2] == b"", r
    d = await h.control_read(9, setup_bytes(0x80, 6, 0x0100, 0, 18), 8, "dev18")
    assert d == DEVICE, d.hex()
    assert await h.in_tr(0, 0, None) == "TIMEOUT", "address 0 still answers"
    cocotb.log.info("USBFS ERR reads of 8 and 16 bytes; lost SET_ADDRESS status ACK: new address taken")
    worst = report_turn(h, f"USBFS ERR {unit.name}")
    assert worst <= TRSPIPD1, worst
    turn_check(h, f"USBFS ERR {unit.name}", unit.name)


# ---------------------------------------------------------------- 4b: one judgement, two units
# The device is the Protocol Block (pe_pblock line mode) with firmware/usb_fs_pb.pe; every answer
# is judged by one function (turn_judge through turn_check). The adapter UsbPB starts it; the
# tests of test_usb_pb_fw.py take other firmware texts through the same adapter.
PB_FW = os.environ.get("USBFS_PB_FW", os.path.join(HERE, "..", "firmware", "usb_fs_pb.pe"))


class UsbPB:
    """The Protocol Block: firmware/usb_fs_pb.pe (USBFS_PB_FW) with the host preset usb_fs of
    tools/line_presets.py (LINE_CFG 0, LINE_W after the soft reset, then run)."""
    name = "pb"

    async def start(self, b):
        from line_presets import commands
        with open(PB_FW, encoding="utf8") as f:
            words, _ = assemble(f.read())
        await b.xfer([0x01, 0])
        await b.load(words)
        await b.xfer([0x46, 0])              # SU_OWN: hart 0
        await b.xfer([0x02, 0])
        await b.xfer([0x01, 4])              # soft reset (it clears the line settings)
        for c in commands("usb_fs"):         # LINE_CFG and LINE_W (tools/line_presets.py)
            await b.xfer(c)
        await b.xfer([0x01, 1])
        return len(words)


async def turn_run(dut, unit):
    """Enumeration, six reports, a report sent again after a lost ACK, two tokens that are not
    ours; every answer judged by turn_check."""
    b, h = await bench(dut)
    nwords = await unit.start(b)
    cocotb.log.info(f"USBFS TURN {unit.name}: firmware {nwords} words")
    await enumerate_device(h, b)
    await poll_reports(h, b, 6)
    r1 = await h.in_tr(7, 1, "EP1 IN", ack=False)
    r2 = await h.in_tr(7, 1, "EP1 IN")
    assert r1[1] == r2[1] and r1[2][0] == r2[2][0], (r1, r2)
    assert await h.in_tr(3, 1, None) == "TIMEOUT"
    assert await h.in_tr(7, 2, None) == "TIMEOUT"
    return turn_check(h, f"USBFS TURN {unit.name}", unit.name)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_turn_pb(dut):
    """turn_run with the Protocol Block."""
    await turn_run(dut, UsbPB())


async def other_ep_run(dut, unit):
    """Tokens to our address with a good CRC5 for endpoints the firmware does not answer
    (8.4.6: a function does not answer a token it does not take): IN to endpoints 2, 3 and 15;
    OUT to endpoints 1 and 2 and SETUP to endpoints 1 and 15, each with its DATA0. No answer to
    the token or to the DATA (not a STALL), and afterwards endpoint 1 reports and an endpoint 0
    control read work as before."""
    b, h = await bench(dut)
    await unit.start(b)
    await enumerate_device(h, b)
    await poll_reports(h, b, 2)
    got = {}
    for ep in (2, 3, 15):
        got[f"IN {ep}"] = await h.in_tr(7, ep, None)
    for ep in (1, 2):
        got[f"OUT {ep}"] = await h.out_tr(7, ep, P_DATA0, [0x12, 0x34], None)
    for ep in (1, 15):
        got[f"SETUP {ep}"] = await h.out_tr(7, ep, P_DATA0, setup_bytes(0x80, 6, 0x0100, 0, 18),
                                           None, setup=True)
    cocotb.log.info(f"USBFS OTHER EP {unit.name}: {got}")
    assert all(v == "TIMEOUT" for v in got.values()), got
    for tog in (P_DATA0, P_DATA1):       # two reports before: the toggle goes on
        for _ in range(20):
            r = await h.in_tr(7, 1, "EP1 IN")
            if r != "NAK":
                break
        assert isinstance(r, tuple) and r[1] == tog and len(r[2]) == 2, r
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0100, 0, 18), 8, "dev18")
    assert d == DEVICE, d.hex()
    turn_check(h, f"USBFS OTHER EP {unit.name}", unit.name)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_other_ep_pb(dut):
    """other_ep_run with the Protocol Block."""
    await other_ep_run(dut, UsbPB())


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_errors_pb(dut):
    """errors_run with the Protocol Block."""
    await errors_run(dut, UsbPB())


async def se0_for(h, us):
    """The host drives SE0 for `us` microseconds from idle J, then J again."""
    h.driving = True
    h.drive(SE0)
    await Timer(int(round(us * 1e6)), unit="ps")
    h.drive(J)
    h.driving = False
    h.last_end = get_sim_time("ps")
    await Timer(10, unit="us")


async def line_limits_run(dut, unit):
    """Line limits of the receive with the device firmware: a DATA0 whose EOP is the shortest a
    receiver must take (82 ns of SE0, TFEOPR 7.1.13.2.1) is acknowledged and its control read
    completes. The two SE0 lengths after it are this project's short regression stimuli, not the
    USB 2.0 reset condition and not a compliance judgement (the reset itself, 10 ms, is
    test_usb_fs_bus_reset_tdrst_pb): SE0 of 2.4 us keeps address 7 and SE0 of 5 us returns the
    device to address 0. Both are properties of this firmware (its reset event comes 2.58 us into
    the SE0 and it reads both pins after it, docs/usb_fs.md); USB 2.0 7.1.7.5 lets a device treat
    SE0 longer than 2.5 us (TDETRST) as a reset ('may') and does not require either result."""
    b, h = await bench(dut)
    await unit.start(b)
    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
    req = setup_bytes(0x80, 6, 0x0100, 0, 18)
    await h.send(token(P_SETUP, 7, 0))
    r = await h.recv(await h.send(data_packet(P_DATA0, req), se0_ps=82000), "SETUP 82 ns EOP")
    assert r is not None and r[0] == P_ACK, f"SETUP with an 82 ns EOP: {r}"
    data, tog = b"", P_DATA1
    for _ in range(40):
        rr = await h.in_tr(7, 0, "dev18")
        if rr == "NAK":
            continue
        assert isinstance(rr, tuple) and rr[1] == tog, rr
        tog ^= P_DATA0 ^ P_DATA1
        data += rr[2]
        if len(data) >= 18:
            break
    assert await h.out_tr(7, 0, P_DATA1, b"", "status OUT") == "ACK"
    assert data == DEVICE, data.hex()
    cocotb.log.info(f"USBFS LIMITS {unit.name}: SETUP with an 82 ns EOP acknowledged, control read complete")
    await se0_for(h, 2.4)
    d = await h.control_read(7, req, 8, "dev18 after 2.4 us SE0")
    assert d == DEVICE, f"after 2.4 us of SE0: {d}"
    await se0_for(h, 5.0)
    assert await h.in_tr(7, 0, None) == "TIMEOUT", "address 7 still answers after 5 us of SE0"
    d = await h.control_read(0, req, 8, "dev18 at address 0 after 5 us SE0")
    assert d == DEVICE, f"address 0 after 5 us of SE0: {d}"
    cocotb.log.info(f"USBFS LIMITS {unit.name}: SE0 2.4 us keeps address 7; 5 us resets to address 0")
    turn_check(h, f"USBFS LIMITS {unit.name}", unit.name)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_line_limits_pb(dut):
    """line_limits_run with the Protocol Block (the 82 ns EOP and the bus reset bounds of the
    receive)."""
    await line_limits_run(dut, UsbPB())


async def bus_reset_tdrst_run(dut, unit, read_state=True):
    """The bus reset of USB 2.0 7.1.7.5: the host drives SE0 for TDRST, 10 ms (the minimum it
    'must' drive), after SET_ADDRESS(7) took effect. Detection and recovery are judged apart.
    Detection, before the SE0 ends ('the reset must have taken effect before the reset signaling
    ends'): no transaction is possible on a bus held at SE0, so the test reads the firmware's
    state over the host SPI with DATA_R (0x13, readable while the harts run): byte C0 (0x0D) of
    usb_fs_pb.pe holds byte 2 of a token to endpoint 0 at the device's address, the token's
    ENDP[3:1] and CRC5; it must be the address 7 value before the SE0 and the address 0 value
    0.1 ms into it and 0.1 ms before its end. The point read is in the bus reset path of
    usb_fs_pb.pe: the reset event (length 0, both pins SE0, :296-305) calls busrst, which sets the
    address register r6 to 0 (:567) and then stores the address 0 value of CZ into C0 (:568-570);
    newa writes C0 only for a SET_ADDRESS. A DATA_R is a host SPI access: it does not stop or
    redirect a hart, but its read can take a data memory edge from a hart when none is free
    (docs/host_read_steal.md), so it can move firmware timing. read_state=False runs the same
    sequence without the reads, the control that the reads leave the pin results and the
    turnaround rows unchanged. Recovery: after the SE0 ends the host waits TRSTRCY,
    10 ms (9.2.6.2: SetAddress must then be accepted), finds address 7 silent and address 0
    answering, and SET_ADDRESS(7) works again."""
    b, h = await bench(dut)
    await unit.start(b)
    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    req = setup_bytes(0x80, 6, 0x0100, 0, 18)
    c0 = {a: token(P_IN, a, 0)[2] for a in (0, 7)}
    assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
    d = await h.control_read(7, req, 8, "dev18 at address 7")
    assert d == DEVICE, f"address 7 before the reset: {d}"
    if read_state:
        before = (await b.xfer([0x13, 0x0D, 0]))[2]
        assert before == c0[7], f"C0 before the reset {before:#04x}, address 7 value {c0[7]:#04x}"
    h.driving = True
    h.drive(SE0)
    t_se0 = get_sim_time("ps")
    seen = []
    for t_us in (100, 9900):
        await Timer(t_se0 + t_us * 1000000 - get_sim_time("ps"), unit="ps")
        if read_state:
            v = (await b.xfer([0x13, 0x0D, 0]))[2]
            seen.append(v)
            assert v == c0[0], f"C0 {t_us} us into the SE0: {v:#04x}, address 0 value {c0[0]:#04x}"
    await Timer(t_se0 + 10000 * 1000000 - get_sim_time("ps"), unit="ps")
    h.drive(J)
    h.driving = False
    h.last_end = get_sim_time("ps")
    if read_state:
        cocotb.log.info(f"USBFS TDRST {unit.name} detection: C0 {before:#04x} (address 7) before, "
                        f"{seen[0]:#04x} and {seen[1]:#04x} (address 0) 0.1 ms and 9.9 ms into "
                        f"the SE0 of {(h.last_end - t_se0) / 1e9:.3f} ms")
    await Timer(10, unit="ms")
    assert await h.in_tr(7, 0, None) == "TIMEOUT", "address 7 still answers after a 10 ms reset"
    d = await h.control_read(0, req, 8, "dev18 at address 0 after the 10 ms reset")
    assert d == DEVICE, f"address 0 after a 10 ms reset: {d}"
    assert await h.control_nodata(0, setup_bytes(0x00, 5, 7, 0, 0), "SET_ADDRESS") == "OK"
    d = await h.control_read(7, req, 8, "dev18 at address 7 again")
    assert d == DEVICE, f"address 7 after the reset and SET_ADDRESS: {d}"
    cocotb.log.info(f"USBFS TDRST {unit.name} recovery: 10 ms after the SE0 address 7 is silent, "
                    "address 0 answers, SET_ADDRESS(7) works again")
    turn_check(h, f"USBFS TDRST {unit.name}", unit.name)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_fs_bus_reset_tdrst_pb(dut):
    """bus_reset_tdrst_run with the Protocol Block (USB 2.0 7.1.7.5, TDRST 10 ms)."""
    await bus_reset_tdrst_run(dut, UsbPB())
