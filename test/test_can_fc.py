# can_gen.pe 의 fault confinement(TEC/REC, error active/passive/bus off 전환)를 Bosch CAN 2.0 규칙 모델(can_rules.py)로 한 단계씩 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_can_fc  (CAN_FC_FW selects another firmware file,
for the planted-bug controls of test/controls_can_fc.sh).

The expected counts come from can_rules.Confinement (Bosch CAN 2.0 Part A section 7, the
rules 1 to 12), fed with the bus events this test makes; the expected bus behaviour
(active flag = six dominant bits, passive flag = no dominant bit from the node,
suspend transmission = 8 more recessive bits before the next frame of an error passive
transmitter, bus off = no influence on the bus until 128 sequences of 11 recessive bits)
comes from sections 3.1.3, 3.1.5 and 7. The chip's counts are read with DATA_R at the
addresses of docs/can.md (TEC low byte 19, 1 at 20 for 256 or more, REC 21, state 22).
The bus is the one of test_can_gen.py (wired AND, 120 ns transceiver loop), 250 kbit/s,
sample point 75 %. Lines start with 'CANFC'.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import test_can_gen as cg  # noqa: E402
from test_can_gen import (CanBench, LOOP_NS, RATES, bus_quiet, frame_bits, frame_fields,  # noqa: E402
                          model_rx, model_tx, request)
from can_rules import ACTIVE, BUS_OFF, PASSIVE, Confinement  # noqa: E402

cg.FW = os.environ.get("CAN_FC_FW", cg.FW)
SP = 0.75


async def counts(b):
    """(TEC, REC, state) of the chip; TEC is 256 + low byte once the high flag is set."""
    lo, hi, rec, st = (await b.xfer([0x13, 19, 0, 0, 0, 0]))[2:]
    return (256 * hi + lo if hi else lo), rec, st


def check(c, m, what):
    tec, rec, st = c
    want_tec = m.tec if not m.bus_off else None
    ok = st == m.state and rec == m.rec and (m.bus_off and tec >= 256 or tec == want_tec)
    assert ok, f"{what}: chip TEC {tec} REC {rec} state {st}, rules TEC {m.tec} REC {m.rec} state {m.state}"


def sofs(b, t_from=0):
    """Chip SOFs: TXD falling edges after at least 10 recessive bit times."""
    out, t_hi = [], 0
    for t, v in b.p0_edges:
        if v == 1:
            t_hi = t
        elif t >= t_from and t - t_hi >= 10 * b.T:
            out.append(t)
    return out


def flags_between(b, t0, t1):
    """Chip TXD low stretches of 5.5 bits or more that start in [t0, t1)."""
    out, tf = [], None
    for t, v in b.p0_edges:
        if v == 0:
            tf = t
        elif tf is not None:
            if t0 <= tf < t1 and t - tf >= 5.5 * b.T:
                out.append((tf, t))
            tf = None
    return out


async def sof_watch(b, out):
    """Times of the chip's SOFs as they happen: a TXD fall after 10 recessive bits (the
    rises come from the bench's record of every TXD edge, so none is missed)."""
    while True:
        await FallingEdge(b.dut.p0)
        t0 = get_sim_time("ps")
        rises = [t for t, v in b.p0_edges if v == 1 and t < t0]
        if not rises or t0 - rises[-1] >= 10 * b.T:
            out.append(t0)


async def at(t):
    now = get_sim_time("ps")
    if t > now:
        await Timer(int(t - now), unit="ps")


async def nth(lst, n, T, limit_bits=2000):
    """Wait until lst has n entries (polled every bit time)."""
    for _ in range(limit_bits):
        if len(lst) >= n:
            return lst[n - 1]
        await Timer(int(T), unit="ps")
    raise AssertionError(f"only {len(lst)} of {n} chip frames")


async def acker(b, plan, log):
    """A receiver for every chip frame: ACKs attempt k when plan.get(k)."""
    k = 0
    while True:
        k += 1
        ack = plan.get(k, False)
        f = await model_rx(b, ack=ack, tail=ack)
        log.append((k, ack, f["crc_ok"]))
        await bus_quiet(b, 6)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_can_fc_ack_errors(dut):
    """No receiver acknowledges: ACK errors, TEC 8, 16, .. 128 (the 16th error still with
    an active flag, rule 9), then error passive with passive flags and TEC staying at 128
    (rule 3 exception 1). Suspend transmission: 8 more bits between attempts. Then a
    receiver ACKs: TEC 127, error active (rules 7, 11); the next ACK error is signalled
    with an active flag again and makes TEC 135, error passive."""
    b = CanBench(dut)
    await b.start()
    nw = await b.load(RATES[250])
    dut._log.info(f"CANFC firmware {nw} words")
    T = b.T
    plan, log = {21: True, 23: True}, []
    cocotb.start_soon(acker(b, plan, log))
    m = Confinement()
    fl = frame_fields(0x123, [0xA5])
    bits, _, _ = frame_bits(fl)
    kinds, sof_t = [], []
    cocotb.start_soon(sof_watch(b, sof_t))
    b.send(request(0x123, [0xA5]))
    for k in range(1, 24):
        if k == 22:
            await b.wait_records(21, timeout_us=4000)
            b.send(request(0x123, [0xA5]))
        t_sof = await nth(sof_t, k, T)
        # counts after this attempt's ACK slot, flag and 3 more bits; the next attempt
        # reaches its ACK slot more than 60 bits later
        await at(t_sof + (len(bits) + 2 + 9) * T)
        if plan.get(k):
            kinds.append(None)
            m.tx_ok()
        else:
            kinds.append(m.flag())
            # alone on the bus: no dominant bit while a passive flag is sent
            m.tx_error(ack_error=True, passive_flag=m.flag() == "passive")
        c = await counts(b)
        dut._log.info(f"CANFC ACK attempt {k}: chip TEC {c[0]} REC {c[1]} state {c[2]}, "
                      f"rules TEC {m.tec} state {m.state}, flag {kinds[-1]}")
        check(c, m, f"attempt {k}")
    await b.idle_bits(30)
    sts = [r[2] for r in b.records()]
    want = [0x81 if plan.get(k) else 0x86 for k in range(1, 24)]
    assert sts == want, f"records {[hex(x) for x in sts]}"
    s = sofs(b)
    assert len(s) >= 23, f"{len(s)} SOFs"
    s = s[:24]
    gaps, starts_ack = [], []
    for k in range(1, 23):
        t_slot_end = s[k - 1] + (len(bits) + 2) * T
        fl_ = flags_between(b, s[k - 1], s[k])
        kind = kinds[k - 1]
        if kind == "active":
            assert len(fl_) == 1, f"attempt {k}: active flag expected, chip low stretches {fl_}"
            start = (fl_[0][0] - t_slot_end) / T   # both are chip TXD edges
            starts_ack.append(start)
            # spec: from the next bit (the ACK delimiter). can_gen.pe starts its ACK error
            # flag 6 ticks early, at the end of the ACK slot (docs/can.md, measured)
            assert -0.1 <= start < 1, f"attempt {k}: flag starts {start:.2f} bits after the ACK slot"
        elif kind == "passive":
            assert not fl_, f"attempt {k}: passive flag expected, chip drove {fl_}"
        if kind:
            gaps.append((k, kind, (s[k] - t_slot_end) / T))
    for k, kind, g in gaps:
        # the transmitter state after this error decides the suspend (passive from TEC 128)
        passive_after = k >= 16 and k != 21
        lo = 25 if passive_after else 17
        assert lo <= g <= lo + 2, f"attempt {k}: next SOF {g:.2f} bits after the ACK slot, want {lo}"
    act = [g for k, kd, g in gaps if k < 16]
    pas = [g for k, kd, g in gaps if 16 <= k <= 20]
    dut._log.info(f"CANFC ACK error flag start vs the ACK slot end: {min(starts_ack):+.2f}.."
                  f"{max(starts_ack):+.2f} bits")
    dut._log.info(f"CANFC ACK gaps after the ACK slot (bits): active {min(act):.2f}..{max(act):.2f}, "
                  f"passive {min(pas):.2f}..{max(pas):.2f}")
    assert min(pas) - max(act) >= 7.5, "suspend transmission (8 bits) missing"
    assert kinds[:16] == ["active"] * 16 and kinds[16:20] == ["passive"] * 4
    assert kinds[21] == "active"


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_can_fc_bus_off(dut):
    """A model forces one recessive data bit of every chip frame dominant: bit errors,
    TEC + 8 each, active flags up to TEC 128, passive flags after, bus off at 256 (32nd
    error). While bus off the chip neither ACKs a frame of another node nor drives TXD;
    it sends again only after 128 sequences of 11 recessive bits (counted from the bus by
    the test), with both counts 0."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    T = b.T
    bus = []

    async def rec_bus():
        while True:
            await Edge(dut.p1)
            bus.append((get_sim_time("ps"), int(dut.p1.value)))

    cocotb.start_soon(rec_bus())
    fl = frame_fields(0x2F0, [0xFF, 0x00])
    rbits, _, _ = frame_bits(fl)
    idx = next(j for j in range(24, len(rbits)) if rbits[j] == 1)
    starts = []

    async def corrupt(n):
        # a chip SOF: a TXD fall after 10 recessive bits (rises taken from the bench's
        # record of every TXD edge, so none is missed while this task waits)
        while len(starts) < n:
            await FallingEdge(dut.p0)
            t0 = get_sim_time("ps")
            rises = [t for t, v in b.p0_edges if v == 1 and t < t0]
            if rises and t0 - rises[-1] < 10 * T:
                continue
            starts.append(t0)
            await Timer(int(t0 + (idx + 0.1) * T - get_sim_time("ps")), unit="ps")
            b.drive(0)
            await Timer(int(0.8 * T), unit="ps")
            b.drive(1)

    cr = cocotb.start_soon(corrupt(32))
    m = Confinement()
    kinds = []
    b.send(request(0x2F0, [0xFF, 0x00]))
    for k in range(1, 33):
        t_sof = await nth(starts, k, T)
        # counts after the error flag (bits idx + 1 .. idx + 6) and 3 more bits; the next
        # attempt is corrupted at least 11 + idx bits later
        await at(t_sof + (idx + 10) * T)
        kinds.append(m.flag())
        m.tx_error()
        c = await counts(b)
        dut._log.info(f"CANFC bit error {k}: chip TEC {c[0]} REC {c[1]} state {c[2]}, rules TEC "
                      f"{m.tec} state {m.state}, flag {kinds[-1]}")
        check(c, m, f"bit error {k}")
    await cr
    recs = await b.wait_records(32, timeout_us=2000)
    assert [r[2] for r in recs[:32]] == [0x85] * 32, f"records {[hex(r[2]) for r in recs]}"
    assert m.state == BUS_OFF
    t_ref = starts[31] + (idx + 7) * T       # end of the 32nd (passive) error flag
    # a frame of another node while the chip is bus off: no ACK, no flag
    await Timer(int(t_ref + 300 * T - get_sim_time("ps")), unit="ps")
    mb, _, _ = frame_bits(frame_fields(0x055, [0x12]))
    acked, _, _, _ = await model_tx(b, mb)
    assert not acked, "bus off chip acknowledged a frame"
    c = await counts(b)
    assert c[2] == BUS_OFF, f"state {c[2]} while bus off"
    t_last = get_sim_time("ps")
    rx = cocotb.start_soon(model_rx(b, ack=True))
    f = await rx
    n0 = 32
    recs = await b.wait_records(n0 + 1, timeout_us=1000)
    assert recs[n0][2] == 0x81 and f["crc_ok"]
    m.recover()
    m.tx_ok()
    await Timer(3 * T, unit="ps")
    check(await counts(b), m, "after the recovery")
    # rule 12 from the recorded bus: sample every bit from t_ref
    sof = [t for t in sofs(b, t_ref)][0]
    drives = [t for t, v in b.p0_edges if t_ref - 6 * T < t < sof]
    assert not drives, f"chip drove TXD while bus off: {drives[:4]}"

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
    t128 = t - T / 2                          # end of the bit that completed the 128th
    d = (sof - t128) / T
    dut._log.info(f"CANFC bus off: chip SOF {(sof - t_ref) / T:.2f} bits after the flag, the 128th "
                  f"sequence of 11 recessive bits ends at {(t128 - t_ref) / T:.2f} (SOF {d:+.2f} bits); "
                  f"the other node's frame ended {(t_last - t_ref) / T:.1f} bits after the flag")
    assert -1 <= d <= 3, f"recovery {d:+.2f} bits from the 128th sequence"
    for k in range(1, 33):
        fl_ = flags_between(b, starts[k - 1], starts[k] if k < 32 else t_ref + T)
        assert (len(fl_) == 1) == (kinds[k - 1] == "active"), f"bit error {k}: flag {kinds[k - 1]}, chip {fl_}"
    assert kinds[:16] == ["active"] * 16 and kinds[16:] == ["passive"] * 16


async def send_ext(b, prefix, ext_bits):
    """Model drives prefix bits, then dominant for ext_bits bit times. Returns (t0, release)."""
    T = b.T
    t0 = get_sim_time("ps")
    for i, v in enumerate(prefix):
        await Timer(int(t0 + i * T - get_sim_time("ps")) or 1, unit="ps")
        b.drive(v)
    await Timer(int(t0 + len(prefix) * T - get_sim_time("ps")), unit="ps")
    b.drive(0)
    t_rel = t0 + (len(prefix) + ext_bits) * T
    await Timer(int(t_rel - get_sim_time("ps")), unit="ps")
    b.drive(1)
    return t0, t_rel


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_can_fc_receive_errors(dut):
    """The chip receives: CRC errors (REC + 1, rule 1); a stuff error in the data field
    with the bus held dominant after the chip's flag for 0, 2 or 10 sampled bits (+ 1;
    + 8 for a dominant first bit after the flag, rule 2; + 8 more at the 8th, rule 6);
    error passive at 128 with the active flag for that error (rule 9), passive flags
    after; a good frame sets REC back to 119..127 (rule 8, the chip uses 127), error
    active (rule 11), the next good frame takes one off."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[250])
    T = b.T
    m = Confinement()
    fl = frame_fields(0x3C5, [0x11, 0x22])
    good, _, _ = frame_bits(fl)
    bad, _, _ = frame_bits(fl, bad_crc=True)
    k = max(j for j in range(20, len(good) - 20) if good[j - 1] == 1)
    prefix = good[:k]
    nrec = 0

    async def one(name, kind, ext=None):
        nonlocal nrec
        flag = m.flag()
        t_a = get_sim_time("ps")
        if kind == "crc":
            acked, t_slot, _, _ = await model_tx(b, bad)
            assert not acked
            t0 = t_slot - (len(bad) + 1) * T
            status, n_dom = 0x03, 0
        elif kind == "good":
            acked, _, _, _ = await model_tx(b, good)
            assert acked, f"{name}: no ACK"
            status = 0x01
        else:
            t0, t_rel = await send_ext(b, prefix, ext)
            status = 0x02
            # spec position: stuff error at the 6th dominant bit (k + 5), flag bits k + 6 ..
            # k + 11, then the bits sampled at k + 12 + SP, k + 13 + SP, ...
            t_s = t0 + (k + 12 + SP) * T
            n_dom = 0
            while t_s < t_rel:
                n_dom += 1
                t_s += T
            gap = min(abs((t_rel - (t0 + (k + 12 + SP + j) * T)) / T) for j in range(30))
            assert gap > 0.2, f"{name}: release {gap:.2f} bits from a sample point"
        await b.idle_bits(25)
        recs = await b.wait_records(nrec + 1, timeout_us=2000)
        st = recs[nrec][2]
        nrec += 1
        assert st == status, f"{name}: status {st:#04x}, want {status:#04x}"
        t_b = get_sim_time("ps")
        fls = flags_between(b, t_a, t_b)
        if kind == "good":
            m.rx_ok()
        else:
            m.rx_error()
            m.after_flag(False, n_dom)
            if flag == "active":
                assert len(fls) >= 1, f"{name}: active flag expected"
                if kind == "ext":
                    s = (fls[0][0] + LOOP_NS * 1000 - t0) / T - (k + 6)
                    assert 0 <= s < 0.5, f"{name}: flag starts {s:.2f} bits into bit k + 6"
            else:
                assert not fls, f"{name}: passive flag expected, chip drove {fls}"
        c = await counts(b)
        if m.rec_range:
            m.adopt_rec(c[1])
        dut._log.info(f"CANFC {name}: status {st:#04x}, flag {flag if kind != 'good' else '-'}, "
                      f"chip TEC {c[0]} REC {c[1]} state {c[2]}, rules REC {m.rec} state {m.state}")
        check(c, m, name)

    for i in range(3):
        await one(f"CRC error {i + 1}", "crc")
    await one("stuff error, bus dominant 11.5 bits", "ext", 11.5)
    await one("stuff error, bus dominant 14.5 bits", "ext", 14.5)
    for i in range(7):
        await one(f"stuff error, bus dominant 22.5 bits ({i + 1})", "ext", 22.5)
    assert m.state == PASSIVE
    await one("stuff error while passive, bus dominant 22.5 bits", "ext", 22.5)
    await one("CRC error while passive", "crc")
    await one("good frame while passive", "good")
    assert m.state == ACTIVE
    await one("good frame", "good")
