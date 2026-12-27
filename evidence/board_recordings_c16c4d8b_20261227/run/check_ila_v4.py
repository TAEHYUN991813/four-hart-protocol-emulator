#!/usr/bin/env python3
# Vivado ILA csv(비트 c16c4d8b, u_ila 의 pad_in)를 풀어 UART, SPI 장치(fall, tuned), I2C, CAN, SD 카드의 통신 내용을 한 줄로 내고 기대와 다르면 FAIL 하는 확인 도구
"""usage:
  check_ila_v4.py uart <csv> --seed <hex>                          G474 sends xorshift32 low bytes from <seed> (echo), the chip echoes them
  check_ila_v4.py spi  <csv> --mode fall|tuned --seed <hex>         pairs <n> <seed> of main_tune.c: write 00 w, read 80 -> w
  check_ila_v4.py i2c  <csv> --seed <hex> [--n <transfers>]          i2c_board.py: address 0x42, W = seed, R = seed ^ 0xA5A5A5A5
  check_ila_v4.py can  <csv> --tx <n> <seed> --rx <n> <seed> [--kbit 500]   can_board.py order: tx = frames of the chip, rx = of the G474
  check_ila_v4.py sd   <csv> [--volume <volume.py>]                 SD card in SPI mode: commands with CRC7, R1, the first CMD17/CMD18 block against fw/volume.py
One line: ILA_CHECK <item> PASS|FAIL <csv name> <what was on the wires> [: why]. Exit code 0 on PASS, 1 on FAIL, 2 on a csv that cannot be read.
Lines (preset 0, PADS bit 18; zcu104_demo_top.v): S0 = pad_in[2] (J87-2), S1 = pad_in[3] (J87-8, one clock late: IOB flip-flop, undone here),
S2 = pad_in[7] (J55-8), S3 = pad_in[4] (J87-4). One sample is one clock of 50 MHz (20 ns)."""
import argparse
import csv
import importlib.util
import os
import sys

CLK_HZ = 50e6
VOLUME = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/sdcard_host_search_director_20261226/fw/volume.py"


# ---------------------------------------------------------------- the csv
def load(path):
    rows = list(csv.reader(open(path)))
    if len(rows) < 1000 or not rows[0]:
        raise ValueError("%d rows" % len(rows))
    h = rows[0]
    ip = [k for k, n in enumerate(h) if n.startswith("pad_in")]
    if not ip:
        raise ValueError("no pad_in column")
    it = [k for k, n in enumerate(h) if n == "TRIGGER"]
    v, trig = [], None
    for r in rows[2:]:
        if len(r) <= ip[0]:
            continue
        v.append(int(r[ip[0]], 16))
        if it and trig is None and r[it[0]].strip() == "1":
            trig = len(v) - 1
    s0 = [x >> 2 & 1 for x in v]
    # S1 is read through the IOB flip-flop: one clock late
    s1 = [x >> 3 & 1 for x in v[1:]] + [v[-1] >> 3 & 1]
    s2 = [x >> 7 & 1 for x in v]
    s3 = [x >> 4 & 1 for x in v]
    return {"s0": s0, "s1": s1, "s2": s2, "s3": s3, "n": len(v), "trig": 256 if trig is None else trig}


def edges(x, kind):
    """indices i where x changes at i (x[i-1] != x[i]); kind 'r' rising, 'f' falling, 'b' both"""
    out = []
    for i in range(1, len(x)):
        if x[i] != x[i - 1] and (kind == "b" or (kind == "r") == (x[i] == 1)):
            out.append(i)
    return out


def xorshift(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def stream(seed, n):
    x, out = (seed & 0xFFFFFFFF) or 1, []
    for _ in range(n):
        x = xorshift(x)
        out.append(x & 0xFF)
    return out


def hexs(b, k=12):
    s = " ".join("%02x" % c for c in b[:k])
    return s + (" .." if len(b) > k else "")


def find_run(sub, seq):
    """first index at which sub is a contiguous run of seq, or -1"""
    if not sub:
        return -1
    n = len(sub)
    for i in range(len(seq) - n + 1):
        if seq[i] == sub[0] and seq[i:i + n] == sub:
            return i
    return -1


# ---------------------------------------------------------------- UART 8N1
def uart_decode(x, spb):
    """8N1 frames that are whole inside the capture: [(start sample, byte, stop ok)]"""
    out, i, n = [], 1, len(x)
    while i < n:
        if x[i] == 0 and x[i - 1] == 1:
            mid = i + spb // 2
            end = mid + 9 * spb
            if end >= n:
                break
            if x[mid] != 0:
                i += 1
                continue
            b = 0
            for k in range(8):
                b |= x[mid + (k + 1) * spb] << k
            stop = x[end]
            out.append((i, b, stop == 1))
            i = end
        else:
            i += 1
    return out


def check_uart(d, a):
    spb = int(round(CLK_HZ / a.baud))
    tx = uart_decode(d["s1"], spb)
    rx = uart_decode(d["s0"], spb)
    want = stream(int(a.seed, 16), max(len(tx), 1) + 8)
    g, c = [b for _, b, _ in tx], [b for _, b, _ in rx]
    fe = sum(1 for f in tx + rx if not f[2])
    what = "G474->chip on S1: %d bytes %s; chip->G474 on S0: %d bytes %s; framing errors %d" % (len(g), hexs(g), len(c), hexs(c), fe)
    why = []
    if len(g) < 8 or len(c) < 8:
        why.append("fewer than 8 bytes each way")
    if g != want[:len(g)]:
        k = next(i for i in range(len(g)) if g[i] != want[i])
        why.append("S1 byte %d is %02x, xorshift32 from %s gives %02x" % (k, g[k], a.seed, want[k]))
    if c != g[:len(c)]:
        k = next((i for i in range(min(len(c), len(g))) if c[i] != g[i]), min(len(c), len(g)))
        why.append("echo differs at byte %d" % k)
    if fe:
        why.append("stop bit 0")
    if tx and rx and rx[0][0] <= tx[0][0]:
        why.append("the echo starts before the byte it echoes")
    return what, why


# ---------------------------------------------------------------- SPI mode 0 (CS = S3, SCK = S2, MOSI = S0, MISO = S1)
def spi_frames(d):
    """CS-low pieces with their rising SCK edges: [(cs fall, cs rise, [rise indices])]"""
    cs, sck = d["s3"], d["s2"]
    falls, rises = edges(cs, "f"), edges(cs, "r")
    if not cs[0] and not sck[0]:      # the window begins inside a transaction, between two clock pulses: read it from the first sample on
        falls = [-1] + falls
    out = []
    for f in falls:
        r = next((x for x in rises if x > f), None)
        if r is None:
            r = d["n"]
        sr = [i for i in edges(sck, "r") if f < i < r]
        out.append((f, r, sr, r < d["n"]))
    return out


def bits_to_bytes(bits):
    return [sum(bits[8 * k + j] << (7 - j) for j in range(8)) for k in range(len(bits) // 8)]


def check_spi(d, a):
    fr = [f for f in spi_frames(d) if f[3] and len(f[2]) == 40]
    sck_f = edges(d["s2"], "f")
    seed = int(a.seed, 16)
    x, ws = seed, []
    for _ in range(64):
        x = xorshift(x)
        ws.append(x)
    pairs, offs, why, k, mism = [], [], [], 0, 0
    while k + 1 < len(fr):
        wf, rf = fr[k], fr[k + 1]
        mo_w = bits_to_bytes([d["s0"][i] for i in wf[2]])
        mo_r = bits_to_bytes([d["s0"][i] for i in rf[2]])
        mi_r = bits_to_bytes([d["s1"][i] for i in rf[2]])
        if mo_w[0] != 0x00 or mo_r[0] != 0x80:
            why.append("transfer %d is not a write followed by a read (%02x, %02x)" % (k, mo_w[0], mo_r[0]))
            break
        w = int.from_bytes(bytes(mo_w[1:]), "big")
        r = int.from_bytes(bytes(mi_r[1:]), "big")
        pairs.append((w, r))
        # where MISO changes for each data bit, against the fall of SCK that starts that bit. The reply byte 0 is 00, so between
        # the second rise and the data no edge is due; the k-th edge after that is the k-th change of the written word
        # (mapped in order, not to the nearest fall: at 4.5 MHz a fall is only 5.5 clocks from the rises on both sides)
        rs = rf[2]
        seq = [0] * 8 + [w >> (31 - j) & 1 for j in range(32)]
        due = [j for j in range(8, 40) if seq[j] != seq[j - 1]]
        tr = [i for i in edges(d["s1"], "b") if rs[1] < i < min(rs[39] + 10, rf[1])]
        fj = {j: max((f for f in sck_f if rs[j - 1] < f < rs[j]), default=None) for j in due}
        if len(tr) == len(due) and None not in fj.values():
            offs += [t - fj[j] for t, j in zip(tr, due)]
        else:
            mism += 1
            offs += [t - min(sck_f, key=lambda f: abs(f - t)) for t in tr if sck_f]
        k += 2
    exp = ws[:len(pairs)]
    got_w = [p[0] for p in pairs]
    right = sum(1 for w, r in pairs if w == r)
    offs.sort()
    med = offs[len(offs) // 2] if offs else None
    what = "%d pairs (write 00 w, read 80); w %s; sampled at the rise at the FPGA pins the read equals w in %d of %d (the G474 samples at its own pins); MISO edge against the SCK fall that starts the bit: median %s clocks (%s .. %s), %d edges%s" % (
        len(pairs), " ".join("%08x" % w for w in got_w[:4]) + (" .." if len(got_w) > 4 else ""), right, len(pairs),
        "-" if med is None else "%+d" % med, "%+d" % offs[0] if offs else "-", "%+d" % offs[-1] if offs else "-", len(offs),
        ", %d reads with other edges than the word (nearest fall used)" % mism if mism else "")
    if len(pairs) < 2:
        why.append("fewer than 2 whole pairs")
    if got_w != exp:
        why.append("written words are not pairs <n> %s of main_tune.c (first %s)" % (a.seed, "%08x" % exp[0] if exp else "-"))
    if med is None:
        why.append("no MISO edge measured")
    elif a.mode == "tuned":
        if med > 0:
            why.append("MISO changes after the SCK fall (median %+d): that is the program that waits, not the tuned one" % med)
        if mism:
            why.append("%d reads do not carry the written word" % mism)
    else:
        if med < 2:
            why.append("MISO changes before or at the SCK fall (median %+d): that is not the program that waits for the fall" % med)
    return what, why


# ---------------------------------------------------------------- I2C (SCL = S0, SDA = S1)
def i2c_decode(d):
    """[('S'|'P'|'B', index, value)] with B = (byte, ack) from nine SCL pulses"""
    scl, sda, n = d["s0"], d["s1"], d["n"]
    ev = []
    for i in edges(sda, "b"):
        if scl[i] == 1 and scl[i - 1] == 1:
            ev.append((i, "S" if sda[i] == 0 else "P"))
    sr, sf = edges(scl, "r"), edges(scl, "f")
    samples = []
    for r in sr:
        f = next((x for x in sf if x > r), None)
        if f is None:
            break
        samples.append(((r + f) // 2, sda[(r + f) // 2]))
    out, bits, state = [], [], None
    allv = sorted([(i, "E", c) for i, c in ev] + [(i, "D", b) for i, b in samples])
    for i, k, v in allv:
        if k == "E":
            out.append((v, i, None))
            bits, state = [], v
        elif state == "S":
            bits.append(v)
            if len(bits) == 9:
                out.append(("B", i, (sum(bits[j] << (7 - j) for j in range(8)), bits[8])))
                bits = []
    return out


def check_i2c(d, a):
    ev = i2c_decode(d)
    seed = int(a.seed, 16)
    W, R = stream(seed, a.n * 16), stream(seed ^ 0xA5A5A5A5, a.n * 16)
    st = [k for k, e in enumerate(ev) if e[0] == "S"]
    why, what = [], "no START"
    if not st:
        return what, ["no START in the capture"]
    k = st[0]
    by = []
    for e in ev[k + 1:]:
        if e[0] != "B":
            break
        by.append(e[2])
    end = ev[k + 1 + len(by)][0] if k + 1 + len(by) < len(ev) else "window end"
    if not by:
        return "START, then nothing", ["no address byte"]
    ad, ack = by[0]
    data = [b for b, _ in by[1:]]
    acks = "".join("A" if x == 0 else "N" for _, x in by)
    rd = ad & 1
    what = "START, address %02x (0x%02x %s) %s, %d data bytes %s, acks %s, then %s" % (
        ad, ad >> 1, "read" if rd else "write", "ACK" if ack == 0 else "NACK", len(data), hexs(data), acks,
        {"P": "STOP", "S": "repeated START"}.get(end, end))
    if ad >> 1 != 0x42:
        why.append("address 0x%02x, not 0x42" % (ad >> 1))
    if ack != 0:
        why.append("address not acknowledged")
    if not data:
        why.append("no data byte in the window" + ("" if rd else " (a write: i2c_master.pe takes its data from the host after the ACK, more than 1.2 ms later)"))
    else:
        at = find_run(data, R if rd else W)
        what += ", in stream %s at byte %s" % ("R" if rd else "W", at if at >= 0 else "none")
        if at < 0:
            why.append("the data bytes are not a run of stream %s (seed %s%s)" % ("R" if rd else "W", a.seed, " ^ a5a5a5a5" if rd else ""))
        if rd and any(x != 0 for _, x in by[1:-1]):
            why.append("the controller did not acknowledge every read byte but the last")
    return what, why


# ---------------------------------------------------------------- CAN (bus = S1)
def can_frames(n, seed, side):
    x, out = (seed & 0xFFFFFFFF) or 1, []
    for _ in range(n):
        p = xorshift(x)
        q = xorshift(p)
        c = xorshift(q)
        x = e = xorshift(c)
        ide = p & 1
        ident = (q & (0x1FFFFFFE if ide else 0x7FE)) | side
        data = list(c.to_bytes(4, "little") + e.to_bytes(4, "little"))[:(p >> 8) % 9]
        out.append((ide, ident, data))
    return out


def crc15(bits):
    c = 0
    for b in bits:
        nxt = b ^ (c >> 14 & 1)
        c = (c << 1) & 0x7FFF
        if nxt:
            c ^= 0x4599
    return c


def can_bits(x, sof, spb):
    """raw bits from the SOF, sampled at 70 % of the bit, the bit start moved to every recessive-to-dominant edge near it"""
    out, start, n = [], sof, len(x)
    while start + spb < n:
        out.append(x[start + int(0.7 * spb)])
        nxt = start + spb
        e = next((i for i in range(nxt - spb // 4, min(nxt + spb // 4, n)) if x[i] == 0 and x[i - 1] == 1), None)
        start = e if e is not None else nxt
    return out


def can_parse(raw):
    """destuffs and reads one frame; returns a dict, or a dict with 'err'"""
    bits, run, last, k, stuffed = [], 0, None, 0, 0
    need = None
    while k < len(raw):
        b = raw[k]
        if run == 5:
            if b == last:
                return {"err": "stuff error at raw bit %d" % k}
            run, last, k, stuffed = 1, b, k + 1, stuffed + 1
            continue
        bits.append(b)
        run = run + 1 if b == last else 1
        last, k = b, k + 1
        if len(bits) == 14 and need is None and bits[13] == 1:
            # extended: SOF .. r0 is 39 bits before the DLC
            need = 39
        if len(bits) == 19 and need is None:
            need = 19
        if need and len(bits) >= need:
            dlc = int("".join(map(str, bits[need - 4:need])), 2)
            total = need + 8 * min(dlc, 8) + 15
            if len(bits) == total:
                break
    else:
        return {"err": "the frame does not end inside the capture"}
    # a stuff bit after the last bit of the CRC sequence
    if run == 5:
        k, stuffed = k + 1, stuffed + 1
    f = {"stuff": stuffed, "raw_end": k}
    if bits[0] != 0:
        return {"err": "no SOF"}
    if need == 19:
        f["ide"], f["id"], f["rtr"] = 0, int("".join(map(str, bits[1:12])), 2), bits[12]
    else:
        f["ide"] = 1
        f["id"] = int("".join(map(str, bits[1:12])), 2) << 18 | int("".join(map(str, bits[14:32])), 2)
        f["rtr"] = bits[32]
    f["dlc"] = int("".join(map(str, bits[need - 4:need])), 2)
    nd = min(f["dlc"], 8)
    f["data"] = [int("".join(map(str, bits[need + 8 * j:need + 8 * j + 8])), 2) for j in range(nd)]
    crc = int("".join(map(str, bits[need + 8 * nd:need + 8 * nd + 15])), 2)
    f["crc_ok"] = crc == crc15(bits[:need + 8 * nd])
    tail = raw[k:k + 10]
    f["tail"] = tail
    return f


def check_can(d, a):
    x, spb = d["s1"], int(round(CLK_HZ / (a.kbit * 1000)))
    sof = None
    for i in edges(x, "f"):
        if all(x[i - j] == 1 for j in range(1, min(i, 10 * spb) + 1)) and (i >= 10 * spb or i >= d["trig"] - 1):
            sof = i
            break
    if sof is None:
        return "no SOF after an idle bus", ["no SOF"]
    f = can_parse(can_bits(x, sof, spb))
    if "err" in f:
        return "SOF at sample %d" % sof, [f["err"]]
    tail = f["tail"]
    names = {(fr[0], fr[1], tuple(fr[2])): ("G474", i) for i, fr in enumerate(can_frames(a.rx[0], int(a.rx[1]), 1))}
    names.update({(fr[0], fr[1], tuple(fr[2])): ("chip", i) for i, fr in enumerate(can_frames(a.tx[0], int(a.tx[1]), 0))})
    who = names.get((f["ide"], f["id"], tuple(f["data"])))
    ack_slot = tail[1] if len(tail) > 1 else None
    what = "SOF at %.1f us, %s id 0x%0*x, dlc %d, data %s, crc %s, %d stuff bits, CRC delimiter %s, ACK slot %s, ACK delimiter %s, EOF %s; frame %s" % (
        (sof - d["trig"]) / CLK_HZ * 1e6, "extended" if f["ide"] else "standard", 8 if f["ide"] else 3, f["id"], f["dlc"], hexs(f["data"], 8),
        "ok" if f["crc_ok"] else "BAD", f["stuff"], tail[0] if tail else "-", {0: "dominant", 1: "recessive", None: "outside the window"}[ack_slot],
        tail[2] if len(tail) > 2 else "-", "".join(map(str, tail[3:10])) or "outside the window",
        "%s %d of the list" % who if who else "not in either list")
    why = []
    if not f["crc_ok"]:
        why.append("CRC differs")
    if f["rtr"]:
        why.append("remote frame")
    if len(tail) < 3:
        why.append("the ACK slot is outside the window")
    else:
        if tail[0] != 1:
            why.append("CRC delimiter dominant")
        if tail[1] != 0:
            why.append("nobody acknowledged (ACK slot recessive)")
        if tail[2] != 1:
            why.append("ACK delimiter dominant")
    if who is None:
        why.append("the frame is not one of can_frames(%d, %s, G474) or can_frames(%d, %s, chip)" % (a.rx[0], a.rx[1], a.tx[0], a.tx[1]))
    return what, why


# ---------------------------------------------------------------- SD card in SPI mode (CS = S3, SCK = S2, MOSI = S0, MISO = S1)
def crc7(b):
    c = 0
    for v in b:
        for k in range(7, -1, -1):
            c = (c << 1 & 0x7F) ^ (0x09 if (c >> 6 ^ v >> k) & 1 else 0)
    return c


def check_sd(d, a):
    spec = importlib.util.spec_from_file_location("volume_ref", a.volume)
    vol = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vol)
    mo, mi = [], []
    for f, r, sr, _ in spi_frames(d):
        b0 = bits_to_bytes([d["s0"][i] for i in sr])
        b1 = bits_to_bytes([d["s1"][i] for i in sr])
        mo += b0
        mi += b1
        mo.append(None)
        mi.append(None)
    cmds, i, why = [], 0, []
    while i + 6 <= len(mo):
        c = mo[i:i + 6]
        if None not in c and c[0] & 0xC0 == 0x40 and c[5] & 1 and crc7(c[:5]) == c[5] >> 1:
            cmds.append(i)
            i += 6
        else:
            i += 1
    if not cmds:
        return "%d bytes, no command with a right CRC7" % len(mo), ["no command"]
    parts = []
    cmd17 = None
    for ci in cmds:
        c = mo[ci:ci + 6]
        arg = int.from_bytes(bytes(c[1:5]), "big")
        r1, j = None, ci + 6
        while j < min(ci + 15, len(mi)) and mi[j] is not None:
            if mi[j] != 0xFF:
                r1 = mi[j]
                break
            j += 1
        parts.append("CMD%d arg %08x crc7 ok, R1 %s" % (c[0] & 0x3F, arg, "%02x after %d bytes" % (r1, j - ci - 6) if r1 is not None else "not seen"))
        if c[0] & 0x3F in (17, 18) and cmd17 is None:
            cmd17 = (ci, arg, r1, j)
    what = "; ".join(parts)
    if cmd17 is None:
        why.append("no CMD17 or CMD18 (read block) in the window")
        return what, why
    ci, arg, r1, j = cmd17
    if r1 != 0x00:
        why.append("the read command answered with R1 %s" % ("none" if r1 is None else "%02x" % r1))
        return what, why
    t = next((k for k in range(j + 1, len(mi)) if mi[k] is None or mi[k] != 0xFF), None)
    if t is None or mi[t] != 0xFE:
        why.append("no data token FE after R1 inside the window")
        return what, why
    data = []
    for k in range(t + 1, len(mi)):
        if mi[k] is None:
            break
        data.append(mi[k])
    want = vol.sector(arg)
    same = 0
    while same < len(data) and same < 512 and data[same] == want[same]:
        same += 1
    txt = bytes(data[:24]).decode("latin-1")
    what += "; token FE after %d bytes, data %d bytes in the window: %s (\"%s\"), the same as volume.py sector %d for %d bytes" % (
        t - j - 1, len(data), hexs(data, 8), "".join(ch if 32 <= ord(ch) < 127 else "." for ch in txt), arg, same)
    if len(data) < 8:
        why.append("fewer than 8 data bytes in the window")
    elif same != min(len(data), 512):
        why.append("data byte %d is %02x, the card has %02x" % (same, data[same], want[same]))
    return what, why


def main():
    p = argparse.ArgumentParser()
    p.add_argument("item", choices=["uart", "spi", "i2c", "can", "sd"])
    p.add_argument("csv")
    p.add_argument("--seed")
    p.add_argument("--baud", type=float, default=1e6)
    p.add_argument("--mode", choices=["fall", "tuned"])
    p.add_argument("--n", type=int, default=600)
    p.add_argument("--tx", nargs=2, type=int)
    p.add_argument("--rx", nargs=2, type=int)
    p.add_argument("--kbit", type=int, default=500)
    p.add_argument("--volume", default=VOLUME)
    a = p.parse_args()
    if a.item in ("uart", "spi", "i2c") and not a.seed:
        p.error("--seed is needed")
    if a.item == "spi" and not a.mode:
        p.error("--mode is needed")
    if a.item == "can" and not (a.tx and a.rx):
        p.error("--tx and --rx are needed")
    label = a.item + ("_" + a.mode if a.item == "spi" else "")
    try:
        d = load(a.csv)
    except Exception as e:
        print("ILA_CHECK %s FAIL %s the csv cannot be read: %s" % (label, os.path.basename(a.csv), e))
        return 2
    what, why = {"uart": check_uart, "spi": check_spi, "i2c": check_i2c, "can": check_can, "sd": check_sd}[a.item](d, a)
    print("ILA_CHECK %s %s %s %s%s" % (label, "FAIL" if why else "PASS", os.path.basename(a.csv), what, (": " + "; ".join(why)) if why else ""))
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
