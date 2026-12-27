# UART 시험의 줄 목록(PC 쪽 속도와 형식, 칩 쪽 비트 길이와 형식, 보낼 바이트 수, 통과 조건)과 ftdi_sio 가 만드는 실제 속도의 계산
"""One list for the simulation, the runner's plan and the judge, so that they cannot differ.
chip bit time: whole ticks of 40 ns. It is chosen a little shorter than the PC's, because the chip sends back every character
with a queue of nine: a slower chip would lose characters in a long block."""


def ftdi_rate(baud):
    """The real rate of an FT4232H for a wanted one: ftdi_sio, ftdi_2232h_baud_base_to_divisor() (120 MHz / 10, eighths)."""
    if baud < 1200:
        raise ValueError("another clock is used below 1200 baud")
    d3 = (8 * 120000000 + 10 * baud // 2) // (10 * baud)       # DIV_ROUND_CLOSEST(8 * base, 10 * baud)
    if d3 < 8:
        raise ValueError("faster than the converter")
    return 96e6 / d3


def clean(p, c):
    """Every byte back and right, no error on either side."""
    return p["got"] == p["sent"] > 0 and p["bad"] == 0 and p["frame"] == p["parity"] == p["brk"] == 0 and c["ready"] == 1 and not any(c[k] for k in ("ovr", "framing", "parity", "both", "break"))


def chip_drops(p, c):
    """The PC sends the other parity: the chip counts parity errors (its counter stops at 255) and sends nothing back."""
    return p["got"] == 0 and p["bad"] == p["sent"] > 0 and c["parity"] == min(255, p["sent"]) and c["framing"] == 0


def pc_parity(p, c):
    """The chip sends every parity bit wrong: the bytes are right and the driver counts parity errors."""
    return p["got"] == p["sent"] > 0 and p["bad"] == 0 and p["parity"] > 0 and p["frame"] == 0


def pc_bytes(p, c):
    """The chip turns bit 0 of a character sent after a pause and makes the parity fit: only the comparison of the bytes sees it."""
    return p["got"] == p["sent"] > 0 and 0 < p["bad"] <= p["sent"] and p["parity"] == p["frame"] == 0


def both_wrong(p, c):
    """The PC's rate is 8 percent off: errors on both sides."""
    return p["bad"] > 0 and p["frame"] + p["brk"] > 0 and c["framing"] + c["both"] + c["break"] > 0


def R(name, baud, fmt, ticks, n, expect=clean, key="uart", chipfmt=None):
    return dict(name=name, baud=baud, fmt=fmt, ticks=ticks, n=n, expect=expect, key=key, chipfmt=chipfmt or fmt)


def setting(row):
    """BITH BITL NBITS PAR STOP of the chip program."""
    f = row["chipfmt"]
    return [row["ticks"] >> 8, row["ticks"] & 255, int(f[0]), "NOE".index(f[1]), int(f[2])]


K = 1024
ROWS = [
    R("115200_8N1", 115200, "8N1", 216, 128 * K),
    R("460800_8N1", 460800, "8N1", 54, 256 * K),
    R("921600_8N1", 921600, "8N1", 27, K * K),
    R("921600_8E1", 921600, "8E1", 27, 512 * K),
    R("921600_8O1", 921600, "8O1", 27, 512 * K),
    R("921600_7E1", 921600, "7E1", 27, 512 * K),
    R("921600_8N2", 921600, "8N2", 27, 512 * K),
    R("1000000_8N1", 1000000, "8N1", 25, 512 * K),
    R("3100000_8N1", 3100000, "8N1", 8, K * K),
    R("3100000_8E1", 3100000, "8E1", 8, 512 * K),
    R("ctl_pc_parity", 921600, "8O1", 27, 2 * K, chip_drops, chipfmt="8E1"),
    R("ctl_pc_rate", 1000000, "8N1", 27, 2 * K, both_wrong),
    R("ctl_chip_parity", 921600, "8E1", 27, 64 * K, pc_parity, key="uart_bug_parity"),
    R("ctl_chip_bit", 921600, "8E1", 27, 64 * K, pc_bytes, key="uart_bug_bit"),
]


def plan(short=False):
    """One line per row for the runner: name, key, seconds, chip setting in hex, baud, format, bytes."""
    out = []
    for r in ROWS:
        n = min(r["n"], 4 * K) if short else r["n"]
        wire = n * 12.0 / r["baud"] + n / 4096 * 0.03                # up to 12 bit times a byte, and 30 ms for every block
        out.append("\t".join(str(x) for x in (r["name"], r["key"], int(3 * wire) + 20, "".join("%02x" % x for x in setting(r)), r["baud"], r["fmt"], n)))
    return out


if __name__ == "__main__":
    import sys
    print("\n".join(plan("short" in sys.argv[1:])))
