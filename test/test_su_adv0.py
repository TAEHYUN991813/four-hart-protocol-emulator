# 고급 기능을 끈 Protocol Block(pe_pblock ADV = 0, 두 번째 PB 용)에서 page 비트와 G5 레지스터가 없음을 확인하는 시험
"""Second Protocol Block (user decision 2026-11-26): pe_pblock with ADV = 0 has the G4 functions only.
Run: make -f Makefile.su -B SU_ADV0=1 COCOTB_TEST_MODULES=test_su_adv0
The settings of functions ADV 0 does not have are refused and set FLAG late (bit 4, cfg_late):
- LEN bits 7 and 3 (page): not taken, read 0; the other LEN bits of the same write are taken.
- CLKC bit 0 (fine edges): not taken, reads 0; the other CLKC bits are taken.
- FINIT_H bits 7..4 (fine pins): not taken, read 0; finit[11:8] (bits 3..0) is taken.
- ITAB0..3 and LCFG (sel 24 to 28, line mode): a write is not taken (they read 0).
A write with 0 in the refused bits is taken as usual and leaves FLAG late as it is. Each case
starts from a clear (late 0) and checks the bits taken, the bits refused and late.
Also: sel 24 to 28 never reach a page 1, 2 or 3 register; STAT bit 0 (frame) and FLAG bits
5 and 6 (fend, flev) read 0; rx_eok stays 0 (no EDGE emode 2 or 3), so the chip never takes a
line-mode arm on it (4f commit 5).
The G4 functions themselves are checked by test_su, test_su_pinchk, test_su_usb_ref and
test_su_model run with SU_ADV0=1."""
import cocotb

from test_su import CLKC, CTRL, LEN, STAT, FLAG, Su

LATE = 0x10
FINIT_H = 30
# (sel, written, read back after the write, late after the write)
CASES = [
    (LEN, 0xFF, 0x77, 1), (LEN, 0x80, 0x00, 1), (LEN, 0x08, 0x00, 1), (LEN, 0x55, 0x55, 0),
    (CLKC, 0xD3, 0xD2, 1), (CLKC, 0x01, 0x00, 1), (CLKC, 0x12, 0x12, 0),
    (FINIT_H, 0xF5, 0x05, 1), (FINIT_H, 0x10, 0x00, 1), (FINIT_H, 0x0A, 0x0A, 0),
    (24, 0x5A, 0x00, 1), (25, 0xA5, 0x00, 1), (26, 0x3C, 0x00, 1), (27, 0xC3, 0x00, 1), (28, 0x81, 0x00, 1),
    (28, 0x00, 0x00, 0),
]


@cocotb.test()
async def test_adv0_refused_settings(dut):
    su = Su(dut)
    await su.start()
    bad = []
    for sel, v, want, late in CASES:
        await su.clear()
        fl0 = await su.r(FLAG)
        await su.w(sel, v)
        got, fl1 = await su.r(sel), await su.r(FLAG)
        if fl0 & LATE or got != want or bool(fl1 & LATE) != bool(late):
            bad.append((sel, hex(v), hex(got), hex(fl0), hex(fl1)))
    # a page bit written with LEN never moves sel 24..28 to page 1, 2 or 3: the writes there
    # stay refused (read 0) and late
    for lenv in (0x80, 0x08, 0x88):
        await su.clear()
        await su.w(LEN, lenv)
        await su.w(24, 0xC0)
        if await su.r(24) != 0 or not (await su.r(FLAG)) & LATE:
            bad.append(("page", hex(lenv)))
    st, fl = await su.r(STAT), await su.r(FLAG)
    if st & 1 or fl & 0x60:
        bad.append(("STAT/FLAG", hex(st), hex(fl)))
    # rx_eok (4f commit 5): without the EDGE register a line-mode arm is never taken in the chip;
    # with the unit on and every page-1 write tried above it stays 0
    await su.w(CTRL, 0x84)
    for lenv in (0x80, 0x00):
        await su.w(LEN, lenv)
        await su.w(24, 0xC0)
        if int(dut.dut.rx_eok.value):
            bad.append(("rx_eok", hex(lenv)))
    dut._log.info(f"SU ADV0: {len(CASES)} writes: bits taken, bits refused (read 0) and FLAG late as "
                  f"expected but {len(bad)} wrong {bad}")
    assert not bad, bad
