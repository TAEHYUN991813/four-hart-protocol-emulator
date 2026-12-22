# Protocol Block USB 펌웨어(usb_fs_pb.pe)를 host 순서로 재는 시험: SOF(행 19), 짧은 패킷(기능 4), 위상별 turnaround, 송신 선 모양(행 1, 3, 4, 23), soft reset(행 5), dribble(행 13), 수신 중 저장(행 22)
"""4b (2026-11-30). Each run takes a unit adapter (the Protocol Block with firmware/usb_fs_pb.pe
and tools/line_presets.py, or a control text of it), and every answer is judged by turn_check
of test_usb_fs (USB 2.0 7.1.18.1).
Lines start with 'PBFW'.

  row19      SOF reaches the firmware (no frame rule): a token 2 bit times after a good or a
             bad SOF is answered; OUT, bad SOF, DATA is not answered (PEND cleared); SETUP,
             good SOF, DATA (not a USB transaction) logged only.
  short      feature 4 (1): short tokens, a token cut by SE0 in a byte, a two-byte ACK, a short
             SOF, an IN with one byte too many; and two controls, the firmware without the
             byte-2 MARK and the firmware without the length-1 check of a handshake.
  phase      turnaround of EP1 IN, EP0 IN, SETUP ACK and status OUT ACK at 8 host phases.
  tx         rows 1, 3, 4, 23: transmit jitter, fine edges, OE lead and release, own echo.
  softrst    row 5: a soft reset in a transmission releases the pins.
  dribble    row 13: one dribble bit after a DATA0 and after a token.
  store      row 22: hart stores to frame bytes 32..39 while a packet is received.
"""
import os
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from late_check import no_late_at_end  # noqa: E402
from test_usb import SYNC_BITS, bits_lsb, stuff  # noqa: E402
from test_usb_fs import (CAP_R, DEVICE, J, K, NAMES, P_ACK, P_DATA0, P_DATA1, P_IN,  # noqa: E402
                         P_NAK, P_OUT, P_SETUP, P_SOF, PB_FW, SE0, T_BIT,
                         UsbPB, assemble, bench, data_packet, encode, enumerate_device,
                         poll_reports, read_rx, report_tx, rx_status, setup_bytes, token,
                         turn_check, turn_judge)

CLK_PS = 20000


class UsbPBText(UsbPB):
    """UsbPB with another firmware text (a control, or a small test program)."""

    def __init__(self, text, name="pb"):
        self.text, self.name = text, name

    async def start(self, b):
        from line_presets import commands
        words, _ = assemble(self.text)
        await b.xfer([0x01, 0])
        await b.load(words)
        await b.xfer([0x46, 0])
        await b.xfer([0x02, 0])
        await b.xfer([0x01, 4])
        for c in commands("usb_fs"):
            await b.xfer(c)
        await b.xfer([0x01, 1])
        return len(words)


def pb_text():
    with open(PB_FW, encoding="utf8") as f:
        return f.read()


def pb_control_text(mark=True, length=True):
    """Feature 4 controls: the PB firmware without the MARK in byte 2 (the stale byte 2 of the
    last packet then decides), or without the length-1 check of a handshake."""
    t2 = pb_text()
    if mark:
        t2, n = re.subn(r"^ +st r[02], RX\+2\b.*\n", "", t2, flags=re.M)
        assert n == 5, n
    if not length:
        return t2
    old = ("        cmpi r1, 1              ; a handshake is one byte (4b feature 4): a longer 'ACK' is a\n"
           "        jnz hbad                ; bad packet, which leaves SENT as it was (old unit)\n")
    assert t2.count(old) == 1
    return t2.replace(old, "")


def unit_for(name):
    if name == "pb":
        return UsbPB()
    if name == "pbctl_mark":
        return UsbPBText(pb_control_text(length=False), "pbctl_mark")
    if name == "pbctl_len":
        return UsbPBText(pb_control_text(mark=False), "pbctl_len")
    raise ValueError(name)


def states_of_bits(bits):
    """NRZI bus states of raw (already stuffed) bits from J, then EOP."""
    state, out = J, []
    for x in bits:
        if x == 0:
            state = K if state == J else J
        out.append(state)
    return out + [SE0, SE0, J]


def with_dribble(packet, value):
    """The packet's states with one more bit (value) before the EOP (7.1.9.1)."""
    s = encode(packet)[:-3]
    run = 1
    while run < len(s) and s[-1 - run] == s[-1]:
        run += 1
    assert not (value == 1 and run >= 6), "a 1 here would be a stuffing error"
    nxt = s[-1] if value == 1 else (K if s[-1] == J else J)
    return s + [nxt, SE0, SE0, J]


def ans(r):
    if r is None:
        return "TIMEOUT"
    return NAMES.get(r[0], hex(r[0]))


async def at_phase(off_ns):
    now = get_sim_time("ps")
    return (now + 3_000_000) // 40_000 * 40_000 + 40_000 + off_ns * 1000


async def start_run(dut, unit, reports=2, **kw):
    b, h = await bench(dut, **kw)
    n = await unit.start(b)
    cocotb.log.info(f"PBFW {unit.name}: firmware {n} words")
    await enumerate_device(h, b)
    if reports:
        await poll_reports(h, b, reports)
    return b, h


async def report_ok(h, label):
    for _ in range(20):
        r = await h.in_tr(7, 1, label)
        if r != "NAK":
            return r
    return r


# ------------------------------------------------------------------ row 19: SOF in the firmware
async def row19_run(dut, unit):
    b, h = await start_run(dut, unit)
    up = dut.user_project
    arms = []

    async def arm_mon():
        sig = up.su_rxarm
        prev = 0
        while True:
            await RisingEdge(dut.clk)
            v = int(sig.value)
            if v and not prev:
                arms.append(get_sim_time("ps"))
            prev = v
    cocotb.start_soon(arm_mon())
    res, lat = {}, []
    frame = 100
    for good in (True, False):
        n_ans = 0
        for off in range(0, 40, 5):
            for _ in range(3):
                frame += 1
                sof = token(P_SOF, frame & 0x7F, frame >> 7)
                if not good:
                    sof[2] ^= 0x20                 # a bad CRC5
                t_sof = await h.send_states(encode(sof), t_start=await at_phase(off))
                a = [t for t in arms if t > t_sof - 2 * T_BIT]
                if a:
                    lat.append((a[0] - t_sof) / T_BIT)
                t = await h.send(token(P_IN, 7, 1))   # 2 bit times after the SOF (TIPD)
                r = await h.recv(t, None)
                if r is not None and r[0] in (P_DATA0, P_DATA1):
                    await h.send([0xD2])
                    n_ans += 1
                elif r is not None and r[0] == P_NAK:
                    n_ans += 1
                await Timer(5, unit="us")
        res["good SOF then IN" if good else "bad SOF then IN"] = f"{n_ans}/24"
    # OUT to EP0 (PEND ACK), a bad SOF, then the DATA: no answer (PEND cleared)
    await h.send(token(P_OUT, 7, 0))
    sof = token(P_SOF, 5, 0)
    sof[2] ^= 0x20
    await h.send(sof)
    res["OUT, bad SOF, DATA1"] = ans(await h.recv(await h.send(data_packet(P_DATA1, [])), None))
    await Timer(5, unit="us")
    # SETUP, good SOF, DATA0: not a USB transaction (logged, not judged)
    await h.send(token(P_SETUP, 7, 0))
    await h.send(token(P_SOF, 6, 0))
    res["SETUP, good SOF, DATA0 (info)"] = ans(await h.recv(
        await h.send(data_packet(P_DATA0, setup_bytes(0x80, 6, 0x0100, 0, 18))), None))
    await Timer(5, unit="us")
    # an SOF, then a SETUP and its DATA0 2 bit times later: taken
    await h.sof(7)
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0100, 0, 18), 8, "dev18")
    res["SOF then control read"] = "OK" if d == DEVICE else d.hex()
    r = await report_ok(h, "EP1 IN")
    res["EP1 report after"] = "DATA" if isinstance(r, tuple) else r
    arm = f"{min(lat):.2f}..{max(lat):.2f}" if lat else "none (no new arm: the unit hunts on)"
    cocotb.log.info(f"PBFW ROW19 {unit.name}: {res}; receiver armed {arm} bit after "
                    f"the SOF's SE0-to-J ({len(lat)} SOFs; the IN's SYNC starts at 2.00)")
    return res, lat


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_row19_pb(dut):
    res, _ = await row19_run(dut, unit_for("pb"))
    assert res["good SOF then IN"] == "24/24" and res["bad SOF then IN"] == "24/24", res
    assert res["OUT, bad SOF, DATA1"] == "TIMEOUT", res
    assert res["SOF then control read"] == "OK", res


# ------------------------------------------------------------------ feature 4: short packets
SHORT_WANT = {"S1 IN PID only": "TIMEOUT", "S2 IN EP0 2 bytes": "TIMEOUT",
              "S2 IN EP1 2 bytes": "TIMEOUT", "S3 SETUP 2 bytes + DATA0": "TIMEOUT",
              "S4 OUT 2 bytes + DATA1": "TIMEOUT", "S5 IN EP1 cut in byte 2": "TIMEOUT",
              "S6 ACK+00 then IN": "resend", "S6 ACK+3C then IN": "resend",
              "S7 OUT, short SOF, DATA1": "TIMEOUT", "S8 IN EP1 + 1 byte": "TIMEOUT",
              "after: dev18": "OK"}


async def short_run(dut, unit):
    b, h = await start_run(dut, unit)
    got = {}

    async def raw(pkt):
        return await h.recv(await h.send(pkt), None)

    async def acked(r):
        if r is not None and r[0] in (P_DATA0, P_DATA1):
            await h.send([0xD2])

    got["S1 IN PID only"] = ans(await raw([0x69]))
    await Timer(5, unit="us")
    got["pre IN EP0"] = await h.in_tr(7, 0, None)          # stale byte 2 = C0
    r = await raw(token(P_IN, 7, 0)[:2])
    got["S2 IN EP0 2 bytes"] = ans(r)
    await acked(r)
    await Timer(5, unit="us")
    await report_ok(h, None)                                # stale byte 2 = r5 (EP1)
    r = await raw(token(P_IN, 7, 1)[:2])
    got["S2 IN EP1 2 bytes"] = ans(r)
    await acked(r)
    await Timer(5, unit="us")
    await h.in_tr(7, 0, None)
    await h.send(token(P_SETUP, 7, 0)[:2])
    got["S3 SETUP 2 bytes + DATA0"] = ans(await raw(data_packet(P_DATA0, setup_bytes(0x80, 6, 0x0100, 0, 18))))
    await Timer(5, unit="us")
    await h.in_tr(7, 0, None)
    await h.send(token(P_OUT, 7, 0)[:2])
    got["S4 OUT 2 bytes + DATA1"] = ans(await raw(data_packet(P_DATA1, [])))
    await Timer(5, unit="us")
    await report_ok(h, None)
    bits = stuff(SYNC_BITS + bits_lsb(token(P_IN, 7, 1)))[:8 + 16 + 4]
    r = await h.recv(await h.send_states(states_of_bits(bits)), None)
    got["S5 IN EP1 cut in byte 2"] = ans(r)
    await acked(r)
    await Timer(5, unit="us")
    for g in (0x00, 0x3C):
        for _ in range(20):
            r1 = await h.in_tr(7, 1, None, ack=False)
            if r1 != "NAK":
                break
        await h.send([0xD2, g])
        await Timer(5, unit="us")
        r2 = await h.in_tr(7, 1, None)
        same = isinstance(r1, tuple) and isinstance(r2, tuple) and r1[1] == r2[1] and r1[2][0] == r2[2][0]
        got[f"S6 ACK+{g:02X} then IN"] = "resend" if same else f"next ({r1}, {r2})"
        await Timer(5, unit="us")
    await h.send(token(P_OUT, 7, 0))
    await h.send([0xA5, 0x12])
    got["S7 OUT, short SOF, DATA1"] = ans(await raw(data_packet(P_DATA1, [])))
    await Timer(5, unit="us")
    await report_ok(h, None)
    r = await raw(token(P_IN, 7, 1) + [0x00])
    got["S8 IN EP1 + 1 byte"] = ans(r)
    await acked(r)
    await Timer(5, unit="us")
    d = await h.control_read(7, setup_bytes(0x80, 6, 0x0100, 0, 18), 8, "dev18")
    got["after: dev18"] = "OK" if d == DEVICE else d.hex()
    cocotb.log.info(f"PBFW SHORT {unit.name}: {got}")
    return got


def short_cmp(got):
    return {k: (got.get(k), v) for k, v in SHORT_WANT.items() if got.get(k) != v}


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_short_pb(dut):
    diff = short_cmp(await short_run(dut, unit_for("pb")))
    assert diff == {}, diff


# ------------------------------------------------------------------ turnaround at 8 phases
async def phase_run(dut, unit, reps=3):
    b, h = await start_run(dut, unit)
    h.turn.clear()
    h.turn_rows.clear()
    for off in range(0, 40, 5):
        for _ in range(reps):
            t = await h.send_states(encode(token(P_IN, 7, 1)), t_start=await at_phase(off))
            r = await h.recv(t, f"ph{off:02d} EP1 IN")
            if r is not None and r[0] != P_NAK:
                await h.send([0xD2])
            await Timer(5, unit="us")
            await h.send(token(P_SETUP, 7, 0))
            t = await h.send_states(encode(data_packet(P_DATA0, setup_bytes(0x80, 6, 0x0100, 0, 18))),
                                    t_start=await at_phase(off))
            r = await h.recv(t, f"ph{off:02d} SETUP")
            assert r is not None and r[0] == P_ACK, r
            got, tog, first = 0, P_DATA1, True
            for _ in range(60):
                if first:
                    t = await h.send_states(encode(token(P_IN, 7, 0)), t_start=await at_phase(off))
                    first = False
                    r = await h.recv(t, f"ph{off:02d} EP0 IN")
                else:
                    r = await h.recv(await h.send(token(P_IN, 7, 0)), None)
                if r is None or r[0] == P_NAK:
                    continue
                await h.send([0xD2])
                if r[0] == tog:
                    got += len(r[1]) - 3
                    tog ^= 0x8
                if got >= 18:
                    break
            await h.send(token(P_OUT, 7, 0))
            t = await h.send_states(encode(data_packet(P_DATA1, [])), t_start=await at_phase(off))
            r = await h.recv(t, f"ph{off:02d} status OUT")
            assert r is not None and r[0] == P_ACK, r
            await Timer(5, unit="us")
    by = {}
    for kind, v in h.turn.items():
        ph, what = kind[:4], kind[5:]
        by.setdefault(what, {})[ph] = (min(v), max(v), len(v))
    for what in sorted(by):
        row = " ".join(f"{ph}:{a:.2f}..{bb:.2f}" for ph, (a, bb, n) in sorted(by[what].items()))
        allv = [x for k, v in h.turn.items() if k[5:] == what for x in v]
        cocotb.log.info(f"PBFW PHASE {unit.name} {what:22s} n={len(allv)} {min(allv):.2f}..{max(allv):.2f} | {row}")
    lo, hi = turn_check(h, f"PBFW PHASE {unit.name}", "pb")
    return lo, hi


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_phase_pb(dut):
    await phase_run(dut, unit_for("pb"))


# ------------------------------------------------------------------ rows 1, 3, 4, 23
async def tx_run(dut, unit):
    b, h = await bench(dut)
    up = dut.user_project
    n = await unit.start(b)
    win, dones, frs = [], [], []

    async def mon():
        prev_oe = prev_d = prev_s = 0
        t_rise = None
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            t = get_sim_time("ps")
            oe = int(dut.uio_oe.value) & 1
            if oe and not prev_oe:
                t_rise = t
            if prev_oe and not oe:
                win.append((t_rise, t, int(dut.uio_out.value) & 3))
            d = int(up.rx_done.value)
            if d and not prev_d:
                dones.append(t)
            s = int(up.su_frs.value)
            if s and not prev_s:
                frs.append(t)
            prev_oe, prev_d, prev_s = oe, d, s
    cocotb.start_soon(mon())
    await enumerate_device(h, b)
    await poll_reports(h, b, 6)
    nx, pr = report_tx(h, f"PBFW TX {unit.name}")
    stats, _ = turn_judge(h.turn_rows)
    lead = [(t_sop - t_oe) / 1000 for _, _, t_oe, t_sop in h.turn_rows]
    rel = []
    for t_r, t_f, outv in win:
        se0 = [t for t, s in h.changes if t <= t_f and s == SE0]
        if se0:
            rel.append((t_f - se0[-1]) / 1000)
    outs = sorted(set(o for _, _, o in win))
    echo_d = [t for t in dones for (a, c, _) in win if a <= t <= c + 3 * T_BIT]
    echo_f = [t for t in frs for (a, c, _) in win if a <= t <= c + 3 * T_BIT]
    u = up.u_dly
    cocotb.log.info(f"PBFW TX {unit.name}: {n} words, {h.tx['packets']} chip packets, next {nx:.3f} ns "
                    f"paired {pr:.3f} ns, grid {min(h.tx['grid']):.3f}..{max(h.tx['grid']):.3f} ns, "
                    f"SE0 {min(h.tx['se0']):.2f}..{max(h.tx['se0']):.2f} ns; fine_q {int(u.fine_q.value)} "
                    f"en_q {int(u.en_q.value)}; OE before SOP {min(lead):.1f}..{max(lead):.1f} ns; "
                    f"OE fall after the last SE0 start {min(rel):.1f}..{max(rel):.1f} ns; uio_out[1:0] at "
                    f"release {outs} (1 = J); echo: rx_done in a send window {len(echo_d)}, su frame "
                    f"starts {len(echo_f)} (rx_done total {len(dones)}, windows {len(win)})")
    return dict(nx=nx, pr=pr, echo=len(echo_d), outs=outs, lead=lead, rel=rel)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_tx_pb(dut):
    r = await tx_run(dut, unit_for("pb"))
    assert r["echo"] == 0, r
    assert r["nx"] <= 1.0 and r["pr"] <= 1.0, r


# ------------------------------------------------------------------ row 5: soft reset in a send
async def softrst_run(dut, unit):
    b, h = await bench(dut)
    up = dut.user_project
    await unit.start(b)
    await h.wait_attach()
    await h.bus_reset(20)
    await Timer(10, unit="us")
    await h.setup_stage(0, setup_bytes(0x80, 6, 0x0100, 0, 64))
    out = []
    for k in range(4):
        t = await h.send(token(P_IN, 0, 0))
        while not int(dut.uio_oe.value) & 1:
            await RisingEdge(dut.clk)
        t_oe = get_sim_time("ps")
        await ClockCycles(dut.clk, 20 + 7 * k)
        task = cocotb.start_soon(b.xfer([0x01, 4]))
        while not int(up.soft_rst.value):
            await RisingEdge(dut.clk)
        t_sr = get_sim_time("ps")
        assert int(dut.uio_oe.value) & 1, "the packet ended before the soft reset"
        while int(dut.uio_oe.value) & 1:
            await RisingEdge(dut.clk)
        t_rel = get_sim_time("ps")
        await ReadOnly()
        outv = int(dut.uio_out.value) & 3
        await task
        await Timer(20, unit="us")
        idle = int(dut.uio_oe.value) & 1
        out.append(((t_rel - t_sr) // CLK_PS, outv, idle, round((t_sr - t_oe) / 1000)))
        await b.xfer([0x01, 1])          # run again (the same firmware from word 0)
        from line_presets import commands
        await b.xfer([0x01, 4])
        for c in commands("usb_fs"):
            await b.xfer(c)
        await b.xfer([0x01, 1])
        await h.wait_attach()
        await h.bus_reset(20)
        await Timer(10, unit="us")
        await h.setup_stage(0, setup_bytes(0x80, 6, 0x0100, 0, 64))
    cocotb.log.info(f"PBFW SOFTRST {unit.name}: (clocks from soft_rst to OE low, uio_out[1:0] then, "
                    f"OE 20 us later, ns into the packet) {out}")
    d = await h.control_read(0, setup_bytes(0x80, 6, 0x0100, 0, 64), 64, "dev64")
    assert d == DEVICE[:8], d.hex()
    return out


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_pbfw_softrst_pb(dut):
    out = await softrst_run(dut, unit_for("pb"))
    assert all(o[2] == 0 for o in out), out


# ------------------------------------------------------------------ row 13: dribble
async def dribble_run(dut, unit):
    b, h = await start_run(dut, unit)
    got = {}
    for v in (0, 1):
        req = setup_bytes(0x80, 6, 0x0100, 0, 18)
        await h.send(token(P_SETUP, 7, 0))
        r = await h.recv(await h.send_states(with_dribble(data_packet(P_DATA0, req), v)), "dribble SETUP")
        got[f"SETUP DATA0 dribble {v}"] = ans(r)
        data, tog = b"", P_DATA1
        for _ in range(40):
            rr = await h.in_tr(7, 0, None)
            if rr == "NAK":
                continue
            if not isinstance(rr, tuple):
                break
            if rr[1] == tog:
                data += rr[2]
                tog ^= 0x8
            if len(data) >= 18:
                break
        got[f"data after dribble {v}"] = "OK" if data == DEVICE else data.hex()
        rr = await h.out_tr(7, 0, P_DATA1, b"", "status OUT")
        got[f"status after dribble {v}"] = rr
        await Timer(5, unit="us")
        r = await h.recv(await h.send_states(with_dribble(token(P_IN, 7, 1), v)), "dribble IN")
        got[f"IN EP1 dribble {v}"] = ans(r)
        if r is not None and r[0] in (P_DATA0, P_DATA1):
            await h.send([0xD2])
        await Timer(5, unit="us")
    cocotb.log.info(f"PBFW DRIBBLE {unit.name}: {got}; turnaround "
                    + ", ".join(f"{k} {min(v):.2f}..{max(v):.2f}" for k, v in sorted(h.turn.items()) if "dribble" in k))
    return got


DRIBBLE_WANT = {"SETUP DATA0 dribble 0": "ACK", "data after dribble 0": "OK", "status after dribble 0": "ACK",
                "IN EP1 dribble 0": "DATA0", "SETUP DATA0 dribble 1": "ACK", "data after dribble 1": "OK",
                "status after dribble 1": "ACK", "IN EP1 dribble 1": "DATA1"}


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_dribble_pb(dut):
    got = await dribble_run(dut, unit_for("pb"))
    assert got == DRIBBLE_WANT, got


# ------------------------------------------------------------------ row 22: stores while receiving
def store_text():
    t = pb_text()
    equ = "\n".join(l for l in t.splitlines() if l.startswith(".equ"))
    seg1 = t[t.index("        .org 512"):]
    body = ["        call suset", "        ldi r0, 0x5A", "        ldi r1, 0xA5", "        rxarm", "lp:"]
    body += [f"        st r{i & 1}, 0x{0x40 + i:02X}" for i in range(8)] + ["        jmp lp"]
    return equ + "\n" + "\n".join(body) + "\n" + seg1


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_store_while_rx_pb(dut):
    """test_usb_fs_store_while_rx with the PB unit settings of usb_fs_pb.pe (row 22)."""
    b, h = await bench(dut, attached=True)
    await UsbPBText(store_text(), "pbstore").start(b)
    await Timer(2, unit="us")
    st = await rx_status(b)
    assert st["own"] == 1, st
    pkt = data_packet(P_DATA0, list(range(0x10, 0x10 + 20)))
    await h.send(pkt)
    await Timer(1, unit="us")
    st = await rx_status(b)
    data = await read_rx(b, len(pkt))
    r = await b.xfer([CAP_R, 16] + [0] * 8)
    stored = bytes(r[2:10])
    cocotb.log.info(f"PBFW STORE pb rx {st} data {data.hex()} (sent {bytes(pkt).hex()}) stored {stored.hex()}")
    assert st["done"] == 1 and st["ok"] == 1 and data == bytes(pkt), (st, data.hex())
    assert stored == bytes([0x5A, 0xA5] * 4), stored.hex()


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_short_control_mark(dut):
    """Control without the byte-2 MARK only: a short SETUP or OUT (stale byte 2) is taken."""
    diff = short_cmp(await short_run(dut, unit_for("pbctl_mark")))
    cocotb.log.info(f"PBFW SHORT control_mark differs in {sorted(diff)}")
    assert "S3 SETUP 2 bytes + DATA0" in diff, diff


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pbfw_short_control_len(dut):
    """Control without the length-1 check only: an ACK with one more byte counts as an ACK."""
    diff = short_cmp(await short_run(dut, unit_for("pbctl_len")))
    cocotb.log.info(f"PBFW SHORT control_len differs in {sorted(diff)}")
    assert "S6 ACK+00 then IN" in diff and "S6 ACK+3C then IN" in diff, diff
