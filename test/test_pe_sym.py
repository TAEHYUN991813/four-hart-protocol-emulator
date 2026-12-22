# 기호층(pe_sym)을 SpaceWire 규격 모델과 별도로 쓴 범용 기호 모델(파이썬)로 비트 단위 판정하는 cocotb 시험
# Run with test/Makefile.sym.
"""Symbol layer (src/pe_sym.v) on its own, through test/tb_pe_sym.v.

    make -f Makefile.sym -B [COCOTB_TEST_FILTER=<test>] [SYM_SRC=<folder with pe_sym.v>]

Two kinds of reference, both written here and not from the RTL:
- a SpaceWire character encoder and decoder written from ECSS-E-ST-50-12C Rev.1 5.4.3
  (docs/spacewire.md): a data character is P 0 D0..D7, a control character P 1 T0 T1, the
  parity bit makes the 1s odd over the previous character's data or type bits, itself and the
  flag; Null = ESC FCT. The layer is set up for it by the register values in SPW_CFG.
- a generic symbol model (encode, decode) written from the register description in the
  header of src/pe_sym.v: lengths from the marker bits, parity over a range of the previous
  and of the current symbol, hold, drop, stop on a parity error. It is used with settings
  that are not SpaceWire (other parity ranges, marker positions, length maps, polarity).
Every test compares bit for bit (transmit) or symbol for symbol (receive) and prints
'SYM ...' lines.
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge, Timer

CLK_NS = 20
# Every test ends within 0.4 ms of simulated time; a weakened RTL that makes a test wait
# forever (a control) fails at this limit instead.
TIMEOUT_MS = 5
A_CTRL, A_PSEL, A_MARK, A_LENA, A_LENB, A_TQL, A_TQH, A_STAT = range(8)
A_FAL, A_FAH, A_FBL, A_FBH, A_DAL, A_DAH, A_DBL, A_DBH, A_DML, A_DMH = range(8, 18)
A_TUL, A_TUH, A_TUS, A_CLS = range(18, 22)    # class units (TXPRI v2)
CL_H, CL_M = 1, 2
TX_ON, RX_ON, PAR_ON, PAR_ODD, FILL_ON, FILL_TWO, DROP_ON, DROP_TWO = (1 << i for i in range(8))


# ------------------------------------------------------------------ generic model
class Cfg:
    """Settings of the layer, as the model reads them (names as in src/pe_sym.v)."""

    def __init__(self, ctrl=0, pf=0, pc=0, mpos=0, m_on=0, m_two=0, lens=(0, 0, 0, 0),
                 fa=0, fb=0, da=0, db=0, dm=0):
        self.ctrl, self.pf, self.pc = ctrl, pf, pc
        self.mpos, self.m_on, self.m_two, self.lens = mpos, m_on, m_two, list(lens)
        self.fa, self.fb, self.da, self.db, self.dm = fa, fb, da, db, dm

    def on(self, bit):
        return bool(self.ctrl & bit)

    def regs(self):
        return [(A_CTRL, self.ctrl), (A_PSEL, self.pc << 4 | self.pf),
                (A_MARK, self.m_two << 4 | self.m_on << 3 | self.mpos),
                (A_LENA, self.lens[1] << 4 | self.lens[0]), (A_LENB, self.lens[3] << 4 | self.lens[2]),
                (A_FAL, self.fa & 0xFF), (A_FAH, self.fa >> 8), (A_FBL, self.fb & 0xFF), (A_FBH, self.fb >> 8),
                (A_DAL, self.da & 0xFF), (A_DAH, self.da >> 8), (A_DBL, self.db & 0xFF), (A_DBH, self.db >> 8),
                (A_DML, self.dm & 0xFF), (A_DMH, self.dm >> 8)]


def bit(v, i):
    return (v >> i) & 1


def sym_len(v, c):
    """Length of a symbol whose marker bits are those of v."""
    if c.m_on:
        mk = bit(v, c.mpos) | ((bit(v, c.mpos + 1) << 1) if c.m_two else 0)
        mend = c.mpos + 1 + c.m_two
    else:
        mk, mend = 0, 0
    return min(max(c.lens[mk], mend, 1), 10)


def masked(v, c):
    return v & ((1 << sym_len(v, c)) - 1)


def encode(values, c, prev=None):
    """Line bits of the symbols (raw values; bits above the length are not sent)."""
    out, prev = [], list(prev or [])
    for v in values:
        b = [bit(v, i) for i in range(sym_len(v, c))]
        if c.on(PAR_ON):
            cov = sum(prev[c.pf:]) + sum(b[:c.pc])
            out.append((c.on(PAR_ODD) + cov) % 2)
        out += b
        prev = b
    return out


def matches(x, d, c):
    n = sym_len(x, c)
    return n == sym_len(d, c) and ((x ^ d) & c.dm & ((1 << n) - 1)) == 0


def decode(bits, c):
    """What the receiver gives out for this bit stream: (symbols, errors, drops, held)."""
    hold = (c.on(DROP_ON) and c.on(DROP_TWO)) or (c.on(PAR_ON) and c.pf < 10)
    out, errs, drops, held, prev, i = [], 0, 0, None, [], 0
    while i < len(bits):
        p = None
        if c.on(PAR_ON):
            p, i = bits[i], i + 1
        cur, done = [], False
        while i < len(bits):
            cur.append(bits[i])
            i += 1
            v = sum(b << k for k, b in enumerate(cur))
            mend = (c.mpos + 1 + c.m_two) if c.m_on else 0
            if len(cur) >= mend and len(cur) >= sym_len(v, c):
                done = True
                break
        if not done:
            break
        if c.on(PAR_ON) and (p + sum(prev[c.pf:]) + sum(cur[:c.pc])) % 2 != c.on(PAR_ODD):
            errs += 1
            held = None
            break
        prev = cur
        if c.on(DROP_ON) and not c.on(DROP_TWO) and matches(v, c.da, c):
            drops += 1
            if held is not None:
                out.append(held)
            held = None
        elif c.on(DROP_ON) and c.on(DROP_TWO) and held is not None and matches(held, c.da, c) \
                and matches(v, c.db, c):
            drops += 1
            held = None
        elif hold:
            if held is not None:
                out.append(held)
            held = v
        else:
            out.append(v)
    return out, errs, drops, held


# ------------------------------------------------------------------ SpaceWire, from the standard
ESC, FCT, C01, C10 = ("C", 1, 1), ("C", 0, 0), ("C", 0, 1), ("C", 1, 0)   # (kind, T0, T1)


def spw_encode(chars):
    """5.4.3: P, flag, D0..D7 or T0 T1; odd parity over the previous data/type bits, P, flag."""
    out, prev = [], []
    for ch in chars:
        body = [ch[1], ch[2]] if ch[0] == "C" else [bit(ch[1], i) for i in range(8)]
        flag = 1 if ch[0] == "C" else 0
        p = (1 + sum(prev) + flag) % 2
        out += [p, flag] + body
        prev = body
    return out


def spw_decode(bits):
    chars, prev, i = [], [], 0
    while i + 2 <= len(bits):
        p, flag = bits[i], bits[i + 1]
        n = 2 if flag else 8
        if i + 2 + n > len(bits):
            break
        body = bits[i + 2:i + 2 + n]
        assert (sum(prev) + p + flag) % 2 == 1, f"parity error in the transmitted stream at bit {i}"
        chars.append(("C", body[0], body[1]) if flag else ("D", sum(b << k for k, b in enumerate(body))))
        prev = body
        i += 2 + n
    return chars, i


def spw_value(ch):
    """The symbol value of a character in the layer's form (line order, bit 0 first)."""
    return (1 | ch[1] << 1 | ch[2] << 2) if ch[0] == "C" else ch[1] << 1


SPW_CFG = Cfg(ctrl=0xFF, pf=1, pc=1, mpos=0, m_on=1, m_two=0, lens=(9, 3, 0, 0),
              fa=spw_value(ESC), fb=spw_value(FCT), da=spw_value(ESC), db=spw_value(FCT), dm=0x3FF)

# Settings that are not SpaceWire: other parity ranges, marker positions, length maps, polarity.
GEN = {
    # two-bit marker in the middle, four lengths, parity over all of the previous symbol and the
    # first three bits of this one, even
    "g1": Cfg(ctrl=TX_ON | RX_ON | PAR_ON, pf=0, pc=3, mpos=2, m_on=1, m_two=1, lens=(4, 6, 8, 10)),
    # no marker, length 7, odd parity over this symbol only (previous symbol left out)
    "g2": Cfg(ctrl=TX_ON | RX_ON | PAR_ON | PAR_ODD, pf=10, pc=7, lens=(7, 0, 0, 0)),
    # one-bit marker at bit 5, lengths 8 and 6, even parity over the previous symbol from bit 3
    "g3": Cfg(ctrl=TX_ON | RX_ON | PAR_ON, pf=3, pc=0, mpos=5, m_on=1, lens=(8, 6, 0, 0)),
    # no parity, two-bit marker at bit 1, lengths 3, 15 (cut to 10), 2 (raised to the marker
    # end, 3) and 9
    "g4": Cfg(ctrl=TX_ON | RX_ON, mpos=1, m_on=1, m_two=1, lens=(3, 15, 2, 9)),
}


# ------------------------------------------------------------------ bench
class Bench:
    def __init__(self, dut):
        self.d = dut
        self.tx = []        # (bit, fill) taken
        self.rx = []        # sy_d at sy_v
        self.errs = 0
        self.drops = 0
        self.gaps = 0       # clocks with st_req and no st_bit_v
        self.both = 0       # clocks with sy_v and sy_drop

    async def start(self):
        d = self.d
        cocotb.start_soon(Clock(d.clk, CLK_NS, unit="ns").start())
        d.rst_n.value = 0
        for s in (d.clear, d.x_we, d.x_addr, d.x_wd, d.sb_v, d.sb, d.s_sync, d.st_req):
            s.value = 0
        for _ in range(3):
            await RisingEdge(d.clk)
        d.rst_n.value = 1
        await RisingEdge(d.clk)
        await Timer(1, unit="ns")

    async def peek(self, addr):
        self.d.x_addr.value = addr
        await Timer(1, unit="ns")
        return int(self.d.x_rd.value)

    async def step(self, sbv=0, sb=0, sync=0, req=0, we=0, addr=0, wd=0, clear=0):
        """One clock: inputs set now, taken at the next rising edge; outputs of that edge kept."""
        d = self.d
        taken = None
        if req and int(d.st_bit_v.value):
            taken = (int(d.st_bit.value), int(d.st_fill.value))
        elif req:
            self.gaps += 1
        d.sb_v.value, d.sb.value, d.s_sync.value, d.st_req.value = sbv, sb, sync, req
        d.x_we.value, d.x_addr.value, d.x_wd.value, d.clear.value = we, addr, wd, clear
        await RisingEdge(d.clk)
        await ReadOnly()
        if taken is not None:
            self.tx.append(taken)
        if int(d.sy_v.value):
            self.rx.append(int(d.sy_d.value))
        elif int(d.sy_d.value):
            raise AssertionError("sy_d not 0 without sy_v")
        self.errs += int(d.sy_err.value)
        self.drops += int(d.sy_drop.value)
        self.both += int(d.sy_v.value) & int(d.sy_drop.value)
        await Timer(1, unit="ns")
        d.sb_v.value = d.s_sync.value = d.st_req.value = d.x_we.value = d.clear.value = 0
        return taken

    async def wr(self, addr, val):
        await self.step(we=1, addr=addr, wd=val)

    async def setup(self, c):
        await self.wr(A_CTRL, 0)
        for a, v in c.regs()[1:]:
            await self.wr(a, v)
        await self.wr(A_CTRL, c.ctrl)
        await self.step()   # the first symbol is loaded at the edge after the CTRL write

    async def feed(self, bits, gap=0, rnd=None):
        for b in bits:
            await self.step(sbv=1, sb=b)
            for _ in range(rnd.randint(0, gap) if rnd else gap):
                await self.step()

    async def send(self, values, max_clocks, req_p=1.0, rnd=None, loop=False, stop_after=None):
        """Queue the values (TQL then TQH, only when STAT shows room) while taking bits; with loop
        each taken bit is also the received bit of the same clock."""
        rnd = rnd or random.Random(1)
        pend, ph = list(values), 0
        for n in range(max_clocks):
            req = 1 if rnd.random() < req_p else 0
            kw = {}
            if ph == 1:
                kw = dict(we=1, addr=A_TQH, wd=pend[0] >> 8)
                pend.pop(0)
                ph = 0
            elif pend and ((await self.peek(A_STAT)) & 3) < 2:
                kw = dict(we=1, addr=A_TQL, wd=pend[0] & 0xFF)
                ph = 1
            if loop and req and int(self.d.st_bit_v.value):
                kw.update(sbv=1, sb=int(self.d.st_bit.value))
            await self.step(req=req, **kw)
            if not pend and ph == 0 and stop_after is not None:
                stop_after -= 1
                if stop_after <= 0:
                    return n
        return max_clocks


def bits_of(tx):
    return [b for b, _ in tx]


def first_diff(a, b):
    return next((i for i in range(max(len(a), len(b))) if i >= len(a) or i >= len(b) or a[i] != b[i]), None)


def rand_values(rnd, n):
    return [rnd.randrange(1024) for _ in range(n)]


# ------------------------------------------------------------------ tests
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_registers_and_all_off(dut):
    """Reset values 0, read-back widths, unlisted addresses 0, W1C sticky bits, queue write not
    taken (off, full); all functions off: every output 0 under random inputs; clear."""
    t = Bench(dut)
    await t.start()
    for a in range(64):
        assert await t.peek(a) == 0, f"address {a:#x} not 0 after reset"
    rnd = random.Random(7)
    for _ in range(400):
        await t.step(sbv=rnd.randint(0, 1), sb=rnd.randint(0, 1), sync=rnd.random() < 0.05,
                     req=rnd.randint(0, 1))
        assert not int(dut.st_bit_v.value) and not int(dut.st_bit.value) and not int(dut.st_fill.value)
    assert t.rx == [] and t.errs == 0 and t.drops == 0 and t.tx == []
    # TXPRI v2: TUL 8 bits, TUH reads 0, TUS 0 (the TUH write of 0xFF names class 3: not taken),
    # CLS 6 bits
    width = {A_MARK: 0x1F, A_TQH: 0, A_STAT: 0, A_FAH: 3, A_FBH: 3, A_DAH: 3, A_DBH: 3, A_DMH: 3,
             A_TUL: 0xFF, A_TUH: 0, A_TUS: 0, A_CLS: 0x3F}
    for a in range(64):
        await t.wr(a, 0xFF)
        exp = width.get(a, 0xFF if a <= A_DMH else 0)
        if a == A_STAT:
            continue
        assert await t.peek(a) == exp, f"address {a:#x} reads {await t.peek(a):#x}, expected {exp:#x}"
    # queue write while the transmitter is off: not taken, sticky bit 5
    await t.wr(A_CTRL, 0)
    await t.wr(A_TQH, 1)
    assert await t.peek(A_STAT) == 0x20
    await t.wr(A_STAT, 0x10)                      # clears another bit only
    assert await t.peek(A_STAT) == 0x20
    await t.wr(A_STAT, 0x20)
    assert await t.peek(A_STAT) == 0
    # queue full: two writes taken (no bit is taken off the line), the third not
    await t.wr(A_LENA, 0x55)
    await t.wr(A_CTRL, TX_ON)
    for k in range(3):
        await t.wr(A_TQL, k)
        await t.wr(A_TQH, 0)
    st = await t.peek(A_STAT)
    # the first write went straight to the line, so two are queued and none was refused
    assert st == 0x02, f"STAT {st:#x}"
    await t.wr(A_TQH, 0)
    assert await t.peek(A_STAT) == 0x22
    # clear: everything back to 0, the line stops
    await t.step(clear=1)
    for a in range(64):
        assert await t.peek(a) == 0, f"address {a:#x} not 0 after clear"
    assert not int(dut.st_bit_v.value)
    dut._log.info("SYM registers: reset/clear 0, widths, W1C, refused queue writes PASS")


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_spw_roundtrip(dut):
    """SpaceWire settings: the line bits are exactly the standard's encoding of fill pairs (Null)
    and the queued characters; looped back, the receiver gives the characters back unchanged,
    Nulls dropped, no error."""
    t = Bench(dut)
    await t.start()
    await t.setup(SPW_CFG)
    rnd = random.Random(12)
    chars = []
    for _ in range(80):
        r = rnd.random()
        chars.append(C01 if r < 0.1 else C10 if r < 0.2 else ("D", rnd.randrange(256)))
        if rnd.random() < 0.05:   # ESC and a data character (two symbols, not dropped)
            chars += [ESC, ("D", rnd.randrange(256))]
    vals = [spw_value(ch) for ch in chars]
    # in runs of 1 to 8 characters with pauses of 0 to 50 clocks, so Nulls come in between
    k = 0
    while k < len(vals):
        n = rnd.randint(1, 8)
        while k + n < len(vals) and vals[k + n - 1] == spw_value(ESC):
            n += 1   # an ESC and its data character in one run
        await t.send(vals[k:k + n], 6000, req_p=0.6, rnd=rnd, loop=True, stop_after=rnd.randint(1, 50))
        k += n
    await t.send([], 100, req_p=0.6, rnd=rnd, loop=True)
    bits = bits_of(t.tx)
    assert bits[:8] == [0, 1, 1, 1, 0, 1, 0, 0], f"first Null {bits[:8]}"
    dec, used = spw_decode(bits)
    assert spw_encode(dec) == bits[:used], "line bits differ from the standard encoding"
    # Nulls (ESC FCT) where the queue was empty, the characters in order between them; a
    # last ESC without its FCT is the first half of a Null cut by the end of the run.
    # st_fill marks exactly the bits of the Nulls.
    rest, exp_fill, nulls, k = [], [], 0, 0
    while k < len(dec):
        if dec[k] == ESC and k + 1 < len(dec) and dec[k + 1] == FCT:
            exp_fill += [1] * 8
            nulls += 1
            k += 2
        elif dec[k] == ESC and k + 1 == len(dec):
            exp_fill += [1] * 4
            k += 1
        else:
            rest.append(dec[k])
            exp_fill += [0] * (4 if dec[k][0] == "C" else 10)
            k += 1
    assert rest == chars, "queued characters not on the line in order"
    assert [f for _, f in t.tx][:len(exp_fill)] == exp_fill, "st_fill differs from the Null bits"
    assert t.errs == 0, "parity error on a clean loop"
    assert t.rx == vals, f"received {len(t.rx)} symbols, sent {len(vals)}"
    assert t.drops == nulls, f"drops {t.drops}, Nulls {nulls}"
    assert (await t.peek(A_STAT)) & 0xC0 == 0xC0, "fill sent / drop seen sticky bits"
    dut._log.info(f"SYM spw round trip: {len(chars)} characters, {nulls} Nulls, {len(bits)} bits, "
                  f"exact, rx {len(t.rx)} symbols equal, drops {t.drops} PASS")


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_spw_parity_error(dut):
    """SpaceWire settings: a wrong parity bit on the third of three data characters: only the first
    is given out (the second is covered by the bad bit), sy_err once, the receiver stops; s_sync
    restarts it with a fresh parity history."""
    t = Bench(dut)
    await t.start()
    await t.setup(SPW_CFG)
    null = [ESC, FCT]
    chars = null + null + [("D", 0x5C), ("D", 0xA3), ("D", 0x0F)] + null + [("D", 0x11)] + null
    bits = spw_encode(chars)
    p3 = len(spw_encode(null + null + [("D", 0x5C), ("D", 0xA3)]))   # parity bit of the third
    bad = list(bits)
    bad[p3] ^= 1
    await t.feed(bad, gap=2)
    assert t.rx == [spw_value(("D", 0x5C))], f"received {t.rx}"
    assert t.errs == 1
    st = await t.peek(A_STAT)
    assert st & 0x14 == 0x14, f"STAT {st:#x}: stopped and parity error expected"
    await t.step(sync=1)
    assert (await t.peek(A_STAT)) & 0x04 == 0, "s_sync did not restart the receiver"
    t.rx = []
    await t.feed(spw_encode(null + [("D", 0x77), C01] + null), gap=1)
    assert t.rx == [spw_value(("D", 0x77)), spw_value(C01)] and t.errs == 1
    dut._log.info("SYM spw parity error: first character only, sy_err 1, stop, s_sync restart PASS")


async def generic_case(dut, name, seed):
    c = GEN[name]
    rnd = random.Random(seed)
    # transmit: queued raw values (bits above the length set at random) against the model
    t = Bench(dut)
    await t.start()
    await t.setup(c)
    vals = rand_values(rnd, 120)
    await t.send(vals, 8000, req_p=0.7, rnd=rnd, stop_after=40)
    exp = encode(vals, c)
    got = bits_of(t.tx)
    assert got == exp, f"{name}: transmit bits differ at {first_diff(got, exp)} ({len(got)} vs {len(exp)} bits)"
    # receive: the model's stream, with random gaps
    t.rx, t.errs = [], 0
    await t.step(sync=1)
    await t.feed(exp, gap=2, rnd=rnd)
    m_out, m_err, _, m_held = decode(exp, c)
    want = [masked(v, c) for v in vals]
    assert m_err == 0 and m_out + ([m_held] if m_held is not None else []) == want, "model self-check"
    assert t.rx == m_out and t.errs == 0, f"{name}: received symbols differ from the model"
    # parity or data bit flips: the model decides what comes out before the stop
    flips = 0
    for k in range(6):
        bad = list(exp)
        pos = rnd.randrange(len(bad))
        bad[pos] ^= 1
        await t.step(sync=1)
        t.rx, t.errs = [], 0
        await t.feed(bad, gap=1)
        m_out, m_err, _, _ = decode(bad, c)
        assert t.rx == m_out and t.errs == m_err, f"{name}: flip at {pos}: rx {len(t.rx)} vs {len(m_out)}, err {t.errs} vs {m_err}"
        flips += m_err
    dut._log.info(f"SYM generic {name}: {len(vals)} symbols, {len(exp)} bits equal, rx equal, "
                  f"6 flips ({flips} parity errors) equal PASS")


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_generic_g1(dut):
    """Not SpaceWire: two-bit marker at bit 2, lengths 4/6/8/10, even parity, pf 0, pc 3."""
    await generic_case(dut, "g1", 101)


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_generic_g2(dut):
    """Not SpaceWire: fixed length 7, odd parity over this symbol only."""
    await generic_case(dut, "g2", 102)


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_generic_g3(dut):
    """Not SpaceWire: one-bit marker at bit 5, lengths 8/6, even parity over the previous from bit 3."""
    await generic_case(dut, "g3", 103)


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_generic_g4(dut):
    """Not SpaceWire: no parity, two-bit marker at bit 1, lengths cut to 10 and raised to 3."""
    await generic_case(dut, "g4", 104)


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_drop_pair_and_single(dut):
    """Boundary pair drop (x A B, A A B, A y), single drop, the length condition of the compare,
    and random streams against the model."""
    t = Bench(dut)
    await t.start()
    base = GEN["g1"]
    # A: marker 0 (length 4), B: marker 2 (length 8), y and x: other values
    A, B, x, y = 0b0011, 0b10001001, 0b0001, 0b111110
    c = Cfg(ctrl=TX_ON | RX_ON | PAR_ON | DROP_ON | DROP_TWO, pf=10, pc=3, mpos=2, m_on=1, m_two=1,
            lens=base.lens, da=A, db=B, dm=0x3FF)
    await t.setup(c)
    seq = [x, A, B, y, A, A, B, B, A, y, A]
    await t.feed(encode(seq, c), gap=1)
    assert t.rx == [x, y, A, B, A, y], f"pair: {t.rx}"
    assert t.drops == 2 and t.errs == 0
    assert (await t.peek(A_STAT)) & 0x88 == 0x88, "drop seen / symbol held"
    # single drop of A, with the held symbol (parity over the previous) given out in that clock
    c1 = Cfg(ctrl=TX_ON | RX_ON | PAR_ON | DROP_ON, pf=0, pc=3, mpos=2, m_on=1, m_two=1,
             lens=base.lens, da=A, dm=0x3FF)
    await t.setup(c1)
    await t.step(sync=1)
    t.rx, t.drops = [], 0
    seq = [x, A, y, A, A, B, y]
    await t.feed(encode(seq, c1), gap=0)
    assert t.rx == [x, y, B], f"single: {t.rx}"
    assert t.drops == 3
    # length condition: C equals A on the masked bits (marker bits out of the mask) but has
    # another length, so it is not dropped
    C = 0b0111     # marker 1 -> length 6; bits 0, 1 equal A's, bits 4, 5 are 0 like A's
    c2 = Cfg(ctrl=TX_ON | RX_ON | DROP_ON, mpos=2, m_on=1, m_two=1, lens=base.lens, da=A,
             dm=0x3FF & ~0b1100)
    assert sym_len(C, c2) != sym_len(A, c2) and ((C ^ A) & c2.dm & 0xF) == 0
    await t.setup(c2)
    await t.step(sync=1)
    t.rx, t.drops = [], 0
    await t.feed(encode([C, A, C], c2), gap=1)
    assert t.rx == [C, C] and t.drops == 1, f"length condition: {t.rx}, drops {t.drops}"
    # random streams with a small alphabet against the model, both modes
    rnd = random.Random(5)
    for mode in (DROP_ON, DROP_ON | DROP_TWO):
        cr = Cfg(ctrl=TX_ON | RX_ON | PAR_ON | PAR_ODD | mode, pf=1, pc=2, mpos=2, m_on=1, m_two=1,
                 lens=base.lens, da=A, db=B, dm=0x3F)
        await t.setup(cr)
        await t.step(sync=1)
        t.rx, t.drops = [], 0
        seq = [rnd.choice([A, B, x, y, A, B]) for _ in range(150)]
        st = encode(seq, cr)
        await t.feed(st, gap=1, rnd=rnd)
        m_out, m_err, m_drops, _ = decode(st, cr)
        assert t.rx == m_out and t.drops == m_drops and m_err == 0, f"random mode {mode:#x}"
    dut._log.info(f"SYM drop: pair, single, length condition, random streams ({m_drops} drops) PASS")


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_fill_repeat(dut):
    """Fill: one symbol repeated, a pair repeated without a gap, a queued symbol after the pair
    (never inside it), st_fill on fill bits only, fill sent set after the first whole unit, no
    bit when fill is off and the queue empty."""
    t = Bench(dut)
    await t.start()
    FA, FB, Q = 0b1011, 0b10000110, 0b0001
    c = Cfg(ctrl=TX_ON | PAR_ON | FILL_ON, pf=2, pc=1, mpos=2, m_on=1, m_two=1, lens=(4, 6, 8, 10),
            fa=FA, fb=FB)
    await t.setup(c)
    per = len(encode([FA], c))
    for k in range(per - 1):
        await t.step(req=1)
    assert (await t.peek(A_STAT)) & 0x40 == 0, "fill sent before the unit's last bit"
    await t.step(req=1)
    assert (await t.peek(A_STAT)) & 0x40 == 0x40
    for _ in range(per * 5):
        await t.step(req=1)
    assert bits_of(t.tx) == encode([FA] * 6, c) and all(f for _, f in t.tx) and t.gaps == 0
    # pair fill: a queue write during FA comes after FB
    await t.wr(A_CTRL, 0)
    c.ctrl = TX_ON | PAR_ON | FILL_ON | FILL_TWO
    await t.setup(c)
    t.tx, t.gaps = [], 0
    await t.step(req=1)
    await t.step(req=1, we=1, addr=A_TQL, wd=Q)
    await t.step(req=1, we=1, addr=A_TQH, wd=0)
    n = len(encode([FA, FB, Q, FA, FB, FA, FB], c))
    while len(t.tx) < n:
        await t.step(req=1)
    assert bits_of(t.tx) == encode([FA, FB, Q, FA, FB, FA, FB], c), "pair fill order"
    lf, lq = len(encode([FA, FB], c)), len(encode([FA, FB, Q], c))
    assert [f for _, f in t.tx] == [1] * lf + [0] * (lq - lf) + [1] * (n - lq) and t.gaps == 0
    # fill off, queue empty: no bit offered (the unit on the line ends at tx_on low)
    await t.wr(A_CTRL, 0)
    await t.wr(A_CTRL, TX_ON | PAR_ON)
    t.tx, t.gaps = [], 0
    for _ in range(30):
        await t.step(req=1)
    assert t.tx == [] and t.gaps == 30
    dut._log.info("SYM fill: single x6, pair with a queued symbol after FB, no gap, fill sent timing PASS")


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_sync_clear(dut):
    """s_sync in the middle of a symbol and with a symbol held: both discarded, the next symbol is
    checked with an empty history; clear in the middle of transmit and receive."""
    t = Bench(dut)
    await t.start()
    c = GEN["g1"]
    await t.setup(c)
    rnd = random.Random(9)
    vals = [masked(v, c) for v in rand_values(rnd, 6)]
    st = encode(vals, c)
    await t.feed(st[:len(encode(vals[:3], c)) + 3], gap=1)   # three symbols and part of the fourth
    assert t.rx == vals[:2] and (await t.peek(A_STAT)) & 0x08, "one symbol held"
    await t.step(sync=1)
    assert (await t.peek(A_STAT)) & 0x08 == 0, "held symbol not discarded"
    t.rx = []
    # fresh history: the stream from the model with no previous symbol checks good
    new = [masked(v, c) for v in rand_values(rnd, 5)]
    await t.feed(encode(new, c), gap=0)
    assert t.rx == new[:4] and t.errs == 0, f"after s_sync: {t.rx}"
    # and with the previous history kept it would not always check: show it does not leak
    await t.step(sync=1)
    t.rx = []
    tail = encode(new, c)[len(encode(new[:1], c)):]   # symbols 2.. encoded with symbol 1 as history
    m_out, m_err, _, _ = decode(tail, c)
    await t.feed(tail, gap=0)
    assert t.rx == m_out and t.errs == m_err, "history after s_sync is not empty"
    # clear while sending and receiving
    await t.setup(GEN["g2"])
    await t.wr(A_CTRL, GEN["g2"].ctrl | FILL_ON)
    await t.wr(A_FAL, 0x5A)
    for _ in range(5):
        await t.step(req=1, sbv=1, sb=1)
    await t.step(clear=1)
    for a in range(64):
        assert await t.peek(a) == 0
    for _ in range(20):
        await t.step(req=1, sbv=1, sb=rnd.randint(0, 1))
        assert not int(dut.st_bit_v.value) and not int(dut.sy_v.value)
    dut._log.info(f"SYM s_sync/clear: partial and held discarded, empty history ({m_err} errors on the leaked-history stream), clear PASS")


# ------------------------------------------------------------------ class units (TXPRI v2)
def spw_names(bits):
    chars, _ = spw_decode(bits)        # asserts every parity bit (the chain across units)
    return [("ESC" if c == ESC else "FCT" if c == FCT else "EOP" if c == C01 else "EEP" if c == C10 else "C")
            if c[0] == "C" else c[1] for c in chars]


def spw_cfg(fill):
    c = Cfg(**{k: getattr(SPW_CFG, k) for k in ("pf", "pc", "mpos", "m_on", "m_two", "lens", "fa", "fb",
                                                 "da", "db", "dm")})
    c.ctrl = TX_ON | PAR_ON | PAR_ODD | ((FILL_ON | FILL_TWO) if fill else 0)
    return c


async def wru(t, cl, v, more=0, **kw):
    await t.wr(A_TUL, v & 0xFF)
    await t.wr(A_TUH, cl << 6 | more << 5 | v >> 8)


async def run_bits(t, n):
    for _ in range(n):
        await t.step(req=1)
    return spw_names(bits_of(t.tx))


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_class_units(dut):
    """TXPRI v2 against 5.5.6 a to e with the SpaceWire settings: time-code (class H, ESC + data
    as one unit) > FCT (class M) > N-Char (queue) > Null (fill unit). R8 a: an FCT waiting in M
    and a time-code arriving later: the time-code goes first. R8 b: ESC written alone (more = 1)
    is not sent while its data is missing; queued N-Chars and Nulls go meanwhile, then ESC and
    data back to back. Not taken (STAT bit 5, write 1 clears): class 0 and 3, M with more = 1, a
    second ready unit in a class. CLS ranks. tx_on low in the middle of a unit drops its second
    symbol. Every parity on the line checked by the 5.4.3 decoder (the chain across units)."""
    t = Bench(dut)
    await t.start()
    D33, D44, TC = spw_value(("D", 0x33)), spw_value(("D", 0x44)), spw_value(("D", 0x15))
    E, F = spw_value(ESC), spw_value(FCT)
    # R8 a: fill off, an N-Char on the line, FCT into M, then the time-code into H
    await t.setup(spw_cfg(False))
    await t.wr(A_TQL, D33 & 0xFF)
    await t.wr(A_TQH, D33 >> 8)
    await wru(t, CL_M, F)
    await wru(t, CL_H, E, more=1)
    await wru(t, CL_H, TC)
    n = await run_bits(t, 60)
    dut._log.info(f"SYM class a: {n}")
    assert n[:4] == [0x33, "ESC", 0x15, "FCT"], n
    # R8 b: Nulls on the line, ESC alone in H, an N-Char queued, the data written late
    await t.wr(A_CTRL, 0)
    t.tx = []
    await t.setup(spw_cfg(True))
    await wru(t, CL_H, E, more=1)
    assert await t.peek(A_TUS) == 0x10, "H assembling"
    await t.wr(A_TQL, D44 & 0xFF)
    await t.wr(A_TQH, D44 >> 8)
    for _ in range(50):
        await t.step(req=1)
    await wru(t, CL_H, TC)
    n = await run_bits(t, 80)
    dut._log.info(f"SYM class b: {n}")
    i = n.index(0x15)
    assert n[i - 1] == "ESC" and n.index(0x44) < i - 1, n
    assert all(not (a == "ESC" and b not in ("FCT", 0x15)) for a, b in zip(n, n[1:])), n
    # not taken: class 0, class 3, M with more = 1, a second ready unit in H
    await t.wr(A_STAT, 0x20)
    for cl, more in ((0, 0), (3, 0), (CL_M, 1)):
        await wru(t, cl, F, more=more)
        assert await t.peek(A_STAT) & 0x20, (cl, more)
        await t.wr(A_STAT, 0x20)
    await t.wr(A_CTRL, 0)
    await t.setup(spw_cfg(False))
    await t.wr(A_TQL, D33 & 0xFF)
    await t.wr(A_TQH, D33 >> 8)              # on the line: the next units wait
    await wru(t, CL_H, TC)
    assert not await t.peek(A_STAT) & 0x20 and await t.peek(A_TUS) == 0x20
    await wru(t, CL_H, D44)
    assert await t.peek(A_STAT) & 0x20, "a second ready H unit is not taken"
    await t.wr(A_STAT, 0x20)
    # ranks: N first, then M, then H
    t.tx = []
    await t.wr(A_CLS, 0 << 4 | 1 << 2 | 2)
    await wru(t, CL_M, F)
    await t.wr(A_TQL, D44 & 0xFF)
    await t.wr(A_TQH, D44 >> 8)
    n = await run_bits(t, 60)
    dut._log.info(f"SYM class ranks: {n}")
    assert n[:4] == [0x33, 0x44, "FCT", 0x15], n
    await t.wr(A_CLS, 0)
    # tx_on low in the middle of an H unit: its second symbol is gone after re-enable
    await t.wr(A_CTRL, 0)
    t.tx = []
    await t.setup(spw_cfg(False))
    await wru(t, CL_H, E, more=1)
    await wru(t, CL_H, TC)
    for _ in range(3):
        await t.step(req=1)
    await t.wr(A_CTRL, 0)
    await t.step()
    assert await t.peek(A_TUS) == 0
    c = spw_cfg(False)
    await t.wr(A_CTRL, c.ctrl)
    t.tx = []
    for _ in range(30):
        await t.step(req=1)
    assert t.tx == [], "nothing after re-enable (no stray second symbol)"
    await t.step(clear=1)
    assert await t.peek(A_TUL) == 0 and await t.peek(A_CLS) == 0
    dut._log.info("SYM class units: time-code before a waiting FCT, ESC+data atomic, not taken + W1C, ranks, off PASS")
