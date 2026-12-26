# 칩 I2S 수신기의 data memory ring 을 RPTR·RCNT 앞뒤로 한 번 읽은 조각을 frame 단위로 검사하고 세는 함수(보드 스크립트 i2s_board.py 와 cocotb 시뮬레이션이 함께 씀, Python 3.6)
"""The receiver of i2s_rx_g474.pe (docs/i2s.md, "Settings and host interface") stores every word, high byte first, left word at
the even word places of the ring RXA..RXE; it writes a word during bits 1 and 2 of the next word and RPTR, then RCNT (words
stored, mod 256) at bit 3. A snapshot reads RPTR and RCNT, then the k whole frames just below RPTR, then RPTR and RCNT again.
The frames are kept only if the receiver cannot have reached them meanwhile: it starts at RPTR and needs
(ring - 4k - (RPTR - frame start below RPTR)) / 2 words to reach the oldest of them; two words of margin (one word stored but not
yet counted, and RPTR and RCNT read 2 bytes apart). RCNT counts modulo 256, so a snapshot that took longer than cap_ms (the
caller sets it below the time of 256 words) is not used either: its RCNT difference could have wrapped.
Frame k of the G474 (g474_i2s_unit.c): left L = (seed >> 16) + k, right R = word_r(seed, L)."""

M32 = 0xFFFFFFFF


def word_r(seed, l):
    """Right word of the frame with left word l: one xorshift32 step of seed + l x 0x9E3779B1, low 16 bits."""
    x = (seed + l * 0x9E3779B1) & M32
    x ^= (x << 13) & M32
    x ^= x >> 17
    x ^= (x << 5) & M32
    return x & 0xFFFF


def reads(rptr, k, rxa, rxe):
    """The data memory reads (address, bytes), oldest first, of the k whole frames below rptr, and the frame start below rptr."""
    ring = rxe - rxa
    e = rxa + (rptr - rxa) // 4 * 4
    s = e - 4 * k
    if s >= rxa:
        return [(s, 4 * k)], e
    s += ring
    return [(s, rxe - s)] + ([(rxa, e - rxa)] if e > rxa else []), e


def safe(rptr, rcnt1, rcnt2, k, rxa, rxe):
    """True when the receiver cannot have overwritten any of the k frames between the two reads of RCNT."""
    e = rxa + (rptr - rxa) // 4 * 4
    room = (rxe - rxa - 4 * k - (rptr - e)) // 2 - 2
    return (rcnt2 - rcnt1) & 0xFF < room


class Tally:
    """Counts over all snapshots. add() returns what the snapshot was: idle, unprimed, badptr, slow, torn or used."""
    KEYS = ("snaps", "idle", "unprimed", "badptr", "slow", "torn", "used", "frames", "bad", "seq", "span", "span_skip")

    def __init__(self, seed, k, cap_ms, rxa=0xA0, rxe=0x100):
        self.seed, self.k, self.cap, self.rxa, self.rxe = seed, k, cap_ms, rxa, rxe
        self.c = dict((x, 0) for x in self.KEYS)
        self.last, self.primed, self.prev_new = None, False, None
        self.first_new = self.last_new = None
        self.first_bad = None

    def add(self, rptr1, rcnt1, data, rptr2, rcnt2, ms):
        c, k = self.c, self.k
        c["snaps"] += 1
        same = self.last == (rptr1, rcnt1) and (rptr2, rcnt2) == (rptr1, rcnt1)
        self.last = (rptr2, rcnt2)
        if same:
            c["idle"] += 1
            return "idle"
        if not self.primed:
            # RCNT starts at 0 with the chip; k frames must have been stored before the region below RPTR holds frames
            if rcnt1 < 2 * k + 2:
                c["unprimed"] += 1
                return "unprimed"
            self.primed = True
        if not (self.rxa <= rptr1 < self.rxe and self.rxa <= rptr2 < self.rxe) or len(data) != 4 * k:
            c["badptr"] += 1
            return "badptr"
        if ms > self.cap:
            c["slow"] += 1
            return "slow"
        if not safe(rptr1, rcnt1, rcnt2, k, self.rxa, self.rxe):
            c["torn"] += 1
            return "torn"
        c["used"] += 1
        good, prev = True, None
        for j in range(k):
            l, r = data[4 * j] << 8 | data[4 * j + 1], data[4 * j + 2] << 8 | data[4 * j + 3]
            c["frames"] += 1
            if r != word_r(self.seed, l):
                c["bad"] += 1
                good = False
                if self.first_bad is None:
                    self.first_bad = (c["snaps"], j, l, r)
            if prev is not None and l != (prev + 1) & 0xFFFF:
                c["seq"] += 1
                good = False
            prev = l
        if good:
            if self.prev_new is not None:
                c["span"] += (prev - self.prev_new) & 0xFFFF
            else:
                self.first_new = prev if self.first_new is None else self.first_new
            self.prev_new = self.last_new = prev
        else:
            self.prev_new = None
            c["span_skip"] += 1
        return "used"

    def line(self):
        fb = "-" if self.first_bad is None else "snap%d/frame%d/L=0x%04x/R=0x%04x" % self.first_bad
        hx = lambda v: "-" if v is None else "0x%04x" % v
        return " ".join("%s=%d" % (x, self.c[x]) for x in self.KEYS) + " first_l=%s last_l=%s first_bad=%s k=%d cap_ms=%.2f" % (
            hx(self.first_new), hx(self.last_new), fb, self.k, self.cap)
