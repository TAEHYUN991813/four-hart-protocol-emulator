# CAN v2 ADD1 대조군 C1 과 같은 모양(칩 125 kbit/s, PS 쪽 250 kbit/s, 프레임 하나)의 연결 시뮬레이션: 칩이 ACK 를 못 받아 같은 프레임을 다시 보내며 오류 기록만 내는지, 호스트의 시간 제한 안에 끝나는지, 칩을 멈추면 버스가 조용해지는지 보는 시험
"""Same shape as control C1 of PREREG_ps_can_v2_ADD1 (sub2 2026-12-25), on tb_ps.v, preset 9.

The chip runs can_gen.pe with the 125 kbit/s settings. The PS side is a model node written from
Bosch CAN 2.0 (not a model of the Xilinx CAN IP) that receives at 250 kbit/s: hard sync on SOF,
sample at 75 % of its bit, destuffing; on a stuff error it sends an active error flag (six
dominant bits of its own bit time), waits for 11 recessive bits and starts again; a frame
it decodes whole with a good CRC it would ACK.
Host, as the ADD1 board script: one request (the first frame of C1), then wait for the first
record with a time limit; read TXREQ, TEC, state and OVR with DATA_R; stop both harts (CTRL 0);
the bus must then stay recessive. Pass: the first record comes within the limit, its status is
not 0x81 (no ACK), TXREQ is still set (the chip would repeat the frame), and after the stop the
bus is recessive for 40 chip bits.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer, with_timeout
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
os.environ.setdefault("CAN_GEN_FW", os.path.join(HERE, "can_gen.pe"))
import test_can_gen as cg  # noqa: E402
from test_ps_can_gen import PsCanBench, FRAMES  # noqa: E402

LIMIT_US = 20000          # host limit for the first record in this simulation (the board script uses 5 s)


async def ps_model_250(b, T, log):
    """Error-flagging receiver at bit time T (ps); returns never (cancelled by the test)."""
    while True:
        await b.fall()
        t0 = get_sim_time("ps")
        k, last, run, bits = 0, None, 0, []
        while True:
            await Timer(int(round(t0 + (k + 0.75) * T - get_sim_time("ps"))), unit="ps")
            k += 1
            v = b.bus()
            if run == 5:
                if v == last:                                   # stuff error: active error flag
                    log.append(("flag", get_sim_time("ns"), k))
                    await Timer(int(round(t0 + k * T - get_sim_time("ps"))), unit="ps")
                    b.drive(0)
                    await Timer(6 * T, unit="ps")
                    b.drive(1)
                    break
                last, run = v, 1
                continue
            run = run + 1 if v == last else 1
            last = v
            bits.append(v)
            f = cg.decode_fields(bits)
            if f and len(bits) == f["nbits"]:
                log.append(("frame", get_sim_time("ns"), f.get("crc_ok")))
                break
        quiet = 0                                               # 11 recessive bits before the next SOF
        while quiet < 11:
            await Timer(T, unit="ps")
            quiet = quiet + 1 if b.bus() == 1 else 0


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_ps_can_add1_c1_shape(dut):
    b = PsCanBench(dut)
    await b.start()
    await b.load(cg.RATES[125])
    log = []
    model = cocotb.start_soon(ps_model_250(b, b.T // 2, log))
    kw = FRAMES[0]
    t_req = get_sim_time("us")
    b.send(cg.request(kw["ident"], kw.get("data", ()), kw.get("ide", 0)))
    recs = await with_timeout(b.wait_records(1, timeout_us=LIMIT_US), LIMIT_US + 1000, "us")
    t_rec = get_sim_time("us")
    st0 = recs[0][2]
    await Timer(2000, unit="us")                                # let it repeat for 2 ms
    n2 = len(b.records())
    d = (await b.xfer([0x13, 18] + [0] * 6))[2:]               # TXREQ, TECL, TECH, RXEC, STATE, OVR
    await b.xfer([0x01, 0])                                     # CTRL 0: both harts stopped
    t_stop = get_sim_time("ns")
    await Timer(int(b.T // 1000 * 4), unit="ns")              # 4 chip bits: longer than a model error flag (6 x 4 us)
    edges0 = len(b.p0_edges)
    low = 0
    for _ in range(40):                                          # 40 chip bits after the stop
        await Timer(int(b.T // 1000), unit="ns")
        low += b.bus() == 0
    edges = len(b.p0_edges) - edges0
    model.cancel()
    statuses = sorted({r[2] for r in b.records()})
    dut._log.info(f"ADD1 C1 shape: chip 125 kbit/s, PS model 250 kbit/s; first record {t_rec - t_req:.0f} us after the "
                  f"request (limit {LIMIT_US} us), status {st0:#04x}; records in the next 2 ms {n2 - 1}, statuses "
                  f"{[hex(s) for s in statuses]}; PS model error flags {sum(1 for e in log if e[0] == 'flag')}, frames "
                  f"decoded {sum(1 for e in log if e[0] == 'frame')}")
    dut._log.info(f"ADD1 C1 shape: DATA_R before stop TXREQ {d[0]} TEC {d[2] * 256 + d[1]} REC {d[3]} STATE {d[4]} "
                  f"OVR {d[5]}; after CTRL 0 at {t_stop} ns: chip TXD edges {edges}, bus dominant samples {low} of 40")
    assert st0 != 0x81, "the chip got an ACK"
    assert d[0] != 0, "TXREQ cleared: the chip would not repeat the frame"
    assert edges == 0 and low == 0, "bus not quiet after the stop"
    dut._log.info("ADD1 C1 shape PASS: DIFFERS (the chip got no ACK), within the limit, quiet after the stop")
