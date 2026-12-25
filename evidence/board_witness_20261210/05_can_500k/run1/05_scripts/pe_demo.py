# ZCU104 PS에서 시연 비트의 AXI 레지스터(0xA0000000)로 칩 host SPI를 조종하는 pehost 백엔드와 시연 명령
"""Run on the ZCU104 (PYNQ, Python 3.6) as root, next to a copy of host/pehost.

    sudo python3 pe_demo.py id                 platform ID and chip STATUS
    sudo python3 pe_demo.py eth [count]        ETH_CFG link pulses + count UDP broadcasts
    sudo python3 pe_demo.py load <json> <name> load an image from images_demo.json
    sudo python3 pe_demo.py can <json> <secs> <kbps> [ID:HEX ...]
                                               CAN node on J55-2/4, send frames, print records
"""
import json
import mmap
import os
import struct
import subprocess

import numpy as np
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pehost.chip import Chip  # noqa: E402
from pehost.pins import Pins, UI_CS_N  # noqa: E402

BASE = 0xA0000000
R_CTRL, R_SPI, R_STAT, R_ID, R_TICK, R_PADS = 0x00, 0x04, 0x08, 0x0C, 0x10, 0x18
PADS_LOOP = 0x10000
PADS_SPI = 0x20000   # SPI demonstration: chip P2 (SCK) on J55 pad 7, P3 (CS) on pad 4
PADS_PRESET = 0xF00000  # wrapper bit (scratch, BENCH 3): pin layer preset in PADS[23:20]
PADS_SPIS = 0x40000  # SPI device demonstration: J55 pad 7 (SCK) to chip P2, pad 4 (CS) to P3
CTRL_RUN, CTRL_CAN, CTRL_CS_N, CTRL_DETACH = 0x001, 0x002, 0x100, 0x200
ID_VALUE = 0x50E0DE01


class Mmio:
    def __init__(self, base=BASE, size=0x1000):
        self.fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        self.mm = mmap.mmap(self.fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=base)

        # One 32-bit load or store per access: struct.pack_into stores byte by byte, which
        # reached the AXI block as separate narrow writes (CTRL glitched to 0 in the ILA).
        self.w = np.frombuffer(self.mm, dtype=np.uint32)

    def rd(self, off):
        return int(self.w[off >> 2])

    def wr(self, off, value):
        self.w[off >> 2] = value & 0xFFFFFFFF


class DemoPins(Pins):
    """The AXI block holds rst_n, CS_N and gpi; SCK and MOSI come from its SPI engine."""

    UI_MASK = 0x7F   # ui[7] is the Ethernet RXD pad, not the host's
    UIO_MASK = 0x03  # P0, P1 on J55

    def __init__(self, io):
        self.io = io
        self.ctrl = io.rd(R_CTRL) | CTRL_CS_N

    def _ctrl(self, value):
        self.ctrl = value
        self.io.wr(R_CTRL, value)

    def clock(self, hz):
        pass

    def reset(self, active):
        self._ctrl((self.ctrl & ~CTRL_RUN) if active else (self.ctrl | CTRL_RUN))

    def ui(self, value):
        c = self.ctrl & ~(CTRL_CS_N | 0x3C)
        c |= CTRL_CS_N if value & UI_CS_N else 0
        c |= ((value >> 3) & 0x0F) << 2
        self._ctrl(c)

    def uo(self):
        return self.io.rd(R_STAT) & 0xFF

    def uio(self):
        return (self.io.rd(R_STAT) >> 8) & 0xFF

    def uio_drive(self, oe, value):
        # P2..P7 are modelled pads (wired AND with the chip, pulled up); P0 and P1 too in
        # loop mode, otherwise they are J55 pads this layer does not drive
        keep = self.io.rd(R_PADS) & (PADS_LOOP | PADS_SPI | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, keep | ((oe & 0xFF) << 8) | (value & 0xFF))

    def pullups(self, mask):
        # every modelled pad is pulled up; P0 and P1 are modelled only in loop mode
        return self.UIO_MASK == 0xFF or not mask & 0x03

    def loop(self, on):
        """Model P0 and P1 inside too (J55-2/4/5/7 released): every uio line is then
        wired for the bring-up."""
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_SPI | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_LOOP if on else 0))
        self.UIO_MASK = 0xFF if on else 0x03

    def spi_out(self, on):
        """SPI demonstration: also bring chip P2 (SCK) out on J55 pad 7 and P3 (CS) on
        pad 4, next to P0 (MOSI) and P1 (MISO) on pads 2 and 3. Not with CAN routing."""
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_LOOP | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_SPI if on else 0))

    def spi_slave(self, on):
        """SPI device demonstration: J55 pad 7 (the master's SCK) to chip P2 and pad 4 (its
        CS) to P3, both inputs only, with P0 (MOSI in) and P1 (MISO out) on pads 2 and 3.
        Not with CAN routing, loop mode or USB detach."""
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_LOOP | PADS_SPI | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_SPIS if on else 0))

    def wait(self, clocks):
        t = self.io.rd(R_TICK)
        while (self.io.rd(R_TICK) - t) & 0xFFFFFFFF < clocks:
            pass

    def preset(self, n):
        """Pin layer preset of the wrapper bit (0 = the demo layer as before)."""
        v = self.io.rd(R_PADS) & ~PADS_PRESET
        self.io.wr(R_PADS, v | ((n & 0xF) << 20))

    def usb_detach(self, on):
        self._ctrl((self.ctrl | CTRL_DETACH) if on else (self.ctrl & ~CTRL_DETACH))

    def route_can(self, on):
        self._ctrl((self.ctrl | CTRL_CAN) if on else (self.ctrl & ~CTRL_CAN))


class DemoChip(Chip):
    """Chip with xfer done by the hardware SPI engine (one byte per register write)."""

    def xfer(self, data, gpi_at=None):
        p, io = self.p, self.p.io
        p._ctrl(p.ctrl & ~CTRL_CS_N)
        rx = []
        for k, byte in enumerate(data):
            if gpi_at is not None and gpi_at[0] == k:
                p._ctrl((p.ctrl & ~0x3C) | ((gpi_at[1] & 0x0F) << 2))
            # A read can overtake the posted write in the interconnect, so the result is
            # taken only after at least one byte time (128 clocks) has passed on TICK.
            t0 = io.rd(R_TICK)
            io.wr(R_SPI, byte & 0xFF)
            while True:
                v = io.rd(R_SPI)
                if not v & 0x100 and (io.rd(R_TICK) - t0) & 0xFFFFFFFF > 200:
                    break
            rx.append(v & 0xFF)
        p._ctrl(p.ctrl | CTRL_CS_N)
        self.xfers += 1
        return rx


def open_chip(release=True):
    io = Mmio()
    ident = io.rd(R_ID)
    if ident != ID_VALUE:
        raise SystemExit("AXI ID 0x%08X, want 0x%08X: is the demo bit loaded?" % (ident, ID_VALUE))
    pins = DemoPins(io)
    if os.environ.get("PE_PRESET"):             # wrapper bit: choose the pin layer first
        pins.preset(int(os.environ["PE_PRESET"]))
    chip = DemoChip(pins)
    if release:
        chip.hard_reset(50)
    return chip


def udp_broadcast(payload, src_mac=(0x02, 0, 0, 0, 0, 0x01), src_ip=(192, 168, 50, 2), port=9999):
    """A UDP datagram to 255.255.255.255:port as an Ethernet frame without FCS."""
    udp_len = 8 + len(payload)
    ip_len = 20 + udp_len
    ip = [0x45, 0, ip_len >> 8, ip_len & 0xFF, 0, 0, 0x40, 0, 64, 17, 0, 0] + list(src_ip) + [255, 255, 255, 255]
    s = sum((ip[i] << 8) | ip[i + 1] for i in range(0, 20, 2))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    s = ~s & 0xFFFF
    ip[10], ip[11] = s >> 8, s & 0xFF
    udp = [port >> 8, port & 0xFF, port >> 8, port & 0xFF, udp_len >> 8, udp_len & 0xFF, 0, 0] + list(payload)
    frame = [0xFF] * 6 + list(src_mac) + [0x08, 0x00] + ip + udp
    while len(frame) < 60:
        frame.append(0)
    if len(frame) % 2:
        frame.append(0)
    return frame


def cmd_id():
    chip = open_chip()
    io = chip.p.io
    print("AXI ID 0x%08X CTRL 0x%08X STAT 0x%08X" % (io.rd(R_ID), io.rd(R_CTRL), io.rd(R_STAT)))
    raw = chip.status_raw(16)
    print("STATUS", " ".join("%02x" % b for b in raw))
    print("chip id 0x%02X (want 0x50)" % raw[5])


def cmd_eth(count=20, gap=0.5):
    chip = open_chip()
    chip.stop()
    chip.xfer([0x43, 0x00])          # cancel the receiver so ETH_W/ETH_TX are accepted
    chip.eth_cfg(0x07)               # TD pins, link pulses, chip FCS
    time.sleep(1.0)                  # link pulses only, so the NIC can see a link first
    for n in range(count):
        frame = udp_broadcast(list(b"PE chip 10BASE-T #%04d" % n))
        chip.frame_write(0, frame)
        chip.eth_tx(len(frame))
        print("sent %d bytes #%d" % (len(frame), n), flush=True)
        time.sleep(gap)


def cmd_load(path, name):
    with open(path) as f:
        img = json.load(f)[name]
    chip = open_chip()
    chip.load(img["words"], img.get("hart1", 0), {int(k): v for k, v in img.get("data", {}).items()}, img.get("harts", 1))
    print("loaded", name, len(img["words"]), "words")
    print("STATUS", " ".join("%02x" % b for b in chip.status_raw(16)))


# ---------------------------------------------------------------- USB low-speed device
# Host side of firmware/usb_dev.pe (docs/usb_ls.md, "Host software"): answers the
# standard requests of enumeration from the data memory state bytes.
U_HOLD, U_ADDR, U_STAT, U_IN, U_INP, U_OUT = 0x0D, 0x17, 0x19, 0x1A, 0x1B, 0x1C
NAK, STALL, DATA0, DATA1 = 0x5A, 0x1E, 0xC3, 0x4B
REC = (0x20, 0x30)   # two IN records in the frame buffer (ld/st addresses), used in turn

DEV_DESC = [18, 1, 0x10, 0x01, 0, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 1, 2, 0, 1]
CFG_DESC = [9, 2, 18, 0, 1, 1, 0, 0xC0, 0,          # self-powered (VBUS is not wired)
            9, 4, 0, 0, 0, 0xFF, 0, 0, 0]           # one vendor interface, no endpoints


def _str_desc(text):
    b = [2 + 2 * len(text), 3]
    for ch in text:
        b += [ord(ch), 0]
    return b


STRINGS = {0: [4, 3, 0x09, 0x04], 1: _str_desc("Jane Street PE"), 2: _str_desc("PE chip USB LS demo")}


class UsbDev:
    def __init__(self, chip, log):
        self.c, self.log = chip, log
        self.rec = 0

    def poke(self, addr, value, tries=200):
        self.c.xfer([0x20, addr, value])
        for _ in range(tries):
            if self.c.data_read(addr, 1)[0] == value:
                return True
        self.log("poke %02x=%02x not applied" % (addr, value))
        return False

    def arm_in(self, data, pid):
        """One IN packet (0 to 8 bytes) with pid; returns after the host ACKed it."""
        p = REC[self.rec]
        self.rec ^= 1
        rec = [len(data)] + list(data)
        if len(rec) % 2:
            rec.append(0)
        self.c.frame_write((p - 0x20) // 2, rec)
        self.poke(U_INP, p)
        self.poke(U_IN, pid)
        t = time.time()
        while time.time() - t < 2.0:
            if self.c.data_read(U_IN, 1)[0] == NAK:
                return True
            st = self.c.data_read(U_STAT, 1)[0]
            if st & 0x88:   # a new SETUP or a bus reset ends this transfer
                return False
        self.log("IN not taken in 2 s")
        return False

    def control_read(self, data, wlength):
        data = data[:wlength]
        self.poke(U_OUT, DATA1)             # status stage (zero-length OUT)
        pid = DATA1
        for i in range(0, len(data), 8):
            if not self.arm_in(data[i:i + 8], pid):
                return False
            pid = DATA0 if pid == DATA1 else DATA1
        if len(data) % 8 == 0 and len(data) < wlength:
            self.arm_in([], pid)
        return True

    def status_in(self):
        return self.arm_in([], DATA1)

    def run(self, seconds=600):
        c = self.c
        configured = False
        t_end = time.time() + seconds
        while time.time() < t_end:
            st = c.data_read(U_STAT, 1)[0]
            if st & 0x80:
                self.log("bus reset")
                self.poke(U_STAT, 0)
                continue
            if not st & 0x08:
                time.sleep(0.0005)
                continue
            if c.data_read(U_OUT, 1)[0] != NAK:
                continue
            req = c.data_read(U_HOLD, 8)
            self.poke(U_STAT, 0)
            rt, r = req[0], req[1]
            wval = req[2] | (req[3] << 8)
            wlen = req[6] | (req[7] << 8)
            self.log("SETUP %s" % " ".join("%02x" % b for b in req))
            if rt == 0x80 and r == 6:
                kind, idx = wval >> 8, wval & 0xFF
                desc = {1: DEV_DESC, 2: CFG_DESC}.get(kind) if kind != 3 else STRINGS.get(idx)
                if desc is None:
                    self.poke(U_IN, STALL)
                    self.poke(U_OUT, STALL)
                    self.log("  descriptor %d/%d: STALL" % (kind, idx))
                else:
                    ok = self.control_read(desc, wlen)
                    self.log("  descriptor %d/%d %d bytes %s" % (kind, idx, min(len(desc), wlen), "ok" if ok else "cut"))
            elif rt == 0x00 and r == 5:
                if self.status_in():
                    self.poke(U_ADDR, (wval & 0x7F) * 2)
                    self.log("  address %d" % (wval & 0x7F))
            elif rt == 0x00 and r == 9:
                if self.status_in():
                    configured = wval != 0
                    self.log("  configuration %d: CONFIGURED" % wval)
            elif rt == 0x80 and r == 0:
                self.control_read([0x01, 0x00], wlen)
            else:
                self.poke(U_IN, STALL)
                self.poke(U_OUT, STALL)
                self.log("  unsupported request: STALL")
        return configured


def cmd_usb(path, seconds=600):
    with open(path) as f:
        img = json.load(f)["usb_dev"]
    chip = open_chip()
    chip.p.route_can(False)
    chip.p.usb_detach(True)            # SE0 while the firmware loads: the host sees a disconnect
    init = {0x17: [0, 0, 0, NAK, REC[0], NAK, NAK, REC[1], NAK]}
    chip.load(img["words"], 0, init, 1)
    print("usb_dev loaded, STATUS", " ".join("%02x" % b for b in chip.status_raw(16)), flush=True)
    time.sleep(0.5)
    chip.p.usb_detach(False)           # release: the D- pull-up shows a low-speed device again
    t0 = time.time()
    dev = UsbDev(chip, lambda m: print("%8.3f %s" % (time.time() - t0, m), flush=True))
    print("RESULT configured=%s" % dev.run(seconds), flush=True)


# ---------------------------------------------------------------- CAN 2.0A/2.0B node
# Host side of firmware/can_gen.pe (docs/can.md): settings in data memory, one transmit
# request at a time on the input FIFO, 18-byte records on the output FIFO.
CAN_RATES = {125: (200, 150, 25), 250: (100, 75, 16), 500: (50, 38, 6)}   # BIT, SP, SJW in 40 ns ticks
CAN_REC = 18
CAN_STATUS = {0x01: "rx ok", 0x81: "tx acked", 0x21: "lost arbitration", 0x02: "stuff error",
              0x03: "crc error", 0x04: "form error", 0x85: "bit error", 0x86: "ack error"}


def can_settings(bit, sp, sjw):
    """The 26-byte settings of firmware/can_gen.pe since d5d2341 (2026-11-18, transmit
    readback at the sample point): TS1, WIN, RST, TT1 = SP - 3, BIT, filter (accept all),
    TXREQ = 0, 19..23 = 0, TT2 = BIT - SP - 8 (docs/can.md, Settings)."""
    win = bit - sp + sjw - 4
    rst = bit - 7 - win
    img = []
    for v in (sp - 6, win, rst, sp - 3, bit):
        img += [v >> 8, v & 0xFF]
    img += [0] * 8 + [0] + [0] * 5
    tt2 = bit - sp - 8
    return img + [tt2 >> 8, tt2 & 0xFF]


def can_settings_19(bit, sp, sjw):
    """The 19-byte settings of can_gen.pe before d5d2341 (TT1 = RST - 2, no TT2), for images
    built from that firmware (fpga/zcu104_demo/logs/g6c_can_sp_20261118/images_g6c.json)."""
    win = bit - sp + sjw - 4
    rst = bit - 7 - win
    img = []
    for v in (sp - 6, win, rst, rst - 2, bit):
        img += [v >> 8, v & 0xFF]
    return img + [0] * 8 + [0]          # filter accepts all, TXREQ = 0


def can_fields(ident, data, ide):
    bits = [0]
    if ide:
        bits += [(ident >> (28 - i)) & 1 for i in range(11)] + [1, 1]
        bits += [(ident >> (17 - i)) & 1 for i in range(18)] + [0, 0, 0]
    else:
        bits += [(ident >> (10 - i)) & 1 for i in range(11)] + [0, 0, 0]
    bits += [(len(data) >> (3 - i)) & 1 for i in range(4)]
    for byte in data:
        bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    return bits


def can_request(ident, data, ide):
    bits = can_fields(ident, data, ide)
    bits += [0] * (-len(bits) % 8)
    body = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    return [len(body)] + body


def can_decode(rec):
    """Record -> (status, text): the frame fields of the record bits (docs/can.md)."""
    end, left, status = rec[0], rec[1], rec[2]
    full = end - 0x43
    bits = []
    for b in rec[3:3 + full]:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    if full < 15 and left < 8:
        k = 8 - left
        bits += [(rec[3 + full] >> (k - 1 - i)) & 1 for i in range(k)]
    v = lambda bs: int("".join(map(str, bs)), 2) if bs else 0  # noqa: E731
    text = "%d bits" % len(bits)
    if len(bits) >= 19:
        ide = bits[13]
        if ide and len(bits) >= 39:
            ident, rtr, hdr = (v(bits[1:12]) << 18) | v(bits[14:32]), bits[32], 39
        else:
            ident, rtr, hdr = v(bits[1:12]), bits[12], 19
        dlc = v(bits[hdr - 4:hdr])
        n = 0 if rtr else min(dlc, 8)
        data = [v(bits[hdr + 8 * j:hdr + 8 * j + 8]) for j in range(n) if hdr + 8 * j + 8 <= len(bits)]
        text = "%s id=0x%X%s dlc=%d data=%s" % ("ext" if ide else "std", ident, " rtr" if rtr else "",
                                                 dlc, " ".join("%02X" % d for d in data))
    return status, text


def cmd_can(path, seconds=30, kbps=125, tx=()):
    """Run can_gen at kbps, send the tx frames one after another (each after the previous
    was acknowledged) and print every record for `seconds`."""
    with open(path) as f:
        img = json.load(f)["can_gen"]
    chip = open_chip()
    chip.p.usb_detach(False)
    chip.p.route_can(True)
    sett = can_settings(*CAN_RATES[kbps])
    chip.load(img["words"], img["hart1"], {0: sett}, 3)
    back = chip.data_read(0, len(sett))
    print("can_gen loaded, %d kbit/s, settings %s" % (kbps, "ok" if list(back) == sett else "BAD %s" % back), flush=True)
    time.sleep(0.01)                     # bus integration: 11 recessive bits
    queue, buf, counts, t0, busy = list(tx), [], {}, time.time(), False
    while time.time() - t0 < seconds:
        if queue and not busy:
            ident, data, ide = queue.pop(0)
            chip.fifo_write(can_request(ident, data, ide))
            busy = True
            print("%8.3f TX request %s id=0x%X data=%s" % (time.time() - t0, "ext" if ide else "std",
                                                          ident, " ".join("%02X" % d for d in data)), flush=True)
        buf += chip.fifo_drain()
        while len(buf) >= CAN_REC:
            rec, buf = buf[:CAN_REC], buf[CAN_REC:]
            status, text = can_decode(rec)
            counts[status] = counts.get(status, 0) + 1
            if status == 0x81:
                busy = False
            print("%8.3f REC %02x %-16s %s" % (time.time() - t0, status, CAN_STATUS.get(status, "?"), text), flush=True)
    st = chip.data_read(19, 5)
    print("TEC %d bus-off %d REC %d STATE %d OVR %d" % tuple(st))
    print("RESULT " + " ".join("%02x:%d" % kv for kv in sorted(counts.items())), flush=True)
    chip.stop()


def cmd_bringup(steps=None):
    """The first-day bring-up of host/pehost/bringup.py on this platform's pin layer."""
    from pehost.bringup import Bringup
    chip = open_chip()
    chip.p.route_can(False)
    chip.p.usb_detach(False)
    chip.p.io.wr(R_PADS, 0)
    chip.p.loop(True)
    ok = Bringup(chip).run(steps)
    chip.p.loop(False)
    chip.p.io.wr(R_PADS, 0)
    print("RESULT bring-up %s" % ("PASS" if ok else "FAIL"), flush=True)


MB_WORDS = (1024, 512, 512, 1024, 512)
MB_OPS = {0: 10, 1: 22}                  # operations per word: March C-, March SS
MB_NAMES = ("core 0 program", "core 0 shared", "capture", "core 1 program", "core 1 shared")


def cmd_mbist():
    """SRAM self test (docs/mbist.md) on the five macros, March C- and March SS with the five
    data backgrounds; a pass is the result byte pattern and run length of test_mbist_chip."""
    chip = open_chip()
    chip.p.io.wr(R_PADS, 0)
    ok = True
    for mac in range(5):
        for alg in (0, 1):
            cfg = (alg << 4) | (1 << 3) | mac
            rx = chip.xfer([0x48, cfg, 0])
            if rx[2] != 0x80 | cfg:
                print("MBIST %s alg %d: not started, byte 0x%02X" % (MB_NAMES[mac], alg, rx[2]))
                ok = False
                continue
            t0 = time.time()
            while True:
                r = chip.xfer([0x49] + [0] * 12)[1:]
                if not r[0] & 0x80 or time.time() - t0 > 5:
                    break
            cycles = ((r[8] & 3) << 16) | (r[9] << 8) | r[10]
            want = 4 + MB_OPS[alg] * MB_WORDS[mac] * 5
            good = r[:8] == [0x40 | cfg, 0, 0, 0, 0, 0, 0, 0] and cycles == want and r[11] == 0x4D
            ok = ok and good
            print("MBIST %-15s %-8s %s: %d clocks (want %d), result %s" % (
                MB_NAMES[mac], ("March C-", "March SS")[alg], "PASS" if good else "FAIL",
                cycles, want, " ".join("%02x" % b for b in r)), flush=True)
    print("RESULT mbist %s" % ("PASS" if ok else "FAIL"), flush=True)


def cmd_spispeed(rounds=200):
    """Host SPI at clk/16, clk/8, clk/6 and clk/4 (CTRL[14:11] = half period - 1): STATUS
    and chip ID, then data memory write and read back with random bytes, counting errors."""
    import random
    chip = open_chip()
    rnd = random.Random(1)
    for half, name in ((7, "clk/16"), (3, "clk/8"), (2, "clk/6"), (1, "clk/4")):
        chip.p._ctrl((chip.p.ctrl & ~(0xF << 11)) | (half << 11))
        bad_id, bad_bytes, total = 0, 0, 0
        for _ in range(rounds):
            if chip.status_raw(6)[5] != 0x50:
                bad_id += 1
            data = [rnd.randrange(256) for _ in range(32)]
            chip.data_write(0xA0, data)
            back = chip.data_read(0xA0, 32)
            bad_bytes += sum(1 for a, b in zip(data, back) if a != b)
            total += 32
        print("SPI %-6s ID errors %d of %d, data bytes wrong %d of %d" % (name, bad_id, rounds, bad_bytes, total), flush=True)
    chip.p._ctrl(chip.p.ctrl & ~(0xF << 11))


def cmd_spdif(path, fs, seconds=2):
    """firmware/spdif_frac.pe (both harts on the tick generators) at fs: the host order of
    test_spdif.start(), then the late flags after `seconds` (P0 is captured by the ILA)."""
    with open(path) as f:
        img = json.load(f)[fs]
    chip = open_chip()
    chip.p.io.wr(R_PADS, 0)
    chip.p.loop(True)                      # P0 as a modelled pad; J55 released
    chip.xfer([0x01, 0])
    chip.xfer([0x10, 0] + [x for w in img["words"] for x in (w >> 8, w & 0xFF)])
    chip.xfer([0x12, 0x00] + img["mem"])
    chip.xfer([0x12, 0xA0] + img["cs"])
    chip.xfer([0x40, 0] + img["fb"])
    chip.xfer([0x02, img["hart1"]])
    chip.xfer([0x01, 4])
    chip.xfer([0x01, 3])
    print("spdif_frac running, fs %s, cell %.4f clocks" % (fs, img["cell"]), flush=True)
    time.sleep(seconds)
    s = chip.status_raw(4)[3]
    print("late flags hart0 %d hart1 %d, BLOCKS %d" % ((s >> 3) & 1, (s >> 7) & 1, chip.data_read(0x08, 1)[0]), flush=True)


def cmd_i2s(path, fs, seconds=2):
    """firmware/i2s_frac.pe, the transmitter on hart 0 (P0 SCK, P1 WS, P2 SD) with its SCK
    half period from the tick generator; the host order of test_i2s.start()."""
    with open(path) as f:
        img = json.load(f)[fs]
    chip = open_chip()
    chip.p.io.wr(R_PADS, 0)
    chip.p.loop(True)
    chip.xfer([0x01, 0])
    chip.xfer([0x10, 0] + [x for w in img["words"] for x in (w >> 8, w & 0xFF)])
    chip.xfer([0x12, 0x00] + img["low"])
    chip.xfer([0x40, 0] + img["fb"])
    chip.xfer([0x12, 0xA0] + img["dm"])
    chip.xfer([0x02, img["hart1"]])
    chip.xfer([0x01, 4])
    chip.xfer([0x01, 1])
    print("i2s_frac running, fs %s, SCK half %.4f clocks" % (fs, img["half"]), flush=True)
    time.sleep(seconds)
    s = chip.status_raw(4)[3]
    print("late flag hart0 %d" % ((s >> 3) & 1), flush=True)


def cmd_usbtx(path, fw, idx, seconds=20, period=0.05):
    """firmware/usb_ls.pe or usb_ls_h.pe on hart 0 (P0 D+, P1 D-): send test packet idx
    (images_usbtx.json, the packets of test_usb_tx_h) every period for `seconds`, so the
    ILA can trigger on one of them."""
    with open(path) as f:
        img = json.load(f)
    name, packet = img["cases"][int(idx)]
    chip = open_chip()
    chip.p.io.wr(R_PADS, 0)
    chip.p.loop(True)
    # idle bus = J: D+ held low (the host's pull-down), D- pulled up (the device's pull-up);
    # with both pads pulled up the firmware sees D+ high (K) and waits in its receiver
    chip.p.uio_drive(0x01, 0x00)
    chip.load(img[fw]["words"], img[fw]["hart1"], None, 1)
    print("%s loaded, packet %s: %s" % (fw, name, " ".join("%02X" % b for b in packet)), flush=True)
    # Python MMIO takes about 6 us per access and one USB byte 5.3 us, so the FIFO feeding
    # (docs/usb_ls.md, poll the FIFO count and burst the free slots at clk/8) runs in C
    out = subprocess.run(["./usb_feed", "3", str(seconds), str(period * 1000)]
                         + ["%02X" % b for b in packet], stdout=subprocess.PIPE,
                         universal_newlines=True)
    print(out.stdout.strip(), "rc", out.returncode, flush=True)


def _can_arg(s):
    """ID:HEXDATA, ID above 0x7FF is extended, e.g. 123:11223344 or 1ABCDEF5:A0A1."""
    ident, _, hexdata = s.partition(":")
    ident = int(ident, 16)
    return ident, list(bytes.fromhex(hexdata)), 1 if ident > 0x7FF else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "id":
        cmd_id()
    elif a[0] == "eth":
        cmd_eth(int(a[1]) if len(a) > 1 else 20)
    elif a[0] == "load":
        cmd_load(a[1], a[2])
    elif a[0] == "usb":
        cmd_usb(a[1], int(a[2]) if len(a) > 2 else 600)
    elif a[0] == "i2s":
        cmd_i2s(a[1], a[2], float(a[3]) if len(a) > 3 else 2)
    elif a[0] == "usbtx":
        cmd_usbtx(a[1], a[2], a[3], float(a[4]) if len(a) > 4 else 20)
    elif a[0] == "spdif":
        cmd_spdif(a[1], a[2], float(a[3]) if len(a) > 3 else 2)
    elif a[0] == "spispeed":
        cmd_spispeed(int(a[1]) if len(a) > 1 else 200)
    elif a[0] == "mbist":
        cmd_mbist()
    elif a[0] == "bringup":
        cmd_bringup(a[1:] or None)
    elif a[0] == "can":
        cmd_can(a[1], int(a[2]), int(a[3]), [_can_arg(x) for x in a[4:]])
    else:
        raise SystemExit(__doc__)
