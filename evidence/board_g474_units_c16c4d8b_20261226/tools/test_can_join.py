# CAN 펌웨어 사본 can_gen_join.pe 가 다른 노드의 SOF 가 먼저 와도 중재에 참여하고, 낮은 식별자가 이기며, 진 쪽이 다시 보내는지 보는 시험
"""Two nodes that both hold a frame at the end of another frame (firmware: CAN_GEN_FW).

Bosch CAN 2.0, 3.1.5 and 9.1: a held frame starts in the first bit after the intermission, and a node that
reads a dominant bit in the third intermission bit starts too, "without becoming a receiver". So whichever SOF
comes first, both frames are in the arbitration and the lower identifier wins. firmware/can_gen.pe gives way
instead when the other SOF comes first; can_gen_join.pe takes part, and counts the arbitrations it lost.

One case: the model node sends frame A; while A runs, the host gives the chip a frame. The node starts its own
frame B with its SOF `delta` ticks (40 ns) from the moment at which the chip starts when the node is silent
(measured first). Every bus bit of the contest is compared with the frame that has to win, sent by the expected
side and acknowledged by the other. Then the loser repeats its frame. The chip's records must say the same."""
import os

import cocotb
from cocotb.triggers import FallingEdge, Timer, with_timeout
from cocotb.utils import get_sim_time

from late_check import no_late_at_end
from test_can_gen import (CanBench, RATES, bus_quiet, check_record, fields_of, frame_bits, model_rx, model_tx,
                          request)

SP = 0.8
KBITS = [int(x) for x in os.environ.get("JOIN_RATES", "125,250,500").split(",")]
# (chip's frame, node's frame): the chip has the lower identifier in the first of each pair of lines
PAIRS = [(dict(ident=0x123, data=[1, 2, 3]), dict(ident=0x523, data=[0xA5, 0x5A])),
         (dict(ident=0x523, data=[4]), dict(ident=0x123, data=[0x11])),
         (dict(ident=0x2AA, data=[0xFF] * 8), dict(ident=0x2AB, data=[])),
         (dict(ident=0x2AB, data=[0, 0]), dict(ident=0x2AA, data=[7, 8, 9])),
         (dict(ident=0x155, data=[0x3C]), dict(ident=0x155 << 18 | 5, ide=1, data=[0x99])),
         (dict(ident=0x1ABCDEF5, ide=1, data=[1]), dict(ident=0x1ABCDEF4, ide=1, data=[2, 3]))]


async def until(t):
    w = int(round(t - get_sim_time("ps")))
    if w > 0:
        await Timer(w, unit="ps")


async def contest(b, node, chip):
    """The node starts now. Returns (node wins, first bit that differs, wrong bus bits)."""
    t0, T = get_sim_time("ps"), b.T
    k = next(i for i, (x, y) in enumerate(zip(node, chip)) if x != y)
    wins = node[k] == 0
    win = node if wins else chip
    n, wrong = len(win), []
    for i in range(n + 10):                      # SOF to CRC, delimiter, ACK slot, delimiter, 7 bits EOF
        await until(t0 + i * T)
        if i < n:
            b.drive(node[i] if wins or i <= k else 1)
        else:
            b.drive(0 if i == n + 1 and not wins else 1)
        await until(t0 + (i + SP) * T)
        want = win[i] if i < n else int(i != n + 1)
        if b.bus() != want:
            wrong.append((i, want, b.bus()))
    await until(t0 + (n + 10) * T)
    b.drive(1)
    return wins, k, wrong


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_can_join(dut):
    b = CanBench(dut)
    await b.start()
    bad, cases, seen = [], 0, {0x01: 0, 0x21: 0, 0x81: 0}
    for kbit in KBITS:
        bit = RATES[kbit]
        await b.load(bit)
        tick = b.T / bit
        n = (await b.xfer([0x13, 26, 0, 0]))[2:]                 # the count of lost arbitrations, from where it stands
        count0, seen0 = n[0] | n[1] << 8, seen[0x21]
        a = dict(ident=0x7F0, data=[0x55])

        async def frame_a(req):
            t = cocotb.start_soon(model_tx(b, frame_bits(fields_of(a))[0], sp=SP))
            await Timer(int(8 * b.T), unit="ps")
            b.send(req)
            await with_timeout(t, 6, "ms")
            return get_sim_time("ps")

        # when does the chip start after A, the node silent?
        await bus_quiet(b, 12)
        n0 = len(b.records())
        t_end = await frame_a(request(0x100, [0]))
        rx = cocotb.start_soon(model_rx(b))
        await with_timeout(FallingEdge(dut.p0), 6, "ms")
        t_c = get_sim_time("ps") - t_end
        await with_timeout(rx, 6, "ms")
        await b.wait_records(n0 + 2)
        std = round((3 * b.T - t_c) / tick)      # where a controller with a held frame starts: after 3 bits
        dut._log.info(f"JOIN {kbit} kbit/s: the chip starts {t_c / b.T:.2f} bits after the end of the frame before, so a controller starts {std:+d} ticks from it")
        deltas = [int(x) for x in os.environ.get("JOIN_DELTAS", "").split(",") if x] or \
            sorted({std - 4, std - 1, std, std + 1, std + 7, std * 3 // 4, std // 2, std // 4, -20, -12, -8, -5, -4, -3, -2, -1, 0, 1, 2})
        for j, d in enumerate(deltas):
            for mine, other in (PAIRS[j % 3 * 2], PAIRS[j % 3 * 2 + 1]):
                await bus_quiet(b, 14)
                n0 = len(b.records())
                fm, fo, fa = fields_of(mine), fields_of(other), fields_of(a)
                (mb, mcrc, _), (ob, ocrc, _), (_, acrc, _) = frame_bits(fm), frame_bits(fo), frame_bits(fa)
                t_end = await frame_a(request(mine["ident"], mine["data"], mine.get("ide", 0)))
                await until(t_end + t_c + d * tick)
                wins, k, wrong = await contest(b, ob, mb)
                cases += 1
                why = [f"bus bits {wrong[:3]}"] if wrong else []
                if not wrong:
                    if wins:                     # the chip repeats
                        f = await with_timeout(cocotb.start_soon(model_rx(b)), 6, "ms")
                        why += [] if f["crc_ok"] and f["id"] == mine["ident"] else [f"repeat {f}"]
                    else:                        # the node repeats
                        await Timer(int(3 * b.T), unit="ps")
                        acked, _, _, lost = await with_timeout(cocotb.start_soon(model_tx(b, ob, sp=SP)), 6, "ms")
                        why += [] if acked and lost is None else [f"node's repeat: ACK {acked}, lost {lost}"]
                want = [(0x01, fa, acrc)] + ([(0x21, fo, ocrc), (0x81, fm, mcrc)] if wins else [(0x81, fm, mcrc), (0x01, fo, ocrc)])
                try:
                    recs = (await b.wait_records(n0 + 3, timeout_us=8000))[n0:]
                    for r, w in zip(recs, want):
                        check_record(r, *w)
                        seen[r[2]] += 1
                except AssertionError as e:
                    why.append("records: " + " ".join(str(e).split())[:120])
                if why:
                    bad.append((kbit, d, "node" if wins else "chip", why))
                dut._log.info(f"JOIN {kbit} kbit/s, node's SOF {d:+d} ticks from the chip's, {mine['ident']:#x} against {other['ident']:#x}: "
                              f"{'the node' if wins else 'the chip'} has to win at bit {k}: {'; '.join(why) if why else 'right'}")
                if why:                          # a fresh start, so that one failure is one failure
                    await b.idle_bits(400)
                    b.drive(1)
                    await b.load(bit)
        n = (await b.xfer([0x13, 26, 0, 0]))[2:]
        n, want_n = (n[0] | n[1] << 8) - count0 & 0xFFFF, seen[0x21] - seen0
        dut._log.info(f"JOIN {kbit} kbit/s: the chip counts {n} lost arbitrations, its records say {want_n}")
        if os.environ.get("JOIN_COUNT", "1") == "1" and not bad and n != want_n:
            bad.append((kbit, 0, "count", [f"{n} lost arbitrations counted, {want_n} seen"]))
    dut._log.info(f"JOIN {cases} contests, records {seen}, failed {len(bad)}")
    assert not bad, f"{len(bad)} of {cases} contests failed, the first: {bad[:3]}"
