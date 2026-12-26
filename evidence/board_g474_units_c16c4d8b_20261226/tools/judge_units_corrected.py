#!/usr/bin/env python3
# G474 하드웨어 장치 시험의 판정기: 시험 목록의 줄마다 G474 가 센 값(run_main/<이름>.txt)과 칩 쪽 기록(03_logs/board_<이름>.txt)을 등록한 규칙과 비교해 PASS/FAIL/MISSING 을 냄
"""usage: python3 -B judge_units.py <plan.tsv> <evidence folder>
One line a row: ROW <name> PASS|FAIL|MISSING <what was counted>. Last line: UNITS_JUDGE PASS|FAIL|INCOMPLETE rows=.. controls=..
Rules, by the first word of the row's name (every number in them was fixed before the registered run):
  uart_<baud>_<format>   every echo run: sent = got = n, no wrong character, no parity, framing, noise or overrun flag at the G474;
                         the chip counted no error of its own (bytes 07 and 09 to 0C of its data memory are 0) and no hart was late
  can_<kbit>             the G474: all its frames acknowledged, the whole list of the chip received in order, nothing else, no error code,
                         error counters 0; the chip: the whole list of the G474 received in order, error counters 0, no hart late. The chip may
                         drop the record of a frame of its own while the host writes the next one (docs/can.md, Overrun count): it has to have
                         counted every such record, and the frame itself has to be in the list of the G474
  can_<kbit>_arb         the G474 sends without a pause, so a frame of the chip has to win its place against the next one (can_gen_join.pe): the
                         lists of the G474 as above; at least ARB_MIN frames of the chip went before a waiting frame of the G474, each with the
                         lower identifier (counted by the G474); the chip lost at least ARB_MIN arbitrations (its own count), each loss that the
                         host saw to a lower identifier, and sent the frame again. The chip's receive filter keeps most frames of the G474 from
                         the host; a missing record of a frame that passes it, or of an own frame, has to be in the chip's count of dropped records
  i2c_<kHz>              the chip is the controller, the G474's I2C2 the target: every message acknowledged and counted on both sides, every byte right
                         in both directions, one NACK at the end of each read, no bus error, lost arbitration or overrun. The late flag of the hart
                         that makes the clock is not a fault here: the G474 holds the clock low for up to 50 us at random, longer than the half
                         period that the hart had set, and i2c_master.pe waits for the clock line and goes on
  smb_<kHz>              the same with SMBus messages and their packet error code, checked by the hardware of the G474 and by the chip
  spi_m<mode>_<kHz>      the chip is a device with 128 registers, SPI1 of the G474 the controller, which checks the CRC of every transfer in its
                         hardware: every read right, a planted wrong CRC noticed every time, every write in the registers of the chip at the
                         end, the other registers as before, no framing error counted by the chip
  lin_<baud>             the chip is the LIN slave of lin.pe, USART1 of the G474 in its LIN mode the master. Every frame of every round: the break
                         seen by the LIN break detector (the framing error of the break itself is the only one), no noise or overrun, the data and
                         the checksum right in both directions, classic and enhanced; frame 0x12, which the chip answers with the other kind of
                         checksum, refused by the G474 every time. The chip measured this bit time, counted every header and every frame as right,
                         and holds the data of the last round
  card_<seed>            the chip is a smart card (ISO 7816-3, T=0), USART1 of the G474 in its smartcard mode the terminal: the same answer to reset
                         every time, every command answered with the status word, the procedure bytes and the data that follow from the seed, no
                         parity error, repetition or timeout on either side, and the file of the card as the last round left it
  smbt_<kHz>             the chip is an SMBus device with 16 word and 16 byte registers, I2C2 of the G474 the host, which adds and checks the packet
                         error code in its hardware: every message acknowledged, every byte read back right, no bus error, lost arbitration or
                         timeout; two writes with a wrong code refused by the chip at that byte and not carried out; the chip counted the values
                         written and the two wrong codes, holds the registers that follow from the seed, and no hart was late
  dmx_tx                 the chip is a DMX512 controller, USART1 of the G474 receives at 250 kbit/s, 8N2: every packet begins with a break and has 512
                         slots with the bytes of the seed, no framing error but that of the break, no noise or overrun, and the time from break to
                         break is within DMX_PER us of the time that follows from the chip's settings
  dmx_rx                 the chip is a DMX512 fixture, the G474 sends: the chip holds the 512 channels of the seed; it took the packet with the
                         shortest break allowed (92 us), and neither the one with a break of 60 us nor the one with another start code, which
                         carry other channels; no framing error counted by the chip, no hart late
  modbus_<baud>          the chip is a Modbus slave with 48 registers, USART1 of the G474 the master, with parity, the receiver's time limit and the
                         CRC unit: 13 requests a round (reads, writes, three kinds of error, another slave, a broadcast, a wrong CRC), each answered
                         as a slave written here from the standard answers, or not at all; no parity, framing, noise or overrun error; the
                         counters and the registers of the chip at the end as that slave has them, no hart late
  pbspi_m<mode>_<kHz>    the chip's Protocol Block is the SPI device, SPI1 of the G474 the controller with its CRC-8: every byte read and written right,
                         every CRC right on both sides, no hart late
  spic_m<mode>_<kHz>     the chip is the SPI controller. USART1 of the G474, as a synchronous slave without a select line, takes one bit with every
                         clock of the chip; the answer is put on its line by a timer channel that catches the other edge of the clock and starts
                         a DMA transfer. Every transfer of the chip arrived whole, every byte right, no framing, noise or overrun flag (compared
                         and counted by our program there); every byte of the answer right at the chip; no hart late
  pbspic_m<mode>_<kHz>   the same with the chip's Protocol Block as the controller
  enc_*                  the count of TIM3 after each move is the number of states of that move, with the sign of its direction
  pwm_*                  period of every pulse within PWM_PER counts of 144 MHz of the setting, high time from PWM_HIGH[0] to PWM_HIGH[1] counts
                         beside it: on this wiring the G474 measured a high time 4 to 7 counts of 6.9 ns shorter than the setting (the cause was not
                         measured); one tick of the chip more or less (5.8 counts) leaves the window
  ctl_*                  a planted error or a wrong setting: the row passes when the G474 notices it in the way named here
  ctl_smb_poly           the chip makes its packet error codes with a wrong polynomial. In about one message of 256 such a code is the right one by
                         chance. smb_chance() finds these messages from the seed: both sides take exactly these and refuse all the others"""
import os, re, sys

FK = 144e6                      # clock of the G474's units
TICK = 40e-9                    # a tick of the chip
ENC_SIGN = -1                   # direction 0 of abz.pe counts down: S0 (PA7, TI2) leads S1 (PA6, TI1), RM0440 table 296
PWM_PER, PWM_HIGH = 3, (-9, 0)  # counts, see the rule
DMX_PER = 2                     # us, see the rule
ARB_MIN = 30                    # arbitrations won and lost by the chip, each, on a full bus


def fields(s):
    return {k: int(v, 16) if v.startswith("0x") else int(v) for k, v in re.findall(r"(\w+)=(0x[0-9A-Fa-f]+|-?\d+)", s)}


def read(p):
    return open(p, encoding="utf8", errors="replace").read().splitlines() if os.path.exists(p) else []


def after(lines, tag):
    """The lines that hold <tag>, cut at it (the board log puts a time in front)."""
    return [l[l.index(tag):] for l in lines if tag in l]


def chip_clean(board):
    """The chip's own error counters of uart_echo.pe, and the late flags of the four harts."""
    w, late = after(board, "WATCH 00:"), after(board, "LATE ")
    if not w or not late:
        return None, "no WATCH or LATE line"
    b = bytes.fromhex(w[-1].split(":")[1].strip())
    n = {"ovr": b[7], "framing": b[9], "parity": b[10], "both": b[11], "break": b[12]}
    ls = late[-1].split()[1:5]
    return not any(n.values()) and ls == ["0"] * 4, "chip " + " ".join("%s=%d" % kv for kv in n.items()) + " late=" + "".join(ls)


def echoes(pc):
    r = []
    for l in after(pc, "ECHO "):
        if l.startswith("ECHO ") and "U_ECHO" in l:
            r.append((int(l.split()[1]), "fail" in l, fields(l)))
    return r


def uart_setting(name, pa, ba):
    """The row's name, the G474's divider and the chip's bit length say the same speed and format."""
    _, baud, fmt = name.split("_")[:3]
    baud, a = int(baud), pa.split()
    b = bytes.fromhex([x for x in ba.split() if x.startswith("0=")][0][2:])
    bit = b[0] << 8 | b[1]
    return a[0] == "uart" and a[2] == fmt and b[2] == 8 and b[3] == {"8N1": 0, "8O1": 1, "8E1": 2}[fmt] and abs(FK / int(a[1]) / baud - 1) < 0.004 and abs(1 / (bit * TICK) / baud - 1) < 0.001


def crc(data, poly, width):
    c, top = 0, 1 << width - 1
    for b in data:
        c ^= b << width - 8
        for _ in range(8):
            c = (c << 1 ^ (poly if c & top else 0)) & (1 << width) - 1
    return list(c.to_bytes(width // 8, "big"))


def spi_registers(seed):
    """The 128 registers after the writes: three areas to read (the CRC of the second has one wrong bit), two that were written, 0xEE elsewhere."""
    def bytes16(s):
        r = []
        for _ in range(16):
            s ^= s << 13 & 0xFFFFFFFF
            s ^= s >> 17
            s ^= s << 5 & 0xFFFFFFFF
            r.append(s & 255)
        return r
    m = [0xEE] * 128
    a, b, c, d, e = (bytes16(seed + k) for k in range(5))
    bad = crc([0] + c, 7, 8)
    for at, v in ((0x00, a + crc([0] + a, 7, 8)), (0x11, b + crc([0] + b, 0x8005, 16)), (0x23, c + [bad[0] ^ 1]), (0x40, d + crc([0x40] + d, 7, 8)), (0x58, e + crc([0x58] + e, 0x8005, 16))):
        m[at:at + len(v)] = v
    return m


LIN = [(0x10, 1, 0, 4), (0x3D, 1, 1, 8), (0x20, 1, 0, 8), (0x11, 0, 0, 4), (0x3C, 0, 1, 8), (0x21, 0, 0, 2), (0x12, 1, 1, 4)]     # identifier, sent by the chip, classic checksum, bytes
LIN_SEED = 0x1D2C3B4A           # of the data in the chip's table
CARD_ATR = "3b951180014a5345303158"


def xorshift(x, n):
    r, x = [], x & 0xFFFFFFFF or 1
    for _ in range(n):
        x ^= x << 13 & 0xFFFFFFFF
        x ^= x >> 17
        x ^= x << 5 & 0xFFFFFFFF
        r.append(x & 255)
    return r


def lin_sum(fid, data, classic):
    """LIN 2.2A, 2.3.1.5: the inverted sum with carry of the data bytes, and of the protected identifier when it is not the classic one."""
    b = [fid >> i & 1 for i in range(6)]
    pid = fid | (b[0] ^ b[1] ^ b[2] ^ b[4]) << 6 | (1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]) << 7
    t = sum(data) + (0 if classic else pid)
    while t > 255:
        t = (t & 255) + (t >> 8)
    return t ^ 255


def card_round(r, f):
    """The seven commands of a round, chosen by 32 random bytes, and the 16 bytes of the file: ((status, procedure bytes, data), ...) and the file afterwards."""
    a, a2, u, m = r[0] % 12, 8 + r[2] % 6, r[3] % 10, 2 + r[4] % 5
    n, k = 1 + r[1] % min(6, 16 - a), 1 + r[11] % 6
    new, x = r[5:5 + m], r[12:12 + k]
    h = lambda b: bytes(b).hex() or "-"
    w = [("6d00", "6d00", "-"), ("9000", "b09000", h(f[a:a + n])), ("9000", "6c%02xb09000" % (16 - a2), h(f[a2:])), ("9000", "29d6609000", "-"),
         ("9000", "b09000", h(new)), ("9000", "8861%02xc09000" % k, h([v ^ 255 for v in x])), ("6985", "6985", "-")]
    return f[:u] + new + f[u + m:], w


def smbus_registers(seed, rounds):
    """The 48 register bytes of the chip after the session: 16 words, low byte first, then 16 bytes; 0xEE where nothing was written."""
    m, x = [0xEE] * 48, seed or 1
    for k in range(2 * rounds):
        x ^= x << 13 & 0xFFFFFFFF
        x ^= x >> 17
        x ^= x << 5 & 0xFFFFFFFF
        i = k // 2 % 16
        if k % 2:
            m[32 + i] = x & 255
        else:
            m[2 * i:2 * i + 2] = [x & 255, x >> 8 & 255]
    return bytes(m)


def crc16(data):
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c.to_bytes(2, "little")


def modbus_slave(requests):
    """Slave 1 with 48 registers (Modbus Application Protocol V1.1b3, functions 3, 6 and 16): its answer to each request with the CRC (b"" for none),
    its registers and what it counted: right frames, wrong CRCs, exceptions, frames for it."""
    reg, n, answers = [k << 8 | 0x5A ^ k for k in range(48)], [0, 0, 0, 0], []
    for bad, q in requests:
        a, err = b"", 0
        n[1 if bad else 0] += 1
        if not bad and q[0] < 2:
            n[3] += 1
            f, at, v = q[1], q[2] << 8 | q[3], q[4] << 8 | q[5]
            if f == 3:
                err = 3 if not 0 < v < 126 else 2 if at + v > 48 else 0
                a = bytes([1, 3, 2 * v & 255]) + b"".join(x.to_bytes(2, "big") for x in reg[at:at + v])
            elif f == 6:
                err = 2 if at > 47 else 0
                a = q[:6]
                if not err:
                    reg[at] = v
            elif f == 16:
                err = 3 if not 0 < v < 124 or q[6] != 2 * v else 2 if at + v > 48 else 0
                a = q[:6]
                if not err:
                    reg[at:at + v] = [q[7 + 2 * i] << 8 | q[8 + 2 * i] for i in range(v)]
            else:
                err = 1
            if err:
                n[2] += 1
                a = bytes([1, f | 128, err])
            a = a + crc16(a) if q[0] else b""
        answers.append(a)
    return answers, b"".join(x.to_bytes(2, "big") for x in reg), n


def smb_chance(seed, n):
    """The messages of ctl_smb_poly whose code is right although it was made with the planted polynomial 5: [writes, reads]. The streams are those of i2c_board.py."""
    w, r, l, at, hit = xorshift(seed, 17 * n), xorshift(seed ^ 0xA5A5A5A5, n), xorshift(seed ^ 0x3C3C3C3C, n), 0, [0, 0]
    same = lambda m: crc(m, 7, 8) == crc(m, 5, 8)
    for i in range(n):
        k = 1 + l[i] % 16
        hit[0] += same([0x84, 0x10, w[at]]) + same([0x84, 0x30, k] + w[at + 1:at + 1 + k])
        hit[1] += same([0x84, 0x20, 0x85, r[i]])
        at += 1 + k
    return hit


def judge(name, ba, pa, pc, board):
    if not pc or not after(pc, "DONE"):
        return None, "no complete record of the PC script"
    if name.startswith(("smbt_", "ctl_smbt")):
        r, e, c, m = after(pc, "B_SESS rounds="), after(pc, "B_BAD ww_st="), after(board, "SMBT_BOARD_COUNTS"), after(board, "SMBT_BOARD_REGS")
        khz, addr, seed, n, bad = pa.split()[:5]
        if not (r and c and m) or bad != "-" and not e:
            return None, "no B_SESS, B_BAD, SMBT_BOARD_COUNTS or SMBT_BOARD_REGS line"
        g, b, z, n = fields(r[-1]), fields(e[-1]) if e else {}, fields(c[-1]), int(n)
        regs = bytes.fromhex(m[-1].split("A0:")[1].split()[0])
        refused, wrong = [g[k] for k in ("ww_nack", "rw_nack", "wb_nack", "rb_nack")], sum(g[k] for k in ("rw_bad", "rb_bad", "pecerr", "berr", "arlo", "tmo"))
        kept = regs == (smbus_registers(int(seed, 16), n) if name.startswith("smbt_") else b"\xee" * 48)
        text = "%d rounds of four messages, refused %s, wrong %d%s | chip: values written %d (counted modulo 256), wrong codes %d, timeouts %d, registers %s, late %d%d" % (
            g["rounds"], refused, wrong, ", writes with a wrong code %s" % e[-1][6:].split(" rw_before")[0] if e else "", z["c_wr"], z["c_pec"], z["c_to"], "as wanted" if kept else "DIFFER", z["late0"], z["late1"])
        sent = kept and all(g[k] == n for k in ("rounds", "ww", "rw", "wb", "rb")) and not (wrong or z["c_to"] or z["late0"] or z["late1"])
        if name.startswith("smbt_"):
            ok = sent and not any(refused) and [b[k] for k in ("ww_st", "ww_sent", "wb_st", "wb_sent", "same", "pecerr")] == [1, 3, 1, 2, 1, 0]
            return ok and z["c_wr"] == 2 * n % 256 and z["c_pec"] == 2 and name.split("_")[1] == khz and addr == "42", text
        return sent and refused == [n] * 4 and z["c_wr"] == z["c_pec"] == 0, text          # the host calls another address: every message refused, nothing written
    if name.startswith(("dmx_", "ctl_dmx")):
        w, late, a = after(board, "DATA 00:"), after(board, "LATE "), pa.split()
        if not w or not late:
            return None, "no DATA or LATE line"
        m, quiet = bytes.fromhex(w[-1].split(":")[1]), late[-1].split()[1:3] == ["0", "0"]
        if a[0] == "tx":
            r, nslot, npkt = after(pc, "D_RECV pkts="), int(a[3]), int(a[4])
            f, first = [fields(l) for l in r], {l.split("first_bad=")[1].split()[0] for l in r}
            if len(f) != int(a[5]):
                return None, "%d of %s receptions" % (len(f), a[5])
            per = 4 * (m[1] + m[2] + m[3] + 11 * (nslot + 1))           # us: the break, the marks after and before it, and 11 bits for every slot and the start code
            s = {k: sum(x[k] for x in f) for k in ("pkts", "bad", "short", "long", "fe_other", "ne", "ore", "sc_bad")}
            lo, hi = min(x["per_min"] for x in f), max(x["per_max"] for x in f)
            text = " ".join("%s=%d" % kv for kv in s.items()) + ", first wrong byte %s, break to break %d to %d us (set %d), late %s" % (sorted(first), lo, hi, per, "".join(late[-1].split()[1:3]))
            whole = all(x["pkts"] == npkt and x["brk"] == npkt + 1 for x in f) and not any(s[k] for k in ("short", "long", "fe_other", "ne", "ore", "sc_bad"))
            if name.startswith("dmx_"):
                return whole and quiet and not s["bad"] and m[4] << 8 | m[0] == nslot and abs(lo - per) <= DMX_PER and abs(hi - per) <= DMX_PER, text
            if "slot" in name:      # one slot loaded wrong: that byte of every packet, and no other
                return whole and first == {"0:300"} and all(x["bad"] == npkt for x in f), text
            return all(x["bad"] + x["fe_other"] + x["short"] + x["long"] for x in f), text         # bits of 4.4 us instead of 4
        s, ch = {l.split()[1]: fields(l) for l in after(pc, "SEND ") if "D_SEND pkts=" in l}, after(board, "CHAN 1:")
        nslot, npkt = int(a[4]), int(a[5])
        want = {"main": (npkt, 176), "min_92_12": (1, 92), "ctl_brk60": (1, 60), "ctl_sc_cc": (1, 176)}          # packets and their break in us
        if set(s) != set(want) or not ch:
            return None, "sent %s, %d CHAN lines" % (sorted(s), len(ch))
        got, chan = bytes.fromhex(ch[-1].split(":")[1]), bytes(xorshift(int(a[2], 16), nslot))
        text = "channels right %d of %d, packets taken %d of %d, with another start code %d, framing errors %d, late %s" % (
            sum(x == y for x, y in zip(got, chan)), nslot, m[7], npkt + 1, m[8], m[9], "".join(late[-1].split()[1:3]))
        sent = all(s[k]["pkts"] == n and s[k]["bytes"] == n * (nslot + 1) and 0 <= s[k]["brk_meas"] / 144 - brk <= 5 for k, (n, brk) in want.items())
        return sent and quiet and got == chan and m[7] == (npkt + 1) % 256 and m[8] == 1 and m[9] == 0, text
    if name.startswith(("modbus_", "ctl_modbus")):
        brr, rounds = [int(x) for x in pa.split()[:2]]
        q, c, m, late = [l.split() for l in after(pc, "REQ ")], after(board, "COUNT 00:"), after(board, "REGS a0:"), after(board, "LATE ")
        if len(q) != 13 * rounds or not (c and m and late and after(board, "READY")):
            return None, "%d of %d requests recorded" % (len(q), 13 * rounds)
        answers, regs, n = modbus_slave([(int(l[3]), bytes.fromhex(l[4])) for l in q])
        f = [dict(x.split("=") for x in l[6:] if "=" in x) for l in q]
        right = sum(x.get("data") == (a.hex() or "-") for x, a in zip(f, answers))
        said = [x for x in f if x.get("got", "0") != "0"]
        flags = [sum(int(x[k]) for x in said) for k in ("pe", "fe", "ne", "ore")]
        count, held = list(bytes.fromhex(c[-1].split(":")[1])), bytes.fromhex(m[-1].split(":")[1]) == regs
        text = "%d requests, %d answered or left as wanted (%d answers), parity, framing, noise, overrun errors %s | chip: counters %s, registers %s, late %s" % (
            len(q), right, len(said), flags, count, "as wanted" if held else "DIFFER", "".join(late[-1].split()[1:3]))
        whole = right == len(q) and all(x["crc_ok"] == x["rto"] == "1" for x in said) and n == [12 * rounds, rounds, 3 * rounds, 11 * rounds] and held
        whole = whole and count == [0] + [x % 256 for x in n] + [0] and late[-1].split()[1:3] == ["0", "0"] and " brr %d," % brr in after(board, "READY")[-1]
        if name.startswith("modbus_"):
            return whole and not any(flags) and abs(FK / brr / int(name.split("_")[1]) - 1) < 0.001, text
        return whole and flags[0] == sum(int(x["got"]) for x in said) > 0, text                 # odd parity in every character of the answers
    if name.startswith(("pbspi_", "ctl_pbspi")):
        mode, br, seed, n = pa.split()[:4]
        rd, wr, c, n = after(pc, "S_READ n="), after(pc, "S_WRITE n="), after(board, "SPIDPB_BOARD_COUNTS"), int(n)
        if len(rd) != n or len(wr) != n or not c:
            return None, "%d reads and %d writes of %d recorded" % (len(rd), len(wr), n)
        r, w, b = [fields(l) for l in rd], [fields(l) for l in wr], fields(c[-1])
        same = sum(l.split("data=")[1].split()[0] == bytes(xorshift(int(seed, 16) + 2 * k, 16)).hex() for k, l in enumerate(rd))
        planted = sum(x["crcerr"] for x in r)
        text = "%d reads, %d with the right 16 bytes, CRC errors %d; %d writes, wrong bytes at the chip %d, wrong CRCs %d; frames %d, late %d" % (n, same, planted, b["writes"], b["w_bad"], b["w_crc_bad"], b["frames"], b["late"])
        if "mode" in name:      # another clock mode: no read is right
            return same == 0 and all(x["bad"] for x in r), text
        ok = same == n and not any(x["bad"] or x.get("cmd", 1) or x["ovr"] or x["modf"] for x in r) and not any(x["miso_nonzero"] or x["crcerr"] or x["ovr"] or x["modf"] for x in w)
        ok = ok and b["frames"] == 2 * n and b["reads"] == b["writes"] == n and not (b["cmd_bad"] or b["w_bad"] or b["w_crc_bad"] or b["late"]) and "seed=" + seed in ba.split()
        if "crc" in name:       # one read with one bit of its CRC wrong
            return ok and planted == 1, text
        return ok and planted == 0 and name.split("_")[1] == "m" + mode and abs(144e3 / (2 << int(br)) / int(name.split("_")[2]) - 1) < 0.001, text
    if name.startswith(("spic_", "pbspic_", "ctl_spic")):
        h, c, t, g = after(board, "SPIC_BOARD_READY"), after(board, "SPIC_BOARD_COUNTS"), after(board, "SPIC_BOARD_STATUS"), after(pc, "Y_SERVE ms=")
        if not (h and c and t and g):
            return None, "no SPIC_BOARD_READY, SPIC_BOARD_COUNTS, SPIC_BOARD_STATUS or Y_SERVE line"
        (mode, n, seed), key, b, g = pa.split()[:3], h[-1].split()[1], fields(c[-1]), fields(g[-1])
        late, want, flags = re.search(r"late_seen (\d+ \d+)", t[-1]).group(1), dict(a.split("=") for a in ba.split()), g["ore"] + g["ne"] + g["fe"]
        text = "%d transfers of %s bytes sent, %d arrived whole, %d broken, wrong bytes %d, framing, noise and overrun flags %d; wrong bytes of the answers at the chip %d; longest pause inside a transfer %d us; late %s" % (
            b["xfers"], n, g["xfers"], g["partial"], g["rx_bad"], flags, b["miso_bad"], g.get("pause_max_us", 0), late)
        sent = b["xfers"] == int(want["xfers"]) and not (b["timeout"] or b["not_halted"]) and late == "0 0" and want["seed"] == seed and want["n"] == n
        if name.startswith("ctl_spic"):     # at least one wrong byte for each transfer that was sent
            return sent and g["rx_bad"] >= b["xfers"], text
        m, d = re.fullmatch(r"(?:pb)?spic_m(\d)_[hd](\d+)", key).groups()
        khz = (25000 if "pb" in key else 12500) / int(d)
        return (sent and name.split("_")[1] == "m" + mode == "m" + m and ("pb" in key) == name.startswith("pb") and abs(khz / int(name.split("_")[2]) - 1) < 0.001
                and g["xfers"] == b["xfers"] and g["rx_bytes"] == b["xfers"] * int(n) and not (g["rx_bad"] or g["partial"] or flags or b["miso_bad"] or b["miso_xfer_bad"]) and g["miso"] == 1 and g["last_k"] == (b["xfers"] - 1) % 256), text
    if name.startswith(("uart_", "ctl_uart")):
        e = echoes(pc)
        want = pa.split()[5::2]
        if len(e) != len(want):
            return None, "%d of %d echo runs answered" % (len(e), len(want))
        s = {k: sum(f.get(k, 0) for _, _, f in e) for k in ("sent", "got", "bad", "pe", "fe", "ne", "ore")}
        text = " ".join("%s=%d" % kv for kv in s.items())
        ok_chip, t = chip_clean(board)
        if ok_chip is None:
            return None, t
        if name.startswith("uart_"):
            ok = uart_setting(name, pa, ba) and ok_chip and all(
                not f and v["sent"] == v["got"] == n and not any(v[k] for k in ("bad", "pe", "fe", "ne", "ore")) for n, f, v in e)
        elif "parity" in name:
            ok = s["got"] > 0 and s["pe"] == s["got"] and s["fe"] == 0
        elif "bit" in name:
            ok = s["bad"] > 0 and s["pe"] == s["fe"] == 0
        else:                   # wrong speed
            ok = s["fe"] + s["ne"] > 0
        return ok, text + " | " + t
    if name.startswith(("can_", "ctl_can")):
        r = after(pc, "C_RUN ")
        if not r or "fail" in r[-1]:
            return None, r[-1] if r else "no C_RUN line"
        g = fields(r[-1])
        kbit, n_tx, seed_tx, n_rx, seed_rx = pa.split()[:5]
        cl = after(board, "CAN_LIST ")
        st = [l for l in after(board, "CAN_STATE done") if "done None" not in l] or after(board, "CAN_STATE end")      # "done None": a record was dropped, so the board script waited to its limit
        text = r[-1] + " | " + (cl[-1] if cl else "no CAN_LIST") + " | " + (st[-1] if st else "no CAN_STATE")
        if name.startswith("can_"):
            if not cl or not st:
                return None, text
            c, z, arb = fields(cl[-1]), fields(st[-1]), name.endswith("_arb")
            text = r[-1] + " | " + " ".join(after(board, "CAN_COUNT ")[-1:] + [cl[-1], st[-1]])
            ok = ba.split()[:5] == [kbit, n_rx, seed_rx, n_tx, seed_tx] and name.split("_")[1] == kbit
            ok = ok and g["tx_ok"] == int(n_tx) and g["rx"] == int(n_rx) and not any(
                g[k] for k in ("tx_left", "rx_bad", "rx_extra", "lost", "lec", "tec_max", "rec_max", "busoff"))
            ok = ok and c["tx_ok"] + c["tx_drop"] == int(n_rx) and not any(c[k] for k in ("tx_bad", "tx_left", "rx_bad"))
            if arb:
                ok = ok and c["rx_ok"] + c["rx_miss"] + c["rx_left"] + c.get("rx_filt", 0) == int(n_tx) and c.get("lost_high", 1) == 0
                ok = ok and g.get("first_low", 0) >= ARB_MIN and g.get("first_high", 1) == 0 and z.get("LOST", 0) >= ARB_MIN
                seen = [w for w in after(board, "CAN_COUNT ")[-1].split() if w.startswith("21:")]          # none: every record of a loss was dropped
                ok = ok and c.get("lost_low") == (int(seen[0][3:]) if seen else 0)
            else:
                ok = ok and c["rx_ok"] == int(n_tx) and not any(c[k] for k in ("rx_miss", "rx_left", "diffs"))
            gone = c["tx_drop"] + c["rx_miss"] + c["rx_left"]          # records that did not come; OVR also counts dropped frames that the filter would have stopped
            ok = ok and (gone <= z["OVR"] or z["OVR"] == 255 if "f0=" in ba else z["OVR"] == min(255, gone))
            ok = ok and not any(z.get(k, 1) for k in ("TEC", "BUSOFF", "REC", "late"))
        elif "yield" in name:   # can_gen.pe of the repository on the same full bus: it gives way each time, so no arbitration is counted
            ok = bool(cl) and g["rx_bad"] == 0 and g["lec"] == 0 and " 21:" not in after(board, "CAN_COUNT ")[-1] and g.get("first_low", 1) + g.get("first_high", 1) == 0
        elif "crc" in name:     # the G474 names a CRC error and takes none of the chip's frames as right
            ok = g["lec"] >> 6 & 1 == 1 and g["rx"] == 0
        else:                   # another bit rate: no frame gets through, and the G474 reports an error
            ok = g["rx"] == 0 and g["tx_ok"] == 0 and g["lec"] != 0
        return ok, text
    if name.startswith(("i2c_", "smb_", "ctl_i2c", "ctl_smb")):
        r, c, st = after(pc, "I_SERVE ms="), after(board, "I2C_BOARD_COUNTS"), after(board, "I2C_BOARD_STATUS")
        if not r or not c or not st:
            return None, "no I_SERVE, I2C_BOARD_COUNTS or I2C_BOARD_STATUS line"
        g, b, z = fields(r[-1]), fields(c[-1]), fields(st[-1].replace("late0 ", "late0=").replace("late1 ", "late1="))
        o = dict(x.split("=") for x in ba.split())
        n = int(o["n"])
        keep = lambda d, ks: " ".join("%s=%s" % (k, d.get(k)) for k in ks.split())
        text = "G474 " + keep(g, "msgs aw ar rx rx_bad tx nackf berr arlo ovr pecerr wb rb bw unk") + " | chip " + keep(b, "probe_ack ack nack other timeout w_msgs r_msgs w_bytes r_bytes r_bad st_a0 st_a2 st_a6 st_a7 st_other ctl")
        same = o["seed"].lower() == pa.split()[3].lower() and ("i2c" if "i2c" in name else "smb") == pa.split()[0]
        quiet = not any(g[k] for k in ("berr", "arlo", "ovr", "unk")) and not b["timeout"] and not z["late1"] and not (z["late0"] and "smb" in name)
        if name.startswith("i2c_"):
            ok = b["probe_ack"] == 1 and b["ack"] == n == b["w_msgs"] + b["r_msgs"] and not (b["nack"] or b["other"] or b["r_bad"] or g["rx_bad"] or g["pecerr"])
            ok = ok and b["r_msgs"] > 0 and g["msgs"] == n + 1 and g["aw"] == b["w_msgs"] + 1 and g["ar"] == g["nackf"] == b["r_msgs"] and g["rx"] == b["w_bytes"] + 1 and g["tx"] == b["r_bytes"] + 1
            return same and quiet and ok, text
        good = b["probe_ack"] == 1 and b["wb"] == b["rb"] == b["bw"] == n == g["rb"] == g["bw"] and not (b["r_bad"] or g["rx_bad"] or b["st_other"])
        if name.startswith("smb_"):
            return same and quiet and good and b["st_a0"] == 3 * n and g["pecerr"] == 0 and g["wb"] == n + 1, text
        if "addr" in name:      # the G474 listens at another address: nothing is acknowledged
            return b["probe_ack"] == 0 and b["nack"] == n and b["ack"] == 0 and g["aw"] == g["ar"] == g["msgs"] == 0, text
        if "nack" in name:      # the chip refuses every byte it reads: what comes after the first is wrong, what it writes is right
            return b["r_bad"] > 0 and g["rx_bad"] == 0 and b["ack"] == n, text
        if "pec" in name:       # one message with one bit of its code wrong
            return quiet and good and g["pecerr"] == 1 and b["ctl"] == 0xA2 and b["st_a0"] == 3 * n, text
        w, r = smb_chance(int(o["seed"], 16), n)          # wrong polynomial: both sides refuse every message but those whose code is right by chance, and take exactly these
        return w + r < n and g["pecerr"] == g["pec_rx"] - w and b["st_a0"] == w + r and b["st_a6"] == 2 * n - w and b["st_a7"] == n - r, text + " | right by chance %d" % (w + r)
    if name.startswith(("spi_", "ctl_spi")):
        mode, br, seed, rounds = (pa.split() + ["1"])[:4]
        s = {l.split()[1]: fields(l) for l in after(pc, "SUM ")}
        w, f, late = after(board, "WATCH 00:"), after(board, "FIFO "), after(board, "LATE ")
        if set(s) != {"READ8", "READBAD", "WRITE8", "READ16", "WRITE16"} or not w or not f or not late:
            return None, "sums of %s, %d WATCH lines" % (sorted(s), len(w))
        r, want = list(bytes.fromhex(w[-1].split(":")[1])), spi_registers(int(seed, 16))
        diff = sum(a != b for a, b in zip(r, want)) + abs(len(r) - 128)
        reads, writes = [s["READ8"], s["READ16"], s["READBAD"]], [s["WRITE8"], s["WRITE16"]]
        text = "%d transfers, %d bytes, wrong bytes read %d, CRC errors %d (planted %d of %d), registers wrong at the end %d, framing codes %s, late %s" % (
            sum(x["n"] for x in s.values()), sum(x["bytes"] for x in s.values()), sum(x["bad"] for x in reads), s["READ8"]["crcerr"] + s["READ16"]["crcerr"],
            s["READBAD"]["crcerr"], s["READBAD"]["n"], diff, f[-1].split()[1], "".join(late[-1].split()[1:5]))
        if name.startswith("spi_"):
            _, m, khz = name.split("_")[:3]
            ok = m == "m" + mode and abs(144e3 / (2 << int(br)) / int(khz) - 1) < 0.001 and all(x["n"] == int(rounds) and not (x["ovr"] or x["modf"]) for x in s.values())
            ok = ok and not any(x["bad"] or x["cmd"] for x in reads) and not (s["READ8"]["crcerr"] or s["READ16"]["crcerr"]) and s["READBAD"]["crcerr"] == int(rounds)
            return ok and not any(x["miso_nonzero"] or x["crcerr"] for x in writes) and diff == 0 and f[-1].split()[1] == "-" and late[-1].split()[1:5] == ["0"] * 4, text
        return s["READ8"]["bad"] > 0 and s["READ16"]["bad"] > 0, text      # another clock mode, or the planted error: the bytes read are wrong
    if name.startswith(("lin_", "ctl_lin")):
        brr, seed, rounds = int(pa.split()[0]), int(pa.split()[1], 16), int(pa.split()[2])
        w, t, tab, late = after(board, "COUNT 0a:"), after(board, "TABLE a0:"), after(board, "READY"), after(board, "LATE ")
        fr = [l.split() for l in pc if l.startswith(("RECV ", "SEND "))]
        if len(fr) != 7 * rounds or not (w and t and tab and late):
            return None, "%d of %d frames recorded" % (len(fr), 7 * rounds)
        c, tb, start = (bytes.fromhex(x) for x in (w[-1].split(":")[1], t[-1].split(":")[1], tab[-1].split()[-1]))
        n = {"answered": 0, "data": 0, "checksum": 0, "flags": 0, "taken": 0}
        want = list(start)
        for i, l in enumerate(fr):
            r, k = divmod(i, 7)
            fid, pub, classic, size = LIN[k]
            data = xorshift(LIN_SEED + k if pub else seed + 0x100 * r + 0x10 + k, size)
            f, h = fields(" ".join(x for x in l if not x.startswith(("data=", "cs=")))), dict(x.split("=") for x in l if x.startswith(("data=", "cs=")))
            if l[:2] != ["RECV" if pub else "SEND", str(r)] or f.get("fid") != fid:
                continue        # no answer: the frame is not counted
            n["answered"] += 1
            n["data"] += h["data"] == bytes(data).hex() and (f["got"] == size + 1 if pub else f["echo_bad"] == 0)
            n["checksum"] += h["cs"] == "%02x" % lin_sum(fid, data, classic)
            n["flags"] += f["lbdf"] == f["hdr"] == f["fe"] == 1 and not (f["fe_other"] or f["ne"] or f["ore"])
            n["taken"] += f["cs_ok"] == (0 if k == 6 else 1) if pub else 1
            if not pub:
                want[10 * k + 2:10 * k + 2 + size] = data
        bit = c[0] << 8 | c[1]
        text = "%d frames: " % len(fr) + " ".join("%s %d" % kv for kv in n.items()) + " | chip: bit %d ticks, headers %d, right %d, errors %d, table %s, late %s" % (
            bit, c[4], c[5], c[6], "as sent" if bytes(want) == tb else "DIFFERS", "".join(late[-1].split()[1:5]))
        if name.startswith("lin_"):
            ok = all(v == 7 * rounds for v in n.values()) and int(name.split("_")[1]) == round(FK / brr) and abs(bit * TICK * FK / brr - 1) < 0.005
            return ok and c[4] == c[5] == 7 * rounds % 256 and c[6] == 0 and bytes(want) == tb and late[-1].split()[1:5] == ["0"] * 4, text
        # the planted error, no carry in the checksum that the chip sends: the G474 refuses the frames whose sum has a carry, and takes no wrong data
        return n["answered"] == n["data"] == n["flags"] == 7 * rounds and n["taken"] < 7 * rounds, text
    if name.startswith(("card_", "ctl_card")):
        o = dict(x.split("=") for x in pa.split())
        seed, rounds = int(o["seed"], 16), int(o.get("rounds", 1))
        e, fl = after(board, "CARD_BOARD_END_CNT"), after(board, "CARD_BOARD_FILE")
        ans = [l[4:].split() for l in pc if l.startswith("ANS ")]
        st, x = [x for x in ans if x[0] == "K_STAT"], [x for x in ans if x[0] in ("K_ATR", "K_APDU", "NONE")]       # NONE: no answer within 10 s
        if len(x) != 8 * rounds + 1 or len(st) != 3 or not (e and fl and after(board, "CARD_BOARD_READY")):
            return None, "%d of %d answers recorded" % (len(x), 8 * rounds + 1)
        atrs, cmds = x[::8], [y for i, y in enumerate(x) if i % 8]
        part = lambda x: dict(y.split("=", 1) for y in x if "=" in y)
        file, want = xorshift(seed, 16), []
        for r in range(rounds):
            file, w = card_round(xorshift(seed + r & 0xFFFFFFFF, 48)[16:], file)
            want += w
        right = sum(x[:2] == ["K_APDU", "ok"] and (part(x)["sw"].lower(), part(x)["procs"], part(x)["data"]) == w for x, w in zip(cmds, want))
        resets = sum(x[:2] == ["K_ATR", "ok"] and part(x)["tck"] == "ok" and part(x)["atr"] == CARD_ATR for x in atrs)
        g, c = part(st[-1]), fields(e[-1])
        errs = {k: int(g[k]) for k in ("pe", "fe", "ne", "ore", "txfe", "timeouts")}
        kept = fl[-1].split()[1] == "now=" + bytes(file).hex()
        text = "answers to reset %d of %d, commands %d of %d | G474 %s | card %s, file %s" % (
            resets, rounds + 1, right, 7 * rounds, " ".join("%s=%d" % kv for kv in errs.items()), " ".join("%s=%d" % kv for kv in c.items()), "as written" if kept else "DIFFERS")
        if name.startswith("card_"):
            return "seed=" + o["seed"] in ba.split() and resets == rounds + 1 and right == 7 * rounds and not any(errs.values()) and not any(c.values()) and kept, text
        return errs["pe"] > 0 and c["rep"] > 0, text      # the planted error, a wrong parity bit: the G474 refuses the character on the wire and the card repeats it
    if name.startswith("enc_"):
        mv = [tuple(int(x) for x in re.findall(r"-?\d+", l)[:3]) for l in after(board, "MOVE dir")]
        rest = [fields(l)["delta"] for l in after(pc, "ENC_REST ")][1:]     # the first rest is the start
        want = [(-1 if d else 1) * ENC_SIGN * n for d, _, n in mv]
        if not mv or len(rest) != len(mv):
            return None, "%d moves, %d rests" % (len(mv), len(rest))
        return rest == want, "counts %s, moves %s" % (rest, want)
    if name.startswith("pwm_"):
        d = [x for x in ba.split() if x.startswith("0x14=") or x.startswith("20=")]
        b = bytes.fromhex(d[0].split("=")[1]) if d else bytes([1000 >> 8, 1000 & 255, 300 >> 8, 300 & 255, 1])
        per, high = round((b[0] << 8 | b[1]) * TICK * FK, 3), round((b[2] << 8 | b[3]) * TICK * FK, 3)
        r = [fields(l) for l in after(pc, "PWM ") if "U_PWM ok" in l]
        if len(r) != int(pa.split()[2]):
            return None, "%d of %s measurements" % (len(r), pa.split()[2])
        lo, hi = lambda k: min(x[k] for x in r), lambda k: max(x[k] for x in r)
        ok = abs(lo("pmin") - per) <= PWM_PER and abs(hi("pmax") - per) <= PWM_PER and lo("hmin") >= high + PWM_HIGH[0] and hi("hmax") <= high + PWM_HIGH[1]
        return ok, "period %d to %d (set %.1f), high %d to %d (set %.1f), %d pulses, lost %d" % (lo("pmin"), hi("pmax"), per, lo("hmin"), hi("hmax"), high, sum(x["periods"] for x in r), sum(x["lost"] for x in r))
    return None, "no rule for this row"


def main(plan, ev):
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
    n = {"PASS": 0, "FAIL": 0, "MISSING": 0}
    ctl = 0
    for name, _, _, _, _, _, ba, _, pa in rows:
        ok, text = judge(name, "" if ba == "-" else ba, "" if pa == "-" else pa, read("%s/run_main/%s.txt" % (ev, name)), read("%s/03_logs/board_%s.txt" % (ev, name)))
        v = "MISSING" if ok is None else "PASS" if ok else "FAIL"
        n[v] += 1
        ctl += name.startswith("ctl_")
        print("ROW %s %s %s" % (name, v, text[:600]))
    v = "INCOMPLETE" if n["MISSING"] else "FAIL" if n["FAIL"] else "PASS"
    print("UNITS_JUDGE %s rows=%d controls=%d pass=%d fail=%d missing=%d" % (v, len(rows) - ctl, ctl, n["PASS"], n["FAIL"], n["MISSING"]))
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
