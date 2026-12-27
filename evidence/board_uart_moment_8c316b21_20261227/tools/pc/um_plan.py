# 보드 시험의 줄 목록: 줄마다 상대 수신기의 설정, 칩에 줄 설정 20 바이트, 시간 한도. 실행기와 판정기가 같은 목록을 씀
"""python3 um_plan.py g474 [rounds] [short]     rows for the microcontroller
python3 um_plan.py conv [rounds] [short]     rows for the USB converter
One row a line, columns with tabs: name, kind (width | moment | echo), limit in s, settings of the chip (hex), three values for the partner:
BRR OVER8 ONEBIT for the microcontroller, the baud rate and two times "-" for the converter. The last line begins with # and gives the time.
"rounds" is how often the whole list is run (5). "short": one round of a few fast rows, to see that everything works. "dry": still fewer pulses and two
rows of its own (w303, ctl_dry), for the dry run in simulation."""
import hashlib
import os
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from um_set import SPACE, settings  # noqa: E402

COUNTS = Fraction(144, 50)          # periods of the microcontroller's clock (144 MHz) in one clock of the chip (50 MHz)
ROUNDS = 5
BURST, BMAX, KEEP = 100, 6, 3       # 600 pulses for a length whose answers are all alike: at least five times the width of a zone in clocks

# name: periods of 144 MHz in a bit (what the receiver really has), OVER8, ONEBIT, periods in a bit that the chip is told
G474 = {
    "57600_x16": (2500, 0, 0, 2500),
    "115200_x16": (1250, 0, 0, 1250),
    "115200_x16_one": (1250, 0, 1, 1250),
    "115200_x8": (1250, 1, 0, 1250),
    "230400_x16": (625, 0, 0, 625),
    "460800_x16": (312, 0, 0, 312),
    "921600_x16": (156, 0, 0, 156),
    "921600_x8": (156, 1, 0, 156),
    "ctl_slow_2pct": (1275, 0, 0, 1250),
    "ctl_dry": (637, 0, 0, 625),
}
# pulses of one length for the timer of the microcontroller: the bit time that the chip is told. The length is 1.5 times this. Nothing answers, so the
# chip sends 16 bursts of its first length and ends with error 2
WIDTH = {"w81": Fraction(54), "w651": Fraction(434), "w7399": Fraction(4933), "w303": Fraction(202)}
# name: baud rate that the PC asks for, baud rate that the chip is told
CONV = {str(b): (b, b) for b in (57600, 115200, 230400, 460800, 921600, 2000000, 3000000)}
CONV["ctl_slow_2pct"] = (112941, 115200)
CONV["ctl_dry"] = (452000, 460800)
WIDTHS = ("w81", "w651", "w7399")                                                            # the rows of a run on the board
MOMENTS = [k for k in G474 if k != "ctl_dry"]
SPEEDS = [k for k in CONV if k != "ctl_dry"]


def brr(periods, over8):
    """The register BRR (RM0440 40.5.8): with OVER8 = 1 it holds twice the bit time, and its lowest four bits are moved right by one."""
    if not over8:
        return periods
    d = 2 * periods
    return d & 0xFFF0 | (d & 15) >> 1


def eighths(baud):
    """The divisor of the converter in eighths of 120 MHz / 10, as the Linux driver ftdi_sio makes it (ftdi_2232h_baud_base_to_divisor)."""
    return (8 * 120000000 + 5 * baud) // (10 * baud)


def conv_bit(baud):
    """The real bit time of the converter in clocks of the chip."""
    return Fraction(eighths(baud) * 50, 96)


def seed(part, name, r):
    """Start of the chip's random numbers: from a hash, so nobody picks it."""
    return int(hashlib.sha256(("uart_moment/%s/%s/%s" % (part, name, r)).encode()).hexdigest()[:4], 16) or 1


def seconds(tb, looks, overhead):
    """About how long a run takes: eight zones of 1/looks bit and the uniform lengths on both sides, one burst after the other."""
    one = BURST * (SPACE * float(tb) + 255) * 20e-9 + 4 * SPACE * float(tb) * 20e-9 + overhead
    return 8 * (float(tb) / looks + 2 * KEEP * BMAX + 10) * one


def rows(part, rounds=ROUNDS, short=False, dry=False):
    out = []
    burst, bmax, keep = (50, 3, 2) if dry else (BURST, BMAX, KEEP)

    def add(name, kind, tb, r, looks, partner, overhead, **kw):
        s = settings(tb, burst=burst, bmin=1, bmax=bmax, keep=keep, seed=seed(part, name, r), **dict(kw, tout=1) if dry else kw)
        t = 16 * (burst * (SPACE * float(tb) + 255) * 20e-9 + 0.053) if kind == "width" else seconds(tb, looks, overhead)
        out.append({"name": "%s_r%s" % (name, r), "row": name, "round": r, "kind": kind, "limit": int(2 * t) + 30, "set": s, "partner": partner, "seconds": t})

    if part == "g474":
        take = ("921600_x16", "921600_x8", "ctl_dry") if dry else ("115200_x16", "921600_x16", "921600_x8", "ctl_slow_2pct") if short else MOMENTS
        widths = [(k, WIDTH[k]) for k in (("w81", "w303", "w651") if dry else WIDTHS)]
        for name, tb in widths:
            add(name, "width", tb, "a", 0, ("-", "-", "-"), 0, tout=2)
        for r in range(1, rounds + 1):
            for name in take:
                periods, over8, onebit, told = G474[name]
                add(name, "moment", told / COUNTS, r, 8 if over8 else 16, (brr(periods, over8), over8, onebit), 0.0003, tout=2)
        for name, tb in widths if not dry else ():
            add(name, "width", tb, "b", 0, ("-", "-", "-"), 0, tout=2)
    elif part == "conv":
        take = ("921600", "3000000", "ctl_dry") if dry else ("115200", "921600", "3000000") if short else SPEEDS
        for r in range(1, rounds + 1):
            for name in take:
                baud, told = CONV[name]
                add(name, "echo", conv_bit(told), r, 10, (baud, "-", "-"), 0.004, tout=8)
    else:
        raise SystemExit("part is g474 or conv")
    return out


def main(argv):
    short, dry = "short" in argv, "dry" in argv
    n = [int(a) for a in argv[2:] if a.isdigit()]
    rs = rows(argv[1], n[0] if n else 1 if short or dry else ROUNDS, short, dry)
    for r in rs:
        print("\t".join(str(x) for x in (r["name"], r["kind"], r["limit"], "".join("%02x" % b for b in r["set"])) + tuple(r["partner"])))
    print("# %d rows, about %.0f s of measuring" % (len(rs), sum(r["seconds"] for r in rs)))


if __name__ == "__main__":
    main(sys.argv)
