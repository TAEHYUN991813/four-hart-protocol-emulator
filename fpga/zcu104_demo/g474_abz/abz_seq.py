# 칩 abz.pe 를 적재하고 정해진 이동을 하나씩 보내며 칩 계수기 값을 읽는 host 순서(보드 abz_board.py 와 시뮬 test_abz_board.py 가 같이 씀, Python 3.6)
"""The host side of the ABZ board run, shared by the board (abz_board.py, pe_demo's DemoChip)
and the simulation (test_abz_board.py, pehost.Chip on host_cocotb).

firmware/abz.pe as it is (A = P0, B = P1, Z = P2, the defaults), both harts: hart 0 the
generator, hart 1 the chip's own 4x counter on the same pins. CPR4 (states per revolution)
in data memory 0..1. A move is 5 FIFO bytes: direction (1 = reverse), state period in ticks
(2 bytes), number of states (2 bytes); GDONE (data memory 3) counts finished moves and is 1
after the start.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MOVES = json.load(open(os.path.join(HERE, "abz_moves.json")))
GDONE, CNTH = 3, 4


def start(chip, words, hart1):
    """Load abz.pe with hart 1 at its `hart1:` label and run both harts."""
    cpr = MOVES["cpr4"]
    chip.load(words, hart1, {0: [cpr >> 8, cpr & 0xFF]}, harts=1 | 2)


def move(chip, k, mv, wait):
    """Send move k (0-based), wait(clocks) for it to finish; returns the chip counter fields."""
    d, per, n = mv["reverse"], mv["period_ticks"], mv["states"]
    chip.fifo_write([d, per >> 8, per & 0xFF, n >> 8, n & 0xFF])
    # no host read while the move runs (a DATA_R could take a cycle from the counter hart)
    wait(per * n * 2 + 4000)
    for _ in range(1000):
        if chip.data_read(GDONE, 1)[0] == (k + 2) & 0xFF:
            break
        wait(4000)
    else:
        raise RuntimeError("move %d did not finish" % k)
    m = chip.data_read(CNTH, 6)
    cnt = (m[0] << 8) | m[1]
    return {"cnt": cnt - 0x10000 if cnt & 0x8000 else cnt, "cerr": m[2], "cidx": m[3],
            "clast": ((m[4] << 8) | m[5]) - (0x10000 if m[4] & 0x80 else 0)}
