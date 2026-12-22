# Protocol Block line mode 에서 rxwait 직후 펌웨어가 읽은 바이트가 보낸 바이트와 같은지 host 위상 8 개에 걸쳐 보는 회귀 시험(EDGE eend 와 SPMH bit 7 의 바이트마다 쓰기)
"""4b R-B (director 11-30): with EDGE bit 4 (eend) the line-mode done comes in the frame-end
clock, but the last byte of an odd-length frame used to be written by the frame-end flush two
clocks later (RX-FLUSH), so a firmware 'ld' right after rxwait could read the old byte
(run_dbg6.log, run_flush_sweep_eend1.log: 4 of 40 one-byte ACKs). SPMH bit 7 (rbw) writes every
received byte in its clock ({byte, 0} for a byte at an even position), so there is no flush.

The firmware fills RX..RX+5 with 0xEE, arms, waits (rxwait), reads RX..RX+5 at once and keeps
them with rxbytes and a count in data RAM. The host sends five packets (odd lengths 3, 1, 5; even
4, 6) at 8 start phases 0..35 ns (two clocks, one hart tick). Judgement: the bytes the firmware
read are the bytes sent, for every packet.

- test_usb_pb_rx_flush_eend_off: eend 0, rbw 0. All same.
- test_usb_pb_rx_flush_eend_rbw: eend 1, rbw 1. All same.
- test_usb_pb_rx_flush_eend_control: eend 1, rbw 0 (the old behaviour, a control that the sweep
  sees the race): at least one packet differs.

The CRC absorber takes a byte in two clocks (a nibble a clock), and with eend the done can come
in the clock after the last byte, while its second nibble is still in the absorber; rxwait then
took crc_ok 0 for a good packet (4b, 11-30: 9 of 80 good DATA0 at 40 phases). crc_ok now counts
that nibble when eend is on. test_usb_pb_rx_crc_eend / _crc_eend_off: 16 good DATA0 packets
(payload 0 to 15 bytes) at 8 phases 0..35 ns; the firmware keeps rxwait's Z (ok) and rxbytes; every
packet must give ok 1 and its length.
The unit settings are those of the 4b PB firmware (firmware/usb_fs_pb.pe, work tree of
07_WT/usb4b); the host presets are tools/line_presets.py 'usb_fs' of the same tree, written out
here so the test needs neither."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test_su_chip import GL  # noqa: E402
import random  # noqa: E402

from test_usb_fs import (P_ACK, P_DATA0, P_IN, T_BIT, assemble, bench, data_packet,  # noqa: E402
                         encode, handshake, token)

# host presets (tools/line_presets.py 'usb_fs', 07_WT/usb4b work tree): LINE_CFG, then LINE_W
HOST_CMDS = [[0x42, 0x00],
             [0x47, 0, 0xFF, 15, 0x01, 0xA0, 0x00, 0x00, 0x01, 0xB0, 0x00, 0x00, 16, 0x01,
              0x00, 0x80, 0x84]]


def su_setup(eend, rbw, sbad=False):
    edge = 0xD0 if eend else 0xC0         # emode 3, bit 4 eend
    spmh = 0x40 | (0x80 if rbw else 0)    # bit 6 qevt, bit 7 rbw
    spvh = 0x40 | (0x10 if sbad else 0)   # bit 6 se_on, bit 4 sbad
    return f"""
        ldi r0, 0x88
        pbwrite PINS, r0            ; txp 0, rxp 0 (D+), lanes released between frames, enabled 1 clock early
        ldi r0, 0x13
        pbwrite CLKC, r0            ; idle level, half-clock units, fine taps
        ldi r0, 8
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite DIVK, r0
        ldi r0, 3
        pbwrite DIVM, r0            ; a bit is 8 + 1/3 half clocks
        ldi r0, 2
        pbwrite 29, r0              ; finit 2
        ldi r0, 0x30
        pbwrite 30, r0              ; FSEL: P0 and P1 take the fine edges (with CLKC bit 0)
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0             ; one segment a bit
        ldi r0, 0xFE
        pbwrite LVL, r0             ; NRZI: a 0 toggles, a 1 keeps
        ldi r0, 0xD6
        pbwrite STUF, r0            ; tx and rx, a 0 after six 1s
        ldi r0, 0x80
        pbwrite SMP, r0             ; receive NRZI
        ldi r0, 0x08
        pbwrite LEN, r0             ; page 2: frame rules
        ldi r0, 0x40
        pbwrite 24, r0              ; XIDX: VAL0
        ldi r0, 0xA5
        pbwrite 25, r0              ; VAL0 = SOF PID
        ldi r0, 0x48
        pbwrite 24, r0
        ldi r0, 0xFF
        pbwrite 25, r0              ; MSK0
        ldi r0, 0x50
        pbwrite 24, r0
        ldi r0, 0
        pbwrite 25, r0              ; POS0 0
        pbwrite 25, r0              ; BAS0 0
        ldi r0, 0x31
        pbwrite 25, r0              ; CFG0: rearm, drop, len 1 (an SOF is not reported)
        ldi r0, 0x60
        pbwrite 24, r0
        ldi r0, 0x63
        pbwrite 25, r0              ; LPAT: report, rearm, both lanes low (EOP)
        ldi r0, 2
        pbwrite 25, r0              ; LRUN 2
        ldi r0, 0x88
        pbwrite LEN, r0             ; page 3
        ldi r0, {spvh:#04x}
        pbwrite 25, r0              ; SPVH: the sync ends on a repeated 0 (K), bit 4 sbad
        ldi r0, {spmh:#04x}
        pbwrite 27, r0              ; SPMH: bit 6 quiet event, bit 7 rbw
        ldi r0, 129
        pbwrite 28, r0              ; QIET 129 clocks (2.6 us of SE0)
        ldi r0, 0x80
        pbwrite LEN, r0             ; page 1
        ldi r0, 3
        pbwrite 25, r0              ; ECNT 3 (as the old unit's three 0 bits)
        ldi r0, 100
        pbwrite 28, r0              ; ENDGAP 100 half clocks
        ldi r0, {edge:#04x}
        pbwrite 24, r0              ; EDGE emode 3, bit 4 eend
        ldi r0, 0x00
        pbwrite LEN, r0             ; page 0, 8-bit words
        ldi r0, 0xD2
        pbwrite 25, r0              ; ITAB1 ACK
        ldi r0, 0x5A
        pbwrite 26, r0              ; ITAB2 NAK
        ldi r0, 0x1E
        pbwrite 27, r0              ; ITAB3 STALL
        ldi r0, 0xAC
        pbwrite CTRL, r0            ; on, table mode, differential, LSB first
"""


def fw(eend, rbw):
    return su_setup(eend, rbw) + """
        ldi r7, 0
lp:     ldi r0, 0xEE
        st r0, 0x20
        st r0, 0x21
        st r0, 0x22
        st r0, 0x23
        st r0, 0x24
        st r0, 0x25
        rxarm
        rxwait
        ld r0, 0x20
        ld r1, 0x21
        ld r2, 0x22
        ld r3, 0x23
        ld r4, 0x24
        ld r5, 0x25
        rxbytes r6
        st r0, 0x00
        st r1, 0x01
        st r2, 0x02
        st r3, 0x03
        st r4, 0x04
        st r5, 0x05
        st r6, 0x06
        addi r7, 1
        st r7, 0x07
        jmp lp
"""


PKTS = [("IN token (3)", token(P_IN, 0x55, 0x3)), ("ACK (1)", handshake(P_ACK)),
        ("DATA0 2 (5)", data_packet(P_DATA0, [0x12, 0x34])),
        ("DATA0 1 (4)", data_packet(P_DATA0, [0x56])),
        ("DATA0 3 (6)", data_packet(P_DATA0, [0x9A, 0xBC, 0xDE]))]


async def sweep(dut, eend, rbw):
    b, h = await bench(dut, attached=True)
    words, _ = assemble(fw(eend, rbw))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x46, 0])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    for c in HOST_CMDS:
        await b.xfer(c)
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 2000)
    bad, k = [], 0
    for off_ns in range(0, 40, 5):              # 8 phases over two clocks (one hart tick)
        for name, p in PKTS:
            k += 1
            t0 = get_sim_time("ps") + 2000000 + off_ns * 1000
            await h.send_states(encode(p), t_start=t0)
            await Timer(int(10 * T_BIT), unit="ps")
            for _ in range(50):
                got = (await b.xfer([0x13, 0] + [0] * 8))[2:]
                if got[7] == (k & 0xFF):
                    break
                await ClockCycles(dut.clk, 50)
            n = len(p)
            read = bytes(got[:min(n, 6)])
            ok = got[7] == (k & 0xFF) and read == bytes(p)[:6] and got[6] == n
            dut._log.info(f"PBRXFLUSH eend {int(eend)} rbw {int(rbw)} phase +{off_ns} ns {name}: "
                          f"sent {bytes(p).hex()}, firmware read {read.hex()} len {got[6]}: "
                          f"{'same' if ok else 'DIFFERENT'}")
            if not ok:
                bad.append((off_ns, name))
    dut._log.info(f"PBRXFLUSH eend {int(eend)} rbw {int(rbw)}: {k} packets, different {len(bad)}: {bad}")
    return bad


@cocotb.test(timeout_time=30, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_flush_eend_off(dut):
    bad = await sweep(dut, eend=False, rbw=False)
    assert not bad, bad


@cocotb.test(timeout_time=30, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_flush_eend_rbw(dut):
    bad = await sweep(dut, eend=True, rbw=True)
    assert not bad, bad


@cocotb.test(timeout_time=30, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_flush_eend_control(dut):
    bad = await sweep(dut, eend=True, rbw=False)
    assert bad, "control: eend without rbw showed no stale byte (the sweep does not reach the race)"


def ok_fw(eend, rbw, sbad=False):
    # arm, wait, keep {ok, len, count} at 0x05..0x07 (rxwait Z = 1: bad CRC)
    return su_setup(eend, rbw, sbad) + """
        ldi r7, 0
lp:     rxarm
        rxwait
        jz bad
        ldi r0, 1
        jmp sv
bad:    ldi r0, 0
sv:     st r0, 0x05
        rxbytes r6
        st r6, 0x06
        addi r7, 1
        st r7, 0x07
        jmp lp
"""


async def ok_run(dut, cases, eend, rbw, sbad=False):
    """cases: (bus states, start phase in ns). Returns [(ok, len)] in order."""
    b, h = await bench(dut, attached=True)
    words, _ = assemble(ok_fw(eend, rbw, sbad))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x46, 0])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    for c in HOST_CMDS:
        await b.xfer(c)
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 2000)
    out = []
    for k, (states, off_ns) in enumerate(cases, 1):
        await h.send_states(states, t_start=get_sim_time("ps") + 2000000 + off_ns * 1000)
        await Timer(int(10 * T_BIT), unit="ps")
        for _ in range(50):
            got = (await b.xfer([0x13, 0] + [0] * 8))[2:]
            if got[7] == (k & 0xFF):
                break
            await ClockCycles(dut.clk, 50)
        assert got[7] == (k & 0xFF), f"no done for case {k}: {list(got)}"
        out.append((got[5], got[6]))
    return out


def crc_pkts():
    rng = random.Random(1130)
    return [data_packet(P_DATA0, [rng.randrange(256) for _ in range(n)]) for n in range(16)]


async def crc_sweep(dut, eend):
    pkts = crc_pkts()
    cases, names = [], []
    for off_ns in range(0, 40, 5):
        for p in pkts:
            cases.append((encode(p), off_ns))
            names.append((off_ns, len(p)))
    res = await ok_run(dut, cases, eend=eend, rbw=True)
    bad = [(nm, r) for nm, r in zip(names, res) if r != (1, nm[1])]
    dut._log.info(f"PBRXCRC eend {int(eend)}: {len(res)} good DATA0 packets, not (ok 1, len) {len(bad)}: {bad}")
    return bad


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_crc_eend(dut):
    bad = await crc_sweep(dut, eend=True)
    assert not bad, bad


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_crc_eend_off(dut):
    bad = await crc_sweep(dut, eend=False)
    assert not bad, bad
