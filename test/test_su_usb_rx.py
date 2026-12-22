# full-speed USB 파형을 Protocol Block 의 edge 재동기 표본(emode 3)으로 받아 보낸 바이트와 비교하는 시험
"""G5-b (PE_SU_ABSORB_PLAN 28.12): receive with edge-resynchronized sampling.

The host model of test_usb_fs.py (written from the USB 2.0 specification) drives P0 (D+) and P1
(D-). The Protocol Block of core 0 receives the line with settings only (no USB in the RTL):
  EDGE emode 3 on lane 0 (D+): a bit is one unit of DIVI 8 + 1/3 half clocks (DIVK 1, DIVM 3),
  every edge restarts the bit with the fraction at finit 0 (bits of 8, 8, 9 half clocks after
  it); ECNT 5 alternating bits then a repeated one end the sync;
  SMP nrzi and STUF rx, ones, 6 undo the line code; the frame-rule lane rule (LPAT 0x23: both
  lanes low, rearm; LRUN 3) ends the frame on SE0, and ENDGAP 100 half clocks without an edge
  ends it otherwise.
Jitter: 2 ns at the nominal rate; 18 ns (TJR1 of 7.1.15.1 is 18.5 ns) at +-0.25 %. Measured with
USBRX_JIT (2026-11-26): at 18 ns the receiver takes all packets for both rates and two seeds,
while a receiver without the fraction (bits of 8 half clocks) or sampling one half clock after the
edge loses packets; at 20 ns the receiver starts to lose packets.
The firmware stores the RXD words of each frame and their count. Each packet must come out as
the packet bytes (PID to CRC). Cases: nominal rate, +0.25 % and -0.25 %
(TFDRATE), with 2 ns uniform edge jitter; the packets start at times unrelated to the clock, so
the edge phase moves over the half clock.
Run: make -B COCOTB_TEST_MODULES=test_su_usb_rx"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench  # noqa: E402
from test_su_chip import GL, mem, start_fw, wait_halt  # noqa: E402
from test_usb import data_packet, token  # noqa: E402
from test_usb_fs import (P_ACK, P_DATA0, P_DATA1, P_SETUP, T_BIT, Host,  # noqa: E402
                         handshake, play)

PACKETS = [
    ("token", token(P_SETUP, 0x15, 0xE)),
    ("DATA0 8", data_packet(P_DATA0, [0x80, 6, 0, 1, 0, 0, 0x40, 0])),
    ("ACK", handshake(P_ACK)),
    ("DATA1 ones", data_packet(P_DATA1, [0xFF] * 6 + [0x7F, 0x3F])),
    ("zero-length", data_packet(P_DATA1, [])),
]


def fw(npkt):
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
        pbwrite 29, r0          ; finit 0: after an edge the bits are 8, 8, 9 half clocks
        ldi r0, 0x56
        pbwrite STUF, r0        ; rx destuff, ones, 6
        ldi r0, 0x80
        pbwrite SMP, r0         ; NRZI
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x60
        pbwrite 24, r0
        ldi r0, 0x23
        pbwrite 25, r0          ; LPAT: rearm, both lanes low
        ldi r0, 3
        pbwrite 25, r0          ; LRUN 3
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1, 8-bit words
        ldi r0, 5
        pbwrite 25, r0          ; ECNT 5
        ldi r0, 100
        pbwrite 28, r0          ; ENDGAP
        ldi r0, 0xC0
        pbwrite 24, r0          ; EDGE emode 3
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, LSB first
        ldi r5, 0x10
        ldi r4, 0xA0
        ldi r3, {npkt}
fr:     ldi r6, 0x01
wf:     pbread r1, STAT
        and r1, r6
        jz wf
        ldi r2, 0
        ldi r6, 0x04
        ldi r7, 0x20
lp:     pbread r1, STAT
        and r1, r6
        jnz chk
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        addi r2, 1
        jmp lp
chk:    pbread r1, FLAG
        and r1, r7
        jz lp
dr:     pbread r1, STAT
        and r1, r6
        jnz done
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        addi r2, 1
        jmp dr
done:   st r2, [r5]
        ldi r1, 0x20
        pbwrite FLAG, r1
        addi r5, 1
        djnz r3, fr
        halt
"""


async def run_case(dut, rate, jit_ns, seed):
    b = Bench(dut)
    await b.start()
    h = Host(b, rate=rate, jit_ns=jit_ns, seed=seed, attached=True)
    await ClockCycles(dut.clk, 5)
    await start_fw(b, fw(len(PACKETS)))
    await ClockCycles(dut.clk, 600)
    for k, (name, pkt) in enumerate(PACKETS):
        await Timer(1000 + 7919 * k + 131 * seed, "ps")     # start phase unrelated to the clock
        await play(h, pkt)
        await Timer(int(6 * T_BIT), "ps")
    await wait_halt(b, timeout_us=200)
    cnt = await mem(b, 0x10, len(PACKETS))
    flat = await mem(b, 0xA0, sum(cnt))
    got, i = [], 0
    for c in cnt:
        got.append(bytes(flat[i:i + c]))
        i += c
    bad = []
    for (name, pkt), g in zip(PACKETS, got):
        if g != bytes(pkt):
            bad.append(f"pb {name}: {g.hex()} want {bytes(pkt).hex()}")
    dut._log.info(f"SU USB RX rate {rate * 100:+.2f} % jitter {jit_ns} ns: words {cnt}, "
                  f"packets equal to the bytes sent {len(PACKETS) - len(bad)} of {len(PACKETS)}")
    assert not bad, bad


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL or not os.environ.get("USBRX_JIT"))
async def test_su_usb_rx_probe(dut):
    """Experiment only (USBRX_JIT, USBRX_RATE, USBRX_SEED): one case with the given jitter."""
    await run_case(dut, float(os.environ.get("USBRX_RATE", "0")), float(os.environ["USBRX_JIT"]),
                   int(os.environ.get("USBRX_SEED", "7")))


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_usb_rx_nominal(dut):
    """Nominal rate, 2 ns jitter: every packet's bytes."""
    await run_case(dut, 0.0, 2.0, 1)


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_usb_rx_fast(dut):
    """+0.25 % (the fastest full-speed source), 18 ns uniform edge jitter (TJR1 is 18.5 ns)."""
    await run_case(dut, 0.0025, 18.0, 8)


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_usb_rx_slow(dut):
    """-0.25 % (the slowest full-speed source), 18 ns uniform edge jitter."""
    await run_case(dut, -0.0025, 18.0, 7)
