# 반복 bit 값으로만 sync 가 끝나는 설정(SPVH bit 6, 5)을 USB full-speed 의 깨진 SYNC(끝이 JJ)로 재는 칩 시험
"""4b feature 3 (PE_SU_ABSORB_PLAN 31.4, director 11-30): the value of the repeated bit that ends
the sync (SPVH bit 6 se_on, bit 5 se_val, page 3), in EDGE emode 3 on the chip pins.

USB full speed ends SYNC on a repeated K (KJKJKJKK, 7.1.10). A SYNC whose repeat is in J (seven
alternating states, then J J) is broken: a receiver hunts on and stores nothing. The Protocol
Block with the settings of test_su_usb_rx ends its sync on any repeated bit, so without se_on it
takes the bytes after the broken SYNC as a packet; with se_on and se_val 0 (K: D+ low) it hunts
on, and the next good packet is its first frame.
Cases (host model of test_usb_fs on P0/P1):
  se_on 1: packet A with the broken SYNC, then packet B: the PB's first frame is B;
  se_on 0 (control): the PB's first frame is A.
Run: make -B COCOTB_TEST_MODULES=test_su_sync_end"""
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
from test_usb import data_packet, encode  # noqa: E402
from test_usb_fs import J, K, SE0, T_BIT, P_DATA0, P_DATA1, Host, play  # noqa: E402

PKT_A = data_packet(P_DATA0, [0x11, 0x22, 0x33])
PKT_B = data_packet(P_DATA1, [0x44, 0x55])


def broken_sync(packet):
    """States of the packet with its SYNC ending on J J instead of K K: seven alternating states
    K J K J K J K, then J (one more alternation) and J (the repeat), then the data states
    swapped J <-> K, so every transition after the SYNC is the same as in the good packet."""
    st = encode(packet)
    assert st[:8] == [K, J, K, J, K, J, K, K], st[:8]
    swap = {J: K, K: J, SE0: SE0}
    body = [swap[s] for s in st[8:-3]]
    return [K, J, K, J, K, J, K, J, J] + body + st[-3:]


def fw_se(se_on):
    text = usb_rx_fw(1)
    spvh = 0x40 if se_on else 0x00            # se_on, se_val 0 (K: D+ low)
    a = "        ldi r0, 0x84\n        pbwrite CTRL, r0        ; on, LSB first"
    assert text.count(a) == 1
    return text.replace(a, f"""        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, {spvh}
        pbwrite 25, r0          ; SPVH: se_on, se_val
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1, 8-bit words
{a}""")


async def run(dut, se_on):
    b = Bench(dut)
    await b.start()
    h = Host(b, attached=True)
    await ClockCycles(dut.clk, 5)
    await start_fw(b, fw_se(se_on))
    await ClockCycles(dut.clk, 600)
    await Timer(1000, "ps")
    await play(h, states=broken_sync(PKT_A))
    await Timer(int(6 * T_BIT), "ps")
    await play(h, PKT_B)
    await Timer(int(6 * T_BIT), "ps")
    await wait_halt(b, timeout_us=200)
    n = (await mem(b, 0x10, 1))[0]
    got = bytes(await mem(b, 0xA0, n))
    dut._log.info(f"SU SYNC END se_on {se_on}: PB first frame {got.hex()} "
                  f"(A {bytes(PKT_A).hex()}, B {bytes(PKT_B).hex()})")
    return got


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_su_sync_end_value(dut):
    """se_on 1, se_val 0: the broken SYNC is not a sync for the PB."""
    got = await run(dut, True)
    assert got == bytes(PKT_B), got.hex()


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
async def test_su_sync_end_control(dut):
    """Control: se_on 0 (the behaviour before 4b), the PB takes the bytes after the broken SYNC."""
    got = await run(dut, False)
    assert got == bytes(PKT_A), got.hex()
