# 공유 SRAM 중재기(pe_shm) 단독에 하트, host, 수신 장치 접근을 섞어 넣고 기준 메모리 모델과 모든 읽기를 대조하는 시험
# Run with test/Makefile.shmunit.
"""The shared SRAM port of one core (pe_shm) alone, driven at its ports.

The header of src/pe_shm.v states the rule: "a read always returns the last write accepted
for its word", whether the word is in the SRAM or still in the line units' write queue
(four words). The chip's tests never stack two words in that queue, never write into a
queued word and never read one back through the host (mutation campaign MUT6,
docs/mutation.md, Third campaign: 31 unreached mutants of pe_shm). Here the bench holds
the port with hart requests while a receiver pushes words, so the queue fills, and the
harts and the host read and write the queued words.

The bench keeps a model of the 512 words. At every clock edge it takes what the port
accepted, as the port's own outputs say: a hart access when h_gnt was 1, every host access
(the host has priority after the power-up fill), a receiver word when w_full was 0. Reads
are checked against the model before the writes of their edge; the writes of an edge go
into the model in the order host or hart, then the receiver word. The harts' load byte is
checked in the cycle after its edge (h_rdata), the host's word likewise (x_rdata).
At the end every word the bench used is read back through the host after the queue is
empty. The host makes at most one access every 8 clocks (the SPI link is clk/8 at most).

Coverage counters read the queue's internals (qn_q, the merge and forwarding hits) and
each test requires the cases it is about to have happened, so a test cannot pass without
reaching them. Results are printed as 'SHM_UNIT ...' lines.
"""
import random

import cocotb
from cocotb.triggers import Timer

FB = 0x100            # first word of the frame buffer: the receiver writes FB + a6
DATA_WORDS = range(0, 64)
FB_WORDS = range(FB, FB + 64)


class Bench:
    def __init__(self, dut, seed=1):
        self.dut = dut
        self.rng = random.Random(seed)
        self.mem = {w: 0 for w in list(DATA_WORDS) + list(FB_WORDS)}   # after the zero fill
        self.used = set()
        self.due_h = None       # (expected byte, edge) of a hart load
        self.due_x = None       # (expected word, edge) of a host read
        self.held_x = 0         # x_rdata holds the last host read until the next one
        self.edges = 0
        self.last_x = -100
        self.errors = []
        self.cov = dict(qn_max=0, qn2=0, merge=0, merge2=0, merge_x=0, pre_push=0, hfwd=0, xfwd=0, full=0, dropped=0,
                        pushes=0, hloads=0, hstores=0, xreads=0, xwrites=0, phit=0)

    # ---- ports -------------------------------------------------------------------------
    def idle(self):
        d = self.dut
        for n in ("h_req", "h_we", "h_addr", "h_wdata", "x_req", "x_we", "x_word", "x_wdata",
                  "p_req", "p_word", "l_start", "l_sw", "l_busy", "l_raddr", "w_we", "w_a6",
                  "w_data", "clear", "bist_en", "bist_hold", "bist_men", "bist_wen",
                  "bist_ren", "bist_addr", "bist_din"):
            getattr(d, n).value = 0
        d.x_bm.value = 0xFFFF

    async def reset(self):
        d = self.dut
        d.clk.value = 0
        self.idle()
        d.rst_n.value = 0
        await Timer(10, unit="ns")
        d.rst_n.value = 1
        for _ in range(140):    # the power-up zero fill takes 128 clocks
            await self.clock()

    async def clock(self):
        d = self.dut
        d.clk.value = 1
        await Timer(5, unit="ns")
        d.clk.value = 0
        await Timer(4, unit="ns")
        self.edges += 1

    # ---- one cycle ---------------------------------------------------------------------
    async def cycle(self, hart=None, host=None, push=None, pre=None):
        """hart: (we, byte address, data) or None; host: (we, word, data, mask) or None;
        push: (a6, data) or None; pre: read-ahead word or None. Applies them for the next
        edge, records what the port accepts and checks the reads of the last edge."""
        d = self.dut
        self.check_due()
        d.h_req.value = 1 if hart else 0
        if hart:
            we, addr, data = hart
            d.h_we.value, d.h_addr.value, d.h_wdata.value = we, addr, data
        if host and self.edges - self.last_x < 8:
            host = None
        d.x_req.value = 1 if host else 0
        if host:
            we, word, data, mask = host
            d.x_we.value, d.x_word.value, d.x_wdata.value, d.x_bm.value = we, word, data, mask
        d.p_req.value = 1 if pre is not None else 0
        d.p_word.value = pre if pre is not None else 0
        d.w_we.value = 1 if push else 0
        if push:
            d.w_a6.value, d.w_data.value = push
        await Timer(1, unit="ns")
        gnt = int(d.h_gnt.value)
        full = int(d.w_full.value)
        qn = int(d.qn_q.value)
        mhit = int(d.mhit.value)
        self.cov["qn_max"] = max(self.cov["qn_max"], qn)
        self.cov["qn2"] += qn >= 2
        self.cov["full"] += full
        # accepted at this edge
        writes = []
        if host:
            self.last_x = self.edges
            we, word, data, mask = host
            self.used.add(word)
            if we:
                writes.append(("x", word, data, mask))
                self.cov["xwrites"] += 1
                self.cov["merge_x"] += mhit != 0
            else:
                self.due_x = (self.mem[word], self.edges + 1, word)
                self.cov["xreads"] += 1
                self.cov["xfwd"] += int(d.x_hit.value) != 0
                self.cov["phit"] += int(d.p_hit.value)
        if hart and gnt:
            we, addr, data = hart
            word = addr >> 1
            self.used.add(word)
            mask = 0x00FF if addr & 1 else 0xFF00
            if we:
                writes.append(("h", word, data | (data << 8), mask))
                self.cov["hstores"] += 1
                self.cov["merge"] += mhit != 0
                self.cov["merge2"] += bin(mhit).count("1") >= 2
            else:
                w = self.mem[word]
                self.due_h = ((w & 0xFF) if addr & 1 else (w >> 8), self.edges + 1, addr)
                self.cov["hloads"] += 1
                self.cov["hfwd"] += int(d.h_hit.value) != 0
        if push and pre is not None and FB + push[0] == pre and int(d.sel_p.value):
            self.cov["pre_push"] += 1
        if push:
            if full:
                self.cov["dropped"] += 1
            else:
                a6, data = push
                writes.append(("w", FB + a6, data, 0xFFFF))
                self.used.add(FB + a6)
                self.cov["pushes"] += 1
        await self.clock()
        for _, word, data, mask in writes:
            self.mem[word] = (self.mem[word] & ~mask & 0xFFFF) | (data & mask)
        return gnt

    def check_due(self):
        d = self.dut
        if self.due_h and self.due_h[1] == self.edges:
            got = int(d.h_rdata.value)
            if got != self.due_h[0]:
                self.errors.append(f"edge {self.edges}: hart load of byte 0x{self.due_h[2]:03X} "
                                   f"gave 0x{got:02X}, the last write was 0x{self.due_h[0]:02X}")
            self.due_h = None
        if self.due_x and self.due_x[1] == self.edges:
            got = int(d.x_rdata.value)
            if got != self.due_x[0]:
                self.errors.append(f"edge {self.edges}: host read of word 0x{self.due_x[2]:03X} "
                                   f"gave 0x{got:04X}, the last write was 0x{self.due_x[0]:04X}")
            self.held_x = self.due_x[0]
            self.due_x = None
        elif self.due_x is None and int(d.x_rdata.value) != self.held_x:
            self.errors.append(f"edge {self.edges}: x_rdata changed to 0x{int(d.x_rdata.value):04X} "
                               f"without a host read (held 0x{self.held_x:04X})")

    async def drain_and_read_back(self):
        """Idle until the queue is empty, then read every used word through the host."""
        for _ in range(16):
            await self.cycle()
        assert int(self.dut.w_pend.value) == 0, "the write queue did not empty"
        for word in sorted(self.used):
            while True:
                if self.edges - self.last_x >= 8:
                    await self.cycle(host=(0, word, 0, 0xFFFF))
                    break
                await self.cycle()
            await self.cycle()
        await self.cycle()

    def report(self, name):
        self.dut._log.info(f"SHM_UNIT {name}: edges {self.edges}, errors {len(self.errors)}, " +
                           ", ".join(f"{k} {v}" for k, v in self.cov.items()))
        for e in self.errors[:20]:
            self.dut._log.error(f"SHM_UNIT {name}: {e}")


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_shm_unit_queue_directed(dut):
    """The harts hold the port with loads while the receiver pushes words 0x101, 0x101
    again, 0x102 and 0x103, one per clock: the queue holds four words, two of them copies
    of one word. Meanwhile a hart stores a byte into the doubly queued word (both copies
    change, edge 3), a hart loads it back (the newest copy, edge 4), the host writes half of
    0x103 with a bit mask while the queue is full (edge 5) and, eight clocks later, reads
    0x102 while it still waits in the queue (forwarded through x_fwd). Then the port is
    released, the queue writes its words in order and every word is read back."""
    b = Bench(dut)
    await b.reset()
    load = (0, 2 * 5, 0)            # a hart load of data memory word 5 holds the port
    await b.cycle(hart=load, push=(1, 0x1111))
    await b.cycle(hart=load, push=(1, 0x3333))
    g3 = await b.cycle(hart=(1, 2 * (FB + 1), 0xA5), push=(2, 0x2222))
    g4 = await b.cycle(hart=(0, 2 * (FB + 1) + 1, 0), push=(3, 0x4444))
    assert g3 and g4, "the hart store and load into the queued word were not granted"
    assert int(dut.qn_q.value) == 4, f"queue holds {int(dut.qn_q.value)} words, not 4"
    await b.cycle(hart=load, host=(1, FB + 3, 0xBEEF, 0x00FF))
    for _ in range(7):              # the host's 8-clock spacing; the harts keep the port
        await b.cycle(hart=load)
    await b.cycle(hart=load, host=(0, FB + 2, 0, 0xFFFF))
    await b.drain_and_read_back()
    b.report("directed")
    assert not b.errors, b.errors[:5]
    c = b.cov
    assert c["qn_max"] == 4 and c["merge2"] >= 1 and c["merge_x"] >= 1 and c["hfwd"] >= 1 \
        and c["xfwd"] >= 1, f"the directed cases were not all reached: {c}"


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_shm_unit_random_traffic(dut):
    """20,000 clocks of random traffic in bursts: phases in which the harts hold the port
    while the receiver pushes into eight frame buffer words, so that the queue fills and
    harts and host read and write queued words, and quiet phases in which it drains; the
    host uses the read-ahead before some reads. Every read is checked against the model,
    and at the end every used word is read back."""
    b = Bench(dut, seed=20261121)
    await b.reset()
    r = b.rng
    # few words, so that copies and hits are common; four of them with bit 5 of the
    # receiver's word address set
    hot = [FB + i for i in (0, 1, 2, 3, 32, 33, 62, 63)]
    pre = None
    for n in range(20000):
        busy = (n // 40) % 2 == 0                       # 40 clocks of pressure, 40 quieter
        hart = None
        if r.random() < (0.9 if busy else 0.3):
            word = r.choice(hot) if r.random() < 0.7 else r.choice(DATA_WORDS)
            hart = (int(r.random() < 0.4), 2 * word + r.randrange(2), r.randrange(256))
        push = None
        if r.random() < (0.35 if busy else 0.05):
            push = (r.choice(hot) - FB, r.randrange(65536))
        elif pre is not None and not busy and r.random() < 0.1:
            push = (pre - FB, r.randrange(65536))       # a receiver word for the read-ahead word
        host = None
        if r.random() < 0.5:
            word = r.choice(hot) if r.random() < 0.8 else r.choice(DATA_WORDS)
            if pre is not None and r.random() < 0.5:
                word = pre
            we = int(r.random() < 0.4)
            host = (we, word, r.randrange(65536), r.choice((0xFFFF, 0xFF00, 0x00FF, 0x0F0F)))
        if r.random() < 0.05:
            pre = r.choice(hot)
        elif r.random() < 0.05:
            pre = None
        await b.cycle(hart=hart, host=host, push=push, pre=pre)
    await b.drain_and_read_back()
    b.report("random")
    assert not b.errors, b.errors[:5]
    c = b.cov
    assert c["qn_max"] == 4 and c["qn2"] > 100 and c["xfwd"] > 20 and c["hfwd"] > 100 \
        and c["merge"] > 20 and c["merge_x"] > 5 and c["phit"] > 5 and c["pre_push"] > 5, \
        f"the random traffic did not reach the queue cases often enough: {c}"


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_shm_unit_queue_age(dut):
    """The head of the write queue waits at most QAGE = 7 clocks behind hart requests
    (src/pe_shm.v: "its head has waited QAGE clocks" makes the queue urgent): with a hart
    request in every clock and one receiver word pushed at the first edge, the harts keep
    the port for the next 7 edges and lose it at the 8th, where the word is written; at the
    9th they have it again. With four words the queue is full and takes the next edge."""
    b = Bench(dut)
    await b.reset()
    load = (0, 2 * 5, 0)
    grants = [await b.cycle(hart=load, push=(4, 0x1234))]
    for _ in range(9):
        grants.append(await b.cycle(hart=load))
    dut._log.info(f"SHM_UNIT queue age: hart grants from the push edge {grants}")
    assert grants == [1] * 8 + [0, 1], f"grants from the push edge: {grants}"
    full = []
    for k in range(4):
        full.append(await b.cycle(hart=load, push=(40 + k, k)))
    full.append(await b.cycle(hart=load))
    dut._log.info(f"SHM_UNIT queue full: hart grants {full}")
    assert full == [1, 1, 1, 1, 0], f"grants while the queue fills: {full}"
    await b.drain_and_read_back()
    b.report("queue age")
    assert not b.errors, b.errors[:5]


@cocotb.test(timeout_time=50, timeout_unit="ms")
async def test_shm_unit_cache_age(dut):
    """A transmitter's read cache that lacks its word or the next one for LAGE = 3 clocks
    takes the port (src/pe_shm.v, priority 3) and keeps it while it still lacks them: with a
    hart request in every clock, a frame started at the first edge leaves the harts the
    port for the next 3 edges. From the 4th the cache reads the first word it lacks
    (lr_idx); a word read at an edge is in the cache only after the next edge, and a read in
    flight is not counted, so word 0 is read at the 4th and 5th edges and word 1 at the 6th
    and 7th: the harts lose those four edges and have the port again at the 8th. The word
    the unit reads is that of the model."""
    b = Bench(dut)
    await b.reset()
    for k in range(4):                       # frame buffer words 0x110 to 0x113
        await b.cycle(host=(1, FB + 16 + k, 0xC0DE + k, 0xFFFF))
        for _ in range(7):
            await b.cycle()
    d = dut
    load = (0, 2 * 5, 0)
    d.l_sw.value, d.l_raddr.value = FB + 16, FB + 16
    d.l_start.value, d.l_busy.value = 1, 1
    grants = [await b.cycle(hart=load)]
    d.l_start.value = 0
    for _ in range(8):
        grants.append(await b.cycle(hart=load))
    dut._log.info(f"SHM_UNIT cache age: hart grants from the frame start {grants}")
    hit, word = int(d.l_hit.value), int(d.l_rdata.value)
    d.l_busy.value = 0
    await b.drain_and_read_back()
    b.report("cache age")
    assert grants == [1, 1, 1, 1, 0, 0, 0, 0, 1], f"grants from the frame start: {grants}"
    assert hit and word == b.mem[FB + 16], f"cache word: hit {hit}, 0x{word:04X}"
    assert not b.errors, b.errors[:5]
