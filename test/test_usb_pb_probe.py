# USB full-speed 파형에서 Protocol Block(emode 3)의 수신 끝(done) 시각과 bus reset 검출 시각을 재는 측정 시험(4b)
"""4b receive end and bus reset of the Protocol Block (PE_SU_ABSORB_PLAN 31.4, director 11-30 (3),
(4), A1, B). Run: make -B COCOTB_TEST_MODULES=test_usb_pb_probe

The host model of test_usb_fs drives P0 (D+) and P1 (D-); the Protocol Block of core 0 receives
the line with the settings of test_su_usb_rx (EDGE emode 3, lane rule LPAT 0x23 both lanes low
with rearm, 0x63 with report as well when EDGE bit 4 is set; LRUN 2). Times are taken against
the host's SE0-to-J of each EOP (t_eop):
  PB done   = the clock where su_fre is high, plus one clock (su_rxdone, src/project.v) unless
              EDGE bit 4 is set (then the receive ends in that clock, src/project.v rx_done).
Then a bus reset (20 us of SE0 from idle J): how many PB frame ends there are, and the PB quiet
events (SPMH bit 6, QIET 129 on D+).
The judgements are the pre-registered ones of the 4b work notes (2026-11-30 01:5x), each with
a control that clears the bit. Until step 4 they compared each packet with a dedicated receiver
on the same waveform; that receiver is gone, and its done times on these 20 packets, -1.120 to
-0.960 bit after the host's SE0-to-J (measured on b8d62230), are the bound REF_DONE_BIT below.
Numbers are printed as 'USBPB ...' lines."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench, CLK_PS  # noqa: E402
from test_su_chip import start_fw  # noqa: E402
from test_su_usb_rx import PACKETS  # noqa: E402
from test_usb_fs import SE0, J, T_BIT, Host, play  # noqa: E402

QIET = 129
# The latest receive end of the dedicated receiver of RTL_REV 0x0A and before on the 20 packets
# of probe() (b8d62230, 2026-11-30: -1.120 to -0.960 bit after the host's SE0-to-J).
REF_DONE_BIT = -0.960


def fw(LRUN, EEND, QEVT):
    return f"""
        ldi r0, 0xC0
        pbwrite PINS, r0        ; rxp 0 (D+), txp 4, lanes released
        ldi r0, 8
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite DIVK, r0
        ldi r0, 3
        pbwrite DIVM, r0
        ldi r0, 0
        pbwrite 29, r0          ; finit 0
        ldi r0, 0x56
        pbwrite STUF, r0        ; rx destuff, ones, 6
        ldi r0, 0x80
        pbwrite SMP, r0         ; NRZI
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x60
        pbwrite 24, r0
        ldi r0, {0x63 if EEND else 0x23}
        pbwrite 25, r0          ; LPAT: rearm (and report with eend), both lanes low
        ldi r0, {LRUN}
        pbwrite 25, r0          ; LRUN
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, {QIET}
        pbwrite 28, r0          ; QIET on lane rxp (D+)
        ldi r0, {0x40 if QEVT else 0}
        pbwrite 27, r0          ; SPMH: bit 6 quiet event
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1, 8-bit words
        ldi r0, 5
        pbwrite 25, r0          ; ECNT 5
        ldi r0, 100
        pbwrite 28, r0          ; ENDGAP
        ldi r0, {0xD0 if EEND else 0xC0}
        pbwrite 24, r0          ; EDGE emode 3 (bit 4: eend)
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, LSB first
        halt
"""


async def probe(dut, LRUN, EEND, QEVT):
    """Returns (rows, reset): rows (name, phase, PB done bit) per packet; reset (PB frame ends,
    quiet events us, quiet events before the SE0)."""
    up = dut.user_project
    b = Bench(dut)
    await b.start()
    h = Host(b, attached=True)
    await ClockCycles(dut.clk, 5)
    await start_fw(b, fw(LRUN, EEND, QEVT))
    await ClockCycles(dut.clk, 600)
    ev = {"fre": [], "q": [], "qev": []}

    try:
        qev = up.su_qev                     # absent before 4b B: no quiet event to watch
    except AttributeError:
        qev = None

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            t = get_sim_time("ps")
            if int(up.su_fre.value):
                ev["fre"].append(t)
            if int(up.u_pblock.q_cnt.value) + 1 == QIET:
                ev["q"].append(t)
            if qev is not None and int(qev.value):
                ev["qev"].append(t)
    m = cocotb.start_soon(mon())
    rows = []
    for k in range(4):                      # start phases unrelated to the clock
        for name, pkt in PACKETS:
            await Timer(1000 + 7919 * k + 131 * len(rows), "ps")
            f0 = len(ev["fre"])
            await play(h, pkt)
            t_eop = h.last_end
            await Timer(int(6 * T_BIT), "ps")
            fres = [t for t in ev["fre"][f0:] if t > t_eop - 4 * T_BIT]
            assert len(fres) == 1, (name, fres, t_eop)
            lag = 0 if EEND else CLK_PS
            d_pb = (fres[0] + lag - t_eop) / T_BIT
            rows.append((name, k, d_pb))
    for r in rows:
        dut._log.info(f"USBPB DONE LRUN {LRUN} eend {EEND} {r[0]:12s} phase {r[1]}: PB {r[2]:+.3f} bit")
    dut._log.info(f"USBPB DONE LRUN {LRUN} eend {EEND} summary: {len(rows)} packets, PB {min(r[2] for r in rows):+.3f}.."
                  f"{max(r[2] for r in rows):+.3f} bit after the host's SE0-to-J (REF_DONE_BIT {REF_DONE_BIT:+.3f})")
    # bus reset: 20 us of SE0 from idle J
    await Timer(5, "us")
    f0, q0, e0 = len(ev["fre"]), len(ev["q"]), len(ev["qev"])
    idle_qev = [t for t in ev["qev"] if t < get_sim_time("ps")]
    h.driving = True
    h.drive(SE0)
    t_se0 = get_sim_time("ps")
    await Timer(20, "us")
    h.drive(J)
    h.driving = False
    await Timer(5, "us")
    fres = [(t - t_se0) / 1e6 for t in ev["fre"][f0:]]
    qs = [(t + CLK_PS - t_se0) / 1e6 for t in ev["q"][q0:] if t > t_se0]
    qe = [(t + (0 if EEND else CLK_PS) - t_se0) / 1e6 for t in ev["qev"][e0:]]
    dut._log.info(f"USBPB RESET 20 us SE0: PB frame ends {len(fres)} {[round(x, 3) for x in fres]}; quiet flag (QIET {QIET}) would set at "
                  f"{[round(x, 3) for x in qs[:3]]} us after the SE0 began; quiet events (qevt {QEVT}) {len(qe)} "
                  f"at {[round(x, 3) for x in qe]} us (receive done; before the SE0, in idle J: {len(idle_qev)})")
    m.cancel()
    return rows, (fres, qe, len(idle_qev))


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_pb_done_eend(dut):
    """4b A1 (pre-registered 2026-11-30 01:5x): with LRUN 2 and EDGE bit 4, the PB receive end is
    not later than REF_DONE_BIT in any of the 20 packets."""
    rows, _ = await probe(dut, 2, 1, 0)
    assert max(r[2] for r in rows) <= REF_DONE_BIT, [round(r[2], 3) for r in rows]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_pb_done_control(dut):
    """Control of test_usb_pb_done_eend: the same with EDGE bit 4 clear is later than REF_DONE_BIT
    in some packet (measured -0.720 to -0.560 bit), so the judgement sees the difference."""
    rows, _ = await probe(dut, 2, 0, 0)
    assert max(r[2] for r in rows) > REF_DONE_BIT, [round(r[2], 3) for r in rows]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_pb_reset_qevt(dut):
    """4b B (pre-registered 2026-11-30 01:5x): with SPMH bit 6 and QIET 129, 20 us of SE0 give one
    quiet event 2.60 to 2.70 us after the SE0 began, none in idle J; with the bit clear, none
    (control)."""
    _, (fres, qe, idle) = await probe(dut, 2, 1, 1)
    assert len(qe) == 1 and 2.60 <= qe[0] <= 2.70 and idle == 0, (qe, idle)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_usb_pb_reset_control(dut):
    """Control of test_usb_pb_reset_qevt: SPMH bit 6 clear, no quiet event and no frame end."""
    _, (fres, qe, idle) = await probe(dut, 2, 1, 0)
    assert qe == [] and fres == [] and idle == 0, (qe, fres, idle)
