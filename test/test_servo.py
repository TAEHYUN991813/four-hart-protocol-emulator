# RC servo 펄스(hart 0)와 4선 팬 PWM(hart 1)을 servo 사양서와 Intel 팬 규격으로 쓴 독립 판정기로 clock 단위까지 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/servo.md), COCOTB_TEST_MODULES=test_servo.

There is no standard for the RC servo signal. The judge uses:
- [S3003] Reely S3003 MG analog servo, specification sheet (Conrad item 2234101):
  "Pulse Width Control 1500usec Neutral", "Pulse Traveling 1000~2000usec", dead band
  4 usec. A positive pulse whose width sets the position.
- [SC] the common frame of one pulse per channel every 20 ms (50 Hz), as described for
  RC servos in general (Wikipedia, "Servo control"); [S3003] gives no frame rate.
For the fan output:
- [FAN] Intel, "4-Wire Pulse Width Modulation (PWM) Controlled Fans", Revision 1.3
  (September 2005), section 2.1.4 "PWM Control Input Signal", as quoted in public
  forums (the PDF itself was only found behind a sign-in or a bot check): target
  frequency 25 kHz, acceptable range 21 to 28 kHz; the signal is pulled up within the
  fan (to at most 5.25 V), so the controller pulls it low and lets it go; the duty cycle
  is the fraction of the period the signal is high.
The judge records every change of the six servo outputs (uo[2]..uo[7]) and of P0 with
its clock number and checks widths, periods and phases in whole clocks. The settings
layout, the defaults and the FIFO commands come from servo.pe's document; the expected
pulse widths and periods are computed here from those settings. Results are printed as
'SERVO ...' and 'PWM ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("SERVO_FW", os.path.join(HERE, "..", "firmware", "servo.pe"))
TICK = 2  # clocks per tick
US_CLK = 1_000_000 // CLK_PS  # clocks per microsecond (50)

# [S3003] and [SC]
NEUTRAL_US, TRAVEL_MIN_US, TRAVEL_MAX_US, FRAME_US = 1500, 1000, 2000, 20000
# [FAN] 2.1.4
FAN_TARGET_HZ, FAN_MIN_HZ, FAN_MAX_HZ = 25_000, 21_000, 28_000

# Host interface of servo.pe (docs/servo.md)
NCH, NSLOT, SLOTH, SLOTL, MINH, MINL, MAXH, MAXL, WT = 0, 1, 2, 3, 4, 5, 6, 7, 8
PERH, PERL, DUTYH, DUTYL, PMODE, FRAMES, ERR, MSEQ = 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B
DMIN, LMIN = 8, 80

# Controls: each one is a text change of the firmware, picked with SERVO_MUTANT=name.
MUTANTS = {
    "m1_pulse_one_tick_long": ("a_3:    addi r4, -2       ; pulse ticks - 2", "a_3:    addi r4, -1       ; pulse ticks - 2"),
    "m2_slot_one_tick_long": ("a_5:    sub r6, r5\n        addi r7, -4\n        jc loop",
                               "a_5:    sub r6, r5\n        addi r7, -3\n        jc loop"),
    "m3_no_max_clamp": ("        cmp r6, r5\n        jc cl_set\n        jnz cl_2",
                        "        cmp r6, r5\n        jc cl_2\n        jnz cl_2"),
    "m4_default_7_slots": (".equ DSLOT, 8", ".equ DSLOT, 7"),
    "m5_fan_high_driven": ("pc_od:  ldi r0, 0", "pc_od:  ldi r0, 1"),
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("SERVO_MUTANT")
    if m:
        old, new = MUTANTS[m]
        assert text.count(old) == 1, m
        text = text.replace(old, new)
    return text


def clk_now():
    return get_sim_time("ps") / CLK_PS


def w16(v):
    return [(v >> 8) & 0xFF, v & 0xFF]


class Recorder:
    """Every change of a signal, with its clock number."""

    def __init__(self, sig):
        self.sig = sig
        self.ev = [(clk_now(), int(sig.value))]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.sig)
            v = int(self.sig.value)
            if v != self.ev[-1][1]:
                self.ev.append((clk_now(), v))

    def edges(self, bit):
        """(clock, level) of every change of one bit; the first entry is the start."""
        out = [(self.ev[0][0], (self.ev[0][1] >> bit) & 1)]
        for t, v in self.ev[1:]:
            lv = (v >> bit) & 1
            if lv != out[-1][1]:
                out.append((t, lv))
        return out

    def pulses(self, bit):
        """[(rise clock, width in clocks)] of complete high pulses."""
        e = self.edges(bit)
        res = []
        for (t0, l0), (t1, l1) in zip(e[1:], e[2:]):
            if l0 == 1 and l1 == 0:
                res.append((t0, t1 - t0))
        return res


def whole(x):
    assert abs(x - round(x)) < 1e-6, f"{x} is not a whole number of clocks"
    return round(x)


async def start(b, settings, harts, text=None):
    words, labels = assemble(text or fw_text())
    await b.xfer([0x01, 0])
    await b.load(words)
    mem = [0] * 0x20
    for a, v in settings.items():
        mem[a] = v
    await b.xfer([0x12, 0x00] + mem)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return words


def servo_settings(nch=None, nslot=None, slot=None, minw=None, maxw=None, widths=()):
    s = {}
    if nch is not None:
        s[NCH] = nch
    if nslot is not None:
        s[NSLOT] = nslot
    for addr, v in ((SLOTH, slot), (MINH, minw), (MAXH, maxw)):
        if v is not None:
            s[addr], s[addr + 1] = w16(v)
    for c, w in enumerate(widths):
        s[WT + 2 * c], s[WT + 2 * c + 1] = w16(w)
    return s


async def data_r(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


def r16(mem, addr):
    return mem[addr] << 8 | mem[addr + 1]


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


async def wait_us(us):
    await Timer(us, unit="us")


def check_servo(rec, nch, nslot, slot_ticks, widths, label, frames_min=1):
    """Every channel: pulses of its width, one per frame, in its own slot; nothing else."""
    slot = slot_ticks * TICK
    frame = nslot * slot
    first = None
    for c in range(6):
        p = rec.pulses(2 + c)
        if c >= nch:
            assert not p, f"{label}: channel {c} is not used but pulses {p[:3]}"
            continue
        assert len(p) >= frames_min + 1, f"{label}: channel {c} has {len(p)} pulses"
        for t, w in p:
            assert whole(w) == widths[c] * TICK, \
                f"{label}: channel {c} pulse {whole(w)} clocks, want {widths[c] * TICK}"
        for (t0, _), (t1, _) in zip(p, p[1:]):
            assert whole(t1 - t0) == frame, \
                f"{label}: channel {c} pulses {whole(t1 - t0)} clocks apart, want {frame}"
        if c == 0:
            first = p[0][0]
        else:
            # channel c starts c slots after channel 0, in the same frame or one later
            d = whole(p[0][0] - first) % frame
            assert d == c * slot, f"{label}: channel {c} starts {d} clocks after channel 0, want {c * slot}"
    # one pulse at a time
    for t, v in rec.ev[1:]:
        g = (v >> 2) & 0x3F
        assert bin(g).count("1") <= 1, f"{label}: two outputs high at once at clock {t}: {g:06b}"
    return frame


# ---------------------------------------------------------------- servo tests
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_servo_defaults(dut):
    """Hart 0 alone with every setting 0: six channels at the 1.5 ms neutral [S3003], one
    frame of 20 ms [SC] (eight slots of 2.5 ms), the defaults written back."""
    b = Bench(dut)
    await b.start()
    await start(b, {}, harts=1)
    rec = Recorder(dut.uo_out)
    await wait_us(35_000)
    mem = await data_r(b, 0x00, 0x20)
    assert mem[NCH] == 6 and mem[NSLOT] == 8, mem[:2]
    assert r16(mem, SLOTH) == 62500 and r16(mem, MINH) == 25000 and r16(mem, MAXH) == 50000, mem[:8]
    widths = [r16(mem, WT + 2 * c) for c in range(6)]
    assert widths == [37500] * 6, widths
    frame = check_servo(rec, 6, 8, 62500, widths, "defaults")
    assert frame == FRAME_US * US_CLK, f"frame {frame} clocks, want {FRAME_US} us"
    assert widths[0] * TICK == NEUTRAL_US * US_CLK
    assert TRAVEL_MIN_US * US_CLK == 25000 * TICK and TRAVEL_MAX_US * US_CLK == 50000 * TICK
    assert await late_flags(b) == (0, 0)
    n = len(rec.pulses(2))
    cocotb.log.info(f"SERVO defaults: 6 channels, pulse 75000 clocks (1500 us), frame {frame} "
                    f"clocks (20 ms, 50 Hz), channel 0 pulses {n}, late flags clear")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_servo_settings(dut):
    """Short slots so the run is quick: channel count, slots per frame, slot length and the
    clamps of the settings and of the widths, with the values written back."""
    b = Bench(dut)
    await b.start()
    cases = [
        # (settings, expect nch, nslot, slot, min, max, widths)
        (servo_settings(nch=3, nslot=5, slot=4000, minw=500, maxw=3000, widths=[100, 2000, 60000]),
         3, 5, 4000, 500, 3000, [500, 2000, 3000]),
        # NSLOT below NCH, MAX above SLOT - 256, MIN above MAX
        (servo_settings(nch=4, nslot=2, slot=2000, minw=1900, maxw=1900, widths=[300, 1744, 1745, 1]),
         4, 4, 2000, 1744, 1744, [1744, 1744, 1744, 1744]),
        # NCH above 6, SLOT below 1024 (default), MIN below 16
        (servo_settings(nch=9, nslot=6, slot=1000, minw=3, maxw=40000, widths=[16, 15, 40001, 39999, 0, 25000]),
         6, 6, 62500, 16, 40000, [16, 16, 40000, 39999, 37500, 25000]),
    ]
    for i, (s, nch, nslot, slot, mn, mx, widths) in enumerate(cases):
        await start(b, s, harts=1)
        rec = Recorder(dut.uo_out)
        frames = 2 if slot < 10000 else 1
        await wait_us((frames + 1) * nslot * slot * 2 * CLK_PS // 1_000_000 + 50)
        rec.task.cancel()
        mem = await data_r(b, 0x00, 0x20)
        got = (mem[NCH], mem[NSLOT], r16(mem, SLOTH), r16(mem, MINH), r16(mem, MAXH),
               [r16(mem, WT + 2 * c) for c in range(nch)])
        assert got == (nch, nslot, slot, mn, mx, widths), f"case {i}: written back {got}"
        check_servo(rec, nch, nslot, slot, widths, f"case {i}", frames_min=frames)
        assert await late_flags(b) == (0, 0), f"case {i}: late"
        cocotb.log.info(f"SERVO settings case {i}: nch {nch} nslot {nslot} slot {slot} ticks, "
                        f"widths {widths} ticks exact")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_servo_fifo(dut):
    """Widths changed through the FIFO while the pulses run: echo, clamp, bad channel, a
    command split over several transfers; every pulse is the old or the new width,
    never a mix, and the new one from the channel's next slot."""
    b = Bench(dut)
    await b.start()
    slot = 4000
    await start(b, servo_settings(nch=2, nslot=4, slot=slot, minw=500, maxw=3000, widths=[1000, 2000]), harts=1)
    rec = Recorder(dut.uo_out)
    await wait_us(700)
    log = []  # (clock when the echo is read, channel, width)
    for cmd, want_echo, split in (([0, *w16(1234)], [0, *w16(1234)], False),
                                  ([1, *w16(10)], [1, *w16(500)], False),
                                  ([1, *w16(65535)], [1, *w16(3000)], False),
                                  ([9, 1, 2], None, False),
                                  ([0, *w16(2999)], [0, *w16(2999)], True)):
        t_sent = clk_now()
        if split:
            await b.send(cmd[:1])          # one byte, two slots later the rest
            await wait_us(2 * slot * 2 * CLK_PS // 1_000_000)
            await b.send(cmd[1:])
        else:
            await b.send(cmd)
        if want_echo:
            echo = await b.recv(3)
            assert echo == want_echo, f"command {cmd}: echo {echo}, want {want_echo}"
            log.append((t_sent, clk_now(), cmd[0], r16(echo, 1)))
        else:
            await wait_us(2 * slot * 2 * CLK_PS // 1_000_000)
        await wait_us(2 * 4 * slot * 2 * CLK_PS // 1_000_000)
    rec.task.cancel()
    mem = await data_r(b, 0x00, 0x20)
    assert mem[ERR] == 1, f"ERR {mem[ERR]}"
    assert [r16(mem, WT), r16(mem, WT + 2)] == [2999, 3000], mem[WT:WT + 4]
    # every pulse: the width in force for its channel, which changes between the command
    # being sent and its echo being read
    for c, start_w in ((0, 1000), (1, 2000)):
        changes = [(t0, t1, w) for t0, t1, ch, w in log if ch == c]
        cur = start_w
        for t, w in rec.pulses(2 + c):
            w = whole(w) // TICK
            while changes and t > changes[0][1]:
                cur = changes.pop(0)[2]
            if changes and changes[0][0] <= t <= changes[0][1]:
                assert w in (cur, changes[0][2]), f"channel {c} pulse {w} ticks at {t}, want {cur} or {changes[0][2]}"
            else:
                assert w == cur, f"channel {c} pulse {w} ticks at {t}, want {cur}"
        assert cur == (2999 if c == 0 else 3000)
    # the slot grid is untouched by the updates
    p0 = rec.pulses(2)
    for (t0, _), (t1, _) in zip(p0, p0[1:]):
        assert whole(t1 - t0) == 4 * slot * TICK
    assert await late_flags(b) == (0, 0)
    cocotb.log.info(f"SERVO fifo: 4 commands applied with clamps, 1 dropped (ERR 1), split command "
                    f"applied, {len(p0)} pulses on channel 0 on the {4 * slot} tick frame")


# ---------------------------------------------------------------- PWM tests
def check_pwm(rec, bit, per, high, label):
    """Exact period and high time on one bit; high 0 or per: the level must not change."""
    e = rec.edges(bit)
    if high == 0 or high == per:
        assert len(e) == 1 or all(lv == e[-1][1] for _, lv in e[1:]), f"{label}: {e[:4]}"
        assert e[-1][1] == (1 if high else 0), f"{label}: level {e[-1][1]}"
        return 0
    rises = [t for t, lv in e[1:] if lv == 1]
    falls = [t for t, lv in e[1:] if lv == 0]
    assert len(rises) >= 3, f"{label}: {len(rises)} periods"
    for a, c in zip(rises, rises[1:]):
        assert whole(c - a) == per * TICK, f"{label}: period {whole(c - a)} clocks, want {per * TICK}"
    for r in rises:
        f = next((x for x in falls if x > r), None)
        if f is not None:
            assert whole(f - r) == high * TICK, f"{label}: high {whole(f - r)} clocks, want {high * TICK}"
    return len(rises)


def pwm_settings(per=None, duty=None, pmode=None):
    s = {}
    if per is not None:
        s[PERH], s[PERL] = w16(per)
    if duty is not None:
        s[DUTYH], s[DUTYL] = w16(duty)
    if pmode is not None:
        s[PMODE] = pmode
    return s


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_pwm_fan(dut):
    """Hart 1 alone, period 0 (25 kHz default) [FAN]: open drain, the line high only by
    the pull-up; high times from 0 % to 100 % with the clamps, the value used written
    back."""
    b = Bench(dut)
    await b.start()
    freq = 1e12 / (1000 * TICK * CLK_PS)
    assert freq == FAN_TARGET_HZ and FAN_MIN_HZ <= freq <= FAN_MAX_HZ
    for duty, used in ((500, 500), (250, 250), (0, 0), (1, DMIN), (DMIN, DMIN), (920, 920),
                       (921, 920), (999, 920), (1000, 1000), (0xFFFF, 1000)):
        await start(b, pwm_settings(duty=duty), harts=2)
        rp, roe = Recorder(dut.p0), Recorder(dut.uio_oe)
        await wait_us(200)
        rp.task.cancel()
        roe.task.cancel()
        mem = await data_r(b, 0x00, 0x20)
        assert r16(mem, PERH) == 1000 and r16(mem, DUTYH) == used, (r16(mem, PERH), r16(mem, DUTYH))
        n = check_pwm(rp, 0, 1000, used, f"duty {duty}")
        # open drain: P0 is driven only while it is low, and then low; high is the pull-up
        assert int(dut.uio_out.value) & 1 == 0
        eo = [(round(t), lv) for t, lv in roe.edges(0)[1:]]
        ep = [(round(t), 1 - lv) for t, lv in rp.edges(0)[1:]]
        assert eo == ep, f"duty {duty}: P0 enable {eo[:4]} does not follow the line {ep[:4]}"
        assert await late_flags(b) == (0, 0), f"duty {duty}: late"
        cocotb.log.info(f"PWM fan duty {duty}: high {used} of 1000 ticks ({used / 10:g} %), "
                        f"25 kHz exact, {n} periods, open drain")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_pwm_push_pull(dut):
    """Push-pull mode and other periods: the period limit of 128 ticks, a slow period."""
    b = Bench(dut)
    await b.start()
    for per, duty, per_used, used in ((200, 50, 200, 50), (100, 60, 128, 48), (40000, 30000, 40000, 30000)):
        await start(b, pwm_settings(per=per, duty=duty, pmode=1), harts=2)
        rp = Recorder(dut.p0)
        await wait_us(per_used * 4 * 40 // 1000 + 20)
        rp.task.cancel()
        mem = await data_r(b, 0x00, 0x20)
        assert (r16(mem, PERH), r16(mem, DUTYH)) == (per_used, used), (r16(mem, PERH), r16(mem, DUTYH))
        assert int(dut.uio_oe.value) & 1 == 1, "push-pull: P0 must stay driven"
        n = check_pwm(rp, 0, per_used, used, f"period {per}")
        assert await late_flags(b) == (0, 0)
        cocotb.log.info(f"PWM push-pull period {per} -> {per_used} ticks, high {duty} -> {used}: "
                        f"{n} periods exact")


# ---------------------------------------------------------------- both harts
@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_servo_and_fan(dut):
    """Both harts: servos and fan PWM at once; fan high times sent through the FIFO to hart
    0 reach hart 1 through the data memory; every PWM period is whole and its high time
    is one that was sent (clamped); the servo pulses stay exact."""
    b = Bench(dut)
    await b.start()
    s = servo_settings(nch=2, nslot=3, slot=3000, minw=500, maxw=2500, widths=[700, 2200])
    s.update(pwm_settings(per=1000, duty=300))
    await start(b, s, harts=3)
    rs, rp = Recorder(dut.uo_out), Recorder(dut.p0)
    await wait_us(300)
    sent = [300]
    for v, used in ((600, 600), (0, 0), (1000, 1000), (5, DMIN), (990, 920), (450, 450)):
        await b.send([6, *w16(v)])
        assert await b.recv(3) == [6, *w16(v)]
        sent.append(used)
        await wait_us(150)
    await b.send([1, *w16(1500)])
    assert await b.recv(3) == [1, *w16(1500)]
    await wait_us(800)
    rs.task.cancel()
    rp.task.cancel()
    mem = await data_r(b, 0x00, 0x20)
    assert r16(mem, DUTYH) == 450 and mem[MSEQ] % 2 == 0, (r16(mem, DUTYH), mem[MSEQ])
    # PWM: rising edges on the 1000-tick grid (constant phases have none), high times sent
    e = rp.edges(0)
    rises = [t for t, lv in e[1:] if lv == 1]
    falls = [t for t, lv in e[1:] if lv == 0]
    for a, c in zip(rises, rises[1:]):
        assert whole(c - a) % (1000 * TICK) == 0, f"rise {whole(c - a)} clocks after the last"
    highs = []
    for r in rises:
        f = next((x for x in falls if x > r), None)
        if f is not None:
            h = whole(f - r) // TICK
            if h >= 1000:  # high for whole periods (1000 sent), then a shorter one
                assert h % 1000 in sent, f"high {h} ticks"
                continue
            highs.append(h)
            assert h in sent, f"high {h} ticks was never sent ({sent})"
    order = [h for i, h in enumerate(highs) if i == 0 or h != highs[i - 1]]
    want = [h for h in sent if 0 < h < 1000]
    assert order == want, f"high times in order {order}, want {want}"
    # servos: channel 1 changes once, at a pulse boundary
    p1 = [whole(w) // TICK for _, w in rs.pulses(3)]
    assert p1[0] == 2200 and p1[-1] == 1500 and set(p1) == {2200, 1500}, p1
    assert all(whole(w) == 700 * TICK for _, w in rs.pulses(2))
    p0 = rs.pulses(2)
    for (t0, _), (t1, _) in zip(p0, p0[1:]):
        assert whole(t1 - t0) == 3 * 3000 * TICK
    assert await late_flags(b) == (0, 0)
    cocotb.log.info(f"SERVO+PWM: fan high times {order} ticks in the order sent, constant phases for 0 "
                    f"and 1000, servo pulses exact, both late flags clear")
