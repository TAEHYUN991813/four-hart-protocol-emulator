#!/usr/bin/env python3
# judge_units.py 의 시험: 흉내 낸 G474 프로그램과 칩 기록의 꼴로 맞는 기록과 일부러 틀린 기록을 만들어, 맞는 것은 PASS, 틀린 것은 FAIL, 빠진 것은 MISSING 이 나오는지 봄
"""usage: python3 -B test_judge.py <folder with the records of uart_agent/test_pc.sh (.../pc)> [<recount_units.py>]
Every case is one row of a plan with its two records. Last line: JUDGE_TEST PASS|FAIL <right> of <all>."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); UN = os.path.dirname(HERE)
PC = sys.argv[1]
rec = lambda n: open("%s/%s.txt" % (PC, n)).read()


def board(cnt=(0, 0, 0, 0, 0), late="0 0 0 0", extra=""):
    b = [0, 25, 8, 0, 1, 0, 0, cnt[0], 0, cnt[1], cnt[2], cnt[3], cnt[4]]
    return "1.000 READY uart 233 words, data 00:00\n%s2.000 WATCH 00:%s\n2.001 STATUS 00\n2.002 STATUS2 00\n2.003 LATE %s\n2.004 END after 1.0 s (END file), moves left 0\n" % (extra, bytes(b).hex(), late)


def can_pc(**k):
    d = dict(tx_ok=300, tx_left=0, rx=300, rx_bad=0, first_bad=-1, rx_extra=0, lost=0, lec=0, tec_max=0, rec_max=0, busoff=0, first_low=0, first_high=0)
    d.update(k)
    return "CAN_PC kbit 500\nC_STAT kbit=0\nC_CFG ok kbit=500\nC_RUN %s us=19071\nC_OFF\nDONE can_pc\n" % " ".join("%s=%s" % (a, "0x%02x" % v if a == "lec" else v) for a, v in d.items())


def can_board(late="0000", ovr=0, count="01:300 81:300", undone=0, tec=0, LOST=0, **k):
    d = dict(tx_ok=300, tx_drop=0, tx_bad=0, tx_left=0, rx_ok=300, rx_miss=0, rx_bad=0, rx_left=0, diffs=0, lost_low=0, lost_high=0, rx_filt=0)
    d.update(k)
    s = "TEC=%d BUSOFF=0 REC=0 STATE=0 OVR=%d LOST=%d late=%s" % (tec, ovr, LOST, late)
    return "0.028 CAN_BOARD_READY can 500 kbit/s\nCAN_COUNT records " + count + "\nCAN_LIST %s\nCAN_STATE done %s, done_s=%s loop_max_ms=2.6\nCAN_STATE end  %s\n" % (
        " ".join("%s=%d" % kv for kv in d.items()), None if undone else s, None if undone else "2.029", s)


def i2c_pc(**k):
    d = dict(ms=9000, msgs=61, aw=28, ar=33, rx=243, rx_bad=0, tx=321, nackf=33, berr=0, arlo=0, ovr=0, pecerr=0, wb=0, rb=0, bw=0, unk=0, pec_rx=0, dly_n=564, dly_max_us=50)
    d.update(k)
    return "ANS 1.0 I_CFG ok cr1=0x00000000\nANS 2.0 I_SERVE %s\nDONE i2c_pc i2c oa=42 dmax_us=50 seed=1234abcd answers=5/5\n" % " ".join("%s=%d" % kv for kv in d.items()).replace("tx=", "first_bad=- tx=")


def i2c_board(late=0, late1=0, **k):
    d = dict(ack=60, bw=0, ctl=0, nack=0, other=0, probe_ack=1, probes=2, r_bad=0, r_bytes=320, r_msgs=33, rb=0, st_a0=0, st_a1=0, st_a2=0, st_a6=0, st_a7=0, st_other=0, timeout=0, w_bytes=242, w_msgs=27, wb=0)
    d.update(k)
    return "1.0 I2C_BOARD probe ACK after 2 tries, 0.1 s\n2.0 I2C_BOARD_COUNTS key first_bad=- s=1.2 %s\n2.1 I2C_BOARD_STATUS key pc0 7 late0 %d late1 %d halted 0\n" % (" ".join("%s=%d" % kv for kv in d.items()), late, late1)


SMB_G = dict(msgs=181, aw=121, ar=60, rx=860, tx=60, nackf=60, wb=61, rb=60, bw=60)
SMB_C = dict(ack=0, w_msgs=0, r_msgs=0, w_bytes=0, r_bytes=60, wb=60, rb=60, bw=60, st_a0=180)
IB, IP, SP = "seed=1234abcd n=60", "i2c 42 50 1234abcd 120000 3000", "smb 42 50 1234abcd 120000 3000"


MOVES = "".join("%d.0 MOVE dir %d period %d ticks states %d\n" % (i, d, p, n) for i, (d, p, n) in enumerate([(0, 1000, 1234), (1, 100, 5000), (0, 31, 20000), (1, 31, 7)]))
CA, CP = "500 300 11 300 22", "500 300 22 300 11 10000"
U = "uart 144 8E1 1000 50 2000 ACE1 1000 1234567"
one = "uart 144 8E1 100 50 500 ACE1"
def spi(fault, mode="0", br="5"):
    t = tempfile.mkdtemp()
    subprocess.run([sys.executable, "-B", HERE + "/fake_spi.py", t, "x", mode, br, "5a17c0de", "6", fault], check=True)
    r = open(t + "/run_main/x.txt").read(), open(t + "/03_logs/board_x.txt").read()
    shutil.rmtree(t)
    return r


SPI = {f: spi(f) for f in ("none", "mode", "byte", "crc", "reg")}
SA = "0 5 5a17c0de 6"
PID = {0x10: 0x50, 0x3D: 0x7D, 0x20: 0x20, 0x11: 0x11, 0x3C: 0x3C, 0x21: 0x61, 0x12: 0x92}      # the protected identifiers of LIN 2.2A, table 2.4


def lin(rounds=3, bit=1302, fault="", late="0 0 0 0", heads=None, serr=0):
    """The records of a LIN row: the lines of lin_pc.py and lin_board.py, with the table that make_images_lin.py puts into the image."""
    sys.path.insert(0, UN + "/pc")
    x = __import__("card_pc").xs_bytes
    img = __import__("json").load(open(UN + "/images_lin.json"))["lin"]
    tab = list(img["core0"]["data"]["160"])
    start, seed, pc, n = bytes(tab).hex(), 0x5EED0001, ["G474 L_STAT on=0", "CFG L_CFG ok brr=7500"], 0
    for r in range(rounds):
        for fid, pub, cls, size, k in img["frames"]:
            data = x(img["seed"] + k, size) if pub else x(seed + 0x100 * r + 0x10 + k, size)
            v = sum(data) + (PID[fid] if not (tab[10 * k] & 0x80) else 0)
            cs = 255 - (v % 255 or 255) if v else 255                    # a sum with carry is the sum modulo 255
            ok = int(not (pub and fid == 0x12))
            n += 1
            if not pub:
                tab[10 * k + 2:10 * k + 2 + size] = data
            here = n == 9
            if fault == "data" and here: data = [data[0] ^ 4] + data[1:]
            if fault == "sum" and here: cs ^= 1
            if fault == "carry" and pub and v > 255: cs, ok = 255 - v % 256, 0
            if fault == "noise" and here: ne = 1
            else: ne = 0
            if fault == "taken" and fid == 0x12: ok = 1
            if fault == "echo" and not pub and r == 1: echo = 2
            else: echo = 0
            if fault == "silent" and here:
                pc.append("%s %d L_DEAD no answer to 'x' in 3 s" % ("RECV" if pub else "SEND", r)); continue
            head = "fid=0x%08X lbdf=1 fe=1 fe_other=0 ne=%d ore=0 hdr=1" % (fid, ne)
            pc.append(("RECV %d L_RECV %s got=%d cs_ok=%d data=%s cs=%02x" % (r, head, size + 1, ok, bytes(data).hex(), cs)) if pub else
                      ("SEND %d %08x L_SEND %s echo_bad=%d data=%s cs=%02x" % (r, seed + 0x100 * r + 0x10 + k, head, echo, bytes(data).hex(), cs)))
    if fault == "table": tab[33] ^= 1
    h = 7 * rounds % 256 if heads is None else heads
    c = [bit >> 8, bit & 255, bit * 13 >> 8, bit * 13 & 255, h, h, serr, 1, 4, 7, 0, 0, 0, 18]
    return "\n".join(pc + ["OFF L_OFF ok", "DONE lin %d" % n]) + "\n", "1.0 READY lin 498 + 9 words, table %s\n2.0 COUNT 0a:%s\n2.1 TABLE a0:%s\n2.2 LATE %s\n" % (start, bytes(c).hex(), bytes(tab).hex(), late)


def card(rounds=2, seed=0x29, fault="", **k):
    """The records of a card row, from the plan of card_pc.py."""
    sys.path.insert(0, UN + "/pc")
    m = __import__("card_pc")
    f, st, pc = None, dict(pe=0, fe=0, ne=0, ore=0, txfe=0, timeouts=0), ["ANS K_STAT cfg=0", "ANS K_CFG ok brr=12856"]
    atr = "ANS K_ATR ok n=11 atr=%s tck=ok hist=4a53453031 ts_ck=1234 pe=0 fe=0" % m.hx(m.ATR)
    for r in range(rounds):
        f0, f, cases = m.card_plan(seed + r, f)
        pc += ["WANT atr atr=%s tck=ok hist=4a53453031 file_before=%s file_after=%s" % (m.hx(m.ATR), m.hx(f0), m.hx(f)), atr]
        for i, (name, hdr, data, sw, procs, back) in enumerate(cases):
            back = list(back)
            pc.append("WANT %s sw=%04X procs=%s n=%d data=%s" % (name, sw, m.hx(procs), len(back), m.hx(back)))
            if fault == "data" and i == 2: back[-1] ^= 1
            if fault == "status" and i == 6: sw = 0x9000
            if fault == "dead" and i == 3 and r == 1: pc.append("ANS NONE after 10.0 s"); continue
            pc.append("ANS K_APDU ok sw=%04X procs=%s n=%d data=%s pe=%d fe=0" % (sw, m.hx(procs), len(back), m.hx(back), 2 * (fault == "parity")))
    st.update({a: v for a, v in k.items() if a in st})
    s2 = "ANS K_STAT cfg=1 brr=12856 rx=99 bit7=0 " + " ".join("%s=%d" % kv for kv in st.items())
    pc += [s2, atr if fault != "atr" else atr.replace("3b95", "3b96"), s2, "DONE card steps 9 answers 9 missing 0"]
    now = m.hx(f) if fault != "file" else m.hx([f[0] ^ 1] + f[1:])
    bd = "1.0 CARD_BOARD_READY card words=700 seed=%x settings ok atr=- file=-\n2.0 CARD_BOARD_END_CNT perr=%d rep=%d fail=%d\n2.1 CARD_BOARD_FILE now=%s seeded=%s\n2.2 CARD_BOARD_LATE core0=00\n" % (
        seed, k.get("perr", 0), k.get("rep", 0), k.get("fail", 0), now, m.hx(m.xs_bytes(seed, 16)))
    return "\n".join(pc) + "\n", bd


def words32(x, n):
    """xorshift32, written apart from the judge."""
    r = []
    while len(r) < n:
        x = (x ^ (x * 8192)) % 4294967296
        x = x ^ (x // 131072)
        x = (x ^ (x * 32)) % 4294967296
        r.append(x)
    return r


def smbt(rounds=20, seed=0x2C0FFEE1, addr=0x42, bad="0bad0bad", fault="", **k):
    """The records of an SMBus device row: the lines of smbt_pc.py and smbt_board.py."""
    n, none = rounds, addr != 0x42
    g = dict(rounds=n, ww=n, ww_nack=n * none, rw=n, rw_nack=n * none, rw_bad=0, wb=n, wb_nack=n * none, rb=n, rb_nack=n * none, rb_bad=0, pecerr=0, berr=0, arlo=0, tmo=0, first_bad=-1)
    b = dict(ww_st=1, ww_sent=3, wb_st=1, wb_sent=2, rw_before="0x1234", rw_after="0x1234", rb_before="0x56", rb_after="0x56", same=1, pecerr=0)
    c = dict(c_wr=0 if none else 2 * n % 256, c_pec=0 if none else 2, c_to=0, reg_diff=0, first_diff="-", late0=0, late1=0, pc0=9)
    for d in (g, b, c):
        d.update({a: v for a, v in k.items() if a in d})
    regs = [0xEE] * 48
    if not none:
        for i, x in enumerate(words32(seed, 2 * n)):
            j = i // 2 % 16
            if i % 2: regs[32 + j] = x % 256
            else: regs[2 * j], regs[2 * j + 1] = x % 256, x // 256 % 256
    if fault == "register": regs[5] ^= 1
    line = lambda d: " ".join("%s=%s" % kv for kv in d.items())
    pc = ["ANS 1.0 B_STAT cr1=0x00000000 on=0", "ANS 1.1 B_CFG ok cr1=0x00800001", "ANS 2.0 B_SESS " + line(g)] + (["ANS 2.1 B_BAD " + line(b)] if bad != "-" else []) + ["DONE smbt_pc khz=100"]
    return "\n".join(pc) + "\n", "1.0 SMBT_BOARD_READY smbt 177 words\n3.0 SMBT_BOARD_COUNTS smbt %s\n3.1 SMBT_BOARD_REGS smbt A0:%s DM00:42\n" % (line(c), bytes(regs).hex())


def dmx_tx(rounds=2, npkt=20, late="0 0", first="-1", **k):
    d = dict(pkts=npkt, short=0, long=0, brk=npkt + 1, fe_other=0, ne=0, ore=0, sc_bad=0, bad=0, first_bad=first, pre=0, per_min=22768, per_max=22769, us=455360)
    d.update(k)
    l = "D_RECV " + " ".join("%s=%s" % kv for kv in d.items())
    return "G474 D_STAT brr=0\nCFG D_CFG ok brr=576\n" + "".join("RECV %d %s\n" % (r, l) for r in range(rounds)) + "OFF D_OFF ok\nDONE dmx %d\n" % rounds, (
        "1.0 READY dmx_tx tx 141 words\n2.0 DATA 00:002c04010200000000\n2.1 STATUS 00\n2.2 LATE %s\n2.3 END\n" % late)


def dmx_rx(npkt=20, seed=0x0D3A5121, taken=None, other=1, ferr=0, fault="", late="0 0", brk=60):
    chan = [x % 256 for x in words32(seed, 512)]
    if fault == "channel": chan[511] ^= 128
    if fault == "other": chan = [x % 256 for x in words32(0x5EEDB00B, 512)]
    m = bytes([0, 1, 0, 0, 0, 1, 0, npkt + 1 if taken is None else taken, other, ferr])
    l = lambda name, n, b: "SEND %s D_SEND pkts=%d bytes=%d brk_meas=%d mab_meas=2304 us=1\n" % (name, n, 513 * n, 144 * b + 30)
    return ("G474 D_STAT brr=0\nCFG D_CFG ok brr=576\n" + l("main", npkt, 176) + l("min_92_12", 1, 92) + l("ctl_brk60", 1, brk) + l("ctl_sc_cc", 1, 176) + "OFF D_OFF ok\nDONE dmx 4\n",
            "1.0 READY dmx_rx rx 132 words\n2.0 CHAN 1:%s\n2.1 CHBAD 0 first -1\n2.2 DATA 00:%s\n2.3 LATE %s\n" % (bytes(chan).hex(), m.hex(), late))


def modbus(rounds=2, brr=7500, fault="", late="0 0", count=None):
    """The records of a Modbus row: the requests of modbus_pc.py, the answers as docs/modbus.md writes them."""
    sys.path.insert(0, UN + "/pc")
    req = __import__("modbus_pc").requests
    def crc16(b):
        c = 0xFFFF
        for v in b:
            for i in range(8):
                c = (c >> 1) ^ 0xA001 if (c ^ v >> i) & 1 else c >> 1
        return bytes([c & 255, c >> 8])
    pre = lambda k: [k, 0x5A ^ k]
    pc, n = ["G474 M_STAT brr=0", "CFG M_CFG ok brr=%d" % brr], 0
    r5 = pre(5)
    for r in range(rounds):
        low = [b for k in range(48) for b in pre(k)]
        low[16:18] = [0x77, r]; low[10:12] = [0x5A, r]; low[20:24] = [0xAB, r, 0x01, r]
        want = [[1, 3, 6, 0, 0x5A, 1, 0x5B, 2, 0x58], [1, 6, 0, 5, 0x5A, r], [1, 3, 2, 0x5A, r], [1, 16, 0, 10, 0, 2], [1, 3, 4, 0xAB, r, 1, r], [1, 0x84, 1], [1, 0x83, 2], [1, 0x83, 3],
                None, None, None, [1, 3, 4, 7, 0x5D, 0x77, r], [1, 3, 96] + low]
        for (name, bad, q), a in zip(req(r), want):
            here = r == 1 and name == "rd5"
            if fault == "silent" and here: a = None
            if fault == "answers2" and name == "other_slave2": a = [2, 6, 0, 7, 17, 17]
            d = bytes(a) + crc16(a) if a else b""
            if fault == "byte" and here: d = d[:3] + bytes([d[3] ^ 1]) + d[4:]
            if fault == "crc" and here: d = d[:-1] + bytes([d[-1] ^ 1])
            pe = len(d) if fault == "parity" else 1 if fault == "one parity" and here else 0
            pc.append("REQ %d %s %d %s M_RESP sent=%d crc=0000 got=%d crc_ok=%d pe=%d fe=0 ne=0 ore=0 rto=%d wait_us=%d data=%s" % (
                r, name, bad, bytes(q).hex(), len(q) + 2, len(d), int(bool(d) and not (fault in ("byte", "crc") and here)), pe, bool(d), 2000 * bool(d), d.hex() or "-"))
            n += 1
    if fault == "registers": low[60] ^= 1
    c = [0, 12 * rounds % 256, rounds % 256, 3 * rounds % 256, 11 * rounds % 256, 0] if count is None else count
    return "\n".join(pc + ["OFF M_OFF ok", "DONE modbus %d" % n]) + "\n", "1.0 READY modbus 240 words, brr %d, registers 005a015b\n2.0 COUNT 00:%s\n2.1 REGS a0:%s\n2.2 STATUS 00\n2.3 LATE %s\n" % (brr, bytes(c).hex(), bytes(low).hex(), late)


def pbspi(rounds=5, seed=0x6B1D0E55, fault="", **k):
    c = dict(cmd_bad=0, first_bad="-", frames=2 * rounds, late=0, reads=rounds, s=2.5, w_bad=0, w_crc_bad=0, writes=rounds)
    c.update(k)
    pc = ["CMD 1 sstat", "ANS 1 S_STAT cr1=0x0000", "ANS 1 S_CFG ok"]
    for r in range(rounds):
        d, e, b, z = bytes(x % 256 for x in words32(seed + 2 * r, 16)), 0, 0, 0
        if fault == "mode": d, b, e, z = bytes(x >> 1 for x in d), 15, 1, 1
        if fault == "byte" and r == 3: d, b, e = bytes([d[0] ^ 1]) + d[1:], 1, 1
        if fault == "crc" and r == 2: e = 1
        if fault == "write" and r == 4: z = 1
        pc += ["CMD 2 sread 00 16 %x" % (seed + 2 * r), "ANS 2 S_READ n=16 cmd=00 bad=%d first_bad=-1 crc=12 crcerr=%d ovr=0 modf=0 rxcrc=0x0000 txcrc=0x0012 data=%s" % (b, e, d.hex()),
               "CMD 3 swrite 40 16 %x" % (seed + 2 * r + 1), "ANS 3 S_WRITE n=16 miso_nonzero=%d crcerr=0 ovr=0 modf=0 txcrc=0x0034 rxcrc=0x0000" % z]
    return "\n".join(pc + ["DONE spidpb_pc mode=0"]) + "\n", "1.0 SPIDPB_BOARD_READY spidpb_m0\n2.0 SPIDPB_BOARD_COUNTS spidpb_m0 %s\n" % " ".join("%s=%s" % kv for kv in c.items())


def spic(key="spic_m0_h25", n=16, xfers=400, late="0 0", **k):
    b = dict(first_bad="-", miso_bad=0, miso_xfer_bad=0, not_halted=0, s=16.2, timeout=0, xfers=xfers)
    g = dict(ms=17012, xfers=xfers, partial=0, rx_bytes=n * xfers, rx_bad=0, first_bad=-1, ore=0, ne=0, fe=0, idle_to=0, last_k=(xfers - 1) % 256, miso=1, dma_left_max=0)
    b.update({x[2:]: v for x, v in k.items() if x.startswith("b_")}); g.update({x: v for x, v in k.items() if not x.startswith("b_")})
    line = lambda d: " ".join("%s=%s" % kv for kv in d.items())
    pc = ["CMD 1 ystat", "ANS 1 Y_STAT cr1=0x00000000", "CMD 2 yserve 0", "ANS 9 Y_SERVE " + line(g), "ANS 9 Y_STAT cr1=0x00000000", "ANS 9 Y_OFF ok", "DONE spic_pc mode=0 n=16 seed=71c3a0f5 answers=4/4"]
    return "\n".join(pc) + "\n", "1.0 SPIC_BOARD_READY %s 64 words kind fw mode 0 seed 71c3a0f5 n 16 xfers 400 gap_ms 20\n2.0 SPIC_BOARD_COUNTS %s %s\n2.1 SPIC_BOARD_STATUS %s pc0 9 halted 0 late_seen %s fifo -\n" % (key, key, line(b), key, late)


SB, ST = "seed=2c0ffee1 rounds=20", "100 42 2c0ffee1 20 0bad0bad"
DT, DR = "tx 576 0d3a5121 512 20 2", "rx 576 0d3a5121 5eedb00b 512 20"
YB, YP = "seed=71c3a0f5 n=16 xfers=400 start_s=6", "0 16 71c3a0f5 30000 3000"
PB, PP = "seed=6b1d0e55 rounds=5", "0 6 6b1d0e55 5 200"
LA, CD = "7500 5eed0001 3", "seed=29 rounds=2"
CASES = [      # row, board arguments, PC arguments, PC record, board record, verdict
    ("uart_1000000_8E1", "0=001908020100000000", U, rec("uart_1M_8E1"), board(), "PASS"),
    ("uart_3125000_8N1", "0=000808000100000000", "uart 46 8N1 1000 50 10000 ACE1", rec("uart_3M125_8N1"), board(), "PASS"),
    ("uart_115200_8O1", "0=00d908010100000000", "uart 1250 8O1 200 20 1000 BEEF", rec("uart_115200_8O1"), board(), "PASS"),
    ("uart_1000000_8E1", "0=001908020100000000", one, rec("ctl_flip"), board(), "FAIL"),                       # wrong characters
    ("uart_1000000_8E1", "0=001908020100000000", one, rec("ctl_parity"), board(), "FAIL"),                     # wrong parity
    ("uart_1000000_8N1", "0=001908000100000000", "uart 144 8N1 1000 50 1000 ACE1", rec("lost"), board(), "FAIL"),     # characters lost
    ("uart_1000000_8N1", "0=001908000100000000", "uart 144 8N1 1000 50 1000 ACE1", rec("mute"), board(), "FAIL"),     # no answer at all
    ("uart_1000000_8E1", "0=001908020100000000", U, rec("uart_1M_8E1"), board(cnt=(0, 0, 1, 0, 0)), "FAIL"),   # the chip counted a parity error
    ("uart_1000000_8E1", "0=001908020100000000", U, rec("uart_1M_8E1"), board(late="0 0 1 0"), "FAIL"),        # a hart was late
    ("uart_1000000_8E1", "0=000808020100000000", U, rec("uart_1M_8E1"), board(), "FAIL"),                      # the chip was set to another speed
    ("uart_1000000_8O1", "0=001908010100000000", U, rec("uart_1M_8E1"), board(), "FAIL"),                      # the G474 was set to another format
    ("uart_1000000_8E1", "0=001908020100000000", U, rec("uart_1M_8E1").replace("DONE", "GONE"), board(), "MISSING"),
    ("uart_1000000_8E1", "0=001908020100000000", U + " 1000 77", rec("uart_1M_8E1"), board(), "MISSING"),      # one run was not answered
    ("uart_1000000_8E1", "0=001908020100000000", U, rec("uart_1M_8E1"), "", "MISSING"),
    ("ctl_uart_parity", "0=001908020100000000", one, rec("ctl_parity"), board(), "PASS"),
    ("ctl_uart_bit", "0=001908020100000000", one, rec("ctl_flip"), board(), "PASS"),
    ("ctl_uart_parity", "0=001908020100000000", U, rec("uart_1M_8E1"), board(), "FAIL"),                       # the planted error was not noticed
    ("ctl_uart_bit", "0=001908020100000000", U, rec("uart_1M_8E1"), board(), "FAIL"),
    ("ctl_uart_speed", "0=001408020100000000", U, rec("uart_1M_8E1"), board(), "FAIL"),
    ("ctl_uart_speed", "0=001408020100000000", U, rec("uart_1M_8E1").replace("fe=0", "fe=7"), board(), "PASS"),
    ("can_500", CA, CP, can_pc(), can_board(), "PASS"),
    ("can_500", CA, CP, can_pc(rx=299, rx_bad=1, first_bad=17), can_board(), "FAIL"),
    ("can_500", CA, CP, can_pc(lec=0x40), can_board(), "FAIL"),
    ("can_500", CA, CP, can_pc(tec_max=8), can_board(), "FAIL"),
    ("can_500", CA, CP, can_pc(), can_board(rx_ok=299, rx_miss=1, diffs=1), "FAIL"),
    ("can_500", CA, CP, can_pc(), can_board(late="0010"), "FAIL"),
    ("can_250", CA, CP, can_pc(), can_board(), "FAIL"),                                                        # name and setting differ
    ("can_500", "500 300 12 300 22", CP, can_pc(), can_board(), "FAIL"),                                       # the two sides had different lists
    ("can_500", CA, CP, can_pc(), can_board(tx_ok=280, tx_drop=20, ovr=20), "PASS"),                         # records of own frames dropped and counted
    ("can_500", CA, CP, can_pc(), can_board(tx_ok=280, tx_drop=20, ovr=19), "FAIL"),                         # one of them was not counted
    ("can_500", CA, CP, can_pc(rx=280, lost=20), can_board(tx_ok=280, tx_drop=20, ovr=20), "FAIL"),          # the frames themselves were lost
    ("can_500", CA, CP, can_pc(), can_board(rx_ok=298, rx_miss=2, ovr=2), "FAIL"),
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=90), "PASS"),
    ("can_500_arb", CA, CP, can_pc(first_low=54, first_high=1), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=90), "FAIL"),   # the G474 saw a higher identifier go first
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=90), "FAIL"),   # the chip counted no loss
    ("can_500_arb", CA, CP, can_pc(first_low=0), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=90), "FAIL"),   # the chip never went first
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=89, lost_high=1), "FAIL"),   # the higher identifier won once
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:200 21:90 81:120", lost_low=89), "FAIL"),                # one loss not explained
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=10, tx_drop=290, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=255, count="01:200 21:90 81:10", lost_low=90), "PASS"),
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=120, tx_drop=180, rx_ok=290, rx_miss=9, rx_left=1, diffs=9, ovr=190, count="01:290 81:120"), "PASS"),    # the records of the losses were dropped, the chip counted them
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=299, tx_drop=1, rx_ok=299, rx_miss=1, diffs=1, ovr=2, undone=1, count="01:299 21:5 81:299", lost_low=5), "PASS"),     # a dropped record: the script never saw the end
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=299, tx_drop=1, rx_ok=299, rx_miss=1, diffs=1, ovr=2, undone=1, tec=8, count="01:299 21:5 81:299", lost_low=5), "FAIL"),
    ("can_500_arb", CA, CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=299, tx_drop=1, rx_ok=299, rx_miss=1, diffs=1, ovr=1, undone=1, count="01:299 21:5 81:299", lost_low=5), "FAIL"),
    ("can_500_arb", CA, CP, can_pc(first_low=55, rx=299, rx_bad=1, first_bad=5), can_board(tx_ok=120, tx_drop=180, ovr=180, count="01:200 21:100 81:120", lost_low=100), "FAIL"),
    ("can_500", CA, CP, can_pc(), "", "MISSING"),
    ("can_500", CA, CP, can_pc().replace("C_RUN", "C_RUN fail"), can_board(), "MISSING"),
    ("ctl_can_crc", CA, CP, can_pc(tx_ok=0, rx=0, lec=0x40), can_board(tx_ok=0), "PASS"),
    ("ctl_can_crc", CA, CP, can_pc(), can_board(), "FAIL"),
    ("ctl_can_speed", CA, CP, can_pc(tx_ok=0, rx=0, lec=0x08), can_board(tx_ok=0), "PASS"),
    ("can_500_arb", CA + " f0=2c/7c", CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=280, tx_drop=20, rx_ok=100, rx_miss=9, rx_left=1, rx_filt=190, diffs=9, ovr=40, count="01:10 21:90 81:280", lost_low=90), "PASS"),   # most frames of the G474 filtered
    ("can_500_arb", CA + " f0=2c/7c", CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=280, tx_drop=20, rx_ok=100, rx_miss=9, rx_left=1, rx_filt=190, diffs=9, ovr=29, count="01:10 21:90 81:280", lost_low=90), "FAIL"),   # one missing record is not in the chip's count
    ("can_500_arb", CA + " f0=2c/7c", CP, can_pc(first_low=55), can_board(LOST=90, tx_ok=280, tx_drop=20, rx_ok=100, rx_miss=9, rx_left=1, rx_filt=189, diffs=9, ovr=40, count="01:10 21:90 81:280", lost_low=90), "FAIL"),   # one frame of the G474 not accounted for
    ("can_500_arb", CA + " f0=2c/7c", CP, can_pc(first_low=29), can_board(LOST=90, tx_ok=280, tx_drop=20, rx_ok=100, rx_miss=9, rx_left=1, rx_filt=190, diffs=9, ovr=40, count="01:10 21:90 81:280", lost_low=90), "FAIL"),   # too few contests to say anything
    ("ctl_can_yield", CA, CP, can_pc(rx=64), can_board(tx_ok=64, tx_left=236), "PASS"),
    ("ctl_can_yield", CA, CP, can_pc(), can_board(count="01:200 21:90 81:120", lost_low=90), "FAIL"),
    ("ctl_can_yield", CA, CP, can_pc(rx=64, first_low=1), can_board(tx_ok=64, tx_left=236), "FAIL"),
    ("ctl_can_speed", CA, CP, can_pc(), can_board(), "FAIL"),
    ("spi_m0_2250", "-", SA) + SPI["none"] + ("PASS",),
    ("spi_m0_2250", "-", SA) + SPI["mode"] + ("FAIL",),
    ("spi_m0_2250", "-", SA) + SPI["byte"] + ("FAIL",),                                                     # one byte wrong once
    ("spi_m0_2250", "-", SA) + SPI["crc"] + ("FAIL",),                                                      # the wrong CRC was not noticed
    ("spi_m0_2250", "-", SA) + SPI["reg"] + ("FAIL",),                                                      # a register changed that nobody wrote
    ("spi_m1_2250", "-", SA) + SPI["none"] + ("FAIL",),                                                     # name and setting differ
    ("spi_m0_1125", "-", SA) + SPI["none"] + ("FAIL",),
    ("spi_m0_2250", "-", "0 5 5a17c0de 7") + SPI["none"] + ("FAIL",),                                       # a round is missing
    ("spi_m0_2250", "-", SA, SPI["none"][0].replace("SUM WRITE16", "SUM X"), SPI["none"][1], "MISSING"),
    ("spi_m0_2250", "-", SA, SPI["none"][0], SPI["none"][1].replace("LATE 0 0", "LATE 1 0"), "FAIL"),
    ("ctl_spi_mode", "-", SA) + SPI["mode"] + ("PASS",),
    ("ctl_spi_mode", "-", SA) + SPI["none"] + ("FAIL",),
    ("i2c_417", IB, IP, i2c_pc(), i2c_board(), "PASS"),
    ("i2c_417", IB, IP, i2c_pc(rx_bad=1), i2c_board(), "FAIL"),
    ("i2c_417", IB, IP, i2c_pc(berr=1), i2c_board(), "FAIL"),
    ("i2c_417", IB, IP, i2c_pc(rx=242), i2c_board(), "FAIL"),                                                  # one byte never arrived
    ("i2c_417", IB, IP, i2c_pc(nackf=34), i2c_board(), "FAIL"),
    ("i2c_417", IB, IP, i2c_pc(), i2c_board(r_bad=1), "FAIL"),
    ("i2c_417", IB, IP, i2c_pc(), i2c_board(ack=59, nack=1), "FAIL"),
    ("i2c_417", IB, IP, i2c_pc(), i2c_board(late=1), "PASS"),                                                  # the target held the clock longer than half a period
    ("i2c_417", IB, IP, i2c_pc(), i2c_board(late1=1), "FAIL"),
    ("smb_417", IB, SP, i2c_pc(**SMB_G), i2c_board(late=1, **SMB_C), "FAIL"),
    ("i2c_417", IB, IP.replace("abcd", "abce"), i2c_pc(), i2c_board(), "FAIL"),                                # the two sides had different streams
    ("i2c_417", IB, IP, i2c_pc(), "", "MISSING"),
    ("smb_417", IB, SP, i2c_pc(**SMB_G), i2c_board(**SMB_C), "PASS"),
    ("smb_417", IB, SP, i2c_pc(**dict(SMB_G, pecerr=1)), i2c_board(**SMB_C), "FAIL"),
    ("smb_417", IB, SP, i2c_pc(**SMB_G), i2c_board(**dict(SMB_C, st_a0=179, st_a7=1)), "FAIL"),
    ("smb_417", IB, SP, i2c_pc(**dict(SMB_G, unk=1)), i2c_board(**SMB_C), "FAIL"),
    ("ctl_i2c_addr", IB + " probe_s=5", IP.replace(" 42 ", " 43 "), i2c_pc(msgs=0, aw=0, ar=0, rx=0, tx=0, nackf=0), i2c_board(ack=0, nack=60, probe_ack=0, r_bytes=0), "PASS"),
    ("ctl_i2c_addr", IB + " probe_s=5", IP, i2c_pc(), i2c_board(), "FAIL"),
    ("ctl_i2c_nack", IB, IP, i2c_pc(tx=66), i2c_board(r_bad=250), "PASS"),
    ("ctl_i2c_nack", IB, IP, i2c_pc(), i2c_board(), "FAIL"),
    ("ctl_smb_pec", IB + " ctl_pec=1", SP, i2c_pc(**dict(SMB_G, msgs=182, wb=62, pecerr=1)), i2c_board(**dict(SMB_C, ctl=162)), "PASS"),
    ("ctl_smb_pec", IB + " ctl_pec=1", SP, i2c_pc(**SMB_G), i2c_board(**dict(SMB_C, ctl=160)), "FAIL"),
    ("ctl_smb_poly", IB, SP, i2c_pc(**dict(SMB_G, pecerr=140)), i2c_board(**dict(SMB_C, probe_ack=0, st_a0=0, st_a6=120, st_a7=60)), "PASS"),
    ("ctl_smb_poly", IB, SP, i2c_pc(**SMB_G), i2c_board(**SMB_C), "FAIL"),
    ("lin_19200", "-", LA) + lin() + ("PASS",),
    ("lin_19200", "-", "7500 5eed0001 40") + lin(40) + ("PASS",),                                           # more frames than the chip's 8-bit counters hold
    ("lin_9600", "-", LA) + lin() + ("FAIL",),                                                              # name and setting differ
    ("lin_9600", "-", "15000 5eed0001 3") + lin(bit=2604) + ("PASS",),
    ("lin_19200", "-", LA) + lin(bit=1330) + ("FAIL",),                                                     # the chip measured another bit time
    ("lin_19200", "-", LA) + lin(fault="data") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(fault="sum") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(fault="noise") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(fault="echo") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(fault="taken") + ("FAIL",),                                                # the G474 took the frame with the other kind of checksum
    ("lin_19200", "-", LA) + lin(fault="table") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(heads=20) + ("FAIL",),
    ("lin_19200", "-", LA) + lin(serr=1) + ("FAIL",),
    ("lin_19200", "-", LA) + lin(late="0 1 0 0") + ("FAIL",),
    ("lin_19200", "-", LA) + lin(fault="silent") + ("FAIL",),                                               # one frame was never answered
    ("lin_19200", "-", LA.replace("eed", "eee")) + lin() + ("FAIL",),                                       # another seed than the record
    ("lin_19200", "-", "7500 5eed0001 4") + lin() + ("MISSING",),
    ("lin_19200", "-", LA, lin()[0], "", "MISSING"),
    ("ctl_lin_carry", "-", LA) + lin(fault="carry") + ("PASS",),
    ("ctl_lin_carry", "-", LA) + lin() + ("FAIL",),                                                         # the planted error was not noticed
    ("card_29", "seed=29", CD) + card() + ("PASS",),
    ("card_29", "seed=29", CD) + card(fault="data") + ("FAIL",),
    ("card_29", "seed=29", CD) + card(fault="status") + ("FAIL",),
    ("card_29", "seed=29", CD) + card(fault="atr") + ("FAIL",),
    ("card_29", "seed=29", CD) + card(fault="file") + ("FAIL",),
    ("card_29", "seed=29", CD) + card(fault="dead") + ("FAIL",),                                                    # one command got no answer
    ("card_29", "seed=29", CD, card()[0].replace("ANS K_ATR ok", "NOTE K_ATR ok", 1), card()[1], "MISSING"),
    ("card_29", "seed=29", CD) + card(pe=1) + ("FAIL",),
    ("card_29", "seed=29", CD) + card(timeouts=1) + ("FAIL",),
    ("card_29", "seed=29", CD) + card(rep=1) + ("FAIL",),                                                   # the card had to repeat a character
    ("card_29", "seed=2a", CD) + card() + ("FAIL",),                                                        # the card was loaded with another file
    ("card_29", "seed=29", "seed=29 rounds=3") + card() + ("MISSING",),
    ("card_2a", "seed=2a", "seed=2a rounds=2") + card(seed=0x2a) + ("PASS",),
    ("ctl_card_parity", "seed=29", CD) + card(fault="parity", pe=40, rep=80) + ("PASS",),                                      # the data are right, the parity bits are not
    ("ctl_card_parity", "seed=29", CD) + card() + ("FAIL",),
    ("enc_abz", "-", "enc 4 45", rec("enc"), board(extra=MOVES), "PASS"),
    ("enc_abz", "-", "enc 4 45", rec("enc").replace("delta=5000", "delta=4999"), board(extra=MOVES), "FAIL"),
    ("enc_abz", "-", "enc 4 45", rec("enc").replace("delta=5000", "delta=-5000"), board(extra=MOVES), "FAIL"),
    ("enc_abz", "-", "enc 4 45", "\n".join(l for l in rec("enc").split("\n") if "ENC_REST 4" not in l), board(extra=MOVES), "MISSING"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm"), board(), "PASS"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm").replace("pmax=5760", "pmax=5770", 1), board(), "FAIL"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm").replace("hmin=1728", "hmin=1719").replace("pmin=5760", "pmin=5757"), board(), "PASS"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm").replace("hmin=1728", "hmin=1718", 1), board(), "FAIL"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm").replace("pmin=5760", "pmin=5756", 1), board(), "FAIL"),
    ("pwm_servo", "-", "pwm 1000 2", rec("pwm").replace("hmax=1728", "hmax=1729", 1), board(), "FAIL"),
    ("pwm_servo", "-", "pwm 1000 3", rec("pwm"), board(), "MISSING"),
    ("smbt_100", SB, ST) + smbt() + ("PASS",),
    ("smbt_100", "seed=2c0ffee1 rounds=300", "100 42 2c0ffee1 300 0bad0bad") + smbt(300) + ("PASS",),       # more values than the chip's 8-bit counter holds
    ("smbt_400", SB, ST) + smbt() + ("FAIL",),                                                              # name and setting differ
    ("smbt_100", SB, ST) + smbt(ww_nack=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(rb_bad=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(pecerr=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(berr=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(ww_st=0, ww_sent=4) + ("FAIL",),                                            # a wrong code was taken
    ("smbt_100", SB, ST) + smbt(same=0) + ("FAIL",),                                                        # a refused write was carried out
    ("smbt_100", SB, ST) + smbt(c_pec=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(c_wr=39) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(late0=1) + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(fault="register") + ("FAIL",),
    ("smbt_100", SB, ST) + smbt(bad="-") + ("MISSING",),
    ("smbt_100", SB, ST, smbt()[0], "", "MISSING"),
    ("ctl_smbt_addr", "seed=2c0ffee1 rounds=0", "400 43 2c0ffee1 20 -") + smbt(addr=0x43, bad="-") + ("PASS",),
    ("ctl_smbt_addr", "seed=2c0ffee1 rounds=0", "400 43 2c0ffee1 20 -") + smbt(bad="-") + ("FAIL",),        # the chip answered an address that is not its own
    ("dmx_tx", "-", DT) + dmx_tx() + ("PASS",),
    ("dmx_tx", "-", DT) + dmx_tx(bad=1, first="3:7") + ("FAIL",),
    ("dmx_tx", "-", DT) + dmx_tx(short=1, pkts=19) + ("FAIL",),
    ("dmx_tx", "-", DT) + dmx_tx(fe_other=1) + ("FAIL",),
    ("dmx_tx", "-", DT) + dmx_tx(per_max=22772) + ("FAIL",),
    ("dmx_tx", "-", DT) + dmx_tx(late="1 0") + ("FAIL",),
    ("dmx_tx", "-", DT) + dmx_tx(rounds=1) + ("MISSING",),
    ("ctl_dmx_slot", "-", DT) + dmx_tx(bad=20, first="0:300") + ("PASS",),
    ("ctl_dmx_slot", "-", DT) + dmx_tx(bad=20, first="0:299") + ("FAIL",),
    ("ctl_dmx_slot", "-", DT) + dmx_tx() + ("FAIL",),                                                       # the planted error was not noticed
    ("ctl_dmx_bit", "-", DT) + dmx_tx(bad=900, first="0:1", fe_other=800, long=3, pkts=0) + ("PASS",),
    ("ctl_dmx_bit", "-", DT) + dmx_tx() + ("FAIL",),
    ("dmx_rx", "-", DR) + dmx_rx() + ("PASS",),
    ("dmx_rx", "-", DR) + dmx_rx(fault="channel") + ("FAIL",),
    ("dmx_rx", "-", DR) + dmx_rx(fault="other") + ("FAIL",),                                                # a packet that is none was taken
    ("dmx_rx", "-", DR) + dmx_rx(taken=22) + ("FAIL",),
    ("dmx_rx", "-", DR) + dmx_rx(other=0) + ("FAIL",),
    ("dmx_rx", "-", DR) + dmx_rx(ferr=1) + ("FAIL",),
    ("dmx_rx", "-", DR) + dmx_rx(brk=70) + ("FAIL",),                                                       # the short break was not as short as asked
    ("dmx_rx", "-", DR, dmx_rx()[0], dmx_rx()[1].replace("CHAN 1:", "CHAN fail"), "MISSING"),
    ("modbus_19200", "-", "7500 2") + modbus() + ("PASS",),
    ("modbus_115200", "-", "1250 30") + modbus(30, 1250) + ("PASS",),
    ("modbus_115200", "-", "7500 2") + modbus() + ("FAIL",),                                                # name and setting differ
    ("modbus_19200", "-", "7500 2") + modbus(fault="byte") + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(fault="crc") + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(fault="silent") + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(fault="answers2") + ("FAIL",),                                 # it answered for another slave
    ("modbus_19200", "-", "7500 2") + modbus(fault="one parity") + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(fault="registers") + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(count=[0, 24, 2, 6, 22, 1]) + ("FAIL",),
    ("modbus_19200", "-", "7500 2") + modbus(late="1 0") + ("FAIL",),
    ("modbus_19200", "-", "7500 3") + modbus() + ("MISSING",),
    ("ctl_modbus_parity", "-", "7500 2") + modbus(fault="parity") + ("PASS",),
    ("ctl_modbus_parity", "-", "7500 2") + modbus() + ("FAIL",),
    ("ctl_modbus_parity", "-", "7500 2") + modbus(fault="one parity") + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi() + ("PASS",),
    ("pbspi_m1_1125", PB, PP) + pbspi() + ("FAIL",),                                                        # name and setting differ
    ("pbspi_m0_2250", PB, PP) + pbspi() + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(fault="byte") + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(fault="crc") + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(fault="write") + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(w_bad=1) + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(frames=9) + ("FAIL",),
    ("pbspi_m0_1125", PB, PP) + pbspi(late=1) + ("FAIL",),
    ("pbspi_m0_1125", PB.replace("55", "56"), PP) + pbspi() + ("FAIL",),                                    # the chip was loaded with another seed
    ("pbspi_m0_1125", PB, "0 6 6b1d0e55 6 200") + pbspi() + ("MISSING",),
    ("ctl_pbspi_crc", PB + " ctl_crc=2", PP) + pbspi(fault="crc") + ("PASS",),
    ("ctl_pbspi_crc", PB + " ctl_crc=2", PP) + pbspi() + ("FAIL",),
    ("ctl_pbspi_mode", PB, "1 6 6b1d0e55 5 200") + pbspi(fault="mode", frames=0) + ("PASS",),
    ("ctl_pbspi_mode", PB, "1 6 6b1d0e55 5 200") + pbspi() + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic() + ("PASS",),
    ("spic_m0_1042", YB, YP) + spic("spic_m0_h12") + ("PASS",),
    ("spic_m0_1042", YB, YP) + spic() + ("FAIL",),                                                          # name and setting differ
    ("spic_m1_500", YB, YP) + spic() + ("FAIL",),
    ("spic_m1_500", YB, YP.replace("0 16", "1 16")) + spic() + ("FAIL",),                                   # the two sides in different modes
    ("spic_m0_500", YB, YP) + spic("pbspic_m0_d50") + ("FAIL",),                                            # not the program of the name
    ("pbspic_m0_500", YB, YP) + spic("pbspic_m0_d50") + ("PASS",),
    ("pbspic_m0_1000", YB, YP) + spic("pbspic_m0_d25") + ("PASS",),
    ("pbspic_m0_500", YB, YP) + spic() + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(rx_bad=1) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(xfers=399, b_xfers=400, last_k=143) + ("FAIL",),                         # one transfer never arrived
    ("spic_m0_500", YB, YP) + spic(xfers=399) + ("FAIL",),                                                  # one was never sent
    ("spic_m0_500", YB, YP) + spic(partial=1) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(b_miso_bad=1, b_miso_xfer_bad=1, b_first_bad="7:3") + ("FAIL",),         # one wrong byte in an answer
    ("spic_m0_500", YB, YP) + spic(miso=0) + ("FAIL",),                                                     # the other side was told not to answer
    ("spic_m0_500", YB, YP) + spic(ore=1) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(fe=1) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(last_k=142) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(rx_bytes=6399) + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(late="1 0") + ("FAIL",),
    ("spic_m0_500", YB, YP) + spic(b_timeout=1) + ("FAIL",),
    ("spic_m0_500", YB.replace("f5", "f6"), YP) + spic() + ("FAIL",),                                       # another seed on each side
    ("spic_m0_500", YB, YP, spic()[0].replace("Y_SERVE", "Y_NONE"), spic()[1], "MISSING"),
    ("spic_m0_500", YB, YP, spic()[0], spic()[1].replace("SPIC_BOARD_COUNTS", "X"), "MISSING"),
    ("ctl_spic_mode", YB, "2 16 71c3a0f5 30000 3000") + spic("spic_m3_h12", rx_bad=6000) + ("PASS",),
    ("ctl_spic_mode", YB, "2 16 71c3a0f5 30000 3000") + spic("spic_m3_h12") + ("FAIL",),
    ("ctl_spic_order", YB, YP) + spic("spic_order_m0_h12", rx_bad=5800) + ("PASS",),
    ("ctl_spic_order", YB, YP) + spic("spic_order_m0_h12", rx_bad=399) + ("FAIL",),
]
right = 0
for i, (name, ba, pa, pc, bd, want) in enumerate(CASES):
    t = tempfile.mkdtemp()
    os.makedirs(t + "/run_main"); os.makedirs(t + "/03_logs")
    if pc: open("%s/run_main/%s.txt" % (t, name), "w").write(pc)
    if bd: open("%s/03_logs/board_%s.txt" % (t, name), "w").write(bd)
    open(t + "/plan.tsv", "w").write("# head\n" + "\t".join([name, "g", "b.py", "i.json", "k", "40", ba, "p.py", pa]) + "\n")
    r = subprocess.run([sys.executable, "-B", os.environ.get("JUDGE", UN + "/judge_units.py"), t + "/plan.tsv", t], capture_output=True, text=True)
    row, last = (r.stdout.split("\n") + ["", ""])[:2]
    got = (row.split() + ["", "", "none"])[2]
    all_ = {"PASS": "PASS", "FAIL": "FAIL", "MISSING": "INCOMPLETE"}[want]
    ok = got == want and last.startswith("UNITS_JUDGE %s " % all_) and (r.returncode == 0) == (want == "PASS")
    if len(sys.argv) > 2:       # the second count must say the same
        q = subprocess.run([sys.executable, "-B", sys.argv[2], t + "/plan.tsv", t + "/run_main", t + "/03_logs"], capture_output=True, text=True)
        g2 = (q.stdout.split() + ["", "none"])[1]
        if g2 != want: ok = False; print("SECOND COUNT case %d %s: want %s, got %s | %s %s" % (i, name, want, g2, q.stdout[:200], q.stderr[-300:]))
    right += ok
    if not ok: print("WRONG case %d %s: want %s, got %s | %s %s" % (i, name, want, got, r.stdout[:300], r.stderr[-300:]))
    shutil.rmtree(t)
print("JUDGE_TEST %s %d of %d" % ("PASS" if right == len(CASES) else "FAIL", right, len(CASES)))
sys.exit(right != len(CASES))
