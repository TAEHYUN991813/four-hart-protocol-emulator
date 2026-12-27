#!/usr/bin/env python3
# 행 목록(TSV)을 만드는 스크립트: 모사용, 개발용(보드 3~4분), 본 시험용. 시드는 이름의 SHA-256 앞 네 바이트
"""usage: python3 -B make_plans.py        writes plan_sim.tsv, plan_dev.tsv and plan_main.tsv

Columns: plan, name of the row, key in chip/images_web.json, bit rate, setting of the chip for it (BN BK BM B1, hex), flip (one of so many
packets to the chip gets one turned bit), rto (shortest time before Linux sends again; - = as Linux has it), limit in s, seed, kind with its
arguments (pc/client.py), what the row does."""
import hashlib
import os
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
CONTROLS = ["ipsum", "tcpsum", "ack", "char"]


def setting(baud):
    """The FT4232H makes its bit rate from 120 MHz in steps of 1/8, ten clocks a bit; the chip counts 50 MHz clocks: N + K/M a bit."""
    d3 = (8 * 120000000 + 10 * baud // 2) // (10 * baud)
    c = Fraction(50 * d3, 96)
    n = int(c)
    f = c - n
    return "%02x%02x%02x%02x" % (n, f.numerator, f.denominator, int(c * 3 / 2) - 11)


def plan(name, rto, limit, ping, pages, eight, broken, refuse, chrome=(3000000,)):
    k = {921600: "921k", 2000000: "2M", 3000000: "3M"}
    r = [("ping_" + k[b], "web", b, "-", "-", limit, "ping %d %d %d %d" % ping, "pings of many sizes, data drawn by the seed") for b in (921600, 3000000)]
    r += [("pages_" + k[b], "web", b, "-", "-", limit, "pages 1 %d 0" % n, "one client, one page after the other") for b, n in pages]
    r += [("eight_3M", "web", 3000000, "-", rto[0], limit, "pages 8 %d 1" % eight, "eight clients at the same time: the page, the pin to 1 and to 0, a page that is not there"),
          ("broken_3M", "web", 3000000, "%d" % broken[1], rto[1], limit, "pages 4 %d 1" % broken[0], "four clients, some packets to the chip get one turned bit")]
    r += [("chrome_" + k[b], "web", b, "-", "-", limit, "chrome", "Chrome: a window with the page, a click on the link that moves the pin, the text of the page") for b in chrome]
    r += [("ctl_" + c, "bug_" + c, 3000000, "-", "-", limit, "refuse %d" % refuse, "control: a planted mistake in the answers") for c in CONTROLS]
    r += [("ctl_nocheck", "bug_nocheck", 3000000, "%d" % broken[1], rto[1], limit, "pages 4 %d 0" % broken[2], "control: a program that does not test the TCP checksum")]
    with open(os.path.join(HERE, "plan_%s.tsv" % name), "w") as f:
        f.write("plan\tname\tkey\trate\tsetting\tflip\trto\tlimit\tseed\tkind\twhat\n")
        for n, key, baud, flip, rt, lim, kind, what in r:
            seed = hashlib.sha256(("web %s %s" % ("main second" if name == "main" else name, n)).encode()).hexdigest()[:8]
            f.write("\t".join(map(str, (name, n, key, baud, setting(baud), flip, rt, lim, seed, kind, what))) + "\n")
    print("PLAN %s: %d rows" % (name, len(r)))


if __name__ == "__main__":
    plan("sim", ("20s", "2s"), 600, (1, 0, 217, 31), [(921600, 6), (2000000, 6), (3000000, 6)], 3, (6, 8, 6), 2)
    plan("dev", "--", 120, (2, 0, 217, 7), [(921600, 300), (2000000, 300), (3000000, 500)], 40, (60, 16, 30), 2)
    plan("main", "--", 300, (5, 0, 217, 1), [(921600, 6000), (2000000, 12000), (3000000, 15000)], 1500, (600, 16, 60), 3, (921600, 2000000, 3000000))
