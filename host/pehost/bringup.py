# 칩이 돌아온 첫날의 bring-up 순서(ID, 실행 제어, 메모리 시험, 핀 loopback, 캡처, UART/SPI/I2C 자기 검사)를 단계마다 PASS/FAIL 로 내는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""First-day bring-up of the Four-Hart Protocol Emulator.

    from pehost.bringup import Bringup
    Bringup(Chip(pins)).run()

Every step uses only what the RTL of this repository has: the host SPI commands of
docs/architecture.md and firmware loaded through them. No step needs a jumper: the
protocol firmware is assembled so that the chip reads back its own pins (UART RX on the
TX pin, SPI MISO on the MOSI pin, an I2C controller on hart 0 and a target on hart 1 on
the same two pins). Nothing here depends on the clock frequency; every time is counted in
project clocks.

A step returns a message or raises Fail(message, hint); run() prints one line per step
and goes on to the next step, except that a dead host link (step "id") skips the rest.

A pin layer that is wired to only some of the chip's pins says so in UI_MASK, UO_MASK and
UIO_MASK (pins.py). A step whose lines are all missing is reported as SKIP; a step that
can check some of its lines passes or fails on those and lists the checks it left out in
a "skip:" line under its result.
"""
from .chip import (CHIP_ID, CHIP_ID1, PROG_WORDS, RUN_HART2, RUN_HART3, HostTimeout, hexs,
                   image_words, pin_edges, uart_decode)
from .images import IMAGES

STEPS = ("board", "id", "ctrl", "progmem", "core1", "datamem", "framebuf", "fifo", "gpio",
         "uio_out", "uio_in", "capture", "capmem", "uart", "spi", "i2c")

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"

WALK = (0xFF, 0x00, 0x55, 0xAA,
        0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80,
        0xFE, 0xFD, 0xFB, 0xF7, 0xEF, 0xDF, 0xBF, 0x7F)


class Fail(Exception):
    def __init__(self, message, hint=""):
        Exception.__init__(self, message)
        self.message = message
        self.hint = hint


class Skip(Exception):
    """A step that cannot run on this pin layer (the lines it needs are not wired)."""

    def __init__(self, message):
        Exception.__init__(self, message)
        self.message = message


def bits(mask, prefix=""):
    return ",".join(prefix + str(i) for i in range(8) if (mask >> i) & 1) or "none"


def word_pattern(kind, i):
    """Program memory test words. 0, 1: every address its own word (and its inverse), so a
    wrong address shows; 2, 3: checkerboard and its inverse. (i << 6) ^ i differs from the
    word of any other address below 1024 in at least two bits (the lowest and the highest
    bit of the address difference land on two different bits), so a single stuck data bit
    is never mistaken for an address fault; (i << 7) lost bit 16 from word 512 on."""
    if kind < 2:
        w = ((i << 6) ^ i ^ 0x5A5A) & 0xFFFF
    else:
        w = 0xAAAA if i & 1 else 0x5555
    return w ^ (0xFFFF if kind & 1 else 0)


def byte_pattern(kind, i):
    if kind < 2:
        b = (i * 37 + 11) & 0xFF
    else:
        b = 0xAA if i & 1 else 0x55
    return b ^ (0xFF if kind & 1 else 0)


def describe_diff(wrote, read, fmt):
    """Diagnosis of a memory compare: how many differ, the first, the bits involved, and
    whether the read data is the written data of other addresses."""
    bad = [i for i in range(len(wrote)) if wrote[i] != read[i]]
    if not bad:
        return ""
    err = 0
    for i in bad:
        err |= wrote[i] ^ read[i]
    i = bad[0]
    msg = "%d of %d differ, first at %d: wrote %s read %s, bits in error %s" % (
        len(bad), len(wrote), i, fmt % wrote[i], fmt % read[i], fmt % err)
    index = {}
    for k in range(len(wrote)):
        index[wrote[k]] = k
    moved = [(k, index[read[k]]) for k in bad if read[k] in index]
    if len(moved) == len(bad) and len(index) == len(wrote):
        msg += "; every wrong value is the data of another address (%d reads as %d): address fault" % moved[0]
    elif all(read[k] == read[bad[0]] for k in bad) and len(bad) > 1:
        msg += "; all wrong values are %s" % (fmt % read[bad[0]])
    return msg


class Bringup:
    def __init__(self, chip, images=None, out=print, i2c_ticks=250):
        self.chip = chip
        self.images = images or IMAGES
        self.out = out
        self.i2c_ticks = i2c_ticks  # SCL low and high phase in ticks of 2 clocks
        self.results = []
        self.skipped = []  # (step, check left out because its lines are not wired)
        self.rev = False   # RTL revision (STATUS byte 11), None without one; False: not read yet

    # ------------------------------------------------------------------ runner
    def run(self, steps=None):
        """Run the steps in order. Returns True when none failed."""
        self.results = []
        self.skipped = []
        dead = False
        for name in steps or STEPS:
            if dead:
                self._note(name, SKIP, "host link not working (step id failed)", "")
                continue
            try:
                msg = getattr(self, "step_" + name)()
                if msg is None:
                    self._note(name, SKIP, "not available on this pin layer", "")
                else:
                    self._note(name, PASS, msg, "")
            except Skip as e:
                self._note(name, SKIP, e.message, "")
            except Fail as e:
                self._note(name, FAIL, e.message, e.hint)
                dead = dead or name == "id"
            except HostTimeout as e:
                self._note(name, FAIL, "timeout: %s" % e,
                           "the firmware did not answer: see the earlier steps (program memory, FIFO)")
            except Exception as e:  # a bug here must not stop the remaining steps
                self._note(name, FAIL, "%s: %s" % (type(e).__name__, e), "")
        self._idle()
        n = [sum(1 for r in self.results if r[1] == s) for s in (PASS, FAIL, SKIP)]
        part = ""
        if self.skipped:
            part = "; %d check(s) inside other steps skipped (lines not wired)" % len(self.skipped)
        self.out("bring-up: %d PASS, %d FAIL, %d SKIP%s" % (n[0], n[1], n[2], part))
        return n[1] == 0

    def _note(self, name, status, msg, hint):
        self.results.append((name, status, msg, hint))
        self.out("[%s] %-9s %s" % (status, name, msg))
        if hint:
            self.out("       hint: %s" % hint)
        for step, text in self.skipped:
            if step == name:
                self.out("       skip: %s" % text)

    def _skip(self, name, text):
        """A check inside step `name` that is left out because its lines are not wired."""
        self.skipped.append((name, text))

    def failed(self):
        return [r[0] for r in self.results if r[1] == FAIL]

    def _idle(self):
        """Leave the chip stopped with every pin released."""
        try:
            c = self.chip
            c.p.uio_drive(0, 0)
            c.cap_stop()
            c.stop()
            c.soft_reset()
            c.set_gpi(0)
        except Exception:
            pass

    def _boot(self, name, data=None, harts=None):
        """Load an image and check that the program memory took it."""
        c = self.chip
        img = self.images[name]
        c.cap_stop()
        c.p.uio_drive(0, 0)
        c.load_image(img, data, 0)
        bad = c.verify(image_words(img))
        if bad >= 0:
            raise Fail("image %s did not read back at word %d" % (name, bad),
                       "program memory fault: see step progmem")
        c.run(img["harts"] if harts is None else harts)
        return img

    # ------------------------------------------------------------------ steps
    def step_board(self):
        """The pin layer's own check that it drives ui[7:0] (None: it has none)."""
        check = getattr(self.chip.p, "selfcheck", None)
        if check is None:
            return None
        problems = check()
        if problems:
            raise Fail("; ".join(problems),
                       getattr(self.chip.p, "SELFCHECK_HINT",
                               "ui pins the board does not drive: input DIP switches on, or the "
                               "demo board is not in ASIC_RP_CONTROL mode"))
        return getattr(self.chip.p, "SELFCHECK_PASS", "the board drives ui[7:0] and reads them back")

    def step_id(self):
        c = self.chip
        c.hard_reset()
        idle = c.p.uo()
        raw = c.status_raw(32)
        first, again = raw[:16], raw[16:]
        if all(b == 0x00 for b in raw):
            raise Fail("STATUS reads 00 in all 32 bytes",
                       "MISO (uo[0]) never high: project not selected by the mux, no clock, "
                       "rst_n held low, or SCK/CS_N/MOSI not reaching ui[0]/ui[1]/ui[2]")
        if all(b == 0xFF for b in raw):
            raise Fail("STATUS reads ff in all 32 bytes", "MISO (uo[0]) stuck high or floating")
        if first[5] != CHIP_ID:
            where = [i for i in range(16) if first[i] == CHIP_ID]
            hint = "ID 0x50 expected at byte 5"
            if where:
                hint += ", found at byte(s) %s: bytes shifted, SCK edges lost or doubled" % where
            raise Fail("chip ID byte is 0x%02x, STATUS %s" % (first[5], hexs(first)), hint)
        if first[12:16] != [CHIP_ID] * 4:
            raise Fail("STATUS bytes 12 to 15 are %s, expected 50 x4" % hexs(first[12:16]),
                       "an older RTL repeats after 8 bytes; this library expects the 16-byte STATUS")
        if again != first:
            raise Fail("STATUS does not repeat after 16 bytes: %s then %s" % (hexs(first), hexs(again)),
                       "bit errors on the host link")
        st = c.status()
        problems = []
        if st.raw[0] != 0:
            problems.append("flags 0x%02x (halted/run/busy/lock/capture not 0)" % st.raw[0])
        if st.pc0 or st.pc1:
            problems.append("pc0 %d pc1 %d" % (st.pc0, st.pc1))
        if st.in_count or st.out_count or st.late0 or st.late1:
            problems.append("FIFO/late byte 0x%02x" % st.raw[3])
        if st.steal or st.wdrop:
            problems.append("steal %d, dropped write %d (byte 6 0x%02x)" % (st.steal, st.wdrop, st.raw[6]))
        if st.cap_count or st.cap_triggered or st.cap_trigger_index:
            problems.append("capture bytes %s" % hexs(st.raw[7:11]))
        if idle & 0x03:
            problems.append("uo[1:0] = %d with CS_N high (MISO and data-ready should be 0)" % (idle & 3))
        if problems:
            raise Fail("ID 0x50 but the state after reset is not the reset state: " + "; ".join(problems),
                       "rst_n may not reach the chip")
        self.rev = st.rtl_rev
        rev = ("RTL revision 0x%02x" % st.rtl_rev if st.rtl_rev is not None
               else "this RTL has no revision byte")
        return "chip ID 0x50, reset state, STATUS %s (%s)" % (hexs(first[:11]), rev)

    def step_ctrl(self):
        """Run bits, START1 above word 255, halt, soft reset."""
        c = self.chip
        img = self._boot("ctrl")
        got = sorted(c.fifo_read(2))
        if got != [0x5A, 0xA5]:
            raise Fail("harts sent %s, expected 5a and a5" % hexs(got),
                       "one hart did not run: run bits or START1")
        st = c.status()
        h1 = img["hart1"]
        if st.halted != 3 or st.run != 3:
            raise Fail("halted=%d run=%d, expected 3 and 3" % (st.halted, st.run))
        if not (2 <= st.pc0 <= 3 and h1 + 2 <= st.pc1 <= h1 + 3):
            raise Fail("pc0=%d pc1=%d, expected the halt at word 2 and at word %d" % (st.pc0, st.pc1, h1 + 2),
                       "pc1 below 256 means bit 8 of START1 or of the STATUS pc was lost")
        pcs = (st.pc0, st.pc1)
        c.stop()
        st = c.status()
        if st.run != 0:
            raise Fail("run bits read %d after CTRL 0" % st.run)
        c.soft_reset()
        st = c.status()
        if st.halted or st.pc0 != 0 or st.pc1 != h1 or st.out_count:
            raise Fail("after soft reset: halted=%d pc0=%d pc1=%d out=%d, expected 0, 0, %d, 0"
                       % (st.halted, st.pc0, st.pc1, st.out_count, h1))
        return "both harts ran and halted (pc0=%d, pc1=%d), stop and soft reset read back" % pcs

    def _two_cores(self):
        """True on an RTL with the revision byte (branch int5b on): two cores with 1024 program
        words each. An RTL without it (the hardened int3, older FPGA bits) has one core of 512."""
        if self.rev is False:
            self.rev = self.chip.status().rtl_rev
        return self.rev is not None

    def step_progmem(self):
        """The program SRAMs through PROG_W and PROG_R, four patterns: 1024 x 16 of each core
        (u_prog, u_prog1), core 1 holding the inverse of core 0's pattern so that a write to
        the wrong core shows; 512 words of core 0 on an RTL without the revision byte."""
        c = self.chip
        c.stop()
        two = self._two_cores()
        n = PROG_WORDS if two else 512
        cores = (0, 1) if two else (0,)
        for kind in range(4):
            wrote = {}
            for core in cores:
                wrote[core] = [word_pattern(kind ^ core, i) for i in range(n)]
                c.prog_write(wrote[core], core=core)
            for core in cores:
                diff = describe_diff(wrote[core], c.prog_read(n, core=core), "0x%04x")
                if diff:
                    raise Fail("core %d, pattern %d: %s" % (core, kind, diff),
                               "SRAM macro %s (or its power): no firmware can run on core %d with "
                               "this fault" % (("u_prog", "u_prog1")[core], core))
                if kind == 0:
                    # a read that starts below 256 and runs into the upper half
                    got = c.prog_read(12, 250, core=core)
                    if got != wrote[core][250:262]:
                        raise Fail("core %d: PROG_R from word 250 gave %s"
                                   % (core, " ".join("%04x" % w for w in got)),
                                   "the address does not carry from word 255 to 256")
        if not two:
            self._skip("progmem", "core 1 and words 512 to 1023: this RTL has no revision byte "
                                  "(one core of 512 words, before branch int5b)")
            return "512 words, 4 patterns (address, inverse, checkerboard, inverse) read back"
        return ("1024 words of each core, 4 patterns (address, inverse, checkerboard, inverse; "
                "core 1 the inverse of core 0) read back")

    def step_core1(self):
        """Core 1 (harts 2 and 3) and the program words above 511 on both cores: the image
        ctrl_far (hart 0 sends 5a, the second hart starts at word 0x2AA and sends a5) through
        PROG_W1, START3 and run bits 3 and 4, read with FIFO_R1 and STATUS2; then the same image
        on core 0 with START1. Bits 9 of START1, START3 and of the pcs in STATUS and STATUS2."""
        c = self.chip
        if not self._two_cores():
            raise Skip("this RTL has no revision byte: one core of 512 words (before branch int5b)")
        img = self.images["ctrl_far"]
        h1 = img["hart1"]
        words = image_words(img)
        c.cap_stop()
        c.p.uio_drive(0, 0)
        c.load_image(img, harts=0, core=1)
        bad = c.verify(words, core=1)
        if bad >= 0:
            raise Fail("image ctrl_far did not read back from core 1 at word %d" % bad,
                       "program memory of core 1 (u_prog1): see step progmem")
        c.run(RUN_HART2 | RUN_HART3)
        got = sorted(c.fifo_read(2, core=1))
        if got != [0x5A, 0xA5]:
            raise Fail("harts 2 and 3 sent %s, expected 5a and a5" % hexs(got),
                       "a hart of core 1 did not run: run bits 3 and 4, or START3 bits 9:8")
        st2, st = c.status2(), c.status()
        if st2.chip_id != CHIP_ID1:
            raise Fail("STATUS2 byte 5 is 0x%02x, expected 0x51" % st2.chip_id,
                       "command 0x05 not decoded: an RTL without core 1")
        if st2.halted != 3 or st2.run != 3:
            raise Fail("STATUS2 halted=%d run=%d, expected 3 and 3" % (st2.halted, st2.run))
        if not (2 <= st2.pc0 <= 3 and h1 + 2 <= st2.pc1 <= h1 + 3):
            raise Fail("pc2=%d pc3=%d, expected the halt at word 2 and at word %d" % (st2.pc0, st2.pc1, h1 + 2),
                       "pc3 below 512 means bit 9 of START3 or of the STATUS2 pc was lost")
        if st.run or st.halted or st.out_count:
            raise Fail("core 0 moved while only core 1 ran: STATUS halted=%d run=%d out=%d"
                       % (st.halted, st.run, st.out_count), "the core 1 commands reached core 0")
        pcs = (st2.pc0, st2.pc1)
        c.stop()
        c.soft_reset()
        st2 = c.status2()
        if st2.halted or st2.pc0 != 0 or st2.pc1 != h1:
            raise Fail("after soft reset: STATUS2 halted=%d pc2=%d pc3=%d, expected 0, 0, %d"
                       % (st2.halted, st2.pc0, st2.pc1, h1))
        c.load_image(img, harts=0)
        bad = c.verify(words)
        if bad >= 0:
            raise Fail("image ctrl_far did not read back from core 0 at word %d" % bad,
                       "program memory of core 0 above word 511: see step progmem")
        c.run(img["harts"])
        got = sorted(c.fifo_read(2))
        st = c.status()
        if got != [0x5A, 0xA5] or not (h1 + 2 <= st.pc1 <= h1 + 3):
            raise Fail("core 0 with hart 1 at word %d: sent %s, pc1=%d" % (h1, hexs(got), st.pc1),
                       "bit 9 of START1 or of the STATUS pc lost")
        c.stop()
        c.soft_reset()
        return ("harts 2 and 3 ran and halted (pc2=%d, pc3=%d), STATUS2 ID 0x51, core 0 untouched; "
                "hart 1 from word %d on core 0 too" % (pcs[0], pcs[1], h1))

    def step_datamem(self):
        """The 128-byte data memory through DATA_W and DATA_R."""
        c = self.chip
        c.stop()
        addrs = list(range(0x00, 0x20)) + list(range(0xA0, 0x100))
        for kind in range(4):
            wrote = [byte_pattern(kind, a) for a in addrs]
            c.data_write(0x00, wrote[:32])
            c.data_write(0xA0, wrote[32:])
            read = c.data_read(0x00, 32) + c.data_read(0xA0, 96)
            diff = describe_diff(wrote, read, "0x%02x")
            if diff:
                raise Fail("pattern %d: %s (index 0 to 31 = 0x00.., 32 to 127 = 0xA0..)" % (kind, diff))
        hole = c.data_read(0x20, 0x80)
        if any(hole):
            raise Fail("DATA_R of 0x20..0x9F is not 0: %s ..." % hexs(hole[:8]))
        return "128 bytes at 0x00..0x1F and 0xA0..0xFF, 4 patterns read back; 0x20..0x9F reads 0"

    def step_framebuf(self):
        """The 64 x 16 flip-flop memory (frame buffer, default capture) through FRAME_W and CAP_R."""
        c = self.chip
        c.stop()
        c.cap_stop()
        for kind in range(4):
            wrote = [byte_pattern(kind, i) for i in range(128)]
            c.frame_write(0, wrote)
            diff = describe_diff(wrote, c.frame_read(0, 128), "0x%02x")
            if diff:
                raise Fail("pattern %d: %s" % (kind, diff),
                           "FRAME_W is ignored while the capture is armed or a line unit owns the buffer")
        return "128 bytes, 4 patterns read back"

    def step_fifo(self):
        """Both FIFOs, their counts, the full flag and the data-ready pin uo[1]."""
        c = self.chip
        self._boot("echo", harts=0)
        c.xfer([0x20, 1, 2, 3, 4])
        st = c.status()
        if st.in_count != 4:
            raise Fail("input FIFO count %d after 4 bytes with the harts stopped" % st.in_count)
        c.xfer([0x20, 0x99])  # a fifth byte into the full FIFO is dropped
        if c.status().in_count != 4:
            raise Fail("input FIFO count changed on a write while full")
        if c.data_ready():
            raise Fail("uo[1] (data ready) high with an empty output FIFO")
        if c.xfer([0x21, 0])[1] != 0:
            raise Fail("FIFO_R of an empty output FIFO did not read 0")
        c.run(1)
        c.p.wait(200)
        st = c.status()
        if st.out_count != 4 or st.in_count != 0:
            raise Fail("after the echo ran: in=%d out=%d, expected 0 and 4" % (st.in_count, st.out_count),
                       "hart 0 did not run the echo loop")
        if not c.data_ready():
            raise Fail("uo[1] (data ready) low with 4 bytes waiting", "uo[1] not connected")
        got = c.fifo_read(4)
        if got != [1, 2, 3, 4]:
            raise Fail("echo gave %s, expected 01 02 03 04" % hexs(got))
        if c.data_ready():
            raise Fail("uo[1] (data ready) still high after the FIFO was read")
        data = [0x00, 0xFF, 0x55, 0xAA, 0x80, 0x01, 0x7E, 0x81]
        c.fifo_write(data)
        got = c.fifo_read(len(data))
        if got != data:
            raise Fail("echo gave %s, expected %s" % (hexs(got), hexs(data)))
        # A byte that reaches the output FIFO in the middle of a FIFO_R transfer: the byte
        # being shifted then was loaded as 0 (empty), so the chip must send the new byte in
        # the next byte of the transfer and pop it only after that.
        self._boot("late")
        c.set_gpi(0)
        c.fifo_write([0x5C])
        got = c.xfer([0x21, 0, 0, 0, 0, 0, 0], (3, 1))[1:]
        c.set_gpi(0)
        left = c.fifo_drain()
        if got != [0, 0, 0, 0x5C, 0, 0] or left:
            raise Fail("a byte that arrived during FIFO_R: the transfer read %s, then the FIFO held %s; "
                       "expected 00 00 00 5c 00 00 and nothing" % (hexs(got), hexs(left) or "nothing"),
                       "the byte was popped without being sent, or sent twice")
        return ("4 deep, a 5th byte dropped, 12 bytes echoed in order, data-ready pin follows, "
                "a byte arriving during FIFO_R is delivered once")

    def step_gpio(self):
        """ui[7:3] to the firmware (gpi) and the firmware to uo[7:2] (gpo)."""
        c = self.chip
        in_mask = (c.p.UI_MASK >> 3) & 0x1F
        out_mask = (c.p.UO_MASK >> 2) & 0x3F
        if not in_mask and not out_mask:
            raise Skip("ui[7:3] and uo[7:2] are not wired on this pin layer")
        self._boot("gpio")
        ins = (0x00, 0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x0A, 0x15, 0x1E, 0x1D, 0x1B)
        outs = (0x3F, 0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x2A, 0x15, 0x3E, 0x1F)
        bad_in = bad_out = 0
        for g, v in zip(ins, outs):
            c.set_gpi(g)
            c.fifo_write([v])
            bad_in |= (c.fifo_read(1)[0] ^ g) & in_mask
            bad_out |= (c.gpo() ^ v) & out_mask
        c.set_gpi(0)
        if bad_in or bad_out:
            raise Fail("gpi bits in error: %s (ui[3+n]); gpo bits in error: %s (uo[2+n])"
                       % (bits(bad_in), bits(bad_out)),
                       "a pin stuck or not connected; uo[6], uo[7] carry SpaceWire only while LINE_CFG[7:5] selects it")
        if in_mask == 0x1F and out_mask == 0x3F:
            return "5 inputs and 6 outputs, %d patterns" % len(ins)
        if in_mask != 0x1F:
            self._skip("gpio", "gpi %s (ui[3+n]) not wired" % bits(0x1F & ~in_mask))
        if out_mask != 0x3F:
            self._skip("gpio", "gpo %s (uo[2+n]) not wired" % bits(0x3F & ~out_mask))
        return "wired lines only: gpi %s and gpo %s, %d patterns" % (bits(in_mask), bits(out_mask), len(ins))

    def step_uio_out(self):
        """The chip drives P0 to P7 push-pull; the host reads the lines, the chip its pads."""
        c = self.chip
        self._boot("pins")
        lines = c.p.UIO_MASK
        bad_line = bad_chip = 0
        for v in WALK:
            c.fifo_write([v, 0xFF])
            seen = c.fifo_read(1)[0]
            bad_line |= (c.p.uio() ^ v) & lines
            bad_chip |= seen ^ v
        c.fifo_write([0, 0])
        c.fifo_read(1)
        if bad_line or bad_chip:
            raise Fail("lines the host reads wrong: %s; pads the chip reads back wrong: %s"
                       % (bits(bad_line, "P"), bits(bad_chip, "P")),
                       "host wrong, chip right: board wiring of uio; both wrong: the pad does not drive")
        if lines == 0xFF:
            return "8 pins, %d patterns, seen by the host and read back by the chip" % len(WALK)
        self._skip("uio_out", "the host's own read of %s (not wired)" % bits(0xFF & ~lines, "P"))
        return "8 pins, %d patterns, read back by the chip%s" % (
            len(WALK), "; %s also seen by the host" % bits(lines, "P") if lines else "")

    def step_uio_in(self):
        """The host drives P0 to P7; the chip reads them."""
        c = self.chip
        lines = c.p.UIO_MASK
        if not lines:
            raise Skip("the protocol lines are not wired to the host on this pin layer")
        self._boot("pins")
        c.fifo_write([0, 0])  # the chip releases every pin before the host drives
        c.fifo_read(1)
        bad = 0
        try:
            for v in WALK:
                c.p.uio_drive(lines, v)
                c.p.wait(10)
                c.fifo_write([0, 0])
                bad |= (c.fifo_read(1)[0] ^ v) & lines
        finally:
            c.p.uio_drive(0, 0)
        if bad:
            raise Fail("pins the chip reads wrong: %s" % bits(bad, "P"), "uio input path or board wiring")
        if lines == 0xFF:
            return "8 pins, %d patterns" % len(WALK)
        self._skip("uio_in", "%s not wired" % bits(0xFF & ~lines, "P"))
        return "wired lines only: %s, %d patterns" % (bits(lines, "P"), len(WALK))

    def _capture_count(self, name, deep):
        """Fill the capture memory with the counter firmware and compare every entry."""
        c = self.chip
        img = self._boot(name)
        n = 512 if deep else 32
        c.cap_cfg(0xFF, 0, deep)
        c.cap_arm()
        st = c.status()
        if st.cap_state != 1:
            raise Fail("capture state %d after CAP_ARM, expected 1 (armed)" % st.cap_state)
        c.fifo_write([1])
        st = c.cap_wait()
        if st.cap_count != n or st.cap_deep != (1 if deep else 0):
            raise Fail("capture stopped with %d entries, deep=%d; expected %d" % (st.cap_count, st.cap_deep, n))
        got = c.cap_read_deep(n) if deep else c.cap_read(n)
        dt = img["loop_clocks"] - 1
        want = [((img["start"] + (k + 1) * img["step"]) & 0xFF, dt if k else 0) for k in range(n)]
        diff = describe_diff([(w[0] << 8) | w[1] for w in want], [(g[0] << 8) | g[1] for g in got], "0x%04x")
        if deep and not diff:
            # a read that starts at another entry and runs over the end: 504..511, 0..7
            tail = c.cap_read_deep(16, 504)
            if tail != want[504:] + want[:8]:
                diff = "read from entry 504 gave %s" % " ".join("%02x%02x" % e for e in tail)
        c.stop()
        c.soft_reset()
        if diff:
            raise Fail("%s: %s (entry = pins << 8 | dt)" % (name, diff),
                       "deep: SRAM macro u_capmem; default: the flip-flop memory or the capture timing")
        return n

    def step_capture(self):
        """Default capture: 32 entries of a known pin sequence."""
        n = self._capture_count("count_up", False)
        return "%d entries, pins and dt as driven" % n

    def step_capmem(self):
        """Deep capture: all 512 words of the second SRAM, counting up and down."""
        n = self._capture_count("count_up", True)
        self._capture_count("count_down", True)
        return ("%d entries twice (pins counting up, then down), every entry as driven, "
                "also read from entry 504 over the end" % n)

    def step_uart(self):
        """firmware/uart.pe with RX on the TX pin: bytes out of hart 0 come back through
        hart 1, and the capture shows the frame on P0 with exact bit times."""
        c = self.chip
        img = self._boot("uart_loop")
        bit = img["bit_clocks"]
        data = [0x55, 0xA3, 0x00, 0xFF, 0x80, 0x01]
        got = []
        for b in data:
            c.fifo_write([b])
            got += c.fifo_read(1)
        if got != data:
            raise Fail("sent %s, received %s" % (hexs(data), hexs(got)),
                       "the pad does not read its own output, or the bit timing is off")
        c.cap_cfg(1 << img["pin"], 0, False)
        c.cap_arm()
        c.fifo_write([0xA3])
        c.fifo_read(1)
        c.p.wait(2 * bit)
        c.cap_stop()
        st = c.status()
        edges = pin_edges(c.cap_read(min(st.cap_count, 32)), img["pin"], 1)
        frames, errors = uart_decode(edges, bit)
        off = [t for t, _ in edges if t % bit]
        if frames != [0xA3] or errors or off:
            raise Fail("capture of 0xa3 on P%d decodes to %s, %d framing errors, edges %s"
                       % (img["pin"], hexs(frames), errors, edges),
                       "edges off the %d-clock grid: firmware timing or capture" % bit)
        late = c.late()
        if late != (0, 0):
            raise Fail("late flags %d %d" % late, "a twait came after its period had ended")
        return ("%d bytes looped back; captured frame decodes to a3 with every edge on the %d-clock bit grid"
                % (len(data), bit))

    def step_spi(self):
        """firmware/spi_master.pe with MISO on the MOSI pin."""
        c = self.chip
        img = self._boot("spi_loop")
        data = [0xA5, 0x3C, 0x81]
        c.fifo_write([len(data)] + data)
        got = c.fifo_read(len(data))
        if got != data:
            raise Fail("sent %s, received %s" % (hexs(data), hexs(got)))
        sck, cs = img["sck"], img["cs"]
        # Deep capture: the trigger is the CS fall, which comes as soon as the length byte
        # arrives; the data byte follows one host byte later, and every 256 clocks of that
        # wait write a filler. 32 entries hold the 18 changes only while the wait stays
        # at 14 fillers (a wait under 3,840 clocks, 77 us at 50 MHz); a busy host passed that
        # once in 10,240 soak rounds and lost the CS rise. 512 entries hold 494 fillers.
        c.cap_cfg((1 << sck) | (1 << cs), 0, True)
        c.cap_arm()
        c.fifo_write([1, 0x96])
        got = c.fifo_read(1)
        c.p.wait(200)
        c.cap_stop()
        st = c.status()
        entries = c.cap_read_deep(min(st.cap_count, 512))
        cs_e = pin_edges(entries, cs, 1)
        rises = [t for t, lv in pin_edges(entries, sck, 0) if lv]
        gaps = [b - a for a, b in zip(rises, rises[1:])]
        ok = (got == [0x96] and [lv for _, lv in cs_e] == [0, 1] and len(rises) == 8
              and all(g == img["sck_clocks"] for g in gaps)
              and cs_e[0][0] < rises[0] and rises[-1] < cs_e[1][0])
        if not ok:
            raise Fail("one byte: reply %s, CS edges %s, %d SCK rises, SCK periods %s clocks (expected 8 rises of %d), "
                       "%d entries" % (hexs(got), cs_e, len(rises), gaps, img["sck_clocks"], st.cap_count))
        late = c.late()
        if late != (0, 0):
            raise Fail("late flags %d %d" % late, "a twait came after its period had ended")
        return "3 bytes looped back; captured byte has 8 SCK rises %d clocks apart inside CS low" % img["sck_clocks"]

    def step_i2c(self):
        """An I2C controller on hart 0 and a target on hart 1 on P0 (SCL) and P1 (SDA)."""
        c = self.chip
        img = self.images["i2c_pair"]
        pulled = c.p.pullups(0x03)
        t = self.i2c_ticks
        regs0 = [0x10 + i for i in range(16)]
        self._boot("i2c_pair", {
            0x00: [t >> 8, t & 0xFF, t >> 8, t & 0xFF, 0, 0],       # T_LOW, T_HIGH, default timeout
            img["s_addr"]: [img["addr"], 0, 1, 0, 200],              # address, no GC, stretch, step, tSU
            img["reg"]: regs0,
        })
        c.p.wait(400)
        hint = ("open-drain lines need pull-ups on P0 and P1%s"
                % ("" if pulled else " (this pin layer could not switch them on)"))

        def txn(addr, wdata, rlen):
            c.fifo_write([0x01, addr, len(wdata), rlen] + list(wdata))
            r = c.fifo_read(rlen + 1, 4000)
            return r[:-1], r[-1]

        wr = [0x11, 0x22, 0x33, 0x44]
        data, st = txn(img["addr"], [2] + wr, 0)
        if st != 0xA0:
            raise Fail("write to 0x%02x: status 0x%02x, expected 0xa0" % (img["addr"], st), hint)
        regs = c.data_read(img["reg"], 16)
        if regs[2:6] != wr or regs[:2] != regs0[:2] or regs[6:] != regs0[6:]:
            raise Fail("target registers after the write: %s" % hexs(regs), hint)
        data, st = txn(img["addr"], [2], 4)
        if st != 0xA0 or data != wr:
            raise Fail("read back %s with status 0x%02x, expected %s and 0xa0" % (hexs(data), st, hexs(wr)), hint)
        data, st = txn(0x33, [0], 0)
        if st != 0xA1:
            raise Fail("address 0x33 (nobody): status 0x%02x, expected 0xa1 (address NACK)" % st,
                       "SDA reads low when released")
        c.p.pullups(0)
        return ("write, repeated-START read and an address NACK between the two harts, SCL phases of %d ticks"
                % t)
