# 녹음 하나를 sigrok 의 해독기에 읽혀 선마다 항목(바이트, 프레임, 부호)의 목록으로 바꾸는 모듈
# SPDX-License-Identifier: Apache-2.0
"""What sigrok reads in a recording: {wire or bus: [(item, first sample, last sample)]}. RULE.md says what an item is."""
import re
import subprocess


def ask(rec, decoder, rows):
    """[(first sample, last sample, text)] that a decoder writes in these rows. "{scl}" in `decoder` becomes the name of the wire."""
    if rec.changed or any("\n" in rec.names[w] for w in rec.wires.values()):     # sigrok-cli cannot address a name with a line break
        source = ["-I", f"binary:samplerate={rec.rate}:numchannels={8 * rec.size}", "-i", rec.raw()]
        names = rec.wires
    else:
        source, names = ["-i", rec.file], {k: rec.names[w] for k, w in rec.wires.items()}
    p = subprocess.run(["sigrok-cli", *source, "-P", decoder.format(**names), "-A", rows, "--protocol-decoder-samplenum"],
                       capture_output=True, text=True, errors="replace", timeout=600)
    at_its_end = p.returncode == -6 and p.stderr.startswith("free(): invalid pointer") and decoder.startswith("graycode")
    if not at_its_end and (p.returncode or p.stderr.strip()):                    # the graycode decoder crashes after its last output
        raise RuntimeError(f"sigrok-cli {p.returncode}: {p.stderr.strip()[:300]}")
    return [(int(m[1]), int(m[2]), m[3]) for m in re.finditer(r"^(\d+)-(\d+) \S+?-1: (.*)$", p.stdout, re.M)]


def uart(rec):
    baud, form = rec.settings.split()
    bit, parity, out = rec.rate / int(baud), {"n": "none", "o": "odd", "e": "even"}[form[1]], {}
    for role in rec.wires:
        got = []                                           # [value, parity error, framing error, first sample, last sample]
        for s, e, t in ask(rec, f"uart:rx={{{role}}}:baudrate={baud}:data_bits={form[0]}:parity={parity}",
                           "uart=rx-data:rx-parity-err:rx-warnings"):
            if re.fullmatch("[0-9A-F]{2}", t):
                got.append([int(t, 16), 0, 0, s, e])
            elif got and t == "Parity error" and abs(s - got[-1][4]) < bit / 2:
                got[-1][1] = 1
            elif got and t == "Frame error" and abs(s - got[-1][4] - (parity != "none") * bit) < bit / 4 + 1:
                got[-1][2] = 1
        out[role] = [("BRK" if f and v == 0 and (parity == "none" or p == (parity == "odd")) else f"{v:02x}" + " P" * p + " F" * f, s, e)
                     for v, p, f, s, e in got]
    return out


def i2c(rec):
    out = []
    for s, e, t in ask(rec, "i2c:scl={scl}:sda={sda}:address_format=unshifted",
                       "i2c=start:repeat-start:stop:ack:nack:address-read:address-write:data-read:data-write"):
        if t in ("Start", "Start repeat", "Stop"):
            out.append(({"Start": "S", "Start repeat": "Sr", "Stop": "P"}[t], s, e))
        elif m := re.fullmatch(r"(Address|Data) (?:read|write): ([0-9A-F]{2})", t):
            out.append((m[1][0] + m[2].lower(), s, e))
        elif t in ("ACK", "NACK") and out and len(out[-1][0]) == 3:
            out[-1] = (out[-1][0] + {"ACK": "+", "NACK": "-"}[t], out[-1][1], e)
    return {"bus": [x for x in out if not re.fullmatch("[AD][0-9a-f]{2}", x[0])]}      # a byte without its ninth clock is none


def nec(rec):
    out, b = [], []
    for s, e, t in ask(rec, "ir_nec:ir={ir}", "ir_nec=addr:addr-inv:cmd:cmd-inv:repeat-code:warnings"):
        if t.startswith("Repeat"):
            out.append(("repeat", s, e))
            b = []
        elif m := re.fullmatch(r"(Address|Command)# error: 0x(..)(..)", t):
            # the decoder gives up a frame whose check byte is not the inverse: " *" says that only the bytes it has shown count
            shown = [x for _, x in b][:2 if m[1] == "Command" else 0] + [m[3].lower(), m[2].lower()]
            out.append((" ".join(shown) + " *" * (m[1] == "Address"), b[0][0] if b else s, e))
            b = []
        elif m := re.fullmatch(r"(\S+): 0x([0-9A-F]+)", t):
            b = (b if m[1] != "Address" else []) + [(s, m[2].lower())]
            if m[1] == "Command#":
                out.append((" ".join(x for _, x in b), b[0][0], e))
                b = []
    return {"ir": out}


def rc5(rec):
    out, d = [], {}
    for s, e, t in ask(rec, "ir_rc5:ir={ir}", "ir_rc5=togglebit-0:togglebit-1:address:command"):
        m = re.match(r"(Togglebit|Address|Command): (\d+)", t)
        d[m[1]] = int(m[2])
        d.setdefault("s", s)
        if m[1] == "Command":
            out.append((f"t{d['Togglebit']} a{d['Address']} c{d['Command']}", d["s"], e))
            d = {}
    return {"ir": out}


def rc6(rec):
    out, d = [], {}
    for s, e, t in ask(rec, "ir_rc6:ir={ir}", "ir_rc6=sync:field:togglebit:address:command"):
        if t.startswith("Sync"):
            d = {"s": s}
        elif m := re.match(r"(Field|Toggle|Address|Data): ([0-9A-F]+)", t):
            d[m[1]] = int(m[2], 16)
            if m[1] == "Data":
                out.append((f"t{d['Toggle']} a{d['Address']:02x} c{d['Data']:02x}" if d["Field"] == 0 else f"mode {d['Field']}", d["s"], e))
                d = {"s": s}
    return {"ir": out}


def can(rec):
    out, d = [], {}
    for s, e, t in ask(rec, f"can:can_rx={{rx}}:nominal_bitrate={rec.settings}", "can=data:id:full-id:ide:rtr:dlc:crc-sequence"):
        v = t.split(": ", 1)[1]
        n = re.search(r"0x([0-9a-f]+)", v)
        if t.startswith("Identifier:"):
            d = {"id": f"{int(n[1], 16):03x}", "data": "", "s": s, "rtr": False}
        elif t.startswith("Full"):
            d["id"] = f"{int(n[1], 16):08x}"
        elif t.startswith("Remote"):
            d["rtr"] = "remote" in v
        elif t.startswith("Data length"):
            d["dlc"] = int(v)
        elif t.startswith("Data byte"):
            d["data"] += f"{int(n[1], 16):02x}"
        elif t.startswith("CRC") and "dlc" in d:
            out.append((d["id"] + " remote" * d["rtr"] + f" dlc{d['dlc']} {d['data']}", d["s"], e))
            d = {}
    return {"bus": out}


def qi(rec):
    out, b = [], []
    for s, e, t in sorted(ask(rec, "qi:qi={qi}", "qi=bytes-data:packets-checksum-ok:packets-checksum-err"), key=lambda x: (x[1], "sum" in x[2])):
        if "hecksum" in t:
            out.append((" ".join(x for _, x in b[:-1]) if "OK" in t else "BAD", b[0][0] if b else s, e))
            b = []
        else:
            b.append((s, t.lower()))
    return {"qi": out}


def i2s(rec):
    fall = next(k for k, v in rec.changes(rec.wires["ws"])[1:] if not v)         # the program begins with the first left word after this
    got = ask(rec, "i2s:sck={sck}:ws={ws}:sd={sd}", "i2s=left:right")            # "Left channel: 12345678": its upper 16 bits
    return {"bus": [(t[0] + t.split(": ")[1][:-4][-4:].zfill(4), s, e) for s, e, t in got if s >= fall]}


def wiegand(rec):
    got = ask(rec, "wiegand:d0={d0}:d1={d1}", "wiegand=state")
    return {"bus": [(m[1], s, e) for s, e, t in got if (m := re.search(r"bits ([01]+)", t))]}


def ps2(rec):
    out = []
    for s, e, t in ask(rec, "ps2:clk={clk}:data={data}", "ps2=word:parity-ok:parity-err"):
        if t.startswith("Data"):
            out.append((t.split()[1].lower(), s, e))
        elif t.startswith("Parity e"):
            out[-1] = (out[-1][0] + " P", *out[-1][1:])
    return {"bus": out}


def pt2262(rec):
    """A code counts once per transmission, when it came three times in a row (docs/ook.md)."""
    out, b, words, end = [], [], [], None
    for s, e, t in ask(rec, "rc_encode:data={data}", "rc_encode=bit-0:bit-1:bit-f:bit-U:bit-sync"):
        if t != "Sync":
            b.append((s, {"0": "00", "1": "11", "f": "01", "U": "10"}[t]))
            continue
        if len(b) == 12:
            if end is not None and (b[0][0] - end) / rec.rate > 510 * 25e-6:     # the gap that ends a transmission for the program
                words = []
            words.append(f"{int(''.join(x for _, x in b), 2):06x}")
            end = e
            if words[-3:] == words[-1:] * 3 and words.count(words[-1]) == 3:
                out.append((words[-1], b[0][0], e))
        b = []
    return {"data": out}


def graycode(rec):
    return {"bus": [(t, s, e) for s, e, t in ask(rec, "graycode:d0={a}:d1={b}", "graycode=count")]}


READ = {"uart": uart, "dmx512": uart, "i2c": i2c, "ir_nec": nec, "ir_rc5": rc5, "ir_rc6": rc6, "can": can, "qi": qi, "i2s": i2s,
        "wiegand": wiegand, "ps2": ps2, "rc": pt2262, "graycode": graycode}


def read(rec):
    return READ[rec.cls](rec)
