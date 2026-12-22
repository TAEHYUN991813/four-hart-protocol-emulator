#!/usr/bin/env python3
# 프로토콜 문서마다 펌웨어, 시험 모듈과 시험 수, 보드 실행, 한계 절을 모아 docs/protocols.md 표를 만드는 생성기
"""Write docs/protocols.md: one row per protocol page of docs/.

usage: protocol_table.py write | check

A protocol page is a docs/*.md that the ledger entry docs_protocol_pages does not exclude.
Per page: its title (first '# ' line), the firmware files it names that exist
(firmware/...pe), the test modules it names that exist (test/test_*.py) with their test
count in the full regression named by SUMMARY, the board evidence of BOARD (by hand: the
pages whose protocol ran on an FPGA board against something else than the chip), and a
link to its first heading that contains "Limit". check: exit 1 if docs/protocols.md is not
what write would give.
"""
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUMMARY = "evidence/regression_src_a5e5cff8/summary.tsv"
OUT = "docs/protocols.md"
BOARD = {
    "inject.md": [("inject_spi against an STM32G474 SPI1 slave counting edges and checking the CRC in hardware", "evidence/board_inject_g474_0eeefc8d_20261123")],
    "eeprom93.md": [("emulated against an STM32G474 SPI1 master driven as a Microwire master", "evidence/board_mw_g474_0eeefc8d_20261123")],
    "abz.md": [("A, B and Z counted by the TIM3 encoder interface and TIM2 of an STM32G474", "evidence/board_abz_g474_0eeefc8d_20261123")],
    "eeprom256_fram.md": [("the FRAM emulated against an STM32G474 SPI master (second run; the first differed, the G474 firmware's CS inverted)", "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "sdspi.md": [("emulated against an STM32G474 SPI master (second run; the first differed, the G474 firmware's CS inverted)", "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "w25q.md": [("emulated against an STM32G474 SPI master (second run; the first differed, the G474 firmware's CS inverted)", "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "uart.md": [("FPGA self test of the 512-word RTL", "evidence/board_1110e_selftest")],
    "spi.md": [("FPGA self test of the 512-word RTL; the device against Xilinx AXI Quad SPI under Linux (older RTL)", "evidence/board_1110e_selftest"),
               ("the shift unit as master at 12.5 MHz against an STM32G474", "evidence/board_su_spi_f6e7c3de_20261120"),
               ("spi_master_gen in modes 0 to 3 and LSB first against an STM32G474 slave with hardware NSS", "evidence/board_smg_g474_0eeefc8d_20261123")],
    "i2c.md": [("FPGA self test of the 512-word RTL; the target against Xilinx AXI IIC under Linux (older RTL)", "evidence/board_1110e_selftest")],
    "can.md": [("a KD240's CAN controller through a transceiver", "evidence/board_area_cc9fbbae_20261118"),
               ("500 kbit/s with ILA", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "usb_ls.md": [("a PC's USB host", "evidence/board_usb_replug_20261119"),
                  ("with ILA and Wireshark", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "net.md": [("10BASE-T to a PC network card", "evidence/board_area_cc9fbbae_20261118"),
               ("with ILA and Wireshark", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "swd.md": [("ST-Link V2-1 probe against the chip's target", "evidence/board_swd_stlink_20261119"),
               ("the chip reads an STM32G474", "evidence/board_swd_host_g474_20261119"),
               ("memory read through the MEM-AP", "evidence/board_swd_mem_g474_cc9fbbae_20261119")],
}


def slug(heading):
    s = heading.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


def pages():
    led = open(os.path.join(ROOT, "docs/ledger.yaml"), encoding="utf8").read()
    ex = re.search(r"id: 'docs_protocol_pages'.*?exclude: \[(.*?)\]", led, re.S).group(1)
    excl = {x.strip(" '") for x in ex.split(",")}
    out = []
    for f in sorted(os.listdir(os.path.join(ROOT, "docs"))):
        p = "docs/" + f
        if f.endswith(".md") and p not in excl and not f.startswith("ledger"):
            out.append(f)
    return out


def tests():
    n = {}
    with open(os.path.join(ROOT, SUMMARY), encoding="utf8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            m = r["module"].split(".")[0]
            n[m] = n.get(m, 0) + int(r["tests"])
    return n


def table():
    tcount = tests()
    rows = []
    for f in pages():
        text = open(os.path.join(ROOT, "docs", f), encoding="utf8").read()
        m = re.search(r"^# (.+)$", text, re.M)
        title = m.group(1).strip() if m else f
        fw = sorted({x for x in re.findall(r"firmware/[\w/]+\.pe", text) if os.path.exists(os.path.join(ROOT, x))})
        mods = sorted({x for x in re.findall(r"\btest_\w+", text) if os.path.exists(os.path.join(ROOT, "test", x + ".py"))})
        lim = next((h for h in re.findall(r"^#+ (.+)$", text, re.M) if "limit" in h.lower()), None)
        fw_s = "<br>".join("[`%s`](../%s)" % (x[len("firmware/"):], x) for x in fw[:6]) + ("<br>and %d more" % (len(fw) - 6) if len(fw) > 6 else "")
        t_s = "<br>".join("`%s` %s" % (x, tcount[x]) if x in tcount else "`%s`" % x for x in mods[:6]) + ("<br>and %d more" % (len(mods) - 6) if len(mods) > 6 else "")
        b_s = "<br>".join("[%s](../%s)" % (t, p) for t, p in BOARD.get(f, [])) or "not run"
        l_s = "[%s](%s#%s)" % (lim.strip("` "), f, slug(lim)) if lim else ""
        rows.append("| [%s](%s) | %s | %s | %s | %s |" % (title.replace("|", "/"), f, fw_s, t_s, b_s, l_s))
    head = ("# Protocols, one row each\n\n"
            "Every protocol page of `docs/` with the firmware files it names, the test modules it names and their tests in the full regression of the submitted design, the RTL in `src/` ([evidence](../%s)), the board runs against another device, and its section on limits. \\\n"
            "Written by `python3 tools/protocol_table.py write`; `check` compares this page with what it would write. \\\n"
            "A page counts as a protocol page when the ledger entry `docs_protocol_pages` does not exclude it (%d pages); the other pages are listed in [README.md](README.md).\n\n"
            "| Page | Firmware | Tests (tests in the regression) | Board | Limits |\n|---|---|---|---|---|\n") % (SUMMARY, len(rows))
    return head + "\n".join(rows) + "\n"


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    text = table()
    path = os.path.join(ROOT, OUT)
    if cmd == "write":
        open(path, "w", encoding="utf8").write(text)
        print("wrote", OUT)
    elif cmd == "check":
        ok = os.path.exists(path) and open(path, encoding="utf8").read() == text
        print("PROTOCOL_TABLE", "PASS" if ok else "FAIL (run: python3 tools/protocol_table.py write)")
        sys.exit(0 if ok else 1)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
