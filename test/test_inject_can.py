# CAN 결함 주입 펌웨어(inject_can.pe)의 버스 비트열과, Bosch CAN 2.0 원문으로 쓴 수신 노드 모델의 오류 검출·REC 변화를 예측과 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/inject_can.pe (docs/inject.md, section CAN).
Run from a private build directory: COCOTB_TEST_MODULES=test_inject_can (INJ_CAN_FW selects
another firmware file, for the planted-bug controls; INJ_CAN_DEBUG=1 prints the expected
and the sent bits of every attempt).

The receiver on the bus is a model written from Bosch CAN Specification 2.0 (1991), not
from the firmware: frame layout and fixed-form fields (Part A 3.1.1), error frame, active
and passive error flag, error delimiter (3.1.3), intermission (3.1.5), message validation
for receivers (4: valid if no error up to the last but one EOF bit), stuffing (5), error
detection and the bit at which the flag starts (6.1, 6.2) and the error counts (7, rules
1, 2, 6, 8, 9, 11 through test/can_rules.py). It hard-syncs on SOF and samples at 75 % of
every bit (the chip sends on an exact grid; the model does not resynchronize).
Expected values are worked out here from the meaning of the table types and the same
documents: the bus bit stream the chip must send (CRC-15 and stuffing of test/test_can.py),
where the receiver must find the error, the result the chip must log and the receive error
count after every attempt. Results are printed as 'INJCAN ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from can_rules import Confinement  # noqa: E402
from test_can import crc15, frame_fields  # noqa: E402
from test_can_gen import CanBench, decode_fields  # noqa: E402

FW = os.environ.get("INJ_CAN_FW", os.path.join(HERE, "..", "firmware", "inject_can.pe"))
TICK_NS = 40
TAB, FRM, LOG = 0x10, 0xA0, 0xB0
FLIP, STUFF, FORM, ACK, EFLAG = 1, 9, 10, 11, 12
# Bit time in ticks (INJ_CAN_BIT: 50 = 500 kbit/s, 100 = 250 kbit/s); chip readback at 72 %
BIT = int(os.environ.get("INJ_CAN_BIT", "50"))
SP = BIT * 72 // 100
IDENT, DATA = 0x123, [0xF7, 0x3C]
NB = 19 + 8 * len(DATA)


def log(*a):
    print("INJCAN", *a, flush=True)


# ---------------------------------------------------------------- expectations (spec)
def crc_bits(bits):
    c = crc15(bits)
    return [(c >> (14 - i)) & 1 for i in range(15)]


def expect_stream(frame, entries):
    """Bus bits the chip must send for one attempt with the active entries (POS, type,
    VAL): returns (levels, kind, tail) with kind 'end' (whole frame to EOF 7) or 'stop'
    (after STUFF or EFLAG) and tail the index of the CRC delimiter (None for 'stop')."""
    flips = {p for p, t, v in entries if t == FLIP}
    stp = [p for p, t, v in entries if t == STUFF]
    ef = [(p, v) for p, t, v in entries if t == EFLAG]
    form = [v for p, t, v in entries if t == FORM]
    ackt = any(t == ACK for p, t, v in entries)
    true = frame + crc_bits(frame)            # CRC over the true bits
    out, last, run = [], None, 0
    for i, v in enumerate(true):
        if ef and i == ef[0][0]:
            return out + [0] * ef[0][1], "stop", None
        v ^= i in flips
        out.append(v)
        run = run + 1 if v == last else 1
        last = v
        if run == 5:
            if stp and i >= stp[0]:
                return out + [v], "stop", None   # six equal bits
            out.append(1 - v)
            last, run = 1 - v, 1
    tail = [1, 0 if ackt else 1, 1] + [1] * 7     # CRC del, ACK slot, ACK del, EOF 1..7
    if form:
        tail[0 if form[0] == 0 else form[0] + 1] = 0
    return out + tail, "end", len(out)


def run_before(levels, i):
    """Equal bits in a row ending at levels[i - 1] with the level of levels[i - 1]."""
    n, j = 0, i - 1
    while j >= 0 and levels[j] == levels[i - 1]:
        n, j = n + 1, j - 1
    return n


def expect_attempt(frame, entries, conf, ack_node=True):
    """What the receiver must see in one attempt and what the chip must log; updates conf
    (the receiver's counts after Bosch 2.0 Part A 7). Returns a dict."""
    lv, kind, tail = expect_stream(frame, entries)
    form = [v for p, t, v in entries if t == FORM]
    crc_ok = not any(t == FLIP for p, t, v in entries)
    if kind == "stop":
        ef = [(p, v) for p, t, v in entries if t == EFLAG]
        if ef:
            s = len(lv) - ef[0][1]                   # first flag bit
            r = run_before(lv, s) if lv[s - 1] == 0 else 0
            det = s + (6 - r) - 1                    # sixth dominant bit in a row
        else:
            det = len(lv) - 1                        # the wrong stuff bit
        flag = conf.flag()
        conf.rx_error()                              # rule 1
        kf = det + 1                                 # 6.2: the flag starts at the next bit
        # Holds only while an EFLAG drives at least 6 - r dominant bits past its stuff error
        # (the table uses VAL 6 and 14): then the chip's run covers the flag and ends at len(lv).
        conf.after_flag(False, max(0, len(lv) - (kf + 6)))   # rules 2 and 6
        return dict(rx="stuff", det=det, flag=flag, chip=(4, len(lv)), rec=conf.rec)
    if form and form[0] == 8:                        # EOF bit 7: no error for a receiver (4)
        conf.rx_ok()
        if conf.rec_range:
            conf.adopt_rec(127)
        return dict(rx="ok", eof7=True, chip=(1, len(lv)), rec=conf.rec)
    if form and form[0] == 0:                        # dominant CRC delimiter: form error
        det = tail
    else:
        det = None
    if det is None and not crc_ok:                   # CRC error: flag after the ACK delimiter
        flag = conf.flag()
        conf.rx_error()
        kf = tail + 3
        return dict(rx="crc", det=tail + 2, flag=flag, chip=(2, kf), rec=conf.rec)
    if det is not None:
        flag = conf.flag()
        conf.rx_error()
        # the flag from tail + 1 (ACK slot): the chip reads it there as an ACK and stops
        # at the ACK delimiter, which it sends recessive
        return dict(rx="form", det=det, flag=flag, chip=(2, tail + 2), rec=conf.rec)
    # CRC good and CRC delimiter recessive: the receiver sends the ACK (or not)
    if ack_node:
        conf.rx_ok()                                 # rule 8, after the ACK slot
        if conf.rec_range:
            conf.adopt_rec(127)
    if form:                                         # ACK delimiter or EOF 1..6 dominant
        k = form[0] + 1
        flag = conf.flag()
        conf.rx_error()
        return dict(rx="form", det=tail + k, flag=flag, chip=(2, tail + k + 1), rec=conf.rec)
    acked = ack_node or any(t == ACK for p, t, v in entries)
    return dict(rx="ok", chip=(1 if acked else 3, len(lv)), rec=conf.rec)


# ---------------------------------------------------------------- receiver model
class RxNode:
    """One CAN receiver after Bosch 2.0 Part A (see the module docstring). `log` has one
    dict per frame: rx ('ok', 'stuff', 'crc', 'form'), det (bus bit of the error, SOF = 0),
    flag ('active' / 'passive'), dom (dominant bits right after its flag), rec, eof7."""

    def __init__(self, b, ack=True, sp=0.75):
        self.b, self.ack, self.sp = b, ack, sp
        self.conf = Confinement()
        self.log = []
        cocotb.start_soon(self._run())

    async def _at(self, k, frac):
        t = int(round(self.t0 + (k + frac) * self.b.T))
        await Timer(t - get_sim_time("ps"), unit="ps")

    async def _sample(self, k):
        await self._at(k, self.sp)
        return self.b.bus()

    async def _run(self):
        while True:
            await self.b.fall()
            self.t0 = get_sim_time("ps")
            ev = await self._frame()
            log("model", ev)
            self.log.append(ev)

    async def _frame(self):
        k, last, run, bits = 0, None, 0, []
        while True:                                  # SOF .. CRC, destuffed
            v = await self._sample(k)
            if run == 5:
                if v == last:
                    return await self._error("stuff", k)
                last, run, k = v, 1, k + 1
                continue
            run = run + 1 if v == last else 1
            last = v
            bits.append(v)
            k += 1
            f = decode_fields(bits)
            if f and len(bits) == f["nbits"]:
                break
        if run == 5:                                 # stuff bit after the last CRC bit
            v = await self._sample(k)
            if v == last:
                return await self._error("stuff", k)
            k += 1
        if await self._sample(k) == 0:               # CRC delimiter
            return await self._error("form", k)
        k += 1
        slot = k
        if f["crc_ok"] and self.ack:
            await self._at(slot, 0)
            self.b.drive(0)
            await self._at(slot + 1, 0)
            self.b.drive(1)
            self.conf.rx_ok()                        # rule 8
            if self.conf.rec_range:
                self.conf.adopt_rec(127)
        else:
            await self._sample(slot)
        k += 1
        if await self._sample(k) == 0:               # ACK delimiter
            return await self._error("form", k)
        if not f["crc_ok"]:
            return await self._error("crc", k)       # 6.2: flag after the ACK delimiter
        for j in range(6):                           # EOF 1..6
            k += 1
            if await self._sample(k) == 0:
                return await self._error("form", k)
        k += 1
        eof7 = await self._sample(k) == 0            # 4: not an error for a receiver
        for j in range(3):                           # intermission
            k += 1
            await self._sample(k)
        return dict(rx="ok", eof7=eof7, rec=self.conf.rec, state=self.conf.state)

    async def _error(self, kind, det):
        c = self.conf
        flag = c.flag()                              # rule 9: chosen before the count moves
        c.rx_error()                                 # rule 1
        kf = det + 1
        if flag == "active":
            await self._at(kf, 0)
            self.b.drive(0)
            await self._at(kf + 6, 0)
            self.b.drive(1)
            k = kf + 6
        else:                                        # passive flag: six equal bits
            k, n, lv = kf, 0, None
            while n < 6:
                v = await self._sample(k)
                n = n + 1 if v == lv else 1
                lv = v
                k += 1
        dom = 0
        while await self._sample(k) == 0:            # rules 2 and 6
            dom, k = dom + 1, k + 1
        c.after_flag(False, dom)
        k += 1
        quiet = 0
        while quiet < 10:                            # 7 more delimiter bits, intermission
            quiet = quiet + 1 if await self._sample(k) else 0
            k += 1
        return dict(rx=kind, det=det, flag=flag, dom=dom, rec=c.rec, state=c.state)


# ---------------------------------------------------------------- bench
async def start(dut, ack=True):
    b = CanBench(dut)
    b.T = BIT * TICK_NS * 1000
    await b.start()
    node = RxNode(b, ack=ack)
    with open(FW, encoding="utf8") as f:
        words, _ = assemble(f.read())
    b.words = words
    return b, node


async def run(b, entries, maxtry=8, frame=None):
    """Load, write the table (POS, type, VAL, CNT), start, wait for the answer.
    Returns (answer, log pairs, table CNTs, chip SOF times)."""
    frame = frame or frame_fields(IDENT, DATA)
    nb = len(frame)
    fb = [0] * 10
    for i, v in enumerate(frame):
        fb[i // 8] |= v << (7 - i % 8)
    data = {0: SP - 1, 1: BIT - SP - 1, 2: nb, 3: maxtry}
    for i in range(4):
        e = entries[i] if i < len(entries) else (0, 0, 0, 0)
        for j, v in enumerate(e):
            data[TAB + 4 * i + j] = v
    for i, v in enumerate(fb):
        data[FRM + i] = v
    await b.xfer([0x01, 0])
    await Bench.load(b, b.words)
    await b.xfer([0x01, 4])
    for a, v in sorted(data.items()):
        await b.xfer([0x12, a, v])
    await b.xfer([0x01, 1])
    n0 = len(b.p0_edges)
    await Bench.send(b, [1])
    ans = (await b.recv(1, timeout_ms=60))[0]
    ntry = (await b.xfer([0x13, 4, 0]))[2]
    lg = (await b.xfer([0x13, LOG] + [0] * (2 * ntry)))[2:]
    cnt = [(await b.xfer([0x13, TAB + 4 * i + 3, 0]))[2] for i in range(4)]
    edges = b.p0_edges[n0:]
    return ans, [(lg[2 * i], lg[2 * i + 1]) for i in range(ntry)], cnt, edges


def frames_of(edges, T):
    """Split the chip's TXD edges into attempts: (SOF time, [edge times])."""
    out = []
    for t, lv in edges:
        if lv == 0 and (not out or t - out[-1][1][-1] > 12 * T):
            out.append((t, [t]))
        elif out:
            out[-1][1].append(t)
    return out


def chip_levels(edges, t_sof, n, T):
    """The chip's TXD level in the middle of bus bits 0 .. n - 1 of the attempt at t_sof."""
    lv, j, out = 1, 0, []
    for k in range(n):
        t = t_sof + (k + 0.5) * T
        while j < len(edges) and edges[j][0] <= t:
            lv = edges[j][1]
            j += 1
        out.append(lv)
    return out


async def case(b, node, name, entries, plans, maxtry=8, ack_node=True):
    """entries: table (POS, type, VAL, CNT). plans: the active entries (POS, type, VAL)
    of each attempt; the chip must stop after len(plans) attempts. Checks the chip log,
    the bits on TXD, the bit grid, the receiver's verdict and its count per attempt."""
    frame = frame_fields(IDENT, DATA)
    T = b.T
    conf = node.conf
    exp_conf = Confinement()
    exp_conf.rec, exp_conf.tec = conf.rec, conf.tec
    nlog = len(node.log)
    ans, lg, cnt, edges = await run(b, entries, maxtry)
    await Timer(20 * T // 1000, unit="ns")           # the receiver ends its last frame
    log(name, "answer", hex(ans), "log", [(hex(a), p) for a, p in lg], "cnt", cnt)
    fr = frames_of([(t, lv) for t, lv in edges], T)
    if os.environ.get("INJ_CAN_DEBUG"):
        for (t_sof, ts), act in zip(fr, plans + [[]] * len(fr)):
            lv = expect_stream(frame, act)[0]
            log("dbg exp ", "".join(map(str, lv)))
            log("dbg chip", "".join(map(str, chip_levels(edges, t_sof, len(lv), T))))
            log("dbg edges ticks", [(t - t_sof) / (TICK_NS * 1000) for t in ts[:12]])
    assert len(lg) == len(plans), f"{name}: {len(lg)} attempts, expected {len(plans)}"
    assert len(fr) == len(plans), f"{name}: {len(fr)} frames on TXD"
    got = node.log[nlog:]
    assert len(got) == len(plans), f"{name}: receiver saw {len(got)} frames"
    for a, (act, (res, pos), (t_sof, ts), ev) in enumerate(zip(plans, lg, fr, got)):
        e = expect_attempt(frame, act, exp_conf, ack_node)
        lv, kind, tail = expect_stream(frame, act)
        assert all((t - t_sof) % T == 0 for t in ts), f"{name} {a}: edge off the bit grid"
        n = e["chip"][1] if e["chip"][0] != 2 else e["chip"][1] + 1
        n = min(n, len(lv))
        assert chip_levels([(t, lv0) for t, lv0 in edges], t_sof, n, T) == lv[:n], \
            f"{name} {a}: TXD bits"
        assert (res & 0x7F, pos) == e["chip"], f"{name} {a}: chip log {(res, pos)} expected {e['chip']}"
        assert ev["rx"] == e["rx"], f"{name} {a}: receiver {ev} expected {e}"
        if "det" in e:
            assert ev["det"] == e["det"] and ev["flag"] == e["flag"], f"{name} {a}: {ev} {e}"
        if e.get("eof7"):
            assert ev["eof7"], f"{name} {a}: EOF 7 not dominant"
        assert ev["rec"] == e["rec"], f"{name} {a}: REC {ev['rec']} expected {e['rec']}"
        log(name, a, "chip", (hex(res), pos), "rx", ev["rx"], ev.get("det"), ev.get("flag"),
            "REC", ev["rec"], "state", ev["state"])
    assert (lg[-1][0] & 0x7F) == ans & 0x7F
    return cnt


def ent(pos, typ, val=0, cnt=1):
    return (pos, typ, val, cnt)


# ---------------------------------------------------------------- tests
@cocotb.test()
@no_late_at_end
async def test_inject_can_clean(dut):
    """Empty table: one attempt, ACKed; the bits are the specification's frame."""
    b, node = await start(dut)
    cnt = await case(b, node, "clean", [], [[]])
    assert cnt == [0, 0, 0, 0]


@cocotb.test()
@no_late_at_end
async def test_inject_can_matrix(dut):
    """One fault per case, CNT 1, then the clean retransmission: ID, data and CRC bit
    flips, a stuff violation, dominant CRC delimiter, ACK delimiter, EOF 1 and EOF 7,
    an active error flag. The receiver's REC follows rules 1 and 8."""
    b, node = await start(dut)
    cases = [
        ("flip_id", [ent(3, FLIP)]),
        ("flip_data", [ent(25, FLIP)]),
        ("flip_crc", [ent(NB + 4, FLIP)]),
        ("stuff", [ent(0, STUFF)]),
        ("form_crcdel", [ent(0, FORM, 0)]),
        ("form_ackdel", [ent(0, FORM, 1)]),
        ("form_eof1", [ent(0, FORM, 2)]),
        ("eflag6", [ent(20, EFLAG, 6)]),
    ]
    for name, entries in cases:
        act = [(p, t, v) for p, t, v, c in entries]
        await case(b, node, name, entries, [act, []])
    await case(b, node, "form_eof7", [ent(0, FORM, 8)], [[(0, FORM, 8)]])


@cocotb.test()
@no_late_at_end
async def test_inject_can_ack(dut):
    """No receiver ACKs: three attempts end with 'no ACK'; with the ACK type the chip
    drives its own ACK slot and the first attempt is ACKed."""
    b, node = await start(dut, ack=False)
    await case(b, node, "no_ack", [], [[], [], []], maxtry=3, ack_node=False)
    await case(b, node, "ack_own", [ent(0, ACK)], [[(0, ACK, 0)]], ack_node=False)


@cocotb.test()
@no_late_at_end
async def test_inject_can_passive(dut):
    """Long error flags (14 dominant bits): REC + 1 (rule 1) + 8 (rule 2) per attempt;
    the receiver turns error passive at 128 (rule 9) and sends passive flags, a good frame
    sets REC to 127 or less (rule 8) and it is error active again (rule 11)."""
    b, node = await start(dut)
    act = [(20, EFLAG, 14)]
    await case(b, node, "eflag14", [ent(20, EFLAG, 14, 16)], [act] * 16 + [[]], maxtry=17)
    assert node.conf.rec <= 127 and node.conf.state == 0


# The board sequence of the PREREG (one host start per step, MAX = number of attempts,
# the counts read after every step): name, table, attempts. REC after each step is
# checked against expect_attempt and printed as 'INJCAN plan ...'.
BOARD_PLAN = [
    ("clean_0", [], [[]]),
    ("flip_id", [ent(3, FLIP)], [[(3, FLIP, 0)]]),
    ("flip_data", [ent(25, FLIP)], [[(25, FLIP, 0)]]),
    ("flip_crc", [ent(NB + 4, FLIP)], [[(NB + 4, FLIP, 0)]]),
    ("stuff", [ent(0, STUFF)], [[(0, STUFF, 0)]]),
    ("form_crcdel", [ent(0, FORM, 0)], [[(0, FORM, 0)]]),
    ("form_ackdel", [ent(0, FORM, 1)], [[(0, FORM, 1)]]),
    ("form_eof1", [ent(0, FORM, 2)], [[(0, FORM, 2)]]),
    ("form_eof7", [ent(0, FORM, 8)], [[(0, FORM, 8)]]),
    ("eflag6", [ent(20, EFLAG, 6)], [[(20, EFLAG, 6)]]),
    ("eflag14", [ent(20, EFLAG, 14)], [[(20, EFLAG, 14)]]),
    ("ack_own", [ent(0, ACK)], [[(0, ACK, 0)]]),
    ("clean_1", [], [[]]),
    ("eflag14_x14", [ent(20, EFLAG, 14, 14)], [[(20, EFLAG, 14)]] * 14),
    ("clean_2", [], [[]]),
]


@cocotb.test()
@no_late_at_end
async def test_inject_can_board_plan(dut):
    """The step sequence planned for the KD240, each step one host start with MAX equal
    to its attempts: the receiver's REC and state after every step as predicted."""
    b, node = await start(dut)
    # Counted by hand from Bosch 2.0 Part A 7 (not from can_rules), so a fault shared by
    # the model and the expectation (both use Confinement) still fails here.
    want = {"clean_0": 0, "flip_id": 1, "flip_data": 2, "flip_crc": 3, "stuff": 4,
            "form_crcdel": 5, "form_ackdel": 5, "form_eof1": 5, "form_eof7": 4, "eflag6": 5,
            "eflag14": 14, "ack_own": 13, "clean_1": 12, "eflag14_x14": 138, "clean_2": 127}
    for name, entries, plans in BOARD_PLAN:
        await case(b, node, name, entries, plans, maxtry=len(plans))
        log("plan", name, "REC", node.conf.rec, "TEC", node.conf.tec, "state", node.conf.state)
        assert node.conf.rec == want[name], f"{name}: REC {node.conf.rec}, counted {want[name]}"
        assert node.conf.tec == 0
        assert node.conf.state == (1 if name == "eflag14_x14" else 0), f"{name}: state {node.conf.state}"


# PREREG revision 3 (2026-12-05): the 14 attempts of eflag14_x14 as 14 steps of one attempt
# each, the REC read after every one, so the board tells which of two readings of the
# receiver holds once REC passes 127: H1 (REC stays) or H2 (Bosch 2.0 rules 1 and 2 as
# before, +9 each). This model follows H2. H1 (REC stays at 129 from a13 on, as the KD240 gave in
# 3 of 3 runs) is not modelled here; see the PREREG revision 3.
BOARD_PLAN_R3 = BOARD_PLAN[:13] + [
    ("eflag14_a%02d" % i, [ent(20, EFLAG, 14)], [[(20, EFLAG, 14)]]) for i in range(1, 15)
] + [("clean_2", [], [[]])]


@cocotb.test()
@no_late_at_end
async def test_inject_can_board_plan_r3(dut):
    """BOARD_PLAN_R3: as test_inject_can_board_plan up to clean_1, then eflag14 once per step
    fourteen times, then clean_2: REC, TEC and state after every step as counted by hand (H2).
    The board (H1) differs from a13 on."""
    b, node = await start(dut)
    want = {"clean_0": 0, "flip_id": 1, "flip_data": 2, "flip_crc": 3, "stuff": 4,
            "form_crcdel": 5, "form_ackdel": 5, "form_eof1": 5, "form_eof7": 4, "eflag6": 5,
            "eflag14": 14, "ack_own": 13, "clean_1": 12, "clean_2": 127}
    want.update({"eflag14_a%02d" % i: 12 + 9 * i for i in range(1, 15)})
    for name, entries, plans in BOARD_PLAN_R3:
        await case(b, node, name, entries, plans, maxtry=len(plans))
        log("plan", name, "REC", node.conf.rec, "TEC", node.conf.tec, "state", node.conf.state)
        assert node.conf.rec == want[name], f"{name}: REC {node.conf.rec}, counted {want[name]}"
        assert node.conf.tec == 0
        passive = name.startswith("eflag14_a") and want[name] >= 128
        assert node.conf.state == (1 if passive else 0), f"{name}: state {node.conf.state}"
