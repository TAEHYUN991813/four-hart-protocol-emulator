# 배운 규칙(sheet) 하나로 그 프로토콜만 말하고 알아듣는 칩 어셈블리 두 개를 만드는 생성기
# SPDX-License-Identifier: Apache-2.0
"""From the sheet of one protocol (rules.md) to two programs for the chip.

speak(sheet)       for core 0: takes n and n payload bytes from the host, sends the message, answers n
understand(sheet)  for core 1: answers every message on the wires with a status, n and n payload bytes;
                   status 0 = right, 1 = the check or a parity bit is wrong, 2 = not a message (n = 0)

Only the rules that the sheet has become code: a protocol without a check gives a program without one.
Every value goes into the program as it is written, also a wrong one; a sheet that these programs cannot
follow is a ValueError. Three things a listener does not need, so understand does not look at them: lead,
trail and the resting level of the data wire beside a clock.

Speak first draws the whole message as a row of levels in memory, one bit per slot, and then plays it
at the pace of the hart's tick generator (docs/tickgen.md), so no arithmetic runs between two changes.
Understand notes how long the wire stays at each level, and works out the bits when the message is over.
Codes that carry their own time marks (word, clocked) are read bit by bit as they come.
"""

QUIET_SLOTS = 48        # silence after a message of speak; the rules ask for 40


class Text:
    """The lines of a program."""

    def __init__(self, title, sheet):
        wires = ", ".join(f"{name} P{pin}" for name, pin in zip(("data", "clock", "select"), sheet["pins"]))
        self.lines = [f"; {title}", f"; code {sheet['code']}, one slot {sheet['slot_ns']} ns, {wires}"]

    def __call__(self, code, note=""):
        self.lines.append((f"        {code:<28}; {note}" if note else f"        {code}"))

    def label(self, name, note=""):
        self.lines.append(f"{name}:" + (f"{'':<{35 - len(name)}}; {note}" if note else ""))

    def part(self, note):
        self.lines += ["", f"; {note}"]

    def text(self):
        return "\n".join(self.lines) + "\n"


def mirrored(v, width):
    return int(f"{v:0{width}b}"[::-1], 2)


def check_bytes(sheet):
    return 0 if sheet["check"] == "none" else 2 if sheet["check"]["kind"] == "crc16" else 1


def before_payload(sheet):
    return len(sheet["head"]) + (sheet["length"] != "none")


def inverted(sheet):
    """True if the wire is low for a 1 (for halves: in the first half)."""
    return sheet["code"] in ("word", "level", "halves", "clocked") and str(sheet["one"])[0] == "0"


def tick_generator(a, slot_ns, only_n=False):
    """The slot as N + k/200 clocks of 20 ns. Returns N as two bytes."""
    n, k = divmod(round(slot_ns * 10), 200)
    if k:
        a("ldi  r0, 0", f"one slot is {n} + {k}/200 clocks")
        a(f"ldi  r1, {k}")
        a("tfk  r0, r1")
        a("ldi  r1, 200")
        a("tfm  r0, r1")
    return n >> 8, n & 255


def check_code(a, sheet, load):
    """The check over the bytes from the first covered one up to r2, into r4 (and r5: the second byte)."""
    c = sheet["check"]
    kind = c["kind"]
    a(f"ldi  r1, {0 if c['cover'] == 'all' else before_payload(sheet)}", "the first byte that the check covers")
    if kind in ("crc8", "crc16"):
        width = 8 if kind == "crc8" else 16
        turn = (lambda v: mirrored(v, width)) if c["mirror"] else (lambda v: v << (16 - width))
        for op, v in (("crcpoly", turn(c["poly"])), ("crcset ", turn(c["init"]))):
            a(f"ldi  r0, 0x{v >> 8:02X}")
            a(f"ldi  r4, 0x{v & 255:02X}")
            a(f"{op} r0, r4")
        step = "crc.lsb r0, 8" if c["mirror"] else "crc  r0, 8"
    else:
        a(f"ldi  r4, 0x{c['start']:02X}")
        step = "xor  r4, r0" if kind == "xor" else "add  r4, r0"
    a.label("check")
    a(f"{load}[r1]")
    a(step)
    a("addi r1, 1")
    a("cmp  r1, r2")
    a("jnz  check")
    if kind == "negsum":
        a("ldi  r0, 0", "the check is minus the sum")
        a("sub  r0, r4")
        a("mov  r4, r0")
    if kind == "crc8":
        a("crcgl r4" if c["mirror"] else "crcgh r4")
        out = [("r4", c["xorout"])]
    elif kind == "crc16":
        high = c["first"] == "high"
        a("crcgh r4" if high else "crcgl r4", f"the {c['first']} byte goes first")
        a("crcgl r5" if high else "crcgh r5")
        out = [("r4", c["xorout"] >> 8), ("r5", c["xorout"] & 255)]
        if not high:
            out = [("r4", c["xorout"] & 255), ("r5", c["xorout"] >> 8)]
    else:
        out = []
    for reg, v in out:
        if v:
            a(f"ldi  r0, 0x{v:02X}")
            a(f"xor  {reg}, r0")


def refuse_unknown(sheet):
    """ValueError if the sheet asks for something that the programs below do not do."""
    code, stuff, check = sheet["code"], sheet.get("stuff", "none"), sheet["check"]
    clocked, pins = code == "clocked", sheet["pins"]
    start, tail = sheet.get("start") or [], sheet.get("tail", 0)

    def need(true, what):
        if not true:
            raise ValueError(f"no program for this sheet: {what}")

    def within(values, low, high, what):
        need(all(low <= v <= high for v in values), what)

    need(code in ("word", "level", "toggle", "halves", "edges", "pulse", "pairs", "clocked"), f"code {code}")
    need(len(set(pins)) == len(pins) == (1 if not clocked else 2 if sheet["select"] == "none" else 3), "number of pins")
    within(pins, 0, 7, "pins")
    need(sheet["idle"] in (0, 1), "idle")
    within([sheet["slot_ns"]], 590, 30500, "slot_ns")     # 600 to 30000, measured
    need(sheet["order"] in ("msb", "lsb"), "order")
    need(sheet["parity"] in ("none", "even", "odd") and (code != "pairs" or sheet["parity"] == "none"), "parity")
    need(sheet["length"] in ("none", "payload", "rest"), "length")
    within(sheet["head"] + [sheet["mask"]], 0, 255, "head or mask")
    if check != "none":
        need(check["kind"] in ("sum", "negsum", "xor", "crc8", "crc16") and check["cover"] in ("all", "payload"), "check")
        if check["kind"] == "crc16":
            need(check["first"] in ("high", "low"), "first")
        within([check[k] for k in ("start", "poly", "init", "xorout") if k in check], 0, 256 ** check_bytes(sheet) - 1, "values of the check")
    need(before_payload(sheet) + 10 + check_bytes(sheet) <= 16, "more than 16 bytes")
    if stuff != "none":
        need(code in ("level", "toggle") and stuff["of"] in ("equal", "ones"), "stuff")
        within([stuff["after"]], 2, 16, "stuff")
    need(len(start) % 2 == 0, "start of odd length")
    within(start, 1, 16, "start")
    within([tail], 0, 16, "tail")
    need(not (start or tail) or code not in ("word", "clocked"), f"start or tail with code {code}")
    if code in ("word", "level", "clocked"):
        need(sheet["one"] in (0, 1), "one")
    if code in ("toggle", "edges"):
        need(sheet["on"] in (0, 1), "on")
    if code == "halves":
        need(sheet["one"] in ("10", "01"), "one")
    if code == "word":
        within([sheet["stop"]], 1, 16, "stop")
    if code == "pulse":
        zero, one = sheet["zero"], sheet["one"]
        within(zero + one, 1, 16, "zero and one")
        need(zero != one and (tail or zero[0] != one[0]), "zero and one are the same")
    if clocked:
        need(sheet["clock"]["idle"] in (0, 1), "clock")
        need(sheet["clock"]["edge"] in ("late", "early"), "edge")
        if sheet["select"] != "none":
            need(sheet["select"]["active"] in (0, 1), "select")
            within([sheet["select"]["lead"], sheet["select"]["trail"]], 1, 16, "lead or trail")


def same_pairs(start):
    """The pairs of a start pattern before the last one, and whether they are all the same."""
    pairs = [start[i:i + 2] for i in range(0, len(start) - 2, 2)]
    return pairs, len(pairs) > 1 and all(p == pairs[0] for p in pairs)


# ---------------------------------------------------------------------------------------------- speak

def speak(sheet):
    refuse_unknown(sheet)
    code, idle = sheet["code"], sheet["idle"]
    a = Text("Core 0 speaks: n and n payload bytes from the host, one message on the wires, n back.", sheet)
    a(".equ COUNT, 0x10", "in the data memory: n,")
    a(".equ END, 0x11", "where the message bytes end (they start at 0),")
    a(".equ POS, 0x12", "and the byte that is drawn next")
    a.part("The wires rest.")
    if code == "clocked":
        data, clock = sheet["pins"][:2]
        rest = idle << data | sheet["clock"]["idle"] << clock
        drive = 1 << data | 1 << clock
        sel = 0
        if sheet["select"] != "none":
            sel = 1 << sheet["pins"][2]
            drive |= sel
            rest |= 0 if sheet["select"]["active"] else sel
        a(f"ldi  r0, 0x{rest:02X}", "all wires at their idle levels")
        a("wrp  r0")
        a(f"ldi  r0, 0x{drive:02X}")
        a("woe  r0")
    else:
        data = sheet["pins"][0]
        a(f"{'high' if idle else 'low'} {data}")
    slot = tick_generator(a, sheet["slot_ns"])

    a.part("The bytes of the message.")
    a.label("next")
    a("rxb  r3", "n")
    a("st   r3, COUNT")
    at = 0
    for b in sheet["head"]:
        a(f"ldi  r0, 0x{b:02X}", "head")
        a(f"st   r0, {at}")
        at += 1
    if sheet["length"] != "none":
        a("mov  r0, r3", "the length byte: " + ("payload bytes" if sheet["length"] == "payload" else "all bytes that follow"))
        if sheet["length"] == "rest" and check_bytes(sheet):
            a(f"addi r0, {check_bytes(sheet)}")
        a(f"st   r0, {at}")
        at += 1
    a(f"ldi  r2, {at}")
    if sheet["mask"]:
        a(f"ldi  r4, 0x{sheet['mask']:02X}", "the mask of the payload")
    a.label("fetch")
    a("rxb  r0")
    if sheet["mask"]:
        a("xor  r0, r4")
    a("st   r0, [r2]")
    a("addi r2, 1")
    a("djnz r3, fetch")
    if sheet["check"] != "none":
        a.part(f"The check: {sheet['check']['kind']}.")
        check_code(a, sheet, "ld   r0, ")
        a("st   r4, [r2]")
        a("addi r2, 1")
        if check_bytes(sheet) == 2:
            a("st   r5, [r2]")
            a("addi r2, 1")
    a("st   r2, END")

    a.part("Draw the message: one bit of memory per slot." if code != "clocked" else "Draw the levels of the data wire: one bit of memory per bit.")
    a("ldi  r7, 0", "the next byte of the picture")
    a("ldi  r6, 1", "its slots so far, behind a marker bit")

    def run(level, slots):
        a(f"ldi  r5, {level}")
        a(f"ldi  r4, {slots}")
        a("call draw")

    start = sheet.get("start") or []
    if start:
        pairs, same = same_pairs(start)
        if same:
            on, off = pairs[0]
            a(f"ldi  r3, {len(pairs)}", f"start: {2 * len(pairs)} runs of one slot" if on == off == 1 else
              f"start: {len(pairs)} times {on} slots active, {off} idle")
            a.label("sync")
            run(1 - idle, on)
            run(idle, off)
            a("djnz r3, sync")
        else:
            for on, off in pairs:
                run(1 - idle, on)
                run(idle, off)
        a(f"ldi  r5, {1 - idle}", f"start: {start[-2]} slots active, {start[-1]} idle")
        a(f"ldi  r4, {start[-2]}")
        a("call draw")
        run(idle, start[-1])
    elif code == "edges":
        a(f"ldi  r5, {idle}", "the first change is taken from the idle level")
    a("ldi  r0, 0")
    a("st   r0, POS")
    stuff = sheet.get("stuff", "none")
    if stuff != "none":
        if stuff["of"] == "equal":
            a("ldi  r2, 2", "no bit yet")
        a(f"ldi  r3, {stuff['after']}")

    a.label("byte")
    if code == "word":
        a(f"ldi  r5, {1 - idle}", "a word begins with one active slot")
        a("ldi  r4, 1")
        a("call draw")
    a("ld   r4, POS")
    a("ld   r0, [r4]")
    if inverted(sheet):
        a("ldi  r4, 0xFF", "the wire shows every bit inverted")
        a("xor  r0, r4")
    parity = sheet["parity"]
    msb = sheet["order"] == "msb"
    if parity != "none":
        a("par  r0", f"{parity} parity: the ninth bit comes out behind the byte")
        if (parity == "odd") != inverted(sheet):
            a("ldi  r4, 0")
            a("rlc  r4")
            a("cmpi r4, 1", "C = the other one")
        a("ldi  r1, 9")
        a.label("bit")
        a("rlc  r0" if msb else "rrc  r0", f"C = the next bit, {'high' if msb else 'low'} bit first")
    else:
        a("ldi  r1, 8" if code != "pairs" else "ldi  r1, 4")
        a.label("bit")
        a("shl  r0" if msb else "shr  r0", f"C = the next bit, {'high' if msb else 'low'} bit first")

    def flip():
        a("ldi  r4, 1")
        a("xor  r5, r4")

    def stuffing(bit):
        """The count in r3 and the last bit in r2; the bit itself is in the register bit."""
        n = stuff["after"]
        a.label("put")
        if stuff["of"] == "equal":
            a(f"cmp  {bit}, r2")
            a("jz   same")
            a(f"mov  r2, {bit}", "a new run of equal bits")
            a(f"ldi  r3, {n}")
        else:
            a(f"test {bit}, {bit}")
            a("jnz  same")
            a(f"ldi  r3, {n + 1}", "a zero: count anew")
        a.label("same")

    def stuffed(bit):
        a("djnz r3, more")
        if stuff["of"] == "ones":
            a(f"ldi  {bit}, 0", f"{stuff['after']} ones in a row: a zero goes in")
        elif bit == "r5":
            a("ldi  r4, 1", f"{stuff['after']} equal bits in a row: one of the other kind goes in")
            a("xor  r5, r4")
        else:
            a("ldi  r4, 1", f"{stuff['after']} equal bits in a row: one of the other kind goes in")
            a("sub  r4, r2")
        a("jmp  put")
        a.label("more")

    if code in ("word", "level", "clocked"):
        a("ldi  r5, 0", "the wire shows the bit")
        a("rlc  r5")
        if stuff != "none":
            stuffing("r5")
        a("ldi  r4, 1")
        a("call draw")
        if stuff != "none":
            stuffed("r5")
    elif code == "toggle":
        a("ldi  r4, 0")
        a("rlc  r4", "r4 = the bit")
        if stuff != "none":
            stuffing("r4")
        a(f"cmpi r4, {sheet['on']}", f"a {sheet['on']} changes the wire")
        a("jnz  stay")
        flip()
        a.label("stay")
        a("ldi  r4, 1")
        a("call draw")
        if stuff != "none":
            stuffed("r4")
    elif code == "halves":
        a("ldi  r5, 0")
        a("rlc  r5", "the first half")
        a("ldi  r4, 1")
        a("call draw")
        flip()
        a("call draw", "the second half")
    elif code == "edges":
        a("ldi  r2, 0")
        a("rlc  r2", "r2 = the bit")
        flip()
        a("call draw", "every bit begins with a change")
        a(f"cmpi r2, {sheet['on']}")
        a("jnz  hold")
        flip()
        a.label("hold", f"a {sheet['on']} changes in the middle too")
        a("ldi  r4, 1")
        a("call draw")
    elif code == "pulse":
        for name, (on, off) in (("0", sheet["zero"]), ("1", sheet["one"])):
            if name == "1":
                a("jnc  zero")
            a(f"ldi  r2, {on}", f"a {name}: {on} active, {off} idle")
            a(f"ldi  r3, {off}")
        a.label("zero")
        for level, reg in ((1 - idle, "r2"), (idle, "r3")):
            a(f"ldi  r5, {level}")
            a(f"mov  r4, {reg}")
            a("call draw")
    elif code == "pairs":
        a("ldi  r2, 0")
        a("rlc  r2")
        a("shl  r0" if msb else "shr  r0")
        a("rlc  r2", "two bits: the place of the active slot, 0 to 3")
        a("ldi  r3, 4")
        a.label("place")
        a(f"ldi  r5, {idle}")
        a("test r2, r2")
        a("jnz  other")
        a(f"ldi  r5, {1 - idle}")
        a.label("other")
        a("addi r2, -1")
        a("ldi  r4, 1")
        a("call draw")
        a("djnz r3, place")
    a("djnz r1, bit")
    if code == "word":
        run(idle, sheet["stop"])
    a("ld   r4, POS")
    a("addi r4, 1")
    a("st   r4, POS")
    a("ld   r0, END")
    a("cmp  r4, r0")
    a("jnz  byte")

    if code == "clocked":
        run(0, 8)
        a.part("Play it: two slots per bit, the clock changes in the middle.")
        a("ld   r1, END", "the number of bits")
        a("mov  r2, r1")
        for _ in range(3):
            a("shl  r1")
        if parity != "none":
            a("add  r1, r2")
        first = sheet["clock"]["idle"] ^ (sheet["clock"]["edge"] == "early")
        base = first << clock | (sel if sel and sheet["select"]["active"] else 0)
        a(f"ldi  r6, 0x{1 << clock:02X}", "the clock wire")
        a("ldi  r7, 0")
        a(f"ldi  r2, {slot[0]}")
        a(f"ldi  r3, {slot[1]}")
        a("tfn  r2, r3", "the slots start here")
        if sel:
            a(f"ldi  r5, 0x{rest ^ sel:02X}")
            a("twait.f")
            a("wrp  r5", f"select, {sheet['select']['lead']} slots before the first bit")
            if sheet["select"]["lead"] > 1:
                a(f"ldi  r4, {sheet['select']['lead'] - 1}")
                a.label("lead")
                a("twait.f")
                a("djnz r4, lead")
        a.label("load")
        a("ldx  r0, 1:[r7]", "eight bits of the picture")
        a("addi r7, 1")
        a("ldi  r4, 8")
        a.label("play")
        a("shl  r0")
        a(f"ldi  r5, 0x{base:02X}")
        a("jnc  low")
        a(f"ldi  r5, 0x{base | 1 << data:02X}")
        a.label("low")
        a("twait.f")
        a("wrp  r5", "the bit, with the first level of the clock")
        a("xor  r5, r6")
        a("twait.f")
        a("wrp  r5", "the clock changes: the bit is read here")
        a("djnz r1, on")
        a("jmp  done")
        a.label("on")
        a("djnz r4, play")
        a("jmp  load")
        a.label("done")
        if sel:
            a(f"ldi  r5, 0x{rest ^ sel:02X}")
            a("twait.f")
            a("wrp  r5")
            if sheet["select"]["trail"] > 1:
                a(f"ldi  r4, {sheet['select']['trail'] - 1}")
                a.label("trail")
                a("twait.f")
                a("djnz r4, trail")
        a(f"ldi  r5, 0x{rest:02X}")
        a("twait.f")
        a("wrp  r5", "all wires rest" + (f", select {sheet['select']['trail']} slots after the last bit" if sel else ""))
        a(f"ldi  r4, {QUIET_SLOTS}")
        a.label("quiet")
        a("twait.f")
        a("djnz r4, quiet")
    else:
        if sheet["tail"]:
            a(f"ldi  r5, {1 - idle}", f"tail: {sheet['tail']} slots active")
            a(f"ldi  r4, {sheet['tail']}")
            a("call draw")
        a(f"ldi  r5, {idle}", "and the silence after it")
        a(f"ldi  r4, {QUIET_SLOTS}")
        a("call draw")
        a.part("Play the picture.")
        a("mov  r6, r7", "its bytes")
        a("ldi  r7, 0")
        a(f"ldi  r2, {slot[0]}")
        a(f"ldi  r3, {slot[1]}")
        a("tfn  r2, r3", "the slots start here")
        a.label("load")
        a("ldx  r0, 1:[r7]")
        a("addi r7, 1")
        a("ldi  r4, 8")
        a.label("play")
        a("twait.f")
        a(f"shout r0, {data}")
        a("djnz r4, play")
        a("djnz r6, load")
    a("ldi  r2, 0")
    a("tfn  r2, r2", "stop the slots")
    a("ld   r3, COUNT")
    a("txb  r3", "tell the host")
    a("jmp  next")

    a.part("Draw r4 slots at the level r5.")
    a.label("draw")
    a("par  r5", "C = the level")
    a("rlc  r6")
    a("jnc  drawn")
    a("stx  r6, 1:[r7]", "eight slots: the marker came out")
    a("addi r7, 1")
    a("ldi  r6, 1")
    a.label("drawn")
    a("djnz r4, draw")
    a("ret")
    return a.text()


# ----------------------------------------------------------------------------------------- understand

def longest_run(sheet):
    """No level lasts longer than this many slots inside a message (an upper bound)."""
    code, stuff = sheet["code"], sheet.get("stuff", "none")
    if code == "pulse":
        run = max(sheet["zero"] + sheet["one"])
    else:
        run = {"level": 0, "toggle": 1, "halves": 2, "edges": 2, "pairs": 6}[code] + (stuff["after"] if stuff != "none" else 0)
    start = sheet["start"] or [0]
    return max(start[:-1] + [start[-1] + run, run + sheet["tail"]])


def understand(sheet):
    refuse_unknown(sheet)
    code = sheet["code"]
    ticks = sheet["slot_ns"] / 40
    parity, stuff = sheet["parity"], sheet.get("stuff", "none")
    bits = 8 if parity == "none" else 9
    a = Text("Core 1 understands: for every message a status, n and n payload bytes to the host.", sheet)

    def begin():
        a("ldi  r5, 0", "bytes so far")
        a(f"ldi  r6, {bits}", "bits that this byte still needs")

    if code == "word":
        words(a, sheet, ticks, begin)
    elif code == "clocked":
        clocked(a, sheet, ticks, begin)
    else:
        runs(a, sheet, ticks, begin)

    a.part("The message is over: is it one of this protocol?")
    a(f"cmpi r6, {bits}")
    a("jnz  bad", "not a whole number of bytes")
    a("mov  r3, r5")
    first, extra = before_payload(sheet), check_bytes(sheet)
    if first + extra:
        a(f"addi r3, -{first + extra}", "r3 = n, the payload bytes")
    a("mov  r0, r3")
    a("addi r0, -1")
    a("cmpi r0, 10")
    a("jnc  bad", "n is 1 to 10")
    for i, b in enumerate(sheet["head"]):
        a(f"ld   r0, 0x{0x20 + i:02X}", "head")
        a(f"cmpi r0, 0x{b:02X}")
        a("jnz  bad")
    if sheet["length"] != "none":
        a(f"ld   r0, 0x{0x20 + len(sheet['head']):02X}", "the length byte")
        if sheet["length"] == "rest" and extra:
            a(f"addi r0, -{extra}")
        a("cmp  r0, r3")
        a("jnz  bad")
    a("ldi  r7, 0", "status: right")
    if parity != "none":
        a.part(f"{parity.capitalize()} parity.")
        a("ldi  r1, 0")
        a("ldi  r4, 0")
        a.label("ninth")
        a("ldx  r0, 2:[r1]")
        a("ldx  r2, 3:[r1]")
        a("par  r0")
        a("adc  r2, r4")
        a("shr  r2", "C = 1: an odd number of ones")
        a("jnc  fits" if parity == "even" else "jc   fits")
        a("ldi  r7, 1", "status: damaged")
        a.label("fits")
        a("addi r1, 1")
        a("cmp  r1, r5")
        a("jnz  ninth")
    if extra:
        a.part(f"The check: {sheet['check']['kind']}.")
        a("mov  r2, r5")
        a(f"addi r2, -{extra}", "where the check bytes are")
        check_code(a, sheet, "ldx  r0, 2:")
        a("ldx  r0, 2:[r2]")
        a("cmp  r0, r4")
        if extra == 2:
            a("jnz  wrong")
            a("addi r2, 1")
            a("ldx  r0, 2:[r2]")
            a("cmp  r0, r5")
        a("jz   answer")
        if extra == 2:
            a.label("wrong")
        a("ldi  r7, 1", "status: damaged")
    a.part("Tell the host.")
    a.label("answer")
    a("txb  r7")
    a("txb  r3")
    a(f"ldi  r1, {first}")
    if sheet["mask"]:
        a(f"ldi  r2, 0x{sheet['mask']:02X}", "the mask of the payload")
    a.label("tell")
    a("ldx  r0, 2:[r1]")
    if sheet["mask"]:
        a("xor  r0, r2")
    a("txb  r0")
    a("addi r1, 1")
    a("djnz r3, tell")
    a("jmp  listen")
    a.label("bad")
    a("ldi  r0, 2", "status: not a message of this protocol")
    a("txb  r0")
    a("ldi  r0, 0")
    a("txb  r0")
    a("jmp  listen")

    a.part("Take the next bit of the message from C.")
    a.label("take")
    if stuff != "none":
        n = stuff["after"]
        a("ldi  r2, 0")
        a("rlc  r2", "r2 = the bit")
        a(f"cmpi r0, {n}")
        a("jz   extra")
        if stuff["of"] == "equal":
            a("cmp  r2, r1")
            a("jz   same")
            a("ldi  r0, 0", "a new run of equal bits")
            a("mov  r1, r2")
            a.label("same")
            a("addi r0, 1")
        else:
            a("addi r0, 1", "ones in a row")
            a("test r2, r2")
            a("jnz  one")
            a("ldi  r0, 0")
            a.label("one")
        a("shr  r2")
    shift = "rlc  r7" if sheet["order"] == "msb" else "rrc  r7"
    if parity != "none":
        a("djnz r6, more")
        a("ldi  r2, 0", "the ninth bit is the parity bit")
        a("rlc  r2")
        a("stx  r2, 3:[r5]")
        a("stx  r7, 2:[r5]", "the byte is whole")
        a("addi r5, 1")
        a(f"ldi  r6, {bits}")
        a("ret")
        a.label("more")
        a(shift)
    else:
        a(shift)
        a("djnz r6, more")
        a("stx  r7, 2:[r5]", "the byte is whole")
        a("addi r5, 1")
        a(f"ldi  r6, {bits}")
        a.label("more")
    a("ret")
    if stuff != "none":
        a.label("extra", f"the bit after {stuff['after']} {'equal bits' if stuff['of'] == 'equal' else 'ones'} is not part of the message")
        if stuff["of"] == "equal":
            a("cmp  r2, r1")
            a("jz   bad")
            a("mov  r1, r2")
            a("ldi  r0, 1", "but the first of the next run")
        else:
            a("test r2, r2")
            a("jnz  bad")
            a("ldi  r0, 0")
        a("ret")
    if code not in ("word", "clocked"):
        a.part("How many slots is the time that was left at the end of a run? r0 in, r4 out.")
        a.label("slots")
        a(f"addi r0, {a.bias >> 8}")
        a(f"ldi  r1, {a.bias & 255}")
        a("ldi  r4, 0")
        a.label("slot")
        a("addi r4, 1")
        a("add  r1, r6")
        a("adc  r0, r7")
        a("jnc  slot")
        a("ret")
    return a.text()


def words(a, sheet, ticks, begin):
    """Every byte is read by its own clock, which starts at the change that begins the word."""
    data, idle = sheet["pins"][0], sheet["idle"]
    bits = 8 if sheet["parity"] == "none" else 9
    pre = 0
    while 13 * ticks / 2 ** pre > 4095:
        pre += 1
    slot = tick_generator(a, sheet["slot_ns"])
    half = round(sheet["slot_ns"] / 40) - 8          # the way from the wire to the first read takes 8 clocks
    a(f"tpre {pre}", f"the timer counts steps of {40 * 2 ** pre} ns")
    a.part("Wait until the wire has been quiet for longer than a word.")
    a.label("rest")
    a(f"tset {round(13 * ticks / 2 ** pre)}", "13 slots")
    a(f"waitp.to {data}, {1 - idle}")
    a("jz   listen")
    a(f"waitp {data}, {idle}")
    a("jmp  rest")
    a.part("Read words until the wire stays idle.")
    a.label("listen")
    begin()
    a(f"waitp {data}, {1 - idle}", "the first word begins")
    a.label("word")
    a(f"ldi  r0, {half >> 8}")
    a(f"ldi  r1, {half & 255}")
    a("tfn  r0, r1", "half a slot")
    a(f"ldi  r0, {slot[0]}")
    a(f"ldi  r1, {slot[1]}")
    a(f"ldi  r4, {bits}")
    a("twait.f", "the middle of the first slot")
    a("tfn  r0, r1", "from here whole slots")
    a.label("read")
    a("ldi  r0, 0")
    a("twait.f", "the middle of a bit")
    a(f"shin r0, {data}")
    a("shr  r0" if sheet["one"] else "cmpi r0, 1", "C = the bit" + ("" if sheet["one"] else ", a 1 is low"))
    a("call take")
    a("djnz r4, read")
    a("ldi  r0, 0")
    a("tfn  r0, r0", "stop the slots")
    a(f"tset {round((sheet['stop'] + 2) * ticks / 2 ** pre)}")
    a(f"waitp.to {data}, {idle}", "the stop slot")
    a("jz   rest")
    a(f"waitp.to {data}, {1 - idle}", "the next word, or silence")
    a("jnz  word")


def clocked(a, sheet, ticks, begin):
    """The clock wire says when to read; the end is where select goes away or the clock stops."""
    data, clock = sheet["pins"][:2]
    read = sheet["clock"]["idle"] ^ (sheet["clock"]["edge"] == "late")      # the clock after the middle of a bit
    select = sheet["select"] != "none"
    if select:
        sel, on = sheet["pins"][2], sheet["select"]["active"]
        a.part("Wait until nobody is selected.")
        a(f"waitp {sel}, {1 - on}")
        a.part("Read a bit at every second change of the clock, until select goes away.")
        a.label("listen")
        begin()
        a(f"waitp {sel}, {on}", "a message begins")
        a.label("bit")
        a(f"waitp2 {clock}, {1 - read}, {sel}, {1 - on}")
        a("jc   over", "C: select went away")
        a(f"waitp2 {clock}, {read}, {sel}, {1 - on}", "the middle of a bit")
        a("jc   over")
    else:
        rest = sheet["clock"]["idle"]
        quiet = round(4 * ticks)
        a.part("Wait until the clock rests.")
        a.label("rest")
        a(f"tset {quiet}", "4 slots")
        a(f"waitp.to {clock}, {1 - rest}")
        a("jz   listen")
        a(f"waitp {clock}, {rest}")
        a("jmp  rest")
        a.part("Read a bit at every second change of the clock, until it stops.")
        a.label("listen")
        begin()
        a(f"waitp {clock}, {1 - read}")
        a(f"waitp {clock}, {read}", "the middle of the first bit")
        a.label("bit")
    a("ldi  r0, 0")
    a(f"shin r0, {data}")
    a("shr  r0" if sheet["one"] else "cmpi r0, 1", "C = the bit" + ("" if sheet["one"] else ", a 1 is low"))
    a("call take")
    if select:
        a("jmp  bit")
        a.label("over")
    else:
        a(f"tset {quiet}", "4 slots without a change: the message is over")
        a(f"waitp.to {clock}, {1 - read}")
        a("jz   over")
        a(f"waitp.to {clock}, {read}", "the middle of the next bit")
        a("jnz  bit")
        a.label("over")


def runs(a, sheet, ticks, begin):
    """Notes the length of every run of one level, then turns the runs into bits."""
    code, idle = sheet["code"], sheet["idle"]
    data, active = sheet["pins"][0], 1 - idle
    longest = longest_run(sheet)
    pre = 0
    while (longest + 1) * ticks / 2 ** pre > 255:
        pre += 1
    slot = ticks / 2 ** pre
    quiet = round((longest + 1.5) * slot)
    # smallest k with left + bias + k * slot >= 256: the run lasted k slots, rounded.
    # The timer counts whole steps and starts one tick late, so half a step and a tick are taken off.
    a.bias = round(256 * (256 - quiet + slot / 2 - 0.5 - 2 ** -pre))
    a.bias = max(a.bias, 0)
    a(f"tpre {pre}", f"the timer counts steps of {40 * 2 ** pre} ns; a slot has {slot:.2f}")
    a(f".equ QUIET, {quiet}", f"{longest + 1.5} slots: no run inside a message is that long")
    a.part("Wait until the wire has been quiet.")
    a.label("rest")
    a("tset QUIET")
    a(f"waitp.to {data}, {active}")
    a("jz   listen")
    a(f"waitp {data}, {idle}")
    a("jmp  rest")
    a.part("Note how long every run lasts: active runs in page 0, idle runs in page 1.")
    a.label("listen")
    a(f"waitp {data}, {active}", "a message begins")
    a("ldi  r2, 0", "the number of the run")
    a("nop", "(as long after the change as below)")
    a("tset QUIET")
    a.label("hear")
    a(f"waitp.to {data}, {idle}", "an active run ends")
    a("jz   rest", "it does not: no message")
    a("tgetl r0", "the time that was left")
    a("tset QUIET")
    a("stx  r0, 0:[r2]")
    a(f"waitp.to {data}, {active}", "an idle run ends")
    a("jz   silent", "it does not: the message is over")
    a("tgetl r0")
    a("tset QUIET")
    a("stx  r0, 1:[r2]")
    a("addi r2, 1")
    a("jmp  hear")
    a.part("Turn the times into slots.")
    a.label("silent")
    a(f"ldi  r6, {round(slot * 256) & 255}", "one slot in steps of the timer, and in 1/256")
    a(f"ldi  r7, {round(slot * 256) >> 8}")
    a("mov  r3, r2")
    a.label("turn")
    for page in (0, 1):
        a(f"ldx  r0, {page}:[r3]")
        a("call slots")
        a(f"stx  r4, {page}:[r3]")
    a("addi r3, -1")
    a("jc   turn")
    a("ldi  r0, 0", "a run of 0 slots marks the end")
    tail = sheet["tail"]
    if code == "pulse":
        if tail:
            a("ldx  r4, 0:[r2]", f"the last run is the tail: {tail} slots")
            a(f"cmpi r4, {tail}")
            a("jnz  bad")
        else:
            a("stx  r0, 1:[r2]", "the last bit has no idle run of its own")
            a("addi r2, 1")
        a("stx  r0, 0:[r2]")
    else:
        a("stx  r0, 1:[r2]")
        if tail:
            a("ldx  r4, 0:[r2]", f"take the tail of {tail} slots off the last run")
            a(f"addi r4, -{tail}")
            a("jnc  bad")
            a("stx  r4, 0:[r2]")
    begin()
    if stuff_on(sheet):
        a("ldi  r1, 2", "no bit yet; r0 = 0 equal bits in a row" if sheet["stuff"]["of"] == "equal" else "r0 = 0 ones in a row")
    a("ldi  r3, 0")

    start = sheet["start"]
    if start:
        a.part("The start: " + ", ".join(map(str, start)) + " slots, active and idle in turn.")
        pairs, same = same_pairs(start)
        if same:
            a.label("sync")
        for pair in pairs[:1] if same else pairs:
            for page in (0, 1):
                a(f"ldx  r4, {page}:[r3]")
                a(f"cmpi r4, {pair[page]}")
                a("jnz  bad")
            a("addi r3, 1")
        if same:
            a(f"cmpi r3, {len(pairs)}")
            a("jnz  sync")
        a("ldx  r4, 0:[r3]")
        a(f"cmpi r4, {start[-2]}")
        a("jnz  bad")
        a("ldx  r4, 1:[r3]", "the rest of this idle run belongs to the first bits")
        a(f"addi r4, -{start[-1]}")
        a("jnc  bad")

    def bit(value, note=""):
        a("cmpi r4, 255" if value else "cmpi r4, 0", note or f"C = {value}")
        a("call take")

    def next_run(page, name):
        a(f"ldx  r4, {page}:[r3]", name)
        a("test r4, r4")
        a("jz   over")

    if code == "level":
        a.part("Every slot is a bit.")
        a("test r4, r4")
        a("jz   up")
        for page, name in ((1, "idle"), (0, "active")):
            level = active if page == 0 else idle
            a.label(name)
            bit(int(level == sheet["one"]), f"an {name} slot is a {int(level == sheet['one'])}")
            a(f"djnz r4, {name}")
            if page:
                a.label("up")
                a("addi r3, 1")
                next_run(0, "the next active run")
            else:
                next_run(1, "the next idle run")
                a("jmp  idle")
    elif code == "toggle":
        on = sheet["on"]
        a.part(f"A change is a {on}, a slot without a change is a {1 - on}.")
        a("test r4, r4")
        a("jz   up")
        for page, name in ((1, "idle"), (0, "active")):
            a.label(name)
            bit(1 - on)
            a.label(f"{name}1")
            a(f"djnz r4, {name}")
            if page:
                a.label("up")
                a("addi r3, 1")
                next_run(0, "the next active run")
                bit(on)
                a("jmp  active1")
            else:
                next_run(1, "the next idle run")
                bit(on)
                a("jmp  idle1")
    elif code == "halves":
        a.part("The first half of a bit tells it, and the second half must be the other level.")
        a("ldi  r1, 0", "0x80: the first half was there")
        a("test r4, r4")
        a("jz   up")
        for page, name in ((1, "idle"), (0, "active")):
            level = active if page == 0 else idle
            value = int(str(level) == sheet["one"][0])
            a.label(name)
            a("addi r1, 0x80", "C: this is a second half")
            a(f"jc   {name}2")
            bit(value, f"a bit that begins {name} is a {value}")
            a("djnz r4, bad")
            a(f"jmp  {'up' if page else 'down'}")
            a.label(f"{name}2")
            a(f"djnz r4, {name}")
            a.label("up" if page else "down")
            if page:
                a("addi r3, 1")
                next_run(0, "the next active run")
            else:
                next_run(1, "the next idle run")
                a("jmp  idle")
    elif code == "edges":
        on = sheet["on"]
        a.part(f"A run of two slots is a {1 - on}, two runs of one slot are a {on}.")
        a("ldi  r1, 0", "0x80: half a bit was there")
        if start:
            a("test r4, r4", "every bit begins with a change")
            a("jnz  bad")
            a("addi r3, 1")
        for page, name in ((0, "active"), (1, "idle")):
            if page == 0:
                a.label("pair")
            next_run(page, f"the next {name} run")
            a("cmpi r4, 1")
            a(f"jz   {name}1")
            a("add  r4, r1", "two slots, and not in the middle of a bit")
            a("cmpi r4, 2")
            a("jnz  bad")
            bit(1 - on)
            a(f"jmp  {name}2")
            a.label(f"{name}1")
            a("addi r1, 0x80", "C: this is the second half")
            a(f"jnc  {name}2")
            bit(on)
            a.label(f"{name}2")
        a("addi r3, 1")
        a("jmp  pair")
    elif code == "pulse":
        # tell the symbols apart by the active time if it differs, else by the idle time
        zero, one = sheet["zero"], sheet["one"]
        by = 0 if zero[0] != one[0] else 1
        a.part(f"{zero[0]} slots active and {zero[1]} idle are a 0, {one[0]} and {one[1]} are a 1.")
        if start:
            a("test r4, r4", "every bit begins with a change")
            a("jnz  bad")
            a("addi r3, 1")
        a.label("pulse")
        next_run(0, "the next active run")
        a("ldx  r2, 1:[r3]", "and the idle run after it")
        if by:
            a(f"cmpi r4, {one[0]}")
            a("jnz  bad")
        which, other = ("r4", "r2") if by == 0 else ("r2", "")
        a(f"cmpi {which}, {one[by]}")
        a("jz   one1")
        a(f"cmpi {which}, {zero[by]}")
        a("jnz  bad")

        def the_other_run(slots, name):
            if other:
                a(f"cmpi {other}, {slots}")
                if tail:
                    a("jnz  bad")
                else:
                    a(f"jz   {name}")
                    a(f"test {other}, {other}", "the last bit: its idle run is the silence")
                    a("jnz  bad")
                    a.label(name)

        the_other_run(zero[1], "zero2")
        bit(0)
        a("jmp  pulse1")
        a.label("one1")
        the_other_run(one[1], "one2")
        bit(1)
        a.label("pulse1")
        a("addi r3, 1")
        a("jmp  pulse")
    elif code == "pairs":
        a.part("The place of an active slot among four is worth two bits.")
        a("ldi  r0, 3")
        a("ldi  r1, 0", "the place of the next slot")
        a.label("idle")
        a("add  r1, r4")
        a("and  r1, r0")
        a("addi r3, 1")
        next_run(0, "the next active run")
        a.label("active")
        a("mov  r2, r1")
        a("addi r2, -2", "C = the bit worth 2")
        a("call take")
        a("mov  r2, r1")
        a("shr  r2", "C = the bit worth 1")
        a("call take")
        a("addi r1, 1")
        a("and  r1, r0")
        a("djnz r4, active")
        next_run(1, "the next idle run")
        a("jmp  idle")
    a.label("over")


def stuff_on(sheet):
    return sheet.get("stuff", "none") != "none"
