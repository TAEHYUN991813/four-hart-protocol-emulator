# PlayStation 패드 링크(/SEL, CLK, CMD, DAT, /ACK)를 psx-spx 원문에서 쓴 시험 모형: 에지 기록에서 바이트와 시간 규칙을 판정하고, 기대 응답을 만들고, selftest 를 돈다
# SPDX-License-Identifier: Apache-2.0
"""Test model of the third blind round's pick `psx_pad` (heldout/record.json, pick 4).

Source (docs/sources.tsv, pick psx_pad): Martin Korth, PSX Specifications (psx-spx),
"extracted from no$psx v2.3": the sections Controller and Memory Card Signals (S),
Controller and Memory Card I/O Ports (P), Controllers - Communication Sequence (C),
Controllers - Standard Digital/Analog Controllers (D) and Pinouts - Controller Ports (N).

The link, as the source gives it:
- Lines [N]: /SEL (/JOYn, console out), CLK (JOYCLK, console out), CMD (JOYCMD, console
  out), DAT (JOYDAT, pad out, Hi-Z when not driven: "- = Hi-Z" in the diagrams of S),
  /ACK (pad out, "IRQ7 Acknowledge (each eight CLKs)"). DAT and /ACK are shared by the
  pads and cards of a port, so a device releases them (open drain, the bench's pull-up
  holds them high).
- Bytes [S]: "serial data transfer is LSB-First format"; "data is down edged output, PSX
  is read at up edge in shift clock" (both directions change after the falling edge of
  CLK and are read at its rising edge); "clock pulse is 250KHz" (P: JOY_BAUD 0088h, CLK
  44h CPU cycles low and 44h high).
- Acknowledge [S]: after each byte but the last ("no need Acknowledge at last data"), the
  pad pulls /ACK low, "width is more than 2 usec"; "PSX expects No-connection if not
  returned Acknowledge less than 100 usec"; the console sends the next byte only after
  /ACK (P: "one shouldn't send a 2nd byte until /ACK is sensed").
- Select [P]: after /SEL falls, a delay before the first byte; "older Analog Joypads
  require a huge delay (around 500 clock cycles for SCPH-1150)" (500 cycles of the
  33.8688 MHz CPU = 14.8 us), the kernel waits more than 2000.
- Sequence [C]: 01h (controller access; 81h would be a memory card) with a Hi-Z reply,
  42h with ID bits 0..7, TAP (00h) with ID bits 8..15 = 5Ah, MOT, MOT with the switches;
  then 00h bytes with adc0..adc3 when the ID says so. ID [C]: bits 0..3 the number of
  halfwords that follow (5A41h digital pad: 1; 5A73h analog pad: 3), bits 4..7 the type.
  Switches [D]: 0 = pressed, bit 0 Select, 3 Start, 4 Up ... 15 Square.

Tolerances that the source does not give and this model chooses (the test file states
them again): each half period of CLK 2 us +- 20 % (1.6 to 2.4 us), 15 us from /SEL low to
the first falling edge of CLK, /SEL released at most 200 us after the last byte, CMD and
DAT steady from 100 ns before each rising edge of a byte to the next falling edge.
"""
import sys

SEL, CLK, CMD, DAT, ACK = 0, 1, 2, 3, 4
NAMES = {SEL: "/SEL", CLK: "CLK", CMD: "CMD", DAT: "DAT", ACK: "/ACK"}
HALF_MIN_NS, HALF_MAX_NS = 1600, 2400
SEL_TO_CLK_NS = 15_000          # 500 cycles of 33.8688 MHz, rounded up [P]
ACK_WIDTH_NS = 2_000            # [S] more than 2 usec
ACK_WITHIN_NS = 100_000         # [S] less than 100 usec
SEL_RELEASE_NS = 200_000
DIGITAL, ANALOG = 0x41, 0x73


class ModelError(AssertionError):
    """A rule of the source is broken; the message names it."""


def halfwords(id_lo):
    """[C] ID bits 0..3: number of halfwords after the ID (0 means 16)."""
    return (id_lo & 0x0F) or 16


def pad_reply(id_lo, switches, adc=(0x80, 0x80, 0x80, 0x80)):
    """Bytes a pad sends in one access [C]: Hi-Z (read as FFh), ID low, 5Ah, then the
    halfwords: switches (low byte first), then adc0.. as many as the ID says."""
    body = [switches & 0xFF, switches >> 8] + list(adc)
    return [0xFF, id_lo, 0x5A] + body[:2 * halfwords(id_lo)]


def console_cmd(mot=(0, 0), id_lo=DIGITAL):
    """Bytes a console sends [C]: 01h, 42h, TAP 00h, MOT, MOT, then 00h."""
    n = 3 + 2 * halfwords(id_lo)
    return ([0x01, 0x42, 0x00] + list(mot) + [0x00] * n)[:n]


class Access:
    """One selection: /SEL low to /SEL high, decoded from the edges."""

    def __init__(self, t_sel, t_rel):
        self.t_sel, self.t_rel = t_sel, t_rel
        self.cmd, self.dat = [], []          # bytes, LSB first, read at the rising edges
        self.rises, self.falls = [], []      # per byte: the 8 edge times
        self.acks = []                       # (fall, rise) of /ACK pulses inside the access

    def __repr__(self):
        return (f"<access {self.t_sel / 1000:.1f}..{self.t_rel / 1000:.1f} us cmd "
                f"{bytes(self.cmd).hex()} dat {bytes(self.dat).hex()} acks {len(self.acks)}>")


class Wire:
    """Levels of the five lines over time from (time ns, pin, level) edges."""

    def __init__(self, edges, start=None):
        self.edges = sorted(edges)
        self.start = dict(start or {p: 1 for p in NAMES})

    def level(self, pin, t):
        """Level just before time t (an edge at t is not yet seen)."""
        v = self.start[pin]
        for te, p, lv in self.edges:
            if te >= t:
                break
            if p == pin:
                v = lv
        return v

    def times(self, pin, level=None, t0=-1, t1=float("inf")):
        return [t for t, p, lv in self.edges if p == pin and t0 < t < t1 and (level is None or lv == level)]


def decode(edges, start=None):
    """All accesses in the edges: bytes read at the rising edges of CLK while /SEL is low,
    /ACK pulses, edge times. Rules are checked by `check_console` and `check_pad`."""
    w = Wire(edges, start)
    out = []
    for t_sel in w.times(SEL, 0):
        rel = w.times(SEL, 1, t0=t_sel)
        t_rel = rel[0] if rel else float("inf")
        a = Access(t_sel, t_rel)
        rises = w.times(CLK, 1, t_sel, t_rel)
        falls = w.times(CLK, 0, t_sel, t_rel)
        for k in range(0, len(rises) - len(rises) % 8, 8):
            r8 = rises[k:k + 8]
            a.rises.append(r8)
            a.falls.append([f for f in falls if f < r8[-1]][-8:])
            a.cmd.append(sum(w.level(CMD, t + 1) << i for i, t in enumerate(r8)))
            a.dat.append(sum(w.level(DAT, t + 1) << i for i, t in enumerate(r8)))
        if len(rises) % 8:
            raise ModelError(f"[S] {len(rises) % 8} CLK edges after the last whole byte in {a}")
        fa = w.times(ACK, 0, t_sel, t_rel)
        for f in fa:
            ri = w.times(ACK, 1, t0=f)
            a.acks.append((f, ri[0] if ri else float("inf")))
        out.append(a)
    return out, w


def _between(x, lo, hi):
    return lo <= x <= hi


SETUP_NS = 100   # a data line must not change in the last 100 ns before a rising edge


def _changes_in_high(w, pin, a, k):
    """Edges of pin inside byte k that fall in a high phase of CLK (from a rising edge to
    the next falling edge of the same byte) or less than SETUP_NS before a rising edge:
    [S] 'down edged output, read at up edge'."""
    fs, rs = a.falls[k], a.rises[k]
    bad = []
    for t in w.times(pin, None, fs[0] - 1, rs[-1] + 1):
        for i, r in enumerate(rs):
            nxt = fs[i + 1] if i + 1 < len(fs) else r + 1
            if r - SETUP_NS < t < nxt or t == r:
                bad.append(t)
                break
    return bad


def check_console(a, w, n_ack=None):
    """Rules for the console side of one access: CLK idle high, half periods, delay after
    /SEL, CMD changing only while CLK is low, the next byte only after /ACK, /SEL released
    after the last byte. n_ack: how many /ACK pulses the device gave (the console stops
    when one is missing)."""
    if w.level(CLK, a.t_sel) != 1 or (a.t_rel != float("inf") and w.level(CLK, a.t_rel) != 1):
        raise ModelError(f"[S] CLK not high when /SEL changes in {a}")
    if not a.falls:
        raise ModelError(f"[S] no byte in {a}")
    if a.falls[0][0] - a.t_sel < SEL_TO_CLK_NS:
        raise ModelError(f"[P] first CLK edge {(a.falls[0][0] - a.t_sel) / 1000:.2f} us after /SEL, "
                         f"want >= {SEL_TO_CLK_NS / 1000} us")
    for k, (fs, rs) in enumerate(zip(a.falls, a.rises)):
        for f, r in zip(fs, rs):
            if not _between(r - f, HALF_MIN_NS, HALF_MAX_NS):
                raise ModelError(f"[S] byte {k}: CLK low {(r - f) / 1000:.2f} us, want 2 us +- 20 %")
        for r, f in zip(rs, fs[1:]):
            if not _between(f - r, HALF_MIN_NS, HALF_MAX_NS):
                raise ModelError(f"[S] byte {k}: CLK high {(f - r) / 1000:.2f} us, want 2 us +- 20 %")
        for t in _changes_in_high(w, CMD, a, k):
            raise ModelError(f"[S] byte {k}: CMD changed at {t / 1000:.3f} us while CLK was high")
        if k + 1 < len(a.falls):
            nxt = a.falls[k + 1][0]
            pulses = [p for p in a.acks if rs[-1] < p[0] < nxt]
            if not pulses:
                raise ModelError(f"[P] byte {k + 1} started without an /ACK after byte {k}")
    last = a.rises[-1][-1]
    if a.t_rel - last > SEL_RELEASE_NS:
        raise ModelError(f"/SEL released {(a.t_rel - last) / 1000:.1f} us after the last byte, want <= "
                         f"{SEL_RELEASE_NS / 1000} us")
    if n_ack is not None and len(a.cmd) != n_ack + 1:
        raise ModelError(f"[S] {len(a.cmd)} bytes sent with {n_ack} acknowledges, want {n_ack + 1}")


def check_pad(a, w, replies):
    """Rules for the pad side of one access: DAT changes only while CLK is low, released
    during the first byte (Hi-Z reply) and outside /SEL; one /ACK of at least 2 us within
    100 us after each byte but the last, none after the last; replies = the number of
    bytes the pad answers (0 for an access that is not for it: no /ACK at all)."""
    for k in range(len(a.rises)):
        for t in _changes_in_high(w, DAT, a, k):
            raise ModelError(f"[S] byte {k}: DAT changed at {t / 1000:.3f} us while CLK was high")
    if a.rises and min(w.level(DAT, t + 1) for t in a.rises[0]) == 0:
        raise ModelError("[C] DAT driven during the first byte (the reply is Hi-Z)")
    want = max(0, replies - 1)
    if len(a.acks) != want:
        raise ModelError(f"[S] {len(a.acks)} /ACK pulses, want {want} (none after the last byte)")
    for k, (f, r) in enumerate(a.acks):
        end = a.rises[k][-1]
        if not _between(f - end, 0, ACK_WITHIN_NS):
            raise ModelError(f"[S] /ACK of byte {k} {(f - end) / 1000:.1f} us after its 8th rising edge")
        if r - f < ACK_WIDTH_NS:
            raise ModelError(f"[S] /ACK of byte {k} low {(r - f) / 1000:.2f} us, want > 2 us")


def check_idle(w, t0, t1):
    """Outside a selection DAT and /ACK stay released [N, S: '-' = Hi-Z]."""
    sel_low = []
    for t in w.times(SEL, 0, t0, t1):
        rel = w.times(SEL, 1, t0=t)
        sel_low.append((t, rel[0] if rel else t1))
    for pin in (DAT, ACK):
        for t in w.times(pin, 0, t0, t1):
            if not any(s <= t < e for s, e in sel_low):
                raise ModelError(f"[N] {NAMES[pin]} pulled low at {t / 1000:.3f} us outside /SEL")


# --- a synthetic waveform from the source's timing, for the selftest ----------------------------
def synth(cmd, dat, ack_after_ns=10_000, ack_ns=3_000, half=2_000, sel_delay=20_000, t0=1_000,
          acks=None, dat_delay=200, msb_first=False, cmd_on_rise=False):
    """Edges of one access as the source draws it (S, Overview): /SEL low, per byte 8 CLK
    cycles with CMD and DAT changed after the falling edge, /ACK after the byte, /SEL high."""
    e = [(t0, SEL, 0)]
    t = t0 + sel_delay
    n = len(cmd)
    lv = {CMD: 1, DAT: 1}

    def put(tt, pin, v):
        if lv.get(pin) != v:
            e.append((tt, pin, v))
            lv[pin] = v
    for k in range(n):
        for i in range(8):
            bit = 7 - i if msb_first else i
            e.append((t, CLK, 0))
            put(t + (half if cmd_on_rise else 100), CMD, (cmd[k] >> bit) & 1)
            if k > 0 and k < len(dat):
                put(t + dat_delay, DAT, (dat[k] >> bit) & 1)
            e.append((t + half, CLK, 1))
            t += 2 * half
        put(t - half + 300, DAT, 1)
        if k + 1 < n and (acks is None or k in acks):
            e += [(t + ack_after_ns - half, ACK, 0), (t + ack_after_ns - half + ack_ns, ACK, 1)]
            t += ack_after_ns + ack_ns + 2_000
    put(t, CMD, 1)
    e.append((t + 10_000, SEL, 1))
    return e


def selftest():
    cmd = console_cmd((0x00, 0xFF))
    dat = pad_reply(DIGITAL, 0xFFF6)                 # Start (bit 3) and Select (bit 0) pressed
    assert cmd == [0x01, 0x42, 0x00, 0x00, 0xFF] and dat == [0xFF, 0x41, 0x5A, 0xF6, 0xFF]
    assert len(pad_reply(ANALOG, 0xFFFF)) == 9 and halfwords(0x80) == 16
    (a,), w = decode(synth(cmd, dat))
    assert a.cmd == cmd and a.dat == dat, a
    check_console(a, w, n_ack=4)
    check_pad(a, w, 5)
    check_idle(w, 0, a.t_rel + 1)
    bad = {
        "MSB first": dict(msb_first=True),
        "CMD changed at the rising edge": dict(cmd_on_rise=True),
        "/ACK 1.9 us": dict(ack_ns=1_900),
        "/ACK 101 us late": dict(ack_after_ns=101_000),
        "no /ACK after byte 2": dict(acks={0, 1, 3}),
        "CLK 3 us halves": dict(half=3_000),
        "10 us after /SEL": dict(sel_delay=10_000),
        "DAT changed while CLK high": dict(dat_delay=2_100),
    }
    for name, kw in bad.items():
        try:
            (a,), w = decode(synth(cmd, dat, **kw))
            ok_bytes = a.cmd == cmd and a.dat == dat
            check_console(a, w, n_ack=4)
            check_pad(a, w, 5)
        except ModelError:
            continue
        if not ok_bytes:
            continue
        raise AssertionError(f"model accepted: {name}")
    # an /ACK after the last byte, and DAT low outside /SEL
    e = synth(cmd, dat) + [(400_000, ACK, 0), (403_000, ACK, 1)]
    (a,), w = decode(e)
    try:
        check_idle(w, 0, 500_000)
        raise AssertionError("model accepted /ACK outside /SEL")
    except ModelError:
        pass
    return "PSX_PAD_MODEL SELFTEST PASS"


if __name__ == "__main__":
    print(selftest())
    sys.exit(0)
