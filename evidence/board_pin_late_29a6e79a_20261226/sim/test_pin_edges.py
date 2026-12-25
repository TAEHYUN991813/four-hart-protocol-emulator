# pin_edges.pe 가 정한 핀 하나만 구동하고 펄스 길이가 의도와 같은지 칩의 핀에서 재는 시험 (PIN = 0, 2, 3)
import json, os
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time
from test_usb_fs import bench


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_pin_edges(dut):
    name = os.environ["PIN_IMAGE"]; im = json.load(open(os.environ["PIN_JSON"]))[name]; pin = im["PIN"]
    b, h = await bench(dut)
    h.forced = True
    h.idle()
    rows = []
    rd = lambda: (get_sim_time("ps"), int(dut.uio_oe.value), int(dut.uio_out.value))

    async def rec():
        rows.append(rd())
        while True:
            await First(dut.uio_oe.value_change, dut.uio_out.value_change)
            t = get_sim_time("ps"); await Timer(1, unit="ps")
            rows.append((t,) + rd()[1:])

    await b.xfer([0x01, 0]); await b.load(im["words"]); await b.xfer([0x02, 0]); await b.xfer([0x01, 4])
    cocotb.start_soon(rec()); await b.xfer([0x01, 1])
    await Timer(30, unit="us")
    lv = lambda oe, out: (out >> pin & 1) if oe >> pin & 1 else None
    seg = []
    for t, oe, out in rows:
        x = lv(oe, out)
        if not seg or seg[-1][1] != x:
            seg.append((t, x))
    run = [(x, round((e - a) / 1e3)) for (a, x), (e, _) in zip(seg, seg[1:]) if x is not None]
    hi, lo = [n for x, n in run if x == 1], [n for x, n in run if x == 0]
    other = sorted({k for _, oe, _ in rows for k in range(8) if k != pin and oe >> k & 1})
    cocotb.log.info(f"USBRE RESULT pin_edges {name} P{pin}: high {hi} low {lo} ns, other pins driven {other}, released at the end {seg[-1][1] is None}")
    assert hi[:8] == [hi[0]] + [320] * 7 and hi[8:] == [80] * 16 and len(lo) == 24 and lo[8:-1] == [80] * 15 and not other and seg[-1][1] is None
