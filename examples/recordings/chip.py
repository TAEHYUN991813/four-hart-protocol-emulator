# 녹음을 시뮬레이션 속 칩의 핀에 원래 시각대로 틀고, 저장소의 프로그램이 읽은 것을 항목의 목록으로 바꾸는 모듈
# SPDX-License-Identifier: Apache-2.0
"""What the chip reads in a recording: {wire or bus: [(item, seconds since sample 0)]}. RULE.md says what an item is.

The programs are the files of firmware/ as they are. The host loads them, writes the settings that their headers name into the data
memory, starts them and reads what they report. Times are in ps on the pipe to the simulation."""
import os
import subprocess
import sys

from recording import BUILD, HERE

REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))
from peasm import assemble  # noqa: E402

TICK = 40e-9
PROGRAM = {"uart": "uart_gen", "dmx512": "uart_gen", "i2c": "i2c_sniff", "ir_nec": "nec_rx", "ir_rc5": "rc5", "ir_rc6": "rc6",
           "can": "can_gen", "qi": "qi", "i2s": "i2s", "wiegand": "wiegand", "ps2": "ps2_host", "rc": "ook", "graycode": "abz"}


class Chip:
    """One simulated chip, one recording."""

    def __init__(self, rec):
        self.rec, self.harts = rec, 0
        self.p = subprocess.Popen([os.path.join(BUILD, "play")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.host(0x01, 0)

    def ask(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        r = self.p.stdout.readline().strip()
        if r.startswith("error") or self.p.poll() is not None:
            raise RuntimeError("bench: " + r)
        return r

    def host(self, *b):
        """One SPI transaction of the host."""
        return [int(x, 16) for x in self.ask("X " + " ".join(f"{x:x}" for x in b)).split()]

    def load(self, harts, data=None, core=0, defines=None):
        """Program and settings of a core. harts: bit 0 runs the first hart, bit 1 the second; data: {address: bytes}."""
        with open(os.path.join(REPO, "firmware", PROGRAM[self.rec.cls] + ".pe"), encoding="utf-8") as f:
            words, labels = assemble(f.read(), defines)
        self.host([0x10, 0x14][core], 0, *[b for w in words for b in (w >> 8, w & 255)])
        if harts & 2:
            self.host([0x02, 0x04][core], labels["hart1"] >> 8, labels["hart1"] & 255)
        for a, d in (data or {}).items():
            self.host([0x12, 0x16][core], a, *d)
        self.harts |= harts << 3 * core

    def play(self, pins):
        """Sample 0 comes in 1 ms; until then the wires rest at its levels. pins: {pin of the chip: wire of the recording}"""
        self.t0 = int(self.ask("T")) + 10 ** 9
        self.end = self.rec.samples / self.rec.rate
        self.ask(f"F {self.rec.changes_file()} {10 ** 12} {self.rec.rate} {self.t0} " + " ".join(f"{p}:{w}" for p, w in pins.items()))
        self.host(0x01, 4)
        self.host(0x01, self.harts)

    def read(self, address, n, core=0):
        """Bytes of the data memory."""
        return self.host([0x13, 0x17][core], address, *[0] * n)[2:]

    def queues(self, tail, poll=0):
        """Everything that the two cores report until `tail` seconds after the recording: ([(seconds, byte)], [...])."""
        q = [], []
        for x in self.ask(f"G {self.t0 + round((self.end + tail) * 1e12)} {poll}").split():
            t, core, b = x.split(":")
            q[int(core)].append(((int(t) - self.t0) * 1e-12, int(b, 16)))
        return q

    def watch(self, tail, step, address, n):
        """Looks at the data memory every `step` seconds; (seconds, bytes) whenever they have changed."""
        last, t = None, self.t0
        while t < self.t0 + round((self.end + tail) * 1e12):
            t += round(step * 1e12)
            self.ask(f"R {t}")
            if self.read(address, n) != last:
                self.ask(f"R {int(self.ask('T')) + 200_000_000}")                # not in the middle of an update
                last = self.read(address, n)
                yield (int(self.ask("T")) - self.t0) * 1e-12, last

    def close(self):
        self.p.kill()
        self.p.communicate()


def uart(chip, rec, notes):
    baud, form = rec.settings.split()
    bit, pins, out = round(1 / int(baud) / TICK), {}, {}
    for core, role in enumerate(rec.wires):                # one core reads one wire
        chip.load(3, {0: [bit >> 8, bit & 255, int(form[0]), "noe".index(form[1]), 1, 0]}, core, {"RX": 1 + 2 * core, "TX": 2 * core})
        pins[1 + 2 * core] = rec.wires[role]
    chip.play(pins)
    q = chip.queues(12 / int(baud) + 2e-4, round(min(8 / int(baud), 1e-4) * 1e12) if len(pins) > 1 else 0)
    for core, role in enumerate(rec.wires):                # c, or FF FF for the character FF, or FF e c for an error
        out[role], i, got = [], 0, q[core]
        while i < len(got):
            b = [x for _, x in got[i:i + 3]]
            n = 1 if b[0] != 255 else 2 if b[1:2] == [255] else 3
            if len(b) < n:
                break
            item = f"{b[n - 1]:02x}" if n < 3 else "BRK" if b[1] == 4 else f"{b[2]:02x}" + " P" * (b[1] >> 1 & 1) + " F" * (b[1] & 1)
            out[role].append((item, got[i + n - 1][0]))
            i += n
        notes["dropped_" + role] = chip.read(7, 1, core)[0]
    return out


def i2c(chip, rec, notes):
    chip.load(3)
    chip.play({6: rec.wires["scl"], 7: rec.wires["sda"]})
    q = chip.queues(3e-4)[0]
    notes["dropped"] = chip.read(0x10, 1)[0]
    event = {1: "S", 2: "Sr", 3: "P"}                      # or a byte: address or data, acknowledged or not
    return {"bus": [(event.get(a) or "DA"[a >> 2 & 1] + f"{b:02x}" + "+-"[a & 1], t) for (_, a), (t, b) in zip(q[::2], q[1::2])]}


def infrared(chip, rec, notes):
    """The programs keep the last message and a counter of messages in the data memory."""
    chip.load(2, {0x10: [0] * 16})
    chip.play({2: rec.wires["ir"]})
    out, n, repeats, skipped = [], 0, 0, 0
    for t, v in chip.watch(0.03, 0.01, 0x18 if rec.cls == "ir_nec" else 0x10, 8 if rec.cls == "ir_nec" else 6):
        if v[0] != n:
            skipped += (v[0] - n) % 256 != 1
            out.append(({"ir_nec": " ".join(f"{b:02x}" for b in v[4:]), "ir_rc5": f"t{v[1] >> 5} a{v[1] & 31} c{v[2]}",
                         "ir_rc6": f"t{min(v[3], 1)} a{v[1]:02x} c{v[2]:02x}"}[rec.cls], t))
        if rec.cls == "ir_nec" and v[1] != repeats:
            skipped += (v[1] - repeats) % 256 != 1
            out.append(("repeat", t))
        n, repeats, notes["broken"] = v[0], v[1], v[{"ir_nec": 2, "ir_rc5": 3, "ir_rc6": 4}[rec.cls]]
        if rec.cls == "ir_rc6":
            notes["other_mode"] = v[5]
    notes["skipped"] = skipped
    return {"ir": out}


def can(chip, rec, notes):
    bit = round(1 / int(rec.settings) / TICK)              # docs/can.md: sample point 75 %, resynchronisation up to 1/8 bit
    sp = round(bit * 0.75)
    win = bit - sp + round(bit * 0.125) - 4
    high_low = [b for v in (sp - 6, win, bit - 7 - win, sp - 3, bit, *[0] * 7, bit - sp - 8) for b in (v >> 8, v & 255)]
    chip.load(3, {0: high_low})
    chip.play({1: rec.wires["rx"]})
    q, out = chip.queues(1e-3)[0], []
    for i in range(0, len(q) - 17, 18):                    # a record of 18 bytes: length, kind, the bits of the frame
        b, t = [x for _, x in q[i:i + 18]], q[i + 17][0]
        full = b[0] - 0x43
        bits = "".join(f"{x:08b}" for x in b[3:3 + full])
        if full < 15 and b[1] < 8:
            bits += f"{b[3 + full]:08b}"[b[1]:]
        if b[2] != 1:
            out.append((f"error {b[2]:02x}", t))
            continue
        extended = bits[13] == "1"
        h = 33 if extended else 13
        remote, dlc = bits[h - 1] == "1", int(bits[h + 2:h + 6], 2)
        data = "".join(f"{int('0' + bits[h + 6 + 8 * j:h + 14 + 8 * j], 2):02x}" for j in range(0 if remote else min(dlc, 8)))
        name = f"{int(bits[1:12] + bits[14:32], 2):08x}" if extended else f"{int(bits[1:12], 2):03x}"
        out.append((name + " remote" * remote + f" dlc{dlc} {data}", t))
    notes["dropped"] = chip.read(23, 1)[0]
    return {"bus": out}


def qi(chip, rec, notes):
    chip.load(2, {0: [0, 0]})
    chip.play({0: rec.wires["qi"]})
    q, out, i = chip.queues(0.03)[0], [], 0
    while i < len(q):                                      # 0 and the header and the message, or an error
        if q[i][1]:
            out.append(("BAD", q[i][0]))
            i += 1
            continue
        if i + 1 == len(q):
            break
        h = q[i + 1][1]
        n = 1 if h < 32 else 2 + (h - 32) // 16 if h < 128 else 8 + (h - 128) // 8 if h < 224 else 20 + (h - 224) // 4
        out.append((" ".join(f"{b:02x}" for _, b in q[i + 1:i + 2 + n]), q[min(i + 1 + n, len(q) - 1)][0]))
        i += 2 + n
    return {"qi": out}


def i2s(chip, rec, notes):
    chip.load(2, {8: [16, 0xA0, 0]})
    chip.play({3: rec.wires["sck"], 4: rec.wires["ws"], 5: rec.wires["sd"]})
    out, at = [], 0xA0
    for t, (to,) in chip.watch(2e-3, 5e-4, 0x0B, 1):       # the words wait in a ring from 0xA0 to 0xFF
        while at != to and to >= 0xA0:
            out.append(("LR"[at >> 1 & 1] + bytes(chip.read(at, 2)).hex(), t))
            at = at + 2 if at < 0xFE else 0xA0
    return {"bus": out}


def wiegand(chip, rec, notes):
    chip.load(2, {8: [0] * 4})
    chip.play({2: rec.wires["d0"], 3: rec.wires["d1"]})
    out, n = [], 0
    for t, v in chip.watch(0.03, 0.005, 8, 4):
        if v[0] != n:
            n = v[0]
            out.append(("".join(str(b & 1) for b in chip.read(0xA0, v[1])), t))
            notes["status"] = v[2]
        notes["broken"] = v[3]
    return {"bus": out}


def ps2(chip, rec, notes):
    chip.load(1)
    chip.play({0: rec.wires["clk"], 1: rec.wires["data"]})
    q = chip.queues(2e-3)[0]
    got = [(a, f"{b:02x}" + " P" * (a & 1) + " F" * (a >> 1 & 1), t) for (_, a), (t, b) in zip(q[::2], q[1::2])]
    notes["cut"] = sum(a >> 2 & 1 for a, _, _ in got)
    return {"bus": [(x, t) for a, x, t in got if not a >> 2 & 1]}


def pt2262(chip, rec, notes):
    chip.load(2, {0: [0, 0]})
    chip.play({1: rec.wires["data"]})
    q = chip.queues(0.03)[0]
    notes["words"] = chip.read(5, 1)[0]
    return {"data": [("".join(f"{b:02x}" for _, b in q[i:i + 3]), q[i + 2][0]) for i in range(0, len(q) - 2, 3)]}


def graycode(chip, rec, notes):
    chip.load(2, {0: [0, 0]})
    chip.play({0: rec.wires["a"], 1: rec.wires["b"]})
    out, last, t = [], None, chip.t0 - 500_000_000
    while t < chip.t0 + round((chip.end + 1e-3) * 1e12):   # the count is two bytes of the data memory, looked at every 20 us
        t += 20_000_000
        chip.ask(f"R {t}")
        v = chip.read(4, 3)
        n = int.from_bytes(v[:2], "big", signed=True)
        if n != last:
            out.append((str(n), (t - chip.t0) * 1e-12))
            last = n
    notes["errors"] = v[2]
    return {"bus": out}


READ = {"uart": uart, "dmx512": uart, "i2c": i2c, "ir_nec": infrared, "ir_rc5": infrared, "ir_rc6": infrared, "can": can, "qi": qi,
        "i2s": i2s, "wiegand": wiegand, "ps2": ps2, "rc": pt2262, "graycode": graycode}


def read(rec):
    """(what the chip reads, notes: the counters of the program for lost and broken messages)"""
    chip, notes = Chip(rec), {}
    try:
        out = READ[rec.cls](chip, rec, notes)
        drove, t = chip.ask("V").split()
        if drove != "00":
            notes["drove"] = f"the chip drove played pins (mask {drove}) at {(int(t) - chip.t0) * 1e-12:.6f} s"
    finally:
        chip.close()
    return out, notes
