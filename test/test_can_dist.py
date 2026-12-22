# CAN 교란기(can_dist.pe)가 다른 노드 frame 의 정한 bit 에 dominant 펄스를 넣어 그 노드의 sample point 를 clock 단위로 재는지 독립 노드 모델로 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_can_dist  (CAN_DIST_FW selects another firmware
file, for the planted-bug controls of test/controls_can_fc.sh).

The node that transmits is a model written from Bosch CAN Specification 2.0 Part A, not
from the firmware: its bit time is restarted by a recessive to dominant edge whose phase
error is within SJW (section 8, RESYNCHRONIZATION; rule 2: only after a recessive sample;
rule 4: not while it sends a dominant bit), it reads back every bit at its sample point,
signals a bit error (section 6.1) with an active error flag from the next bit (6.2),
sends the error delimiter and intermission (3.1.3, 3.1.5) and retransmits. Its error
counts follow can_rules.py (section 7). An ideal receiver drives the ACK slot of every
frame the transmitter reaches (not judged). The bus is the wired AND of the chip's TXD
after a 120 ns transceiver loop, the transmitter and the ACK driver.

Expected values come from the model's parameters: a dominant pulse of D clocks that the
node resynchronizes on covers its sample point SP (ns after the edge) when D x 20 ns > SP,
so the first length with an error flag is floor(SP / 20 ns) + 1. Lines start with 'CDIST'.
"""
import os
import sys

import cocotb
from cocotb.triggers import FallingEdge, First, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test_can import stuff  # noqa: E402
from test_can_gen import CanBench, LOOP_NS, TICK_NS, frame_fields, crc15  # noqa: E402
from can_rules import Confinement  # noqa: E402

FW = os.environ.get("CAN_DIST_FW", os.path.join(HERE, "..", "firmware", "can_dist.pe"))
CLK_PS = 20000
# data memory addresses (docs/can_dist.md)
DONE, NDONE, THRI, THRH, MAP = 15, 16, 17, 18, 0xA0


def stuffed_frame(fields):
    """Stuffed SOF..CRC bits and, for every destuffed field bit, its stuffed index."""
    crc = crc15(fields)
    flat = fields + [(crc >> (14 - i)) & 1 for i in range(15)]
    out, pos = stuff(flat)[0], []
    i, last, run = 0, None, 0
    for b in flat:  # same rule as stuff(): a stuff bit after five equal bits
        pos.append(i)
        i += 1
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            i += 1
            last, run = 1 - b, 1
    assert len(out) == i
    return out, pos


def dist_settings(bit, bidx, d0, npts, estop=0):
    """Data memory image for can_dist.pe (timer values with its path lengths subtracted)."""
    half = bit // 2
    img = []
    for v in (bit - 9, half - 9, half - 4, 2 * bit, (11 * bit) // 2):
        img += [v >> 8, v & 0xFF]
    img += [bidx, d0 >> 8, d0 & 0xFF, npts, estop]
    return img + [0] * 7


class DistBench(CanBench):
    """CanBench with a second model driver (the ACK of an ideal receiver)."""

    def __init__(self, dut):
        super().__init__(dut)
        self.acker = 1

    def update(self):
        self.dut.ext_out.value = (self.chip & self.node & self.acker) << 1

    def ack(self, level):
        self.acker = level
        self.update()

    async def load_dist(self, img):
        with open(FW, encoding="utf8") as f:
            words, labels = assemble(f.read())
        await self.xfer([0x01, 0])
        await self.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
        await self.xfer([0x02, labels["hart1"]])
        await self.xfer([0x01, 4])
        await self.xfer([0x12, 0] + img)
        assert (await self.xfer([0x13, 0] + [0] * len(img)))[2:] == img
        await self.xfer([0x01, 3])
        return len(words)

    async def mem(self, addr, n):
        return (await self.xfer([0x13, addr] + [0] * n))[2:]


class Node:
    """CAN transmitter model (Bosch CAN 2.0 Part A sections 6 to 8). Times in ps."""

    def __init__(self, b, T, sp, sjw):
        self.b, self.T, self.sp, self.sjw = b, T, sp, sjw
        self.fc = Confinement()

    async def _until(self, t, watch):
        """Wait until t; with watch, return early at a falling bus edge (its time)."""
        p1 = self.b.dut.p1
        while True:
            now = get_sim_time("ps")
            if now >= t:
                return None
            tm = Timer(int(t - now), unit="ps")
            if not watch:
                await tm
                return None
            fe = FallingEdge(p1)
            r = await First(fe, tm)
            if r is fe and int(p1.value) == 0:
                return get_sim_time("ps")

    async def tx_frame(self, bits, arb_end):
        """Send stuffed SOF..CRC, CRC delimiter, ACK slot, ACK delimiter, EOF and 3 bits of
        intermission; on a bit or ACK error an active flag, delimiter, intermission.
        Returns dict(result, bit, phase{bit: phase error ps}, t0)."""
        b, T, sp, sjw = self.b, self.T, self.sp, self.sjw
        seq = list(bits) + [1, 1, 1] + [1] * 7
        i_ack = len(bits) + 1
        t_bs = get_sim_time("ps")
        res = dict(result="ok", bit=None, phase={}, t0=t_bs)
        prev = 1
        for k, v in enumerate(seq):
            synced = False
            if k > 0:  # phase segment 2 of the previous bit: a negative phase error
                while True:
                    te = await self._until(t_bs, prev == 1 and not synced)
                    if te is None:
                        break
                    e = te - t_bs
                    res["phase"][k] = e
                    t_bs = te if -e <= sjw else t_bs - sjw
                    synced = True
            if k == i_ack:
                b.ack(0)
            elif k == i_ack + 1:
                b.ack(1)
            b.drive(v)
            t_s, t_end = t_bs + sp, t_bs + T
            while True:  # up to the sample point: a positive phase error
                te = await self._until(t_s, prev == 1 and not synced and v == 1)
                if te is None:
                    break
                e = te - t_bs
                res["phase"][k] = e
                if e <= sjw:
                    t_bs, t_s, t_end = te, te + sp, te + T
                else:
                    t_s, t_end = t_s + sjw, t_end + sjw
                synced = True
            r = b.bus()
            err = None
            if k == i_ack:
                err = "ack" if r == 1 else None
            elif r != v:
                if k < arb_end and v == 1:
                    b.drive(1)
                    res.update(result="lost", bit=k)
                    return res
                err = "bit"
            if err:
                res.update(result=err, bit=k)
                flag = self.fc.flag()
                await self._until(t_end, False)
                if flag == "active":
                    b.drive(0)
                    await self._until(t_end + 6 * T, False)
                b.drive(1)
                self.fc.tx_error(ack_error=err == "ack", passive_flag=flag == "passive")
                # delimiter: the first recessive bit sampled after the flag, 7 more, 3 intermission
                t = t_end + 6 * T
                n = 0
                while True:
                    await self._until(t + sp, False)
                    if b.bus() == 1:
                        break
                    n += 1
                    t += T
                self.fc.after_flag(True, n)
                await self._until(t + T + 10 * T, False)
                return res
            prev = r
            t_bs = t_end
        self.fc.tx_ok()
        await self._until(t_bs + 3 * T, False)
        return res


def chip_pulses(b, t_from, t_to):
    """Chip TXD low pulses (start ps, length in clocks) between t_from and t_to."""
    out, tf = [], None
    for t, v in b.p0_edges:
        if t < t_from or t > t_to:
            continue
        if v == 0:
            tf = t
        elif tf is not None:
            out.append((tf, (t - tf) / CLK_PS))
            tf = None
    return out


async def sweep(dut, b, bit, sp_ns, sjw_ns, fields, d0, npts, estop, pick=None):
    """One sweep: the model sends the frame again and again (retransmitting after errors),
    the chip disturbs one bit per frame with lengths D0, D0 + 1, ... Returns the checks."""
    bits, pos = stuffed_frame(fields)
    arb_end = pos[13]  # stuffed index of IDE: SOF, ID and RTR are the arbitration field
    if pick is None:
        bidx = next(j for j in range(pos[19], len(bits)) if bits[j - 1] == 1 and bits[j] == 1)
    else:
        bidx = pick(bits, pos)
    nw = await b.load_dist(dist_settings(bit, bidx, d0, npts, estop))
    T = bit * TICK_NS * 1000
    node = Node(b, T, sp_ns * 1000, sjw_ns * 1000)
    await Timer(13 * T, unit="ps")
    frames = []
    for _ in range(npts + 2):
        t0 = get_sim_time("ps")
        r = await node.tx_frame(bits, arb_end)
        r["pulses"] = chip_pulses(b, t0, get_sim_time("ps"))
        frames.append(r)
        if (await b.mem(DONE, 1))[0]:
            break
    ndone, thri, thh, thl = await b.mem(NDONE, 4)
    chip_map = await b.mem(MAP, ndone)
    thr = None if thri == 0xFF else (thh << 8) | thl
    dut._log.info(f"CDIST firmware {nw} words; bit {bit} ticks, node SP {sp_ns} ns, SJW {sjw_ns} ns, "
                  f"bus bit {bidx} of {len(bits)}, D0 {d0}, {ndone} lengths, threshold {thr}")
    return node, frames, bidx, ndone, chip_map, thr


def judge(dut, frames, bidx, d0, ndone, chip_map, thr, sp_ns, sjw_ns, estop):
    """Every check of one sweep, against the model parameters."""
    assert len(frames) == ndone, f"{len(frames)} frames for {ndone} lengths"
    want_thr = sp_ns // 20 + 1               # first D with D x 20 ns > SP
    for i, (f, m) in enumerate(zip(frames, chip_map)):
        d = d0 + i
        lens = [ln for _, ln in f["pulses"]]
        assert lens == [d], f"length {d}: chip pulses {lens} clocks"
        ph = f["phase"].get(bidx)
        assert ph is not None and -sjw_ns * 1000 <= ph <= sjw_ns * 1000, \
            f"length {d}: node phase error at bit {bidx}: {ph} ps (SJW {sjw_ns} ns)"
        want = 1 if d * 20 > sp_ns else 0
        node_err = 1 if f["result"] == "bit" else 0
        if node_err:
            assert f["bit"] == bidx, f"length {d}: node bit error at bit {f['bit']}, not {bidx}"
        assert node_err == want and m == want, \
            f"length {d}: expected {want}, node {f['result']} at {f['bit']}, chip map {m}"
    phases = sorted({round(f["phase"][bidx] / 1000) for f in frames})
    dut._log.info(f"CDIST map {chip_map}; pulse edge vs node bit start {phases} ns")
    assert thr == want_thr, f"chip threshold {thr} clocks, model {want_thr} (SP {sp_ns} ns)"
    if estop:
        assert chip_map[-estop:] == [1] * estop and sum(chip_map) == estop
    return want_thr


FRAME = frame_fields(0x123, [0xF7, 0x3C])
# a frame whose last CRC bit is recessive, so a pulse on the CRC delimiter starts with an edge
FRAME_CD = next(f for f in (frame_fields(0x123, [0xF7, x]) for x in range(256))
                if stuffed_frame(f)[0][-1] == 1)


async def bench(dut):
    b = DistBench(dut)
    await b.start()
    return b


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_dist_sample_point(dut):
    """250 kbit/s (100 ticks), node SP 2990 ns (74.75 %), SJW 400 ns: lengths 136 .. 159
    clocks, stop after 4 flags. Threshold 150 clocks; every pulse exactly D clocks."""
    sp, sjw, d0, n, es = 2990, 400, 136, 24, 4
    b = await bench(dut)
    node, frames, bidx, nd, mp, thr = await sweep(dut, b, 100, sp, sjw, FRAME, d0, n, es)
    w = judge(dut, frames, bidx, d0, nd, mp, thr, sp, sjw, es)
    dut._log.info(f"CDIST 250k SP {sp} ns: threshold {thr} clocks = model {w}; node TEC {node.fc.tec}")
    assert node.fc.tec == 8 * es


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_dist_sample_point_moved(dut):
    """Same bus, node SP moved to 2510 ns (62.75 %): the threshold moves to 126 clocks."""
    sp, sjw, d0, n, es = 2510, 400, 115, 24, 4
    b = await bench(dut)
    node, frames, bidx, nd, mp, thr = await sweep(dut, b, 100, sp, sjw, FRAME, d0, n, es)
    w = judge(dut, frames, bidx, d0, nd, mp, thr, sp, sjw, es)
    dut._log.info(f"CDIST 250k SP {sp} ns: threshold {thr} clocks = model {w}")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_can_dist_sample_point_125k(dut):
    """125 kbit/s (200 ticks), node SP 7010 ns (87.6 %), SJW 1000 ns: lengths above 255
    clocks (16-bit), threshold 351 clocks."""
    sp, sjw, d0, n, es = 7010, 1000, 341, 16, 3
    b = await bench(dut)
    node, frames, bidx, nd, mp, thr = await sweep(dut, b, 200, sp, sjw, FRAME, d0, n, es)
    w = judge(dut, frames, bidx, d0, nd, mp, thr, sp, sjw, es)
    dut._log.info(f"CDIST 125k SP {sp} ns: threshold {thr} clocks = model {w}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_dist_bit_position(dut):
    """A dominant pulse of 180 clocks (90 % of a bit) on a chosen recessive bit: the node
    reports its bit error at exactly that bit, for a data bit and the CRC delimiter; a
    pulse of 40 clocks does not reach the sample point and the frame goes through."""
    b = await bench(dut)
    bits, pos = stuffed_frame(FRAME)
    data_bit = next(j for j in range(pos[19] + 5, len(bits)) if bits[j - 1] == 1 and bits[j] == 1)
    for name, fr, bidx_of, d, want in (
            ("data", FRAME, lambda b_, p_: data_bit, 180, "bit"),
            ("CRC delimiter", FRAME_CD, lambda b_, p_: len(b_), 180, "bit"),
            ("data, short pulse", FRAME, lambda b_, p_: data_bit, 40, "ok")):
        node, frames, bidx, nd, mp, thr = await sweep(dut, b, 100, 2990, 400, fr, d, 1, 0,
                                                      pick=bidx_of)
        f = frames[0]
        dut._log.info(f"CDIST position {name}: bus bit {bidx}, pulse {f['pulses']}, node {f['result']} "
                      f"at bit {f['bit']}, chip map {mp}")
        assert f["result"] == want and mp == [1 if want == "bit" else 0]
        if want == "bit":
            assert f["bit"] == bidx
        assert [ln for _, ln in f["pulses"]] == [d]
