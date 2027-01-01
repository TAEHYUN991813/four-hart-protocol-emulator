# 규격(sheet) 하나로 말하는 바깥 장치: 메시지를 선의 신호로 보내고, 들은 신호를 앞에서부터 해독하고, 칩의 신호를 판정하는 심판
# SPDX-License-Identifier: Apache-2.0
"""The device of rules.md: it speaks a sheet, reads a sheet, and judges what the chip says. Python 3, no other package.

  rest(sheet)                                      {pin: level} between messages
  message(sheet, payload, damage=None)             ([(slot, {pin: level}), ...], length): the changes of the ideal signal,
                                                   counted in slots from the start of the message, and its length in slots
  send(sheet, payload, t0_ns, rng, jitter, damage=None)
                                                   ([(t_ns, pin, level), ...], end_ns): the same with jitter from rng, a
                                                   random.Random; one value for each instant
  read(sheet, changes, levels)                     (payload, "") or (None, reason)
  judge(sheet, payload, changes, levels)           (right, reason, worst): the rule for Speak in section 6

damage    the payload bit to turn over after the check is made; 0 is the highest bit of the first byte
changes   [(t_ns, pin, level), ...] of one message; pins that are no wires of the sheet may be in it
levels    the levels of the eight pins before the message, bit i = Pi

A message starts at its first bit, start pattern or select, and it ends after its last slot, stop slots and idle slots of
the last bit included. The silence after it is counted from there.

read works like a receiver: it takes the wires slot by slot, from the first change on, and each step tests what the sheet
says. It does not make signals to compare with. judge also compares each change with the ideal signal.

  python3 device.py selftest                       about ten seconds
"""
import os
import random
import sys


class Bad(Exception):
    """What the receiver did not find as the sheet says."""


# --- both ways ---

def crc(data, width, poly, init, mirror, xorout):
    reg = init
    for byte in data:
        for i in range(8):
            bit = byte >> (i if mirror else 7 - i) & 1
            out = reg >> (width - 1)
            reg = reg << 1 & (1 << width) - 1
            if out != bit:
                reg ^= poly
    if mirror:
        reg = int(f"{reg:0{width}b}"[::-1], 2)
    return reg ^ xorout


def check_size(check):
    return 0 if check == "none" else 2 if check["kind"] == "crc16" else 1


def check_bytes(check, front, body):
    """The check over the bytes before the payload and the payload, both as they are sent."""
    if check == "none":
        return b""
    covered = front + body if check["cover"] == "all" else body
    kind = check["kind"]
    if kind == "sum":
        return bytes([(check["start"] + sum(covered)) % 256])
    if kind == "negsum":
        return bytes([-(check["start"] + sum(covered)) % 256])
    if kind == "xor":
        x = check["start"]
        for b in covered:
            x ^= b
        return bytes([x])
    v = crc(covered, 16 if kind == "crc16" else 8, check["poly"], check["init"], check["mirror"], check["xorout"])
    if kind == "crc8":
        return bytes([v])
    return v.to_bytes(2, "big" if check["first"] == "high" else "little")


def rest(sheet):
    pins, r = sheet["pins"], {sheet["pins"][0]: sheet["idle"]}
    if sheet["code"] == "clocked":
        r[pins[1]] = sheet["clock"]["idle"]
        if sheet["select"] != "none":
            r[pins[2]] = 1 - sheet["select"]["active"]
    return r


# --- speaking ---

def to_bytes(sheet, payload, damage=None):
    body = bytes(b ^ sheet["mask"] for b in payload)
    front = bytes(sheet["head"])
    if sheet["length"] == "payload":
        front += bytes([len(body)])
    if sheet["length"] == "rest":
        front += bytes([len(body) + check_size(sheet["check"])])
    check = check_bytes(sheet["check"], front, body)
    if damage is not None:
        body = bytes(b ^ (128 >> damage % 8 if i == damage // 8 else 0) for i, b in enumerate(body))
    return front + body + check


def to_bits(sheet, data):
    bits = []
    for byte in data:
        eight = [byte >> i & 1 for i in range(8)]
        if sheet["order"] == "msb":
            eight.reverse()
        bits += eight
        if sheet["parity"] != "none":
            bits.append((sum(eight) + (sheet["parity"] == "odd")) % 2)
    if sheet["stuff"] == "none":
        return bits
    after, equal = sheet["stuff"]["after"], sheet["stuff"]["of"] == "equal"
    out, run = [], []                 # run: the bits in a row that count
    for b in bits:
        if run and run[-1] != b:
            run = []
        if equal or b == 1:
            run.append(b)
        out.append(b)
        if len(run) == after:
            out.append(1 - b)
            run = [1 - b] if equal else []
    return out


def to_slots(sheet, bits):
    """The level of every wire in every slot, in the order of the pins."""
    idle, code = sheet["idle"], sheet["code"]
    active = 1 - idle
    if code == "clocked":
        c = sheet["clock"]["idle"]
        data = [sheet["one"] if b else 1 - sheet["one"] for b in bits for _ in range(2)]
        clock = ([c, 1 - c] if sheet["clock"]["edge"] == "late" else [1 - c, c]) * len(bits)
        if sheet["select"] == "none":
            return [data, clock]
        lead, trail = sheet["select"]["lead"], sheet["select"]["trail"]
        return [[idle] * lead + data + [idle] * trail, [c] * lead + clock + [c] * trail, [sheet["select"]["active"]] * (lead + len(data) + trail)]
    line = []
    for i, n in enumerate(sheet["start"]):
        line += [idle if i % 2 else active] * n
    now = idle
    if code == "word":
        size = 8 + (sheet["parity"] != "none")
        for i in range(0, len(bits), size):
            line += [active] + [sheet["one"] if b else 1 - sheet["one"] for b in bits[i:i + size]] + [idle] * sheet["stop"]
    elif code == "pairs":
        for i in range(0, len(bits), 2):
            line += [active if k == 2 * bits[i] + bits[i + 1] else idle for k in range(4)]
    else:
        for b in bits:
            if code == "level":
                line.append(sheet["one"] if b else 1 - sheet["one"])
            elif code == "toggle":
                now ^= b == sheet["on"]
                line.append(now)
            elif code == "halves":
                first = int(sheet["one"][0]) if b else int(sheet["one"][1])
                line += [first, 1 - first]
            elif code == "edges":
                now ^= 1
                line.append(now)
                now ^= b == sheet["on"]
                line.append(now)
            elif code == "pulse":
                a, n = sheet["one"] if b else sheet["zero"]
                line += [active] * a + [idle] * n
    return [line + [active] * sheet["tail"]]


def to_changes(sheet, wires):
    now, quiet, length, out = rest(sheet), rest(sheet), len(wires[0]), []
    for slot in range(length + 1):
        new = {pin: w[slot] for pin, w in zip(sheet["pins"], wires)} if slot < length else quiet
        moved = {pin: new[pin] for pin in new if new[pin] != now[pin]}
        if moved:
            out.append((slot, moved))
        now = new
    return out, length


def message(sheet, payload, damage=None):
    return to_changes(sheet, to_slots(sheet, to_bits(sheet, to_bytes(sheet, payload, damage))))


def send(sheet, payload, t0_ns, rng, jitter, damage=None):
    ideal, length = message(sheet, payload, damage)
    out = []
    for slot, moved in ideal:
        t = t0_ns + (slot + rng.uniform(-jitter, jitter)) * sheet["slot_ns"]
        out += [(t, pin, level) for pin, level in moved.items()]
    return out, t0_ns + length * sheet["slot_ns"]


# --- reading ---

def real_changes(changes, levels):
    """In time order, without entries that leave the level as it is."""
    now, out = [levels >> pin & 1 for pin in range(8)], []
    for t, pin, level in sorted(changes, key=lambda c: c[0]):
        if now[pin] != level:
            now[pin] = level
            out.append((t, pin, level))
    return out


class Wire:
    """One wire as the receiver hears it: a level for every slot, from the first slot of the message on."""

    def __init__(self, name, level, changes):
        self.name, self.before, self.levels = name, level, []
        self.end = -1                              # the slot in which the last change is
        for slot, new in changes:
            if slot == self.end:
                raise Bad(f"{name}: two changes in slot {slot}")
            self.levels += [level] * (slot - len(self.levels))
            level, self.end = new, slot
        self.after = level

    def at(self, slot):
        return self.before if slot < 0 else self.levels[slot] if slot < len(self.levels) else self.after

    def expect(self, slot, n, level, what):
        for i in range(slot, slot + n):
            if self.at(i) != level:
                raise Bad(f"{what}: the {self.name} wire is {1 - level} in slot {i}")


def listen(sheet, changes, levels):
    """The wires of the sheet, slot by slot. The first change gives the time of all slots."""
    pins, quiet = sheet["pins"], rest(sheet)
    names = dict(zip(pins, ("data", "clock", "select")))
    for pin in pins:
        if levels >> pin & 1 != quiet[pin]:
            raise Bad(f"the {names[pin]} wire is not at its idle level before the message")
    mine = [c for c in real_changes(changes, levels) if c[1] in names]
    if not mine:
        raise Bad("no change of a wire")
    # A late clock alone comes in the second slot: the first bit had the idle level and did not show.
    late = sheet["code"] == "clocked" and sheet["select"] == "none" and sheet["clock"]["edge"] == "late"
    first = 1 if late and mine[0][1] == pins[1] else 0
    slot = lambda t: first + round((t - mine[0][0]) / sheet["slot_ns"])
    wires = [Wire(names[pin], quiet[pin], [(slot(t), level) for t, p, level in mine if p == pin]) for pin in pins]
    for w, pin in zip(wires, pins):
        if w.after != quiet[pin]:
            raise Bad(f"the {w.name} wire does not go back to its idle level")
    return wires


def line_bits(sheet, w):
    """The bits of a one-wire code. The silence tells the receiver which change was the last one."""
    idle, code, tail = sheet["idle"], sheet["code"], sheet["tail"]
    active, pos, bits = 1 - idle, 0, []
    for i, n in enumerate(sheet["start"]):
        w.expect(pos, n, idle if i % 2 else active, f"start, run {i}")
        pos += n
    end = w.end - tail                             # the data end here; without a tail, with the last active slot
    if end <= pos:
        raise Bad("the message ends before its first bit")
    w.expect(end, tail, active, "tail")
    here = lambda: f"bit {len(bits)}"
    if code == "word":
        size = 8 + (sheet["parity"] != "none")
        while pos < end:
            w.expect(pos, 1, active, f"{here()}, first slot of a word")
            bits += [int(w.at(pos + 1 + i) == sheet["one"]) for i in range(size)]
            w.expect(pos + 1 + size, sheet["stop"], idle, f"{here()}, stop")
            pos += 1 + size + sheet["stop"]
    elif code == "level":
        bits = [int(w.at(i) == sheet["one"]) for i in range(pos, end)]
    elif code == "toggle":
        bits = [sheet["on"] if w.at(i) != w.at(i - 1) else 1 - sheet["on"] for i in range(pos, end)]
    elif code in ("halves", "edges"):
        if (end - pos) % 2:
            raise Bad("the data end in the middle of a bit")
        for i in range(pos, end, 2):
            same = w.at(i) == w.at(i + 1)
            if code == "halves":
                if same:
                    raise Bad(f"{here()}: no change in the middle, slot {i + 1}")
                bits.append(int(w.at(i) == int(sheet["one"][0])))
            else:
                if w.at(i) == w.at(i - 1):
                    raise Bad(f"{here()}: no change at the start, slot {i}")
                bits.append(1 - sheet["on"] if same else sheet["on"])
    elif code == "pulse":
        while pos < end:
            w.expect(pos, 1, active, f"{here()}, start of a pulse")
            a = n = 0
            while w.at(pos + a) == active:
                a += 1
            while pos + a + n < w.end and w.at(pos + a + n) == idle:
                n += 1
            last = pos + a == w.end                # the silence follows: only the active time tells the last bit
            fits = [b for b, s in enumerate((sheet["zero"], sheet["one"])) if s[0] == a and (last or s[1] == n)]
            if len(fits) != 1 or last and tail:
                raise Bad(f"{here()}, slot {pos}: {a} active slots, then {'the silence' if last else n}, is no symbol")
            bits += fits
            pos += a + n
    elif code == "pairs":
        while pos < end:
            on = [k for k in range(4) if w.at(pos + k) == active]
            if len(on) != 1:
                raise Bad(f"{here()}: {len(on)} of the 4 slots from slot {pos} on are active")
            bits += [on[0] >> 1, on[0] & 1]
            pos += 4
        if tail and pos != end:
            raise Bad("the tail does not come right after two bits")
    return bits


def clocked_bits(sheet, data, clock, select=None):
    c, pos, bits = sheet["clock"]["idle"], 0, []
    if select:
        pos = sheet["select"]["lead"]
        data.expect(0, pos, sheet["idle"], "before the first bit")
        clock.expect(0, pos, c, "before the first bit")
    halves = [c, 1 - c] if sheet["clock"]["edge"] == "late" else [1 - c, c]
    while [clock.at(pos), clock.at(pos + 1)] != [c, c]:
        if [clock.at(pos), clock.at(pos + 1)] != halves:
            raise Bad(f"bit {len(bits)}: the clock is {clock.at(pos)}, {clock.at(pos + 1)} in slots {pos} and {pos + 1}")
        if data.at(pos) != data.at(pos + 1):
            raise Bad(f"bit {len(bits)}: the data wire changes in the middle, slot {pos + 1}")
        bits.append(int(data.at(pos) == sheet["one"]))
        pos += 2
    for w in (data, clock):
        if w.end > pos:
            raise Bad(f"the {w.name} wire changes in slot {w.end}, after the last bit")
    if select:
        trail = sheet["select"]["trail"]
        select.expect(0, pos + trail, sheet["select"]["active"], "select")
        if select.end != pos + trail:
            raise Bad(f"the select wire ends in slot {select.end}, not {trail} slots after the last bit")
    return bits


def unstuff(sheet, bits):
    if sheet["stuff"] == "none":
        return bits
    after, equal = sheet["stuff"]["after"], sheet["stuff"]["of"] == "equal"
    out, run, last = [], 0, 1
    for i, b in enumerate(bits):
        if run == after:                           # this bit was put in
            if b == last:
                raise Bad(f"bit {i}: no stuffed bit after {after} times {last}")
            run, last = (1, b) if equal else (0, 1)
            continue
        out.append(b)
        if equal:
            run, last = (run + 1 if b == last else 1), b
        else:
            run = run + 1 if b else 0
    if run == after:
        raise Bad("no stuffed bit after the full run at the end")
    return out


def bytes_of(sheet, bits):
    size = 8 + (sheet["parity"] != "none")
    if len(bits) % size:
        raise Bad(f"{len(bits)} bits are no whole number of bytes")
    data = []
    for i in range(0, len(bits), size):
        group = bits[i:i + size]
        if size == 9 and sum(group) % 2 != (sheet["parity"] == "odd"):
            raise Bad(f"parity of byte {i // size}")
        weights = range(8) if sheet["order"] == "lsb" else range(7, -1, -1)
        data.append(sum(b << w for b, w in zip(group, weights)))
    return bytes(data)


def payload_of(sheet, data):
    n_head, n_check, n_length = len(sheet["head"]), check_size(sheet["check"]), int(sheet["length"] != "none")
    front, body, check = data[:n_head + n_length], data[n_head + n_length:len(data) - n_check], data[len(data) - n_check:]
    if not 1 <= len(data) - n_head - n_length - n_check <= 10:
        raise Bad(f"{len(data)} bytes leave no payload of 1 to 10 bytes")
    if list(front[:n_head]) != sheet["head"]:
        raise Bad(f"head {front[:n_head].hex()}")
    if n_length and front[-1] != len(body) + (n_check if sheet["length"] == "rest" else 0):
        raise Bad(f"length byte {front[-1]} with {len(body)} payload bytes")
    if check != check_bytes(sheet["check"], front, body):
        raise Bad(f"check {check.hex()}")
    return bytes(b ^ sheet["mask"] for b in body)


def read(sheet, changes, levels):
    try:
        wires = listen(sheet, changes, levels)
        bits = clocked_bits(sheet, *wires) if sheet["code"] == "clocked" else line_bits(sheet, *wires)
        return payload_of(sheet, bytes_of(sheet, unstuff(sheet, bits))), ""
    except Bad as e:
        return None, str(e)


# --- judging ---

def judge(sheet, payload, changes, levels):
    """worst: the largest distance in slots between a change and its place, over the changes that have a partner in the ideal
    signal, wire by wire. A change of another pin is wrong."""
    payload, why = bytes(payload), []
    got, reason = read(sheet, changes, levels)
    if got != payload:
        why.append(f"not read: {reason}" if got is None else f"read as {got.hex()}")
    real = real_changes(changes, levels)
    for pin in sorted({p for _, p, _ in real} - set(sheet["pins"])):
        why.append(f"P{pin} is no wire of the protocol and changes")
    real = [c for c in real if c[1] in sheet["pins"]]
    ideal = message(sheet, payload)[0]
    worst, late = 0.0, None
    for pin in sheet["pins"]:
        places = [(slot, moved[pin]) for slot, moved in ideal if pin in moved]
        mine = [(t, level) for t, p, level in real if p == pin]
        if [level for _, level in mine] != [level for _, level in places]:
            why.append(f"P{pin}: {len(mine)} changes, not {len(places)}" if len(mine) != len(places) else f"P{pin}: the other levels")
        for (t, _), (slot, _) in zip(mine, places):
            off = (t - real[0][0]) / sheet["slot_ns"] - (slot - ideal[0][0])
            if abs(off) > worst:
                worst, late = abs(off), f"P{pin}: the change of slot {slot} is {abs(off):.3f} slots {'late' if off > 0 else 'early'}"
    if worst > 0.25 + 1e-9:
        why.append(late)
    return not why, "; ".join(why), worst


# --- selftest ---

BASE = {"pins": [0], "idle": 0, "slot_ns": 1000.0, "head": [], "length": "none", "mask": 0, "check": "none", "order": "msb",
        "parity": "none", "stuff": "none", "start": [], "tail": 0}

# Published check values: the CRC of "123456789". The start values with no symmetry tell which way round init is.
CRCS = (("CRC-8/SMBUS", 8, 0x07, 0x00, False, 0x00, 0xF4), ("CRC-8/ROHC", 8, 0x07, 0xFF, True, 0x00, 0xD0),
        ("CRC-8/I-432-1", 8, 0x07, 0x00, False, 0x55, 0xA1), ("CRC-8/MAXIM-DOW", 8, 0x31, 0x00, True, 0x00, 0xA1),
        ("CRC-8/AUTOSAR", 8, 0x2F, 0xFF, False, 0xFF, 0xDF), ("CRC-16/XMODEM", 16, 0x1021, 0x0000, False, 0x0000, 0x31C3),
        ("CRC-16/IBM-3740", 16, 0x1021, 0xFFFF, False, 0x0000, 0x29B1), ("CRC-16/MODBUS", 16, 0x8005, 0xFFFF, True, 0x0000, 0x4B37),
        ("CRC-16/IBM-SDLC", 16, 0x1021, 0xFFFF, True, 0xFFFF, 0x906E), ("CRC-16/KERMIT", 16, 0x1021, 0x0000, True, 0x0000, 0x2189),
        ("CRC-16/RIELLO", 16, 0x1021, 0xB2AA, True, 0x0000, 0x63D0), ("CRC-16/TMS37157", 16, 0x1021, 0x89EC, True, 0x0000, 0x26B1),
        ("CRC-16/T10-DIF", 16, 0x8BB7, 0x0000, False, 0x0000, 0xD0DB), ("CRC-16/GENIBUS", 16, 0x1021, 0xFFFF, False, 0xFFFF, 0xD64E))

# Bytes on the wire: name, the fields of the sheet, payload, bytes. The first two are published examples, the others hand sums.
SUM = {"kind": "sum", "cover": "all", "start": 0x10}
FRAMES = (
    ("Modbus RTU, read 10 registers", dict(head=[1], check={"kind": "crc16", "cover": "all", "poly": 0x8005, "init": 0xFFFF, "mirror": True, "xorout": 0, "first": "low"}),
     "030000000a", "01030000000ac5cd"),
    ("Intel HEX record, its first byte also as start", dict(head=[3], check={"kind": "negsum", "cover": "payload", "start": 3}), "00300002337a", "0300300002337a1e"),
    ("CRC-16/XMODEM, high byte first", dict(check={"kind": "crc16", "cover": "all", "poly": 0x1021, "init": 0, "mirror": False, "xorout": 0, "first": "high"}), "313233343536373839", "31323334353637383931c3"),
    ("sum over all, length of the payload", dict(head=[0xAA], length="payload", check=SUM), "010203", "aa03010203c3"),
    ("sum over all, length of the rest", dict(head=[0xAA], length="rest", check=SUM), "010203", "aa04010203c4"),
    ("sum over the payload", dict(head=[0xAA], length="payload", check=dict(SUM, cover="payload")), "010203", "aa0301020316"),
    ("xor over all, two head bytes", dict(head=[1, 8], check=dict(SUM, kind="xor", start=0x80)), "0204", "010802048f"),
    ("negsum over masked bytes, head not masked", dict(head=[0xF0], length="rest", mask=0x55, check=dict(SUM, kind="negsum", cover="payload")), "00ff", "f00355aaf1"),
    ("no check, length of the rest", dict(length="rest"), "0405", "020405"),
)

# Signals written by hand: name, the fields of the sheet, payload, one string of levels for each wire, a character a slot.
UART = dict(code="word", idle=1, one=1, stop=1, order="lsb")
SPI = dict(code="clocked", pins=[0, 1, 2], one=1)
SELECT = {"active": 0, "lead": 1, "trail": 1}
WAVES = (
    ("UART 8N1, 'A'", UART, "41", "0100000101"),
    ("UART 8N2, 'A' and 'C'", dict(UART, stop=2), "4143", "01000001011" "01100001011"),
    ("UART 8E1, 'A' and 'C'", dict(UART, parity="even"), "4143", "01000001001" "01100001011"),
    ("UART 8O1, 'A'", dict(UART, parity="odd"), "41", "01000001011"),
    ("RS-232 side of 8N1, 'A'", dict(UART, idle=0, one=0), "41", "1011111010"),
    ("WS2812, slot 0.4 us, first byte of a green pixel", dict(code="pulse", zero=[1, 2], one=[2, 1]), "f0", "110110110110" "100100100100"),
    ("NEC remote, slot 562.5 us, address 0x01", dict(code="pulse", start=[16, 8], zero=[1, 1], one=[1, 3], tail=1, order="lsb"), "01fe",
     "1" * 16 + "0" * 8 + "1000" + "10" * 7 + "10" + "1000" * 7 + "1"),
    ("Manchester of IEEE 802.3, 1 = low to high", dict(code="halves", one="01", start=[4, 2], tail=2), "b1", "111100" "0110010110101001" "11"),
    ("Manchester of G. E. Thomas, 1 = high to low", dict(code="halves", one="10", start=[4, 2], tail=2), "b1", "111100" "1001101001010110" "11"),
    ("biphase mark, 1 = two changes", dict(code="edges", on=1, tail=1), "b1", "1011010100110010" "1"),
    ("biphase space, 0 = two changes", dict(code="edges", on=0, tail=1), "b1", "1101001101010100" "1"),
    ("CAN stuffing, worst case", dict(code="level", one=1, start=[4, 2], tail=1, stuff={"after": 5, "of": "equal"}), "f87843",
     "111100" "111110" "00001" "11110" "00001" "1000011" "1"),
    ("USB SYNC and stuffing, 0 = change, idle J", dict(code="toggle", idle=1, on=0, start=[4, 2], tail=1, order="lsb", stuff={"after": 6, "of": "ones"}), "80ff",
     "000011" "01010100" "000001" "111" "0"),
    ("one of four, 0x1b", dict(code="pairs", start=[4, 2], tail=1), "1b", "111100" "1000" "0100" "0010" "0001" "1"),
    ("SPI mode 0, 0xa5", dict(SPI, clock={"idle": 0, "edge": "late"}, select=SELECT), "a5", "011001100001100110", "001010101010101010", "0" * 18),
    ("SPI mode 1, 0xa5", dict(SPI, clock={"idle": 0, "edge": "early"}, select=SELECT), "a5", "011001100001100110", "010101010101010100", "0" * 18),
    ("SPI mode 2, 0xa5", dict(SPI, clock={"idle": 1, "edge": "late"}, select=SELECT), "a5", "011001100001100110", "110101010101010101", "0" * 18),
    ("SPI mode 3, 0xa5", dict(SPI, clock={"idle": 1, "edge": "early"}, select=SELECT), "a5", "011001100001100110", "101010101010101011", "0" * 18),
    ("clock and data only, first bit at the idle level", dict(SPI, pins=[5, 2], clock={"idle": 0, "edge": "late"}, select="none"), "25",
     "0000110000110011", "0101010101010101"),
)


def by_hand(waves):
    """The changes of hand written levels: [(slot, wire, level)] with both ends at the level of rest."""
    out = []
    for i, w in enumerate(waves):
        for slot in range(1, len(w)):
            if w[slot] != w[slot - 1]:
                out.append((slot, i, int(w[slot])))
    return sorted(out)


def level_word(levels):
    """The number for levels: the wires at rest, all other pins open."""
    return sum(levels.get(pin, 1) << pin for pin in range(8))


def timed(sheet, ideal):
    return [(5e6 + slot * sheet["slot_ns"], pin, level) for slot, moved in ideal for pin, level in moved.items()]


def variants(sheet, payload, rng):
    """Signals with one thing wrong: (name, changes in whole slots, levels before)."""
    data = to_bytes(sheet, payload)
    bits = to_bits(sheet, data)
    ideal, quiet = message(sheet, payload)[0], rest(sheet)
    signal = lambda s, b: to_changes(s, to_slots(s, b))[0]
    i = rng.randrange(8 * len(data))
    yield "one bit of a byte", signal(sheet, to_bits(sheet, bytes(b ^ (1 << i % 8 if k == i // 8 else 0) for k, b in enumerate(data)))), quiet
    if sheet["check"] != "none":
        i = rng.randrange(8 * check_size(sheet["check"]))
        yield "one bit of the check", signal(sheet, to_bits(sheet, bytes(b ^ (1 << i % 8 if k == len(data) - 1 - i // 8 else 0) for k, b in enumerate(data)))), quiet
        yield "one payload bit after the check", message(sheet, payload, rng.randrange(8 * len(payload)))[0], quiet
    i = rng.randrange(len(bits))
    yield "one bit on the wire", signal(sheet, bits[:i] + [1 - bits[i]] + bits[i + 1:]), quiet
    if sheet["code"] not in ("word", "pairs"):     # these two send whole groups of bits
        yield "one bit missing", signal(sheet, bits[:i] + bits[i + 1:]), quiet
        yield "one bit more", signal(sheet, bits[:i] + [rng.randrange(2)] + bits[i:]), quiet
    others = []
    if "tail" in sheet and sheet["code"] != "word":
        others += [{"tail": sheet["tail"] + d} for d in (1, -1) if sheet["tail"] + d >= 0]
    if sheet["code"] == "word":
        others += [{"stop": 3 - sheet["stop"]}]
    if sheet.get("start"):
        k = rng.randrange(len(sheet["start"]))
        others += [{"start": [n + d * (j == k) for j, n in enumerate(sheet["start"])]} for d in (1, -1)]
    if sheet["code"] == "clocked":
        others += [{"clock": dict(sheet["clock"], edge={"late": "early", "early": "late"}[sheet["clock"]["edge"]])}]
        if sheet["select"] != "none":
            others += [{"select": dict(sheet["select"], **{k: sheet["select"][k] + d})} for k in ("lead", "trail") for d in (1, -1)]
    if sheet["parity"] != "none":
        others += [{"parity": {"even": "odd", "odd": "even"}[sheet["parity"]]}]
    for o in others:
        yield f"other {next(iter(o))}", message(dict(sheet, **o), payload)[0], quiet
    i = rng.randrange(1, len(ideal))
    yield "one change missing", ideal[:i] + ideal[i + 1:], quiet
    yield "all later changes one slot late", ideal[:i] + [(slot + 1, m) for slot, m in ideal[i:]], quiet
    yield "one change one slot late", ideal[:i] + [(ideal[i][0] + 1, ideal[i][1])] + ideal[i + 1:], quiet
    yield "no end", ideal[:-1], quiet
    yield "data wire not at rest before", ideal, {**quiet, sheet["pins"][0]: 1 - sheet["idle"]}
    yield "all levels turned over", [(slot, {p: 1 - v for p, v in m.items()}) for slot, m in ideal], {p: 1 - v for p, v in quiet.items()}


def selftest():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import draw
    bad = []
    say = lambda ok, text: ok or bad.append(text)

    for name, width, poly, init, mirror, xorout, want in CRCS:
        got = crc(b"123456789", width, poly, init, mirror, xorout)
        say(got == want, f"{name}: {got:x}, not {want:x}")
    for name, fields, payload, want in FRAMES:
        got = to_bytes(dict(BASE, **fields), bytes.fromhex(payload)).hex()
        say(got == want, f"{name}: {got}, not {want}")
    for name, fields, payload, *waves in WAVES:
        s = dict(BASE, **fields)
        quiet = rest(s)
        framed = [str(quiet[p]) + w + str(quiet[p]) for p, w in zip(s["pins"], waves)]
        want = [(slot - 1, s["pins"][i], level) for slot, i, level in by_hand(framed)]
        got = [(slot, pin, level) for slot, moved in message(s, bytes.fromhex(payload))[0] for pin, level in moved.items()]
        say(sorted(got) == sorted(want), f"{name}: the message is not the signal written by hand")
        heard = read(s, [(slot * 1000.0, pin, level) for slot, pin, level in want], level_word(quiet))
        say(heard == (bytes.fromhex(payload), ""), f"{name}: read as {heard}")
        heard = read(s, [(slot * 1000.0, pin, level) for slot, pin, level in want], level_word(quiet) ^ 1 << s["pins"][0])
        say(heard[0] is None, f"{name}: read although the data wire was not at rest before")

    n, count, longest, most = 300, {}, 0, 0
    tally = lambda *key: count.__setitem__(key, count.get(key, 0) + 1)
    for p in draw.pilot("device selftest", n)["protocols"]:
        s, rng = p["sheet"], random.Random(p["wave_seed"])
        quiet, levels = rest(s), level_word(rest(s))
        for x in p["lesson"] + p["speak"] + p["understand"]:
            x = bytes.fromhex(x)
            changes, end = send(s, x, 5e6, rng, p["jitter"])
            say(read(s, changes, levels) == (x, ""), f"{p['id']}: {x.hex()} read as {read(s, changes, levels)}")
            ok, why, worst = judge(s, x, changes, levels)
            say(ok and worst <= 2 * p["jitter"] + 1e-6, f"{p['id']}: the own signal judged {why}, {worst}")
            tally("messages")
            # the sentence on silence in section 3, from the first to the last slot of the message
            ideal, length = message(s, x)
            say(abs(end - 5e6 - length * s["slot_ns"]) < 1e-3, f"{p['id']}: end")
            longest, most = max(longest, length), max(most, len(ideal))
            for k, pin in enumerate(s["pins"][:2]):
                marks = [slot for slot, moved in ideal if pin in moved]
                still = max(b - a for a, b in zip([0] + marks, marks + [length]))
                if s["code"] != "clocked":
                    say(still <= 16, f"{p['id']}: {still} slots without a change")
                elif k == 1:
                    say(max(b - a for a, b in zip(marks, marks[1:])) <= 2, f"{p['id']}: the clock pauses between its changes")
                    if still > 2:
                        tally("clock still for more than 2 slots next to the select edge" if p["shape"] == "clock3" else "clock2 still for more than 2 slots")
        for x, bit in p["damaged"]:
            x = bytes.fromhex(x)
            changes, _ = send(s, x, 5e6, rng, p["jitter"], bit)
            got = read(s, changes, levels)
            say(got[0] is None and got[1].startswith("check") and not judge(s, x, changes, levels)[0], f"{p['id']}: damaged, read as {got}")
            tally("damaged messages")
        for x in (p["speak"][0], p["speak"][1]):
            x = bytes.fromhex(x)
            ideal = message(s, x)[0]
            for name, other, before in variants(s, x, rng):
                if other == ideal and before == quiet:                 # for example the stop slots of a message of one word
                    tally(name, "same signal")
                    continue
                changes, before = timed(s, other), level_word(before)
                say(not judge(s, x, changes, before)[0], f"{p['id']}: judge lets pass: {name}")
                got, why = read(s, changes, before)
                # what read takes must be exactly what the sheet makes of another payload
                say(got is None or got != x and judge(s, got, changes, before)[0], f"{p['id']}: read takes {name} as {got and got.hex()}")
                tally(name, "refused" if got is None else "read as another payload")
                if s["check"] != "none" and name in ("one bit of a byte", "one bit of the check", "one payload bit after the check"):
                    say(got is None, f"{p['id']}: {name} is not refused")
            good = timed(s, ideal)
            i = rng.randrange(1, len(ideal))
            slot, pins = 5e6 + ideal[i][0] * s["slot_ns"], ideal[i][1]
            move = lambda part: [(t + part * s["slot_ns"] if t == slot and pin in pins else t, pin, v) for t, pin, v in good]
            say(judge(s, x, move(0.24), levels)[0] and judge(s, x, move(-0.24), levels)[0], f"{p['id']}: 0.24 of a slot is refused")
            say(not judge(s, x, move(0.26), levels)[0] and not judge(s, x, move(-0.26), levels)[0], f"{p['id']}: 0.26 of a slot passes")
            span = ideal[-1][0] - ideal[0][0]
            fast = lambda part: [(5e6 + (t - 5e6) * (1 + part / span), pin, v) for t, pin, v in good]
            say(judge(s, x, fast(0.2), levels)[0] and not judge(s, x, fast(0.3), levels)[0], f"{p['id']}: a wrong rate")
            free = next(pin for pin in range(8) if pin not in s["pins"])
            say(not judge(s, x, good + [(slot, free, 0)], levels)[0], f"{p['id']}: a change of P{free} passes")
            t = 5e6 + (ideal[i][0] + 0.3) * s["slot_ns"]
            v = ideal[i][1].get(s["pins"][0])
            if v is not None:
                say(not judge(s, x, good + [(t, s["pins"][0], 1 - v), (t + 100, s["pins"][0], v)], levels)[0], f"{p['id']}: a spike passes")
    for key in sorted(count):
        print(f"{count[key]:6}  {', '.join(key)}")
    print(f"longest message {longest} slots, most changes {most}")
    print("\n".join(list(dict.fromkeys(bad))[:40]) or f"SELFTEST PASS ({n} protocols, {len(CRCS)} CRC values, {len(FRAMES)} frames, {len(WAVES)} signals written by hand)")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] != ["selftest"]:
        raise SystemExit(__doc__)
    raise SystemExit(selftest())
