#!/usr/bin/env python3
# 보드 스크립트(uart2_board.py)와 PC 스크립트(uart2_pc.py)를 FT4232H 모형이 있는 시뮬레이션에서 함께 돌려, 속도와 형식마다 되돌아온 글자와 오류 수, 대조군을 보는 시험
"""usage: sim_uart.py <Vtb_uart> <work folder> [case ...]      one line per case, then SIM_UART PASS|FAIL
The PC's real baud rate is what ftdi_sio makes of the wanted one: 96 MHz / 8 / (divisor in eighths), see ftdi_rate()."""
import contextlib, io, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "pc")); sys.path.insert(0, os.path.join(HERE, ".."))
import simboard, judge_parts
import uart2_board, uart2_pc
import pe_demo
from uart2_rows import ROWS, setting, ftdi_rate


class SimPort:
    """uart2_pc.Port on the model of the converter."""
    def __init__(self, sim, baud, fmt):
        self.sim, self.rx, self.last = sim, 0, (0, 0, 0)
        sim.cmd("P %.3f %d %d %d" % (ftdi_rate(baud), int(fmt[0]), "NOE".index(fmt[1]), int(fmt[2])))

    def write(self, b):
        if not b: return 0
        self.sim.cmd("S " + bytes(b).hex()); return len(b)

    def read(self):
        self.sim.cmd("T 25000")                       # 0.5 ms
        h, pe, fe, brk, left = self.sim.cmd("G").split()
        self.last = (int(pe), int(fe), int(brk))
        b = bytes.fromhex(h) if h != "-" else b""
        self.rx += len(b)
        return b

    def counts(self): return (self.rx, 0, self.last[1], 0, self.last[0], self.last[2], 0)


def one(exe, work, row, n, plus=()):
    img = json.load(open(os.path.join(HERE, "..", "images_parts.json")))[row["key"]]
    log = os.path.join(work, row["name"] + ".log")
    sim = simboard.Sim(exe, "+log=" + log, *plus)
    simboard.attach(sim)
    uart2_pc.QUIET = 0.004
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        chip = pe_demo.open_chip()
        uart2_board.up(chip, img, setting(row))
        sim.cmd("T 5000")
        line = uart2_pc.measure(SimPort(sim, row["baud"], row["fmt"]), row["baud"], row["fmt"], n, row["name"], 512)
        uart2_board.down(chip)
        uart2_board.off(chip)
    sim.close()
    q = open(log).read().split("queue_max ")[1].strip()
    late = [x for x in out.getvalue().splitlines() if " LATE " in x][0].split("LATE ")[1]
    ok, txt = judge_parts.uart_row(dict(row, n=n), line, out.getvalue())
    return ok, txt, late, q


def main():
    exe, work = sys.argv[1], sys.argv[2]
    os.makedirs(work, exist_ok=True)
    ok_all = True
    for row in ROWS:
        if sys.argv[3:] and row["name"] not in sys.argv[3:]: continue
        n = 1024 if row["baud"] > 200000 else 512
        ok, txt, late, q = one(exe, work, row, n)
        ok_all &= ok
        print("SIM_UART %-15s %s PC %d baud %s (real %.0f), chip %d ticks: %s; late %s; queue at most %s" % (
            row["name"], "PASS" if ok else "FAIL", row["baud"], row["fmt"], ftdi_rate(row["baud"]), row["ticks"], txt, late, q), flush=True)
    print("SIM_UART %s" % ("PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
