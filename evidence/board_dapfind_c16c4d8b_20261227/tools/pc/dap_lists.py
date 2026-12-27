#!/usr/bin/env python3
# 시드 하나에서 DAP 명령 목록과 그 답이 어때야 하는지를 만드는 모음: SWD 의 DAP_Transfer, JTAG 의 DAP_JTAG_Sequence, OpenOCD 가 쓸 난수 단어, USER 값
"""The partner is ARM's code (g474/arm/) or OpenOCD; what is here says WHAT they are asked to do and what a target that follows
docs/swd.md and docs/jtag_tap.md must answer. dap_run.py sends the lists, judge_dap.py makes the same lists again from the seed.

  swd(seed, part, n)          at least n transfers      -> [(command, answer, mask)], the 16 words of the memory at the end
  jtag(seed, part, n, gpi)    at least n scans          -> [(command, answer, mask)], the last value of USER, scans, cycles of TCK
  start(khz, jtag)            the commands before a list: port, clock, no retry of any kind; over SWD also a line reset and the DPIDR
  words(seed, part, i)        64 random bytes for connection i of OpenOCD
  user(seed, part, n, before) n values for USER (6 bits; the first is not the value before) and n + 1 for ui[6:3], neighbours always different
A mask is None or says which bits of the answer count. CMSIS-DAP 2.1.2: DAP_Transfer 0x05, DAP_TransferBlock 0x06, DAP_JTAG_Sequence 0x14."""
import random

DPIDR, IDCODE = 0x0BB11477, 0x4BA00477
AP, RD, MATCH, MASK = 1, 2, 0x10, 0x20
OK = 1


def le(v, n=4):
    return v.to_bytes(n, "little")


def rng(seed, part, what):
    return random.Random("%s %s %s" % (seed, part, what))


def words(seed, part, i):
    return rng(seed, part, "words %d" % i).randbytes(64)


def user(seed, part, n, before):
    r, uo = rng(seed, part, "user"), [before]
    ui = [r.randrange(16)]
    for _ in range(n):
        uo.append(r.choice([v for v in range(64) if v != uo[-1]]))
        ui.append(r.choice([v for v in range(16) if v != ui[-1]]))
    return uo[1:], ui


def start(khz, jtag):
    """0 idle cycles, no retry after WAIT or a mismatch; runs of 256 and 128 bits high, twice, whose times give the clock"""
    ok = lambda q: (q, bytes([q[0], 0]), None)
    l = [(bytes([2, 1 + jtag]), bytes([2, 1 + jtag]), None), ok(b"\x11" + le(khz * 1000)), ok(bytes.fromhex("040000000000")), ok(b"\x13\x00")]
    l += [ok(b"\x12\x00" + b"\xff" * 32), ok(b"\x12\x80" + b"\xff" * 16)] * 2
    if not jtag:                                                           # line reset, the 16 bits that change from JTAG to SWD, line reset, 8 bits low
        l += [ok(bytes.fromhex("1288ffffffffffffff9ee7ffffffffffffff00")), (b"\x05\x00\x01\x02", b"\x05\x01\x01" + le(DPIDR), None)]
    return l


# ---- SWD: the MEM-AP model of docs/swd.md, seen by a debugger
class Target:
    def __init__(self):
        self.mem, self.tar, self.csw, self.bank, self.rdbuf = [0] * 16, 0, 0x42, 0, 0

    def step(self):
        if self.csw & 0x10:
            self.tar = self.tar & ~0xFF | (self.tar + 4) & 0xFF

    def ap_read(self, a):
        if self.bank:
            v = {4: 2, 8: 2, 12: 0x04770002}[a]                            # CFG, BASE, IDR
        elif a == 12:
            v = self.mem[self.tar >> 2 & 15]
            self.step()
        else:
            v = {0: self.csw, 4: self.tar, 8: 0}[a]
        self.rdbuf = v
        return v

    def ap_write(self, a, v):
        if self.bank:
            return
        if a == 12:
            self.mem[self.tar >> 2 & 15] = v
            self.step()
        elif a == 0:
            self.csw = v & 0xFFFFFF00 | 0x42 | v & 0x10
        elif a == 4:
            self.tar = v


def swd(seed, part, n):
    r, t = rng(seed, part, "swd"), Target()
    out, ask, ans, count, total, room = [], b"", b"", 0, 0, 1

    def flush():
        nonlocal ask, ans, count, room
        if count:
            out.append((bytes([5, 0, count]) + ask, bytes([5, count, OK]) + ans, None))
        ask, ans, count, room = b"", b"", 0, r.choice((1, 3, 10, 30, 60, 90))

    def xfer(q, data=None, want=None):
        nonlocal ask, ans, count, total
        ask += bytes([q]) + (b"" if data is None else le(data))
        ans += b"" if want is None else le(want)
        count += 1
        total += 1

    def tar(a):
        v = r.getrandbits(24) << 8 | a << 2
        xfer(AP | 4, v)
        t.ap_write(4, v)

    def csw(step):
        v = r.getrandbits(24) << 8 | (0x12 if step else 2)
        xfer(AP, v)
        t.ap_write(0, v)

    def select(bank):
        xfer(8, 0xF0 if bank else 0)
        t.bank = bank

    def store(v):
        xfer(AP | 12, v)
        t.ap_write(12, v)

    def load():
        xfer(AP | RD | 12, want=t.ap_read(12))

    xfer(MASK, 0xFFFFFFFF)                                                 # for the reads with a value to match: all bits count
    xfer(0, 0x1E); xfer(4, 0x50000000); xfer(RD | 4, want=0xF0000000)      # ABORT, power up, CTRL/STAT
    select(0); csw(True); tar(0)
    for k in range(16):
        store(r.getrandbits(32))
    tar(r.randrange(16)); load()                                           # from here on RDBUFF is known too
    while total < n:
        if count >= room or len(ask) > 440 or len(ans) > 400:
            flush()
        k = r.random()
        if k < 0.25:
            tar(r.randrange(16)); store(r.getrandbits(32))
        elif k < 0.45:
            tar(r.randrange(16)); load()
        elif k < 0.65:                                                     # ARM's code compares: a read with a value to match
            if t.csw & 0x10:
                csw(False)
            a = r.randrange(16)
            if r.random() < 0.5:
                tar(a); store(r.getrandbits(32))
            tar(a)
            xfer(AP | RD | 12 | MATCH, t.ap_read(12))
            t.ap_read(12)                                                  # an AP read is posted: ARM's code reads twice
        elif k < 0.75:
            csw(True)
            a = r.randrange(9)
            tar(a)
            for _ in range(r.randrange(2, 9)):
                store(r.getrandbits(32)) if r.random() < 0.5 else load()
        elif k < 0.80:                                                     # DAP_TransferBlock, the other loop of ARM's code
            csw(True); a = r.randrange(9); tar(a); flush()
            m = r.randrange(1, 9)
            if r.random() < 0.5:
                v = [r.getrandbits(32) for _ in range(m)]
                for x in v:
                    t.ap_write(12, x)
                out.append((bytes([6, 0, m, 0, AP | 12]) + b"".join(map(le, v)), bytes([6, m, 0, OK]), None))
            else:
                out.append((bytes([6, 0, m, 0, AP | RD | 12]), bytes([6, m, 0, OK]) + b"".join(le(t.ap_read(12)) for _ in range(m)), None))
            total += m
        elif k < 0.88:
            a = r.randrange(3)
            xfer(RD | (0, 4, 12)[a], want=(DPIDR, 0xF0000000, t.rdbuf)[a])
        elif k < 0.94:
            select(1)
            for _ in range(r.randrange(1, 4)):
                a = r.choice((4, 8, 12))
                xfer(AP | RD | a, want=t.ap_read(a))
            select(0)
        elif k < 0.97:
            xfer(AP | RD | 4, want=t.ap_read(4))
        else:
            csw(r.random() < 0.5)
            xfer(AP | RD, want=t.ap_read(0))
    flush()
    return out, t.mem, total


# ---- JTAG: the registers of docs/jtag_tap.md, seen from Run-Test/Idle to Run-Test/Idle
TCK_LEVEL = 0x10                      # USER captures ui[7:3]; on this board ui[7] is the level of S0, which is TCK: bit 4 says nothing


class Tap:
    """Pieces (cycles, TMS, TDI bits, captured bits or None, their mask) of one scan after the other."""

    def __init__(self, gpi):
        self.ir, self.gpi, self.uo, self.p = 1, gpi, None, []

    def reset(self):
        self.p += [(5, 1, 0, None, 0), (1, 0, 0, None, 0)]
        self.ir = 1

    def scan(self, is_ir, n, tdi, stop=0, wait=0):
        """n bits; with stop > 0 through Pause after that many bits, for wait cycles"""
        if is_ir:
            size, cap, mask = 4, 1, (1 << n) - 1
        else:
            size, cap = {1: (32, IDCODE), 2: (8, self.gpi | TCK_LEVEL)}.get(self.ir, (1, 0))
            mask = (1 << n) - 1 & ~(TCK_LEVEL if self.ir == 2 else 0)
        tdo = (cap | tdi << size) & (1 << n) - 1
        self.p += [(2 if is_ir else 1, 1, 0, None, 0), (2, 0, 0, None, 0)]
        k = 0
        for m in ([stop, n - stop] if stop else [n]):
            while m > 1:                                            # all bits but the last with TMS 0, at most 64 at a time
                c = min(m - 1, 64)
                self.piece(c, 0, tdi >> k, tdo >> k, mask >> k)
                k, m = k + c, m - c
            self.piece(1, 1, tdi >> k, tdo >> k, mask >> k)         # Exit1
            k += 1
            if stop and k == stop:
                self.p += [(1 + wait, 0, 0, None, 0), (1, 1, 0, None, 0), (1, 0, 0, None, 0)]       # Pause, Exit2, Shift
        self.p += [(1, 1, 0, None, 0), (1, 0, 0, None, 0)]          # Update, Run-Test/Idle
        if is_ir:
            self.ir = tdi >> n - 4 & 15
        elif self.ir == 2:
            self.uo = tdi >> n - 8 & 63

    def piece(self, n, tms, tdi, tdo, mask):
        a = (1 << n) - 1
        self.p.append((n, tms, tdi & a, tdo & a, mask & a))


def sequences(pieces):
    """DAP_JTAG_Sequence commands with their answers"""
    out, room = [], 0
    for n, tms, tdi, tdo, mask in pieces:
        if not room or count == 255 or len(ask) > 480:
            if room:
                out.append((bytes([0x14, count]) + ask, b"\x14\0" + ans, b"\xff\xff" + care))
            ask = ans = care = b""
            count, room = 0, 1
        size = (n + 7) // 8
        ask += bytes([n & 63 | tms << 6 | (tdo is not None) << 7]) + le(tdi, size)
        count += 1
        if tdo is not None:
            ans, care = ans + le(tdo, size), care + le(mask, size)
    out.append((bytes([0x14, count]) + ask, b"\x14\0" + ans, b"\xff\xff" + care))
    return out


def jtag(seed, part, n, gpi):
    r, t, out = rng(seed, part, "jtag"), Tap(gpi), []
    scans = cycles = 0
    t.reset()
    while scans < n:
        for _ in range(r.choice((1, 2, 5, 10, 20))):
            k = r.random()
            ir = 2 if k < 0.5 else r.choice((0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)) if k < 0.8 else 1
            if k > 0.95:
                t.reset()
            elif t.ir != ir or r.random() < 0.2:
                m = r.choice((4, 4, 4, 7, 12))
                t.scan(True, m, ir << m - 4 | r.getrandbits(m - 4) if m > 4 else ir, *pause(r, m))
                scans += 1
            m = {1: r.randrange(32, 80), 2: r.choice((8, 8, 8, 13, 24))}.get(t.ir) or r.randrange(1, 100)
            t.scan(False, m, r.getrandbits(m), *pause(r, m))
            scans += 1
        out += sequences(t.p)
        cycles += sum(x[0] for x in t.p)
        t.p = []
    return out, t.uo, scans, cycles


def pause(r, n):
    return (r.randrange(1, n), r.randrange(0, 12)) if n > 1 and r.random() < 0.15 else (0, 0)


if __name__ == "__main__":
    c, m, n = swd("x", "p", 1000)
    print("swd ", len(c), "commands", n, "transfers", sum(len(x[0]) for x in c), "bytes out", sum(len(x[1]) for x in c), "bytes back", max(len(x[0]) for x in c), max(len(x[1]) for x in c))
    c, u, n, k = jtag("x", "p", 1000, 5)
    print("jtag", len(c), "commands", n, "scans", k, "cycles", sum(len(x[0]) for x in c), "bytes out", sum(len(x[1]) for x in c), "bytes back", max(len(x[0]) for x in c), max(len(x[1]) for x in c))
