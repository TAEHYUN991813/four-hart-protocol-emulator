# 보드의 고정 풀업(칩이 두 선을 놓자마자 J)과 실제 PC 의 시간 길이를 그대로 넣어, 재열거 펌웨어가 첫 SETUP(SET_ADDRESS)에 답하는지 보는 원인 조사용 시험
"""env: FW (reenum | plain), PULL (fixed | pu), SE0 (board | short), DEB_US, RST_US, REC_US (SOF every 1 ms), NRST"""
import os
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from test_usb_fs import bench, setup_bytes, J, SE0
from test_usb_fs_pb_reenum import UsbPBRun, PadRec, fw_text, REENUM_FW, PLAIN_FW, TEST

E = lambda k, d: os.environ.get(k, d)


@cocotb.test(timeout_time=400, timeout_unit="ms")
async def test_board_like(dut):
    fw, pull, se0 = E("FW", "reenum"), E("PULL", "fixed"), E("SE0", "short")
    deb, rst, rec, nrst = (float(E(k, d)) for k, d in (("DEB_US", "300"), ("RST_US", "50"), ("REC_US", "20"), ("NRST", "1")))
    b, h = await bench(dut)
    if E("DMDEAD", "0") == "1":                # the chip's D- input reads 0 whatever the host drives (a dead FPGA input)
        import test_usb_fs as m
        real = m.LEVELS
        h.drive = lambda st, _d=h: (setattr(_d.b, "oe", _d.b.oe | 3), setattr(_d.b, "out", (_d.b.out & ~3) | real[st][0]),
                                    setattr(_d.dut.ext_oe, "value", _d.b.oe), setattr(_d.dut.ext_out, "value", _d.b.out)) and None
    if pull == "fixed":                       # D+ pulled up at the board: J whenever the chip does not drive
        h.forced = True
        h.idle()
    rec_ = PadRec(dut)
    text = fw_text(REENUM_FW if fw == "reenum" else PLAIN_FW, TEST if (fw == "reenum" and se0 == "short") else None)
    u = UsbPBRun(text)
    await u.start(b)
    t = await rec_.wait_attach(14000)          # P2 high: the firmware reached its main loop
    log = cocotb.log.info
    log(f"USBRE fw {fw} pull {pull} se0 {se0} deb {deb} rst {rst} rec {rec}: PU at {t / 1e6:.1f} us; pads before: "
        f"{[(round(a / 1e6, 2), oe, out) for a, oe, out in rec_.rows][:6]}")
    await Timer(int(deb), unit="us")
    for n in range(int(nrst)):
        await h.bus_reset(rst)
        left, f = rec, 1
        while left > 0:                        # the recovery time, one SOF a millisecond
            step = min(left, 1000)
            await Timer(int(step), unit="us")
            left -= step
            if left > 0:
                await h.sof(f); f += 1
    first = None
    for k in range(3):                        # the host controller tries a transaction three times
        r = await h.out_tr(0, 0, 3, bytes(setup_bytes(0x00, 5, 7, 0, 0)), "SETUP", setup=True)
        log(f"USBRE SETUP try {k + 1}: {r}")
        if r == "ACK":
            first = k + 1
            break
        await Timer(30, unit="us")
    st = await b.xfer([0x03, 0, 0, 0, 0]) if hasattr(b, "xfer") else None
    log(f"USBRE status {[hex(int(x)) for x in st] if st else None}")
    log(f"USBRE RESULT {'ANSWERS at try %d' % first if first else 'SILENT'}: fw {fw} pull {pull} se0 {se0} deb {deb} rst {rst} rec {rec}")
