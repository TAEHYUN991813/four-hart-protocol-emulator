# PC 쪽: VCP 로 G474 smartcard 단말 프로그램(g474_card_unit)에 활성화·ATR·시드 T=0 명령을 차례로 보내고 답과 기대값을 줄로 적는 스크립트(표 4b)
"""usage: python3 -B card_pc.py <vcp tty> <out file> [seed=<hex>] [rounds=<n>] [rst_us=<us>] [psc=<1..31>] [scarcnt=<0..7>]
Writes one line per step to the out file: 'CMD <command>', 'ANS <answer>', 'WANT <case> ...' (what the card program should
answer, from the same seed as card_board.py: file = first 16 bytes of xorshift32(seed), the cases from the next 32).
A round is a reset and the seven commands; round r takes its cases from seed + r and the file as the round before left it.
The last line is 'DONE card <steps> answers <n> missing <n>'. No verdict. Every read has a time limit."""
import sys
import time

import serial

ATR = [0x3B, 0x95, 0x11, 0x80, 0x01, 0x4A, 0x53, 0x45, 0x30, 0x31]
ATR = ATR + [0]
for _v in ATR[1:-1]:
    ATR[-1] ^= _v


def xs_bytes(s, n):
    """xorshift32 (x ^= x << 13; x ^= x >> 17; x ^= x << 5), the low byte of each new x."""
    x, r = s & 0xFFFFFFFF or 1, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        r.append(x & 0xFF)
    return r


def card_plan(seed, f0=None):
    """The file (f0, or that of the seed) and the T=0 cases of one seed: (name, header, data to the card, wanted sw, procedure bytes, data from the card).
    The same function is in sim/card/test/test_g474_card.py."""
    b = xs_bytes(seed, 48)
    f0, r = f0 or b[:16], b[16:]
    a = r[0] % 12
    n = 1 + r[1] % min(6, 16 - a)
    a2 = 8 + r[2] % 6
    u = r[3] % 10
    m = 2 + r[4] % 5
    new = r[5:5 + m]
    k = 1 + r[11] % 6
    c4 = r[12:12 + k]
    cases = [
        ("case1_ins44", [0x00, 0x44, 0x00, 0x00, 0x00], [], 0x6D00, [0x6D, 0x00], []),
        ("case2_read", [0x00, 0xB0, 0x00, a, n], [], 0x9000, [0xB0, 0x90, 0x00], f0[a:a + n]),
        ("case2_6c", [0x00, 0xB0, 0x00, a2, 16 - a2 + 3], [], 0x9000, [0x6C, 16 - a2, 0xB0, 0x90, 0x00], f0[a2:]),
        ("case3_update", [0x00, 0xD6, 0x00, u, m], new, 0x9000, [0x29, 0xD6, 0x60, 0x90, 0x00], []),
        ("case2_readback", [0x00, 0xB0, 0x00, u, m], [], 0x9000, [0xB0, 0x90, 0x00], new),
        ("case4_61", [0x00, 0x88, 0x00, 0x00, k], c4, 0x9000, [0x88, 0x61, k, 0xC0, 0x90, 0x00], [v ^ 0xFF for v in c4]),
        ("case2_get_none", [0x00, 0xC0, 0x00, 0x00, 0x04], [], 0x6985, [0x69, 0x85], []),
    ]
    return f0, f0[:u] + new + f0[u + m:], cases


def hx(b):
    return "".join("%02x" % v for v in b) or "-"


def main():
    tty, path = sys.argv[1], sys.argv[2]
    opt = dict(a.split("=", 1) for a in sys.argv[3:])
    seed = int(opt.get("seed", "29"), 16)
    rst_us = int(opt.get("rst_us", "500"))
    psc, scarcnt = int(opt.get("psc", "17")), int(opt.get("scarcnt", "2"))
    rounds = int(opt.get("rounds", "1"))
    steps = answers = 0
    with open(path, "a") as out:
        def w(s):
            out.write(s + "\n")
            out.flush()

        why = ""
        try:
            s = serial.Serial(tty, 115200, timeout=0.2)
        except Exception as e:                     # no port: the file still ends with DONE
            w("DONE card steps 0 answers 0 missing 0 error %s" % e)
            return
        time.sleep(0.2)
        s.reset_input_buffer()

        def cmd(c, limit=10.0):
            nonlocal steps, answers
            steps += 1
            w("CMD " + c)
            s.write((c + "\n").encode())
            t = time.time()
            while time.time() - t < limit:
                line = s.readline().decode(errors="replace").strip()
                if line.startswith("K_"):
                    answers += 1
                    w("ANS " + line)
                    return line
            w("ANS NONE after %.1f s" % limit)
            return None

        try:
            w("START card seed=%x rounds=%d rst_us=%d psc=%d scarcnt=%d %s" % (seed, rounds, rst_us, psc, scarcnt, time.strftime("%Y-%m-%d %H:%M:%S")))
            cmd("kstat")
            cmd("kcfg 12856 %d 2 %d" % (psc, scarcnt))
            f1 = None
            for r in range(rounds):
                f0, f1, cases = card_plan(seed + r & 0xFFFFFFFF, f1)
                w("WANT atr atr=%s tck=ok hist=%s file_before=%s file_after=%s" % (hx(ATR), hx(ATR[5:10]), hx(f0), hx(f1)))
                cmd("kreset %d" % rst_us)
                for name, hdr, data, sw, procs, rdata in cases:
                    w("WANT %s sw=%04X procs=%s n=%d data=%s" % (name, sw, hx(procs), len(rdata), hx(rdata)))
                    cmd("kapdu " + hx(hdr + data))
            cmd("kstat")
            cmd("kreset %d" % max(100, rst_us * 3 // 5))
            cmd("kstat")
            cmd("koff")
        except Exception as e:
            why = " error %s" % e
        finally:
            s.close()
            w("DONE card steps %d answers %d missing %d%s" % (steps, answers, steps - answers, why))



if __name__ == "__main__":
    main()
