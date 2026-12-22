# 칩 B(can_dist.pe)가 칩 A(can_gen.pe)의 CAN frame bit 를 교란하고, A 의 TEC/REC/STATE 를 Bosch 규칙 모델(can_rules.py)과 단계마다 대조하는 두 칩 cocotb 시험
# Run with TB_TOP=tb2 (the two-chip bench test/tb2.v): make -B NODUMP=1 TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7
# SPDX-License-Identifier: Apache-2.0
"""Two chips on one CAN bus (test/tb2.v): chip A runs firmware/can_gen.pe on both harts
and sends frames from its host FIFO; chip B runs firmware/can_dist.pe and drives one
chosen bit of A's frames dominant for D clocks (one length per frame, D0, D0 + 1, ...). A
cocotb model node only acknowledges: it receives every frame of A with the bit timing of
the specification (hard sync on SOF, sample at 75 %), drives the ACK slot when the CRC is
good and sends no error flag. 250 kbit/s, sample point 75 %, SJW 16 ticks (the bus of
test_can_gen.py). CAN_J7_FW selects another firmware file for chip A (the controls of
test/controls_can_j7.sh); CAN_DIST_FW does the same for chip B (test_can_dist.py).

Expected counts come from can_rules.Confinement (Bosch CAN 2.0 Part A section 7), fed
with the bus events of each attempt as the test sees them on the bus: an error flag of A
right after the disturbed bit (bit error of a transmitter, rule 3) or the frame reaching
the end of EOF with the ACK (rule 7). A's counts are read with DATA_R at the addresses of
docs/can.md (TEC 19, TEC >= 256 flag 20, REC 21, STATE 22) at a bus time after each error
flag, as test_can_fc.py does. Lines start with 'CANJ7'.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import test_can_gen as cg  # noqa: E402
from test import start_clock  # noqa: E402
from test_can_gen import (CanBench, LOOP_NS, RATES, SJW, TICK_NS, bus_quiet, decode_fields,  # noqa: E402
                          frame_fields, record_bits, request)
from test_can_dist import (CLK_PS, DONE, MAP, NDONE, DistBench, chip_pulses,  # noqa: E402
                           dist_settings, stuffed_frame)
from test_can_fc import at, check, counts, flags_between, nth, sof_watch, sofs  # noqa: E402
from can_rules import ACTIVE, BUS_OFF, PASSIVE, Confinement  # noqa: E402

# test_can_fc (imported above) points cg.FW at CAN_FC_FW; chip A takes CAN_J7_FW instead
cg.FW = os.environ.get("CAN_J7_FW", os.path.join(HERE, "..", "firmware", "can_gen.pe"))

BIT = RATES[250]                      # 100 ticks per bit
SP_TICKS = round(BIT * 0.75)          # configured sample point (settings() of test_can_gen)
SJW_TICKS = SJW[BIT]
CLK_PER_TICK = TICK_NS * 1000 // CLK_PS
# A's deciding read of a bit it sends is SP + 1 ticks after the instruction that drives TXD
# (docs/can.md, Timing; CAN_TX_RB_EARLY of the controls moves it n ticks earlier); through
# the two-flop pin synchronizer it takes the bus level 2 clocks before it, SP ticks after
# A's TXD edge.
RB_TICKS = SP_TICKS + 1 - int(os.environ.get("CAN_TX_RB_EARLY", "0"))
# B's pulse reaches the bus 14 clocks after A's TXD edge: A's edge reaches the bus 120 ns
# (6 clocks) later and B starts 8 clocks after that (measured, one clock drives both chips;
# the test checks it). The first pulse length that covers the deciding read:
B_OFF_CLK = 14
D_FIRST = (2 * SP_TICKS) - B_OFF_CLK + 1
# The frame of test_can_dist.py: standard ID 0x123, data F7 3C, 52 stuffed bits SOF..CRC
FIELDS = frame_fields(0x123, [0xF7, 0x3C])
REQ = request(0x123, [0xF7, 0x3C])
BITS, POS = stuffed_frame(FIELDS)
# the bit chip B disturbs: the first data bit that is recessive after a recessive bit
BIDX = next(j for j in range(POS[19], len(BITS)) if BITS[j - 1] == 1 and BITS[j] == 1)


class ChipView:
    """One chip of tb2 under the names Bench and CanBench use on tb.v (clk, ena, rst_n,
    ui_in, uo_out, p0 = its TXD pin, p1 = RXD = the bus)."""

    def __init__(self, dut, x):
        self._log = dut._log
        self.clk = dut.clk
        self.ena = getattr(dut, f"ena_{x}")
        self.rst_n = getattr(dut, f"rst_n_{x}")
        self.ui_in = getattr(dut, f"ui_in_{x}")
        self.uo_out = getattr(dut, f"uo_out_{x}")
        self.p0 = getattr(dut, f"txd_{x}")
        self.p1 = dut.can_bus
        self.txd_m = dut.txd_m


class Chip(CanBench):
    """CanBench (host link, host FIFO task, record split, TXD edge record) for one chip of
    tb2. tb2 has the transceivers and the wired AND, so this class only records the chip's
    TXD edges; drive() is the TXD of the model node. load_dist and mem are those of
    test_can_dist.DistBench (chip B)."""

    def __init__(self, dut, x):
        super().__init__(ChipView(dut, x))
        self.name = x.upper()

    async def start(self, clock=True):
        v = self.dut
        if clock:
            start_clock(v)
        v.ena.value = 1
        v.ui_in.value = self.ui
        v.rst_n.value = 0
        await ClockCycles(v.clk, 5)
        v.rst_n.value = 1
        await ClockCycles(v.clk, 5)
        cocotb.start_soon(self._follow())

    async def _follow(self):
        while True:
            await Edge(self.dut.p0)
            self.p0_edges.append((get_sim_time("ps"), int(self.dut.p0.value)))

    def drive(self, level):
        self.node = level
        self.dut.txd_m.value = level

    load_dist = DistBench.load_dist
    mem = DistBench.mem


async def bench(dut):
    try:
        dut.txd_m
    except AttributeError:
        raise AssertionError("test_can_j7 needs the two-chip bench: make TB_TOP=tb2 ...")
    a, b = Chip(dut, "a"), Chip(dut, "b")
    await a.start(clock=True)
    await b.start(clock=False)
    a.T = b.T = BIT * TICK_NS * 1000          # (CanBench starts at 125 kbit/s)
    return a, b


async def ack_node(b, log):
    """Model receiver that only acknowledges (Bosch CAN 2.0 Part A 3.1.1, 5, 8): hard sync
    on SOF after 7 recessive bits, samples at 75 % of its bit, destuffs, and drives the ACK
    slot when the CRC is good. It sends no error flag: a frame that breaks off (six equal
    bits, which is how a flag of A shows) is dropped. log gets (SOF time, result)."""
    T = b.T
    while True:
        await bus_quiet(b, 7)
        await FallingEdge(b.dut.p1)
        t0 = get_sim_time("ps")
        k, last, run, bits, res = 0, None, 0, [], None
        while res is None:
            await Timer(int(round(t0 + (k + 0.75) * T - get_sim_time("ps"))), unit="ps")
            v = b.bus()
            k += 1
            if run == 5:
                if v == last:
                    res = "stuff"
                last, run = v, 1
                continue
            run = run + 1 if v == last else 1
            last = v
            bits.append(v)
            f = decode_fields(bits)
            if f and len(bits) == f["nbits"]:
                res = "frame"
        if res == "frame":
            if run == 5:      # stuff bit after the last CRC bit
                await Timer(int(round(t0 + (k + 0.75) * T - get_sim_time("ps"))), unit="ps")
                k += 1
            await Timer(int(round(t0 + (k + 0.75) * T - get_sim_time("ps"))), unit="ps")
            k += 1
            if b.bus() == 1 and f["crc_ok"]:     # CRC delimiter recessive, CRC good
                t_slot = t0 + k * T
                await Timer(int(round(t_slot - get_sim_time("ps"))), unit="ps")
                b.drive(0)
                await Timer(int(T), unit="ps")
                b.drive(1)
                res = "ack"
            else:
                res = "no ack"
        log.append((t0, res))


async def bus_rec(dut, out):
    while True:
        await Edge(dut.can_bus)
        out.append((get_sim_time("ps"), int(dut.can_bus.value)))


async def end_late(*chips):
    """No late flag on either chip (STATUS byte 3, harts 0 and 1), now or in any STATUS read
    of the test (Bench.no_late); tb2 has two host links, so late_check's decorator, which
    reads the pins of tb.v, is not used."""
    for c in chips:
        await c.no_late(f"chip {c.name}")


def a_grid_dev(a, t_sof, t_end, T):
    """Largest distance (clocks) of A's TXD edges in [t_sof, t_end) from its bit grid."""
    devs = [abs((t - t_sof) / T - round((t - t_sof) / T)) * T / CLK_PS
            for t, _ in a.p0_edges if t_sof <= t < t_end]
    return max(devs) if devs else 0


async def disturbed_errors(dut, a, b, m, sof_t, k0, n, d0, kinds, what):
    """Chip B disturbs attempts k0 + 1 .. k0 + n of chip A: after each, the counts of A
    (DATA_R, after the error flag) against the rules fed with one transmit bit error."""
    T = a.T
    for i in range(n):
        k = k0 + i + 1
        t_sof = await nth(sof_t, k, T)
        # counts after the flag (bits BIDX + 1 .. BIDX + 6) and 3 more bits; the next
        # attempt starts 11 bits after the flag at the earliest
        await at(t_sof + (BIDX + 10) * T)
        kinds.append(m.flag())
        m.tx_error()
        c = await counts(a)
        p = chip_pulses(b, t_sof, t_sof + (BIDX + 3) * T)
        dut._log.info(f"CANJ7 {what} attempt {k}: B pulse {[ln for _, ln in p]} clocks; chip A TEC {c[0]} "
                      f"REC {c[1]} state {c[2]}, rules TEC {m.tec} REC {m.rec} state {m.state}, "
                      f"flag {kinds[-1]}")
        assert [ln for _, ln in p] == [d0 + i], f"{what} attempt {k}: B pulses {p}, want {d0 + i} clocks"
        check(c, m, f"{what} attempt {k}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_can_j7_tec(dut):
    """Chip B hits one data bit of each of A's frames with a pulse of 150 to 166 clocks
    (3.0 to 3.3 us of a 4 us bit; it ends 164 to 180 clocks after A's TXD edge, past A's
    readback 150 clocks after it, D_FIRST = 137 being the first length that covers it):
    bit errors, TEC + 8 each
    (rule 3), active flags up to the 16th error (rule 9), then error passive with passive
    flags (17th). B stops (17 lengths): A's retransmission is acknowledged, TEC - 1 (rule 7),
    and so on for 8 more frames: 127, error active again (rule 11). B is loaded again for
    17 more: active flag at 127, then passive flags, bus off at the 17th (TEC 263, rule 10).
    Bus off: A leaves the bus alone until 128 sequences of 11 recessive bits have passed
    (rule 12), then sends its pending frame: TEC 0, REC 0, error active."""
    a, b = await bench(dut)
    T = a.T
    sof_t, bus, acks = [], [], []
    cocotb.start_soon(bus_rec(dut, bus))
    d_hit, n1, n_good = 150, 17, 9
    nb = await b.load_dist(dist_settings(BIT, BIDX, d_hit, n1, 0))
    na = await a.load(BIT)
    dut._log.info(f"CANJ7 chip A can_gen {na} words, chip B can_dist {nb} words; frame {len(BITS)} "
                  f"stuffed bits SOF..CRC, B disturbs bus bit {BIDX}")
    cocotb.start_soon(sof_watch(a, sof_t))
    cocotb.start_soon(ack_node(a, acks))
    m = Confinement()
    kinds = []
    a.send(REQ)
    # 1. B disturbs 17 attempts: TEC 8 .. 136
    await disturbed_errors(dut, a, b, m, sof_t, 0, n1, d_hit, kinds, "stage 1")
    assert m.state == PASSIVE and kinds == ["active"] * 16 + ["passive"]
    # 2. B has stopped: A's frames go through, TEC - 1 per frame down to 127 (error active)
    k = n1
    for g in range(n_good):
        k += 1
        t_sof = await nth(sof_t, k, T)
        await at(t_sof + (len(BITS) + 12) * T)          # after EOF
        m.tx_ok()
        c = await counts(a)
        recs = await a.wait_records(k, timeout_us=2000)
        st = recs[k - 1][2]
        dut._log.info(f"CANJ7 good frame {g + 1} (attempt {k}): status {st:#04x}; chip A TEC {c[0]} "
                      f"REC {c[1]} state {c[2]}, rules TEC {m.tec} state {m.state}")
        assert st == 0x81, f"attempt {k}: status {st:#04x}"
        check(c, m, f"good frame {g + 1}")
        if g < n_good - 1:
            a.send(REQ)
    assert m.tec == 127 and m.state == ACTIVE
    stat = await b.mem(DONE, 2)
    map1 = await b.mem(MAP, n1)
    want1 = [1 if kd == "active" else 0 for kd in kinds]
    dut._log.info(f"CANJ7 chip B after stage 1: done {stat[0]}, {stat[1]} lengths, map {map1}")
    assert stat == [1, n1] and map1 == want1, f"B map {map1}, A flags {want1}"
    # 3. B again: 17 more bit errors from TEC 127 to bus off
    await b.status()                          # keep B's late bits before its soft reset
    await b.load_dist(dist_settings(BIT, BIDX, d_hit, n1, 0))
    await b.idle_bits(12)                     # B counts 10 recessive bits before it looks for SOF
    kinds2 = []
    a.send(REQ)
    await disturbed_errors(dut, a, b, m, sof_t, k, n1, d_hit, kinds2, "stage 3")
    assert m.state == BUS_OFF and kinds2 == ["active"] + ["passive"] * 16
    k += n1
    map2 = await b.mem(MAP, n1)
    assert map2 == [1 if kd == "active" else 0 for kd in kinds2], f"B map {map2}"
    t_ref = sof_t[k - 1] + (BIDX + 7) * T          # end of the last (passive) error flag
    # 4. bus off, then recovery; the pending request is sent and acknowledged
    t_sof = await nth(sof_t, k + 1, T, limit_bits=3000)
    await at(t_sof + (len(BITS) + 12) * T)
    m.recover()
    m.tx_ok()
    c = await counts(a)
    recs = await a.wait_records(k + 1, timeout_us=2000)
    dut._log.info(f"CANJ7 after bus off: status {recs[k][2]:#04x}; chip A TEC {c[0]} REC {c[1]} state "
                  f"{c[2]}, rules TEC {m.tec} REC {m.rec} state {m.state}")
    assert recs[k][2] == 0x81
    check(c, m, "after the recovery")
    drives = [t for t, v in a.p0_edges if t_ref - 6 * T < t < t_sof]
    assert not drives, f"chip A drove TXD while bus off: {drives[:4]}"

    def level(t):
        lv = 1
        for tt, v in bus:
            if tt > t:
                break
            lv = v
        return lv

    n, run, t = 0, 0, t_ref + T / 2
    while n < 128:
        if level(t):
            run += 1
            if run == 11:
                n, run = n + 1, 0
        else:
            run = 0
        t += T
    t128 = t - T / 2
    d = (t_sof - t128) / T
    dut._log.info(f"CANJ7 bus off: chip A SOF {(t_sof - t_ref) / T:.2f} bits after its last flag, the "
                  f"128th sequence of 11 recessive bits ends at {(t128 - t_ref) / T:.2f} (SOF {d:+.2f} bits)")
    assert -1 <= d <= 3, f"recovery {d:+.2f} bits from the 128th sequence"
    # flags on A's TXD as the rules say: active = six dominant bits, passive = none
    allk = kinds + [None] * n_good + kinds2
    s = sofs(a)[:k + 1]
    for j, kd in enumerate(allk):
        if kd is None:
            continue
        t1 = s[j + 1] if j + 1 < len(s) else s[j] + 60 * T
        fl = flags_between(a, s[j], t1)
        assert (len(fl) == 1) == (kd == "active"), f"attempt {j + 1}: flag {kd}, chip A low stretches {fl}"
        if fl:
            st_ = (fl[0][0] - s[j]) / T
            assert abs(st_ - (BIDX + 1)) < 0.05, f"attempt {j + 1}: flag starts at bit {st_:.2f}"
    sts = [r[2] for r in recs[:k + 1]]
    want = [0x85] * n1 + [0x81] * n_good + [0x85] * n1 + [0x81]
    assert sts == want, f"records {[hex(x) for x in sts]}"
    nack = sum(1 for _, r in acks if r == "ack")
    dut._log.info(f"CANJ7 model node: {nack} frames acknowledged, {len(acks)} frame starts")
    assert nack == n_good + 1
    await end_late(a, b)


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_can_j7_sample_point(dut):
    """Chip B lengthens its pulse on bus bit BIDX of A's frame by one clock per frame across
    A's readback point. A pulse that ends before it leaves the frame good (status 0x81, ACK,
    TEC unchanged at 0, rule 7); one that covers it gives exactly one bit error at that bit
    (status 0x85, active flag from the next bit, TEC + 8, rule 3), and so does every longer
    one (B stops after 4 flags in a row). A as transmitter does not resynchronize. It reads
    RXD once to judge the bit, SP + 1 ticks after the instruction that drives its TXD
    (docs/can.md, Timing). Through the two-flop pin synchronizer (src/project.v) that read
    takes the bus level of 2 clocks before it, SP ticks after A's TXD edge, which predicts
    the first length with an error: D_FIRST = 2 SP - 14 + 1 clocks from the configured
    sample point and B's pulse offset (both checked). The measured bracket must contain the
    configured sample point counted from A's TXD edge."""
    a, b = await bench(dut)
    T = a.T
    sof_t, acks = [], []
    # the read whose Z decides the bit (trH, trD, trSH or trSD in can_gen.pe)
    rb_ticks = RB_TICKS
    d0, npts, es = int(os.environ.get("CAN_J7_D0", str(D_FIRST - 17))), 40, 4
    await b.load_dist(dist_settings(BIT, BIDX, d0, npts, es))
    await a.load(BIT)
    cocotb.start_soon(sof_watch(a, sof_t))
    cocotb.start_soon(ack_node(a, acks))
    m = Confinement()
    a.send(REQ)
    rows = []
    k = 0
    while True:
        k += 1
        t_sof = await nth(sof_t, k, T)
        await at(t_sof + (BIDX + 10) * T)
        fl = flags_between(a, t_sof, t_sof + (BIDX + 3) * T)
        pulses = chip_pulses(b, t_sof, t_sof + (BIDX + 2) * T)
        err = len(fl) == 1
        if err:
            m.tx_error()
            c = await counts(a)
        else:
            await at(t_sof + (len(BITS) + 12) * T)      # after EOF
            m.tx_ok()
            c = await counts(a)
        recs = await a.wait_records(k, timeout_us=2000)
        st, rbits = record_bits(recs[k - 1])
        # A's bit start of bus bit BIDX on its pin, its deciding read, the bus level it takes
        # (two clocks earlier, synchronizer), and B's pulse at the bus
        t_bs = t_sof + BIDX * T
        t_mon = t_bs + (rb_ticks * CLK_PER_TICK - 2) * CLK_PS
        if pulses:
            (tp, ln), = pulses
            p0 = tp + LOOP_NS * 1000 - t_bs
            p1 = p0 + ln * CLK_PS
            pred = 1 if tp + LOOP_NS * 1000 + ln * CLK_PS > t_mon else 0
        else:
            ln = p0 = p1 = pred = None
        rows.append(dict(k=k, d=ln, err=int(err), st=st, nrec=len(rbits), tec=c[0], p0=p0, p1=p1,
                         pred=pred, grid=a_grid_dev(a, t_sof, t_sof + (BIDX + 1) * T, T)))
        dut._log.info(f"CANJ7 SP attempt {k}: B pulse {ln} clocks at the bus {p0} .. {p1} ps after A's bit "
                      f"start (pin); A flag {fl and round((fl[0][0] - t_sof) / T, 2)}, status {st:#04x}, "
                      f"record {len(rbits)} bits; chip A TEC {c[0]} REC {c[1]} state {c[2]}, rules TEC "
                      f"{m.tec}; predicted error {pred}")
        check(c, m, f"attempt {k} (pulse {ln} clocks)")
        if (await b.mem(DONE, 1))[0] and not err:
            break
        if not err:
            a.send(REQ)
        assert k < npts + 8, "B did not stop"
    nd = (await b.mem(NDONE, 1))[0]
    bmap = await b.mem(MAP, nd)
    _, thh, thl = await b.mem(17, 3)          # THRI, THR (docs/can_dist.md)
    thr = (thh << 8) | thl
    hit = [r for r in rows if r["d"] is not None]
    dut._log.info(f"CANJ7 SP rows {len(rows)}, B lengths {nd}, B map {bmap}, B threshold {thr} clocks")
    assert len(hit) == nd and [r["d"] for r in hit] == list(range(d0, d0 + nd)), \
        f"one pulse per attempt: {[r['d'] for r in hit]}"
    errs = [r["err"] for r in hit]
    assert 1 in errs and errs[0] == 0, f"the sweep does not cross A's readback point: {errs}"
    first = errs.index(1)
    d_thr = hit[first]["d"]
    # monotonic: every shorter pulse good, every longer one (up to B's stop) an error
    assert errs == [0] * first + [1] * (nd - first), f"A errors per length {errs}"
    assert bmap == errs and thr == d_thr, f"B map {bmap} / threshold {thr}, A {errs}"
    want_bits = sum(1 for p in POS if p < BIDX)           # destuffed bits before BIDX
    for r in hit:
        if r["err"]:
            assert r["st"] == 0x85 and r["nrec"] == want_bits, \
                f"length {r['d']}: status {r['st']:#04x}, record {r['nrec']} bits (want {want_bits})"
        else:
            assert r["st"] == 0x81, f"length {r['d']}: status {r['st']:#04x}"
    last = rows[-1]
    assert last["d"] is None and last["st"] == 0x81 and m.tec == 8 * es - 1
    # predicted from the deciding read
    d_pred = next((r["d"] for r in hit if r["pred"]), None)
    mism = [(r["d"], r["pred"], r["err"]) for r in hit if r["pred"] != r["err"]]
    gmax = max(r["grid"] for r in rows)
    bs_bus = LOOP_NS * 1000                              # A's bit start at the bus
    lo, hi = hit[first - 1]["p1"] - bs_bus, hit[first]["p1"] - bs_bus
    sp_ns = SP_TICKS * TICK_NS
    offs = sorted({r["p0"] for r in hit})                 # B's pulse at the bus after A's TXD edge
    dut._log.info(f"CANJ7 SP: first length with a bit error {d_thr} clocks (from the settings {D_FIRST}); "
                  f"B pulse starts at the bus {[o - bs_bus for o in offs]} ps after A's bit start at the "
                  f"bus; A reads the bus between {lo / 1000:.0f} and {hi / 1000:.0f} ns after its bit start "
                  f"at the bus (configured sample point {sp_ns} ns after the bit start on A's TXD, "
                  f"{sp_ns - LOOP_NS} ns at the bus; deciding read {rb_ticks * TICK_NS} ns after the bit "
                  f"start on the pin, predicted first length {d_pred}); A's TXD edges within {gmax:.2f} clocks "
                  f"of its bit grid; prediction mismatches {mism}")
    assert gmax < 0.5, f"A's TXD off its bit grid by {gmax:.2f} clocks"
    assert not mism, f"lengths where the deciding read predicts otherwise: {mism}"
    assert offs == [B_OFF_CLK * CLK_PS], f"B's pulse offset {offs} ps, the settings assume {B_OFF_CLK} clocks"
    assert d_thr == D_FIRST, f"first length with a bit error {d_thr} clocks, the configured sample point gives {D_FIRST}"
    assert lo <= (sp_ns - LOOP_NS) * 1000 < hi, "A does not judge the bit at the configured sample point"
    await end_late(a, b)
