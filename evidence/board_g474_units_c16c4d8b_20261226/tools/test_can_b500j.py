# 보드 500 kbit/s CAN 정지(KD240 496,031 bit/s, SP 0.714)를 시뮬레이션으로 재현하는 can_gen 시험
"""can_gen.pe at 500 kbit/s against a node whose bit is 0.8 % longer (the KD240's
xilinx_can at 31.25 MHz gives 496,031 bit/s, sample point 0.714), and host transmit
requests that arrive while the chip receives, as on the board run of 2026-11-18 where
the chip stopped taking host bytes and stopped acknowledging after 20 sent frames.

Each case checks that the chip records and acknowledges the node's frames, that the host
bytes keep draining (the input FIFO is four bytes deep, a request twelve), and that the
requested frame then goes out and is acknowledged.
"""
import os
import sys

import cocotb
from cocotb.triggers import SimTimeoutError, Timer, with_timeout
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test import Bench  # noqa: E402
from test_can_gen import (CanBench, RATES, bus_quiet, check_record, fields_of,  # noqa: E402
                          frame_bits, model_rx, model_tx, record_bits, request)

KD_RATE = 2.0 / 2.016 - 1      # node bit 2.016 us against the chip's 2.000 us
KD_SP = 0.714


def kd_frame(k):
    return dict(ident=0x320 + k, data=[(0x30 + k) & 0xFF, (0xCF - k) & 0xFF])


def chip_frame(k):
    """The board's frames: standard 0x100 + k for even k, extended 0x10000000 + k for odd."""
    data = [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, (0xEF - k) & 0xFF]
    if k & 1:
        return dict(ident=0x10000000 + k, data=data, ide=1)
    return dict(ident=0x100 + k, data=data, ide=0)


async def drained(b, timeout_us):
    """Wait until every queued host byte went into the chip's input FIFO."""
    deadline = get_sim_time("us") + timeout_us
    while b.outq:
        if get_sim_time("us") > deadline:
            return False
        await Timer(10, unit="us")
    return True


TXREQ_ADDR, OVR_ADDR = 18, 23
LONGEST_FRAME_BITS = 160        # extended, 8 data bytes, worst stuffing, tail and intermission


async def own_done(b, i_from, ovr0):
    """The host rule for the end of an own frame (docs/can.md, Requests): wait for the 0x81
    record up to twice the longest frame; without it, read TXREQ and OVR: TXREQ = 0 with OVR
    above the value read before the request means acknowledged, record dropped. Returns
    ("record", the record) or ("TXREQ 0, OVR a -> b", None)."""
    deadline = get_sim_time("ps") + 2 * LONGEST_FRAME_BITS * b.T
    while get_sim_time("ps") < deadline:
        for r in b.records()[i_from:]:
            if r[2] == 0x81:
                return "record", r
        await Timer(20, unit="us")
    txreq = (await b.xfer([0x13, TXREQ_ADDR, 0]))[2]
    ovr = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
    assert txreq == 0 and ovr > ovr0, f"no 0x81 record, TXREQ {txreq}, OVR {ovr0} -> {ovr}"
    return f"TXREQ 0, OVR {ovr0} -> {ovr}", None


async def node_frame(b, k):
    """The node sends frame k at the KD240's bit time; returns (acked, record)."""
    fl = fields_of(kd_frame(k))
    bits, crc, _ = frame_bits(fl)
    n0 = len(b.records())
    acked, _, _, lost = await with_timeout(model_tx(b, bits, rate=KD_RATE, sp=KD_SP), 3, "ms")
    assert lost is None, f"node lost arbitration at bit {lost}"
    rec = (await b.wait_records(n0 + 1, timeout_us=2000))[n0]
    check_record(rec, 0x01, fl, crc)
    return acked, rec


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_b500_rx_kd_rate(dut):
    """50 frames from the node at the KD240's rate and sample point: each recorded, each ACKed."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    nack = 0
    for k in range(50):
        acked, _ = await node_frame(b, k)
        nack += not acked
        await b.idle_bits(4)
    dut._log.info(f"B500 rx at {KD_RATE * 100:+.2f} %, SP {KD_SP}: 50 frames recorded, {50 - nack} ACKed")
    assert nack == 0
    assert not await b.late()


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_b500_host_during_rx(dut):
    """The board sequence: 20 frames out, then node frames with a host request pushed at a
    different point of each (bits after the node's SOF); the request must drain and its
    frame go out after the node's frame."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    for k in range(20):
        kw = chip_frame(k)
        fl = fields_of(kw)
        _, crc, _ = frame_bits(fl)
        n0 = len(b.records())
        rx = cocotb.start_soon(model_rx(b, ack=True))
        b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
        f = await with_timeout(rx, 3, "ms")
        rec = (await b.wait_records(n0 + 1))[n0]
        check_record(rec, 0x81, fl, crc)
        assert f["crc_ok"]
    dut._log.info("B500 20 frames out, all acknowledged")
    Tm = b.T / (1 + KD_RATE)
    results = []
    for j, off in enumerate((0.5, 1, 2, 5, 10, 20, 30, 40, 50, 60, 70, 80)):
        kw = chip_frame(20 + j)
        fl = fields_of(kw)
        _, crc, _ = frame_bits(fl)
        ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
        n0 = len(b.records())
        t0 = get_sim_time("ps")

        async def push(t=t0 + int(off * Tm), kw=kw):
            await Timer(int(t - get_sim_time("ps")), unit="ps")
            b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))

        cocotb.start_soon(push())
        nfl = fields_of(kd_frame(j))
        nbits, ncrc, _ = frame_bits(nfl)
        acked, _, _, lost = await with_timeout(model_tx(b, nbits, rate=KD_RATE, sp=KD_SP), 3, "ms")
        assert lost is None, f"node lost arbitration at bit {lost}"
        # the chip may start 3 bits after the node's EOF: listen before waiting for records
        rx = cocotb.start_soon(model_rx(b, ack=True))
        check_record((await b.wait_records(n0 + 1, timeout_us=2000))[n0], 0x01, nfl, ncrc)
        ok_drain = await drained(b, 400)
        f = await with_timeout(rx, 3, "ms")
        how, recs = await own_done(b, n0 + 1, ovr0)
        st = [hex(r[2]) for r in b.records()[n0:]]
        results.append((off, acked, ok_drain, f["crc_ok"], how))
        dut._log.info(f"B500 request at {off} node bits: node ACKed {acked}, host bytes drained {ok_drain}, "
                      f"chip frame crc ok {f['crc_ok']}, records {st}, own frame done by {how}")
        assert acked and ok_drain and f["crc_ok"]
        if how == "record":
            check_record(recs, 0x81, fl, crc)
        await b.idle_bits(4)
    dropped = [off for off, _, _, _, how in results if how != "record"]
    dut._log.info(f"B500 own frames acknowledged with the record dropped (host rule): at {dropped} node bits")
    assert not await b.late()


@cocotb.test(timeout_time=80, timeout_unit="ms")
async def test_b500_error_then_host(dut):
    """After an error frame at 500 kbit/s (a stuff error in a node frame, then a bit error
    in an own frame), the chip still takes a host request and sends its frame."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    T = b.T
    # stuff error in a node frame sent at the KD240's rate
    fl = fields_of(kd_frame(0))
    good, _, _ = frame_bits(fl)
    i = next(j for j in range(1, len(good) - 6) if good[j:j + 5] == [good[j]] * 5)
    n0 = len(b.records())
    await with_timeout(model_tx(b, good, rate=KD_RATE, sp=KD_SP, force=(i + 5, good[i]), tail=False), 3, "ms")
    await b.idle_bits(25)
    rec = (await b.wait_records(n0 + 1))[n0]
    st, _ = record_bits(rec)
    dut._log.info(f"B500 stuff error: record {st:#04x}")
    kw = chip_frame(1)
    cfl = fields_of(kw)
    _, crc, _ = frame_bits(cfl)
    n0 = len(b.records())
    rx = cocotb.start_soon(model_rx(b, ack=True))
    b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
    ok_drain = await drained(b, 400)
    f = await with_timeout(rx, 3, "ms")
    recs = await b.wait_records(n0 + 1)
    dut._log.info(f"B500 after stuff error: host bytes drained {ok_drain}, chip frame crc ok {f['crc_ok']}, "
                  f"record {recs[n0][2]:#04x}")
    assert st == 0x02 and ok_drain and f["crc_ok"]
    check_record(recs[n0], 0x81, cfl, crc)
    await b.idle_bits(10)
    # bit error of an own frame: the node forces one recessive data bit dominant
    kw = dict(ident=0x2F0, data=[0xFF, 0x00])
    rbits, rcrc, _ = frame_bits(fields_of(kw))
    idx = next(j for j in range(24, len(rbits)) if rbits[j] == 1)
    n0 = len(b.records())

    async def corrupt():
        from cocotb.triggers import FallingEdge
        await FallingEdge(b.dut.p0)
        t0 = get_sim_time("ps")
        await Timer(int(t0 + (idx + 0.1) * T - get_sim_time("ps")), unit="ps")
        b.drive(0)
        await Timer(int(0.8 * T), unit="ps")
        b.drive(1)

    c = cocotb.start_soon(corrupt())
    b.send(request(kw["ident"], kw["data"]))
    await c
    await bus_quiet(b, 6)
    f = await with_timeout(model_rx(b, ack=True), 3, "ms")
    recs = await b.wait_records(n0 + 2)
    dut._log.info(f"B500 bit error: records {[hex(r[2]) for r in recs[n0:]]}, retry crc ok {f['crc_ok']}")
    assert recs[n0][2] == 0x85 and f["crc_ok"]
    check_record(recs[n0 + 1], 0x81, fields_of(kw), rcrc)
    # and one more host request after it
    kw = chip_frame(2)
    cfl = fields_of(kw)
    _, crc, _ = frame_bits(cfl)
    n0 = len(b.records())
    rx = cocotb.start_soon(model_rx(b, ack=True))
    b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
    ok_drain = await drained(b, 400)
    f = await with_timeout(rx, 3, "ms")
    recs = await b.wait_records(n0 + 1)
    dut._log.info(f"B500 after bit error: host bytes drained {ok_drain}, record {recs[n0][2]:#04x}")
    assert ok_drain and f["crc_ok"]
    check_record(recs[n0], 0x81, cfl, crc)
    dut._log.info(f"B500 late flag {await b.late()}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_b500_ack_grid(dut):
    """The chip's ACK on the bus against the node's bit grid: start and end in node bits from
    the node's ACK slot start, and whether it covers a sample point of 0.714 (the KD240) and
    0.75 (the bench's model). Node rates: the KD240's -0.79 %, 0 and +0.79 %. Every ACK
    must cover 0.714 and end before the node samples its ACK delimiter (1.714); with the
    bus reaching the chip's RXD at once (CAN_RXD_NS 0, the default) it must also start
    within 0.15 node bits after the slot start (can_gen.pe drives it from the slot start,
    rcd). CAN_RXD_NS = 120 or 240 delays only the chip's RXD."""
    from test_can_gen import LOOP_NS, RXD_NS
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    tick_ps = b.T / 50
    worst = {}
    for rate in (KD_RATE, 0.0, -KD_RATE):
        for k in range(6):
            fl = fields_of(kd_frame(k))
            bits, crc, _ = frame_bits(fl)
            n0 = len(b.records())
            b.p0_edges.clear()
            acked, t_slot, Tm, _ = await with_timeout(model_tx(b, bits, rate=rate, sp=KD_SP), 3, "ms")
            rec = (await b.wait_records(n0 + 1, timeout_us=2000))[n0]
            check_record(rec, 0x01, fl, crc)
            fall = [t for t, v in b.p0_edges if v == 0 and t_slot - Tm < t < t_slot + Tm]
            assert fall, f"rate {rate:+.4f} frame {k}: no ACK from the chip"
            tf = fall[0]
            tr = [t for t, v in b.p0_edges if v == 1 and t > tf][0]
            d = LOOP_NS * 1000
            s, e = (tf + d - t_slot) / Tm, (tr + d - t_slot) / Tm
            dut._log.info(f"B500 ACK node rate {rate * 100:+.2f} % frame {k}: bus low {s:.3f} .. {e:.3f} node bits "
                          f"from the slot start ({(tf + d - t_slot) / tick_ps:.1f} .. {(tr + d - t_slot) / tick_ps:.1f} "
                          f"chip ticks), model saw ACK {acked}")
            w = worst.setdefault(rate, [0, 9, 9, 0])
            w[0], w[1], w[2], w[3] = max(w[0], s), min(w[1], e), min(w[2], s), max(w[3], e)
            await b.idle_bits(4)
    for rate, (s, e, s0, e1) in worst.items():
        dut._log.info(f"B500 ACK RXD delay {RXD_NS} ns, node rate {rate * 100:+.2f} %: start {s0:.3f} .. {s:.3f}, "
                      f"end {e:.3f} .. {e1:.3f} node bits; covers SP 0.714 {s < KD_SP < e}, SP 0.75 {s < 0.75 < e}")
    assert all(s < KD_SP < e for s, e, _, _ in worst.values()), "the ACK misses a 0.714 sample point"
    assert all(e1 < 1 + KD_SP for _, _, _, e1 in worst.values()), "the ACK covers the ACK delimiter's sample"
    if not RXD_NS:
        assert all(0 <= s0 and s <= 0.15 for s, _, s0, _ in worst.values()), \
            "the ACK does not start within 0.15 node bits after the slot start"


def _pcs(st):
    """pc0, pc1 of core 0 from a STATUS answer (st[k + 1] = byte k)."""
    b6 = st[7]
    return (st[2] | (b6 & 1) << 8 | ((b6 >> 2) & 1) << 9,
            st[3] | ((b6 >> 1) & 1) << 8 | ((b6 >> 3) & 1) << 9)


@cocotb.test(timeout_time=120, timeout_unit="ms")
async def test_b500_hang_probe(dut):
    """Debug probe of the stall seen in test_b500_host_during_rx at 20 node bits: same
    sequence, then where the two harts are (PCs as labels) and whether the chip still
    answers a node frame."""
    from peasm import assemble
    from test_can_gen import FW
    with open(FW, encoding="utf8") as f:
        _, labels = assemble(f.read())
    byaddr = {}
    for name, a in labels.items():
        byaddr.setdefault(a, name)

    def where(pc):
        best = max((a for a in byaddr if a <= pc), default=0)
        return f"{pc} ({byaddr.get(best, '?')}+{pc - best})"

    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    nout = int(os.environ.get("B500_NOUT", "20"))
    for k in range(nout):
        kw = chip_frame(k)
        rx = cocotb.start_soon(model_rx(b, ack=True))
        b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
        await with_timeout(rx, 3, "ms")
        await b.wait_records(k + 1)
    Tm = b.T / (1 + KD_RATE)
    for j, off in enumerate([float(x) for x in os.environ.get("B500_OFFS", "20").split(",")]):
        kw = chip_frame(nout + j)
        n0 = len(b.records())
        t0 = get_sim_time("ps")

        async def push(t=t0 + int(off * Tm), kw=kw):
            await Timer(int(t - get_sim_time("ps")), unit="ps")
            b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))

        cocotb.start_soon(push())
        nbits, _, _ = frame_bits(fields_of(kd_frame(j)))
        await with_timeout(model_tx(b, nbits, rate=KD_RATE, sp=KD_SP), 3, "ms")
        rx = cocotb.start_soon(model_rx(b, ack=True))
        try:
            f = await with_timeout(rx, 3, "ms")
            got = f"chip frame crc ok {f['crc_ok']}"
        except Exception as e:  # noqa: BLE001
            got = f"no chip frame ({type(e).__name__})"
        await Timer(2000, unit="us")
        st_list = [hex(r[2]) for r in b.records()[n0:]]
        async with b.lock:
            seen = []
            for _ in range(40):
                st = await Bench.xfer(b, [0x03] + [0] * 8)
                seen.append(_pcs(st))
                await Timer(3, unit="us")
            ovr = (await Bench.xfer(b, [0x13, 23, 0]))[2]
            txreq = (await Bench.xfer(b, [0x13, 18, 0]))[2]
        p0 = sorted({where(a) for a, _ in seen})
        p1 = sorted({where(c) for _, c in seen})
        dut._log.info(f"B500 probe at {off} node bits: {got}; records since {st_list}; "
                      f"outq {len(b.outq)} bytes; OVR {ovr}, TXREQ {txreq}; hart0 PCs {p0[:6]}; hart1 PCs {p1[:6]}")
        if len(st_list) < 2:
            # does the chip still answer the bus?
            nb, _, _ = frame_bits(fields_of(kd_frame(40)))
            acked, _, _, _ = await with_timeout(model_tx(b, nb, rate=KD_RATE, sp=KD_SP), 3, "ms")
            await Timer(2000, unit="us")
            dut._log.info(f"B500 probe after the stall: node frame ACKed {acked}, records "
                          f"{[hex(r[2]) for r in b.records()[n0:]]}")
            break
        await b.idle_bits(4)


@cocotb.test(timeout_time=150, timeout_unit="ms")
async def test_b500_arb_loss(dut):
    """The board stall of 2026-11-18 with both directions at 500 kbit/s: the chip and the node
    (the KD240's bit time and sample point) start at the same SOF, the chip loses the
    arbitration, must receive and ACK the node's frame (record 0x21), send its own frame by
    itself afterwards, and then take the next host request. Cases: the board's (extended
    0x10000015, base ID 0x400, against standard 0x320), standard 0x400 against 0x320, and
    one after 21 frames sent first, as on the board."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    nout = int(os.environ.get("B500_NOUT", "21"))
    for k in range(nout):
        kw = chip_frame(k)
        ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
        n0 = len(b.records())
        rx = cocotb.start_soon(model_rx(b, ack=True))
        b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
        await with_timeout(rx, 3, "ms")
        await own_done(b, n0, ovr0)
    dut._log.info(f"B500 arb: {nout} frames out")
    cases = [("ext 0x10000015 (base 0x400) vs node std 0x320",
              dict(ident=0x10000015, ide=1, data=[0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xDA]),
              dict(ident=0x320, data=[0x30, 0xCF])),
             ("std 0x400 vs node std 0x320", dict(ident=0x400, data=[0x11, 0x22]),
              dict(ident=0x321, data=[0x31, 0xCE])),
             ("ext 0x10000017 again", dict(ident=0x10000017, ide=1, data=[0x55]),
              dict(ident=0x322, data=[0x32, 0xCD]))]
    for name, mine, other in cases:
        ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
        n0 = len(b.records())
        ob = fields_of(other)
        bits, ocrc, _ = frame_bits(ob)
        mt = cocotb.start_soon(model_tx(b, bits, rate=KD_RATE, sp=KD_SP, start_on_chip_sof=True))
        b.send(request(mine["ident"], mine.get("data", ()), mine.get("ide", 0)))
        acked, _, _, lost = await with_timeout(mt, 3, "ms")
        rx = cocotb.start_soon(model_rx(b, ack=True))
        try:
            rec_node = (await b.wait_records(n0 + 1, timeout_us=2000))[n0]
            node_st = hex(rec_node[2])
        except AssertionError:
            node_st = "none"
        try:
            f = await with_timeout(rx, 3, "ms")
            own = f"chip frame id {f.get('id', 0):#x} crc ok {f['crc_ok']}"
        except Exception as e:  # noqa: BLE001
            own = f"no chip frame ({type(e).__name__})"
        try:
            how, _ = await own_done(b, n0 + 1, ovr0)
        except AssertionError as e:
            how = f"not done: {str(e)[:80]}"
        dut._log.info(f"B500 arb {name}: node ACKed {acked}, node lost {lost}, node record {node_st}, "
                      f"{own}, own frame done by {how}, outq {len(b.outq)}")
        assert acked and lost is None, f"{name}: node ACK {acked} lost {lost}"
        assert node_st == "0x21", f"{name}: node frame record {node_st}"
        assert own.endswith("True") and not how.startswith("not done"), f"{name}: {own}, {how}"
        await b.idle_bits(6)
    # and a plain request after the three
    kw = chip_frame(40)
    ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
    n0 = len(b.records())
    rx = cocotb.start_soon(model_rx(b, ack=True))
    b.send(request(kw["ident"], kw["data"], kw.get("ide", 0)))
    f = await with_timeout(rx, 3, "ms")
    how, _ = await own_done(b, n0, ovr0)
    dut._log.info(f"B500 arb: request after the cases done by {how}, crc ok {f['crc_ok']}")
    assert f["crc_ok"]


async def host_write_like_pehost(b, data, drain, polls=200, gap_us=2):
    """host/pehost/chip.py Chip.fifo_write against the chip: one thread owns the host link,
    so while it writes nothing else reads the output FIFO (b.lock is held for the whole
    write). It writes as many bytes as the input FIFO has room for and polls STATUS
    otherwise. drain=True is the proposed fix: while the input FIFO is full, read what the
    output FIFO holds into the record buffer. Returns (bytes written, polls used)."""
    data = list(data)
    i, used = 0, 0
    async with b.lock:
        while i < len(data):
            st = await Bench.xfer(b, [0x03, 0, 0, 0, 0])
            c = st[4]
            room = 4 - ((c >> 4) & 7)
            if room > 0:
                chunk = data[i:i + room]
                await Bench.xfer(b, [0x20] + chunk)
                i += len(chunk)
                continue
            if drain and c & 7:
                b.got += (await Bench.xfer(b, [0x21] + [0] * (c & 7)))[1:]
            used += 1
            if used > polls:
                return i, used
            await Timer(gap_us, unit="us")
    return i, used


@cocotb.test(timeout_time=120, timeout_unit="ms")
async def test_b500_host_deadlock(dut):
    """The board stall with both directions at 500 kbit/s, on the host side: a node frame
    ends, hart 0 starts sending its 18-byte record through the 4-byte output FIFO, and the
    host starts writing a 14-byte request at that moment. With pehost's fifo_write (no
    reading while it waits for room) both wait for each other; with the fix (drain while
    waiting) the request goes in and its frame goes out. Each case at several points after
    the node's EOF.

    B500_DRAIN selects the host: 1 (default) the fixed host, every case must write its
    request and get its frame out (on the bus, acknowledged, TXREQ 0); 0 the plain pehost
    write, a control that must stall at least once (the bench still reproduces the board
    stall). Run each in its own simulation: a stalled plain host leaves the chip's input
    FIFO full and its records half read, which the next case would inherit."""
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    req = request(0x10000015, [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xDA], 1)
    res = {}
    for drain in [bool(int(x)) for x in os.environ.get("B500_DRAIN", "1").split(",")]:
        for j, after_us in enumerate((0, 2, 5, 10)):
            nbits, _, _ = frame_bits(fields_of(kd_frame(j + (10 if drain else 0))))
            await with_timeout(model_tx(b, nbits, rate=KD_RATE, sp=KD_SP), 3, "ms")
            if after_us:
                await Timer(after_us, unit="us")
            ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
            n0 = len(b.records())
            rx = cocotb.start_soon(model_rx(b, ack=True))
            wrote, used = await host_write_like_pehost(b, req, drain)
            stuck = wrote < len(req)
            dut._log.info(f"B500 deadlock drain {drain}, {after_us} us after EOF: {wrote} of {len(req)} "
                          f"bytes written, {used} polls{' -> STUCK' if stuck else ''}")
            if stuck:
                # what the board host saw; then the normal host task (which drains) frees it
                b.outq += req[wrote:]
            try:
                f = await with_timeout(rx, 20, "ms")
                if drain:
                    # The bench's own host task may have read STATUS just before this writer
                    # took the link and then reads that many bytes from an output FIFO this
                    # writer already emptied (two zero bytes), so the record stream loses its
                    # 18-byte alignment; pehost is one thread and has no such race. Judge the
                    # request by the frame on the bus and TXREQ instead of the 0x81 record.
                    await b.idle_bits(30)
                    txreq = (await b.xfer([0x13, TXREQ_ADDR, 0]))[2]
                    assert f["crc_ok"] and txreq == 0, f"frame crc {f['crc_ok']}, TXREQ {txreq}"
                    how = "frame on the bus acknowledged, TXREQ 0"
                else:
                    how, _ = await own_done(b, n0, ovr0)
            except (SimTimeoutError, AssertionError) as e:
                f, how = {"crc_ok": None}, f"not done after release ({type(e).__name__}: {str(e)[:160]})"
                dut._log.info(f"B500 deadlock records since: {[hex(r[2]) for r in b.records()[n0:]]}, "
                              f"got {len(b.got)} bytes ({len(b.got) % 18} past a record boundary), "
                              f"last bytes {[hex(x) for x in b.got[-20:]]}")
                rx.cancel()
            res[(drain, after_us)] = (wrote, used, stuck, f["crc_ok"] is True and not how.startswith("not done"))
            dut._log.info(f"B500 deadlock drain {drain}, request {after_us} us after the node's EOF: "
                          f"{wrote} of {len(req)} bytes written, {used} polls, "
                          f"{'STUCK (input FIFO stays full)' if stuck else 'written'}; then chip frame crc ok "
                          f"{f['crc_ok']}, own frame done by {how}")
            await b.idle_bits(6)
    stuck_plain = [a for (d, a), (_, _, s, _) in res.items() if not d and s]
    stuck_fixed = [a for (d, a), (_, _, s, _) in res.items() if d and s]
    undone_fixed = [a for (d, a), (_, _, _, ok) in res.items() if d and not ok]
    dut._log.info(f"B500 deadlock: pehost fifo_write stuck at {stuck_plain} us after EOF; with drain stuck at "
                  f"{stuck_fixed}, frame not out at {undone_fixed}")
    assert not stuck_fixed, "the drain fix still deadlocks"
    assert not undone_fixed, f"with drain the request's frame did not go out at {undone_fixed} us after EOF"
    if any(not d for d, _ in res):
        assert stuck_plain, "the plain pehost write never stalled: the bench no longer reproduces the board stall"


@cocotb.test(timeout_time=1500, timeout_unit="ms")
async def test_b500_sof_race(dut):
    """A node SOF at every phase of the chip's bus idle, and against the chip's own SOF, at
    node rates -0.79, 0 and +0.79 % (B500_RATES), node sample point 0.714; CAN_RXD_NS delays
    the chip's RXD. Board run of 2026-11-18: frames of the KD240 recorded with their leading
    identifier bits shifted and a CRC error (0x328 as 0x628).

    Phase sweep: node frames A_k, each starting k ticks (k = 0..63, B500_PHASES) after 6 node
    bits of bus idle behind the previous one, so that A's SOF falls on every tick of the
    chip's idle bit (50 ticks; 62 before the fix). Every A_k must be acknowledged and recorded
    with status 0x01, its identifier and its CRC.

    Race: the chip takes a request (extended, base ID 0x400) while the node sends frame A;
    after A the node sends frame B with its SOF delta ticks (-30..+2, B500_DELTAS) from the
    moment the chip starts its own frame when the node is silent (measured first). A must be
    recorded right (0x01). B must be recorded right, as a frame the chip received from its
    SOF (0x01) or as the winner of an arbitration the chip lost (0x21): which of the two
    depends on whether the chip saw B's SOF before its own, not on delta alone. The chip's
    frame must then go out and be acknowledged (its 0x81 record, or the host rule of
    own_done)."""
    from cocotb.triggers import FallingEdge
    from test_can_gen import RXD_NS, decode_fields
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    tick = b.T / 50
    rates = [float(x) for x in os.environ.get("B500_RATES", f"{KD_RATE},0,{-KD_RATE}").split(",")]
    deltas = [int(x) for x in os.environ.get("B500_DELTAS", ",".join(map(str, range(-30, 3)))).split(",") if x]
    phases = range(int(os.environ.get("B500_PHASES", "64")))
    mine = dict(ident=0x10000015, ide=1, data=[0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xDA])
    req = request(mine["ident"], mine["data"], 1)

    def rid(r):
        st, rb = record_bits(r)
        fd = decode_fields(rb) or {}
        return f"{st:#04x}:{fd.get('id', -1):#x}"

    def find(recs, kw, statuses):
        """The record of frame kw among recs, if one is right: (status, record) or None."""
        fl = fields_of(kw)
        _, crc, _ = frame_bits(fl)
        for r in recs:
            try:
                check_record(r, r[2], fl, crc)
            except AssertionError:
                continue
            if r[2] in statuses:
                return r
        return None

    async def send_node(kw, rate):
        nb, _, _ = frame_bits(fields_of(kw))
        return await with_timeout(model_tx(b, nb, rate=rate, sp=KD_SP), 3, "ms")

    async def frame_a(kw, rate):
        """Node frame A with the chip's request pushed 10 bits into it; returns its end."""
        nb, _, _ = frame_bits(fields_of(kw))
        t = cocotb.start_soon(model_tx(b, nb, rate=rate, sp=KD_SP))
        await Timer(int(10 * b.T), unit="ps")
        b.send(req)
        acked, _, _, _ = await with_timeout(t, 3, "ms")
        return get_sim_time("ps"), acked

    bad = []
    for ri, rate in enumerate(rates):
        rn = f"{rate * 100:+.2f} %"
        tn = b.T / (1 + rate)
        # phase sweep: no request; each A starts 6 node bits + k ticks after the previous one
        await bus_quiet(b, 12)
        n0 = len(b.records())
        sent = []
        t_ref = get_sim_time("ps")
        for k in phases:
            kw = kd_frame(k)
            wait = int(t_ref + 6 * tn + k * tick - get_sim_time("ps"))
            if wait > 0:
                await Timer(wait, unit="ps")
            acked, _, _, lost = await send_node(kw, rate)
            t_ref = get_sim_time("ps")
            sent.append((k, kw, acked, lost))
        try:
            await b.wait_records(n0 + len(sent), timeout_us=3000)
        except AssertionError:
            pass
        recs = b.records()[n0:]
        wrong = []
        for k, kw, acked, lost in sent:
            if not (acked and lost is None and find(recs, kw, (0x01,))):
                wrong.append(k)
        dut._log.info(f"B500 race phases, RXD {RXD_NS} ns, node {rn}: {len(sent)} frames, wrong or not "
                      f"acknowledged at k {wrong}; records not right: "
                      f"{[rid(r) for r in recs if not any(find([r], kw, (0x01,)) for _, kw, _, _ in sent)]}")
        bad += [f"phase {rn} k {k}" for k in wrong]

        # race: calibrate the chip's SOF after A with the node silent
        if not deltas:
            continue
        await bus_quiet(b, 12)
        n0 = len(b.records())
        ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
        t_end, _ = await frame_a(kd_frame(0x40), rate)
        rx = cocotb.start_soon(model_rx(b, ack=True))
        try:
            await with_timeout(FallingEdge(b.dut.p0), 3, "ms")
        except SimTimeoutError:
            bad.append(f"race {rn}: the chip did not send its request")
            rx.cancel()
            continue
        t_c = get_sim_time("ps") - t_end
        await with_timeout(rx, 3, "ms")
        await own_done(b, n0, ovr0)
        await bus_quiet(b, 30)
        dut._log.info(f"B500 race, RXD {RXD_NS} ns, node {rn}: chip SOF {t_c / tick:.1f} ticks after the "
                      f"node's EOF with the node silent")
        for j, d in enumerate(deltas):
            await bus_quiet(b, 12)
            await b.idle_bits(4)
            ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
            n0 = len(b.records())
            ka = kd_frame(0x41 + j)
            kb = kd_frame(0x80 + j)
            t_end, acked_a = await frame_a(ka, rate)
            wait = int(t_c + d * tick - (get_sim_time("ps") - t_end))
            if wait > 0:
                await Timer(wait, unit="ps")
            acked_b, _, _, lost = await send_node(kb, rate)
            rx = cocotb.start_soon(model_rx(b, ack=True))
            try:
                f = await with_timeout(rx, 5, "ms")
                how, _ = await own_done(b, n0, ovr0)
                own = f"chip frame crc ok {f['crc_ok']}, done by {how}"
                own_ok = f["crc_ok"]
            except (SimTimeoutError, AssertionError) as e:
                own, own_ok = f"chip frame not seen or not done ({type(e).__name__})", False
                rx.cancel()
            try:
                await b.wait_records(n0 + 2, timeout_us=2000)
            except AssertionError:
                pass
            recs = b.records()[n0:]
            ra = find(recs, ka, (0x01,))
            rb_ = find(recs, kb, (0x01, 0x21))
            ok = acked_a and acked_b and lost is None and ra is not None and rb_ is not None and own_ok
            dut._log.info(f"B500 race, RXD {RXD_NS} ns, node {rn}, delta {d:+d} ticks: A {ka['ident']:#x} "
                          f"ACKed {acked_a} right {ra is not None}; B {kb['ident']:#x} ACKed {acked_b} lost "
                          f"{lost} right {rb_ is not None}{f' ({rb_[2]:#04x})' if rb_ else ''}; records "
                          f"{[rid(r) for r in recs]}; {own}")
            if not ok:
                bad.append(f"race {rn} delta {d:+d}")
    dut._log.info(f"B500 race, RXD {RXD_NS} ns: failed cases {bad}")
    assert not bad, f"node frames wrong or not acknowledged: {bad}"


class SofWatch:
    """RTL only (reads user_project.pc1, hart 1's PC): at each fall of the chip's RXD pin
    after at least 8 recessive bits, the ticks until hart 1 is at `sof` (None if it drives
    its own SOF or never gets there within 80 instructions)."""

    def __init__(self, b, labels):
        self.b, self.sof, self.pc = b, labels["sof"], b.dut.user_project.pc1
        self.out, self.t_rise = [], 0
        cocotb.start_soon(self._run())

    async def _run(self):
        from cocotb.triggers import Edge
        b = self.b
        while True:
            await Edge(b.dut.p1)
            t = get_sim_time("ps")
            if int(b.dut.p1.value):
                self.t_rise = t
                continue
            if t - self.t_rise < 8 * b.T:
                continue
            got = None
            for _ in range(80):
                await Edge(self.pc)
                if int(self.pc.value) == self.sof:
                    got = (get_sim_time("ps") - t) / (b.T / 50)
                    break
            self.out.append((t, got))


@cocotb.test(timeout_time=600, timeout_unit="ms")
async def test_b500_sof_latency(dut):
    """How late hart 1 takes a node SOF, by the path it is on, at 500 kbit/s with the node
    at -0.79 and +0.79 % (B500_RATES) and sample point 0.714: ticks from the fall of the chip's RXD pin
    to hart 1 at `sof` (RTL only: hart 1's PC). Paths, each node SOF k = 0..63 ticks after a
    fixed time behind the previous frame: bus idle (40 node bits after the previous frame's
    EOF, its record long forwarded); bus idle while hart 0 forwards the previous record to
    the host (6 node bits after the EOF); a request held (the request arrives during node
    frame A, node frame B starts delta = -14..+6 ticks from the chip's own SOF: hart 1 takes
    B's SOF at `sof`, or drives its own SOF first, and then how many ticks after B's SOF on
    the bus its TXD falls). Asserts: on the idle paths at most 5 ticks more than the shortest
    (the 4 instructions between two waits of `idl` and the tick in which RXD is read), and
    the chip's TXD at most 4 ticks after the node's SOF on the bus (the 2 instructions after
    the last wait of `txw` and the pin synchronizer)."""
    from cocotb.triggers import FallingEdge
    from peasm import assemble
    from test_can_gen import FW, LOOP_NS, RXD_NS
    with open(FW, encoding="utf8") as f:
        labels = assemble(f.read())[1]
    b = CanBench(dut)
    await b.start()
    await b.load(RATES[500])
    w = SofWatch(b, labels)
    tick = b.T / 50
    rates = [float(x) for x in os.environ.get("B500_RATES", f"{KD_RATE},{-KD_RATE}").split(",")]
    req = request(0x10000015, [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xDA], 1)
    bad = []

    async def send_node(kw, rate):
        nb, _, _ = frame_bits(fields_of(kw))
        return await with_timeout(model_tx(b, nb, rate=rate, sp=KD_SP), 3, "ms")

    for rate in rates:
        rn = f"{rate * 100:+.2f} %"
        tn = b.T / (1 + rate)
        for path, gap_bits in (("idle", 40), ("forwarding", 6)):
            await bus_quiet(b, 12)
            n0 = len(b.records())
            t_ref = get_sim_time("ps")
            lat = []
            for k in range(64):
                wait = int(t_ref + gap_bits * tn + k * tick - get_sim_time("ps"))
                if wait > 0:
                    await Timer(wait, unit="ps")
                m0 = len(w.out)
                await send_node(kd_frame(k), rate)
                t_ref = get_sim_time("ps")
                if len(w.out) > m0 and w.out[m0][1] is not None:
                    lat.append(w.out[m0][1])
            try:
                await b.wait_records(n0 + 64, timeout_us=5000)   # the host has all records
            except AssertionError:
                pass
            dut._log.info(f"B500 SOF latency, RXD {RXD_NS} ns, node {rn}, {path}: {min(lat):.1f} .. "
                          f"{max(lat):.1f} ticks from RXD to sof over {len(lat)} of 64 phases")
            if len(lat) < 64 or max(lat) > min(lat) + 5:
                bad.append(f"{rn} {path}")
        # request held
        await bus_quiet(b, 30)
        ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
        n0 = len(b.records())
        nb, _, _ = frame_bits(fields_of(kd_frame(0x40)))
        t = cocotb.start_soon(model_tx(b, nb, rate=rate, sp=KD_SP))
        await Timer(int(10 * b.T), unit="ps")
        b.send(req)
        await with_timeout(t, 3, "ms")
        t_end = get_sim_time("ps")
        rx = cocotb.start_soon(model_rx(b, ack=True))
        await with_timeout(FallingEdge(b.dut.p0), 3, "ms")
        t_c = get_sim_time("ps") - t_end
        await with_timeout(rx, 3, "ms")
        await own_done(b, n0, ovr0)
        await bus_quiet(b, 30)
        late_own, took = [], []
        for j, d in enumerate(range(-14, 7)):
            await bus_quiet(b, 12)
            await b.idle_bits(4)
            ovr0 = (await b.xfer([0x13, OVR_ADDR, 0]))[2]
            n0 = len(b.records())
            nb, _, _ = frame_bits(fields_of(kd_frame(0x41 + j)))
            t = cocotb.start_soon(model_tx(b, nb, rate=rate, sp=KD_SP))
            await Timer(int(10 * b.T), unit="ps")
            b.send(req)
            await with_timeout(t, 3, "ms")
            t_end = get_sim_time("ps")
            wait = int(t_c + d * tick - (get_sim_time("ps") - t_end))
            if wait > 0:
                await Timer(wait, unit="ps")
            t_b, m0 = get_sim_time("ps"), len(w.out)
            await send_node(kd_frame(0x80 + j), rate)
            rx = cocotb.start_soon(model_rx(b, ack=True))
            try:
                await with_timeout(rx, 5, "ms")
                await own_done(b, n0, ovr0)   # hart 0 free for the next request
            except (SimTimeoutError, AssertionError):
                rx.cancel()
            own = [t for t, v in b.p0_edges if v == 0 and t_b - 60 * tick < t < t_b + 60 * tick]
            m = w.out[m0] if len(w.out) > m0 else (None, None)
            if m[1] is not None:
                took.append(m[1])
            elif own:
                late_own.append((own[0] - t_b) / tick)
            dut._log.info(f"B500 SOF latency, RXD {RXD_NS} ns, node {rn}, request held, delta {d:+d}: "
                          f"hart 1 at sof after {m[1]} ticks; the chip's TXD fell "
                          f"{(own[0] - t_b) / tick if own else None} ticks after the node's SOF on the bus "
                          f"(on the bus {LOOP_NS / 40:.0f} ticks later)")
        dut._log.info(f"B500 SOF latency, RXD {RXD_NS} ns, node {rn}, request held (chip SOF {t_c / tick:.1f} "
                      f"ticks after the node's EOF when alone): taken at sof after "
                      f"{min(took, default=0):.1f} .. {max(took, default=0):.1f} ticks in {len(took)} cases; the chip's own SOF "
                      f"first in {len(late_own)} cases, its TXD at most {max(late_own, default=0):.1f} ticks "
                      f"after the node's SOF on the bus")
        if took:                                 # can_gen_join.pe never gives way with a request held
            bad.append(f"{rn} request held, but another node's SOF taken as a receiver in {len(took)} cases")
        if max(late_own, default=0) > 4:
            bad.append(f"{rn} request held")
    assert not bad, f"SOF taken late: {bad}"
