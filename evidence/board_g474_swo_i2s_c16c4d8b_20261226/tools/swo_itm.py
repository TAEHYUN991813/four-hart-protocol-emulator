# 칩(swo_p3.pe hart 1)이 host FIFO 로 보낸 stimulus 보고 byte 를 packet 으로 나눠 G474(g474_swo_unit.c)의 시드 순서와 대조하고 결과 줄을 만드는 도움 함수(보드 스크립트와 시뮬레이션이 함께 씀)
# Python 3.6 (board): no newer syntax.
# Host bytes of the chip (docs/swo.md, Host interface): for each instrumentation packet its header byte (port in bits 7..3,
# size code in bits 1..0) and the payload, least significant byte first.
# Window: from the start marker (port 31, 2 bytes 0x5357) to the end marker (port 30, 2 bytes = k & 0xFFFF).

SIZE = {1: 1, 2: 2, 3: 4}
COUNTERS = ("sync", "ovf", "stim", "hw", "ts", "ext", "herr", "ferr", "bytes")
START = [0xFA, 0x57, 0x53]


def xs(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def packet(seed, k, sizes):
    """Packet k of the sequence of the seed: (port, size, data), as wsend of g474_swo_unit.c makes it."""
    x = (seed + k) & 0xFFFFFFFF or 1
    x = xs(x)
    y = xs(x)
    allowed = [s for b, s in ((1, 1), (2, 2), (4, 4)) if sizes & b]
    size = allowed[(x >> 8) % len(allowed)]
    return x & 7, size, y & ((1 << (8 * size)) - 1)


class Tally:
    """Takes the host bytes as they come; counts the packets of the window against the sequence."""

    def __init__(self, seed, sizes):
        self.seed, self.sizes = seed, sizes
        self.raw = []
        self.state = "before"
        self.cur = []
        self.k = 0
        self.ok = self.bad = self.miss = self.after = 0
        self.first_bad = -1
        self.kend = None
        self.diffs = []
        self.events = []

    def feed(self, data):
        """Returns 'start' or 'end' when that marker came in these bytes (else None)."""
        ev = None
        for b in data:
            self.raw.append(b)
            if self.state == "before":
                if self.raw[-3:] == START:
                    self.state, self.cur = "in", []
                    ev = "start"
                continue
            if self.state == "end":
                self.after += 1
                continue
            self.cur.append(b)
            n = SIZE.get(self.cur[0] & 3, 0)
            if n == 0:
                self.bad += 1
                self.diffs.append("header %02x without a size" % self.cur[0])
                self.cur = []
                continue
            if len(self.cur) < n + 1:
                continue
            port, v = self.cur[0] >> 3, sum(x << (8 * i) for i, x in enumerate(self.cur[1:]))
            self.cur = []
            if port == 30 and n == 2:
                self.kend, self.state = v, "end"
                ev = "end"
                continue
            self.take((port, n, v))
        return ev

    def take(self, p):
        for j in range(9):
            if p == packet(self.seed, self.k + j, self.sizes):
                if j:
                    self.diffs.append("packets %d to %d missing" % (self.k, self.k + j - 1))
                self.miss += j
                self.ok += 1
                self.k += j + 1
                return
        if self.first_bad < 0:
            self.first_bad = self.k
        self.diffs.append("packet %d: want %s, got %s" % (self.k, packet(self.seed, self.k, self.sizes), p))
        self.bad += 1
        self.k += 1


class Acc:
    """The chip's 8-bit counters (data memory 0x10..0x18) added up from reads less than 256 counts apart."""

    def __init__(self, first):
        self.prev, self.tot = list(first), [0] * len(first)

    def add(self, now):
        for i, v in enumerate(now):
            self.tot[i] += (v - self.prev[i]) % 256
        self.prev = list(now)
        return list(self.tot)


def lines(t, cnt0, cnt1, cnt_end, late, loop_max_ms):
    """Result lines of the board script (no verdict). cnt0, cnt1: Acc totals at the two markers; cnt_end: the raw bytes."""
    out = []
    for i, d in enumerate(t.diffs[:10]):
        out.append("SWO_DIFF %d %s" % (i + 1, d))
    out.append("SWO_LIST started=%d ended=%d ok=%d bad=%d miss=%d k=%d kend=%d after=%d first_bad=%d" % (
        t.state != "before", t.state == "end", t.ok, t.bad, t.miss, t.k, -1 if t.kend is None else t.kend, t.after, t.first_bad))
    for tag, c in (("SWO_CNT0", cnt0), ("SWO_CNT1", cnt1), ("SWO_CNTEND", cnt_end)):
        out.append(tag + " " + (" ".join("%s=%d" % kv for kv in zip(COUNTERS, c)) if c else "none"))
    if cnt0 and cnt1:
        out.append("SWO_DELTA " + " ".join("%s=%d" % (k, b - a) for k, a, b in zip(COUNTERS, cnt0, cnt1)))
    else:
        out.append("SWO_DELTA none")
    out.append("SWO_LATE %d %d loop_max_ms=%.1f" % (late[0], late[1], loop_max_ms))
    out.append("SWO_RAW " + ("".join("%02x" % b for b in t.raw) or "-"))
    return out
