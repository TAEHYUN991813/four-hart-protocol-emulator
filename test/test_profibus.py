# Wikipedia 와 공개 DP master(profirust)로 쓴 독립 PROFIBUS DP master 모델로 profibus.pe(slave)의 telegram, FCS, TSDR, Set_Prm/Chk_Cfg/Data_Exchange 순서를 bit 시간 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/profibus.md), COCOTB_TEST_MODULES=test_profibus;
PB_FW selects another firmware file (controls).

IEC 61158 / EN 50170 were not read (not free). The master model follows two public
secondary sources that agree: Wikipedia "Profibus" (start delimiters SD1 10h, SD2 68h,
SD3 A2h, SD4 DCh, FCS = the byte sum, even parity with start and stop bits, the SYN pause
of at least 33 idle bits before a request, SAP 60 Slave_Diag, 61 Set_Prm, 62 Chk_Cfg) and
the open-source DP master profirust (src/fdl/telegram.rs: SD1/SD2 layout, end delimiter
16h, SC E5h, DA/SA bit 7 for a SAP byte, FC bit 6 request, bit 5 FCB, bit 4 FCV, function
9 FDL status, 13 SRD high, response 0 OK, 3 SAP not enabled, 8 data low; src/fdl/
active.rs: 33 bit times before every transmission; src/fdl/parameters.rs: min TSDR 11
bits by default; src/dp/peripheral.rs: Set_Prm data station status, WD factors, min TSDR,
ident, group; Slave_Diag flags not ready 02h, configuration fault 04h, parameter fault
40h, parameters required 0100h, the permanent bit 0400h, master address 255 for none,
ident big endian; Chk_Cfg data the configuration bytes; SSAP 62 for MS0).
The pins, the host input frames and the data memory addresses come from the firmware
header. Results are printed as 'PB ...' lines.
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
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("PB_FW", os.path.join(HERE, "..", "firmware", "profibus.pe"))
TX, RX, DE = 3, 4, 5            # slave pins: TX out, RX in
TS, IDH, IDL, BTH, BTL, STATE = 0, 1, 2, 3, 4, 5
NIN, NOUT, CFG, C_DX, C_BAD, C_REP, IN, OUT = 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x18
MASTER = 2
IDENT = (0x0F, 0x42)


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def fcs(b):
    return sum(b) & 0xFF


def sd1(da, sa, fc):
    return [0x10, da, sa, fc, fcs([da, sa, fc]), 0x16]


def sd2(da, sa, fc, data, dsap=None, ssap=None):
    body = [da | (0x80 if dsap is not None else 0), sa | (0x80 if ssap is not None else 0), fc]
    if dsap is not None:
        body += [dsap, ssap]
    body += list(data)
    return [0x68, len(body), len(body), 0x68] + body + [fcs(body), 0x16]


class Master:
    """DP master at the logic pins of the transceiver: it drives the slave's RX and reads
    its TX; bit time in ns."""

    def __init__(self, b, bit_ns):
        self.b, self.bit = b, bit_ns
        b.drive(RX, 1)
        self.tx = Edges(b, TX)
        self.de = Edges(b, DE)
        self.fcb = 1

    async def char(self, v, parity_err=False):
        p = bin(v).count("1") & 1 ^ (1 if parity_err else 0)
        for x in [0] + [v >> i & 1 for i in range(8)] + [p, 1]:
            self.b.drive(RX, x)
            await Timer(round(self.bit), unit="ns")

    async def request(self, tel, wait_bits=230, parity_err_at=None):
        """TSYN, the telegram back to back, then wait for an answer; returns (bytes, the
        response start in clocks, the request end in clocks)."""
        await Timer(round(33 * self.bit), unit="ns")
        for k, v in enumerate(tel):
            await self.char(v, parity_err=(k == parity_err_at))
        t_end = now_clk()
        await Timer(round(wait_bits * self.bit), unit="ns")
        return self.decode(t_end), t_end

    def decode(self, t0, bit_clk=266):
        out, ev = [], [(t, v) for t, v in self.tx.ev if t >= t0]
        i = 0
        while i < len(ev):
            t, v = ev[i]
            if v == 0:
                bits = [self.tx.level_at(t + round((1.5 + k) * bit_clk)) for k in range(10)]
                byte = sum(bits[k] << k for k in range(8))
                out.append((t, byte, bits[8], bits[9]))
                end = t + round(10.5 * bit_clk)
                while i < len(ev) and ev[i][0] < end:
                    i += 1
                continue
            i += 1
        return out

    def fc_srd(self):
        self.fcb ^= 1
        return 0x40 | self.fcb << 5 | 0x10 | 0x0D


def check_chars(resp):
    for _, v, p, s in resp:
        assert p == bin(v).count("1") & 1 and s == 1, f"parity or stop of {v:#x}"


async def boot(dut, data):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    words, _ = await load(b, text(), 1, data=data)
    await ClockCycles(dut.clk, 200)
    return b, len(words)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_pb_slave(dut):
    """187.5 kbit/s: FDL status, Slave_Diag, Data_Exchange before parameters, Set_Prm with
    a wrong ident, Set_Prm (min TSDR 20), Chk_Cfg wrong and right, Data_Exchange with FCB
    toggling, a repeated FCB, inputs from the host; TSDR, DE, bit times, no gaps."""
    b, words = await boot(dut, {NIN: 2, NOUT: 3, CFG: 0x31, IN: 0xA1, IN + 1: 0xB2})
    m = Master(b, 1e9 / 187500)
    h = Host(b)
    log = {}

    async def ask(name, tel, **kw):
        r, t_end = await m.request(tel, **kw)
        log[name] = (r, t_end)
        return [v for _, v, _, _ in r]

    r = await ask("fdl", sd1(5, MASTER, 0x49))
    assert r == sd1(MASTER, 5, 0x00), f"FDL status {r}"
    r = await ask("diag0", sd2(5, MASTER, m.fc_srd(), [], 60, 62))
    assert r == sd2(MASTER, 5, 0x08, [0x02, 0x05, 0x00, 0xFF] + list(IDENT), 62, 60), f"diag {r}"
    r = await ask("dx0", sd2(5, MASTER, m.fc_srd(), [1, 2, 3]))
    assert r == sd1(MASTER, 5, 0x03), f"Data_Exchange before Set_Prm {r}"
    prm = [0x88, 0x01, 0x14, 20, 0x0F, 0x43, 0x00]
    r = await ask("prm_bad", sd2(5, MASTER, m.fc_srd(), prm, 61, 62))
    assert r == [0xE5], f"Set_Prm {r}"
    r = await ask("diag1", sd2(5, MASTER, m.fc_srd(), [], 60, 62))
    assert r[9:11] == [0x42, 0x05], f"parameter fault {r[9:11]}"
    prm[5] = 0x42
    r = await ask("prm", sd2(5, MASTER, m.fc_srd(), prm, 61, 62))
    assert r == [0xE5]
    r = await ask("cfg_bad", sd2(5, MASTER, m.fc_srd(), [0x21], 62, 62))
    assert r == [0xE5]
    r = await ask("diag2", sd2(5, MASTER, m.fc_srd(), [], 60, 62))
    assert r[9:13] == [0x06, 0x04, 0x00, MASTER], f"configuration fault {r[9:13]}"
    r = await ask("cfg", sd2(5, MASTER, m.fc_srd(), [0x31], 62, 62))
    assert r == [0xE5]
    r = await ask("diag3", sd2(5, MASTER, m.fc_srd(), [], 60, 62))
    assert r[9:11] == [0x00, 0x04], f"ready {r[9:11]}"
    fc = m.fc_srd()
    r = await ask("dx1", sd2(5, MASTER, fc, [0x11, 0x22, 0x33]))
    assert r == sd2(MASTER, 5, 0x08, [0xA1, 0xB2]), f"Data_Exchange {r}"
    assert await h.mem(OUT, 3) == [0x11, 0x22, 0x33]
    r = await ask("dx_rep", sd2(5, MASTER, fc, [0x44, 0x55, 0x66]))   # FCB not toggled
    assert r == sd2(MASTER, 5, 0x08, [0xA1, 0xB2]) and await h.mem(OUT, 3) == [0x11, 0x22, 0x33], \
        "repetition applied"
    h.out += [0xC3, 0xD4]
    await h.wait_sent(500)
    await Timer(200, unit="us")
    r = await ask("dx2", sd2(5, MASTER, m.fc_srd(), [0x77, 0x88, 0x99]))
    assert r == sd2(MASTER, 5, 0x08, [0xC3, 0xD4]) and await h.mem(OUT, 3) == [0x77, 0x88, 0x99], f"{r}"
    for name, (resp, t_end) in log.items():
        check_chars(resp)
    bit = 266
    tsdr = {k: (v[0][0][0] - v[1]) / bit for k, v in log.items()}
    before = [tsdr[k] for k in ("fdl", "diag0", "dx0", "prm_bad", "diag1")]
    after = [tsdr[k] for k in ("prm", "cfg_bad", "diag2", "cfg", "diag3", "dx1", "dx_rep", "dx2")]
    assert all(11 <= t <= 14 for t in before), f"TSDR before Set_Prm {before}"
    assert all(20 <= t <= 23 for t in after), f"TSDR after min TSDR 20 {after}"
    gaps = []
    for resp, _ in log.values():
        gaps += [b2[0] - a[0] for a, b2 in zip(resp, resp[1:])]
    assert all(11 * bit - 2 <= g <= 11 * bit + 2 for g in gaps), f"character spacing {set(gaps)}"
    de = m.de.pulses(1)
    lead = [s_r[0][0] - d[0] for d, s_r in zip(de, [v[0] for v in log.values()])]
    tail = [d[1] - (s_r[-1][0] + 11 * bit) for d, s_r in zip(de, [v[0] for v in log.values()])]
    assert all(bit - 4 <= x <= bit + 4 for x in lead) and all(-4 <= x <= 4 for x in tail), f"DE {lead} {tail}"
    cnt = await h.mem(C_DX, 3)
    assert cnt == [2, 0, 1], f"counters {cnt}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"PB slave 187.5 kbit/s: FDL status, Slave_Diag (02 05 00 FF 0F 42), SAP not enabled before Set_Prm, "
                  f"parameter fault 42h for a wrong ident, configuration fault 06h, ready 00 04; Data_Exchange outputs "
                  f"11 22 33 in, inputs A1 B2 out, a repeated FCB answered without applying 44 55 66, new inputs C3 D4 "
                  f"from the host; TSDR {min(before):.2f}..{max(before):.2f} bit times before Set_Prm (min 11), "
                  f"{min(after):.2f}..{max(after):.2f} from its own answer on (it set 20); characters every {min(gaps)}..{max(gaps)} clocks "
                  f"(11 bits of 266), DE {min(lead)}..{max(lead)} clocks before the first start bit and off within "
                  f"{max(abs(x) for x in tail)} of the last stop bit; counters {cnt}; words {words}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_pb_errors(dut):
    """19.2 kbit/s: a wrong FCS, a parity error, a wrong end delimiter, LE and LEr apart,
    another station, a request with only 11 idle bits after a dropped telegram; then FDL
    status still answered."""
    b, words = await boot(dut, {BTH: 0x05, BTL: 0x16, NIN: 0, NOUT: 0, CFG: 0x00})
    m = Master(b, 1e9 / 19200)
    good = sd1(5, MASTER, 0x49)
    bad_fcs = list(good)
    bad_fcs[4] ^= 1
    bad_ed = list(good)
    bad_ed[5] = 0x17
    le = sd2(5, MASTER, 0x6D, [], 60, 62)
    le[2] += 1
    out = {}
    for name, tel, kw in (("fcs", bad_fcs, {}), ("parity", good, {"parity_err_at": 2}), ("ed", bad_ed, {}),
                          ("le", le, {}), ("other", sd1(6, MASTER, 0x49), {})):
        r, _ = await m.request(tel, wait_bits=60, **kw)
        out[name] = r
    assert all(v == [] for v in out.values()), f"answered {[(k, len(v)) for k, v in out.items()]}"
    r, t_end = await m.request(good, wait_bits=90)
    vals = [v for _, v, _, _ in m.decode(t_end, bit_clk=2604)]
    assert vals == sd1(MASTER, 5, 0x00), f"FDL status at 19.2 kbit/s {vals}"
    bad = (await mem(b, C_BAD))[0]
    assert bad == 4, f"dropped {bad}"
    # A request without the SYN pause: only 11 idle bit times after a dropped telegram (a
    # master leaves at least 33). It is not answered; the next one, after 33, is.
    await m.request(bad_fcs, wait_bits=11)
    for v in good:
        await m.char(v)
    t_end = now_clk()
    await Timer(round(90 * m.bit), unit="ns")
    early = m.decode(t_end, bit_clk=2604)
    assert early == [], f"a request 11 idle bit times after a dropped telegram was answered: {[v for _, v, _, _ in early]}"
    r, t_end = await m.request(good, wait_bits=90)
    vals = [v for _, v, _, _ in m.decode(t_end, bit_clk=2604)]
    assert vals == sd1(MASTER, 5, 0x00), f"FDL status after the request without a SYN pause {vals}"
    assert await late(b) == (0, 0)
    dut._log.info(f"PB errors 19.2 kbit/s: wrong FCS, parity, end delimiter, LE/LEr and another station not answered "
                  f"({bad} dropped, the other station ignored); FDL status answered after; a request 11 idle bit "
                  f"times after a dropped telegram not answered, the next after 33 answered; words {words}")
