# D- 한 핀만 짧게 구동하는 dm_loop.pe 의 구동 구간 길이와 D+ 를 건드리지 않음을 칩 패드에서 재는 시험
import cocotb
from cocotb.triggers import Timer
from test_usb_fs import bench
from test_usb_fs_pb_reenum import UsbPBRun, PadRec


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_dm_loop(dut):
    b, h = await bench(dut)
    h.forced = True
    h.idle()
    rec = PadRec(dut)
    u = UsbPBRun(open("../firmware/dm_loop.pe", encoding="utf8").read())
    await u.start(b)
    await Timer(50, unit="us")
    r = rec.rows
    cocotb.log.info(f"USBRE dm_loop pads (us, oe, out): {[(round(t / 1e6, 3), oe, out) for t, oe, out in r]}")
    hi = [(t, n) for (t, oe, out), (n, _, _) in zip(r, r[1:]) if oe & 2 and out & 2]
    cocotb.log.info(f"USBRE RESULT dm_loop high {[(n - t) / 1e3 for t, n in hi]} ns; D+ driven {any(oe & 1 for _, oe, _ in r)}")
