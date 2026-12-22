# 칩 host 명령(LINE_W, FRAME_W, FRAME_TX, RX_ARM, RX_STATUS)으로 Protocol Block 의 line mode 송수신과 옛 장치와의 병행 규칙을 핀에서 판정하는 시험
"""G1/G2/G3 in the chip (PE_SU_ABSORB_PLAN 31.1): the line mode of the Protocol Block of core 0
reached through the host commands, on the frame buffer the old line units use.

- test_su_linemode_tx: the firmware sets the unit (table mode, one segment a bit of 4 clocks,
  TX on P4, lanes released between frames); the host writes six bytes with FRAME_W, the line
  setting fb_tx with LINE_W (0x47) and starts with FRAME_TX: P4 shows the six bytes, LSB first.
- test_su_linemode_rx: the firmware sets EDGE emode 3 on P6 (8 half clocks a bit, sync of
  alternating bits, ENDGAP 40 = 5 bits); the host sets fb_rx with LINE_W and arms with RX_ARM; the bench
  sends a frame: RX_STATUS says done with the length, and the buffer holds the bytes (CAP_R).
- test_su_linemode_one_unit: the old USB unit is selected (LINE_CFG bit 4) and the Protocol
  Block's TX lane is P0, a pin of the USB unit. With fb_tx on, FRAME_TX runs the Protocol Block
  only (the USB unit stays idle); with fb_tx off, the same FRAME_TX runs the USB unit only. The
  outputs never hold X, and the pad rule holds (one driver per pin: the director's condition
  (c) of 2026-11-26).
- test_su_linemode_rx_status_clear: RX_ARM, arm or cancel, clears done, ok and len of RX_STATUS,
  and ok reads 0 while done is 0, as for the old receivers (4c R-3).
- test_su_linemode_rx_buffer_interlocks, test_su_linemode_fw_buffer_ownership: with rx_lock
  (line setting 10 TXBASE bit 6) on, while a line-mode receive is armed, FRAME_W and a hart's frame
  buffer store are dropped, as are FRAME_TX and a capture arm, as for the old receivers (4c M, M2).
- test_su_linemode_rx_buffer_unlocked: with rx_lock off (the default) FRAME_W and a hart's store
  land while the receive is armed, as before 4c M; FRAME_TX and a capture arm are still ignored (4c M2).
Run: make -B COCOTB_TEST_MODULES=test_su_linemode"""
import itertools
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_su_chip import GL, PadWatch, mem, start_fw, wait_halt  # noqa: E402
from test_usb_fs import CAP_R, LINE_CFG, RX_ARM, RX_STATUS, FRAME_TX, FRAME_W  # noqa: E402

LINE_W = 0x47
DATA = [0x3C, 0xA5, 0x0F, 0x81, 0x00, 0xFF]
# for NRZ receive the frame ends on ENDGAP: the data's longest run must be shorter than ENDGAP and
# the bits taken after the last byte (ENDGAP) fewer than a word, so runs of at most 4 bits here
RX_DATA = [0x3C, 0xA5, 0x96, 0x69, 0x5A, 0xA5]

TX_FW = """
        ldi r0, {pins}
        pbwrite PINS, r0
        ldi r0, 4
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        pbwrite LEN, r0
        ldi r0, 0xDC
        pbwrite LVL, r0
        ldi r0, 0xA4
        pbwrite CTRL, r0        ; on, table, LSB first
        halt
"""

RX_FW = """
        ldi r0, 0x86
        pbwrite PINS, r0        ; rxp 6, lanes released
        ldi r0, 8
        pbwrite DIVI, r0
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1, 8-bit words
        ldi r0, 4
        pbwrite 25, r0          ; ECNT 4
        ldi r0, 40
        pbwrite 28, r0          ; ENDGAP 40 half clocks (5 bits)
        ldi r0, 0xC0
        pbwrite 24, r0          ; EDGE emode 3
        ldi r0, 0x84
        pbwrite CTRL, r0
        halt
"""


async def eth_w(b, data):
    words = list(data) + [0] * (len(data) & 1)
    await b.xfer([FRAME_W, 0] + words)


async def capture_bits(dut, pin, nbits, clocks=4000):
    """P<pin> levels at the middle of each 4-clock bit from the clock the pin is first enabled."""
    out, start, c = [], None, 0
    while c < clocks and len(out) < nbits:
        await RisingEdge(dut.clk)
        await ReadOnly()
        oe = int(dut.uio_oe.value) >> pin & 1
        if start is None and oe:
            start = c
        if start is not None and (c - start) % 4 == 2:
            out.append(int(dut.uio_out.value) >> pin & 1)
        c += 1
    return out


def bits_of(data):
    return [x >> i & 1 for x in data for i in range(8)]


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_tx(dut):
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, TX_FW.format(pins=0xC6))
    await wait_halt(b)
    await eth_w(b, DATA)
    await b.xfer([LINE_W, 0, 0x80])          # lcfg: fb_tx
    await b.xfer([LINE_W, 10, 0])            # txbase word 0
    t = cocotb.start_soon(capture_bits(dut, 4, 8 * len(DATA)))
    await b.xfer([FRAME_TX, len(DATA)])
    bits = await t
    await Timer(1, "ns")
    dut._log.info(f"SU LINEMODE tx: {len(bits)} bits on P4, equal to the buffer bytes {bits == bits_of(DATA)}")
    pads.check(dut._log.info, "line mode tx")
    assert bits == bits_of(DATA), bits


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx(dut):
    b = Bench(dut)
    await b.start()
    rw = ReplaceWatch(dut)
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.xfer([RX_ARM, 1])
    st0 = (await b.xfer([RX_STATUS, 0, 0]))[1]
    await ClockCycles(dut.clk, 20)
    level = 1
    seq = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(RX_DATA)
    run = longest = 1
    for a, c in zip(seq, seq[1:]):
        run = run + 1 if a == c else 1
        longest = max(longest, run)
    assert longest <= 4, longest
    for bit in seq:
        if bit != level:
            b.drive(6, bit)
            level = bit
        await Timer(80, "ns")
    await Timer(3, "us")                      # quiet: ENDGAP ends the frame
    r = await b.xfer([RX_STATUS, 0, 0])
    hi, lo = r[1], r[2]
    own, done, ok, ln = hi >> 7 & 1, hi >> 6 & 1, hi >> 5 & 1, (hi & 7) << 8 | lo
    buf = (await b.xfer([CAP_R, 0] + [0] * len(RX_DATA)))[2:2 + len(RX_DATA)]
    dut._log.info(f"SU LINEMODE rx: armed own {st0 >> 7 & 1}; then own {own} done {done} ok {ok} len {ln}, "
                  f"buffer {[hex(x) for x in buf]}")
    assert st0 >> 7 & 1 == 1 and own == 0 and done == 1 and ln == len(RX_DATA) and list(buf) == RX_DATA, (st0, hi, lo, buf)
    rw.check(dut._log.info)


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_one_unit(dut):
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, TX_FW.format(pins=0x86))  # TX lane P0, released between frames
    await wait_halt(b)
    await b.xfer([LINE_CFG, 0x20])              # selected the RMII unit before step 4; now no unit
    await eth_w(b, DATA)
    u = dut.user_project
    res = {}
    for name, lcfg in (("fb_tx on", 0x80), ("fb_tx off", 0x00)):
        await b.xfer([LINE_W, 0, lcfg])
        seen, xs, moves = {"su": 0, "busy": 0}, 0, 0

        async def watch():
            nonlocal xs, moves
            last = None
            for _ in range(3000):
                await RisingEdge(dut.clk)
                await ReadOnly()
                seen["su"] |= int(u.su_fbbusy.value)
                seen["busy"] |= int(u.tx_busy.value)
                xs += not (dut.uio_out.value.is_resolvable and dut.uio_oe.value.is_resolvable)
                pins = (str(dut.uo_out.value), str(dut.uio_out.value), str(dut.uio_oe.value))
                moves += last is not None and pins != last
                last = pins

        t = cocotb.start_soon(watch())
        await b.xfer([FRAME_TX, len(DATA)])
        await t
        await Timer(1, "ns")
        res[name] = (seen["su"], seen["busy"], xs, moves)
        await ClockCycles(dut.clk, 3000)
    dut._log.info(f"SU LINEMODE one unit per command (Protocol Block busy, FRAME_TX busy (tx_busy), X samples, "
                  f"clocks with a uo/uio pin change): {res}")
    pads.check(dut._log.info, "one unit")
    # Protocol Block side (unchanged): with fb_tx on it sends, no X. Other side (step 4, director 12-04):
    # with fb_tx off the FRAME_TX reaches no unit: tx_busy never 1 and no uo/uio pin moves.
    assert res["fb_tx on"][0] == 1 and res["fb_tx on"][2] == 0, res
    assert res["fb_tx off"] == (0, 0, 0, 0), res



class ReplaceWatch:
    """Simulation-only counter (director 11-26, L4b environment condition): clocks in which the
    Protocol Block's buffer write held the clock before (fb_we with the port busy, shm_wfull)
    is replaced by a different word, i.e. a received word lost because the shared memory's
    write queue did not take it within one word time. Every line-mode receive test asserts 0."""

    def __init__(self, dut):
        self.dut, self.n, self.held = dut, 0, 0
        self.task = cocotb.start_soon(self.run())

    async def run(self):
        u = self.dut.user_project
        prev = None
        while True:
            await RisingEdge(self.dut.clk)
            await ReadOnly()
            we, busy = int(u.su_fbwe.value), int(u.shm_wfull.value)
            cur = (int(u.su_fbwaddr.value), int(u.su_fbwdata.value))
            if prev is not None and prev[0] and prev[1] and we:
                self.held += 1
                if cur != prev[2]:
                    self.n += 1
            prev = (we, busy, cur)

    def check(self, log, stress=False):
        """No replaced word ever. A stress test (stress=True, the port contended on purpose) also
        needs held clocks: with none the stress did not happen and the result is INCOMPLETE, not a
        pass. Other tests report "no stress" (director 11-26)."""
        self.task.cancel()
        verdict = "no stress" if self.held == 0 else "stressed"
        log(f"SU LINEMODE replace watch: held write clocks {self.held}, words replaced while held {self.n} ({verdict})")
        assert self.n == 0, f"{self.n} received words replaced while the write port was busy"
        assert not stress or self.held > 0, "INCOMPLETE: the write port was never busy, the stress did not happen"


async def run_watch(dut, clocks, sigs):
    """Clocks in which each named top-level signal was 1, and clocks with all of them at 1."""
    u = dut.user_project
    seen, both = {s: 0 for s in sigs}, 0
    for _ in range(clocks):
        await RisingEdge(dut.clk)
        await ReadOnly()
        v = {s: int(getattr(u, s).value) for s in sigs}
        for s in sigs:
            seen[s] += v[s]
        both += all(v.values())
    await Timer(1, "ns")
    return seen, both


@cocotb.test(timeout_time=120, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_switch_waits(dut):
    """Review of 78b5b8c8 (sub2, probe_lm_overlap.py): a LINE_W that would switch a command away
    while a unit sends, or while a receive is armed, is not taken (the unit's cfg_late is set);
    once the line is idle the same write is taken. Since step 4 (pe_rmii removed, director 12-04)
    the unit that sends or holds the receive is the Protocol Block itself (cfg_hold = l_busy ||
    rx_own in project.v): fb_tx off is refused during its frame (lcfg stays 0x80) and taken after
    it; fb_rx off is refused while its receive is armed (lcfg stays 0x40) and taken after the
    cancel."""
    b = Bench(dut)
    await b.start()
    await start_fw(b, TX_FW.format(pins=0x86))
    await wait_halt(b)
    u = dut.user_project
    await b.xfer([LINE_CFG, 0x20])                       # the RMII unit before step 4: no unit now
    await eth_w(b, list(range(1, 41)))
    await b.xfer([LINE_W, 0, 0x80])                     # idle: fb_tx on
    t = cocotb.start_soon(run_watch(dut, 9000, ["su_fbbusy"]))
    await b.xfer([FRAME_TX, 40])
    await ClockCycles(dut.clk, 50)
    assert int(u.su_fbbusy.value), "the Protocol Block did not start"
    await b.xfer([LINE_W, 0, 0x00])                     # during its frame: refused
    late, lcfg = int(u.u_pblock.cfg_late.value), int(u.u_pblock.lcfg.value)
    seen, _ = await t
    busy_end = int(u.su_fbbusy.value)
    await b.xfer([LINE_W, 15, 0])                       # clears cfg_late
    await b.xfer([LINE_W, 0, 0x00])                     # idle: taken
    taken = int(u.u_pblock.lcfg.value)
    # receive: the Protocol Block armed (fb_rx, EDGE emode 3), then fb_rx off refused
    await start_fw(b, RX_FW)
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    armed = int(u.su_rxarm.value)
    await b.xfer([LINE_W, 0, 0x00])
    rx_late, rx_lcfg = int(u.u_pblock.cfg_late.value), int(u.u_pblock.lcfg.value)
    await b.xfer([RX_ARM, 0])
    await ClockCycles(dut.clk, 20)
    await b.xfer([LINE_W, 15, 0])
    await b.xfer([LINE_W, 0, 0x00])                     # after the cancel: taken
    rx_taken = int(u.u_pblock.lcfg.value)
    dut._log.info(f"SU LINEMODE switch waits: during the PB frame cfg_late {late} lcfg {lcfg:#x}; busy clocks "
                  f"{seen}, busy at the end {busy_end}; idle write lcfg {taken:#x}; PB receive armed {armed}: "
                  f"cfg_late {rx_late} lcfg {rx_lcfg:#x}; after the cancel lcfg {rx_taken:#x}")
    assert late == 1 and lcfg == 0x80 and seen["su_fbbusy"] > 0 and busy_end == 0 and taken == 0x00
    assert armed == 1 and rx_late == 1 and rx_lcfg == 0x40 and rx_taken == 0x00


@cocotb.test(timeout_time=120, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_gates_all(dut):
    """With fb_tx on, FRAME_TX starts the Protocol Block only; with fb_rx on, RX_ARM arms none other
    (LINE_CFG 0x20, the RMII unit before step 4, selects no unit now): the frame start and the arm
    show nowhere but in the Protocol Block (tx_busy only with su_fbbusy, rx_own never)."""
    b = Bench(dut)
    await b.start()
    await start_fw(b, TX_FW.format(pins=0xC6))
    await wait_halt(b)
    await eth_w(b, DATA)
    res = {}
    for name, ecfg in (("LINE_CFG 0x20", 0x20),):
        await b.xfer([LINE_CFG, ecfg])
        await b.xfer([LINE_W, 0, 0x80])
        t = cocotb.start_soon(run_watch(dut, 1500, ["tx_busy", "su_fbbusy"]))
        await b.xfer([FRAME_TX, len(DATA)])
        tx_seen, tx_both = await t
        await b.xfer([LINE_W, 0, 0x40])
        t = cocotb.start_soon(run_watch(dut, 300, ["rx_own", "su_rxarm"]))
        await b.xfer([RX_ARM, 1])
        rx_seen, _ = await t
        await b.xfer([RX_ARM, 0])
        await ClockCycles(dut.clk, 10)
        await b.xfer([LINE_W, 0, 0x00])
        res[name] = (tx_seen["tx_busy"] - tx_both, tx_seen["su_fbbusy"] > 0, rx_seen["rx_own"], rx_seen["su_rxarm"] > 0)
    dut._log.info(f"SU LINEMODE gates (busy clocks without the PB, PB sent, rx_own clocks, PB armed): {res}")
    # PB armed is False since 4f commit 5 (post-hoc, director 11-30): TX_FW leaves EDGE at emode 0,
    # where a line-mode arm is refused (no receive end there); the old units stay unarmed as before.
    # test_su_linemode_rx_arm_needs_edge checks the arm with emode 2 and 3.
    assert all(v == (0, True, 0, False) for v in res.values()), res


# G10 in the chip: a frame rule as the address filter of the receive (PE_SU_ABSORB_PLAN 31 step 2).
# Line 0 compares bytes 0..5 with slots 0..5 (the station address) and fires when they differ (neg),
# with drop and rearm: such a frame is not stored and does not end the receive.
ADDR = [0x5A, 0xA5, 0x96, 0x69, 0x5A, 0x96]
OTHER = [0x69, 0x96, 0x5A, 0xA5, 0x69, 0x96]


def filter_fw():
    rules = "".join(f"        ldi r0, {0x40 + k}\n        pbwrite 24, r0\n        ldi r0, {v}\n        pbwrite 25, r0\n"
                    for k, v in [(i, ADDR[i]) for i in range(6)] + [(8 + i, 0xFF) for i in range(6)]
                    + [(0x10, 0), (0x11, 0), (0x12, 0x80 | 0x20 | 0x10 | 6)])
    return ("        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2: the frame rules\n" + rules
            + RX_FW.replace("        ldi r0, 0x86\n        pbwrite PINS, r0        ; rxp 6, lanes released\n", ""
                            ).replace("        halt\n", "        ldi r0, 0x86\n        pbwrite PINS, r0\n        halt\n"))


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_filter(dut):
    """A frame to another address is dropped by the rule: RX_STATUS stays receiving and not done; the
    next frame, to the station address, ends the receive with its length and only its bytes."""
    b = Bench(dut)
    await b.start()
    rw = ReplaceWatch(dut)
    b.drive(6, 1)
    await start_fw(b, filter_fw())
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    level, st = 1, []
    for frame in (OTHER + [0x3C, 0xA5], ADDR + [0x3C, 0x5A]):
        for bit in [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(frame):
            if bit != level:
                b.drive(6, bit)
                level = bit
            await Timer(80, "ns")
        await Timer(3, "us")
        r = await b.xfer([RX_STATUS, 0, 0])
        st.append((r[1] >> 7 & 1, r[1] >> 6 & 1, (r[1] & 7) << 8 | r[2]))
        if level != 1:
            b.drive(6, 1)
            level = 1
            await Timer(2, "us")
    buf = (await b.xfer([CAP_R, 0] + [0] * 8))[2:10]
    dut._log.info(f"SU LINEMODE rx filter: after the other address (own, done, len) {st[0]}, after the station "
                  f"address {st[1]}, buffer {[hex(x) for x in buf]}")
    assert st[0][:2] == (1, 0) and st[1] == (0, 1, 8) and list(buf) == ADDR + [0x3C, 0x5A], (st, buf)
    rw.check(dut._log.info)

# G11: the frame instructions follow the ownership rule of pbread/pbwrite (PE_SU_ABSORB_PLAN 31 step 3).
OTHER_FW = """
        ldi r0, 6
        txframe r0              ; not the owner: no send
        rxarm               ; no arm
        rxwait                ; no wait, Z = 1
        ldi r6, 0
        jnz ow1
        ldi r6, 1
ow1:    st r6, 0x00
        ldi r1, 0x77
        rxbytes r1             ; 0
        st r1, 0x01
        halt
"""
ARM_FW = """
        rxarm               ; the owner arms the receiver
        halt
"""
WAIT_FW = """
        ldi r2, 40
ww1:    addi r2, -1
        jnz ww1             ; let the owner arm first
        rxwait                ; not the owner: no wait while the receiver is armed, Z = 1
        ldi r6, 0
        jnz ww2
        ldi r6, 1
ww2:    st r6, 0x08
        halt
"""
OWNER_TX_FW = """
        ldi r0, 6
        txframe r0              ; the owner: sends
        halt
"""


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_owner(dut):
    """For owner hart 0 and then hart 1 (SU_OWN): the other hart's txframe and rxarm start and arm
    nothing, its rxwait does not wait and sets Z, its rxbytes writes 0; the owner's txframe sends and its
    rxarm arms. The unit watched is the Protocol Block with fb_tx and fb_rx on (the RMII unit
    before step 4, director 12-04): the owner sets it up (TX_FW, EDGE emode 3), both harts wait on
    P7 until the host has written the line settings (a soft reset clears them)."""
    b = Bench(dut)
    await b.start()
    u = dut.user_project
    await eth_w(b, DATA)
    setup = TX_FW.format(pins=0x86).replace("        halt\n", "") + (
        "        ldi r0, 0x80\n        pbwrite LEN, r0\n"   # page 1: EDGE is register 24 there (as in RX_FW)
        "        ldi r0, 4\n        pbwrite 25, r0\n"       # ECNT 4, ENDGAP 40 (5 bits) as in RX_FW:
        "        ldi r0, 40\n        pbwrite 28, r0\n"      # with 0 an armed receive ends at once
        "        ldi r0, 0xC0\n        pbwrite 24, r0\n"    # EDGE emode 3
        "        ldi r0, 0\n        pbwrite LEN, r0\n")      # page 0 and TX_FW's LEN again
    gate = "        waitp 7, 1\n"
    idle = "        halt\n"

    async def run(owner_text, other_text, owner, sigs):
        b.drive(7, 0)
        text = (owner_text + "hart1:\n" + other_text) if owner == 0 else (other_text + "hart1:\n" + owner_text)
        t = cocotb.start_soon(run_watch(dut, 40000, sigs))   # covers the program load and run
        await start_fw(b, text, owner=owner, harts=3)
        await ClockCycles(dut.clk, 400)                      # the owner's setup, then both wait on P7
        await b.xfer([LINE_W, 0, 0xC0])                      # fb_tx, fb_rx
        b.drive(7, 1)
        await wait_halt(b, 0xC0)
        return t

    res = {}
    for owner in (0, 1):
        t = await run(setup + gate + idle, gate + OTHER_FW, owner, ["su_fbbusy", "su_rxarm"])
        other_seen, _ = await t
        z, ln = (await b.xfer([0x13, 0x00, 0, 0]))[2:4]
        # the owner arms the receiver (no frame comes), then the other hart's rxwait: one that
        # waited for the receiver would never return, so the halt shows it did not wait
        t = await run(setup + gate + ARM_FW, gate + WAIT_FW, owner, ["su_rxarm"])
        armed = int(u.su_rxarm.value)
        await b.xfer([RX_ARM, 0])
        await t
        z2 = (await mem(b, 0x08, 1))[0]
        t = await run(setup + gate + OWNER_TX_FW, idle, owner, ["su_fbbusy"])
        owner_seen, _ = await t
        res[owner] = (other_seen["su_fbbusy"], other_seen["su_rxarm"], z, ln, owner_seen["su_fbbusy"] > 0, armed, z2)
    dut._log.info(f"SU LINEMODE owner (other hart: send clocks, armed clocks, rxwait Z, rxbytes; owner sent; "
                  f"armed by the owner, the other's rxwait Z then): {res}")
    assert all(v == (0, 0, 1, 0, True, 1, 1) for v in res.values()), res


async def send_nrz(b, data):
    """One frame on P6 at 80 ns a bit: the start pattern of test_su_linemode_rx, then data, then
    the quiet that ends it (ENDGAP)."""
    level = 1
    seq = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(data)
    for bit in seq:
        if bit != level:
            b.drive(6, bit)
            level = bit
        await Timer(80, "ns")
    if level != 1:
        b.drive(6, 1)
    await Timer(3, "us")


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_done_holds(dut):
    """After a frame ends the receive (done), a second frame on the line before the next
    RX_ARM must not change the buffer, the length or the FCS flag the host and the harts read
    (the old receivers stop at done until armed again; review 11-26 RX-GATE)."""
    b = Bench(dut)
    await b.start()
    rw = ReplaceWatch(dut)
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, RX_DATA)
    r1 = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
    buf1 = (await b.xfer([CAP_R, 0] + [0] * len(RX_DATA)))[2:2 + len(RX_DATA)]
    other = [x ^ 0x0F for x in RX_DATA][:len(RX_DATA) - 2]   # different bytes, shorter
    await send_nrz(b, other)
    r2 = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
    buf2 = (await b.xfer([CAP_R, 0] + [0] * len(RX_DATA)))[2:2 + len(RX_DATA)]
    dut._log.info(f"SU LINEMODE rx done holds: after frame 1 status {[hex(x) for x in r1]} buffer "
                  f"{[hex(x) for x in buf1]}; after frame 2 status {[hex(x) for x in r2]} buffer {[hex(x) for x in buf2]}")
    assert list(buf1) == RX_DATA and (r1[0] >> 6 & 1) == 1, (r1, buf1)
    assert list(r2) == list(r1) and list(buf2) == list(buf1), "the second frame changed the received one"
    rw.check(dut._log.info)


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_status_clear(dut):
    """RX_STATUS in line mode follows the ABI of the old receivers (director, 4c R-3): a write to
    RX_ARM, arm (1) or cancel (0), clears done, fcs ok and len, and fcs ok reads 1 only while
    done is 1. The unit's settings leave the CRC at its start value and CRES 0, so its compare
    (crc == cres) holds before any frame: ok must still read 0 until a frame ends. Steps: arm,
    read (done 0, ok 0, len 0); frame, read (done 1, ok 1, len 6); RX_ARM 0, read (all 0);
    arm, frame, arm again before a second frame, read (receiving, done 0, ok 0, len 0)."""
    b = Bench(dut)
    await b.start()
    rw = ReplaceWatch(dut)
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx

    async def rxs():
        hi, lo = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
        return hi >> 7 & 1, hi >> 6 & 1, hi >> 5 & 1, (hi & 7) << 8 | lo

    n = len(RX_DATA)
    want = {}
    got = {}
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    got["armed"], want["armed"] = await rxs(), (1, 0, 0, 0)
    await send_nrz(b, RX_DATA)
    got["frame"], want["frame"] = await rxs(), (0, 1, 1, n)
    await b.xfer([RX_ARM, 0])
    await ClockCycles(dut.clk, 4)
    got["cancel"], want["cancel"] = await rxs(), (0, 0, 0, 0)
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, RX_DATA)
    got["frame2"], want["frame2"] = await rxs(), (0, 1, 1, n)
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 4)
    got["rearm"], want["rearm"] = await rxs(), (1, 0, 0, 0)
    dut._log.info("SU LINEMODE rx status clear (own, done, ok, len): " +
                  ", ".join(f"{k} {got[k]} want {want[k]}" for k in got))
    bad = {k: (got[k], want[k]) for k in got if got[k] != want[k]}
    await b.xfer([RX_ARM, 0])
    assert not bad, bad
    rw.check(dut._log.info)



@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_buffer_interlocks(dut):
    """Line-mode version of test_eth_rx test_rx_buffer_interlocks (4c M): with rx_lock on, while a
    receive of the Protocol Block is armed (fb_rx, RX_ARM 1), FRAME_W, FRAME_TX and a capture arm are ignored, and
    the buffer keeps what was there; after RX_ARM 0 FRAME_W writes again (control)."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    await eth_w(b, [0x5A] * 8)
    await b.xfer([LINE_W, 10, 0x40])         # TXBASE word 0, rx_lock
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    armed = (await b.xfer([RX_STATUS, 0, 0]))[1] >> 7 & 1
    await eth_w(b, [0xEE] * 8)               # ignored
    await b.xfer([FRAME_TX, 8])                # ignored
    tx_busy = (await b.status())[0] & 0x08
    await b.xfer([0x30, 0xFF, 0])
    await b.xfer([0x31])                     # capture arm ignored
    cap = (await b.status())[0] & 3
    await b.xfer([RX_ARM, 0])
    await ClockCycles(dut.clk, 4)
    held = list((await b.xfer([CAP_R, 0] + [0] * 8))[2:10])
    await eth_w(b, [0x77] * 8)               # control: taken once the receive is cancelled
    after = list((await b.xfer([CAP_R, 0] + [0] * 8))[2:10])
    dut._log.info(f"SU LINEMODE rx interlocks: armed {armed}, tx busy {tx_busy:#x}, capture {cap}, "
                  f"buffer while armed {[hex(x) for x in held]}, after cancel {[hex(x) for x in after]}")
    assert armed == 1
    assert not tx_busy, "transmitter started while receiving"
    assert cap == 0, "capture armed while receiving"
    assert held == [0x5A] * 8, f"buffer changed while the receive owned it: {held}"
    assert after == [0x77] * 8, after


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_fw_buffer_ownership(dut):
    """Line-mode version of test_net test_fw_buffer_ownership (4c M): with rx_lock on, a hart's frame
    buffer store lands while the buffer is free and is dropped while a line-mode receive (rxarm) owns it."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    fw = RX_FW.replace("        halt\n", """        rxb r3              ; wait until the host has set fb_rx
        ldi r0, 0x11
        st r0, 0x20
        rxarm
        ldi r0, 0x22
        st r0, 0x21
        txb r0
        halt
""")
    await start_fw(b, fw)
    await eth_w(b, [0, 0])
    await b.xfer([LINE_W, 10, 0x40])         # TXBASE word 0, rx_lock
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.send([1])
    assert await b.recv(1) == [0x22]
    await wait_halt(b)
    armed = (await b.xfer([RX_STATUS, 0, 0]))[1] >> 7 & 1
    await b.xfer([RX_ARM, 0])
    buf = list((await b.xfer([CAP_R, 0, 0, 0]))[2:4])
    dut._log.info(f"SU LINEMODE fw buffer ownership: armed {armed}, buffer {[hex(x) for x in buf]}")
    assert armed == 1
    assert buf == [0x11, 0x00], f"store landed while the receive owned the buffer: {buf}"


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_buffer_unlocked(dut):
    """Control of the two tests above (4c M2): with rx_lock off (TXBASE bit 6 0, the default) the
    armed receive does not lock the buffer, as before 4c M and as the old USB receiver: a hart's
    store after rxarm and a host FRAME_W while armed both land; FRAME_TX and a capture arm are still
    ignored (rx_own)."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    fw = RX_FW.replace("        halt\n", """        rxb r3              ; wait until the host has set fb_rx
        ldi r0, 0x11
        st r0, 0x20
        rxarm
        ldi r0, 0x22
        st r0, 0x21
        txb r0
        halt
""")
    await start_fw(b, fw)
    await eth_w(b, [0, 0, 0, 0])
    await b.xfer([LINE_W, 10, 0x00])         # TXBASE word 0, rx_lock off
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.send([1])
    assert await b.recv(1) == [0x22]
    await wait_halt(b)
    armed = (await b.xfer([RX_STATUS, 0, 0]))[1] >> 7 & 1
    await b.xfer([FRAME_W, 1, 0xEE, 0xEE])     # word 1 while armed: taken
    await b.xfer([FRAME_TX, 8])                # ignored
    tx_busy = (await b.status())[0] & 0x08
    await b.xfer([0x30, 0xFF, 0])
    await b.xfer([0x31])                     # capture arm ignored
    cap = (await b.status())[0] & 3
    await b.xfer([RX_ARM, 0])
    buf = list((await b.xfer([CAP_R, 0, 0, 0, 0, 0]))[2:6])
    dut._log.info(f"SU LINEMODE rx buffer unlocked: armed {armed}, tx busy {tx_busy:#x}, capture {cap}, "
                  f"buffer {[hex(x) for x in buf]}")
    assert armed == 1
    assert not tx_busy, "transmitter started while receiving"
    assert cap == 0, "capture armed while receiving"
    assert buf == [0x11, 0x22, 0xEE, 0xEE], f"a write was dropped with rx_lock off: {buf}"

async def rx_frame(b, data, txbase=0):
    """Arm a line-mode receive (fb_rx, TXBASE), send one frame, return (done, len, buffer[128])."""
    await b.xfer([LINE_W, 10, txbase])
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(b.dut.clk, 20)
    await send_nrz(b, data)
    hi, lo = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
    buf = (await b.xfer([CAP_R, 0] + [0] * 128))[2:130]
    await b.xfer([RX_ARM, 0])
    return hi >> 6 & 1, (hi & 7) << 8 | lo, list(buf)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_store(dut):
    """The receive store ends where the transmit area begins (RX-STORE128) and an odd last byte
    is written (RX-FLUSH): TXBASE 0 keeps all 100 bytes of a 100-byte frame (the old limit was
    64), TXBASE 32 keeps the first 64 and leaves words 32 to 63 as they were, and a 7-byte frame
    has its seventh byte in the buffer with the length 7."""
    b = Bench(dut)
    await b.start()
    rw = ReplaceWatch(dut)
    b.drive(6, 1)
    await start_fw(b, RX_FW)
    await wait_halt(b)
    long = (RX_DATA * 20)[:100]
    seq = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(long)
    run = longest = 1
    for a, c in zip(seq, seq[1:]):
        run = run + 1 if a == c else 1
        longest = max(longest, run)
    assert longest <= 4, longest
    res = {}
    res["100 B, TXBASE 0"] = await rx_frame(b, long, 0)
    await b.xfer([FRAME_W, 0] + [0xEE] * 128)              # mark the buffer
    res["100 B, TXBASE 32"] = await rx_frame(b, long, 32)
    odd = RX_DATA + [0x5A]
    res["7 B"] = await rx_frame(b, odd, 0)
    dut._log.info("SU LINEMODE rx store: " + "; ".join(
        f"{k}: done {d} len {n}, bytes 60..69 {[hex(x) for x in buf[60:70]]}, last {[hex(x) for x in buf[n - 2:n + 1]]}"
        for k, (d, n, buf) in res.items()))
    d, n, buf = res["100 B, TXBASE 0"]
    assert d == 1 and n == 100 and buf[:100] == long, (d, n)
    d, n, buf = res["100 B, TXBASE 32"]
    assert d == 1 and n == 100 and buf[:64] == long[:64] and buf[64:128] == [0xEE] * 64, (d, n, buf[60:70])
    d, n, buf = res["7 B"]
    assert d == 1 and n == 7 and buf[:7] == odd and buf[7] == 0, (d, n, buf[:8])
    rw.check(dut._log.info)


async def capture_pin(dut, pin, clocks):
    """(enable, value) of P<pin> each clock from the clock it is first enabled."""
    out, started = [], False
    for _ in range(clocks):
        await RisingEdge(dut.clk)
        await ReadOnly()
        oe = int(dut.uio_oe.value) >> pin & 1
        started = started or bool(oe)
        if started:
            out.append((oe, int(dut.uio_out.value) >> pin & 1))
    return out


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_tail(dut):
    """LM-TAIL (re-map eth T19): with line setting 14 TAIL = 0x91 (on, 5 units, lane 0 = 1) the
    feeder pushes one raw entry after the frame's last entry, so P4 stays enabled at 1 for 5 units
    (DIVI 4: 20 clocks) after the data, then is released; with TAIL 0 it is released right after
    the data. The data bits are the same in both frames."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, TX_FW.format(pins=0xC6))
    await wait_halt(b)
    await eth_w(b, DATA)
    await b.xfer([LINE_W, 0, 0x80])
    await b.xfer([LINE_W, 10, 0])
    res = {}
    for name, tail in (("no tail", 0x00), ("tail", 0x91)):
        await b.xfer([LINE_W, 14, tail])
        t = cocotb.start_soon(capture_pin(dut, 4, 8 * len(DATA) * 4 + 400))
        await b.xfer([FRAME_TX, len(DATA)])
        rows = await t
        on = [r for r in rows if r[0]]
        n_on = 0
        while n_on < len(rows) and rows[n_on][0]:
            n_on += 1
        bits = [rows[k][1] for k in range(2, 8 * len(DATA) * 4, 4)]
        res[name] = (n_on, bits, [r[1] for r in rows[8 * len(DATA) * 4:n_on]])
        await ClockCycles(dut.clk, 200)
    dut._log.info("SU LINEMODE tail: " + "; ".join(
        f"{k}: enabled {n} clocks, data bits equal {bits == bits_of(DATA)}, after the data {set(after) or '-'}"
        for k, (n, bits, after) in res.items()))
    pads.check(dut._log.info, "line mode tail")
    n0, b0, a0 = res["no tail"]
    n1, b1, a1 = res["tail"]
    assert b0 == bits_of(DATA) and b1 == bits_of(DATA), "data bits differ"
    assert n1 - n0 == 20 and set(a1[-20:]) == {1}, (n0, n1, a1)


# TAIL2 (page 2 sel 28, write only; 4b R-C): written by the firmware before it halts, or (late)
# by a write in the frame the firmware itself starts with txframe
TAIL2_FW = TX_FW.replace("        halt\n", """
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, {t2}
        pbwrite 28, r0          ; TAIL2
        ldi r0, 0
        pbwrite LEN, r0
        halt
""")
TAIL2_LATE_FW = TX_FW.replace("        halt\n", """
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r1, 6
        txframe r1              ; a frame of the buffer's 6 bytes
        ldi r0, {t2}
        pbwrite 28, r0          ; TAIL2 during that frame: not taken, cfg_late
        ldi r0, 0
        pbwrite LEN, r0
        halt
""")


async def tail2_frame(b, fw, tail, host_go=True):
    """Run fw, set fb_tx, TXBASE 0 and TAIL with LINE_W, send DATA (FRAME_TX, or the firmware's txframe
    with host_go False) and return the P4 rows from its first enabled clock (capture_pin)."""
    dut = b.dut
    if host_go:
        await start_fw(b, fw)
        await wait_halt(b)
    else:
        # load, soft reset (it clears the line settings), the buffer and the settings while the
        # harts are stopped, then run: the firmware starts the frame
        words, _ = assemble(fw)
        await b.xfer([0x01, 0])
        await b.load(words)
        await b.xfer([0x02, 0])
        await b.xfer([0x01, 4])
    await eth_w(b, DATA)
    await b.xfer([LINE_W, 0, 0x80])
    await b.xfer([LINE_W, 10, 0])
    await b.xfer([LINE_W, 14, tail])
    t = cocotb.start_soon(capture_pin(dut, 4, 8 * len(DATA) * 4 + 400))
    await b.xfer([FRAME_TX, len(DATA)] if host_go else [0x01, 1])
    rows = await t
    await ClockCycles(dut.clk, 1)
    if not host_go:
        await wait_halt(b)
    return rows


def enabled(rows):
    return sum(1 for _ in itertools.takewhile(lambda r: r[0], rows))


@cocotb.test(timeout_time=120, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_tail2(dut):
    """TAIL2 (4b R-C, page 2 sel 28 {on, raw entry bits 6..0}, write only): after the TAIL entry
    the feeder pushes a second raw entry, so a frame can end on two line states (a USB EOP: SE0,
    then J for one bit). TAIL 0x91 (5 units at 1) with TAIL2 0x88 (3 units at 0): P4 stays enabled
    20 clocks at 1 and then 12 clocks at 0 after the data (DIVI 4), then is released; TAIL2 0 gives
    the tail alone, and TAIL2 without TAIL gives no tail at all. A TAIL2 write in a frame is not
    taken and sets cfg_late, like the other line settings (the firmware writes it right after its
    own txframe); that frame and the next one end as with TAIL2 0."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    u = dut.user_project
    res = {}
    for name, tail, t2 in (("no tail", 0x00, 0x00), ("tail", 0x91, 0x00),
                           ("tail + tail2", 0x91, 0x88), ("tail2 alone", 0x00, 0x88)):
        rows = await tail2_frame(b, TAIL2_FW.format(pins=0xC6, t2=t2), tail)
        n_on = enabled(rows)
        bits = [rows[k][1] for k in range(2, 8 * len(DATA) * 4, 4)]
        res[name] = (n_on, bits, [r[1] for r in rows[8 * len(DATA) * 4:n_on]])
        await ClockCycles(dut.clk, 200)
    # late: TAIL2 0 after the soft reset, then the firmware's write in its own frame
    rows_late = await tail2_frame(b, TAIL2_LATE_FW.format(pins=0xC6, t2=0x88), 0x91, host_go=False)
    late_flag = int(u.u_pblock.cfg_late.value)
    late_t2 = int(u.u_pblock.tail2.value) if hasattr(u.u_pblock, "tail2") else -1   # -1: no TAIL2 (before 4b R-C)
    await b.xfer([LINE_W, 15, 0])                         # clears cfg_late
    await ClockCycles(dut.clk, 200)
    t = cocotb.start_soon(capture_pin(dut, 4, 8 * len(DATA) * 4 + 400))
    await b.xfer([FRAME_TX, len(DATA)])
    rows_next = await t
    n_late, n_next = enabled(rows_late), enabled(rows_next)
    dut._log.info("SU LINEMODE tail2: " + "; ".join(
        f"{k}: enabled {n} clocks, data bits equal {bits == bits_of(DATA)}, after the data "
        f"{''.join(str(v) for v in after) or '-'}" for k, (n, bits, after) in res.items()))
    dut._log.info(f"SU LINEMODE tail2 late: cfg_late {late_flag}, TAIL2 {late_t2:#x}, enabled {n_late} "
                  f"clocks in that frame and {n_next} in the next (tail alone: {res['tail'][0]})")
    pads.check(dut._log.info, "line mode tail2")
    n0 = res["no tail"][0]
    for k, (n, bits, after) in res.items():
        assert bits == bits_of(DATA), f"{k}: data bits differ"
    assert res["tail"][0] - n0 == 20 and res["tail"][2][-20:] == [1] * 20, res["tail"]
    n2, _, a2 = res["tail + tail2"]
    assert n2 - n0 == 32 and a2[-32:] == [1] * 20 + [0] * 12, (n2 - n0, a2)
    assert res["tail2 alone"][0] == n0, res["tail2 alone"][0]
    assert late_flag == 1 and late_t2 == 0, (late_flag, late_t2)
    assert n_late == res["tail"][0] and n_next == res["tail"][0], (n_late, n_next)


# fast start (line setting 10 TXBASE bit 7; 4b R-A): two frames sent back to back by the firmware
FAST_FW = TX_FW.replace("        halt\n", """
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, {t2}
        pbwrite 28, r0          ; TAIL2
        ldi r0, 0
        pbwrite LEN, r0
        ldi r1, 6
        txframe r1              ; frame 1
        txframe r1              ; frame 2: starts in the first clock the line is free
        halt
""")
PRE_B, PRE_L = 0x55, 0xD5


async def fast_frames(b, pins, pre, tail, t2, fast):
    """Load FAST_FW, set the line settings (prefix pre = None or pre_n), run; return the P4 rows
    (enable, value) of every clock from the first start (line_go), and the clocks of the two starts."""
    dut = b.dut
    words, _ = assemble(FAST_FW.format(pins=pins, t2=t2))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await eth_w(b, DATA)
    await b.xfer([LINE_W, 0, 0x80 | (0x02 if pre is not None else 0)])
    await b.xfer([LINE_W, 10, 0x80 if fast else 0])
    await b.xfer([LINE_W, 11, (pre or 0) << 4, PRE_B, PRE_L, tail])
    rows, gos = [], []
    nbits = 8 * (len(DATA) + (0 if pre is None else pre + 1)) + 32

    async def watch():
        c = 0
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            if int(dut.user_project.line_go.value):
                gos.append(c)
            if gos:
                rows.append((int(dut.uio_oe.value) >> 4 & 1, int(dut.uio_out.value) >> 4 & 1))
                c += 1
            if gos and c > 2 * nbits * 4 + 200:
                return
    t = cocotb.start_soon(watch())
    await b.xfer([0x01, 1])
    await t
    await ClockCycles(dut.clk, 1)
    await wait_halt(b)
    return rows, gos


def frames_of(rows):
    """[(first enabled row index, [rows while enabled])] for each enabled stretch."""
    out, k = [], 0
    while k < len(rows):
        if rows[k][0]:
            j = k
            while j < len(rows) and rows[j][0]:
                j += 1
            out.append((k, rows[k:j]))
            k = j
        else:
            k += 1
    return out


@cocotb.test(timeout_time=600, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_fast(dut):
    """Fast start (4b R-A, line setting 10 TXBASE bit 7): with the prefix on, the first prefix
    entry goes into the TX FIFO in the clock of the start, so the first bit leaves 3 clocks
    earlier with lead1 and 2 earlier without (inside the unit: OE one clock and the first bit two
    clocks after the start with lead1, the first bit one clock after it without). The
    firmware sends two frames back to back (txframe, txframe), for no prefix, pre_n 0, 1 and 3, without a
    tail, with TAIL 0x91 and with TAIL 0x91 + TAIL2 0x88, with lead1 (PINS 0xCE) and one case
    without (0xC6). In every case each frame on P4 holds the sent bytes (prefix, then DATA) bit
    for bit, and its rows (enable, value) are the same with the bit on and off; the start to the
    first enabled clock is 3 (lead1) or 2 clocks shorter with the bit and a prefix, the same
    without a prefix."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    cases = [(0xCE, pre, tail, t2) for pre in (None, 0, 1, 3) for tail, t2 in ((0, 0), (0x91, 0), (0x91, 0x88))]
    cases.append((0xC6, 1, 0, 0))
    log, bad = [], []
    for pins, pre, tail, t2 in cases:
        got = {}
        for fast in (0, 1):
            rows, gos = await fast_frames(b, pins, pre, tail, t2, fast)
            fr = frames_of(rows)
            got[fast] = (gos, fr)
            await ClockCycles(dut.clk, 100)
        sent = ([] if pre is None else [PRE_B] * pre + [PRE_L]) + DATA
        name = f"PINS {pins:#x} pre {pre} TAIL {tail:#x} TAIL2 {t2:#x}"
        lat = {}
        for fast in (0, 1):
            gos, fr = got[fast]
            if len(gos) != 2 or len(fr) != 2:
                bad.append((name, fast, "starts/frames", gos, [f[0] for f in fr]))
                continue
            lat[fast] = [fr[0][0] - gos[0], fr[1][0] - gos[1]]
            lead = 1 if pins & 0x08 else 0
            # without lead1 a first bit of 1 is enabled one clock late (pad rule: the output first)
            k0 = 3 if lead else (1 if sent[0] & 1 else 2)
            for i, (at, r) in enumerate(fr):
                bits = [r[k][1] for k in range(k0, min(len(r), k0 - 2 + 8 * len(sent) * 4), 4)]
                if bits != bits_of(sent):
                    bad.append((name, fast, f"frame {i + 1} bits"))
        if 0 in lat and 1 in lat:
            if [f[1] for f in got[0][1]] != [f[1] for f in got[1][1]]:
                bad.append((name, "frame rows differ between fast 0 and 1"))
            want = [x - ((3 if pins & 0x08 else 2) if pre is not None else 0) for x in lat[0]]
            if lat[1] != want:
                bad.append((name, "latency", lat))
        log.append(f"{name}: start to first enable fast 0 {lat.get(0)}, fast 1 {lat.get(1)} clocks, "
                   f"frame clocks {[len(f[1]) for f in got[0][1]]} / {[len(f[1]) for f in got[1][1]]}")
    dut._log.info("SU LINEMODE fast: " + "; ".join(log))
    pads.check(dut._log.info, "line mode fast")
    assert not bad, bad


@cocotb.test(timeout_time=80, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_idle_zero(dut):
    """IDLE-LVL (re-map eth T25): a table-mode differential pair (CTRL lanes 1) on P4/P5 shows the
    complement on P5 between frames; with SMP bit 6 (pz) both lanes are driven 0 between frames,
    before and after a line-mode frame, while the frame itself keeps the complementary pair."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    res = {}
    for name, smp in (("pz off", 0x00), ("pz on", 0x40)):
        fw = TX_FW.format(pins=0x46).replace("        ldi r0, 0xA4\n        pbwrite CTRL, r0",
                                              f"        ldi r0, {smp}\n        pbwrite SMP, r0\n        ldi r0, 0xAC\n        pbwrite CTRL, r0")
        assert fw != TX_FW.format(pins=0x46)
        await start_fw(b, fw)
        await wait_halt(b)
        await eth_w(b, DATA)
        await b.xfer([LINE_W, 0, 0x80])
        await b.xfer([LINE_W, 10, 0])
        await RisingEdge(dut.clk)
        await ReadOnly()
        before = (int(dut.uio_oe.value) >> 4 & 3, int(dut.uio_out.value) >> 4 & 3)
        await Timer(1, "ns")
        rows = []

        async def watch():
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                rows.append((int(dut.uio_oe.value) >> 4 & 3, int(dut.uio_out.value) >> 4 & 3))

        w = cocotb.start_soon(watch())
        await b.xfer([FRAME_TX, len(DATA)])
        await ClockCycles(dut.clk, 8 * len(DATA) * 4 + 300)
        w.cancel()
        mid = {r[1] for r in rows if r[0] == 3 and r[1] in (1, 2)}
        res[name] = (before, rows[-1], sorted(mid))
    dut._log.info(f"SU LINEMODE idle zero: (P5P4 enable, value) before / after the frame, values seen in it: {res}")
    pads.check(dut._log.info, "idle zero")
    assert res["pz off"][0] == (3, 2) and res["pz off"][1] == (3, 2), res["pz off"]
    assert res["pz on"][0] == (3, 0) and res["pz on"][1] == (3, 0), res["pz on"]
    assert res["pz on"][2] == [1, 2], res["pz on"]


RX1_FW = """
        ldi r0, 0x86
        pbwrite PINS, r0        ; rxp 6, lanes released
        ldi r0, 2
        pbwrite DIVI, r0        ; emode 3: a bit of 2 half clocks = 1 clock
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1, 8-bit words
        ldi r0, 4
        pbwrite 25, r0          ; ECNT 4
        ldi r0, {endgap}
        pbwrite 28, r0          ; ENDGAP in half clocks
        ldi r0, 0xC0
        pbwrite 24, r0          ; EDGE emode 3 (eend 0)
        ldi r0, 0x84
        pbwrite CTRL, r0
        halt
"""


def _runs_ok(bits, longest):
    run = 1
    for a, c in zip(bits, bits[1:]):
        run = run + 1 if a == c else 1
        if run > longest:
            return False
    return True


def _longest(bits):
    best = run = 1
    for a, c in zip(bits, bits[1:]):
        run = run + 1 if a == c else 1
        best = max(best, run)
    return best


def _last_run(bits):
    r = 1
    while r < len(bits) and bits[-1 - r] == bits[-1]:
        r += 1
    return r


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_crc_1clk(dut):
    """One lane, EDGE emode 3 with a bit of one clock (DIVI 2 half clocks), the frame ended by the
    quiet gap ENDGAP (no LMOD, no vln): is crc_ok right in the clock the done rises (as rxwait reads
    it, rx_crc_ok = su_crcok && su_done), against zlib's CRC-32? Frames of 8 bytes with their FCS
    (runs of at most 3 bits, last run r of 1, 2 or 3 bits), and the same with only the last nibble
    on the line wrong, for ENDGAP 7 to 10 and 12 half clocks and two input phases. Per case at the
    done: crc_ok, cac and rx_len."""
    import random
    import zlib
    b = Bench(dut)
    await b.start()
    rng = random.Random(11)
    frames = {}
    while len(frames) < 3:
        data = bytes(rng.randrange(256) for _ in range(8))
        good = data + zlib.crc32(data).to_bytes(4, "little")
        bad = good[:-1] + bytes([good[-1] ^ 0x80])
        bg, bb = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(good), [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(bad)
        if _runs_ok(bg, 3) and _runs_ok(bb, 3) and _last_run(bg) not in frames:   # keyed by the good frame's last run
            frames[_last_run(bg)] = (good, bad)
    su = dut.user_project.u_pblock
    try:
        su_done = dut.user_project.su_done      # since 4b A1
    except AttributeError:
        su_done = dut.user_project.su_rxdone    # before 4b A1 the done is su_rxdone
    rows = []
    for endgap in (7, 8, 9, 10, 12):
        b.drive(6, 1)
        await start_fw(b, RX1_FW.format(endgap=endgap))
        await wait_halt(b)
        await b.xfer([LINE_W, 1, 31] + list((0xEDB88320).to_bytes(4, "little")) + list((0xDEBB20E3).to_bytes(4, "little")))
        await b.xfer([LINE_W, 0, 0x58])          # lcfg: fb_rx, crc_rx, init 1
        for r, (good, bad) in sorted(frames.items()):
            for name, frame, want in (("good", good, 1), ("last nibble", bad, 0)):
                for ph in ((1, 4, 6, 9, 11, 14, 16, 19) if endgap in (7, 8) else (1, 11)):
                    await b.xfer([RX_ARM, 1])
                    await ClockCycles(dut.clk, 20)
                    seen = []

                    async def watch():
                        prev = 0
                        while True:
                            await RisingEdge(dut.clk)
                            await ReadOnly()
                            d = int(su_done.value)
                            if d and not prev:
                                seen.append((int(su.crc_ok.value), int(su.cac.value), int(su.rx_len.value)))
                                return
                            prev = d
                    w = cocotb.start_soon(watch())
                    await RisingEdge(dut.clk)
                    await Timer(ph, "ns")
                    level = 1
                    for bit in [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(frame):
                        if bit != level:
                            b.drive(6, bit)
                            level = bit
                        await Timer(20, "ns")
                    await ClockCycles(dut.clk, 40)
                    if level != 1:
                        b.drive(6, 1)
                    await ClockCycles(dut.clk, 20)
                    w.cancel()
                    ok, cac, ln = seen[0] if seen else (None, None, None)
                    fbits = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(frame)
                    rows.append((endgap, r, name, ph, want, ok, cac, ln, _longest(fbits)))
    for row in rows:
        dut._log.info(f"SU LINEMODE RX CRC 1CLK (endgap, last run, frame, phase ns, zlib, crc_ok, cac, rx_len, longest run) {row}")
    none = [x for x in rows if x[5] is None]
    # docs/pblock.md (EDGE time prescale): in emode 3 the longest edge-free run R bits plus half a bit
    # must be shorter than ENDGAP, here (R + 0.5) x 2 half clocks < ENDGAP. The frames have R of 1
    # to 3, so ENDGAP 7 breaks the rule for a frame with R 3 (11-30: such a frame ended before its
    # last byte, rx_len 11). Rows within the rule are judged against zlib; rows outside it must
    # show the error state (rx_len short and crc_ok 0), and the next receive must be whole again
    # (post-hoc, context-notes 11-30, Hermes msg_a13fc71dfd24).
    valid = [x for x in rows if 2 * x[8] + 1 < x[0]]
    outside = [x for x in rows if not 2 * x[8] + 1 < x[0]]
    short = [x for x in valid if x[7] != 12]
    assert not short, f"a done before the last byte with a setting within the rule: {short}"
    for i, x in enumerate(rows):
        if x in outside and x[7] != 12:
            assert x[5] == 0, f"a cut frame reads crc_ok 1: {x}"
            nxt = rows[i + 1] if i + 1 < len(rows) else None
            if nxt is not None and nxt in valid:
                assert nxt[7] == 12, f"the receive after a cut frame is not whole: {x} then {nxt}"
    wrong = [x for x in valid if x[5] is not None and x[5] != x[4]]
    at_cac1 = [x for x in rows if x[6] == 1]
    dut._log.info(f"SU LINEMODE RX CRC 1CLK: {len(rows)} receives ({len(valid)} within the ENDGAP rule), no done {len(none)}, "
                  f"crc_ok not zlib {len(wrong)}, done with cac 1 {len(at_cac1)}, cut outside the rule "
                  f"{sum(1 for x in outside if x[7] != 12)} of {len(outside)}")
    assert not none, f"no done: {none[:4]}"
    assert not wrong, f"crc_ok at the done differs from zlib: {wrong[:6]}"
    # the RMII vln end never reaches it (test_su_lmod_crc_race_n1): this run keeps the crc_fin path covered
    assert at_cac1, "no done with the last nibble still in the absorber (cac 1): the crc_fin path is not reached"


async def rx_crc_e2(dut, half_ps, midmin, midwin, endgap, ends_ps, rxlen=0):
    """Helper of the emode 2 end tests: Manchester with a half bit of half_ps, settings in half
    clocks, the frame ended by an edge ends_ps after the last middle edge (None: by ENDGAP).
    Returns (rows, none, wrong, at_cac1)."""
    import zlib
    from test_su_edge import SYNC_BITS, drive_edges, manchester_edges, page1
    b = Bench(dut)
    await b.start()
    data = bytes([0x3C, 0xA5, 0x00, 0xFF, 0x96, 0x5A, 0x01, 0x80])
    good = data + zlib.crc32(data).to_bytes(4, "little")
    bad = good[:-1] + bytes([good[-1] ^ 0x80])
    su = dut.user_project.u_pblock
    su_done = dut.user_project.su_done
    fw = page1(edge=0x80, ecnt=8, midmin=midmin, midwin=midwin, endgap=endgap, rxp=4, rxlen=rxlen) + "        halt\n"
    b.drive(4, 1)
    await start_fw(b, fw)
    await wait_halt(b)
    await b.xfer([LINE_W, 1, 31] + list((0xEDB88320).to_bytes(4, "little")) + list((0xDEBB20E3).to_bytes(4, "little")))
    await b.xfer([LINE_W, 0, 0x58])          # lcfg: fb_rx, crc_rx, init 1
    rows = []
    for name, frame, want in (("good", good, 1), ("last nibble", bad, 0)):
        bits = SYNC_BITS + [x >> i & 1 for x in frame for i in range(8)]
        level, rel = manchester_edges(bits, half_ps)
        for end_ps in ends_ps:
            for ph in range(0, 20, 3):
                edges = [100_000 + t for t in rel]
                if end_ps is not None:
                    edges.append(edges[-1] + end_ps)
                b.drive(4, 1)
                await ClockCycles(dut.clk, 30)
                await b.xfer([RX_ARM, 1])
                seen = []

                async def watch():
                    prev = 0
                    while True:
                        await RisingEdge(dut.clk)
                        await ReadOnly()
                        d = int(su_done.value)
                        if d and not prev:
                            seen.append((int(su.crc_ok.value), int(su.cac.value), int(su.rx_len.value)))
                            return
                        prev = d
                w = cocotb.start_soon(watch())
                await RisingEdge(dut.clk)
                await Timer(ph * 1000 + 1, "ps")
                await drive_edges(b, 4, 1, edges)
                await ClockCycles(dut.clk, 60)
                w.cancel()
                ok, cac, ln = seen[0] if seen else (None, None, None)
                rows.append((name, end_ps, ph, want, ok, cac, ln))
    none = [x for x in rows if x[4] is None]
    wrong = [x for x in rows if x[4] is not None and x[4] != x[3]]
    at_cac1 = [x for x in rows if x[5] == 1]
    dut._log.info(f"SU LINEMODE RX CRC E2 END half {half_ps} ps, MIDMIN {midmin} MIDWIN {midwin} ENDGAP {endgap}: "
                  f"{len(rows)} receives, no done {len(none)}, crc_ok not zlib {len(wrong)} "
                  f"{wrong[:6]}, done with cac 1 {len(at_cac1)} {at_cac1[:4]}, rx_len {sorted(set(x[6] for x in rows))}")
    return rows, none, wrong, at_cac1


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_crc_e2_end(dut):
    """EDGE emode 2 (Manchester, half bit 20 ns = one clock: MIDMIN 3, MIDWIN 5, ENDGAP 7 half
    clocks), line-mode receive with the CRC-32: the frame ends by a late middle edge (later than
    MIDWIN) a few half clocks after the last data bit, or by ENDGAP. Is crc_ok right in the clock
    the done rises (rx_crc_ok = su_crcok && su_done), against zlib's CRC-32? A good frame and one
    with only its last nibble wrong, end edges 6 and 6.5 half clocks after the last middle edge or
    none, start phases 0 to 19 ns. Per case at the done: crc_ok, cac, rx_len."""
    rows, none, wrong, at_cac1 = await rx_crc_e2(dut, 20_000, 3, 5, 7, (None, 60_000, 65_000))
    assert not none, f"no done: {none[:4]}"
    assert not wrong, f"crc_ok at the done differs from zlib: {wrong[:6]}"


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_crc_e2_end_fast(dut):
    """The same at the fastest emode 2 rate of the formal cover (formal/pe_su_line_props.sv
    CRACE_COVER with CRACE_SANE, trace of 11-30): a half bit of 10 ns (a bit of one clock), MIDMIN 2,
    MIDWIN 3, ENDGAP 7 half clocks, the frame ended by a late middle edge 35 to 60 ns after the
    last middle edge or by ENDGAP. A half bit of 10 ns is beyond the pin rate of docs/pblock.md Limits
    ('The pins toggle at up to 25 MHz'): a diagnosis of the done/absorber race, not a supported
    setting (measured 11-30: 22 of 98 good frames wrong with crc_ok = (eend || e3 ? crc_fin : crc),
    none with crc_fin always)."""
    rows, none, wrong, at_cac1 = await rx_crc_e2(dut, 10_000, 2, 3, 7, (None, 35_000, 40_000, 45_000, 50_000, 55_000, 60_000))
    assert not none, f"no done: {none[:4]}"
    assert not wrong, f"crc_ok at the done differs from zlib: {wrong[:6]}"
    assert at_cac1, "no done with the last nibble still in the absorber (cac 1): the crc_fin path is not reached"


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_linemode_rx_arm_needs_edge(dut):
    """A line-mode arm (fb_rx, RX_ARM 1) is taken only while EDGE emode 2 or 3 is on (4f commit 5,
    director 11-30: emode 0's frame end is the transmit end, emode 1 has none, so such a receive
    would end wrongly or never). Refused: su_rxarm stays 0 and, as with a cancel, done is cleared,
    so RX_STATUS reads receiving 0 and done 0 (rxwait would return with Z = 1, not the frame before).
    Taken with emode 2 and 3: receiving 1."""
    b = Bench(dut)
    await b.start()
    u = dut.user_project
    b.drive(6, 1)
    res = {}
    # a frame received first with emode 3, so done and len are set; then the hart (no soft reset)
    # sets EDGE emode 0 and the host arms again: refused, and done of that frame is cleared
    fw0 = RX_FW.replace("        halt\n", """        rxb r3              ; wait for the host
        ldi r0, 0x00
        pbwrite 24, r0          ; EDGE emode 0 (page 1 is still selected)
        halt
""")
    await start_fw(b, fw0)
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, RX_DATA)
    before = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
    await b.send([1])
    await wait_halt(b)
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 5)
    stale = (int(u.su_rxarm.value), (await b.xfer([RX_STATUS, 0, 0]))[1:3])
    for name, edge in (("emode 0", 0x00), ("emode 1", 0x40), ("emode 2", 0x80), ("emode 3", 0xC0)):
        fw = RX_FW.replace("        ldi r0, 0xC0\n        pbwrite 24, r0          ; EDGE emode 3\n",
                           f"        ldi r0, {edge:#04x}\n        pbwrite 24, r0          ; EDGE\n")
        assert fw != RX_FW or edge == 0xC0
        await start_fw(b, fw)
        await wait_halt(b)
        await b.xfer([LINE_W, 0, 0x40])
        st0 = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
        await b.xfer([RX_ARM, 1])
        await ClockCycles(dut.clk, 5)
        arm = int(u.su_rxarm.value)
        st1 = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
        res[name] = (arm, st1[0] >> 7 & 1, st0, st1)
        await b.xfer([RX_ARM, 0])
        await ClockCycles(dut.clk, 5)
    dut._log.info(f"SU LINEMODE rx arm needs EDGE: frame before {before}; (su_rxarm, receiving, RX_STATUS before "
                  f"the arm, after) {res}")
    dut._log.info(f"SU LINEMODE rx arm needs EDGE: after EDGE 0 without a reset, arm: (su_rxarm, RX_STATUS) {stale}")
    assert before[0] >> 6 & 1 == 1 and before[1] == len(RX_DATA), f"the first frame did not end: {before}"
    assert stale[0] == 0 and stale[1][0] & 0xE7 == 0 and stale[1][1] == 0, f"a refused arm left a stale frame: {stale}"
    assert res["emode 0"][:2] == (0, 0) and res["emode 1"][:2] == (0, 0), res
    assert res["emode 2"][:2] == (1, 1) and res["emode 3"][:2] == (1, 1), res
    # a refused arm clears done like a cancel: no stale good frame for rxwait
    assert all(res[k][3][0] >> 6 & 1 == 0 for k in ("emode 0", "emode 1")), res
