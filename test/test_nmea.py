# NMEA 0183 문장 해독(RMC/GGA, checksum)과 PPS 주기/폭 측정 펌웨어(nmea.pe)를 공개 문장 형식으로 쓴 송신 모델과 PPS 발생기로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/nmea.pe (docs/nmea_pps.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_nmea; NMEA_FW selects another firmware file (controls).

The sentence model is written from the public descriptions of NMEA 0183 (docs/nmea_pps.md:
the u-blox receiver description and the gpsd NMEA notes; the NMEA standard itself is sold
and was not read): '$', address field (talker + formatter), ',' separated fields, '*', the
XOR of the characters between '$' and '*' as two upper-case hex digits, CR LF. RMC fields:
1 hhmmss.ss, 2 status A/V, 9 ddmmyy; GGA: 1 time, 6 fix quality, 7 satellites. The UART
sender sends 8N1, LSB first, at the bit time it is given (also off the nominal rate). The
PPS generator makes rising edges with a period and a high time; the firmware's period and
width (in 400 ns slots) must be within one slot of the true values.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("NMEA_FW", os.path.join(HERE, "..", "firmware", "nmea.pe"))
RX, PPS = 0, 1
SLOT_NS = 400


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def sentence(body, bad=0, lower=False):
    """'$' body '*' hh CR LF with hh = XOR of the body (bad flips checksum bits)."""
    x = 0
    for ch in body.encode():
        x ^= ch
    ck = f"{x ^ bad:02X}"
    if lower:
        ck = ck.lower()
    return b"$" + body.encode() + b"*" + ck.encode() + b"\r\n"


def rmc(t, status, date):
    return f"GPRMC,{t},{status},4717.11437,N,00833.91522,E,0.004,77.52,{date},,,A"


def gga(t, fix, sats, talker="GP"):
    return f"{talker}GGA,{t},4717.11399,N,00833.91590,E,{fix},{sats},1.01,499.6,M,48.0,M,,"


def fields(body):
    """What the model expects to be decoded."""
    f = body.split(",")
    t = f[1]
    hms = [int(t[0:2]), int(t[2:4]), int(t[4:6])] if len(t) >= 6 else [0, 0, 0]
    if f[0][2:] == "RMC":
        d = f[9]
        dmy = [int(d[0:2]), int(d[2:4]), int(d[4:6])] if len(d) >= 6 else [0, 0, 0]
        return "RMC", hms + [ord(f[2][0]) if f[2] else 0] + dmy
    if f[0][2:] == "GGA":
        return "GGA", hms + [int(f[6] or 0), int(f[7] or 0)]
    return "other", None


class Uart:
    def __init__(self, b, bit_ns):
        self.b, self.bit = b, round(bit_ns * 1000)
        b.drive(RX, 1)

    async def byte(self, v, stop=1):
        b = self.b
        b.drive(RX, 0)
        await Timer(self.bit, unit="ps")
        for k in range(8):
            b.drive(RX, (v >> k) & 1)
            await Timer(self.bit, unit="ps")
        b.drive(RX, stop)
        await Timer(self.bit, unit="ps")
        b.drive(RX, 1)

    async def send(self, data, bad_stop_at=None):
        """Returns the time (ns) of the middle of each byte's stop bit."""
        mids = []
        for i, v in enumerate(data):
            await self.byte(v, stop=0 if i == bad_stop_at else 1)
            mids.append(get_sim_time("ns") - self.bit / 2000)
            if i == bad_stop_at:
                await Timer(2 * self.bit, unit="ps")   # idle again before the next start bit
        return mids


def counts_at(pps, t_ns, slack_ns=3000):
    """PPS counts (mod 256) the firmware may have stored at t_ns: rising edges before it,
    either way for an edge within slack_ns."""
    lo = sum(1 for r in pps.rises if r < t_ns - slack_ns)
    hi = sum(1 for r in pps.rises if r < t_ns + slack_ns)
    return {c & 0xFF for c in range(lo, hi + 1)}


async def results(b):
    m = await mem(b, 0x00, 0x1E)
    return dict(per=m[0] | m[1] << 8 | m[2] << 16, wid=m[3] | m[4] << 8 | m[5] << 16, cnt=m[6],
                c=m[8:13], rmc=m[0x10:0x18], gga=m[0x18:0x1E])


class Pps:
    def __init__(self, b, period_ns, high_ns):
        self.b, self.period, self.high = b, period_ns, high_ns
        self.rises, self.on = [], True
        b.drive(PPS, 0)
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Timer(self.period - self.high, unit="ns")
            if not self.on:
                return
            self.rises.append(get_sim_time("ns"))
            self.b.drive(PPS, 1)
            await Timer(self.high, unit="ns")
            self.b.drive(PPS, 0)

    def stop(self):
        """No new pulse; a pulse already high is finished."""
        self.on = False


async def start(dut, bit_ticks=0):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    b.drive(PPS, 0)
    await load(b, fw(), 3, data={0x1E: bit_ticks >> 8, 0x1F: bit_ticks & 0xFF})
    await ClockCycles(dut.clk, 100)
    return b


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_nmea_sentences(dut):
    """115200 bit/s, every sentence back to back with the PPS every 2 ms (0.2 ms high): RMC
    (valid, then V with an empty date), GGA from GP and GN talkers, GSV and TXT (other),
    then errors: a wrong checksum, lower-case checksum digits, a '$' inside a sentence, a
    stop bit low; a good RMC afterwards. Every accepted sentence's values and PPS count are
    checked, and the counters. Then the same at 38400 bit/s with the sender 2.5 % fast."""
    rows = []
    for bit_ticks, bit_ns in ((0, 217 * 40), (651, 651 * 40 / 1.025)):
        b = await start(dut, bit_ticks)
        pps = Pps(b, 2_000_000, 200_000)
        u = Uart(b, bit_ns)
        await Timer(300, unit="us")
        seq = [
            (rmc("083559.00", "A", "091202"), {}),
            (gga("092725.00", 1, "08"), {}),
            (gga("235959.50", 2, "12", talker="GN"), {}),
            ("GPGSV,3,1,11,03,03,111,00,04,15,270,00,06,01,010,00,13,06,292,00", {}),
            ("GPTXT,01,01,02,u-blox ag - www.u-blox.com", {}),
            (rmc("101010.00", "V", ""), {}),
            (rmc("121212.00", "A", "311299"), dict(bad=0x01)),
            (rmc("131313.00", "A", "010100"), dict(lower=True)),
        ]
        want_c = [0, 0, 0, 0, 0]
        prev = await results(b)
        for body, kw in seq:
            data = sentence(body, **kw)
            mids = await u.send(data)
            r = await results(b)
            if kw:
                # a sentence that fails its checksum is not taken: the stored values stay
                assert (r["rmc"], r["gga"]) == (prev["rmc"], prev["gga"]), (body, kw, r, prev)
            prev = r
            ok_cnt = counts_at(pps, mids[-3])          # the second checksum digit
            kind, vals = fields(body)
            if kw.get("bad"):
                want_c[3] += 1
            elif kw.get("lower"):
                want_c[4] += 1
            elif kind == "RMC":
                want_c[0] += 1
                assert r["rmc"][:7] == vals and r["rmc"][7] in ok_cnt, (body, r["rmc"], vals, ok_cnt)
            elif kind == "GGA":
                want_c[1] += 1
                assert r["gga"][:5] == vals and r["gga"][5] in ok_cnt, (body, r["gga"], vals, ok_cnt)
            else:
                want_c[2] += 1
            assert r["c"] == want_c, (body, r["c"], want_c)
        # '$' inside a sentence: the open one is lost, the new one decoded
        part = sentence(gga("010203.00", 1, "05"))[:20]
        await u.send(part + sentence(rmc("020304.00", "A", "150626")))
        want_c[4] += 1
        want_c[0] += 1
        r = await results(b)
        assert r["c"] == want_c and r["rmc"][:7] == fields(rmc("020304.00", "A", "150626"))[1], r
        # a stop bit low inside a sentence: dropped as a format error
        await u.send(sentence(gga("030405.00", 1, "07")), bad_stop_at=10)
        want_c[4] += 1
        r2 = await results(b)
        assert (r2["rmc"], r2["gga"]) == (r["rmc"], r["gga"]), ("stop bit low", r2, r)
        await u.send(sentence(gga("040506.00", 6, "3")))
        want_c[1] += 1
        r = await results(b)
        assert r["c"] == want_c and r["gga"][:5] == [4, 5, 6, 6, 3], r
        pps.stop()
        lt = await late(b)
        assert lt == (0, 0), lt
        rows.append((bit_ticks or 217, round(1e9 / (bit_ticks or 217) / 40), want_c, r["cnt"]))
    dut._log.info(f"NMEA (bit ticks, nominal bit/s, counters RMC/GGA/other/checksum/format, PPS "
                  f"count at the end): {rows}; 38400 run with the sender 2.5 % fast")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_pps(dut):
    """PPS with periods of 1 ms (0.1 ms high), 2.5 ms (0.75 ms high) and 30 ms (3 ms high;
    75000 slots, past the 16-bit carry) while NMEA sentences arrive: period and width in
    slots within one slot of the true values; the count advances by one per rising edge;
    the PPS hart never runs late."""
    b = await start(dut)
    u = Uart(b, 217 * 40)
    rows = []
    for period_us, high_us, n in ((1000, 100, 4), (2500, 750, 3), (30000, 3000, 2)):
        pps = Pps(b, period_us * 1000, high_us * 1000)
        r0 = await results(b)
        for _ in range(n):
            await u.send(sentence(rmc("083559.00", "A", "091202")))
            t_end = get_sim_time("ns") + period_us * 1000
            while get_sim_time("ns") < t_end:
                await Timer(min(200, period_us // 4), unit="us")
        pps.stop()
        await Timer(high_us + 100, unit="us")
        r = await results(b)
        per_true = period_us * 1000 / SLOT_NS
        wid_true = high_us * 1000 / SLOT_NS
        # the periods are whole numbers of slots and every edge has the same phase in its
        # slot, so the counts must be exact
        assert r["per"] == per_true, (period_us, r["per"], per_true)
        assert r["wid"] == wid_true, (high_us, r["wid"], wid_true)
        assert (r["cnt"] - r0["cnt"]) & 0xFF == len(pps.rises), (r["cnt"], r0["cnt"], len(pps.rises))
        rows.append((period_us, high_us, r["per"], round(per_true), r["wid"], round(wid_true)))
    assert (await late(b)) == (0, 0)
    dut._log.info(f"PPS (period us, high us, period slots measured/true, width slots measured/true): "
                  f"{rows}; slot = 10 ticks = 400 ns; late flags 0")
