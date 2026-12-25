# 칩의 host SPI 명령(프로그램 적재, 실행 제어, STATUS, 메모리, FIFO, 캡처, 선로 장치 설정)을 핀 계층 위에서 그대로 내는 라이브러리
# SPDX-License-Identifier: Apache-2.0
"""Host interface of the Four-Hart Protocol Emulator, bit-banged through a pin layer.

The commands are those listed at the top of src/pe_hostif.v and in
docs/architecture.md (Host SPI). SPI mode 0, MSB first, CS_N on ui[1], SCK on ui[0], MOSI
on ui[2], MISO on uo[0].

Two cores since branch int5: core 0 runs harts 0 and 1, core 1 harts 2 and 3, each with a
program memory of 1024 words, a data memory and two host FIFOs of its own. The memory and
FIFO methods and load() take core=0 or core=1 (commands 0x10 to 0x13, 0x20, 0x21 or their
core 1 forms 0x14 to 0x17, 0x22, 0x23); STATUS (0x03) holds the hart fields of core 0 and
STATUS2 (0x05) those of core 1 in the same places.

Runs on MicroPython (the demo board's RP2040/RP2350) and on CPython.
"""
from .pins import UI_SCK, UI_CS_N, UI_MOSI, UO_MISO, UO_READY

CHIP_ID = 0x50
CHIP_ID1 = 0x51      # STATUS2 byte 5 (core 1)
NO_REVISION = 0x50   # STATUS byte 11 of an RTL from before the revision byte
PROG_WORDS = 1024    # per core (512 before branch int5)
FIFO_DEPTH = 4

CMD_CTRL = 0x01
CMD_START1 = 0x02
CMD_STATUS = 0x03
CMD_START3 = 0x04
CMD_STATUS2 = 0x05
CMD_PROG_W = 0x10
CMD_PROG_R = 0x11
CMD_DATA_W = 0x12
CMD_DATA_R = 0x13
CMD_FIFO_W = 0x20
CMD_FIFO_R = 0x21
CMD_CAP_CFG = 0x30
CMD_CAP_ARM = 0x31
CMD_CAP_R = 0x32
CMD_CAP_STOP = 0x33
CMD_PEL_R = 0x34
CMD_FRAME_W = 0x40
CMD_FRAME_TX = 0x41
CMD_LINE_CFG = 0x42
CMD_RX_ARM = 0x43
CMD_RX_STATUS = 0x44
CMD_RX_MATCH = 0x45
# Earlier names of 0x40..0x45 (before 4e), the same codes.
CMD_ETH_W, CMD_ETH_TX, CMD_ETH_CFG = CMD_FRAME_W, CMD_FRAME_TX, CMD_LINE_CFG
CMD_ETH_RXC, CMD_ETH_RXS, CMD_ETH_MAC = CMD_RX_ARM, CMD_RX_STATUS, CMD_RX_MATCH
# The core 1 form of each memory and FIFO command.
CORE1_CMD = {CMD_PROG_W: 0x14, CMD_PROG_R: 0x15, CMD_DATA_W: 0x16, CMD_DATA_R: 0x17,
             CMD_FIFO_W: 0x22, CMD_FIFO_R: 0x23}

RUN_HART0 = 1
RUN_HART1 = 2
CTRL_SOFT_RESET = 4
RUN_HART2 = 8
RUN_HART3 = 16
RUN_MASK = RUN_HART0 | RUN_HART1 | RUN_HART2 | RUN_HART3


class HostTimeout(Exception):
    pass


class Status:
    """The 16 STATUS bytes, decoded (docs/architecture.md, command 0x03). The 16 bytes of
    STATUS2 (0x05) decode the same way: halted, run, pc0, pc1, late0, late1, in_count and
    out_count are then those of harts 2 and 3 (core 1), and chip_id is 0x51."""

    def __init__(self, raw):
        self.raw = list(raw)
        r = self.raw + [0] * (16 - len(self.raw))
        self.halted = (r[0] >> 6) & 3
        self.run = (r[0] >> 4) & 3
        self.tx_busy = (r[0] >> 3) & 1
        self.eth_busy = self.tx_busy   # earlier name (before 4e)
        self.pel_locked = (r[0] >> 2) & 1
        self.cap_state = r[0] & 3
        # byte 6 {0, 0, steal, wdrop, pc1[9], pc0[9], pc1[8], pc0[8]} (pc[9] since int5)
        self.pc0 = r[1] | ((r[6] & 1) << 8) | ((r[6] & 4) << 7)
        self.pc1 = r[2] | ((r[6] & 2) << 7) | ((r[6] & 8) << 6)
        self.late1 = (r[3] >> 7) & 1
        self.in_count = (r[3] >> 4) & 7
        self.late0 = (r[3] >> 3) & 1
        self.out_count = r[3] & 7
        self.pel_err = (r[4] >> 7) & 1
        self.chip_id = r[5]
        self.steal = (r[6] >> 5) & 1
        # A PROG_W or DATA_W write was dropped because a hart was running (sticky, cleared
        # by a soft reset; always 0 on an RTL without the revision byte).
        self.wdrop = (r[6] >> 4) & 1
        # RTL revision (byte 11), None on an RTL from before the byte or a short read.
        self.rtl_rev = r[11] if len(self.raw) > 11 and r[11] != NO_REVISION else None
        self.cap_triggered = (r[7] >> 7) & 1
        self.cap_deep = (r[7] >> 6) & 1
        self.cap_count = ((r[7] & 3) << 8) | r[8]
        self.cap_trigger_index = ((r[9] & 1) << 8) | r[10]

    def __repr__(self):
        return "Status(%s)" % " ".join("%02x" % b for b in self.raw)


class Chip:
    def __init__(self, pins):
        self.p = pins
        self._ui = UI_CS_N  # CS_N high, SCK low, MOSI low, gpi 0
        self.xfers = 0
        self._held = {0: [], 1: []}  # output FIFO bytes read by fifo_write, per core

    # ------------------------------------------------------------------ pins
    def _write_ui(self, value):
        self._ui = value & 0xFF
        self.p.ui(self._ui)

    def hard_reset(self, clocks=10):
        """rst_n low for `clocks` project clocks with the host link idle."""
        self._write_ui((self._ui & 0xF8) | UI_CS_N)
        self.p.reset(True)
        self.p.wait(clocks)
        self.p.reset(False)
        self.p.wait(clocks)

    def set_gpi(self, value):
        """The five general inputs ui[7:3] (`gpi` in firmware)."""
        self._write_ui((self._ui & 0x07) | ((value & 0x1F) << 3))

    def gpo(self):
        """The six general outputs uo[7:2] (`gpo` in firmware)."""
        return (self.p.uo() >> 2) & 0x3F

    def data_ready(self):
        """uo[1]: the output FIFO holds a byte for the host."""
        return 1 if self.p.uo() & UO_READY else 0

    def miso(self):
        return self.p.uo() & UO_MISO

    # ------------------------------------------------------------------ SPI
    def xfer(self, data, gpi_at=None):
        """One transaction: CS_N low, the bytes of `data` out, CS_N high. Returns the
        bytes read, one per byte sent. gpi_at = (k, value) sets the general inputs
        ui[7:3] to value just before byte k is clocked, inside the transaction.

        MISO is read before SCK rises. The chip loads the next byte into its shift
        register a few clocks after the 8th SCK rise, so a slow host that read after the
        rise would get the next byte's first bit in place of the last bit."""
        p = self.p
        ui = self._ui & ~(UI_CS_N | UI_SCK | UI_MOSI) & 0xFF
        p.ui(ui)
        rx = []
        for k in range(len(data)):
            byte = data[k]
            if gpi_at is not None and gpi_at[0] == k:
                ui = (ui & 0x07) | ((gpi_at[1] & 0x1F) << 3)
                p.ui(ui)
            value = 0
            for bit in (0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01):
                want = (ui & ~UI_MOSI) | (UI_MOSI if byte & bit else 0)
                if want != ui:
                    ui = want
                    p.ui(ui)
                value = (value << 1) | (p.uo() & UO_MISO)
                p.ui(ui | UI_SCK)
                p.ui(ui)
            rx.append(value)
        ui = (ui & ~UI_MOSI) | UI_CS_N
        self._ui = ui
        p.ui(ui)
        self.xfers += 1
        return rx

    # ------------------------------------------------------------------ control
    def ctrl(self, value):
        """CTRL: run bits of harts 0 and 1 (bits 0, 1) and 2 and 3 (bits 3, 4), soft reset
        of both cores (bit 2)."""
        self.xfer([CMD_CTRL, value & 0x1F])

    def stop(self):
        self.ctrl(0)

    def soft_reset(self):
        """Soft reset with both harts stopped (docs/architecture.md, Flags and state)."""
        self.ctrl(CTRL_SOFT_RESET)

    def run(self, harts=RUN_HART0):
        """Run bits for all four harts (RUN_HART0 to RUN_HART3); the others stop."""
        self.ctrl(harts & RUN_MASK)

    def start1(self, addr):
        """Hart 1 start address (0 to 1023), applied by the next soft reset."""
        self._start(CMD_START1, addr)

    def start3(self, addr):
        """Hart 3 start address (core 1), as start1."""
        self._start(CMD_START3, addr)

    def _start(self, cmd, addr):
        if not 0 <= addr < PROG_WORDS:
            raise ValueError("start address is 0 to %d" % (PROG_WORDS - 1))
        if addr > 255:
            self.xfer([cmd, addr >> 8, addr & 0xFF])
        else:
            self.xfer([cmd, addr])

    def status_raw(self, n=16, core=0):
        """STATUS (core 0) or STATUS2 (core 1) bytes."""
        return self.xfer([CMD_STATUS2 if core else CMD_STATUS] + [0] * n)[1:]

    def status(self):
        return Status(self.status_raw(16))

    def status2(self):
        """STATUS2: the hart fields of core 1 (harts 2 and 3 as pc0/pc1, late0/late1, ...)."""
        return Status(self.status_raw(16, core=1))

    def late(self, core=0):
        """Sticky late flags of the core's two harts (hart 0, hart 1 or hart 2, hart 3)."""
        s = self.status_raw(4, core)[3]
        return (s >> 3) & 1, (s >> 7) & 1

    # ------------------------------------------------------------------ memories
    @staticmethod
    def _cmd(cmd, core):
        if core not in (0, 1):
            raise ValueError("core is 0 or 1")
        return CORE1_CMD[cmd] if core else cmd

    def prog_write(self, words, addr=0, core=0):
        """PROG_W of the core. The start address is one byte (0 to 255); the auto increment
        goes on to word 1023, so a program of more than 256 words is written from 0.
        Written only while both harts of the core are stopped (a word is otherwise dropped,
        Status.wdrop)."""
        if not 0 <= addr <= 255:
            raise ValueError("PROG_W start address is 0 to 255")
        if addr + len(words) > PROG_WORDS:
            raise ValueError("PROG_W of %d words from %d runs past word %d" % (len(words), addr, PROG_WORDS - 1))
        data = [self._cmd(CMD_PROG_W, core), addr]
        for w in words:
            data.append((w >> 8) & 0xFF)
            data.append(w & 0xFF)
        self.xfer(data)

    def prog_read(self, n, addr=0, core=0):
        """PROG_R of the core: n words from addr (0 to 255). Only while both harts of the
        core are stopped."""
        if not 0 <= addr <= 255:
            raise ValueError("PROG_R start address is 0 to 255")
        rx = self.xfer([self._cmd(CMD_PROG_R, core), addr] + [0] * (2 * n))[2:]
        return [(rx[2 * i] << 8) | rx[2 * i + 1] for i in range(n)]

    def data_write(self, addr, data, core=0):
        """DATA_W at the ld/st addresses 0x00..0x1F and 0xA0..0xFF. Only while both harts
        of the core are stopped."""
        self.xfer([self._cmd(CMD_DATA_W, core), addr & 0xFF] + [b & 0xFF for b in data])

    def data_read(self, addr, n=1, core=0):
        return self.xfer([self._cmd(CMD_DATA_R, core), addr & 0xFF] + [0] * n)[2:]

    def frame_write(self, word, data):
        """FRAME_W: bytes into the frame buffer from word address `word` (0 to 63); frame
        byte 2k is the high byte of word k. An odd last byte is not written."""
        self.xfer([CMD_FRAME_W, word & 0x3F] + [b & 0xFF for b in data])

    def frame_read(self, word, nbytes):
        """CAP_R of the flip-flop memory (frame buffer, or capture entries in words 0 to
        31): nbytes bytes from word address `word`."""
        return self.xfer([CMD_CAP_R, word & 0x3F] + [0] * nbytes)[2:]

    # ------------------------------------------------------------------ program
    def load(self, words, hart1=0, data=None, harts=RUN_HART0, core=0):
        """Stop, write the program, set the start of the core's second hart (hart 1, or
        hart 3 on core 1), soft reset, write data memory settings ({address: [bytes]}), run.
        The order of test/fw_host.py load(). CTRL holds the run bits of both cores and the
        soft reset resets both, so `harts` (RUN_HART0 to RUN_HART3) is what runs afterwards
        on either core: to run both, load core 0 with harts=0, then core 1 with all the bits."""
        self.stop()
        self.prog_write(words, core=core)
        (self.start3 if core else self.start1)(hart1)
        self.soft_reset()
        if data:
            for addr in sorted(data):
                self.data_write(addr, data[addr], core=core)
        if harts:
            self.run(harts)

    def load_image(self, image, data=None, harts=None, core=0):
        """image: an entry of images.IMAGES ({"code": ..., "hart1": ..., "harts": ...}). The
        image's run bits are those of core 0 (harts 0 and 1); on core 1 the same harts of
        core 1 run (bits 3 and 4) unless `harts` says otherwise."""
        if harts is None:
            harts = image.get("harts", RUN_HART0)
            if core:
                harts = ((harts & RUN_HART0) and RUN_HART2) | ((harts & RUN_HART1) and RUN_HART3)
        self.load(image_words(image), image.get("hart1", 0), data, harts, core)

    def verify(self, words, core=0):
        """Read the program back (harts of the core stopped). Returns the first differing
        address, or -1 when the memory holds `words`."""
        got = self.prog_read(len(words), core=core)
        for i in range(len(words)):
            if got[i] != words[i]:
                return i
        return -1

    # ------------------------------------------------------------------ FIFOs
    def fifo_write(self, data, polls=2000, gap=200, core=0):
        """Bytes to the core, never more than the input FIFO has room for. While the input
        FIFO is full it reads the output FIFO and keeps the bytes for fifo_read and
        fifo_drain: a firmware that is writing to the host (can_gen.pe forwards an 18-byte
        record through the 4-byte output FIFO) takes no input until it has finished, so a
        host that only waited for room would wait for ever (board run of 2026-11-18,
        test/test_can_b500.py::test_b500_host_deadlock)."""
        data = list(data)
        i = 0
        while i < len(data):
            st = self.status_raw(4, core)[3]
            room = FIFO_DEPTH - ((st >> 4) & 7)
            if room > 0:
                self.xfer([self._cmd(CMD_FIFO_W, core)] + data[i:i + room])
                i += room
                continue
            if st & 7:
                self._held[core] += self.xfer([self._cmd(CMD_FIFO_R, core)] + [0] * (st & 7))[1:]
                continue
            polls -= 1
            if polls < 0:
                raise HostTimeout("input FIFO stays full (%d of %d bytes sent)" % (i, len(data)))
            self.p.wait(gap)
        return len(data)

    def fifo_read(self, n, polls=2000, gap=200, core=0):
        """n bytes from the core (first those fifo_write kept); raises HostTimeout with
        what came."""
        got, self._held[core] = self._held[core][:n], self._held[core][n:]
        while len(got) < n:
            count = self.status_raw(4, core)[3] & 7
            if count:
                take = min(count, n - len(got))
                got += self.xfer([self._cmd(CMD_FIFO_R, core)] + [0] * take)[1:]
                continue
            polls -= 1
            if polls < 0:
                raise HostTimeout("got %d of %d bytes from the core: %s"
                                  % (len(got), n, hexs(got)))
            self.p.wait(gap)
        return got

    def fifo_drain(self, core=0):
        """Whatever the output FIFO holds now, after the bytes fifo_write kept."""
        got, self._held[core] = self._held[core], []
        count = self.status_raw(4, core)[3] & 7
        return got + (self.xfer([self._cmd(CMD_FIFO_R, core)] + [0] * count)[1:] if count else [])

    # ------------------------------------------------------------------ capture
    def cap_cfg(self, mask, prescale=0, deep=False, pre=0, trigger=None):
        """CAP_CFG. trigger = (tmask, tval, edge byte) or None (docs/capture.md)."""
        data = [CMD_CAP_CFG, mask & 0xFF,
                ((pre & 7) << 5) | (0x10 if deep else 0) | (prescale & 0x0F)]
        if trigger is not None:
            data += [trigger[0] & 0xFF, trigger[1] & 0xFF, trigger[2] & 0x1F]
        self.xfer(data)

    def cap_arm(self):
        self.xfer([CMD_CAP_ARM])

    def cap_stop(self):
        self.xfer([CMD_CAP_STOP])

    def cap_wait(self, polls=2000, gap=200):
        """Poll until the capture has stopped by itself (memory full). Returns the
        Status; raises HostTimeout if it is still armed or recording."""
        while True:
            st = self.status()
            if st.cap_state == 0:
                return st
            polls -= 1
            if polls < 0:
                raise HostTimeout("capture still in state %d with %d entries"
                                  % (st.cap_state, st.cap_count))
            self.p.wait(gap)

    def cap_read(self, n, start=0):
        """n default-mode entries as (pins, dt) from entry `start` (0 to 31)."""
        rx = self.frame_read(start, 2 * n)
        return [(rx[2 * i], rx[2 * i + 1]) for i in range(n)]

    def cap_read_deep(self, n, start=0):
        """n deep-mode entries as (pins, dt) from entry `start` (0 = the oldest kept)."""
        rx = self.xfer([CMD_CAP_R, 0x80 | ((start >> 8) & 1), start & 0xFF] + [0] * (2 * n))[3:]
        return [(rx[2 * i], rx[2 * i + 1]) for i in range(n)]

    # ------------------------------------------------------------------ launcher, line units
    def pel_period(self):
        """Launcher period estimate in clocks (integer part mod 256, plus fraction)."""
        rx = self.xfer([CMD_PEL_R, 0, 0])
        return rx[1] + rx[2] / 256.0

    def line_cfg(self, bits):
        """Bits 7:5 the line unit (3: SpaceWire); bits 4:0 are reserved and written 0."""
        self.xfer([CMD_LINE_CFG, bits & 0xE0])

    def rx_match(self, mac):
        """Reserved: the chip takes the bytes and keeps none (the address rule of a Protocol Block
        program, firmware/rmii_pb.pe or eth_pb.pe, takes the address through DATA_W instead)."""
        self.xfer([CMD_RX_MATCH] + [b & 0xFF for b in mac])

    def frame_tx(self, length):
        self.xfer([CMD_FRAME_TX, length & 0xFF])

    def rx_arm(self, arm=True):
        self.xfer([CMD_RX_ARM, 1 if arm else 0])

    def rx_status(self):
        """(receiving, done, fcs ok, length)."""
        rx = self.xfer([CMD_RX_STATUS, 0, 0])
        return (rx[1] >> 7) & 1, (rx[1] >> 6) & 1, (rx[1] >> 5) & 1, ((rx[1] & 7) << 8) | rx[2]

    # Earlier method names (before 4e).
    eth_cfg, eth_mac, eth_tx = line_cfg, rx_match, frame_tx
    eth_rx_arm, eth_rx_status = rx_arm, rx_status


# ---------------------------------------------------------------------- helpers
def image_words(image):
    """The 16-bit words of an images.IMAGES entry."""
    code = image["code"]
    return [(code[i] << 8) | code[i + 1] for i in range(0, len(code), 2)]


def patch_image(images, name, word, value):
    """A copy of the image table with one word of one image replaced (control runs)."""
    out = dict(images)
    img = dict(out[name])
    code = bytearray(img["code"])
    code[2 * word], code[2 * word + 1] = (value >> 8) & 0xFF, value & 0xFF
    img["code"] = bytes(code)
    out[name] = img
    return out


def hexs(data):
    return " ".join("%02x" % b for b in data)


def entry_times(entries, prescale=0):
    """(clock, pins) of capture entries; the first entry is clock 0 and each later one is
    dt x 2^prescale + 1 clocks after the one before (docs/capture.md)."""
    out, t = [], 0
    for i, (pins, dt) in enumerate(entries):
        if i:
            t += (dt << prescale) + 1
        out.append((t, pins))
    return out


def pin_edges(entries, pin, idle, prescale=0):
    """(clock, level) of the changes of one pin; fillers and other pins' entries drop
    out. `idle` is the level before the first entry."""
    out, last = [], idle
    for t, pins in entry_times(entries, prescale):
        lv = (pins >> pin) & 1
        if lv != last:
            out.append((t, lv))
            last = lv
    return out


def uart_decode(edges, bit_clocks, end=None):
    """8N1 bytes from the edges of a line that idles high, sampled in the middle of each
    bit. Returns (bytes, framing errors). `end`: last clock known (for the stop bit of the
    last frame); None takes the line as idle after the last edge."""
    def level(t):
        lv = 1
        for c, v in edges:
            if c > t:
                break
            lv = v
        return lv

    out, errors, i = [], 0, 0
    while i < len(edges):
        t0, lv = edges[i]
        if lv != 0:
            i += 1
            continue
        value = 0
        for k in range(8):
            value |= level(t0 + bit_clocks * (k + 1) + bit_clocks // 2) << k
        stop_t = t0 + bit_clocks * 9 + bit_clocks // 2
        if end is not None and stop_t > end:
            break
        if level(stop_t) != 1:
            errors += 1
        out.append(value)
        while i < len(edges) and edges[i][0] <= stop_t:
            i += 1
    return out, errors
