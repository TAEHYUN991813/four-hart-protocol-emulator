#!/usr/bin/env python3
# G474 하드웨어 장치 시험의 시험 목록(TSV, 아홉 열)을 만드는 스크립트: 개발 측정(dev)과 본 실행(main)의 글자 수·시드만 다름
"""usage: python3 make_plan_units.py <uart|can|i2c|smbt|spi|pbspi|spic|lin|card|dmx|modbus> <dev|main> <seed text>  > plan.tsv
The seeds of the characters and frames are the first words of SHA-256(<seed text> <row name> <run>), so nobody picks them."""
import hashlib, sys
FK = 144_000_000
part, mode, text = sys.argv[1:4]
main = mode == "main"
PAR = {"8N1": 0, "8O1": 1, "8E1": 2}        # the chip's PAR byte


def seed(name, k):
    return int.from_bytes(hashlib.sha256(("%s %s %d" % (text, name, k)).encode()).digest()[:4], "big") or 1


def row(*c):
    print("\t".join(str(x) for x in c))


def uart(name, key, baud, fmt, block, gap, runs, chip_baud=None):
    bit = round(25_000_000 / (chip_baud or baud))
    data = "0=%02x%02x08%02x0100000000" % (bit >> 8, bit & 255, PAR[fmt])
    a = ["uart", round(FK / baud), fmt, block, gap]
    for k, n in enumerate(runs):
        a += [n, "%08x" % seed(name, k)]
    sec = 40 + int(1.5 * sum(n * 11 + n // block * gap for n in runs) / baud)
    row(name, "uart", "units_board.py", "images_uart.json", key, sec, data, "units_pc.py", " ".join(str(x) for x in a))


def can(name, key, kbit, n_tx, n_rx, gap_us, g_kbit=None, more="", s_name=None):
    s_tx, s_rx = seed(s_name or name, 0) & 0x7FFFFFFF, seed(s_name or name, 1) & 0x7FFFFFFF
    sec = 60 + int(1.5 * max(n_tx * (gap_us / 1e6 + 160 / kbit / 1e3), n_rx * (0.004 + 320 / kbit / 1e3)) * 2)
    row(name, "can", "can_board.py", "images_can.json", key, sec, ("%d %d %d %d %d %s" % (kbit, n_rx, s_rx, n_tx, s_tx, more)).strip(),
        "can_pc.py", "%d %d %d %d %d %d" % (g_kbit or kbit, n_tx, s_tx, n_rx, s_rx, gap_us))


def i2c(name, key, n, oa=42, more="", sec=None):
    sd = "%08x" % seed(name, 0)
    sec = sec or 60 + n // 5
    row(name, "i2c", "i2c_board.py", "images_i2c.json", key, sec, ("seed=%s n=%d %s" % (sd, n, more)).strip(),
        "i2c_pc.py", "%s %d 50 %s %d 3000" % ("smb" if "smb" in name else "i2c", oa, sd, (sec - 25) * 1000))


def spi(name, key, mode, br, rounds):
    s = "%08x" % seed(name, 0)
    row(name, "spi", "spi_board.py", "images_spi.json", key, 40 + rounds // 6, "seed=" + s, "spi_pc.py", "%d %d %s %d" % (mode, br, s, rounds))


def first_byte(x):
    """The first byte that the seed x gives, as in g474_lin_unit.c."""
    x ^= x << 13 & 0xFFFFFFFF
    x ^= x >> 17
    return (x ^ x << 5) & 255


def lin(name, key, baud, rounds):
    # the first seed for which no frame 0x3C (the fifth of a round) begins with a 0: that would be the command "go to sleep"
    s = next(s for s in (seed(name, k) & 0x7FFFFFFF for k in range(99)) if all(first_byte(s + 0x100 * r + 0x14) for r in range(rounds)))
    row(name, "lin", "lin_board.py", "images_lin.json", key, 40 + rounds * 7 // 10, "-", "lin_pc.py", "%d %08x %d" % (round(FK / baud), s, rounds))


def card(name, key, rounds):
    s = "%x" % (seed(name, 0) & 0x7FFFFFFF)
    row(name, "card", "card_board.py", "images_card.json", key, 40 + 3 * rounds, "seed=" + s, "card_pc.py", "seed=%s rounds=%d" % (s, rounds))


def smbt(name, khz, rounds, addr=42):
    s = "%08x" % seed(name, 0)
    # a call to another address leaves the registers as they were: the board side is told 0 rounds
    row(name, "smbt", "smbt_board.py", "images_smbt.json", "smbt", 60 + rounds // 20, "seed=%s rounds=%d" % (s, rounds if addr == 42 else 0),
        "smbt_pc.py", "%d %d %s %d %s" % (khz, addr, s, rounds, "%08x" % seed(name, 1) if addr == 42 else "-"))


def dmx(name, key, args):
    s = "%08x" % seed(name, 0)
    row(name, "dmx", "dmx_board.py", "images_dmx.json", key, 60, "seed=" + s, "dmx_pc.py", args % ((s, "%08x" % seed(name, 1)) if "rx" in key else s))


def modbus(name, key, baud, rounds):
    row(name, "modbus", "modbus_board.py", "images_modbus.json", key, 50 + 3 * rounds, "-", "modbus_pc.py", "%d %d" % (round(FK / baud), rounds))


def pbspi(name, chip_mode, mode, br, rounds, more=""):
    s = "%08x" % (seed(name, 0) & 0x7FFFFFFF)
    row(name, "spi", "spidpb_board.py", "images_spidpb.json", "spidpb_m%d" % chip_mode, 50 + rounds, ("seed=%s rounds=%d %s" % (s, rounds, more)).strip(), "spidpb_pc.py", "%d %d %s %d 200" % (mode, br, s, rounds))


def spic(name, key, mode, xfers):
    s, n = "%08x" % (seed(name, 0) & 0x7FFFFFFF), 16
    # 20 ms between the transfers; the first one 6 s after the board is ready, when the G474 listens
    row(name, "spic", "spic_board.py", "images_spic.json", key, 40 + xfers // 40, "seed=%s n=%d xfers=%d start_s=6" % (s, n, xfers), "spic_pc.py", "%d %d %s %d 3000" % (mode, n, s, 20000 + 25 * xfers))


print("# part, G474 program, board script, images file, key, seconds, board arguments, PC script, PC arguments")
if part == "uart":
    for baud, n in ((115200, 100000 if main else 20000), (1_000_000, 1000000 if main else 100000), (3_125_000, 1000000 if main else 100000)):
        for fmt in PAR:
            # one idle bit after 16 characters: the chip sends back with its own clock, and without a pause the faster of the two clocks wins (BRR 46 is 0.17 % faster than 3.125 Mbaud)
            uart("uart_%d_%s" % (baud, fmt), "uart", baud, fmt, 16, 1, [n] * (3 if main and baud > 115200 else 1))
    uart("uart_1000000_8N1_gap", "uart", 1_000_000, "8N1", 7, 13, [100000 if main else 20000])
    uart("ctl_uart_parity", "uart_bug_parity", 1_000_000, "8E1", 16, 0, [2000])
    uart("ctl_uart_bit", "uart_bug_bit", 1_000_000, "8N1", 16, 0, [2000])
    uart("ctl_uart_speed", "uart", 1_000_000, "8N1", 16, 0, [2000], chip_baud=1_250_000)
    row("enc_abz", "uart", "units_board.py", "images_uart.json", "enc", 60, "-", "units_pc.py", "enc 4 45")
    row("pwm_servo", "uart", "units_board.py", "images_uart.json", "pwm", 60, "-", "units_pc.py", "pwm 20000 3")
elif part == "i2c":
    i2c("i2c_417", "i2c_h30", 5000 if main else 500)
    i2c("i2c_100", "i2c_h125", 2000 if main else 500)
    i2c("smb_417", "smb", 1000 if main else 150)
    i2c("ctl_i2c_addr", "i2c_h30", 20, oa=43, more="probe_s=5")
    i2c("ctl_i2c_nack", "i2c_bug_nack", 100)
    i2c("ctl_smb_pec", "smb", 10, more="ctl_pec=1")
    i2c("ctl_smb_poly", "smb_bug_poly", 20, more="probe_s=5")
elif part == "spi":
    n = 2000 if main else 200
    for mode in range(4):
        spi("spi_m%d_1125" % mode, "spi_l4" if mode in (1, 2) else "spi_l0", mode, 6, n)
    spi("ctl_spi_mode", "spi_l0", 2, 6, 20)
    spi("ctl_spi_level", "spi_bug_level", 0, 6, 20)
elif part == "lin":
    n = 200 if main else 10
    lin("lin_19200", "lin", 19200, n)
    lin("lin_9600", "lin_9600", 9600, n)
    lin("ctl_lin_carry", "lin_bug_carry", 19200, 3)
elif part == "card":
    for k in "ab":
        card("card_" + k, "card", 100 if main else 5)
    card("ctl_card_parity", "card_bug_parity7", 1)
elif part == "smbt":
    for khz in (100, 400):
        smbt("smbt_%d" % khz, khz, 1000 if main else 100)
    smbt("ctl_smbt_addr", 400, 20, addr=43)
elif part == "dmx":
    dmx("dmx_tx", "dmx_tx", "tx 576 %s 512 40 " + ("10" if main else "2"))
    dmx("dmx_rx", "dmx_rx", "rx 576 %s %s 512 " + ("200" if main else "20"))
    dmx("ctl_dmx_slot", "dmx_tx_ctl_slot", "tx 576 %s 512 20 2")
    dmx("ctl_dmx_bit", "dmx_tx_bug_bit", "tx 576 %s 512 20 2")
elif part == "modbus":
    modbus("modbus_19200", "modbus", 19200, 20 if main else 3)
    modbus("modbus_115200", "modbus_115k", 115200, 50 if main else 3)
    modbus("ctl_modbus_parity", "modbus_bug_par", 19200, 2)
elif part == "pbspi":
    for br, khz in ((6, 1125), (5, 2250)):
        for mode in range(4):
            pbspi("pbspi_m%d_%d" % (mode, khz), mode, mode, br, 60 if main else 10)
    pbspi("ctl_pbspi_crc", 3, 3, 6, 20, more="ctl_crc=7")
    pbspi("ctl_pbspi_mode", 3, 1, 6, 20)
elif part == "spic":
    n = 2000 if main else 200
    for half, khz in ((25, 500), (12, 1042)):
        for mode in range(4):
            spic("spic_m%d_%d" % (mode, khz), "spic_m%d_h%d" % (mode, half), mode, n)
    for divi, khz in ((50, 500), (25, 1000)):
        for mode in (2, 3):
            spic("pbspic_m%d_%d" % (mode, khz), "pbspic_m%d_d%d" % (mode, divi), mode, n)
    spic("ctl_spic_mode", "spic_m3_h12", 2, 100)
    spic("ctl_spic_order", "spic_order_m0_h12", 0, 100)
else:
    for kbit in (125, 250, 500):
        can("can_%d" % kbit, "can", kbit, 3000 if main else 300, 3000 if main else 300, 20000 if main else 10000)
    # the G474 sends without a pause for about as long as the chip needs for its 400 frames; the filter keeps most of them from the host
    for kbit, n in ((125, 2400), (250, 4500), (500, 9000)):
        can("can_%d_arb" % kbit, "can_join", kbit, n, 400, 0, more="f0=2c/7c")
    can("ctl_can_yield", "can", 250, 4500, 400, 0, more="f0=2c/7c", s_name="can_250_arb")       # the same frames with can_gen.pe
    can("ctl_can_crc", "can_bug_crc", 500, 1, 20, 10000)
    can("ctl_can_speed", "can", 500, 20, 20, 10000, g_kbit=250)
