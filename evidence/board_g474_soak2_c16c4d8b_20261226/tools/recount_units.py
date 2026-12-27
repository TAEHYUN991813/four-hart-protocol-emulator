#!/usr/bin/env python3
# G474 하드웨어 장치 시험의 두 번째 세기: 판정기와 코드를 나누지 않고 원 기록의 줄을 낱말로 잘라 시험마다 표 한 줄과 PASS/FAIL 을 냄
"""usage: recount_units.py <plan.tsv> <folder with the PC records> <folder with the board logs> [--json FILE]
A row a line: name, verdict, messages or characters right of all, what went wrong. Last line: UNITS_RECOUNT PASS|FAIL <rows that pass> of <rows>, controls <noticed> of <all>.
It reads the raw lines only; it does not import or call the judge."""
import json, sys


def words(line):
    """'a=1 b=0x2 c=-' -> {'a': 1, 'b': 2}"""
    d = {}
    for w in line.replace(",", " ").split():
        k, eq, v = w.partition("=")
        if eq:
            try:
                d[k] = int(v, 0)
            except ValueError:
                pass
    return d


def pick(path, key):
    try:
        t = open(path, encoding="utf8", errors="replace").read()
    except OSError:
        return []
    return [l[l.find(key) + len(key):].strip() for l in t.split("\n") if key in l]


def uart(kind, pc, bd, pa, ba):
    runs = [l.split() for l in pick(pc, "ECHO ") if "U_ECHO" in l]
    asked = pa.split()[5:]
    if len(runs) != len(asked) // 2 or not pick(bd, "LATE "):
        return None
    all_, right, flags = 0, 0, 0
    for r, n in zip(runs, asked[0::2]):
        w = words(" ".join(r))
        all_ += int(n)
        if w.get("sent") == int(n):
            right += max(0, w["got"] - w["bad"]) if w["got"] <= int(n) else 0
        flags += w["pe"] + w["fe"] + w["ne"] + w["ore"]
    mem = [int(x, 16) for x in __import__("textwrap").wrap(pick(bd, "WATCH 00:")[-1], 2)]
    chip = mem[7] + mem[9] + mem[10] + mem[11] + mem[12]
    late = sum(int(x) for x in pick(bd, "LATE ")[-1].split())
    f = pa.split()
    bits = int(ba[2:6], 16)
    asis = {"8N1": 0, "8O1": 1, "8E1": 2}[f[2]] == int(ba[8:10], 16) and abs(144e6 / int(f[1]) * bits * 40e-9 - 1) < 0.005
    w = [words(" ".join(r)) for r in runs]
    if kind == "good":
        return right == all_ and not flags and not chip and not late and asis, all_, right, "flags %d, chip errors %d, late %d%s" % (flags, chip, late, "" if asis else ", the two sides were set differently")
    if kind == "parity":
        return all(x["got"] and x["pe"] == x["got"] and not x["fe"] for x in w), all_, right, "parity errors %d" % sum(x["pe"] for x in w)
    if kind == "bit":
        return all(x["bad"] for x in w) and not flags, all_, right, "wrong characters %d" % sum(x["bad"] for x in w)
    return any(x["fe"] or x["ne"] for x in w), all_, right, "framing and noise errors %d" % sum(x["fe"] + x["ne"] for x in w)


def can(kind, pc, bd, pa, ba, rate=None):
    g, l, s = pick(pc, "C_RUN "), pick(bd, "CAN_LIST "), [x for x in pick(bd, "CAN_STATE done ") if x[:4] != "None"] or pick(bd, "CAN_STATE end ")
    if not g or g[-1].startswith("fail") or (kind in ("good", "arb") and not (l and s)):
        return None
    g = words(g[-1])
    _, n_g, s_g, n_c, s_c = [int(x) for x in pa.split()[:5]]
    all_ = n_g + n_c
    if kind == "crc":
        return bool(g["lec"] & 1 << 6) and g["rx"] == 0, all_, g["rx"], "error codes 0x%02x" % g["lec"]
    if kind == "speed":
        return g["rx"] + g["tx_ok"] == 0 and g["lec"] > 0, all_, 0, "error codes 0x%02x" % g["lec"]
    if kind == "yield":
        k = pick(bd, "CAN_COUNT records ")
        ahead = [g.get(x) for x in ("first_low", "first_high")]
        return (not [w for w in k[-1].split() if w[:3] == "21:"] and g["rx_bad"] + g["lec"] == 0 and ahead == [0, 0], all_, g["rx"] + g["tx_ok"], "frames of the chip that went before a waiting frame of the G474: %s" % ahead) if k and l else None
    c, z = words(l[-1]), words(s[-1].replace("late=", "late=0b"))
    b = [int(x) for x in ba.split()[:5]]
    unread = c["tx_drop"] + c["rx_miss"] + c["rx_left"]          # frames whose record the host was too slow to take
    wrong = g["tx_left"] + g["rx_bad"] + g["rx_extra"] + g["lost"] + g["busoff"] + c["tx_bad"] + c["tx_left"] + c["rx_bad"] + (0 if kind == "arb" else c["rx_miss"] + c["rx_left"] + c["diffs"])
    errs = g["lec"] + g["tec_max"] + g["rec_max"] + z["TEC"] + z["REC"] + z["BUSOFF"] + z["late"]
    same = [b[0], b[3], b[4], b[1], b[2]] == [int(x) for x in pa.split()[:5]] and b[0] == rate
    right = min(g["rx"] - g["rx_bad"], n_c) + min(g["tx_ok"], n_g)          # each frame as the other side took it: received, or acknowledged by the chip
    lost = [w for w in pick(bd, "CAN_COUNT records ")[-1].split() if w.startswith("21:")]
    known = min(unread, 255) == z["OVR"] or "f0=" in ba and unread < z["OVR"]      # with the receive filter the chip also counts dropped frames that nobody waits for
    ok = right == all_ == c["tx_ok"] + c["rx_ok"] + unread + c.get("rx_filt", 0) and not wrong and not errs and same and known
    if kind == "arb":
        ok = ok and (int(lost[0][3:]) if lost else 0) == c.get("lost_low") and c.get("lost_high") == 0      # each loss the host saw against a lower identifier
        ok = ok and g.get("first_high") == 0 and min(g.get("first_low", 0), z.get("LOST", 0)) >= 30
        return bool(ok), all_, right, "wrong or lost %d, error codes and counters %d, records not taken in time %d; the chip's frame first %s times (higher identifier: %s), arbitrations lost by the chip %s" % (
            wrong, errs, unread, g.get("first_low"), g.get("first_high"), z.get("LOST"))
    return bool(ok), all_, right, "wrong or lost %d, error codes and counters %d, records not taken in time %d, arbitrations lost by the chip %s%s" % (wrong, errs, unread, lost[0][3:] if lost else 0, "" if same else ", the two sides were set differently")


def by_chance(seed, n):
    """How many messages of the row with the planted SMBus polynomial (x^8 + x^2 + 1 for x^8 + x^2 + x + 1) carry the right code all the same: writes, reads."""
    def stream(x):
        while True:
            x ^= x << 13 & 0xFFFFFFFF
            x ^= x >> 17
            x ^= x << 5 & 0xFFFFFFFF
            yield x

    def rest(m, p):          # of the message with eight zeros behind it, divided by the polynomial
        v = int(m, 16) << 8
        for k in range(v.bit_length() - 1, 7, -1):
            v ^= p << k - 8 if v >> k & 1 else 0
        return v
    w, r, l = (stream(seed ^ k) for k in (0, 0xA5A5A5A5, 0x3C3C3C3C))
    writes, reads = [], []
    for _ in range(n):
        writes.append("8410%02x" % (next(w) & 255))
        reads.append("842085%02x" % (next(r) & 255))
        k = 1 + next(l) % 16
        writes.append("8430%02x" % k + "".join("%02x" % (next(w) & 255) for _ in range(k)))
    return [sum(rest(m, 0x105) == rest(m, 0x107) for m in x) for x in (writes, reads)]


def i2c(kind, pc, bd, pa, ba):
    g, c, z = pick(pc, "I_SERVE ms="), pick(bd, "I2C_BOARD_COUNTS "), pick(bd, "I2C_BOARD_STATUS ")
    if not g or not c or not z:
        return None
    g, c, z = words("ms=" + g[-1]), words(c[-1]), z[-1].split()
    late = int(z[z.index("late1") + 1]) + (int(z[z.index("late0") + 1]) if pa.startswith("smb") else 0)     # i2c: the target holds the clock longer than the half period of hart 0
    o = dict(x.split("=") for x in ba.split())
    n = int(o["n"])
    bus = g["berr"] + g["arlo"] + g["ovr"] + g["unk"] + c["timeout"] + late
    same = o["seed"] == pa.split()[3]
    if kind in ("good", "pec") and pa.startswith("smb"):
        ok = c["wb"] == c["rb"] == c["bw"] == g["rb"] == g["bw"] == n and c["st_a0"] == 3 * n and g["rx_bad"] + c["r_bad"] + bus == 0 and c["probe_ack"] == 1
        extra = 1 if kind == "pec" else 0
        return ok and same and g["pecerr"] == extra and (c["ctl"] == 0xA2 if extra else c["ctl"] == 0) and g["wb"] == n + 1 + extra, 3 * n, c["st_a0"], "wrong codes seen by the G474 %d, wrong bytes %d, bus errors %d" % (g["pecerr"], g["rx_bad"] + c["r_bad"], bus)
    if kind == "good":
        ok = c["ack"] == n and g["msgs"] - 1 == n and g["aw"] - 1 == c["w_msgs"] and g["ar"] == c["r_msgs"] == g["nackf"] and g["rx"] - 1 == c["w_bytes"] and g["tx"] - 1 == c["r_bytes"] and c["r_msgs"] > 0
        bad = g["rx_bad"] + c["r_bad"] + c["nack"] + c["other"] + g["pecerr"]
        return ok and same and not bad and not bus and c["probe_ack"] == 1 and pa.startswith("i2c"), n, c["ack"], "bytes %d, wrong %d, bus errors %d" % (c["w_bytes"] + c["r_bytes"], bad, bus)
    if kind == "addr":
        return c["nack"] == n and g["msgs"] + g["aw"] + g["ar"] + c["ack"] + c["probe_ack"] == 0, n, c["ack"], "refused %d" % c["nack"]
    if kind == "nack":
        return c["r_bad"] > 0 and not g["rx_bad"] and c["ack"] == n, n, c["ack"], "wrong bytes read %d" % c["r_bad"]
    a, b = by_chance(int(o["seed"], 16), n)          # these the other side has to take, and refuse all others
    ok = a + b < n and [c["st_a0"], c["st_a6"], c["st_a7"], g["pecerr"]] == [a + b, 2 * n - a, n - b, g["pec_rx"] - a]
    return ok, 3 * n, 0, "codes with the wrong polynomial refused by the G474 %d of %d, by the chip %d of %d; right by chance %d" % (g["pecerr"], g["pec_rx"], c["st_a7"], n, a + b)


def spi(kind, pc, bd, pa, ba, mode=None, khz=None):
    s = dict((l.split()[0], words(l)) for l in pick(pc, "SUM "))
    w, f, late = pick(bd, "WATCH 00:"), pick(bd, " FIFO "), pick(bd, "LATE ")
    if len(s) != 5 or not (w and f and late) or not all(k in s for k in ("READ8", "READ16", "READBAD", "WRITE8", "WRITE16")):
        return None
    a = pa.split()
    n, x = int(a[3]) if len(a) > 3 else 1, int(a[2], 16)
    if kind in ("mode", "level"):
        return s["READ8"]["bad"] > 0 < s["READ16"]["bad"], n * 5, 0, "wrong bytes read %d" % (s["READ8"]["bad"] + s["READ16"]["bad"])
    # the registers of the chip at the end, area by area: (start, seed, first byte of the CRC, its polynomial, its bytes, what the last bit is turned by)
    m, wrong, seen = bytes.fromhex(w[-1]), 0, set()
    for at, k, head, poly, size, turn in ((0x00, 0, 0x00, 0x107, 1, 0), (0x11, 1, 0x00, 0x18005, 2, 0), (0x23, 2, 0x00, 0x107, 1, 1), (0x40, 3, 0x40, 0x107, 1, 0), (0x58, 4, 0x58, 0x18005, 2, 0)):
        r, v = x + k, [head]
        for i in range(16):
            r = (r ^ r << 13) & 0xFFFFFFFF
            r ^= r >> 17
            r = (r ^ r << 5) & 0xFFFFFFFF
            v.append(r % 256)
        rest = int.from_bytes(bytes(v), "big") << 8 * size          # the CRC as the rest of a long division
        for b in range(rest.bit_length() - 1, 8 * size - 1, -1):
            if rest >> b & 1:
                rest ^= poly << b - 8 * size
        area = bytes(v[1:]) + (rest ^ turn).to_bytes(size, "big")
        wrong += sum(p != q for p, q in zip(m[at:at + len(area)], area))
        seen |= set(range(at, at + len(area)))
    wrong += sum(m[i] != 0xEE for i in range(128) if i not in seen)
    bad = sum(v["bad"] + v["cmd"] + v["ovr"] + v["modf"] + v["miso_nonzero"] for v in s.values()) + sum(s[k]["crcerr"] for k in s if k != "READBAD")
    ok = not bad and not wrong and all(v["n"] == n for v in s.values()) and s["READBAD"]["crcerr"] == n and f[-1] == "-" and set(late[-1].split()) == {"0"}
    return ok and mode == "m" + a[0] and round(144000 / 2 ** (int(a[1]) + 1)) == int(khz), n * 5, sum(v["n"] for v in s.values()) if not bad else 0, "bytes %d, wrong %d, registers wrong at the end %d, planted CRC errors seen %d of %d" % (sum(v["bytes"] for v in s.values()), bad, wrong, s["READBAD"]["crcerr"], n)


def low_bytes(x, n):
    r = b""
    while len(r) < n:
        x = (x ^ x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x = (x ^ x << 5) & 0xFFFFFFFF
        r += bytes([x % 256])
    return r


def lin(kind, pc, bd, pa, ba, baud=None):
    """Every frame from its identifier alone: who sends it, how long it is and which checksum it has are read from the table that the chip was given."""
    a, first, t, c, late = pa.split(), pick(bd, " table "), pick(bd, "TABLE a0:"), pick(bd, "COUNT 0a:"), pick(bd, "LATE ")
    lines = [l.split() for k in ("RECV ", "SEND ") for l in pick(pc, k) if not l.startswith("fid")]
    if len(lines) != 7 * int(a[2]) or not (first and t and c and late):
        return None
    start, end, c = bytes.fromhex(first[-1]), bytes.fromhex(t[-1]), bytes.fromhex(c[-1])
    entry = {start[i] & 63: i for i in range(0, len(start), 10)}
    right = refused = other = 0
    for l in lines:
        w, h = words(" ".join(x for x in l if x[:3] not in ("dat", "cs="))), dict(x.split("=") for x in l if x[:3] in ("dat", "cs="))
        i = entry.get(w.get("fid", 255) & 63)
        if i is None:
            other += 1
            continue
        n, sends = start[i + 1], start[i] >> 6 & 1
        want = start[i + 2:i + 2 + n] if sends else low_bytes(int(a[1], 16) + 256 * int(l[0]) + 16 + i // 10, n)
        fid = start[i] & 63
        odd = lambda m: bin(fid & m).count("1") & 1
        head = 0 if start[i] >> 7 else fid + 64 * odd(0b010111) + 128 * (1 - odd(0b111010))
        clean = w["lbdf"] == w["hdr"] == w["fe"] == 1 and not w["fe_other"] + w["ne"] + w["ore"]
        good = h["data"] == want.hex() and (sum(want) + head + int(h["cs"], 16)) % 255 == 0 and clean and (w["got"] == n + 1 if sends else not w["echo_bad"])
        if sends and not w["cs_ok"]:
            refused += 1
            good = good and fid == 0x12         # the chip answers it with the other kind of checksum
        elif fid == 0x12:
            good = False
        right += good
        if not sends and int(l[0]) == int(a[2]) - 1:
            start = start[:i + 2] + want + start[i + 2 + n:]         # what the chip has to hold at the end
    count, bit = 7 * int(a[2]), int.from_bytes(c[:2], "big")
    ok = right == count and refused == int(a[2]) and start == end and c[4] == c[5] == count % 256 and not c[6] and not late[-1].strip("0 ")
    note = "refused by the G474 %d (of them wanted %d), frames without an answer %d, bit time measured by the chip %d ticks" % (refused, int(a[2]), other, bit)
    if kind == "carry":
        return right < count and refused > int(a[2]) and not other, count, right, note
    return ok and abs(bit * 40e-9 * int(baud) - 1) < 0.005 and abs(144e6 / int(a[0]) / int(baud) - 1) < 1e-6, count, right, note


def card(kind, pc, bd, pa, ba, *_):
    """Every answer against the line before it, in which the PC script had written what the card should say."""
    want, first, last, right, all_ = None, None, None, 0, 0
    for l in open(pc, encoding="utf8", errors="replace"):
        w = l.split()
        if w[:1] == ["WANT"]:
            want = dict(x.split("=") for x in w[2:])
            last = want.get("file_after", last)
        elif w[:1] == ["ANS"] and w[1] in ("K_ATR", "K_APDU", "NONE"):
            all_ += 1
            got = dict(x.split("=") for x in w if "=" in x)
            if want is None:                    # the reset after the last round has no line of its own
                want = {"atr": first}
            first = first or want.get("atr")
            right += w[2] == "ok" and all(got.get(k) == want[k] for k in ("atr", "sw", "procs", "data", "n") if k in want) and got["pe"] == got["fe"] == "0"
            want = None
    st, e, f = pick(pc, "ANS K_STAT "), pick(bd, "CARD_BOARD_END_CNT "), pick(bd, "CARD_BOARD_FILE now=")
    rounds = int(dict(x.split("=") for x in pa.split()).get("rounds", 1))
    if not (st and e and f) or all_ != 8 * rounds + 1:
        return None
    g, c = words(st[-1]), words(e[-1])
    bad = [g[k] for k in ("pe", "fe", "ne", "ore", "txfe", "timeouts")] + list(c.values())
    note = "errors counted by the G474 %d, by the card %d, characters the card repeated %d" % (sum(bad[:6]), c["perr"] + c["fail"], c["rep"])
    if kind == "wrong parity":
        return g["pe"] > 0 < c["rep"] and right < all_, all_, right, note
    return right == all_ and not any(bad) and f[-1].split()[0] == last and pa.split()[0] == ba.split()[0], all_, right, note


def states(x, n):
    r = []
    for _ in range(n):
        for k in (13, -17, 5):
            x = (x ^ (x << k if k > 0 else x >> -k)) & 0xFFFFFFFF
        r.append(x)
    return r


def smbt(kind, pc, bd, pa, ba, khz=None):
    """The chip as SMBus device: each register against the last round that wrote it."""
    g, e, c, m = pick(pc, "B_SESS "), pick(pc, "B_BAD "), pick(bd, "SMBT_BOARD_COUNTS "), pick(bd, "SMBT_BOARD_REGS ")
    a = pa.split()
    if not (g and c and m) or (a[4] != "-") != bool(e):
        return None
    g, c, n, x = words(g[-1]), words(c[-1]), int(a[3]), int(a[2], 16)
    regs, st = bytes.fromhex(m[-1].split("A0:")[1][:96]), states(x, 2 * n)
    want = {i: 0xEE for i in range(48)}
    if kind == "good":
        for j in range(min(16, n)):
            k = (n - 1 - j) // 16 * 16 + j          # the last round for register j
            want[2 * j], want[2 * j + 1], want[32 + j] = st[2 * k] % 256, st[2 * k] // 256 % 256, st[2 * k + 1] % 256
    differ = sum(regs[i] != v for i, v in want.items())
    sent = g["ww"] + g["rw"] + g["wb"] + g["rb"]
    refused = g["ww_nack"] + g["rw_nack"] + g["wb_nack"] + g["rb_nack"]
    errs = g["rw_bad"] + g["rb_bad"] + g["pecerr"] + g["berr"] + g["arlo"] + g["tmo"] + c["c_to"] + c["late0"] + c["late1"]
    note = "refused %d, errors %d, registers wrong at the end %d, wrong codes refused by the chip %d" % (refused, errs, differ, c["c_pec"])
    if kind == "addr":
        return refused == sent == 4 * n and not errs + differ + c["c_wr"] + c["c_pec"], sent, sent - refused, note
    e = words(e[-1])
    ok = sent == 4 * n and not refused + errs + differ and e["ww_st"] == e["wb_st"] == e["same"] == 1 and (e["ww_sent"], e["wb_sent"], e["pecerr"]) == (3, 2, 0)
    return ok and (c["c_wr"] - 2 * n) % 256 == 0 and c["c_pec"] == 2 and a[1] == "42" and int(a[0]) == khz, sent, sent - refused - g["rw_bad"] - g["rb_bad"], note


def dmx(kind, pc, bd, pa, ba):
    a, m, late = pa.split(), pick(bd, "DATA 00:"), pick(bd, "LATE ")
    if not (m and late):
        return None
    m, late, slots = bytes.fromhex(m[-1]), late[-1].split() != ["0", "0"], int(a[4] if a[0] == "rx" else a[3])
    if a[0] == "tx":
        f = pick(pc, " D_RECV ")
        if len(f) != int(a[5]):
            return None
        w, n = [words(l) for l in f], int(a[4])
        at = [x[10:] for l in f for x in l.split() if x.startswith("first_bad=")]
        odd = sum(x[k] for x in w for k in ("short", "long", "fe_other", "ne", "ore", "sc_bad"))
        bad, all_ = sum(x["bad"] for x in w), n * len(w)
        span = [x[k] for x in w for k in ("per_min", "per_max")]
        set_ = ((1 + slots) * 11 + m[1] + m[2] + m[3]) * 4
        note = "wrong slots %d, other errors %d, break to break %d to %d us (set %d)" % (bad, odd, min(span), max(span), set_)
        whole = [x["pkts"] for x in w] == [x["brk"] - 1 for x in w] == [n] * len(w)
        if kind == "slot":
            return whole and not odd and set(at) == {"0:300"} and bad == all_, all_, 0, note
        if kind == "bit":
            return min(x["bad"] + x["fe_other"] + x["short"] + x["long"] for x in w) > 0, all_, 0, note
        return whole and not odd + bad + late and max(abs(v - set_) for v in span) <= 2 and m[4] * 256 + m[0] == slots, all_, all_ if not bad else 0, note
    s, c = [l.split(" D_SEND ") for l in pick(pc, "SEND ") if " D_SEND " in l], pick(bd, "CHAN 1:")
    if [x[0] for x in s] != ["main", "min_92_12", "ctl_brk60", "ctl_sc_cc"] or not c:
        return None
    w, n = [words(x[1]) for x in s], int(a[5])
    right = sum(p == q for p, q in zip(bytes.fromhex(c[-1]), low_bytes(int(a[2], 16), slots)))
    short = [x["brk_meas"] // 144 for x in w]
    asis = [x["pkts"] for x in w] == [n, 1, 1, 1] and all(x["bytes"] == x["pkts"] * (slots + 1) for x in w) and all(b <= v <= b + 5 for v, b in zip(short, (176, 92, 60, 176)))
    return asis and right == slots and tuple(m[7:10]) == ((n + 1) % 256, 1, 0) and not late, n + 1, m[7] if right == slots else 0, "packets taken %d of %d and none of the two that are not for it, other start codes %d, slots of the last one right %d of %d" % (m[7], n + 1, m[8], right, slots)


def rest16(b):
    r = 65535
    for v in b:
        for i in range(8):
            r = r >> 1 ^ (40961 if (r ^ v >> i) & 1 else 0)
    return r


def modbus(kind, pc, bd, pa, ba, baud=None):
    """Every answer against a table of the registers that is kept from the requests before it; its CRC as the rest over the whole frame."""
    q, c, m, late, first = [l.split() for l in pick(pc, "REQ ")], pick(bd, "COUNT 00:"), pick(bd, "REGS a0:"), pick(bd, "LATE "), pick(bd, " words, brr ")
    a = pa.split()
    if len(q) != 13 * int(a[1]) or not (c and m and late and first):
        return None
    store, right, chars, pe, other, n = {k: 256 * k + (k ^ 0x5A) for k in range(48)}, 0, 0, 0, 0, [0] * 6
    for l in q:
        name, bad, req, w = l[1], l[2] != "0", bytes.fromhex(l[3]), words(" ".join(l[4:-1]))
        got = bytes.fromhex(l[-1][5:].replace("-", ""))
        who, fn, at, v = req[0], req[1], int.from_bytes(req[2:4], "big"), int.from_bytes(req[4:6], "big")
        chars, pe, other = chars + w["got"], pe + w["pe"], other + w["fe"] + w["ne"] + w["ore"]
        n[2 if bad else 1] += 1
        if not bad and who != 2:
            n[4] += 1
            if fn == 6: store[at] = v
            if fn == 16: store.update({at + i: int.from_bytes(req[7 + 2 * i:9 + 2 * i], "big") for i in range(v)})
        if bad or who != 1:
            right += got == b""
            continue
        body = got[:-2]
        if name[:2] == "ex":
            n[3] += 1
            good = body == bytes([1, fn + 128, int(name[2:4])])
        elif fn == 3:
            good = body[:3] == bytes([1, 3, 2 * v]) and [int.from_bytes(body[i:i + 2], "big") for i in range(3, len(body), 2)] == [store[at + i] for i in range(v)]
        else:
            good = body == req[:6]
        right += good and rest16(got) == 0 and w["crc_ok"] == w["rto"] == 1 and w["got"] == len(got)
    held = b"".join(store[k].to_bytes(2, "big") for k in range(48)) == bytes.fromhex(m[-1])
    counted = [x % 256 for x in n] == list(bytes.fromhex(c[-1])) and n[1:5] == [12 * int(a[1]), int(a[1]), 3 * int(a[1]), 11 * int(a[1])]
    note = "characters answered %d, parity errors %d, other errors %d, registers %s, counters of the chip %s" % (chars, pe, other, "right" if held else "wrong", "right" if counted else "wrong")
    whole = right == len(q) and held and counted and not other and late[-1].split() == ["0", "0"] and first[-1].split(",")[0] == a[0]
    if kind == "parity":
        return whole and pe == chars > 0, len(q), right, note
    return whole and not pe and round(144e6 / int(a[0])) == baud, len(q), right, note


def pbspi(kind, pc, bd, pa, ba, mode=None, khz=None):
    a, c = pa.split(), pick(bd, "SPIDPB_BOARD_COUNTS ")
    rd, wr = [l.split() for l in pick(pc, " S_READ ")], [words(l) for l in pick(pc, " S_WRITE ")]
    n, x = int(a[3]), int(a[2], 16)
    if not c or len(rd) != n or len(wr) != n:
        return None
    c, w = words(c[-1]), [words(" ".join(v for v in l if v[:5] not in ("data=", "cmd=0", "crc=1"))) for l in rd]
    right = sum(l[-1][5:] == low_bytes(x + 2 * k, 16).hex() for k, l in enumerate(rd))
    codes, bad = sum(v["crcerr"] for v in w), sum(v["bad"] + v["ovr"] + v["modf"] for v in w)
    wrong = sum(v["miso_nonzero"] + v["crcerr"] + v["ovr"] + v["modf"] for v in wr) + c["cmd_bad"] + c["w_bad"] + c["w_crc_bad"] + c["late"] + abs(c["frames"] - 2 * n) + abs(c["writes"] - n)
    note = "reads right %d of %d, wrong codes %d, errors at the chip and in the writes %d" % (right, n, codes, wrong)
    if kind == "mode":
        return right == 0 and min(v["bad"] for v in w) > 0, 2 * n, 0, note
    ok = right == n and not bad + wrong and ba.split()[0] == "seed=" + a[2] and all(v[1].strip("0") == "cmd=" for v in rd)
    if kind == "crc":
        return ok and codes == 1, 2 * n, 2 * n - 1, note
    return ok and not codes and mode == "m" + a[0] and round(144000 / 2 ** (int(a[1]) + 1)) == int(khz), 2 * n, right + n if not wrong else right, note


def sender(kind, pc, bd, pa, ba, mode=None, khz=None):
    got, sent, head, end = pick(pc, " Y_SERVE ms="), pick(bd, "SPIC_BOARD_COUNTS "), pick(bd, "SPIC_BOARD_READY "), pick(bd, "SPIC_BOARD_STATUS ")
    if not (got and sent and head and end):
        return None
    g, s, a, b, h = words("ms=" + got[-1]), words(" ".join(w for w in sent[-1].split() if not w.startswith("s="))), pa.split(), words(ba.replace("seed=", "seed=0x")), head[-1].split()
    number, bytes_ = b["xfers"], int(a[1])
    late = end[-1].split("late_seen ")[1].split()[:2]
    flags = g["ore"] + g["ne"] + g["fe"]
    note = "%d of %d transfers arrived whole, wrong bytes %d there and %d in the answers, broken %d, flags %d" % (g["xfers"], s["xfers"], g["rx_bad"], s["miso_bad"], g["partial"], flags)
    out = s["xfers"] == number and s["timeout"] + s["not_halted"] == 0 and late == ["0", "0"] and b["seed"] == int(a[2], 16) and b["n"] == bytes_
    if kind == "wrong":
        return out and g["rx_bad"] >= number, number, 0, note
    ok = out and g["xfers"] == number and g["rx_bytes"] == number * bytes_ and g["rx_bad"] + g["partial"] + flags + s["miso_bad"] + s["miso_xfer_bad"] == 0 and g["miso"] == 1 and g["last_k"] == number - 1 & 255
    ticks = int(h[0].split("_")[2][1:]) * (1 if h[0].startswith("pb") else 2)                  # one period of the clock, in 40 ns
    return ok and h[0].split("_")[1] == mode == "m" + a[0] and round(25000 / ticks) == int(khz), number, g["xfers"] if ok else 0, note


def spic(kind, pc, bd, *more):          # the controller is a program
    r = sender(kind, pc, bd, *more)
    return r and (r[0] and not pick(bd, "SPIC_BOARD_READY ")[-1].startswith("pb"), *r[1:])


def pbspic(kind, pc, bd, *more):        # the controller is the Protocol Block
    r = sender(kind, pc, bd, *more)
    return r and (r[0] and pick(bd, "SPIC_BOARD_READY ")[-1].startswith("pb"), *r[1:])


def enc(kind, pc, bd, pa, ba):
    mv = [l.split() for l in pick(bd, "MOVE dir ")]                  # <d> period <p> ticks states <n>
    r = [words(l)["delta"] for l in pick(pc, "ENC_REST ")]
    if not mv or len(r) != len(mv) + 1:
        return None
    want = [int(m[-1]) * SIGN * (1 if m[0] == "0" else -1) for m in mv]
    return r[1:] == want, sum(abs(x) for x in want), sum(abs(a) for a, b in zip(r[1:], want) if a == b), "counted %s" % r[1:]


def pwm(kind, pc, bd, pa, ba):
    w = [words(l) for l in pick(pc, "U_PWM ok ")]
    if len(w) != int(pa.split()[2]):
        return None
    p, h = PWM
    per = [x[k] - p for x in w for k in ("pmin", "pmax")]
    hi = [x[k] - h for x in w for k in ("hmin", "hmax")]
    n, ok = sum(x["periods"] for x in w), -TOL[0] <= min(per) and max(per) <= TOL[0] and TOL[1] <= min(hi) and max(hi) <= TOL[2]
    return ok, n, n if ok else 0, "period %+d to %+d, high time %+d to %+d counts of 6.94 ns from the setting" % (min(per), max(per), min(hi), max(hi))


SIGN, PWM, TOL = -1, (5760, 1728), (3, -9, 0)     # the registered direction of the counter; 40 us and 12 us in counts of 144 MHz; the registered limits: period, high time from, to
KIND = {"ctl_smbt_addr": "addr", "ctl_dmx_slot": "slot", "ctl_dmx_bit": "bit", "ctl_modbus_parity": "parity", "ctl_pbspi_crc": "crc", "ctl_pbspi_mode": "mode", "ctl_spic_mode": "wrong", "ctl_spic_order": "wrong", "ctl_uart_parity": "parity", "ctl_uart_bit": "bit", "ctl_uart_speed": "uspeed", "ctl_can_crc": "crc", "ctl_can_speed": "speed", "ctl_can_yield": "yield", "ctl_i2c_addr": "addr", "ctl_i2c_nack": "nack", "ctl_spi_mode": "mode", "ctl_spi_level": "level", "ctl_smb_pec": "pec", "ctl_smb_poly": "poly", "ctl_lin_carry": "carry", "ctl_card_parity": "wrong parity"}


def main(plan, pcs, bds, out=None):
    rows, good, ctl, noticed, total = [], 0, 0, 0, 0
    for l in open(plan, encoding="utf8"):
        if l[0] in "#\n":
            continue
        c = l.rstrip("\n").split("\t")
        name, ba, pa = c[0], c[6], c[8]
        f = {"uart": uart, "can": can, "i2c": i2c, "smb": i2c, "spi": spi, "smbt": smbt, "dmx": dmx, "modbus": modbus, "pbspi": pbspi, "spic": spic, "pbspic": pbspic, "enc": enc, "pwm": pwm, "lin": lin, "card": card}[name.replace("ctl_", "").split("_")[0]]
        pc = "%s/%s.txt" % (pcs, name)
        more = [int(name.split("_")[1])] if name.startswith(("can_", "lin_", "modbus_", "smbt_")) else name.split("_")[1:3] if name.startswith(("spi_", "pbspi_", "spic_", "pbspic_")) else []
        r = f("arb" if name.endswith("_arb") else KIND.get(name, "good"), pc, "%s/board_%s.txt" % (bds, name), pa, ba, *more) if pick(pc, "DONE") else None
        v = "MISSING" if r is None else "PASS" if r[0] else "FAIL"
        rows.append({"row": name, "verdict": v, "all": r[1] if r else None, "right": r[2] if r else None, "note": r[3] if r else "no complete record"})
        print("%-24s %-8s %s right of %s; %s" % (name, v, "{:,}".format(r[2]) if r else "-", "{:,}".format(r[1]) if r else "-", rows[-1]["note"]))
        if name.startswith("ctl_"):
            ctl += 1; noticed += v == "PASS"
        else:
            total += 1; good += v == "PASS"
    v = "PASS" if good == total and noticed == ctl else "FAIL"
    print("UNITS_RECOUNT %s %d of %d, controls %d of %d" % (v, good, total, noticed, ctl))
    if out:
        json.dump({"verdict": v, "rows": rows}, open(out, "w"), indent=1)
    return v != "PASS"


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(main(a[0], a[1], a[2], a[4] if len(a) > 4 else None))
