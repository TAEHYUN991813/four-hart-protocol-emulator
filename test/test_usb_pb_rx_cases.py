# USB full-speed 파형으로 Protocol Block(emode 3) 수신을 stuffing 값 오류, duty-cycle distortion, 늦은 무장(SYNC 앞부분 잘림)에서 재는 측정 시험
"""4b rows 16, 8 and the late-arming row (director 11-30), measured before the PB firmware: the
Protocol Block of core 0 (the settings of test_su_usb_rx, FIFO receive, ECNT from the case) takes
the waveform from the host model of test_usb_fs. Pre-registered in the 4b work notes (11-30 02:2x).

- test_usb_pb_rx_stuff_value: DATA0 [0x3F, 0x00, 0x11] with its first stuff bit sent as 1 instead of 0.
- test_usb_pb_rx_dcd: duty-cycle distortion 0 to 20 ns at -0.25 % and +0.25 %, three packets.
- test_usb_pb_rx_late_arm: the first k SYNC states (k = 0..6) replaced by idle J, ECNT 5 and 3.
- test_usb_pb_rx_stuff_value_line(_sbad): row 16 in line mode (the 4b PB settings of
  test_usb_pb_rx_flush, eend and rbw on): the same wrong stuff bit and the same packet sent right,
  each at 8 host phases 0..35 ns. With SPVH bit 4 (sbad) the wrong one gives ok 0; without it
  ok 1 (its CRC16 is right). The right one gives ok 1 in both.
Numbers are printed as 'USBPBRX ...' lines; the asserts are those inside the specification
(DCD 9.25 ns, k = 0)."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench  # noqa: E402
from test_su_chip import GL, mem, start_fw, wait_halt  # noqa: E402
from test_su_usb_rx import fw as usb_rx_fw  # noqa: E402
from test_usb import SYNC_BITS, bits_lsb, data_packet, encode, stuff, token  # noqa: E402
from test_usb_fs import J, K, SE0, T_BIT, P_DATA0, P_DATA1, P_IN, Host, play  # noqa: E402
from test_usb_pb_rx_flush import ok_run  # noqa: E402

MARGIN_PKTS = [data_packet(P_DATA0, [0xFF, 0xFF, 0x00, 0x55, 0xAA, 0x0F, 0xF0, 0x3C]),
               token(P_IN, 0x55, 0x3), data_packet(P_DATA1, [0x01, 0x80] * 4)]


def fw(npkt, ecnt=5, flag_at=None):
    text = usb_rx_fw(npkt)
    a = "        ldi r0, 5\n        pbwrite 25, r0          ; ECNT 5"
    assert text.count(a) == 1
    text = text.replace(a, f"        ldi r0, {ecnt}\n        pbwrite 25, r0          ; ECNT")
    if flag_at is not None:                   # keep FLAG after the first frame at flag_at
        a = "done:   st r2, [r5]"
        assert text.count(a) == 1
        text = text.replace(a, f"done:   pbread r1, FLAG\n        st r1, {flag_at}\n        st r2, [r5]")
    return text


def states_of(bits):
    state, out = J, []
    for b in bits:
        if b == 0:
            state = K if state == J else J
        out.append(state)
    return out + [SE0, SE0, J]


async def bench(dut):
    b = Bench(dut)
    await b.start()
    h = Host(b, attached=True)
    await ClockCycles(dut.clk, 5)
    return b, h


async def load(b, npkt, **kw):
    await start_fw(b, fw(npkt, **kw))     # stop, load, soft reset: the unit starts from reset
    await ClockCycles(b.dut.clk, 600)


async def pb_frames(b, n):
    cnt = await mem(b, 0x10, n)
    flat = await mem(b, 0xA0, sum(cnt)) if sum(cnt) else []
    out, i = [], 0
    for c in cnt:
        out.append(bytes(flat[i:i + c]))
        i += c
    return out


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_stuff_value(dut):
    # 0x3F: six 1s, the stuffed 0, then 0s: sent as 1 the run is seven 1s (583 ns), shorter
    # than ENDGAP (100 half clocks, 1 us), so only the stuff bit is wrong; the CRC16 is right
    pkt = data_packet(P_DATA0, [0x3F, 0x00, 0x11])
    bits = stuff(SYNC_BITS + bits_lsb(pkt))
    ones, pos = 0, None
    for i, x in enumerate(bits):           # the first stuffed 0: the bit after six 1s
        if ones == 6:
            pos = i
            break
        ones = ones + 1 if x else 0
    assert pos is not None and bits[pos] == 0
    bad = bits[:pos] + [1] + bits[pos + 1:]
    b, h = await bench(dut)
    await load(b, 1, flag_at=0x18)
    await play(h, states=states_of(bad))
    await Timer(int(6 * T_BIT), "ps")
    await wait_halt(b, timeout_us=200)
    got = (await pb_frames(b, 1))[0]
    flag = (await mem(b, 0x18, 1))[0]
    dut._log.info(f"USBPBRX STUFF value: bit {pos} sent as 1; PB bytes {got.hex()} (sent {bytes(pkt).hex()}), "
                  f"FLAG {flag:#04x} (serr bit 0 {flag & 1})")


async def margin_point(dut, b, h, rate, dcd):
    h.bit = T_BIT / (1 + rate)
    h.dcd = dcd * 1000
    for p in MARGIN_PKTS:
        await play(h, p)
        await Timer(int(6 * T_BIT), "ps")


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_dcd(dut):
    res = {}
    b, h = await bench(dut)
    for rate in (-0.0025, +0.0025):
        for dcd in (0, 5, 9.25, 12.5, 15, 17.5, 20):
            await load(b, len(MARGIN_PKTS))
            await margin_point(dut, b, h, rate, dcd)
            try:
                await wait_halt(b, timeout_us=300)
                got = await pb_frames(b, len(MARGIN_PKTS))
                pb_ok = got == [bytes(p) for p in MARGIN_PKTS]
            except AssertionError:          # a frame lost: the firmware still waits for it
                pb_ok = False
            res[(rate, dcd)] = pb_ok
            dut._log.info(f"USBPBRX DCD rate {rate * 100:+.2f} % dcd +-{dcd:5.2f} ns: "
                          f"PB {'pass' if pb_ok else 'FAIL'}")
    assert all(res[(r, d)] for r in (-0.0025, 0.0025) for d in (0, 5, 9.25)), res


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_late_arm(dut):
    pkt = data_packet(P_DATA1, [0x12, 0x34])
    full = encode(pkt)
    res = {}
    b, h = await bench(dut)
    for ecnt in (5, 3):
        for k in range(7):
            h.bit, h.dcd = T_BIT, 0
            await load(b, 1, ecnt=ecnt)
            st_ = [J] * k + full[k:]
            await play(h, states=st_)
            await Timer(int(6 * T_BIT), "ps")
            # a second, whole packet: if the PB missed the first, this one is its first frame
            await play(h, data_packet(P_DATA0, [0x56]))
            await Timer(int(6 * T_BIT), "ps")
            await wait_halt(b, timeout_us=300)
            got = (await pb_frames(b, 1))[0]
            pb_ok = got == bytes(pkt)
            res[(ecnt, k)] = pb_ok
            dut._log.info(f"USBPBRX LATE ECNT {ecnt} first {k} SYNC states lost: "
                          f"PB {'takes' if pb_ok else 'misses'} (PB first frame {got.hex()})")
    assert res[(5, 0)] and res[(3, 0)], res


async def stuff_line(dut, sbad):
    pkt = data_packet(P_DATA0, [0x3F, 0x00, 0x11])
    bits = stuff(SYNC_BITS + bits_lsb(pkt))
    ones, pos = 0, None
    for i, x in enumerate(bits):           # the first stuffed 0, as in test_usb_pb_rx_stuff_value
        if ones == 6:
            pos = i
            break
        ones = ones + 1 if x else 0
    assert pos is not None and bits[pos] == 0
    bad = states_of(bits[:pos] + [1] + bits[pos + 1:])
    cases = [(st, ph) for ph in range(0, 40, 5) for st in (bad, encode(pkt))]
    res = await ok_run(dut, cases, eend=True, rbw=True, sbad=sbad)
    dut._log.info(f"USBPBRX STUFF line sbad {int(sbad)}: bit {pos} sent as 1, (ok, len) by phase "
                  f"0..35 ns: wrong {res[0::2]}, right {res[1::2]} (sent len {len(pkt)})")
    return res[0::2], res[1::2], len(pkt)


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_stuff_value_line(dut):
    wrong, right, n = await stuff_line(dut, sbad=False)
    assert wrong == [(1, n)] * 8 and right == [(1, n)] * 8, (wrong, right)   # the CRC16 alone


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_usb_pb_rx_stuff_value_line_sbad(dut):
    wrong, right, n = await stuff_line(dut, sbad=True)
    assert wrong == [(0, n)] * 8 and right == [(1, n)] * 8, (wrong, right)   # ok 0: a stuffing error
