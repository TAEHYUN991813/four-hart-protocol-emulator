# ECSS-E-ST-50-12C Rev.1 에서 만든 SpaceWire 노드 모델(DS 부호화, parity, 첫 Null, 링크 상태 기계, credit)로 Protocol Block 위의 spw_pb.pe 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""SpaceWire on the Protocol Block (firmware/spw_pb.pe, docs/spacewire.md) against a
SpaceWire node written from ECSS-E-ST-50-12C Rev.1 (15 May 2019), not from the RTL:

- 5.4.3  data character P 0 D0..D7, control character P 1 T0 T1 (FCT 00, EOP 01, EEP 10,
         ESC 11 in sending order), Null = ESC FCT, broadcast code = ESC + data character;
         odd parity over the previous character's data or type bits, P and the flag.
- 5.4.4  D is the bit, S changes when D does not; D = S = 0 after reset; a reset of the
         output never changes both at once.
- 5.4.5/6  the first Null after enabling starts with P = 0 (first edge on S); the
         receiver starts on 0 1 1 1 0 1 0 0 0.
- 5.4.7 to 5.4.9  parity, disconnect (727 ns to 1 us), ESC errors.
- 5.5.4 to 5.5.7  credit (8 per FCT, at most 56), priority (broadcast codes, FCTs,
         N-Chars, Nulls), the link state machine with its 6.4 us and 12.8 us timers.

The chip's D and S are uio P4 and P5, its inputs P6 (D) and P7 (S) (spw_pb.pe, NodePB). The
base class Node keeps the pins of the DS line unit removed in step 4 (uo_out[6], uo_out[7],
ui_in[6], ui_in[7]); NodePB overrides them. Times are counted in clocks of 20 ns."""
import collections
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402

LINE_CFG = 0x42
UO_D, UO_S, UI_D, UI_S = 6, 7, 6, 7
FCT, EEP, EOP, ESC = 0, 1, 2, 3            # type values {T1, T0}, T0 sent first (Figure 5-12)


def now_ps():
    return get_sim_time("ps")


# ------------------------------------------------------------------ encoding (5.4.3)

class Encoder:
    """Characters to bits with the parity rule. par = parity of the previous character's
    data or type bits; the first parity bit after enabling is 0 (5.4.5)."""

    def __init__(self):
        self.par = None

    def _p(self, flag):
        if self.par is None:
            return 0
        return 1 ^ self.par ^ flag

    def data(self, v, bad_parity=False):
        bits = [self._p(0) ^ bad_parity, 0] + [(v >> k) & 1 for k in range(8)]
        self.par = bin(v).count("1") & 1
        return bits

    def ctrl(self, t, bad_parity=False):
        t0, t1 = t & 1, t >> 1
        bits = [self._p(1) ^ bad_parity, 1, t0, t1]
        self.par = t0 ^ t1
        return bits

    def null(self):
        return self.ctrl(ESC) + self.ctrl(FCT)

    def bc(self, v):
        return self.ctrl(ESC) + self.data(v)


class Decoder:
    """Bits to characters (5.4.6 to 5.4.9). Before gotNull it looks for 011101000; then a
    character is passed on only after the next parity bit has checked it. Events go to
    `out`: ('data', v), ('ctrl', t), ('bc', v), ('null',), ('err', what)."""

    NULL_SEQ = [0, 1, 1, 1, 0, 1, 0, 0, 0]

    def __init__(self):
        self.reset()

    def reset(self):
        self.got_null = False
        self.hist = []
        self.out = []
        self.err = None
        self.phase = None       # 'p', 'flag', 'body'
        self.p = 0
        self.lpar = 0
        self.pend = None
        self.esc = False
        self.body = []
        self.flag = 0

    def bit(self, b):
        if self.err:
            return
        if not self.got_null:
            self.hist = (self.hist + [b])[-9:]
            if self.hist == self.NULL_SEQ:
                self.got_null = True
                self.out.append(("gotnull",))
                self.phase, self.p, self.lpar, self.pend, self.esc = "flag", 0, 0, None, False
            return
        if self.phase == "p":
            self.p, self.phase = b, "flag"
        elif self.phase == "flag":
            if (self.p ^ b ^ self.lpar) != 1:
                self.err = "parity"
                self.out.append(("err", "parity"))
                return
            if self.pend is not None:
                self._commit(self.pend)
            self.flag, self.body, self.phase = b, [], "body"
        else:
            self.body.append(b)
            if len(self.body) == (2 if self.flag else 8):
                v = sum(x << k for k, x in enumerate(self.body))
                self.pend = ("ctrl", v) if self.flag else ("data", v)
                self.lpar = sum(self.body) & 1
                self.phase = "p"

    def _commit(self, c):
        if self.esc:
            self.esc = False
            if c == ("ctrl", FCT):
                self.out.append(("null",))
            elif c[0] == "data":
                self.out.append(("bc", c[1]))
            else:
                self.err = "esc"
                self.out.append(("err", "esc"))
        elif c == ("ctrl", ESC):
            self.esc = True
        else:
            self.out.append(c)


def ds_levels(bits, d=0, s=0):
    """Data-Strobe (5.4.4): the (D, S) pair after each bit."""
    out = []
    for b in bits:
        if b == d:
            s ^= 1
        else:
            d = b
        out.append((d, s))
    return out


# ------------------------------------------------------------------ the far end

class Node:
    """A SpaceWire node at the chip's pins: line driver and receiver, the link state
    machine of Figure 5-19 and the credit counts. `bit_ps`: its transmit bit period."""

    def __init__(self, b, bit_ps=100000, auto_start=True, link_start=False, rx_room=56,
                 run_bit_ps=None):
        self.b, self.dut = b, b.dut
        self.bit_ps = bit_ps
        self.init_bit_ps = bit_ps
        self.run_bit_ps = run_bit_ps    # the rate in Run (5.4.10.4); 10 Mbit/s otherwise
        self.auto_start, self.link_start, self.disabled = auto_start, link_start, False
        self.rx_room = rx_room          # N-Chars its receive buffer can hold
        self.state = "ErrorReset"
        self.t_state = now_ps()
        self.tx_on = False
        self.rx_on = False
        self.enc = Encoder()
        self.dec = Decoder()
        self.d = self.s = 0
        self.tx_queue = []              # N-Chars to send: ('data', v) or ('ctrl', EOP/EEP)
        self.bc_queue = []
        self.fct_req = 0
        self.tx_credit = 0
        self.rx_credit = 0
        self.null_sent = self.fct_sent = False
        self.got_fct = False
        self.received = []              # N-Chars and broadcast codes received in Run
        self.rx_t = []                  # (ps) when each of them was received
        self.events = []                # (ps, state) of every state change
        self.chip_edges = []            # (ps, d, s) of the chip's lines
        self.last_rx_edge = None
        self.rx_seen = False
        self.cur = []                   # bits of the symbol being sent
        self.inject = []                # one-shot faults for the next symbols
        self.bad_parity = []            # N-Chars to send once with a wrong parity bit
        self.err_log = []
        self.sym_log = []
        self.hold_tx = False            # reset the transmitter (S, then D low)
        self.freeze = False             # the lines stop where they are (a cut cable)
        self.ignore_credit = False
        self.consume = True             # the buffer empties itself (FCTs given back)
        self.stretch_ps = 0             # once: the next bit lasts this much longer
        self.last_tx_edge = None
        self.cur_kind = None
        self._set(0, 0)
        self.tasks = [cocotb.start_soon(self._rx()), cocotb.start_soon(self._tx()),
                      cocotb.start_soon(self._fsm())]

    # ---- pins
    def _set(self, d, s):
        if (d, s) != (self.d, self.s):
            self.last_tx_edge = now_ps()
        self.d, self.s = d, s
        b = self.b
        b.ui = (b.ui & 0x3F) | (d << UI_D) | (s << UI_S)
        self.dut.ui_in.value = b.ui

    def chip_ds(self):
        uo = int(self.dut.uo_out.value)
        return (uo >> UO_D) & 1, (uo >> UO_S) & 1

    async def _rx(self):
        d0, s0 = self.chip_ds()
        while True:
            await Edge(self.dut.uo_out)
            d, s = self.chip_ds()
            if (d, s) == (d0, s0):
                continue
            t = now_ps()
            self.chip_edges.append((t, d, s))
            if self.rx_on:
                self.rx_seen = True
                self.last_rx_edge = t
                n = (d != d0) + (s != s0)
                for _ in range(n):
                    self.dec.bit(d)
            d0, s0 = d, s

    # ---- transmitter (5.5.6 priority, 5.4.4 reset)
    def _next_symbol(self):
        st = self.state
        bad = False
        if self.inject:
            f = self.inject.pop(0)
            if f == "parity":
                bad = True
            elif f == "esc_eop":
                self.sym_log.append("ESC EOP")
                return self.enc.ctrl(ESC) + self.enc.ctrl(EOP)
        if st == "Run" and self.bc_queue:
            v = self.bc_queue.pop(0)
            self.sym_log.append(("bc", v))
            return self.enc.bc(v)
        if st in ("Connecting", "Run") and self.fct_req:
            self.fct_req -= 1
            self.rx_credit += 8
            self.cur_kind = "fct"
            self.sym_log.append("FCT")
            return self.enc.ctrl(FCT, bad)
        if st == "Run" and self.tx_queue and (self.tx_credit > 0 or self.ignore_credit):
            c = self.tx_queue.pop(0)
            if c in self.bad_parity:
                bad = True
                self.bad_parity.remove(c)
            self.tx_credit -= 1
            self.sym_log.append(c)
            return self.enc.data(c[1], bad) if c[0] == "data" else self.enc.ctrl(c[1], bad)
        self.cur_kind = "null"
        bits = self.enc.null()
        if bad:
            bits[0] ^= 1
        return bits

    async def _tx(self):
        while True:
            if not self.tx_on or self.hold_tx:
                if self.s:
                    self._set(self.d, 0)
                    await Timer(self.bit_ps, unit="ps")
                    continue
                if self.d:
                    self._set(0, 0)
                self.enc = Encoder()
                self.cur = []
                await Timer(self.bit_ps, unit="ps")
                continue
            if self.freeze:
                await Timer(self.bit_ps, unit="ps")
                continue
            if not self.cur:
                self.cur_kind = None
                self.cur = self._next_symbol()
            bit = self.cur.pop(0)
            if bit == self.d:
                self._set(self.d, self.s ^ 1)
            else:
                self._set(bit, self.s)
            extra, self.stretch_ps = self.stretch_ps, 0
            await Timer(self.bit_ps + extra, unit="ps")
            if not self.cur and self.cur_kind == "null":
                self.null_sent = True       # a whole Null has been sent (5.5.7.5 b 6)
            if not self.cur and self.cur_kind == "fct":
                self.fct_sent = True

    # ---- link state machine (5.5.7)
    def _go(self, st):
        if st == "ErrorReset" and self.state == "Run" and self.received and self.received[-1][0] == "data":
            self.received.append(("ctrl", EEP))     # 5.5.8.4 a 2: end the packet with an EEP
            self.rx_t.append(now_ps())
        self.state = st
        self.t_state = now_ps()
        self.events.append((self.t_state, st))
        if st == "Run" and self.run_bit_ps:
            self.bit_ps = self.run_bit_ps
        if st == "ErrorReset":
            self.bit_ps = self.init_bit_ps      # 5.4.10.1: 10 Mbit/s after a reset
            self.tx_on = self.rx_on = False
            self.tx_credit = self.rx_credit = 0
            self.fct_req = 0
            self.got_fct = False
            self.null_sent = self.fct_sent = False
            self.dec.reset()
            self.rx_seen = False
        elif st in ("ErrorWait", "Ready"):
            self.rx_on = True
        elif st == "Started":
            self.tx_on = True
        elif st == "Connecting":
            self.fct_req = self.rx_room // 8

    def _elapsed(self):
        return now_ps() - self.t_state

    async def _fsm(self):
        self._go("ErrorReset")
        while True:
            await Timer(40, unit="ns")
            st = self.state
            ev, self.dec.out = self.dec.out, []
            disc = (self.rx_on and self.rx_seen and self.last_rx_edge is not None
                    and now_ps() - self.last_rx_edge > 850000)
            err = disc or self.dec.err
            if err and st not in ("ErrorReset",):
                self.err_log.append((now_ps(), st, "disconnect" if disc else self.dec.err))
                self._go("ErrorReset")
                continue
            chars = [e for e in ev if e[0] in ("data", "ctrl", "bc")]
            if st == "ErrorReset":
                if self._elapsed() >= 6400000 and not self.disabled:
                    self._go("ErrorWait")
            elif st in ("ErrorWait", "Ready", "Started"):
                if chars:
                    self.err_log.append((now_ps(), st, f"char {chars[0]}"))
                    self._go("ErrorReset")
                elif st == "ErrorWait" and self._elapsed() >= 12800000:
                    self._go("Ready")
                elif st == "Ready" and (self.link_start or (self.auto_start and self.dec.got_null)):
                    self._go("Started")
                elif st == "Started":
                    if self.dec.got_null and self.null_sent:
                        self._go("Connecting")
                    elif self._elapsed() >= 12800000:
                        self._go("ErrorReset")
            elif st == "Connecting":
                for e in chars:
                    if e == ("ctrl", FCT):
                        self.got_fct = True
                        self.tx_credit += 8
                    else:
                        self.err_log.append((now_ps(), st, f"char {e}"))
                        self._go("ErrorReset")
                        break
                else:
                    if self.got_fct and self.fct_sent:
                        self._go("Run")
                    elif self._elapsed() >= 12800000:
                        self._go("ErrorReset")
            elif st == "Run":
                for e in chars:
                    if e == ("ctrl", FCT):
                        self.tx_credit += 8
                        if self.tx_credit > 56:
                            self.err_log.append((now_ps(), st, "credit"))
                            self._go("ErrorReset")
                            break
                    elif e[0] == "bc":
                        self.received.append(e)
                        self.rx_t.append(now_ps())
                    else:
                        if self.rx_credit <= 0:
                            self.err_log.append((now_ps(), st, "rx credit"))
                            self._go("ErrorReset")
                            break
                        self.rx_credit -= 1
                        self.received.append(e)
                        self.rx_t.append(now_ps())
                if self.state == "Run" and self.consume:
                    # The buffer empties at once: give credit back in steps of 8.
                    while self.rx_credit + 8 * self.fct_req <= 48:
                        self.fct_req += 1

    def packets(self):
        """Received N-Chars split into (bytes, end) packets."""
        out, cur = [], []
        for e in self.received:
            if e[0] == "data":
                cur.append(e[1])
            elif e[0] == "ctrl":
                out.append((bytes(cur), "EOP" if e[1] == EOP else "EEP"))
                cur = []
        return out

    def send_packet(self, data, end=EOP):
        self.tx_queue += [("data", x) for x in data] + [("ctrl", end)]

    async def wait_state(self, st, timeout_us):
        t0 = get_sim_time("us")
        while self.state != st:
            assert get_sim_time("us") - t0 < timeout_us, f"node stuck in {self.state}, wanted {st}"
            await Timer(1, unit="us")

    def stop(self):
        for t in self.tasks:
            t.cancel()


# ------------------------------------------------------------------ chip helpers

async def chip_reg_prog(b, text, data=None, cfg=0, harts=1):
    words, labels = assemble(text)
    await b.xfer([LINE_CFG, cfg])
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    for a, v in sorted((data or {}).items()):
        await b.xfer([0x12, a, v])
    await b.xfer([0x01, harts])
    return words


async def data_r(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


def edge_check(edges):
    """5.4.4: every change of the chip's lines changes D or S, never both."""
    both = [t for (t, d, s), (_, d0, s0) in zip(edges[1:], edges) if d != d0 and s != s0]
    return both


def decode_edges(edges, start=None):
    """Bits from (ps, d, s) edges: one per change, its value D."""
    bits = []
    for (t, d, s), (_, d0, s0) in zip(edges[1:], edges):
        if start is not None and t < start:
            continue
        bits.append(d)
    return bits


# ------------------------------------------------------------------ tests

@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_spw_model(dut):
    """The model against the figures of the standard: Figure 5-15 (data 0x5C followed by a
    Null with the parity bits), Figure 5-17 (the first Null), Figure 5-16 (Data-Strobe of
    0 1 0 0 1 1 0 1 1 0), Figure 5-18 (Null detection), and a decoder round trip."""
    e = Encoder()
    e.par = 0                                     # Figure 5-15: P = 1 before 0x5C
    assert e.data(0x5C) + e.null() == [1, 0, 0, 0, 1, 1, 1, 0, 1, 0, 0, 1, 1, 1, 0, 1, 0, 0]
    assert Encoder().null() == [0, 1, 1, 1, 0, 1, 0, 0]
    e = Encoder()
    e.par = 0
    assert [e.ctrl(x)[1:] for x in (FCT, EOP, EEP, ESC)] == [[1, 0, 0], [1, 0, 1], [1, 1, 0], [1, 1, 1]]
    lv = ds_levels([0, 1, 0, 0, 1, 1, 0, 1, 1, 0])
    assert [d for d, _ in lv] == [0, 1, 0, 0, 1, 1, 0, 1, 1, 0]
    assert [s for _, s in lv] == [1, 1, 1, 0, 0, 1, 1, 1, 0, 0]
    assert all((a[0] != b[0]) != (a[1] != b[1]) for a, b in zip([(0, 0)] + lv, lv))
    rng = random.Random(5)
    e, d = Encoder(), Decoder()
    seq = [("data", rng.randrange(256)) if rng.random() < 0.6 else ("ctrl", rng.choice([FCT, EOP, EEP]))
           for _ in range(200)]
    bits = e.null() + e.null()
    for c in seq:
        bits += (e.data(c[1]) if c[0] == "data" else e.ctrl(c[1])) + e.null()
    bits += e.bc(0x2A) + e.null()
    for x in bits:
        d.bit(x)
    got = [x for x in d.out if x[0] in ("data", "ctrl", "bc")]
    assert got == seq + [("bc", 0x2A)], got[:5]
    assert d.err is None
    d2 = Decoder()
    e = Encoder()
    bits = e.null() + e.null() + e.data(0x11, bad_parity=False) + e.data(0x22) + e.null()
    bits[16 + 0] ^= 1                             # the parity bit of the first data character
    for x in bits:
        d2.bit(x)
    assert d2.err == "parity"


async def chip_reset(b):
    """A chip reset (rst_n low for 5 clocks) with the clock of the bench running."""
    b.dut.rst_n.value = 0
    await ClockCycles(b.dut.clk, 5)
    b.dut.rst_n.value = 1
    await ClockCycles(b.dut.clk, 5)


def listen_only(node):
    """The node as a line receiver only: no link state machine, receiver on."""
    node.tasks[2].cancel()
    node.state = "Model"
    node.rx_on = True


# ------------------------------------------------------------------ the node firmware

async def chip_state(b):
    r = await data_r(b, 0x02, 10)
    return {"state": r[0], "time": r[5], "ntime": r[6], "nerr": r[7], "lerr": r[8], "npkt": r[9]}


async def wait_both_run(b, node, timeout_us=200):
    t0 = get_sim_time("us")
    while True:
        st = await chip_state(b)
        if st["state"] == 5 and node.state == "Run":
            return get_sim_time("us") - t0
        assert get_sim_time("us") - t0 < timeout_us, (st, node.state, node.err_log[-3:])
        await Timer(2, unit="us")


async def echo_packets(b, node, pkts, timeout_us):
    n0 = len(node.packets())
    for p, end in pkts:
        node.send_packet(p, end)
    t0 = get_sim_time("us")
    while len(node.packets()) < n0 + len(pkts):
        assert get_sim_time("us") - t0 < timeout_us, (len(node.packets()) - n0, node.state, node.err_log[-3:])
        await Timer(5, unit="us")
    got = node.packets()[n0:]
    assert got == [(bytes(p), "EOP" if e == EOP else "EEP") for p, e in pkts], got[:3]


# ------------------------------------------------------------------ the generic path (4a)
# firmware/spw_pb.pe on the Protocol Block (docs/pblock.md: lane pair, symbol layer, quiet watch)
# instead of the DS line unit: D and S out on uio P4 and P5, in on P6 and P7. The node model
# and every expected value are the ones above; only the pins, the boot and RUNL (now the bit
# period in clocks: 5 = 10 Mbit/s, 2 = 25 Mbit/s) differ.
PB_TX, PB_RX = 4, 6


class NodePB(Node):
    """The node of the tests above on the Protocol Block's pins."""

    def _set(self, d, s):
        if (d, s) != (self.d, self.s):
            self.last_tx_edge = now_ps()
        self.d, self.s = d, s
        self.b.drive(PB_RX, d)
        self.b.drive(PB_RX + 1, s)

    def chip_ds(self):
        o, e = int(self.dut.uio_out.value), int(self.dut.uio_oe.value)
        v = o & e
        return (v >> PB_TX) & 1, (v >> (PB_TX + 1)) & 1

    def chip_oe(self):
        """uio_oe bits of P4 to P7 at the chip boundary (the pins, not the unit's registers)."""
        return (int(self.dut.uio_oe.value) >> 4) & 0xF

    async def _rx(self):
        d0, s0 = self.chip_ds()
        self.oe_log = [(now_ps(), self.chip_oe())]
        while True:
            await First(Edge(self.dut.uio_out), Edge(self.dut.uio_oe))
            oe = self.chip_oe()
            if oe != self.oe_log[-1][1]:
                self.oe_log.append((now_ps(), oe))
            d, s = self.chip_ds()
            if (d, s) == (d0, s0):
                continue
            t = now_ps()
            self.chip_edges.append((t, d, s))
            if self.rx_on:
                self.rx_seen = True
                self.last_rx_edge = t
                n = (d != d0) + (s != s0)
                for _ in range(n):
                    self.dec.bit(d)
            d0, s0 = d, s


def pb_pins_check(dut, node, what):
    """The chip boundary of the link: once the firmware has enabled P4 (D out) and P5 (S out)
    their output enables stay 1 to the end, P6 and P7 (D, S in) are never driven by the chip,
    and the lines were read as uio_out & uio_oe of the top level (NodePB.chip_ds)."""
    log = node.oe_log
    on = [k for k, (_, oe) in enumerate(log) if oe & 0x3 == 0x3]
    dut._log.info(f"SPW PB pins ({what}): P4..P7 output enables {[(round(t / 1e6, 2), f'{oe:04b}') for t, oe in log]} "
                  f"(us, P7..P4), {len(node.chip_edges)} edges seen on P4/P5")
    assert on, f"P4/P5 never enabled: {log}"
    assert all(oe & 0x3 == 0x3 for _, oe in log[on[0]:]), f"P4/P5 enable dropped: {log}"
    assert all(oe & 0xC == 0 for _, oe in log), f"P6/P7 driven by the chip: {log}"
    assert node.chip_edges, "no edge on P4/P5"


PB_FW_TEXT = [None]                     # test_spw_pb_rx_phase: a phase variant of spw_pb.pe


def spw_pb_text():
    # SPW_PB_FW: another firmware file in place of spw_pb.pe (controls: a planted bug must fail)
    path = os.environ.get("SPW_PB_FW") or os.path.join(HERE, "..", "firmware", "spw_pb.pe")
    with open(path, encoding="utf8") as f:
        return f.read()


def spw_pb_words():
    return assemble(PB_FW_TEXT[0] or spw_pb_text())


async def boot_node_pb(b, mode=1, runl=0):
    words, labels = spw_pb_words()
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x12, 0x00, mode, runl])
    await b.xfer([0x01, 3])


PB_CLASS_PROG = """
        ldi r0, 40              ; 40 clocks a bit: a fill unit (ESC FCT) is 320 clocks, so the
        pbwrite DIVI, r0            ; writes below all land inside one unit
        ldi r0, Y_CTRL
        pbwrite XIDX, r0
        ldi r0, 0xFF            ; the symbol layer on: Nulls
        pbwrite XDAT, r0
        ldi r0, 0x95            ; CLS
        pbwrite XIDX, r0
        ldi r0, CLSV
        pbwrite XDAT, r0
        tset 1200
        twait                   ; 48 us of Nulls
        ldi r0, Y_STAT          ; wait for the start of a fill unit: clear "fill sent", then
        pbwrite XIDX, r0            ; poll it, so the writes below (about 30 ticks) are all done
        ldi r0, 0x40            ; before the next unit boundary (160 ticks later)
        pbwrite XDAT, r0
        ldi r2, 0x40
pw:     ldi r0, Y_STAT
        pbwrite XIDX, r0
        pbread r0, XDAT
        and r0, r2
        jz pw
        ldi r1, 0x85            ; TQL
        pbwrite XIDX, r1
        ldi r0, 0xB8            ; N: data 0x5C (value d << 1)
        pbwrite XDAT, r0
        ldi r0, 0
        pbwrite XDAT, r0            ; TQH: queued
        pbwrite XIDX, r1
        ldi r0, 5               ; N: EOP (1 | type 2 << 1)
        pbwrite XDAT, r0
        ldi r0, 0
        pbwrite XDAT, r0
        ldi r1, 0x92            ; TUL
        pbwrite XIDX, r1
        ldi r0, 1               ; M: FCT
        pbwrite XDAT, r0
        ldi r0, 0x80
        pbwrite XDAT, r0            ; TUH cls 2
        pbwrite XIDX, r1
        ldi r0, 7               ; H: ESC, then data 0x2A: a time-code
        pbwrite XDAT, r0
        ldi r0, 0x60
        pbwrite XDAT, r0            ; TUH cls 1, more 1
        pbwrite XIDX, r1
        ldi r0, 0x54
        pbwrite XDAT, r0
        ldi r0, 0x40
        pbwrite XDAT, r0            ; TUH cls 1, more 0
        tset 1200
        twait
        halt
"""


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_tx_line(dut):
    """The line checks once made on the DS line unit (removed in step 4), on spw_pb.pe (the link from
    reset to Run, LinkStart against AutoStart, RUNL 2): D = S = 0 before the firmware starts
    (5.4.4 b); the first edge is on S and the first Null is 0 1 1 1 0 1 0 0 (5.4.5); every
    edge changes D or S, never both (5.4.4); until the link is in Run every bit is exactly 5
    clocks (10 Mbit/s, 5.4.10.1), in Run exactly 2 (RUNL 2), and the rate changes once, at a
    bit boundary (no bit of another length between). The parity of every character is the
    node's decoder's check (no error logged)."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b, auto_start=True)
    assert node.chip_ds() == (0, 0)
    await boot_node_pb(b, mode=1, runl=2)
    await wait_both_run(b, node)
    await Timer(20, unit="us")
    ed = list(node.chip_edges)
    node.stop()
    assert ed[0][1:] == (0, 1), f"first edge {ed[0]}"
    assert decode_edges([(0, 0, 0)] + ed)[:8] == [0, 1, 1, 1, 0, 1, 0, 0]
    assert edge_check(ed) == []
    gaps = [round((u - t) / CLK_PS) for (t, *_), (u, *_) in zip(ed, ed[1:])]
    k = gaps.index(2)
    dut._log.info(f"SPW PB tx line: {len(ed)} edges, {k} gaps of 5 clocks then {len(gaps) - k} "
                  f"of 2, other gaps {sorted(set(gaps) - {2, 5})}, node errors {node.err_log}")
    assert set(gaps[:k]) == {5} and set(gaps[k:]) == {2}, (sorted(set(gaps[:k])), sorted(set(gaps[k:])))
    assert not node.err_log, node.err_log


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_tx_classes(dut):
    """The sending order of 5.5.6 on the symbol layer with the settings of spw_pb.pe (TXPRI
    v2, docs/pblock.md: time-code in class H, FCT in class M, N-Chars in the queue, CLS 0): a data
    character and an EOP queued, then an FCT and a time-code written (lowest priority first),
    all at the start of one fill unit, go out as time-code, FCT, data, EOP. SPW_PB_CLS (control) sets another CLS: 0x06 ranks the
    queue first and must fail."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b)
    listen_only(node)
    fw = open(os.path.join(HERE, "..", "firmware", "spw_pb.pe"), encoding="utf8").read()
    head = fw[:fw.index("ereset:")]
    clsv = int(os.environ.get("SPW_PB_CLS", "0"), 0)
    words, labels = assemble(head + PB_CLASS_PROG.replace("CLSV", str(clsv)))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x01, 1])
    await Timer(200, unit="us")
    edges = [(0, 0, 0)] + node.chip_edges
    assert edge_check(edges) == [], "D and S changed together"
    dec = Decoder()
    for x in decode_edges(edges):
        dec.bit(x)
    syms = [x for x in dec.out if x[0] in ("data", "ctrl", "bc")]
    dut._log.info(f"SPW PB TX classes (CLS {clsv:#04x}): symbols {syms[:6]}, decoder error {dec.err}")
    assert dec.err is None, (dec.err, syms)
    assert syms[:4] == [("bc", 0x2A), ("ctrl", FCT), ("data", 0x5C), ("ctrl", EOP)], syms[:6]
    node.stop()


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_link(dut):
    """The link check of the removed DS line unit, with spw_pb.pe on the Protocol Block: LinkStart against AutoStart, the
    same nine packets echoed, time-codes both ways, credit kept, D or S per edge; Run at
    10 Mbit/s (RUNL 5), with the chip sending at 25 Mbit/s (RUNL 2) and, since 4f 31.5a, at
    50 Mbit/s (RUNL 1: spw_pb.pe sets SLNK seg1, one clock a bit)."""
    b = Bench(dut)
    await b.start()
    for runl, bit in ((5, 5), (2, 2), (1, 1)):
        await chip_reset(b)
        node = NodePB(b, auto_start=True)
        await boot_node_pb(b, mode=1, runl=runl)
        t_run = await wait_both_run(b, node)
        rng = random.Random(runl)
        pkts = [(bytes(rng.randrange(256) for _ in range(n)), EOP) for n in (0, 1, 7, 8, 9, 55, 100, 200)]
        pkts.append((bytes(range(20)), EEP))
        t0 = get_sim_time("us")
        await echo_packets(b, node, pkts, 4000)
        t_echo = get_sim_time("us") - t0
        node.bc_queue.append(0x15)
        await b.xfer([0x20, 0x2A])
        await Timer(20, unit="us")
        st = await chip_state(b)
        assert st["time"] == 0x15 and st["ntime"] == 1, st
        assert ("bc", 0x2A) in node.received
        assert st["npkt"] == 9 and st["nerr"] == 0, st
        assert not node.err_log, node.err_log
        assert edge_check(node.chip_edges) == []
        run_edges = [t for t, *_ in node.chip_edges[-200:]]
        gaps = {round((u - t) / CLK_PS) for t, u in zip(run_edges, run_edges[1:])}
        dut._log.info(f"SPW PB link RUNL {runl}: Run after {t_run:.1f} us, 9 packets (390 data "
                      f"characters) echoed in {t_echo:.0f} us, chip bit gaps in Run {sorted(gaps)[:4]} "
                      f"clocks, node events {[(round(t / 1e6, 2), s) for t, s in node.events]}")
        assert min(gaps) == bit, gaps
        pb_pins_check(dut, node, f"link RUNL {runl}")
        node.stop()


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_errors(dut):
    """The error check of the removed DS line unit, with spw_pb.pe: parity, ESC, cut and receive credit errors give the same
    NERR and LERR, the same silence and the link back in Run."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    await echo_packets(b, node, [(b"before", EOP)], 1000)
    results = {}
    for n, (fault, lerr) in enumerate((("parity", 0x20), ("esc_eop", 0x10), ("cut", 0x40),
                                      ("credit", 0x01))):
        e0 = len(node.chip_edges)
        if fault == "cut":
            node.freeze = True
            await Timer(3, unit="us")
            node.freeze = False
        elif fault == "credit":
            node.consume = False
            node.ignore_credit = True
            node.tx_queue += [("data", x & 0xFF) for x in range(120)]
        else:
            node.inject.append(fault)
        stop = None
        t0 = get_sim_time("us")
        while stop is None:
            await Timer(2, unit="us")
            ed = node.chip_edges[e0:]
            for (t, *_), (u, *_) in zip(ed, ed[1:]):
                if u - t > 1e6:
                    stop = (t, u)
                    break
            assert get_sim_time("us") - t0 < 300, f"{fault}: the chip did not stop"
        node.ignore_credit = False
        node.consume = True
        node.tx_queue = []
        silent = (stop[1] - stop[0]) / 1e6
        await wait_both_run(b, node, 300)
        st = await chip_state(b)
        results[fault] = (round(silent, 2), st["nerr"], st["lerr"])
        dut._log.info(f"SPW PB error {fault}: chip silent {silent:.2f} us, NERR {st['nerr']}, "
                      f"LERR {st['lerr']:#04x}, node log {node.err_log[-2:]}")
        assert st["nerr"] == n + 1 and st["lerr"] == lerr, (fault, st)
        assert 17.46 <= silent <= 21.55, (fault, silent)
        await echo_packets(b, node, [(bytes([n]) * 10, EOP)], 1000)
    assert edge_check(node.chip_edges) == []
    dut._log.info(f"SPW PB errors: {results}")
    pb_pins_check(dut, node, "errors and credit")
    node.stop()


# test_spw_pb_errors_credit_phase: k nops before hart 0's SLNK write at boot (where 8245ef1d
# of step 4f added four instructions); the default run keeps k = 6, the phase at which the
# firmware before the fix (test/fw_history/spw_pb_3de51373.pe) fails; SPW_PB_SWEEP=1 runs 0 to 39
CREDIT_PHASE_K = [6]


def slnk_phase_text(k):
    """spw_pb.pe with k nops before the first 'pbwrite SLNK' of hart 0's boot (a test-only variant;
    the shipped firmware is k = 0). The line may carry a label ('sl_0:   pbwrite SLNK, r0', reached
    by a jump and by falling through): the label stays before the nops, so both paths wait."""
    lines = spw_pb_text().split("\n")
    i, m = next((i, m) for i, l in enumerate(lines)
                if (m := re.match(r"\s*(\w+:)?\s*pbwrite SLNK", l)))
    head = [m.group(1)] if m.group(1) else []
    body = "        " + lines[i][m.end(1):].lstrip() if head else lines[i]
    return "\n".join(lines[:i] + head + ["        nop"] * k + [body] + lines[i + 1:])


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_errors_credit_phase(dut):
    """test_spw_pb_errors (parity, ESC, cut, then the credit step: the node ignores the credit
    and sends 120 data characters) with hart 0 moved by k nops at boot, before its SLNK write: a test-only variant
    of spw_pb.pe (the shipped firmware is k = 0). At the ErrorReset of that error hart 0 writes
    STATE 0, ERRQ 0 and FCTC 0 while hart 1 may be in its transmit credit check; if hart 1
    read STATE 5 before and FCTC 0 after, it writes ERRQ 2 after hart 0 cleared it (a late
    write). Before the clear in h1_rst (d2120eef) the next Run then ended at once with LERR 2
    (seen in step 4f, 8245ef1d: four instructions added at this place, NERR 5, LERR 0x02).
    A trace of the data memory accesses (hart, address, value) gives per k: the late write
    (hart 1 writes ERRQ 2 after hart 0's ERRQ 0 of that ErrorReset), hart 1's clear of ERRQ in
    h1_rst after it, and hart 0's first read of ERRQ in the next Run. Every k: the three steps
    before give three errors, the credit step exactly one more, LERR 0x01 (the N-Char without
    receive credit), Run again, a packet echoed and no
    further error 50 us later; a late write, if one happens, must be cleared before hart 0
    first reads ERRQ in the next Run. Then, in the same Run, an eighth FCT from the node
    (transmit credit above 56, 5.5.5 a 2) must still end Run with LERR 2: the clear does not
    hide a new credit error. Default: CREDIT_PHASE_K; SPW_PB_SWEEP=1: 0 to 39; SPW_PB_K: a
    list of k.
    The window of the defect depends on the firmware's phase. Measured on linux-mini
    (simulation): the firmware before the fix (3de51373, kept as
    test/fw_history/spw_pb_3de51373.pe) fails at k = 6 only, of 0 to 39 (a late write, not
    cleared, hart 0's first ERRQ read in the next Run is 2, the credit step ends with NERR 5,
    LERR 2, as in step 4f): run with SPW_PB_FW=fw_history/spw_pb_3de51373.pe SPW_PB_K=6 as
    the control (on the current RTL, RX FIFO of sixteen; that file is byte for byte the
    spw_pb.pe of 2859ef8b, md5 c96c8ca0; the d2120eef copy is md5 b8b856e5). The firmware of
    the fix (d2120eef, test/fw_history/spw_pb_d2120eef.pe, k = 0 to 39) and the shipped
    firmware (k = 0 to 69; more nops overflow hart 0's segment) gave no late write at any k,
    and the shipped firmware without the clear of h1_rst is not caught at k = 0 to 39: with the same stimulus they could not make one, so their PASS is the
    NERR/LERR and eighth-FCT judgement, not a proof that the defect is absent; the fix stands
    on the code path (hart 1 clears what it writes, in its own order)."""
    b = Bench(dut)
    await b.start()
    c = dut.user_project.u_core
    ev = []
    pend = []

    async def mon():
        # a load's byte comes back in the next cycle: reads are logged with the value then
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            t = get_sim_time("ns")
            for r in pend:
                ev.append((r[0], r[1], 0, r[2], int(c.dm_rdata.value)))
            pend.clear()
            if int(c.dm_req.value) and int(c.dm_gnt.value) and not int(c.dm_x.value):
                a = int(c.dm_addr.value)
                if a in (0x02, 0x13):
                    if int(c.dm_we.value):
                        ev.append((t, int(c.slot_o.value), 1, a, int(c.dm_wdata.value)))
                    else:
                        pend.append((t, int(c.slot_o.value), a))
    m = cocotb.start_soon(mon())
    ks = list(range(40)) if os.environ.get("SPW_PB_SWEEP") == "1" else CREDIT_PHASE_K
    if os.environ.get("SPW_PB_K"):              # an explicit list, e.g. "0,4,9" (sweeps in parts)
        ks = [int(x) for x in os.environ["SPW_PB_K"].split(",")]
    rows, bad = [], []
    try:
        for k in ks:
            PB_FW_TEXT[0] = slnk_phase_text(k)
            await chip_reset(b)
            node = NodePB(b, auto_start=True)
            await boot_node_pb(b, mode=1)
            await wait_both_run(b, node)
            await echo_packets(b, node, [(b"before", EOP)], 1000)
            # the three steps of test_spw_pb_errors before its credit step: their resets set the
            # phase at which the credit step comes (step 4f failed there, not on a fresh boot)
            for n, fault in enumerate(("parity", "esc_eop", "cut")):
                if fault == "cut":
                    node.freeze = True
                    await Timer(3, unit="us")
                    node.freeze = False
                else:
                    node.inject.append(fault)
                t0 = get_sim_time("us")
                while (await chip_state(b))["nerr"] == n and get_sim_time("us") - t0 < 300:
                    await Timer(2, unit="us")
                await wait_both_run(b, node, 300)
                await echo_packets(b, node, [(bytes([n]) * 10, EOP)], 1000)
            n_pre = (await chip_state(b))["nerr"]
            ev.clear()
            node.consume = False
            node.ignore_credit = True
            node.tx_queue += [("data", x & 0xFF) for x in range(120)]
            t0 = get_sim_time("us")
            while (await chip_state(b))["nerr"] == n_pre and get_sim_time("us") - t0 < 300:
                await Timer(2, unit="us")
            node.ignore_credit = False
            node.consume = True
            node.tx_queue = []
            await wait_both_run(b, node, 300)
            n0 = len(node.packets())
            node.send_packet(b"after", EOP)
            t1 = get_sim_time("us")
            while len(node.packets()) == n0 and get_sim_time("us") - t1 < 300:
                await Timer(5, unit="us")
            await Timer(50, unit="us")
            st = await chip_state(b)
            back = node.packets()[n0:]
            # the trace of this round, from the credit error to here
            clr0 = next((t for t, h, w, a, v in ev if h == 0 and w and a == 0x13 and v == 0), None)
            late = next((t for t, h, w, a, v in ev if h == 1 and w and a == 0x13 and v == 2
                         and clr0 is not None and t > clr0), None)
            run5 = next((t for t, h, w, a, v in ev if h == 0 and w and a == 0x02 and v == 5
                         and clr0 is not None and t > clr0), None)
            rd0 = next(((t, v) for t, h, w, a, v in ev if h == 0 and not w and a == 0x13
                        and run5 is not None and t > run5), None)
            clr1 = next((t for t, h, w, a, v in ev if h == 1 and w and a == 0x13 and v == 0
                         and late is not None and t > late), None)
            cleared = late is None or (clr1 is not None and rd0 is not None and clr1 < rd0[0])
            if late is None:
                dut._log.info(f"SPW PB errors, credit step by phase: k {k}: no late ERRQ write, so "
                              "'cleared' holds trivially (no evidence for the clear at this k)")
            # a new transmit credit error in the same Run is still reported
            node.fct_req += 1
            await Timer(10, unit="us")
            node.send_packet(b"x", EOP)
            t2 = get_sim_time("us")
            while (st2 := await chip_state(b))["nerr"] == st["nerr"] and get_sim_time("us") - t2 < 300:
                await Timer(2, unit="us")
            node.stop()
            rows.append((k, n_pre, st["nerr"], st["lerr"], len(back), late is not None, cleared,
                         None if rd0 is None else rd0[1], st2["nerr"], st2["lerr"]))
            if not (n_pre == 3 and st["nerr"] == 4 and st["lerr"] == 0x01 and back == [(b"after", "EOP")]
                    and cleared and st2["nerr"] == 5 and st2["lerr"] == 0x02):
                bad.append(rows[-1])
    finally:
        PB_FW_TEXT[0] = None
        m.cancel()
    dut._log.info("SPW PB errors, credit step by phase: (nops before SLNK, NERR before it, NERR, LERR, packets back, "
                  f"late ERRQ 2, cleared before the next Run's first ERRQ read, that read, NERR and "
                  f"LERR after an eighth FCT) {rows}")
    assert not bad, bad


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_rx_rate(dut):
    """The receive rate check of the removed DS line unit, with spw_pb.pe and the receive credit window 16 (B7): (1) 12.5 Mbit/s
    from the node is followed and a 55-character packet comes back; (2) at 25 Mbit/s from a
    node that keeps the credit rules the packet comes back too, no error: at most 16 N-Chars
    can come ahead of the FIFO's service (backlog about 16 x (1 - 10/17) + 1 = 7.6 entries);
    (3) at 25 Mbit/s from a node that ignores the credit, the first error is the credit
    error, before any overflow: ECSS-E-ST-50-12C Rev.1 5.5.5 a 1 (an N-Char received while
    the receive credit count is zero), counted by hart 0 (spw_pb.pe r_data and r_e1, 'jnc
    cr_err'; cr_err sets LERR 1), so LERR 1 and NERR 1, the RX FIFO below 16 at that error;
    (4) the transmit credit is unchanged by B7: an eighth FCT from the node, beyond 56
    (5.5.4 h, i, j; 5.5.5 a 2), is a credit error when the chip next has an N-Char to send
    (hart 1, h1_ce: LERR 2, NERR 1), as before. Post-hoc change (B7, 2026-11-30): (2) and (3)
    replace the overload judgement of the window 56 ('at 25 Mbit/s the receive FIFO
    overflows, LERR 0x08'), which a node that keeps the credit rules cannot reach any more."""
    b = Bench(dut)
    await b.start()
    su = dut.user_project.u_pblock
    data = bytes((7 * i + 3) & 0xFF for i in range(55))
    out = {}
    for name, bit_ps in (("12.5 Mbit/s", 80000), ("25 Mbit/s", 40000)):
        await chip_reset(b)
        node = NodePB(b, run_bit_ps=bit_ps)
        await boot_node_pb(b, mode=1)
        await wait_both_run(b, node)
        fifo = [0]

        async def watch():
            while True:
                await RisingEdge(dut.clk)
                fifo[0] = max(fifo[0], int(su.rqc.value))
        wt = cocotb.start_soon(watch())
        await echo_packets(b, node, [(data, EOP)], 1000)
        wt.cancel()
        st = await chip_state(b)
        assert st["nerr"] == 0, (name, st)
        out[name] = (st["nerr"], st["lerr"], f"FIFO max {fifo[0]}")
        dut._log.info(f"SPW PB rx rate {name}: FIFO max {fifo[0]}")
        if name == "25 Mbit/s":
            assert fifo[0] <= 8, fifo[0]   # docs/spacewire.md: the FIFO at most 8 for a node that keeps the credit rules
        node.stop()
    # (3) a node that ignores the receive credit of the chip
    await chip_reset(b)
    node = NodePB(b, run_bit_ps=40000)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    top = [0]

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            top[0] = max(top[0], int(su.rqc.value))
    task = cocotb.start_soon(mon())
    node.ignore_credit = True
    node.send_packet(data)
    t0 = get_sim_time("us")
    while (st := await chip_state(b))["nerr"] == 0 and get_sim_time("us") - t0 < 300:
        await Timer(2, unit="us")
    task.cancel()
    node.ignore_credit = False
    node.tx_queue = []
    out["25 Mbit/s, credit ignored"] = (st["nerr"], st["lerr"], f"FIFO max {top[0]}")
    assert st["nerr"] == 1 and st["lerr"] == 0x01 and top[0] < PB_RXD, (st, top[0])
    await wait_both_run(b, node, 300)
    node.stop()
    # (4) an eighth FCT from the node (its seven of the start are 56 credit): a credit error
    await chip_reset(b)
    node = NodePB(b)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    await Timer(20, unit="us")
    node.fct_req += 1
    await Timer(10, unit="us")
    node.send_packet(b"\x5a")
    t0 = get_sim_time("us")
    while (st := await chip_state(b))["nerr"] == 0 and get_sim_time("us") - t0 < 300:
        await Timer(2, unit="us")
    out["eighth FCT"] = (st["nerr"], st["lerr"])
    assert st["nerr"] == 1 and st["lerr"] == 0x02, st
    node.stop()
    dut._log.info(f"SPW PB RX rate: (NERR, LERR) {out}")


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=os.environ.get("SPW_PB_SWEEP") != "1")
@no_late_at_end
async def test_spw_pb_rx_rate_sweep(dut):
    """The credit-error overload of test_spw_pb_rx_rate (55 characters at 25 Mbit/s from a node
    that ignores the credit; before B7 a credit-keeping node and the FIFO overflow) started 0
    to 24 clocks later, one clock per step: the node's next bit is stretched by k clocks (at
    most 540 ns, below the disconnect time) just before the packet, so the whole overload moves
    by k clocks against the chip. Every step must end with one error, LERR 1, and after Run
    again a packet must come back with no further error. The aim is unchanged: the error resets
    the link while hart 1 holds N-Chars to send, the moment of a credit check of hart 1 that
    read FCTC just after the ErrorReset of hart 0 had cleared it (credit 0 - NSENT, above 56);
    that once left ERRQ 2 behind and failed the next Run (LERR 2, two errors), at some phases
    only (a window of about 4 clocks). Not in the default run (about 9 minutes):
    SPW_PB_SWEEP=1 make COCOTB_TEST_MODULES=test_spw COCOTB_TEST_FILTER=test_spw_pb_rx_rate_sweep.
    On the 2859ef8b firmware every step gave the expected error too: the defect is inferred
    from the code path there, not observed. Post-hoc change (B7, 2026-11-30): the stimulus
    moved to a node that ignores the credit, since the window 16 keeps a credit-keeping node
    from overflowing the FIFO."""
    b = Bench(dut)
    await b.start()
    data = bytes((7 * i + 3) & 0xFF for i in range(55))
    rows, bad = [], []
    for k in range(25):
        await chip_reset(b)
        node = NodePB(b, run_bit_ps=40000)
        await boot_node_pb(b, mode=1)
        await wait_both_run(b, node)
        node.stretch_ps = k * CLK_PS
        node.ignore_credit = True
        node.send_packet(data)
        t0 = get_sim_time("us")
        while (await chip_state(b))["nerr"] == 0 and get_sim_time("us") - t0 < 300:
            await Timer(2, unit="us")
        node.ignore_credit = False
        node.tx_queue = []
        await wait_both_run(b, node, 300)
        n0 = len(node.packets())
        node.send_packet(b"after")
        t1 = get_sim_time("us")
        while len(node.packets()) == n0 and get_sim_time("us") - t1 < 300:
            await Timer(5, unit="us")
        await Timer(20, unit="us")
        st = await chip_state(b)
        back = node.packets()[n0:]
        node.stop()
        rows.append((k, st["nerr"], st["lerr"], len(back)))
        if not (st["nerr"] == 1 and st["lerr"] == 0x01 and back == [(b"after", "EOP")]):
            bad.append((k, st, back))
    dut._log.info(f"SPW PB RX rate sweep: (clocks later, NERR, LERR, packets back) {rows}")
    assert not bad, bad


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_ring_flag_after_reset(dut):
    """The ring flags of the N-Chars dropped at an ErrorReset. The node (8 N-Chars of room)
    gives no credit back, so of 11 data characters and an EOP the chip echoes 8 and keeps 3
    and the EOP in the ring; a parity error from the node ends Run and hart 1 drops what it
    holds. Back in Run, eight data-only packets of 40 characters (328 N-Chars, more than one
    turn of the 256-place ring) must come back unchanged: an EOP flag left at a dropped place
    would turn the data character written there one turn later into an EOP."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True, rx_room=8)
    node.consume = False                 # no FCT back: the chip may send 8 N-Chars only
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    node.send_packet(bytes(range(1, 12)))          # 11 data + EOP: 8 echoed, 3 data + EOP held
    await Timer(300, unit="us")
    wp, rp = (await data_r(b, 0x03))[0], (await data_r(b, 0x04))[0]
    st0 = await chip_state(b)
    node.bad_parity = [("data", 0x5A)]
    node.tx_queue += [("data", 0x5A), ("data", 0x5B)]
    t0 = get_sim_time("us")
    while (await chip_state(b))["nerr"] == st0["nerr"]:
        assert get_sim_time("us") - t0 < 300, "no reset"
        await Timer(5, unit="us")
    st = await chip_state(b)
    node.tx_queue = []
    node.consume = True
    await wait_both_run(b, node)
    node.received = []                   # the 8 echoed before the reset are an unended packet
    wp1 = (await data_r(b, 0x03))[0]
    pkts = [(bytes((7 * i + k) & 0xFF or 1 for i in range(40)), EOP) for k in range(8)]
    for p, e in pkts:
        node.send_packet(p, e)
    t0 = get_sim_time("us")
    while sum(1 for x in node.received if x[0] == "data") < 320 and get_sim_time("us") - t0 < 3000:
        await Timer(20, unit="us")
    await Timer(200, unit="us")
    want = []
    for p, e in pkts:
        want += [("data", x) for x in p] + [("ctrl", e)]
    got = list(node.received)
    diff = next((i for i, (x, y) in enumerate(zip(want, got)) if x != y), None)
    dut._log.info(f"SPW PB ring flag after reset: before WP {wp} RP {rp} (EOP held at {(wp - 1) % 256}), "
                  f"error {st}, relinked at WP {wp1}; {len(got)} of {len(want)} N-Chars back, first "
                  f"difference {diff} (ring place {None if diff is None else (wp1 + diff) % 256}: "
                  f"{None if diff is None else (want[diff], got[diff])}), node errors {node.err_log[-3:]}")
    assert got == want, diff
    node.stop()


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_timecode_outside_run(dut):
    """5.5.9 a: a broadcast code handed over while the link is not in Run is discarded. The
    chip (AutoStart) and the node (no LinkStart) both wait in Ready; the host writes the
    time-codes 0x2A, 0x2B and 0x2C; then the node starts the link. In Run the host writes 0x15.
    The node must receive 0x15 only (before this change it received the ones written in Ready
    as well, sent in the next Run), and NTDROP (0x10) must count the dropped ones: 3, the number
    written outside Run, before and after the one sent in Run."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=2)
    await Timer(100, unit="us")
    st0 = await chip_state(b)
    outside = [0x2A, 0x2B, 0x2C]
    for v in outside:
        await b.xfer([0x20, v])
        await Timer(10, unit="us")
    await Timer(50, unit="us")
    n_ready = (await data_r(b, 0x10))[0]
    node.link_start = True
    await wait_both_run(b, node, 300)
    await Timer(30, unit="us")
    await b.xfer([0x20, 0x15])
    await Timer(30, unit="us")
    n_run = (await data_r(b, 0x10))[0]
    bc = [x for x in node.received if x[0] == "bc"]
    dut._log.info(f"SPW PB time-code outside Run: chip state {st0['state']} at the writes, {len(outside)} written "
                  f"outside Run, NTDROP {n_ready} in Ready and {n_run} after the one in Run, node received {bc}")
    assert st0["state"] == 2, st0
    assert bc == [("bc", 0x15)], bc
    assert n_ready == len(outside) and n_run == len(outside), (n_ready, n_run)
    node.stop()


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_timecode_dropped_at_reset(dut):
    """5.5.7.2 b 1: a time-code from the host that waits in BCP (0x16: taken from the host FIFO,
    not yet handed to hart 0) when the link leaves Run is dropped, and NTDROP (0x10) counts it
    as it counts the ones still in the host FIFO, in TXP (handed to hart 0, not taken) and in
    the symbol layer's H unit (complete or assembling, emptied by the symbol layer off). Run at RUNL 32 with an echo going. In each of
    eight rounds the host writes four time-codes at once: the first goes to the symbol layer,
    the second waits in TXP for it, the third waits in BCP for TXP (about one time-code on the
    line, 9 us) and the fourth in the FIFO. The error (a parity error from the node) is aimed
    from the chip itself, at the clock hart 1 writes BCP 1 for the third (a host read over SPI
    takes about 7 us, too slow to aim). The data memory writes of the harts give, for each
    round, whether a time-code was still in BCP at the ErrorReset (BCP cleared after STATE 0)
    and how many were taken from the FIFO before it, and whether TXP held one (its last write
    before STATE 0 is 3); the H unit is read in the RTL (pe_sym h_v, h_asm) at the last clock
    before tx_on falls. NTDROP must rise by the sum, at least one round must have one in BCP
    and one in TXP or H. A time-code already on the line (its ESC sent) when the line stops is
    not counted: the firmware cannot see it (TUS has no bit for it)."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    c = dut.user_project.u_core
    sym = dut.user_project.u_sym
    wr = []
    arm = [0]
    h_off = []                          # (time, H unit full or assembling) at each tx_on fall

    async def hmon():
        last, on = 0, 0
        while True:
            await RisingEdge(dut.clk)
            now_on = int(sym.ctrl.value) & 1
            if on and not now_on:
                h_off.append((get_sim_time("ps"), last))
            on = now_on
            last = int(sym.h_v.value) | int(sym.h_asm.value)

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            if (int(c.dm_req.value) and int(c.dm_gnt.value) and int(c.dm_we.value)
                    and not int(c.dm_x.value)):
                a, v = int(c.dm_addr.value), int(c.dm_wdata.value)
                if a in (0x02, 0x16, 0x0D):
                    wr.append((get_sim_time("ps"), a, v))
                    if arm[0] and a == 0x16 and v == 1:
                        arm[0] -= 1
                        if not arm[0]:
                            node.inject.append("parity")
    node = NodePB(b, auto_start=True)
    m = cocotb.start_soon(mon())
    hm = cocotb.start_soon(hmon())
    await boot_node_pb(b, mode=1, runl=32)
    await wait_both_run(b, node)
    rows, bad = [], []
    for k in range(8):
        node.send_packet(bytes(range(1, 101)))
        await Timer(110 + 3 * k, unit="us")
        st0 = await chip_state(b)
        n0 = (await data_r(b, 0x10))[0]
        i0 = len(wr)
        arm[0] = 3
        tcs = [0x20 + 4 * k + i for i in range(4)]
        await b.xfer([0x20] + tcs)
        t0 = get_sim_time("us")
        while (await chip_state(b))["nerr"] == st0["nerr"]:
            assert get_sim_time("us") - t0 < 200, "no reset"
            await Timer(2, unit="us")
        arm[0] = 0
        await wait_both_run(b, node, 300)
        await Timer(40, unit="us")
        n1 = (await data_r(b, 0x10))[0]
        w = wr[i0:]
        t_st0 = next(t for t, a, v in w if a == 0x02 and v == 0)
        takes = [t for t, a, v in w if a == 0x16 and v == 1 and t < t_st0]
        held = int(bool(takes) and next(t for t, a, v in w if a == 0x16 and v == 0 and t > takes[-1]) > t_st0)
        txw = [v for t, a, v in w if a == 0x0D and t < t_st0]
        in_txp = int(bool(txw) and txw[-1] == 3)
        hh = [v for t, v in h_off if t >= w[0][0] and t < t_st0] if w else []
        in_h = hh[-1] if hh else 0
        want = held + len(tcs) - len(takes) + in_txp + in_h
        got = [x[1] for x in node.received if x[0] == "bc" and x[1] in tcs]
        rows.append((k, len(takes), held, in_txp, in_h, len(got), n1 - n0))
        if n1 - n0 != want:
            bad.append((rows[-1], want))
    m.cancel()
    hm.cancel()
    dut._log.info(f"SPW PB time-code dropped at reset: (round, taken from the FIFO before the "
                  f"ErrorReset, in BCP, in TXP, in the H unit at it, received by the node, NTDROP increase) {rows}")
    assert not bad, bad
    assert any(r[2] for r in rows), rows
    assert any(r[3] or r[4] for r in rows), rows
    node.stop()


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_empty_packets(dut):
    """Empty packets in a row (EOP only, 400 ns each at 10 Mbit/s), the limit of the eight-entry
    ring of the DS line unit removed in step 4 (about 16): 16 in a row come back as 16 empty
    packets with no error (the RX FIFO's repeat compression holds the repeated EOPs); then a
    one-byte packet still comes back."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    await echo_packets(b, node, [(b"", EOP)] * 16, 2000)
    await echo_packets(b, node, [(b"\x01", EOP)], 1000)     # the link is still up
    st = await chip_state(b)
    dut._log.info(f"SPW PB empty packets: 16 in a row echoed, chip {st}, node log {node.err_log}")
    assert st["nerr"] == 0 and st["npkt"] == 17 and not node.err_log, (st, node.err_log)
    node.stop()


def reset_pauses(ed):
    """Indexes of the last edge before each stop of the chip's lines (more than 200 clocks)."""
    gaps = [round((u - t) / CLK_PS) for (t, *_), (u, *_) in zip(ed, ed[1:])]
    return [i for i, g in enumerate(gaps) if g > 200]


def reset_judge(ed, entries, stop_cmds, lag_ps, fastest_bit_ns=40):
    """Judge every stop of the chip's lines by ECSS-E-ST-50-12C Rev.1 5.4.4 c, d, e.

    Three events are tagged for each stop: the ErrorReset entry (hart 0's PC at the
    firmware's ereset label), the stop command (the TX flush of the Protocol Block acting,
    one clock after the CMD write), and the
    actual end of transmission (the last pin edge of a bit that was on its way when the
    stop command acted: at most lag_ps after it, the unit's fixed path to the pin). Every
    pin edge after that is a reset edge. The lines at the end of transmission decide the
    rule: D = S = 1: two reset edges, one fall of each line, no edge moving both, the two
    falls between fastest_bit_ns and 500 ns apart (e; 40 ns is the bit period at 25 Mbit/s,
    the highest rate of the Protocol Block transmitter, and holds only for that rate); one
    line high: one reset edge, the fall
    of that line, the delay between two falls N/A; D = S = 0: no reset edge. Every stop
    ends at D = S = 0. Returns (rows, faults); a row is (lines at the stop, ns from the
    stop to the first fall, ns between the two falls or 'N/A', first line, ns from the
    entry to the stop command, ns from the stop command to the end of transmission, the
    lines at the end of the stop)."""
    rows, faults = [], []
    pauses = reset_pauses(ed)
    for k, i in enumerate(pauses):
        lo = ed[pauses[k - 1]][0] if k else 0
        # the stop command may come after the last edge (the line already at D = S = 0 by a
        # data bit, seen at 16 clocks a bit): it is looked for up to the first edge of the
        # restart, and from the first edge of this stop's own run on. Post-hoc harness
        # adjustment (2026-11-28, after the first reset_slow result; the old window was
        # lo < t <= ed[i][0]). It also changed the judgement of the three reset tests of the
        # DS line unit (removed in step 4): all seven reset
        # tests passed again with it, and the six that already passed pick the same stop
        # command under the old and the new window at every stop (review run 2026-11-30
        # 01:04:52 to 01:09:13, outside the repo; repeated on the 2859ef8b spw_pb.pe 2026-11-30
        # 01:30: the same six unchanged, reset_slow needs the new window at 1 of its 18 stops).
        # Such a stop has no reset edge to judge;
        # reset_order_run logs how many there are.
        lo_c = ed[pauses[k - 1] + 1][0] if k else 0
        hi_c = ed[i + 1][0] if i + 1 < len(ed) else float("inf")
        cmds = [t for t in stop_cmds if lo_c <= t < hi_c]
        if not cmds:
            faults.append(f"stop {k}: no stop command before it")
            continue
        t_cmd = cmds[-1]
        t_e = ([t for t in entries if lo < t <= t_cmd] or [None])[-1]
        j0 = pauses[k - 1] + 1 if k else 0         # first edge after the previous stop
        win = ed[j0:i + 1]
        data = [e for e in win if e[0] <= t_cmd + lag_ps]
        rst = [e for e in win if e[0] > t_cmd + lag_ps]
        before = data[-1] if data else (ed[j0 - 1] if j0 else (0, 0, 0))
        at_stop, t_end = before[1:], before[0]
        prev = at_stop
        falls = []
        for t, d, s in rst:
            if d != prev[0] and s != prev[1]:
                faults.append(f"stop {k}: D and S change together at {t / 1000} ns")
            elif d != prev[0]:
                falls.append((t, "D", prev[0] == 1 and d == 0))
            else:
                falls.append((t, "S", prev[1] == 1 and s == 0))
            prev = (d, s)
        if prev != (0, 0):
            faults.append(f"stop {k}: ends at {prev}")
        if any(not f for *_, f in falls):
            faults.append(f"stop {k}: a reset edge raises a line")
        n_high = sum(at_stop)
        if len(rst) != n_high:
            faults.append(f"stop {k}: {len(rst)} reset edges from lines {at_stop}")
        first = falls[0][1] if falls else None
        t_first = round((rst[0][0] - t_end) / 1000, 1) if rst else None
        gap = "N/A"
        if at_stop == (1, 1) and len(falls) == 2:
            gap = round((falls[1][0] - falls[0][0]) / 1000, 3)
            if not fastest_bit_ns <= gap <= 500:
                faults.append(f"stop {k}: {gap} ns between the two falls, outside {fastest_bit_ns}..500 ns")
        rows.append((at_stop, t_first, gap, first,
                     None if t_e is None else round((t_cmd - t_e) / 1000, 1),
                     round((t_end - t_cmd) / 1000, 1), prev))
    return rows, faults


def reset_interp1(ed, entries):
    """Information only (interpretation (1), withdrawn as a verdict): for each stop whose
    lines were not D = S = 0 at the ErrorReset entry, the ns between the last falls of D
    and S up to the stop (searched back over the whole record)."""
    out = []
    pauses = reset_pauses(ed)
    for k, i in enumerate(pauses):
        lo = ed[pauses[k - 1]][0] if k else 0
        te = [t for t in entries if lo < t <= ed[i][0]]
        if not te:
            continue
        before = [e for e in ed[:i + 1] if e[0] <= te[-1]]
        if not before or before[-1][1:] == (0, 0):
            continue
        falls = {}
        for (_, d0, s0), (t, d, s) in zip(ed[:i], ed[1:i + 1]):
            if d0 == 1 and d == 0:
                falls["D"] = t
            if s0 == 1 and s == 0:
                falls["S"] = t
        if len(falls) == 2:
            out.append(abs(falls["D"] - falls["S"]) / 1000)
    return out


def reset_plant(ed, rows, kind, gap_ps=None):
    """A copy of the edges with a fault planted at the first stop that reset_judge found at
    D = S = 1 (rows: its rows for ed; controls of reset_judge): 'together' makes one edge
    drop both lines, 'gap' moves the second fall gap_ps after the first. None if there is
    no such stop."""
    for (st, *_), i in zip(rows, reset_pauses(ed)):
        if st == (1, 1):
            e = list(ed)
            if kind == "together":
                e[i - 1:i + 1] = [(ed[i - 1][0], 0, 0)]
            else:
                e[i] = (ed[i - 1][0] + gap_ps, 0, 0)
            return e
    return None


async def reset_order_run(dut, node_cls, boot, words_fn, runl, fastest_bit_ns=40, cut_ns=None,
                          traffic=None, need_11=False, aim=None):
    """Cut the node's line again and again in Run (the chip sees a disconnect and resets its
    link) and judge every stop of the chip's lines with reset_judge, the same rule for both
    transmitters. traffic: a packet the chip is echoing when the line is cut (0xFF bytes
    stop it with D = S = 1); need_11: at least one stop from D = S = 1 is required. Every
    restart begins on S with the first Null. The values of interpretation (1) (the last
    falls of D and S for every stop not D = S = 0 at the ErrorReset entry) are logged as
    information, not judged. aim: in place of the timed cut, `await aim(node, n_cut, stop_cmds)`
    returns when the line is to be cut (cut_ns then only gives the number of cuts). Returns the
    chip's edges, the stop commands and the rows of reset_judge."""
    b = Bench(dut)
    await b.start()
    ereset = words_fn()[1]["ereset"]
    pc0 = dut.user_project.u_core.pc0
    # the stop command: the Protocol Block's TX flush acting (one clock after the CMD write);
    # the pins follow its flip-flops 2 clocks later (pad register, then the delay line's register)
    stop_sig = dut.user_project.u_pblock.tflush
    lag_ps = 2 * CLK_PS
    entries, stop_cmds = [], []

    async def mon():
        prev, sprev = None, None
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            p = int(pc0.value)
            if p == ereset and prev != ereset:
                entries.append(get_sim_time("ps"))
            prev = p
            sv = int(stop_sig.value)
            if sprev is not None and sv != sprev and sv == 1:
                stop_cmds.append(get_sim_time("ps"))
            sprev = sv
    m = cocotb.start_soon(mon())
    node = node_cls(b, auto_start=True)
    assert node.chip_ds() == (0, 0)
    await boot(b, mode=1, runl=runl)
    await wait_both_run(b, node)

    rows, n_cut = [], 0
    n11 = 0
    while (n_cut < len(cut_ns)) if cut_ns else (n_cut < 24 and (n11 < 2 or n_cut < 6)):
        # a different point of a symbol each time (cut_ns: every listed offset, none skipped)
        if traffic:
            node.send_packet(traffic)
            await Timer(20, unit="us")
        if aim:
            await aim(node, n_cut, stop_cmds)
        else:
            await Timer(cut_ns[n_cut] + 1000 if cut_ns else 37 * n_cut + 11, unit="ns")
        node.freeze = True
        await Timer(3, unit="us")
        node.freeze = False
        await wait_both_run(b, node, 300)
        n_cut += 1
        rows, _ = reset_judge(node.chip_edges, entries, stop_cmds, lag_ps, fastest_bit_ns)
        n11 = sum(r[0] == (1, 1) for r in rows)
    m.cancel()
    ed = list(node.chip_edges)
    pauses = reset_pauses(ed)
    rows, faults = reset_judge(ed, entries, stop_cmds, lag_ps, fastest_bit_ns)
    name = node_cls.__name__
    for st in ((1, 1), (1, 0), (0, 1), (0, 0)):
        sel = [r for r in rows if r[0] == st]
        dut._log.info(f"SPW reset ({name}) lines {st} at the stop: {len(sel)} stops; (stop -> first "
                      f"fall ns, delay between the two falls ns, first line, entry -> stop command ns, "
                      f"stop command -> end of transmission ns, final D, S): count "
                      f"{sorted(collections.Counter(r[1:] for r in sel).items(), key=str)}")
    i1 = reset_interp1(ed, entries)
    # information: stops whose stop command came after their last edge (no reset edge to judge)
    n_late = sum(any(ed[i][0] < t < (ed[i + 1][0] if i + 1 < len(ed) else float("inf")) for t in stop_cmds)
                 for i in pauses)
    dut._log.info(f"SPW reset ({name}): {n_cut} cuts, {len(pauses)} stops, {len(entries)} ErrorReset "
                  f"entries, {len(stop_cmds)} stop commands, {n11} from D = S = 1, {n_late} with the stop "
                  f"command after the last edge (information), window "
                  f"{fastest_bit_ns}..500 ns ({fastest_bit_ns} ns: the bit period at 25 Mbit/s, the highest "
                  f"rate of the Protocol Block transmitter; the bound holds only for that rate), faults "
                  f"{faults}; interpretation (1), information only: "
                  f"last-falls interval ns {i1}")
    assert edge_check(ed) == [], "D and S changed together"
    for k, i in enumerate(pauses):
        assert ed[i][1:] == (0, 0), f"reset {k} ends at {ed[i]}"
        assert ed[i + 1][1:] == (0, 1), f"restart {k} begins on S: {ed[i + 1]}"
        assert decode_edges([(0, 0, 0)] + ed[i + 1:])[:8] == [0, 1, 1, 1, 0, 1, 0, 0]
    assert len(rows) == len(pauses), (len(rows), len(pauses))
    assert faults == [], faults
    pb_pins_check(dut, node, f"reset, {n_cut} cuts")
    if need_11:
        assert n11 >= 1, "no stop from D = S = 1"
        # controls: a fault planted in a copy of this record must be caught, the bounds pass
        caught = {}
        for label, kind, g in (("together", "together", None), ("20 ns", "gap", 20000),
                               ("39 ns", "gap", 39000), ("501 ns", "gap", 501000),
                               ("520 ns", "gap", 520000), ("40 ns", "gap", 40000),
                               ("500 ns", "gap", 500000)):
            e = reset_plant(ed, rows, kind, g)
            assert e is not None
            f = reset_judge(e, entries, stop_cmds, lag_ps, fastest_bit_ns)[1]
            caught[label] = bool(f) or bool(edge_check(e))
        dut._log.info(f"SPW reset ({name}) controls (planted in a copy of this record, True = caught): {caught}")
        assert caught == {"together": True, "20 ns": True, "39 ns": True, "501 ns": True,
                          "520 ns": True, "40 ns": False, "500 ns": False}, caught
    node.stop()
    return ed, stop_cmds, rows


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_tx_line50(dut):
    """4f 31.5a: spw_pb.pe in Run at RUNL 1 (50 Mbit/s, SLNK seg1, table mode, lane pair): from
    the Run state on, while the chip sends (Nulls, FCTs, the echoed packets, a time-code), every
    edge of D or S comes one clock after the one before (gaps {1}, 2,000 edges or more), one line
    per edge (edge_check), the node decodes it without error, and the echo and the time-code
    arrive."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1, runl=1)
    await wait_both_run(b, node)
    t_run = get_sim_time("ps")
    rng = random.Random(50)
    pkts = [(bytes(rng.randrange(256) for _ in range(n)), EOP) for n in (1, 8, 40)]
    await echo_packets(b, node, pkts, 4000)
    node.bc_queue.append(0x07)
    await b.xfer([0x20, 0x31])
    await Timer(20, unit="us")
    st = await chip_state(b)
    edges = [t for t, *_ in node.chip_edges if t > t_run]
    gaps = [round((u - t) / CLK_PS) for t, u in zip(edges, edges[1:])]
    dut._log.info(f"SPW PB tx line50: {len(edges)} chip edges in Run, gap set {sorted(set(gaps))}, "
                  f"state {st}, node errors {node.err_log[:3]}")
    allt = [t for t, *_ in node.chip_edges]
    allg = [(round((u - t) / CLK_PS), round(t / 1e6, 3)) for t, u in zip(allt, allt[1:])]
    dut._log.info(f"SPW PB tx line50: largest chip edge gaps (clocks, at us) {sorted(allg, reverse=True)[:6]}, "
                  f"node events {[(round(t / 1e6, 2), x) for t, x in node.events]}, t_run {t_run / 1e6:.2f} us")
    assert st["state"] == 5 and st["npkt"] == len(pkts) and st["nerr"] == 0, st
    assert not node.err_log, node.err_log
    assert edge_check(node.chip_edges) == []
    assert ("bc", 0x31) in node.received
    assert len(edges) >= 2000 and set(gaps) == {1}, (len(edges), sorted(set(gaps)))
    # the rate change from Started (DIVI 5) to Run (DIVI 1) inside one frame (31.5a): no bit
    # longer than a Started bit anywhere and the node stays in Run once there (added after the
    # first runs of 11-30: a 207-clock bit at the change made the node see a disconnect)
    t_started = next(t for t, x in node.events if x == "Started")
    first_run = next(i for i, (t, x) in enumerate(node.events) if x == "Run")
    big = [g for g, t in allg if t * 1e6 > t_started and g > 5]
    assert not big and all(x == "Run" for _, x in node.events[first_run:]), (big, node.events)
    node.stop()


def noseg1_text():
    """spw_pb.pe with SLNK seg1 never set (RUNL 1 then gives DIVI 1 without direct shift): a
    test-only variant, the shipped firmware sets seg1 for RUNL 1."""
    t = spw_pb_text()
    assert t.count("        ldi r0, 0x2F") == 1
    return t.replace("        ldi r0, 0x2F", "        ldi r0, 0x0F")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_runl1_noseg1(dut):
    """Why RUNL 1 needs seg1 (the firmware of test_spw_pb_tx_line50 without it): at DIVI 1 the
    table mode bit is not one segment (pe_pblock unit2 is 0, so W01 = W11 = 0 means 256 units), a bit
    is 1 + 256 clocks. The node sees no edge for more than 850 ns and disconnects (5.4.8), the
    chip ends Run and its ErrorReset clears the unit before the long bit ends, so no 257-clock
    gap appears; the ErrorReset frame starts at DIVI 1 too, its first bit enters the 256-unit
    segment, and the DIVI 5 write of the ErrorReset makes the rest of it 5 clocks a unit (a
    1,257-clock gap). Expected: no 1-clock gap after Run, gaps other than 5 all of 150 clocks or
    more, one of them 1,257, the node leaves Run again and again, the chip counts errors."""
    b = Bench(dut)
    await b.start()
    PB_FW_TEXT[0] = noseg1_text()
    try:
        await chip_reset(b)
        node = NodePB(b, auto_start=True)
        await boot_node_pb(b, mode=1, runl=1)
        await Timer(1500, unit="us")
        st = await chip_state(b)
    finally:
        PB_FW_TEXT[0] = None
    allt = [t for t, *_ in node.chip_edges]
    gaps = [round((u - t) / CLK_PS) for t, u in zip(allt, allt[1:])]
    long_ = sorted({g for g in gaps if g != 5})
    runs = sum(1 for _, x in node.events if x == "Run")
    resets = sum(1 for _, x in node.events if x == "ErrorReset")
    dut._log.info(f"SPW PB RUNL 1 without seg1: gaps other than 5 {long_} (count {sum(1 for g in gaps if g != 5)}), "
                  f"node Run {runs} times, ErrorReset {resets} times, chip {st}")
    node.stop()
    assert runs >= 2 and resets >= runs and st["nerr"] >= 2, (runs, resets, st)
    assert long_ and 1 not in gaps and min(long_) >= 150, long_
    assert 1257 in long_, long_              # the ErrorReset frame's first bit: 256-unit segment, the rest at DIVI 5


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_runl_bits(dut):
    """RUNL values not in test_spw_pb_link (5, 2, 1 there): 0 (read as 5), 3, 25 (2 Mbit/s, the
    slowest Run rate of ECSS-E-ST-50-12C 5.3.4: 2 to 400 Mbit/s) and 26 (1.92 Mbit/s, outside it:
    the chip's output is still exact, director 11-30; the node model takes it, its disconnect time
    being 850 ns, so a bit of 520 ns is still a live line for it). In Run every chip bit lasts exactly the
    expected clocks (gap set {n}) and the node stays in Run without error."""
    b = Bench(dut)
    await b.start()
    res = []
    for runl, bit in ((0, 5), (3, 3), (25, 25), (26, 26)):
        await chip_reset(b)
        node = NodePB(b, auto_start=True)
        await boot_node_pb(b, mode=1, runl=runl)
        await wait_both_run(b, node)
        t0 = get_sim_time("ps")
        await Timer(60, unit="us")
        st = await chip_state(b)
        edges = [t for t, *_ in node.chip_edges if t > t0]
        gaps = {round((u - t) / CLK_PS) for t, u in zip(edges, edges[1:])}
        res.append((runl, len(edges), sorted(gaps), st["nerr"], node.err_log[:2]))
        assert gaps == {bit} and st["state"] == 5 and st["nerr"] == 0 and not node.err_log, res
        node.stop()
    dut._log.info(f"SPW PB runl bits (RUNL, edges in 60 us of Run, gap set, NERR, node errors): {res}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_runl255(dut):
    """RUNL 255 (0.196 Mbit/s, an intended test output range below the 2 Mbps of ECSS-E-ST-50-12C
    Rev.1 5.4.10.2 a; Hermes msg_1418844636f0). Output: with a peer whose disconnect timer is
    held off (the node model's last edge refreshed by the bench), every chip edge in Run is 255
    clocks after the one before (gaps from the D/S edges only) and the node decodes the
    characters without error. Link: with the standard node (disconnect after 850 ns, the 727 ns
    to 1 us of 5.4.8) the peer leaves Run: recorded, not a failure (the link is the user's
    matter at this rate)."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    hold = True

    async def no_disconnect():
        while hold:
            await Timer(200, unit="ns")
            if node.last_rx_edge is not None:
                node.last_rx_edge = get_sim_time("ps")
    k = cocotb.start_soon(no_disconnect())
    await boot_node_pb(b, mode=1, runl=255)
    await wait_both_run(b, node)
    t0 = get_sim_time("ps")
    await Timer(400, unit="us")
    st = await chip_state(b)
    edges = [t for t, *_ in node.chip_edges if t > t0]
    gaps = sorted({round((u - t) / CLK_PS) for t, u in zip(edges, edges[1:])})
    out = (len(edges), gaps, st["state"], st["nerr"], node.err_log[:2])
    hold = False
    k.cancel()
    node.stop()
    # link with the standard node
    await chip_reset(b)
    node2 = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1, runl=255)
    try:
        await wait_both_run(b, node2)
    except AssertionError:
        pass                                  # recorded below, not judged
    await Timer(100, unit="us")
    link = (node2.err_log[:2], [x for _, x in node2.events][-3:])
    node2.stop()
    dut._log.info(f"SPW PB runl255: output (edges in 400 us of Run, gap set, chip state, NERR, node errors) {out}; "
                  f"standard node (errors, last states) {link}")
    assert out[0] >= 50 and out[1] == [255] and out[2] == 5 and out[3] == 0 and not out[4], out


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_runl_reconnect(dut):
    """RUNL 1 is a setting of the stopped harts, read again at every entry to Run (Hermes
    msg_c33a32e35045 1a): after a cut (the node freezes its lines for 3 us: disconnect, ErrorReset,
    Started at 10 Mbit/s, Run) the chip is at one clock a bit again, the frame from Started on
    switching with no long bit, and the node stays in Run."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1, runl=1)
    await wait_both_run(b, node)
    res = []
    for round_ in range(2):
        t0 = get_sim_time("ps")
        await Timer(40, unit="us")
        edges = [t for t, *_ in node.chip_edges if t > t0]
        res.append(sorted({round((u - t) / CLK_PS) for t, u in zip(edges, edges[1:])}))
        if round_ == 0:
            n0 = len(node.chip_edges)
            node.freeze = True
            await Timer(3, unit="us")
            node.freeze = False
            await wait_both_run(b, node, 300)
            ed = [t for t, *_ in node.chip_edges[n0:]]
            # from the restart (after the chip's silence) to now: no bit longer than a Started bit
            gaps2 = [round((u - t) / CLK_PS) for t, u in zip(ed, ed[1:])]
            restart = max(range(len(gaps2)), key=lambda i: gaps2[i]) if gaps2 else 0
            long_after = [g for g in gaps2[restart + 1:] if g > 5]
    st = await chip_state(b)
    dut._log.info(f"SPW PB runl reconnect: gap sets in Run before / after the cut {res}, bits longer than 5 "
                  f"clocks after the restart {long_after[:4]}, state {st}")
    assert res == [[1], [1]] and not long_after and st["state"] == 5 and st["nerr"] == 1, (res, long_after, st)
    node.stop()


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_order50(dut):
    """reset_order_run with spw_pb.pe at 50 Mbit/s (RUNL 1, 4f 31.5a), fastest bit 20 ns (5.4.4 e:
    S and D apart by at least the fastest bit period; recorded before the run, 31.5a)."""
    await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 1, fastest_bit_ns=20)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_order(dut):
    """reset_order_run with spw_pb.pe on the Protocol Block (Run at 25 Mbit/s, RUNL 2).
    The pre-fix firmware (spw_pb.pe of 4cbaff2d) also passes this judgement (the reviewer's
    live control); fix A only shortens "stop -> first fall" (660 to 460 ns), which is
    reported as a measured value with no limit (5.4.4 d says only "shall be reset"; a limit
    would need a pre-registration)."""
    await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 2)


WORST_CUTS = [20 * k for k in range(20)]     # 0 to 380 ns in 20 ns steps: every bit phase of a Null


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_worst(dut):
    """reset_order_run with spw_pb.pe, the cut moved through WORST_CUTS (every phase judged).
    The pre-fix firmware (spw_pb.pe of 4cbaff2d) also passes this judgement (the reviewer's
    live control); fix A only shortens "stop -> first fall" (660 to 460 ns), which is
    reported as a measured value with no limit (5.4.4 d says only "shall be reset"; a limit
    would need a pre-registration)."""
    await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 2, cut_ns=WORST_CUTS)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_ff(dut):
    """reset_order_run with spw_pb.pe while the chip echoes 0xFF bytes (stops with D = S = 1
    required), with the controls.
    The pre-fix firmware (spw_pb.pe of 4cbaff2d) also passes this judgement (the reviewer's
    live control); fix A only shortens "stop -> first fall" (660 to 460 ns), which is
    reported as a measured value with no limit (5.4.4 d says only "shall be reset"; a limit
    would need a pre-registration)."""
    await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 2, cut_ns=WORST_CUTS,
                          traffic=b"\xff" * 64, need_11=True)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_slow(dut):
    """The sixteen resets once checked on the DS line unit (removed in step 4), on the Protocol Block: Run at
    16 clocks a bit (RUNL 16, 3.125 Mbit/s), so a reset edge between two bit boundaries is told
    from a bit; sixteen cuts at different points of a symbol, every stop given to reset_judge
    (D = S = 1: two falls 40 to 500 ns apart; one line high: that line falls; every stop ends at
    D = S = 0; the restart begins on S with the first Null). With spw_pb.pe of this commit:
    16 cuts, 18 stops, 18 judged, none N/A (N/A: the lines are already at 0 when the
    stop command comes, no reset edge to judge; the summary line counts these stops). The
    window in which reset_judge looks for the stop command is a post-hoc harness adjustment
    (2026-11-28, after the first reset_slow result), see the comment in reset_judge."""
    await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 16,
                          cut_ns=[37 * k + 11 for k in range(16)])


def run_chars(ed):
    """The characters of one run of DS edges (from the first Null on): (start ps, flag, bits);
    flag None while only the parity bit of the last one is on the line."""
    bits, out, p = [e[1] for e in ed], [], 0
    while p < len(bits):
        flag = bits[p + 1] if p + 1 < len(bits) else None
        n = 4 if flag == 1 else 10
        out.append((ed[p][0], flag, bits[p:p + n]))
        p += n
    return out


def run_start(ed, upto=None):
    """Index of the first edge of the run that holds edge upto (default: the last edge)."""
    i = len(ed) - 1 if upto is None else upto
    while i > 0 and ed[i][0] - ed[i - 1][0] <= 200 * CLK_PS:
        i -= 1
    return i


def reset_stop_positions(ed, stop_cmds, lag_ps):
    """For every stop of the chip's lines (information): the lines at the end of transmission,
    the reset falls in order, the clocks from the start of the bit in progress to the stop
    command (unit side, lag_ps taken off the pin times), and the character in progress with
    the bit of it (0 = parity, 1 = flag). The stop command is found as reset_judge finds it."""
    out = []
    pauses = reset_pauses(ed)
    for k, i in enumerate(pauses):
        j0 = pauses[k - 1] + 1 if k else 0
        lo_c = ed[j0][0] if k else 0
        hi_c = ed[i + 1][0] if i + 1 < len(ed) else float("inf")
        cmds = [t for t in stop_cmds if lo_c <= t < hi_c]
        if not cmds:
            continue
        t_cmd = cmds[-1]
        m = max(j for j in range(j0, i + 1) if ed[j][0] <= t_cmd + lag_ps) if ed[j0][0] <= t_cmd + lag_ps else j0 - 1
        at = ed[m][1:] if m >= j0 else (0, 0)
        prev, falls = at, []
        for t, d, s_ in ed[m + 1:i + 1]:
            falls.append("D" if d != prev[0] else "S")
            prev = (d, s_)
        chars = run_chars(ed[j0:m + 1]) if m >= j0 else []
        if chars:
            t0, flag, cb = chars[-1]
            kind = {0: "data", 1: "control", None: "parity bit"}[flag]
            pos = (kind, len(cb) - 1)
        else:
            pos = (None, None)
        ph = round((t_cmd + lag_ps - ed[m][0]) / CLK_PS) if m >= j0 else None
        out.append({"stop": k, "t_cmd": t_cmd, "lines": at, "falls": falls, "phase": ph, "char": pos[0], "bit": pos[1],
                    "after_last": t_cmd > ed[i][0]})
    return out


# test_spw_pb_reset_slow_gaps, pre-registered 2026-11-30 (work notes, outside the repo):
# (byte echoed, bit n of the data character, clock p of that bit) for each cut
SLOW_GAPS = ([(0xFF, n, 8) for n in range(2, 10)] + [(0xFF, 4, 1), (0xFF, 4, 14)]
             + [(0x5C, n, 8) for n in (0, 1, 2, 4, 6, 8)])


def slow_gaps_aim(plan, log, bit_ps, lag_ps):
    """The cut of test_spw_pb_reset_slow_gaps, placed from the chip's own edges, not by
    absolute time: the node sends 64 copies of the cut's byte; once three data characters of
    the echo are on the line, the start s of the last one seen (its parity edge) gives the
    aim t = s + (20 + n) bits + p clocks - lag (two characters on, bit n, clock p; one more
    character at a time while t - C is already past). C, the delay from the cut to the stop
    command, is the median of the earlier cuts of this run (1.3 us before the first)."""
    freezes = []

    async def aim(node, k, stop_cmds):
        byte, n, p = plan[k]
        lat = [min(t for t in stop_cmds if t > f) - f for f in freezes if any(t > f for t in stop_cmds)]
        c = sorted(lat)[len(lat) // 2] if lat else 1300000
        t_send = get_sim_time("ps")
        node.send_packet(bytes([byte]) * 64)
        while True:
            await Timer(1, unit="us")
            now = get_sim_time("ps")
            assert now - t_send < 300e6, "no echo on the line"
            ed = node.chip_edges
            if not ed:
                continue
            j0 = run_start(ed)
            data = [t for t, flag, _ in run_chars(ed[j0:]) if flag == 0 and t > t_send]
            # post-hoc change (2026-11-30, after the first run on the firmware with the receive
            # budget): aim only while the chip sends data characters back to back (the last
            # three seen start exactly 10 bits apart); a faster echo put stops into Nulls/FCTs
            if len(data) >= 3 and data[-1] - data[-2] == 10 * bit_ps and data[-2] - data[-3] == 10 * bit_ps:
                break
        t_cmd = data[-1] + (20 + n) * bit_ps + p * CLK_PS - lag_ps
        while t_cmd - c < now + CLK_PS:
            t_cmd += 10 * bit_ps
        log.append((byte, n, p, c, t_cmd))
        await Timer(max(1, round((t_cmd - c - now) / 1000)), unit="ns")
        freezes.append(get_sim_time("ps"))
    return aim


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_reset_slow_gaps(dut):
    """The two gaps of test_spw_pb_reset_slow (no stop inside a data character; no stop from
    D = S = 1 with D falling first), at RUNL 16 with the same reset_judge and its rules
    unchanged. Each cut is placed from the chip's own edges (slow_gaps_aim): 16 cuts while the
    chip echoes 0xFF or 0x5C bytes, aimed at bits 0 to 9 of a data character (SLOW_GAPS,
    pre-registered). Judged as in reset_slow; besides, at least 4 different bits of a data
    character must hold a judged stop (a stop with a reset edge). D first from D = S = 1 is
    logged, not required: spw_pb.pe of this commit resets D = S = 1 with bit 1 then bit 0, so
    S falls first by construction (its ErrorReset, 'D = S = 1 (5.4.4 d, e)')."""
    log = []
    bit_ps, lag_ps = 16 * CLK_PS, 2 * CLK_PS
    ed, stop_cmds, rows = await reset_order_run(dut, NodePB, boot_node_pb, spw_pb_words, 16,
                                                cut_ns=SLOW_GAPS,
                                                aim=slow_gaps_aim(SLOW_GAPS, log, bit_ps, lag_ps))
    pos = reset_stop_positions(ed, stop_cmds, lag_ps)
    for a in log:
        dut._log.info(f"SPW PB reset slow gaps aim: byte 0x{a[0]:02X}, bit {a[1]}, clock {a[2]}, "
                      f"C {a[3] / 1000:.0f} ns, stop command aimed at {a[4] / 1e6:.4f} us")
    for r in pos:
        dut._log.info(f"SPW PB reset slow gaps stop {r['stop']}: command at {r['t_cmd'] / 1e6:.4f} us, "
                      f"lines {r['lines']}, falls {r['falls']}, "
                      f"clock {r['phase']} of the bit, {r['char']} bit {r['bit']}, "
                      f"command after the last edge {r['after_last']}")
    judged = [r for r in pos if r["falls"]]
    data_bits = sorted({r["bit"] for r in judged if r["char"] == "data"})
    d_first = [r["stop"] for r in judged if r["lines"] == (1, 1) and r["falls"][0] == "D"]
    dut._log.info(f"SPW PB reset slow gaps: {len(pos)} stops, {len(judged)} judged, data-character bits "
                  f"with a judged stop {data_bits}, D = S = 1 stops {sum(r['lines'] == (1, 1) for r in judged)}, "
                  f"of them D first {d_first}")
    assert len(data_bits) >= 4, data_bits


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_parity_covered(dut):
    """5.4.2 c at the chip: a character is passed on only when the parity bit of the next one
    has checked it. In Run the node sends three data characters, the third with a wrong
    parity bit: the chip leaves Run with LERR 0x20 and has stored exactly one character in its
    ring (WP + 1: the first; the second is covered by the bad bit), and the second never comes
    back. The receive judgement once made on the DS line unit (removed in step 4), on spw_pb.pe."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    await echo_packets(b, node, [(b"before", EOP)], 1000)
    await Timer(20, unit="us")
    wp0 = (await data_r(b, 0x03))[0]
    st0 = await chip_state(b)
    node.bad_parity = [("data", 0x0F)]
    node.tx_queue += [("data", 0x5C), ("data", 0xA3), ("data", 0x0F)]
    t0 = get_sim_time("us")
    while (await chip_state(b))["nerr"] == st0["nerr"]:
        assert get_sim_time("us") - t0 < 200, "the chip did not leave Run"
        await Timer(2, unit="us")
    st = await chip_state(b)
    wp1 = (await data_r(b, 0x03))[0]
    got = [x for x in node.received if x[0] == "data"]
    dut._log.info(f"SPW PB parity covered: WP {wp0} -> {wp1}, chip {st}, data echoed since "
                  f"{got[-3:]}")
    assert st["lerr"] == 0x20, st
    assert (wp1 - wp0) % 256 == 1, (wp0, wp1)
    assert ("data", 0xA3) not in node.received and ("data", 0x0F) not in node.received
    node.stop()


CONC_PADS = """
        tset 6
loop:   high 0
        low 1
        twait
        rel 0
        high 2
        twait
        low 3
        rel 1
        twait
        rel 2
        high 3
        twait
        rel 3
        twait
        jmp loop
"""


async def pb_with_core1(dut, b, core1_text, keep_going=False, late_start=False):
    """Chip reset, spw_pb.pe on core 0 (harts 0 and 1) and core1_text on core 1 hart 2, all
    started by one CTRL write (0x0B); the link to Run, three packets echoed, 20 us more.
    late_start: core 0 alone first (CTRL 0x03), hart 2 started (CTRL 0x0B) only once the link
    is in Run and P4/P5 are enabled. Returns (P4/P5 edges timed from the first CTRL write, the
    node, the pad record of P0 to P3); pads["high4"], pads["low4_first"]: the first clocks at
    which core 1 drives P4 high or low (c1_high[4], c1_low[4]). keep_going: an assertion of
    the run (a link that does not come up, an echo that does not come back) is kept in
    pads["fail"] and the edges recorded up to it are returned."""
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    words, labels = spw_pb_words()
    w1 = assemble(core1_text)[0]
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x14, 0] + [x for w in w1 for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x04, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x12, 0x00, 1, 2])
    pads = {"bad": [], "moves": [0] * 4, "edges": {p: [] for p in range(4)}, "fail": None}

    async def watch():
        po = pe = None
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            o, e = int(dut.uio_out.value), int(dut.uio_oe.value)
            if po is not None:
                for p in range(4):
                    a, c = ((pe >> p) & 1, (po >> p) & 1), ((e >> p) & 1, (o >> p) & 1)
                    if a == c:
                        continue
                    pads["moves"][p] += 1
                    if a[0] != c[0] and a[1] != c[1] and (a, c) != ((0, 1), (1, 0)):
                        pads["bad"].append((get_sim_time("ns"), p, a, c))
            po, pe = o, e
            if (int(dut.user_project.c1_high.value) >> 4) & 1 and "high4" not in pads:
                pads["high4"] = get_sim_time("ps")
            l4 = (int(dut.user_project.c1_low.value) >> 4) & 1
            if l4 and "low4_first" not in pads:
                pads["low4_first"] = get_sim_time("ps")
            iv = pads.setdefault("low4_iv", [])
            if l4 and (not iv or iv[-1][1] is not None):
                iv.append([get_sim_time("ps"), None])
            elif not l4 and iv and iv[-1][1] is None:
                iv[-1][1] = get_sim_time("ps")

    async def rec(p):
        while True:
            await Edge(b.line(p))
            pads["edges"][p].append(get_sim_time("ps"))
    tasks = [cocotb.start_soon(watch())] + [cocotb.start_soon(rec(p)) for p in range(4)]
    await b.xfer([0x01, 0x03 if late_start else 0x0B])
    t0 = get_sim_time("ps")
    pads["t0"] = t0
    try:
        await wait_both_run(b, node)
        if late_start:
            assert node.chip_oe() & 0x3 == 0x3, f"P4/P5 not enabled in Run: {node.chip_oe():04b}"
            await b.xfer([0x01, 0x0B])
            pads["start2"] = get_sim_time("ps") - t0
        await echo_packets(b, node, [(bytes(range(n, n + 20)), EOP) for n in (0, 40, 80)], 2000)
        await Timer(20, unit="us")
    except AssertionError as e:
        if not keep_going:
            raise
        pads["fail"] = (get_sim_time("ps") - t0, str(e)[:160])
    for k in tasks:
        k.cancel()
    for k in ("high4", "low4_first"):
        if k in pads:
            pads[k] -= t0
    pads["low4_iv"] = [(a - t0, (c if c is not None else get_sim_time("ps")) - t0) for a, c in pads.get("low4_iv", [])]
    return [(t - t0, d, s) for t, d, s in node.chip_edges if t >= t0], node, pads


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_concurrent_pads(dut):
    """SpaceWire on the Protocol Block while another hart drives other pins (the concurrent
    operation once shown for the DS line unit, removed in step 4): core 1
    hart 2 runs a pad program on P0 to P3 (high, low, release every 6 ticks) while spw_pb.pe
    brings the link up and echoes three packets. The P4/P5 edges (D, S, every time) are the
    same as with core 1 running nops of the same length (the same host bytes, so the same
    boot), the packets come back, no node error, and P0 to P3 keep the pad rule (no output and
    enable change at one edge but (0, 1) -> (1, 0), no zero-width pulse). The formal basis is
    P1 of formal/run_formal_pad_pb.sh (the pad values of P4 and P5 are the Protocol Block's
    whatever core 1 does on P0 to P3); test_spw_pb_concurrent_pads_control is a diagnostic."""
    b = Bench(dut)
    await b.start()
    nops = re.sub(r"\b(high|low|rel) \d", "nop", CONC_PADS)
    assert len(assemble(nops)[0]) == len(assemble(CONC_PADS)[0])
    ref, n0, _ = await pb_with_core1(dut, b, nops)
    n0.stop()
    got, n1, pads = await pb_with_core1(dut, b, CONC_PADS)
    ok_pk = len(n1.packets()) >= 3 and not n1.err_log
    pulses = {p: [t for t, u in zip(ev, ev[1:]) if t == u] for p, ev in pads["edges"].items()}
    pulses = {p: v for p, v in pulses.items() if v}
    dut._log.info(f"SPW PB concurrent pads: {len(ref)} and {len(got)} P4/P5 edges, same {ref == got}, "
                  f"packets {len(n1.packets())}, node errors {n1.err_log}, pad moves P0..P3 {pads['moves']}, "
                  f"two-bit errors {pads['bad'][:3]}, zero-width pulses {pulses}")
    assert ref == got, next(((k, a, c) for k, (a, c) in enumerate(zip(ref, got)) if a != c), (len(ref), len(got)))
    assert ok_pk, (n1.packets(), n1.err_log)
    assert all(m > 10 for m in pads["moves"]), pads["moves"]
    assert not pads["bad"] and not pulses, (pads["bad"][:3], pulses)
    pb_pins_check(dut, n1, "concurrent pads")
    n1.stop()


# the node reacts to a changed bit within two 10-bit N-Chars at 10 Mbit/s (parity, 5.4.7) or the
# disconnect time (at most 1 us, 5.4.8)
REACT_PS = 2_000_000

CONC_HOLD = """
        tset {d}                ; a fixed delay after the host starts hart 2 (link in Run)
        twait
        low 4                   ; P4 = D out of the link, held low for K ticks
        tset {k}
        twait
        rel 4
        halt
"""


@no_late_at_end
async def test_spw_pb_concurrent_pads_control(dut):
    """Diagnostic, not in the default run (SPW_PB_CONC_CTL=1 make COCOTB_TEST_MODULES=test_spw
    COCOTB_TEST_FILTER=concurrent_pads_control). The third simulation control of
    test_spw_pb_concurrent_pads (rule (3)). The two other controls are not caught under their
    rules: rule (a) by the definition of the collision time; rule (2) by the phase (under the
    wired AND its two-clock low overlapped the Protocol Block's own fall of D). Run IDs
    conc3/conc4 and pbt_ctl/pbt_dbg4; the work notes and logs are outside the repo. The evidence
    that a collision on a Protocol Block pin is seen is formal: formal/run_formal_pad_pb.sh P2
    with its planted bug m1. Rule (3): with the link in Run and P4/P5 enabled, the host starts core 1 hart 2, which after a
    fixed delay holds P4 (D out) low for K ticks and then releases it. The reference run starts
    hart 2 at the same time with nops in place of the low and the release. The hold W is taken
    from the reference run alone: L0, the longest time D stays 0 on P4 after hart 2 starts, plus
    4 clocks, so the hold covers a clock with D = 1 (t_c, the first such clock in the hold).
    Caught when the first P4/P5 edge that differs from the reference falls inside the hold (up to
    2 clocks after it, the pad delay) and the node reacts within REACT_PS (2 us) after that edge:
    a parity, disconnect or ESC error (ECSS-E-ST-50-12C Rev.1 5.4.7 to 5.4.9), or the first N-Char
    that differs from the reference run's. A changed edge changes the bit stream (data-strobe
    encoding), so where in the hold the first change falls depends only on the phase of D: on the
    2859ef8b `spw_pb.pe` it is 1 clock after t_c (the node gets another N-Char 180 ns later), on
    this commit's 7 clocks after t_c (a parity error 60 ns later), both caught. A difference outside
    the hold, a reaction later than 2 us or elsewhere in the run, or a timeout alone is not caught.
    Negative control: the same hold with hart 2 started together with the Protocol Block, so the
    hold falls in ErrorReset where D is 0; no edge differs from its reference, not caught."""
    b = Bench(dut)
    await b.start()
    nops = re.sub(r"\b(low|rel) 4", "nop", CONC_HOLD.format(k=1, d=20))
    ref, n0, rp = await pb_with_core1(dut, b, nops, late_start=True)
    n0.stop()
    t2 = rp["start2"]
    runs, cur = [], None                      # D = 0 stretches of the reference after t2
    for (t, d, _), nxt in zip(ref, ref[1:] + [(ref[-1][0], 1, 0)]):
        if d == 0 and nxt[0] > t2:
            runs.append((max(t, t2), nxt[0]))
    l0 = max(round((c - a) / CLK_PS) for a, c in runs)
    w = l0 + 4
    k = -(-w // 2) + 1
    prog = CONC_HOLD.format(k=k, d=20)
    assert len(assemble(prog)[0]) == len(assemble(nops)[0])
    got, n1, cp = await pb_with_core1(dut, b, prog, keep_going=True, late_start=True)
    n1.stop()

    def judge(name, ref, n0, got, n1, cp):
        def d_at(t):
            lv = [d for u, d, _ in ref if u <= t]
            return lv[-1] if lv else 0
        t_c = None                                # the first clock of the hold with D = 1 in the reference
        for a, c in cp["low4_iv"]:
            for n in range(round((c - a) / CLK_PS)):
                if d_at(a + n * CLK_PS):
                    t_c = a + n * CLK_PS
                    break
            if t_c is not None:
                break
        diff = next((i for i, (x, y) in enumerate(zip(ref, got)) if x != y), None)
        t_d = None if diff is None else min(ref[diff][0], got[diff][0])
        lo, hi = cp["low4_iv"][0][0], cp["low4_iv"][-1][1] + 2 * CLK_PS     # the hold, plus 2 clocks of pad delay
        # the node's reaction to that difference within REACT_PS after it, not anywhere in the run:
        # an error (5.4.7 to 5.4.9) or the first N-Char that differs from the reference run's
        react = [e[0] - cp["t0"] for e in n1.err_log]
        i = next((i for i, (x, y) in enumerate(zip(n0.received, n1.received)) if x != y),
                 min(len(n0.received), len(n1.received)))
        if i < len(n1.rx_t):
            react.append(n1.rx_t[i] - cp["t0"])
        seen = [r for r in react if t_d is not None and t_d <= r <= t_d + REACT_PS]
        caught = t_d is not None and lo <= t_d <= hi and bool(seen)
        why = ("no edge difference" if t_d is None else
               f"edge difference at t={t_d / 1e6:.4f} us (edge {diff}: reference {ref[diff]}, control {got[diff]}), "
               f"{None if t_c is None else (t_d - t_c) / CLK_PS} clocks after t_c")
        dut._log.info(f"SPW PB concurrent pads control (rule 3, {name}): low window(s) "
                      f"{[(round(a / 1e6, 4), round(c / 1e6, 4)) for a, c in cp['low4_iv']]} us, "
                      f"t_c {None if t_c is None else round(t_c / 1e6, 4)} us; {why}; node errors {n1.err_log[:3]}; "
                      f"link drop / timeout / other assertion {cp['fail'] and cp['fail'][0]}; reactions after the difference (ns) "
                      f"{[round((r - t_d) / 1e3) for r in seen]}; caught {caught}")
        return caught, t_c

    caught, _ = judge("hold over D = 1", ref, n0, got, n1, cp)
    dut._log.info(f"SPW PB concurrent pads control (rule 3): hart 2 started at {t2 / 1e6:.4f} us, L0 {l0} clocks, "
                  f"W {w} clocks, K {k} ticks")
    assert caught
    # Negative control: the same hold (K ticks, delay 20) with hart 2 started together with the
    # Protocol Block (late_start off), so the hold falls in ErrorReset where the chip holds D at 0
    # (5.5.7): it does not overlap D = 1 and must not be caught. Its reference is the nop program
    # started the same way.
    ref2, n02, _ = await pb_with_core1(dut, b, nops)
    n02.stop()
    got2, n2, cp2 = await pb_with_core1(dut, b, prog, keep_going=True)
    n2.stop()
    caught2, t_c2 = judge("hold inside ErrorReset (D = 0)", ref2, n02, got2, n2, cp2)
    assert t_c2 is None and not caught2, (t_c2, caught2)


# registered only with SPW_PB_CONC_CTL=1: cocotb 2 runs a test marked skip when COCOTB_TEST_FILTER
# names it, so without the variable the diagnostic is not a cocotb test at all
if os.environ.get("SPW_PB_CONC_CTL") == "1":
    test_spw_pb_concurrent_pads_control = cocotb.test(timeout_time=80, timeout_unit="ms")(
        test_spw_pb_concurrent_pads_control)


async def burst_after_empty(dut, node_cls, boot):
    """16 empty packets and then a one-byte packet, back to back at 10 Mbit/s (EOP x 16,
    data, EOP with no Null between): every packet comes back, no error on either side."""
    b = Bench(dut)
    await b.start()
    node = node_cls(b, auto_start=True)
    await boot(b, mode=1)
    await wait_both_run(b, node)
    await echo_packets(b, node, [(b"", EOP)] * 16 + [(b"\x01", EOP)], 2000)
    st = await chip_state(b)
    dut._log.info(f"SPW burst after empty ({node_cls.__name__}): chip {st}, node log {node.err_log}")
    assert st["nerr"] == 0 and not node.err_log, (st, node.err_log)
    if node_cls is NodePB:
        pb_pins_check(dut, node, "back-to-back EOP")
    node.stop()


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_burst_after_empty(dut):
    """burst_after_empty with spw_pb.pe on the Protocol Block."""
    await burst_after_empty(dut, NodePB, boot_node_pb)

@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_eop_eep_alternate(dut):
    """Two different control characters back to back, which the RX FIFO does not merge: a
    three-byte packet ended by EOP and an empty packet ended by EEP, eight times, with no Null
    between (at 10 Mbit/s the EOP and the EEP come 400 ns, 10 ticks, apart). Every packet comes
    back with its end, in order, no error on either side, the link stays in Run: the RX FIFO
    has two entries, so spw_pb.pe must take an entry within 19 ticks of the last (docs/pblock.md).
    This is the smallest such stream that passes (three data characters a round; two lose
    the link after a few rounds), chosen because it is the smallest case of the
    phase defect (two different control characters meeting a long idle step); with fewer than
    three data characters between the pairs (for example one data character, EOP, EEP, again and again) the
    stream needed the receive credit window of B7 (test_spw_pb_ctrl_stream,
    docs/spacewire.md, Limits)."""
    b = Bench(dut)
    await b.start()
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    pk = [(bytes([0x30 + k, 0x40 + k, 0x50 + k]), EOP) if j == 0 else (b"", EEP) for k in range(8) for j in (0, 1)]
    await echo_packets(b, node, pk, 2000)
    st = await chip_state(b)
    dut._log.info(f"SPW PB EOP/EEP alternate: chip {st}, node log {node.err_log}")
    assert st["state"] == 5 and st["nerr"] == 0 and not node.err_log, (st, node.err_log)
    node.stop()

# RX depth of the Protocol Block (`define PE_SU_RXD of src/pe_pblock.v, sixteen since B6b)
PB_RXD = int(re.search(r"`define PE_SU_RXD (\d+)", open(os.path.join(HERE, "..", "src", "pe_pblock.v"), encoding="utf8").read()).group(1))


async def ctrl_stream_run(dut, b, pk, timeout_us, slow=False, timecodes=0, cut_at=None, phase_ns=0):
    """One link to Run, then the packets pk from a node that keeps the credit rules. Logged
    and returned: the packets back, the chip state, the largest RX FIFO occupancy (pe_pblock rqc),
    the node's time waiting for credit, its largest transmit credit, the time taken.
    slow: the node's receive buffer empties only every other 40 us (it gives FCTs late, so
    the chip's echo pauses). timecodes: a time-code from the node every that many packets (a
    broadcast code needs no credit). cut_at: a parity error from the node after that many
    packets (the link resets with N-Chars and FCTs in flight), then the rest after Run again.
    phase_ns: the node's bit grid moved that much later before the stream (one bit
    stretched), so the stream moves against the chip's clock and its two harts.
    Also returned: the node's N-Char spacing (shortest, longest gap in us), the time its
    input ended and the time the echo ended (the two directions apart), and the packets lost,
    duplicated and out of order."""
    su = dut.user_project.u_pblock
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    st_ = {"max": 0, "wait_us": 0, "credit_max": 0}

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            q = int(su.rqc.value)
            if q > st_["max"]:
                st_["max"] = q

    async def watch():
        k = 0
        while True:
            await Timer(1, unit="us")
            k += 1
            st_["credit_max"] = max(st_["credit_max"], node.tx_credit)
            if node.tx_queue and node.tx_credit <= 0 and node.state == "Run":
                st_["wait_us"] += 1
            if slow:
                node.consume = (k // 40) % 2 == 0
    tasks = [cocotb.start_soon(mon()), cocotb.start_soon(watch())]
    sent = []                                   # (us) of every N-Char the node sends
    nxt = node._next_symbol

    def next_symbol():
        n = len(node.sym_log)
        bits = nxt()
        if len(node.sym_log) > n and isinstance(node.sym_log[-1], tuple) and node.sym_log[-1][0] in ("data", "ctrl"):
            sent.append(get_sim_time("us"))
        return bits
    node._next_symbol = next_symbol
    if phase_ns:
        # the node sends on its own bit grid: one bit longer by phase_ns moves the grid, and
        # with it every later character, against the chip's clock and its two harts
        node.stretch_ps = phase_ns * 1000
        await Timer(1, unit="us")
    t0 = get_sim_time("us")
    n0 = len(node.packets())
    first = pk if cut_at is None else pk[:cut_at]
    for i, (p, e) in enumerate(first):
        node.send_packet(p, e)
        if timecodes and i % timecodes == 0:
            node.bc_queue.append(0x10 + i % 0x30)
    if cut_at is not None:
        while len(node.packets()) < n0 + cut_at // 2 and get_sim_time("us") - t0 < timeout_us:
            await Timer(5, unit="us")
        node.bad_parity = [("data", 0x77)]
        node.tx_queue[0:0] = [("data", 0x77)]
        t1 = get_sim_time("us")
        while (await chip_state(b))["nerr"] == 0 and get_sim_time("us") - t1 < 300:
            await Timer(5, unit="us")
        node.tx_queue = []
        await wait_both_run(b, node, 300)
        # what the node logged around the reset (the chip stops inside a character: parity or
        # disconnect at the node) is not an error of the stream (post-hoc harness fix)
        node.err_log = []
        n0 = len(node.packets())
        first = pk[cut_at:]
        for p, e in first:
            node.send_packet(p, e)
    while len(node.packets()) < n0 + len(first) and get_sim_time("us") - t0 < timeout_us:
        st = await chip_state(b)
        if st["nerr"] > (0 if cut_at is None else 1):
            break
        await Timer(10, unit="us")
    for t in tasks:
        t.cancel()
    node.consume = True
    st = await chip_state(b)
    got = node.packets()[n0:]
    want = [(bytes(p), "EOP" if e == EOP else "EEP") for p, e in first]
    cw, cg = collections.Counter(want), collections.Counter(got)
    gaps = [round(y - x, 2) for x, y in zip(sent, sent[1:])]
    res = {"back": got, "want": want, "chip": st,
           "lost": sum((cw - cg).values()), "dup": sum((cg - cw).values()),
           "order": got == [w for w in want if w in cg][:len(got)],
           "gap": (min(gaps), max(gaps)) if gaps else (0, 0),
           "in_us": round(sent[-1] - t0, 1) if sent else 0,
           "max": st_["max"], "wait_us": st_["wait_us"], "credit_max": st_["credit_max"],
           "us": round(get_sim_time("us") - t0, 1), "node_err": list(node.err_log), "ntime": st["ntime"]}
    node.stop()
    return res


def dcc(rounds):
    return [p for k in range(rounds) for p in ((bytes([5]), EOP), (b"", EEP))]


def empties(n):
    """n empty packets ended alternately by EOP and EEP (equal ends in a row would merge)."""
    return [(b"", EOP if k % 2 == 0 else EEP) for k in range(n)]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_ctrl_stream(dut):
    """A sustained stream of different control characters at 10 Mbit/s from a node that keeps
    the credit rules, with spw_pb.pe's receive credit window 16 (B7) and the sixteen-entry RX
    FIFO (B6b): (1) data, EOP, EEP again and again, 30 rounds; (2) the same, 8 rounds (the
    stimulus the removed DS line unit received); (3) 16 empty packets ended alternately by EOP
    and EEP and a one-byte packet; (4) the stream of (1) with the node's receive buffer
    emptying only every other 40 us (it gives FCTs late, the chip's echo pauses); (5) the
    stream of (1) with a time-code from the node every third packet (no credit needed);
    (6) the stream of (1) with a parity error after 20 packets, the link reset with N-Chars and
    FCTs in flight, and the rest after Run again; (7) 40 and 56 empty packets ended
    alternately by EOP and EEP (with the window 56 they overflow sixteen entries from about 34
    on, the known limit of B6b), and 64 (the window given back four times and used at once);
    (8) 56 of them with a time-code after every packet (FCTs and broadcast codes mixed);
    (9) 40 of them with the node's bit grid moved 20, 40, 60 and 80 ns (against the two harts;
    SPW_PB_SWEEP=1: 0 to 190 ns in 10 ns steps). Every packet comes back in order with its
    end, none lost or doubled, no other error, the link in Run, the node's transmit credit
    never above 16 (the window) and the RX FIFO's largest occupancy at most PB_RXD - 2 (a
    margin of 2 or more, the rule of the decision; the margin is that of these stimuli, not a
    bound for every input). Logged per case: the node's N-Char spacing, the time its input
    ended and the time the echo ended, and whether it waited for credit (the window given
    back after it ran out) or not. 300 rounds of (1): with SPW_PB_SWEEP=1 (outside the default
    run). Before the window (56) the stream of (1) overflowed the FIFO in the 15th round with
    eight entries and in the 4th with two."""
    b = Bench(dut)
    await b.start()
    cases = [("30 rounds", dcc(30), {}), ("8 rounds", dcc(8), {}),
             ("16 empty EOP/EEP", [(b"", EOP if k % 2 == 0 else EEP) for k in range(16)] + [(b"\x01", EOP)], {}),
             ("30 rounds, slow partner", dcc(30), {"slow": True}),
             ("30 rounds, time-codes", dcc(30), {"timecodes": 3}),
             ("30 rounds, reset after 20 packets", dcc(30), {"cut_at": 20}),
             ("40 empty EOP/EEP", empties(40), {}), ("56 empty EOP/EEP", empties(56), {}),
             ("64 empty EOP/EEP, window used again at once", empties(64), {}),
             ("56 empty EOP/EEP, time-code after each", empties(56), {"timecodes": 1})]
    sweep = os.environ.get("SPW_PB_SWEEP") == "1"
    for ns in (range(0, 200, 10) if sweep else (20, 40, 60, 80)):
        cases.append((f"40 empty EOP/EEP, node bits moved {ns} ns", empties(40), {"phase_ns": ns}))
    if sweep:
        cases.append(("300 rounds", dcc(300), {}))
    rows, bad = [], []
    for name, pk, kw in cases:
        r = await ctrl_stream_run(dut, b, pk, 400 * len(pk) // 2 + 2000, **kw)
        nerr_ok = r["chip"]["nerr"] == (1 if "cut_at" in kw else 0)
        errs = list(r["node_err"])
        ok = (r["back"] == r["want"] and nerr_ok and r["chip"]["state"] == 5 and not errs
              and r["credit_max"] <= 16 and r["max"] <= PB_RXD - 2)
        rows.append((name, f"{len(r['back'])}/{len(r['want'])} back", f"lost {r['lost']} dup {r['dup']} order {r['order']}",
                     f"FIFO max {r['max']}", f"credit max {r['credit_max']}",
                     f"waited {r['wait_us']} us ({'given back after it ran out' if r['wait_us'] else 'never ran out'})",
                     f"gap {r['gap'][0]}..{r['gap'][1]} us", f"input ended {r['in_us']} us", f"echo ended {r['us']} us",
                     f"NERR {r['chip']['nerr']} LERR {r['chip']['lerr']:#04x}", f"NTIME {r['ntime']}", ok))
        if not ok:
            bad.append((name, r["chip"], errs[:3], r["max"], r["credit_max"]))
    dut._log.info(f"SPW PB control stream (window 16, RX depth {PB_RXD}): {rows}")
    assert not bad, bad


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_data_rate(dut):
    """The cost of the receive credit window 16 (B7) for plain data at 10 Mbit/s: four packets
    of 100 data characters echoed in at most 1600 us (1588 us measured with the window 16,
    1549 us with 56 before, both on the sixteen-entry RX FIFO; the echo, not the window,
    sets most of the rate)."""
    b = Bench(dut)
    await b.start()
    pk = [(bytes((7 * i + k) & 0xFF for i in range(100)), EOP) for k in range(4)]
    r = await ctrl_stream_run(dut, b, pk, 5000)
    dut._log.info(f"SPW PB data rate: 400 data characters echoed in {r['us']} us, waited for credit "
                  f"{r['wait_us']} us, credit max {r['credit_max']}, FIFO max {r['max']}, chip {r['chip']}")
    assert r["back"] == r["want"] and r["chip"]["nerr"] == 0, r["chip"]
    assert r["us"] <= 1600, r["us"]



# test_spw_pb_rx_phase: where the nops go (one-time paths only, so the loops keep their length)
PHASE_AT = {"h0_ereset": "ereset:", "h0_run_in": "run_in:", "h1_boot": "hart1:", "h1_rst": "h1_rst:"}
# the default run: the phases at which the firmware before the receive budget failed
# (B3: ereset 1 and 6; 2859ef8b: run_in 1), and 0
PHASE_DEFAULT = [("h0_ereset", 0), ("h0_ereset", 1), ("h0_ereset", 6), ("h0_run_in", 1)]


def phase_text(where, k):
    """spw_pb.pe with k nops at the start of the labelled line (the label moves onto them)."""
    t = spw_pb_text()
    lab = PHASE_AT[where]
    i = next(i for i, l in enumerate(t.split("\n")) if l.startswith(lab))
    lines = t.split("\n")
    if k:
        body = lines[i][len(lab):]
        lines[i:i + 1] = [lab + " nop"] + ["        nop"] * (k - 1) + ["       " + body]
    return "\n".join(lines)


@cocotb.test(timeout_time=3000, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_rx_phase(dut):
    """The RX FIFO budget of spw_pb.pe at several phases of the harts against the same input:
    the boot, link and echo of test_spw_pb_concurrent_pads (core 1 running nops), with k nops
    put once on a one-time path of hart 0 (before ereset, before run_in) or hart 1 (at its
    start, before h1_rst). Every variant: the three packets come back unchanged, no error on
    either side, no RX FIFO overflow, Run kept. Before the receive budget the firmware lost
    the link at some phases (LERR 0x08: two different control characters 400 ns apart and an
    idle step of 21 ticks). Default: PHASE_DEFAULT; SPW_PB_PHASE=1: all four places, k = 0 to
    12 (outside the default run, about 36 minutes; in the regression at the end of 4e). Logged per variant: the Run entry of the
    chip, the first RX push after it (clocks from Run entry: whether the phase against the
    input changed) and the clocks in which a push found the FIFO full and was taken because a
    pop freed the head in the same clock (the boundary of pe_pblock rspace: a PASS there is marked;
    the firmware before the budget passed h0_ereset 0 only at that boundary, once)."""
    b = Bench(dut)
    await b.start()
    su = dut.user_project.u_pblock
    rec = {"push": [], "edge": 0, "over": 0}

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            pv = int(su.rp_v.value)
            if pv:
                rec["push"].append(get_sim_time("ps"))
                if int(su.rfull.value) and int(su.rpop_e.value):
                    rec["edge"] += 1
            if int(su.over.value):
                rec["over"] += 1
    m = cocotb.start_soon(mon())
    nops = re.sub(r"\b(high|low|rel) \d", "nop", CONC_PADS)
    plan = ([(w, k) for w in PHASE_AT for k in range(13)] if os.environ.get("SPW_PB_PHASE") == "1"
            else PHASE_DEFAULT)
    rows, bad = [], []
    try:
        for where, k in plan:
            PB_FW_TEXT[0] = phase_text(where, k)
            rec["push"], rec["edge"], rec["over"] = [], 0, 0
            ed, node, pads = await pb_with_core1(dut, b, nops, keep_going=True)
            st = await chip_state(b)
            t_run = next((t for t, s in node.events if s == "Run"), None)
            first = next((t for t in rec["push"] if t_run is not None and t > t_run), None)
            ph = None if first is None else round((first - t_run) / CLK_PS)
            ok = (pads["fail"] is None and len(node.packets()) >= 3 and not node.err_log
                  and st["state"] == 5 and st["nerr"] == 0 and rec["over"] == 0)
            rows.append((where, k, None if t_run is None else round(t_run / 1e6, 3), ph, rec["edge"],
                         st["nerr"], st["lerr"], ok))
            if not ok:
                bad.append((where, k, pads["fail"], st, node.err_log[-2:]))
            node.stop()
    finally:
        PB_FW_TEXT[0] = None
        m.cancel()
    dut._log.info(f"SPW PB rx phase: (place, nops, Run entry us (node), first push after it in clocks, "
                  f"pushes taken at the full-FIFO boundary, NERR, LERR, ok) {rows}")
    assert not bad, bad



@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_spw_pb_disconnect_time(dut):
    """The disconnect time check of the removed DS line unit, on the Protocol Block's quiet watch with the settings of
    spw_pb.pe (pair P6/P7, qpair, qarm1, QIET = the .equ QCLK of spw_pb.pe, 38): pauses of 600
    and 700 ns do not set FLAG quiet, a cut line does; the same judgement (detection = the time
    to gpo minus 200 to 320 ns, above 727 ns and at most 1 us). QCLK is read from the firmware
    file, so a planted change of it (controls.sh spw_pb_disc_short) reaches this test."""
    qclk = int(re.search(r"^\.equ QCLK, (\d+)", spw_pb_text(), re.M).group(1))
    b = Bench(dut)
    await b.start()
    node = NodePB(b)
    node.tasks[2].cancel()
    node.state = "Run"
    node.tx_on = True
    await chip_reg_prog(b, f"""
        ldi r0, 0x46
        pbwrite PINS, r0
        ldi r0, 0x88
        pbwrite LEN, r0
        ldi r0, 0x30
        pbwrite 27, r0
        ldi r0, {qclk}
        pbwrite 28, r0
        ldi r0, 0xA4
        pbwrite CTRL, r0
w:      pbread r0, FLAG
        shl r0
        jnc w
        ldi r0, 0x3F
        gpo r0
        halt
""", cfg=0)
    await Timer(20, unit="us")
    for p in (600, 700):
        node.stretch_ps = p * 1000 - node.bit_ps
        await Timer(5, unit="us")
        assert not (int(dut.uo_out.value) >> 2) & 1, f"disconnect after a {p} ns pause"
    node.tasks[1].cancel()
    t_last = node.last_tx_edge
    while not (int(dut.uo_out.value) >> 2) & 1:
        await ClockCycles(dut.clk, 1)
        assert now_ps() - t_last < 3e6, "no disconnect"
    dt = (now_ps() - t_last) / 1000
    dut._log.info(f"SPW PB disconnect: gpo {dt:.0f} ns after the node's last edge, detection "
                  f"{dt - 320:.0f} to {dt - 200:.0f} ns")
    assert 727 < dt - 320 and dt - 200 <= 1000, dt
    node.stop()


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_spw_abi_window_is_frame_buffer(dut):
    """ABI of step 4: the load/store addresses 0x78 to 0x7E were the DS line unit's registers
    while LINE_CFG[7:5] = 3; now they are frame bytes 88 to 94 in every mode. With LINE_CFG 0x60
    a program stores seven bytes there (the capture idle) and loads them back into the data
    memory; the host reads the same seven bytes in the frame buffer (CAP_R) and in the data
    memory."""
    b = Bench(dut)
    await b.start()
    vals = [(a ^ 0xA5) & 0xFF for a in range(0x78, 0x7F)]
    text = "".join(f"        ldi r0, {v}\n        st r0, {a:#04x}\n" for a, v in zip(range(0x78, 0x7F), vals))
    text += "".join(f"        ld r1, {a:#04x}\n        st r1, {k:#04x}\n" for k, a in enumerate(range(0x78, 0x7F)))
    text += "        halt\n"
    await chip_reg_prog(b, text, cfg=0x60)
    await Timer(20, unit="us")
    dm = await data_r(b, 0x00, 7)
    fb = (await b.xfer([0x32, 0] + [0] * 128))[2:2 + 128]
    dut._log.info(f"SPW ABI window: wrote {[hex(v) for v in vals]}, data memory {[hex(v) for v in dm]}, "
                  f"frame bytes 88..94 {[hex(v) for v in fb[88:95]]}")
    assert list(dm) == vals, dm
    assert list(fb[88:95]) == vals, fb[88:95]
