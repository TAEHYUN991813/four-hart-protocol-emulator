#!/usr/bin/env python3
# 추첨 프로토콜(PS/2, M-Bus, SeaTalk 1, DS1302, HDQ, PlayStation 패드) G474 보드 시험의 판정 함수: judge_units.py 의 judge() 와 같은 꼴로 PC 기록(G474 답, 공개 코드의 풀이)과 보드 기록을 규칙과 비교
"""usage: python3 -B judge_lottery5.py <plan.tsv> <evidence folder>   (run_main/<name>.txt and 03_logs/board_<name>.txt, as run_units.sh)
       or import judge_lottery5 and call judge(name, board args, PC args, PC lines, board lines) -> (True|False|None, text)
Rules (every number fixed before the run):
  mbus_<baud>_a<addr>    the chip is an M-Bus slave (mbus.pe), USART1 of the G474 the master, 8E1 with parity, framing and noise flags
                         of its own; every request frame made by libmbus, every answer parsed by libmbus. Every round: SND_NKE answered
                         E5; REQ_UD2 (FCB 1, FCB 0, test address FE, and again after an SND_UD) answered with an RSP_UD that libmbus
                         parses (check sum, lengths, stop byte), C 08, the chip's address, CI 72, the identification, version, access
                         number and every record value of the seed; no answer to another address, to a wrong check sum, to odd parity
                         or to SND_UD; no parity, framing, noise or overrun flag; the first answer byte between 11 and 330 bit times
                         after the request (M-Bus documentation p.25, the 50 ms part not used); the chip's data memory as loaded, no
                         hart late; the bit rate of the G474 within 0.1 % of the name
  ctl_mbus_lfield        planted bug (L field one short): every RSP_UD refused by libmbus, every E5 still there
  ctl_mbus_rxpar         planted bug (parity of received characters not checked): the request with odd parity answered every round
  ctl_mbus_rate          the G474 at half the chip's bit rate: no request answered as wanted
  stk_send_<baud>        the chip is a SeaTalk 1 talker (seatalk1.pe SEND, one open-drain line), USART1 of the G474 in single-wire
                         half-duplex mode with 9-bit characters (bit 8 = command bit) listens: every datagram of the seed arrived
                         whole and right, in order, no cut datagram, no stray character, no framing, noise or overrun flag, at least
                         10 bit times of mark before every command character (Part 1, collision management), no mark inside a datagram
                         longer than half a bit; the chip answered A0 with 0 collisions to every SEND; no hart late
  stk_listen_<baud>      the G474 sends the datagrams of the seed (each character read back unchanged through the half-duplex echo, no
                         flag); the chip, listening, reported every one of them right and in order, then A0; no hart late
  ctl_stk_cmdbit         planted bug (command bit on every character): no datagram arrives right at the G474
  ctl_stk_msb            planted bug (received bits taken MSB first): not every datagram reported right by the chip
  ctl_stk_rate           the G474 at twice the chip's bit rate: no datagram arrives right
  ps2_rx[_b]             the chip is a PS/2 keyboard (ps2_device.pe), the G474 the host: TIM3 captures every falling CLK edge and DMA copies
                         the DAT level at that edge. Every scan code of the seed arrived in order as one 11-clock frame with start 0, odd
                         parity and stop 1; no cut frame; clock period inside a frame 60 to 100 us (10 to 16.7 kHz) and at least 50 us
                         from one frame to the next; the board wrote all of them into the chip; no hart late
  ps2_tx[_b]             the G474 sends commands (request to send, the bits written by DMA at the device's falling edges): every command
                         acknowledged at the 11th clock, every answer as the keyboard's (FA, EE, FA AA after FF, the last byte again
                         after FE, FE after a byte with a wrong parity bit) in frames without error; the chip reported every command
                         byte with status 1 exactly for the planted wrong parity bits; no hart late
  ps2_inh_k<k>           the G474 inhibits every frame at its k-th falling edge (CLK held low by PA9, written by DMA at that edge, let go
                         150 us later): every frame stopped there with its first k bits right, then sent again whole and right (Chapweske:
                         abort and retransmit when the host inhibits before the 11th clock); the board wrote all bytes; no hart late
  ctl_ps2_par            planted bug (even parity sent): every frame has a parity error at the G474
  ctl_ps2_noack          planted bug (no acknowledge): no command acknowledged
  ds1302_<x>             the chip is a DS1302 (ds1302.pe with its pins moved), the G474 runs the public driver arduino-ds1302 unchanged:
                         every round the control register reads 00 after writeProtect(false) and 80 after writeProtect(true); the time
                         set by the burst write comes back from the burst read (the second may be one later); 31 RAM bytes by burst and
                         one by the single write come back; the single write with write protect on is refused. Last RAM as the seed's
                         last round at the G474 and in the chip's data memory. The clock: 0 s at 0.5 s after the time was set, s seconds
                         at s + 0.5 s (the G474's crystal against the chip's 1 ms tick), across 31-12-99 23:59:59 to 01-01-00, and no
                         second while halted; no hart late
  ctl_ds1302_wp          planted bug (write protect not obeyed): the single write with write protect on taken in every round
  hdq_<baud>_<x>         the chip is an HDQ device with 128 registers (hdq_device.pe), the host is the public hdq.py (hdq_python, TI SLUA408A
                         UART method) run unchanged on the PC; its serial port is USART1 of the G474 in single-wire half-duplex mode on
                         the HDQ line. Its demo writes 01 and 00 to registers 0 and 1 and must print value 0x0001; every round of -f
                         must print all 64 register pairs as the seed has them (with 01 00 in the first pair); every run ends without
                         an exception; no framing or overrun flag on the bytes read (the byte read after the break excepted); the noise
                         flag is counted but not ruled: a device 0 is 113 us low and its end falls on the sample of UART bit 5 or 6
                         (112.8 us), so the three samples may differ there (seen in the simulation), and hdq.py's F8 rule reads C0 and E0 alike;
                         the chip's registers at the end as the seed with 01 00; no hart late
  ctl_hdq_bug_one        planted bug (a 1 sent 75 us low): not every pair printed as the seed
  ctl_hdq_rate           the G474 at 38400 instead of 57600: not every pair printed as the seed
  psx_<kind>             the chip is a PlayStation pad (psx_pad.pe with its pins moved), SPI1 of the G474 the console (CPOL 1, CPHA 1, LSB
                         first, 281 kHz, the shift register of the unit): every pad access answered FF, the ID, 5A and the switch and
                         analog bytes of the seed; every memory card access (first byte 81) left without an answer (FF); the chip's
                         last MOT bytes those of the last pad access, its count of accesses that of the G474 (modulo 256); no hart late
  ctl_psx_msb            planted bug (answer bits MSB first): no pad access answered right"""
import os, re, sys

FK = 144e6


def fields(s):
    return {k: int(v, 16) if v.startswith("0x") else int(v) for k, v in re.findall(r"(\w+)=(0x[0-9A-Fa-f]+|-?\d+)", s)}


def words(s):
    return dict(x.split("=", 1) for x in s.split() if "=" in x)


def read(p):
    return open(p, encoding="utf8", errors="replace").read().splitlines() if os.path.exists(p) else []


def after(lines, tag):
    return [l[l.index(tag):] for l in lines if tag in l]


def bargs(ba):
    return dict(a.split("=", 1) for a in ba.split() if "=" in a)


# ---------------------------------------------------------------- M-Bus
def mbus_want(seed, nrec):
    """What libmbus has to find in the RSP_UD of the seed: identification (8 decimal digits), version, access number, values.
    Written from the rule in README_kit_mbus.md section 4, apart from board/mbus_board.py."""
    def nxt(x):
        x = (x ^ (x << 13)) & 0xFFFFFFFF
        x ^= x >> 17
        return (x ^ (x << 5)) & 0xFFFFFFFF
    x = nxt(seed)
    ident = "%08d" % (x % 100000000)
    x = nxt(x)
    version, access = x & 0xFF, (x >> 8) & 0xFF
    vals = []
    for _ in range(nrec):
        x = nxt(x)
        vals.append(str(x & 0x7FFFFFFF))
    return ident, version, access, vals


MBUS_ANSWER = {"nke": "e5", "ud2_fcb1": "rsp", "ud2_fcb0": "rsp", "ud2_fe": "rsp", "ud2_after": "rsp",
               "nke_other": "-", "ud2_other": "-", "ctl_cs": "-", "ctl_par": "-", "sndud": "-"}


def judge_mbus(name, ba, pa, pc, board):
    brr, addr, rounds = int(pa.split()[0]), int(pa.split()[1], 0), int(pa.split()[2])
    o = bargs(ba)
    seed, nrec = int(o.get("seed", "6d627573"), 16), int(o.get("nrec", "8"))
    q = [l for l in after(pc, "REQ ") if " || " in l]
    rd, dt, late = after(board, "READY "), after(board, "DATA "), after(board, "LATE ")
    if len(q) != len(MBUS_ANSWER) * rounds or not (rd and late and len(dt) >= 2):
        return None, "%d of %d requests recorded, board lines %d %d %d" % (len(q), len(MBUS_ANSWER) * rounds, len(rd), len(dt), len(late))
    ident, version, access, vals = mbus_want(seed, nrec)
    bit_us = brr / FK * 1e6
    res = {}
    flags = [0, 0, 0, 0]
    waits = []
    for l in q:
        head, lib = l.split(" || ")
        p = head.split()
        rname, g = p[2], words(head)
        lw = words(lib)
        if "sent" not in g:
            res.setdefault(rname, []).append("fail")
            continue
        for i, k in enumerate(("pe", "fe", "ne", "ore")):
            flags[i] += int(g[k])
        if g["got"] != "0":
            waits.append(int(g["wait_us"]) / bit_us - 10.5)
        if g["data"] == "-":
            got = "-"
        elif g["data"] == "e5":
            got = "e5"
        elif lib.startswith("LIBMBUS parse=0") and lw.get("data_parse") == "0":
            ok = (lw["c"], lw["a"], lw["ci"], lw["id"], int(lw["version"]), int(lw["access"]), lw["values"].split(","), lw["records"]) == \
                 ("08", "%02x" % addr, "72", ident, version, access, vals, str(nrec))
            got = "rsp" if ok else "rsp_wrong"
        else:
            got = "refused:" + lib.split()[1]
        res.setdefault(rname, []).append(got)
    right = {k: sum(x == MBUS_ANSWER[k] for x in v) for k, v in res.items()}
    m = {l.split(":")[0].split()[-1]: l.split(":")[1].strip() for l in dt}
    held = m.get("00") == "%02x72%02x" % (addr, 12 + 6 * nrec) and len(m.get("a0", "")) == 2 * (12 + 6 * nrec)
    quiet = late[-1].split()[1:3] == ["0", "0"]
    text = "%d rounds: as wanted %s | parity, framing, noise, overrun flags %s | first answer byte %.1f to %.1f bit times after the request | chip: data memory %s, late %s" % (
        rounds, " ".join("%s=%d" % (k, right.get(k, 0)) for k in MBUS_ANSWER), flags, min(waits) if waits else 0, max(waits) if waits else 0,
        "as loaded" if held else "DIFFER", "".join(late[-1].split()[1:3]))
    every = all(right.get(k, 0) == rounds for k in MBUS_ANSWER)
    if name.startswith("mbus_"):
        baud = int(name.split("_")[1])
        timing = bool(waits) and 11 <= min(waits) and max(waits) <= 330
        return every and not any(flags) and timing and held and quiet and abs(FK / brr / baud - 1) < 0.001, text
    if name == "ctl_mbus_lfield":
        ud2 = [x for k in ("ud2_fcb1", "ud2_fcb0", "ud2_fe", "ud2_after") for x in res.get(k, [])]
        return len(ud2) == 4 * rounds and all(x.startswith("refused") for x in ud2) and right.get("nke") == rounds, text
    if name == "ctl_mbus_rxpar":
        return res.get("ctl_par", []) == ["rsp"] * rounds and right.get("ud2_fcb1") == rounds, text
    if name == "ctl_mbus_rate":
        return sum(right.get(k, 0) for k in MBUS_ANSWER if MBUS_ANSWER[k] != "-") == 0, text
    return None, "no rule for this name"


# ---------------------------------------------------------------- SeaTalk 1
def judge_stk(name, ba, pa, pc, board):
    o, a = bargs(ba), pa.split()
    brr, mode, n = int(a[0]), a[1], int(o.get("n", "200"))
    late = after(board, "LATE ")
    if not late or not after(board, "READY "):
        return None, "no READY or LATE line"
    quiet = late[-1].split()[1:3] == ["0", "0"]
    if mode == "recv":
        r, sent = after(pc, "RECV S_RECV dg="), after(board, "STK_SENT ")
        if not r or not sent:
            return None, "no S_RECV or STK_SENT line"
        g, b = fields(r[-1]), fields(sent[-1])
        text = "G474: datagrams %d, right %d, wrong %d (first %d), characters %d (command %d), cut %d, stray %d, fe %d ne %d ore %d, mark before a datagram >= %.1f bits, inside <= %.1f | chip: SEND answered %d of %d, collisions %d, E1 %d, other %d, late %s" % (
            g["dg"], g["right"], g["bad"], g["first_bad"], g["chars"], g["cmdch"], g["cut"], g["stray"], g["fe"], g["ne"], g["ore"],
            g["idle_min_x10"] / 10, g["gap_max_x10"] / 10, b["answered"], b["n"], b["coll"], b["e1"], b["other"], "".join(late[-1].split()[1:3]))
        chip_ok = b["answered"] == b["n"] == n and b["coll"] == b["e1"] == b["other"] == 0
        if name.startswith("stk_send_"):
            whole = g["dg"] == g["right"] == n and not any(g[k] for k in ("bad", "cut", "stray", "fe", "ne", "ore"))
            return whole and g["idle_min_x10"] >= 100 and g["gap_max_x10"] <= 5 and chip_ok and quiet and abs(FK / brr / int(name.split("_")[2]) - 1) < 0.001, text
        if name in ("ctl_stk_cmdbit", "ctl_stk_rate"):
            return g["right"] == 0, text
        return None, "no rule for this name"
    s, h = after(pc, "SEND S_SEND dg="), after(board, "STK_HEARD ")
    if not s or not h:
        return None, "no S_SEND or STK_HEARD line"
    g, b = fields(s[-1]), fields(h[-1])
    text = "G474: sent %d datagrams, %d characters, echo wrong %d, fe %d ne %d ore %d | chip: reported %d, right %d, wrong %d (first %d), A0 %d, extra %d, junk %d, late %s" % (
        g["dg"], g["chars"], g["echo_bad"], g["fe"], g["ne"], g["ore"], b["n"], b["right"], b["wrong"], b["first_wrong"], b["a0"], b["extra"], b["junk"], "".join(late[-1].split()[1:3]))
    sent = g["dg"] == n and not any(g[k] for k in ("echo_bad", "fe", "ne", "ore"))
    if name.startswith("stk_listen_"):
        return sent and b["n"] == b["right"] == n and b["wrong"] == b["extra"] == b["junk"] == 0 and b["a0"] == 1 and quiet and abs(FK / brr / int(name.split("_")[2]) - 1) < 0.001, text
    if name == "ctl_stk_msb":
        return sent and b["right"] < n, text
    return None, "no rule for this name"


# ---------------------------------------------------------------- PS/2
def judge_ps2(name, ba, pa, pc, board):
    o, a = bargs(ba), pa.split()
    n, late = int(o.get("n", "0")), after(board, "LATE ")
    if not late or not after(board, "READY "):
        return None, "no READY or LATE line"
    quiet = late[-1].split()[1:3] == ["0", "0"]
    if a[0] == "inh":
        r, fed = after(pc, "INH P_INH n="), after(board, "PS2_FED ")
        if not r or not fed:
            return None, "no P_INH or PS2_FED line"
        g, b = fields(r[-1]), fields(fed[-1])
        text = "G474: frames inhibited at edge %d: %d, stopped and sent again right %d, first bits wrong %d, repeated frame wrong %d, edges missing %d | chip: fed %d of %d, late %s" % (
            g["k"], g["n"], g["right"], g["partial_bad"], g["full_bad"], g["no_edges"], b["written"], b["n"], "".join(late[-1].split()[1:3]))
        return g["n"] == g["right"] == n == b["written"] and not any(g[x] for x in ("partial_bad", "full_bad", "no_edges")) and quiet and name == "ps2_inh_k%d" % g["k"], text
    if a[0] == "rx":
        r, fed = after(pc, "RX P_RX frames="), after(board, "PS2_FED ")
        if not r or not fed:
            return None, "no P_RX or PS2_FED line"
        g, b = fields(r[-1]), fields(fed[-1])
        text = "G474: frames %d, right %d, wrong %d (first %d), cut %d, start %d parity %d stop %d errors, clock period %d to %d us, pause between frames >= %d us | chip: fed %d of %d, late %s" % (
            g["frames"], g["right"], g["bad"], g["first_bad"], g["odd_len"], g["start_err"], g["par_err"], g["stop_err"], g["per_min"], g["per_max"], g["gap_min"], b["written"], b["n"], "".join(late[-1].split()[1:3]))
        if name.startswith("ps2_rx"):
            whole = g["frames"] == g["right"] == n == b["written"] and not any(g[k] for k in ("bad", "odd_len", "start_err", "par_err", "stop_err"))
            return whole and 60 <= g["per_min"] and g["per_max"] <= 100 and g["gap_min"] >= 50 and quiet, text
        if name == "ctl_ps2_par":
            return g["frames"] > 0 and g["par_err"] == g["frames"] and g["right"] == 0, text
        return None, "no rule for this name"
    t, h = after(pc, "TX P_TX cmds="), after(board, "PS2_HEARD ")
    if not t or not h:
        return None, "no P_TX or PS2_HEARD line"
    g, b = fields(t[-1]), fields(h[-1])
    badpar = int(a[3])
    nbad = sum(1 for k in range(n) if badpar and k % badpar == badpar - 1)
    text = "G474: commands %d, acknowledged %d, answered right %d, wrong %d (first %d), no clock %d, answer frame errors %d %d | chip: heard %d, right %d, wrong %d, parity flags %d (planted %d), stop flags %d, late %s" % (
        g["cmds"], g["acked"], g["right"], g["wrong"], g["first_wrong"], g["no_clock"], g["ans_par_err"], g["ans_frame_err"],
        b["n"], b["right"], b["wrong"], b["par_flag"], nbad, b["stop_flag"], "".join(late[-1].split()[1:3]))
    if name.startswith("ps2_tx"):
        whole = g["cmds"] == g["acked"] == g["right"] == n and not any(g[k] for k in ("wrong", "no_clock", "ans_par_err", "ans_frame_err"))
        return whole and b["n"] == b["right"] == n and b["wrong"] == b["stop_flag"] == 0 and b["par_flag"] == nbad and quiet, text
    if name == "ctl_ps2_noack":
        return g["cmds"] == n and g["acked"] == 0, text
    return None, "no rule for this name"


# ---------------------------------------------------------------- DS1302
def ds1302_last_ram(seed, rounds):
    def nx(x):
        x = (x ^ (x << 13)) & 0xFFFFFFFF
        x ^= x >> 17
        return (x ^ (x << 5)) & 0xFFFFFFFF
    x = (seed + (rounds - 1) * 0x9E3779B9) & 0xFFFFFFFF or 1
    for _ in range(7):
        x = nx(x)
    ram = []
    for _ in range(31):
        x = nx(x)
        ram.append(x & 0xFF)
    x = nx(x)
    a = x % 31
    x = nx(x)
    ram[a] = x & 0xFF
    return bytes(ram).hex()


def judge_ds1302(name, ba, pa, pc, board):
    seed, rounds, s = int(pa.split()[0], 16), int(pa.split()[1]), int(pa.split()[2])
    r, c, mem, late = after(pc, "REG D_REG rounds="), after(pc, "CLK D_CLK s="), after(board, "DS_RAM a0:"), after(board, "LATE ")
    if not (r and c and mem and late):
        return None, "no D_REG, D_CLK, DS_RAM or LATE line"
    g, k, w = fields(r[-1]), fields(c[-1]), words(r[-1])
    want, chip_ram = ds1302_last_ram(seed, rounds), mem[-1].split(":")[1].strip()
    quiet = late[-1].split()[1:3] == ["0", "0"]
    text = "G474 (driver): %d rounds, time right %d wrong %d, RAM right %d (wrong bytes %d), single wrong %d, control register wrong %d %d, writes under protect taken %d; last RAM %s at the G474, %s in the chip | clock: %d s at 0.5 s, %d s at %d.5 s, date %s, %d s while halted | late %s" % (
        g["rounds"], g["time_ok"], g["time_bad"], g["ram_ok"], g["ram_bad_bytes"], g["single_bad"], g["wp0_bad"], g["wp1_bad"], g["wp_leak"],
        "as the seed" if w["last_ram"] == want else "DIFFERS", "as the seed" if chip_ram == want else "DIFFERS",
        k["at_half"], k["at_end"], s, words(c[-1])["date_end"], k["halted_moved"], "".join(late[-1].split()[1:3]))
    if name.startswith("ds1302_"):
        regs = g["rounds"] == g["time_ok"] == g["ram_ok"] == rounds and not any(g[x] for x in ("time_bad", "ram_bad_bytes", "single_bad", "wp0_bad", "wp1_bad", "wp_leak"))
        clock = k["at_half"] == 0 and k["at_end"] == s and words(c[-1])["date_end"] == "00-01-01" and k["halted_moved"] == 0
        return regs and w["last_ram"] == want == chip_ram and clock and quiet, text
    if name == "ctl_ds1302_wp":
        return g["wp_leak"] == rounds, text
    return None, "no rule for this name"


# ---------------------------------------------------------------- HDQ
def hdq_regs(seed):
    x, r = seed, []
    for _ in range(128):
        x = (x ^ (x << 13)) & 0xFFFFFFFF
        x ^= x >> 17
        x = (x ^ (x << 5)) & 0xFFFFFFFF
        r.append(x & 0xFF)
    r[0], r[1] = 1, 0
    return r


def judge_hdq(name, ba, pa, pc, board):
    brr, rounds = int(pa.split()[0]), int(pa.split()[1])
    seed = int(bargs(ba).get("seed", "4d0a0000"), 16)
    want = hdq_regs(seed)
    late, regs = after(board, "LATE "), after(board, "HDQ_REGS 00:")
    ends = [l.split()[1:] for l in after(pc, "END ") if l.startswith("END ")]
    if not late or not regs or len(ends) != rounds + 1:
        return None, "%d of %d hdq.py runs ended, board lines %d %d" % (len(ends), rounds + 1, len(late), len(regs))
    ok_runs = sum(1 for e in ends if e[1] == "rc=0")
    demo = [l for l in after(pc, "PY 0 ") if l.startswith("PY 0 value:")]
    pairs_ok, pairs = 0, 0
    for k in range(1, rounds + 1):
        for l in after(pc, "PY %d " % k):
            p = l.split()
            if len(p) >= 6 and p[0] == "PY" and p[3].startswith("R") and p[4].startswith("0x"):
                a = int(p[3][1:], 16)
                pairs += 1
                pairs_ok += int(p[4], 16) == (want[a + 1] << 8 | want[a])
    fl = [0, 0, 0]
    for l in after(pc, "R "):
        p = l.split()
        if len(p) > 3 and p[0] == "R" and p[2] != "1" and "H_R" in l:
            g = fields(l)
            fl[0] += g["fe"]; fl[1] += g["ne"]; fl[2] = max(fl[2], g["ore"])
    held = bytes.fromhex(regs[-1].split(":")[1].strip()) == bytes(want)
    quiet = late[-1].split()[1:3] == ["0", "0"]
    text = "hdq.py runs ended %d of %d, demo printed %s, register pairs as the seed %d of %d (%d expected), flags fe %d ne %d ore %d | chip: registers %s, late %s" % (
        ok_runs, rounds + 1, demo[-1][5:].strip() if demo else "nothing", pairs_ok, pairs, 64 * rounds, fl[0], fl[1], fl[2], "as wanted" if held else "DIFFER", "".join(late[-1].split()[1:3]))
    if name.startswith("hdq_"):
        return ok_runs == rounds + 1 and bool(demo) and demo[-1].endswith("value: 0x0001") and pairs == pairs_ok == 64 * rounds and fl[0] == fl[2] == 0 and held and quiet and abs(FK / brr / int(name.split("_")[1]) - 1) < 0.001, text
    if name in ("ctl_hdq_bug_one", "ctl_hdq_rate"):
        return pairs_ok < 64 * rounds, text
    return None, "no rule for this name"


# ---------------------------------------------------------------- PlayStation pad
def judge_psx(name, ba, pa, pc, board):
    n, seed, pid, card, parts = int(pa.split()[0]), int(pa.split()[1], 16), int(pa.split()[2], 16), int(pa.split()[3]), int(pa.split()[4])
    polls, mot, late = [fields(l) for l in after(pc, "X_POLL n=")], after(board, "PSX_MOT "), after(board, "LATE ")
    if len(polls) != parts or not mot or not late:
        return None, "%d of %d polls, board lines %d %d" % (len(polls), parts, len(mot), len(late))
    ks = [k for k in range(n) if not (card and k % card == card - 1)]
    k = ks[-1]
    want_mot = "a0%02x%02x%02x" % ((seed + 7 * k) & 0xFF, ((seed >> 8) + 13 * k) & 0xFF, (len(ks) * parts) & 0xFF)
    s = {x: sum(p[x] for p in polls) for x in ("n", "pad", "right", "wrong", "card", "card_quiet")}
    quiet = late[-1].split()[1:3] == ["0", "0"]
    got_mot = mot[-1].split()[1] if len(mot[-1].split()) > 1 else "-"
    text = "G474: accesses %d (pad %d, card %d), pad answers right %d, wrong %d, card accesses silent %d | chip: 4D answer %s (wanted %s), late %s" % (
        s["n"], s["pad"], s["card"], s["right"], s["wrong"], s["card_quiet"], got_mot, want_mot, "".join(late[-1].split()[1:3]))
    if name.startswith("psx_"):
        return s["n"] == n * parts and s["pad"] == s["right"] == len(ks) * parts and s["wrong"] == 0 and s["card"] == s["card_quiet"] and got_mot == want_mot and quiet, text
    if name == "ctl_psx_msb":
        return s["pad"] > 0 and s["right"] == 0, text
    return None, "no rule for this name"


def judge(name, ba, pa, pc, board):
    if not pc or not after(pc, "DONE"):
        return None, "no complete record of the PC script"
    if name.startswith(("mbus_", "ctl_mbus")):
        return judge_mbus(name, ba, pa, pc, board)
    if name.startswith(("ps2_", "ctl_ps2")):
        return judge_ps2(name, ba, pa, pc, board)
    if name.startswith(("ds1302_", "ctl_ds1302")):
        return judge_ds1302(name, ba, pa, pc, board)
    if name.startswith(("hdq_", "ctl_hdq")):
        return judge_hdq(name, ba, pa, pc, board)
    if name.startswith(("psx_", "ctl_psx")):
        return judge_psx(name, ba, pa, pc, board)
    if name.startswith(("stk_", "ctl_stk")):
        return judge_stk(name, ba, pa, pc, board)
    return None, "no rule for this row"


def main(plan, ev):
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
    res = []
    for r in rows:
        name, ba, pa = r[0], "" if r[6] == "-" else r[6], "" if r[8] == "-" else r[8]
        ok, text = judge(name, ba, pa, read(os.path.join(ev, "run_main", name + ".txt")), read(os.path.join(ev, "03_logs", "board_%s.txt" % name)))
        res.append(ok)
        print("ROW %s %s %s" % (name, {True: "PASS", False: "FAIL", None: "MISSING"}[ok], text[:600]))
    ctl = sum(1 for r in rows if r[0].startswith("ctl_"))
    v = "INCOMPLETE" if None in res else "PASS" if all(res) else "FAIL"
    print("LOTTERY5_JUDGE %s rows=%d controls=%d" % (v, len(rows) - ctl, ctl))
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
