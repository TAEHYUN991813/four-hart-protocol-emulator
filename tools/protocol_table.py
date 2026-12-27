#!/usr/bin/env python3
# 프로토콜 문서마다 펌웨어, 시험 모듈과 시험 수, 보드 실행, 한계 절을 모아 docs/protocols.md 표를 만드는 생성기
"""Write docs/protocols.md: one row per protocol page of docs/.

usage: protocol_table.py write | check

A protocol page is a docs/*.md that the ledger entry docs_protocol_pages does not exclude.
Per page: its title (first '# ' line), the firmware files it names that exist
(firmware/...pe), the test modules it names that exist (test/test_*.py) with their test
count in the full regression named by SUMMARY, the board evidence of BOARD (by hand: the
pages whose protocol ran on an FPGA board, each with the RTL it ran on and the other side), the verdicts of REPLAY for its firmware files (recorded simulation
inputs played into the submitted RTL in the FPGA, no other device), and a link to its first heading that
contains "Limit". check: exit 1 if docs/protocols.md is not what write would give.
"""
import csv
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUMMARY = "evidence/regression_r6_8c316b21_20261225/summary.tsv"
REPLAY = ("evidence/board_v4_8ead8296_20261223/runs/*/*", "evidence/board_newfw_8ead8296_20261224/attempt2_0129/run*",
          "evidence/board_rest1_8ead8296_20261225/run1", "evidence/board_rest2_8ead8296_20261225/runs/run[12]",
          "evidence/board_rest3_8ead8296_20261226/runs/run[12]")   # rest: the first set (run 1), the second and the third set (two runs each); not the diagnostic steps
OUT = "docs/protocols.md"
V1 = "evidence/board_submitted_45bdd3f5_20261208"
RETEST = "evidence/board_retest_submitted_0eeefc8d_20261123"
FOUR = "evidence/board_k2v2_four_harts_0eeefc8d_20261123"
SPIDEV = "`333edc3a`: emulated against an STM32G474 SPI master (second run; the first differed, the G474 firmware's CS inverted)"
BOARD = {
    "abz.md": [("v4: judged by the encoder counter of an STM32G474, 26,241 edges", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
               ("`333edc3a`: A, B and Z counted by the TIM3 encoder interface and TIM2 of an STM32G474", "evidence/board_abz_g474_0eeefc8d_20261123")],
    "can.md": [("v4: judged by the CAN controller of an STM32G474, 35,100 frames at 125, 250 and 500 kbit/s, also with a full bus (`can_gen_join.pe`)", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
               ("v4: the search for the moment a controller reads, from the acknowledge bit alone, against the hard CAN controller of the Zynq device around the FPGA, 72 settings", "evidence/board_can_sp_27f8cb46_20261225/summary.md"),
               ("v4: frames with the same controller and the vendor's driver, 40 of 40 each at 125 and 250 kbit/s", "evidence/board_ps_can_v2_27f8cb46_20261225/summary.md"),
               ("v1: a KD240's CAN controller through a transceiver at 500 kbit/s, and with errors put in (`inject_can.pe`)", V1),
               ("`333edc3a`: the same controller, 250 and 500 kbit/s", RETEST),
               ("`1ea8457`: the same, 250 kbit/s", "evidence/board_area_cc9fbbae_20261118"),
               ("`1ea8457`: 500 kbit/s with ILA", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "dshot.md": [("`333edc3a`: a variant of the transmitter in loop mode, no other device, read by the chip's own capture", FOUR)],
    "inject.md": [("`333edc3a`: inject_spi against an STM32G474 SPI1 slave counting edges and checking the CRC in hardware", "evidence/board_inject_g474_0eeefc8d_20261123")],
    "eeprom24.md": [("v4: the hard I2C controller of the same Zynq device with the vendor's driver, all 256 bytes at 100 and at 400 kHz", "evidence/board_ps_i2c_v2_add1_27f8cb46_20261225/summary.md")],
    "eeprom256_fram.md": [(SPIDEV + ", the FRAM only", "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "eeprom93.md": [("`333edc3a`: emulated against an STM32G474 SPI1 master driven as a Microwire master", "evidence/board_mw_g474_0eeefc8d_20261123")],
    "ethernet_pb.md": [("v1: transmit only, ILA at the pads, nothing on the wire", V1)],
    "i2c.md": [("v4: judged by the I2C unit (as target) of an STM32G474, 7,000 messages at 100 and 417 kHz", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
               ("v4: the search for the moment the host reads, against the hard I2C controller of the Zynq device around the FPGA with the vendor's driver, 7,200 searches at 72 SCL rates", "evidence/board_i2c_window_27f8cb46_20261225/summary.md"),
                ("v4: the same search over wires with pull-ups, against the I2C controller of an STM32G474, 2,880 searches at 72 settings", "evidence/board_i2c_g474_c16c4d8b_20261226/summary.md"),
               ("512-word RTL: FPGA self test against a KD240 peer; the target against Xilinx AXI IIC under Linux (256-word RTL)", "evidence/board_1110e_selftest")],
    "jtag.md": [("v1: an STM32F446; the debug TAP's IDCODE right, the judge DIFFERS (the boundary-scan TAP's IDCODE is not the manual's) and JTAG-DP INCOMPLETE", V1)],
    "jtag_tap.md": [("v4: ARM's probe code and OpenOCD, both unchanged, scan the chip: 60,056 scans and 60 connections, none wrong", "evidence/board_dap_c16c4d8b_20261227/README.md")],
    "net.md": [("`333edc3a`: 10BASE-T transmit of frames made by the host to a PC network card, on the line unit removed since; `net.pe` not run", RETEST),
               ("`1ea8457`: the same", "evidence/board_area_cc9fbbae_20261118"),
               ("`1ea8457`: with ILA and Wireshark", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "pblock.md": [("v4: judged by the SPI unit of an STM32G474, SPI device in modes 0 to 3 at 1.125 and 2.25 MHz, 960 transfers; SPI controller in modes 2 and 3 at 500 kHz and 1 MHz against its serial unit, 8,000 transfers", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
                  ("`333edc3a`: SPI master at 12.5 MHz against an STM32G474", "evidence/board_su_spi_f6e7c3de_20261120"),
                  ("`333edc3a`: SPI device at 9 MHz against an STM32G474, 18 MHz not", "evidence/board_su_spi_device_0eeefc8d_20261122")],
    "sdspi.md": [(SPIDEV, "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "spacewire.md": [("RTL `66bc7ba3`: a loop inside the FPGA with a third-party codec, no separate device; one error case differs from the simulation in LERR", "evidence/board_spwloop_2d74296b_20261128")],
    "spi.md": [("v4: judged by the SPI unit of an STM32G474, `spi_device_mode.pe` in modes 0 to 3 at 1.125 MHz, 40,000 transfers; `spi_master_gen.pe` against its serial unit, modes 0 to 3 at 500 kHz and 1.04 MHz, 16,000 transfers", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
               ("v4: the search for the moment the host reads, against an STM32G474 that hides its timing, 10,000 sealed trials", "evidence/board_known_answer_c16c4d8b_20261225/summary.md"),
               ("v4: the same search compared with the host's own sweep", "evidence/board_k3b_v4_c16c4d8b_20261224"),
               ("v4: the same comparison with the hard SPI controller of the Zynq device around the FPGA", "evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md"),
               ("`333edc3a`: `spi_master_gen.pe` in modes 0 to 3 and LSB first against an STM32G474 slave with hardware NSS", "evidence/board_smg_g474_0eeefc8d_20261123"),
               ("`333edc3a`: `spi_device_pel.pe` against an STM32G474 master (first run differs, second agrees)", "evidence/board_pel_sweep_g474_0eeefc8d_20261123"),
               ("`333edc3a`: the shift unit as master at 12.5 MHz against an STM32G474", "evidence/board_su_spi_f6e7c3de_20261120"),
               ("512-word RTL: FPGA self test against a KD240 peer; the device against Xilinx AXI Quad SPI under Linux (256-word RTL)", "evidence/board_1110e_selftest")],
    "swd.md": [("v4: ARM's probe code and OpenOCD, both unchanged, read and write the chip: 100,005 transfers and 100 connections, none wrong", "evidence/board_dap_c16c4d8b_20261227/README.md"),
               ("v1: the chip reads an STM32F446, DPIDR right", V1),
               ("v1: the registered soak of those reads failed after 31 minutes", "evidence/board_soak_45bdd3f5_20261208"),
               ("`333edc3a`: the chip reads an STM32G474", RETEST),
               ("`1ea8457`: the same, memory through the MEM-AP", "evidence/board_swd_mem_g474_cc9fbbae_20261119"),
               ("F5t-d66: the same, DPIDR", "evidence/board_swd_host_g474_20261119"),
               ("F5t-d66: an ST-Link V2-1 probe reads the chip's target", "evidence/board_swd_stlink_20261119")],
    "uart.md": [("v4: judged by the USART of an STM32G474, 18,400,000 characters at three speeds and three formats", "evidence/board_g474_units_c16c4d8b_20261226/summary.md"),
                ("RTL `45aba6af`: a KD240's UART both ways at three rates; at the fastest, 304 kbaud, the chip got 4 of its 6 bytes", "evidence/board_int9_rxn_173b7c38_20261127"),
                ("512-word RTL: FPGA self test against a KD240 peer", "evidence/board_1110e_selftest")],
    "usb_fs.md": [("v1: a PC's USB host, configured in 3 of 3 runs", V1),
                  ("v4: not passed in two runs: a PC found the device and could not read it; one USB pin of our FPGA board, in its damaged part, rises late", "evidence/board_usb_reenum2_29a6e79a_20261225/summary.md")],
    "usb_ls.md": [("`333edc3a`: a PC's USB host, 10 of 10 (9 of 10 in the first batch)", RETEST),
                  ("`1ea8457` and F5t-d66: the same, 3 of 3 each", "evidence/board_usb_replug_20261119"),
                  ("`1ea8457`: with ILA and Wireshark", "evidence/board_ila_gui_cc9fbbae_20261119")],
    "w25q.md": [(SPIDEV, "evidence/board_spidev_g474_0eeefc8d_20261123")],
    "ws2812.md": [("`333edc3a`: a variant in loop mode, no other device, read by the chip's own capture", FOUR)],
    "smbus.md": [("v4: judged by the I2C unit of an STM32G474, host and device, 11,000 messages with packet error code", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "lin.md": [("v4: judged by the USART in LIN mode of an STM32G474, 2,800 frames at 19,200 and 9,600 bit/s", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "iso7816.md": [("v4: judged by the USART in smartcard mode of an STM32G474, 1,602 commands and answers to reset", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "servo.md": [("v4: judged by the timer of an STM32G474, 60,000 pulses", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "dmx512.md": [("v4: judged by the USART of an STM32G474, sender and receiver, 601 packets", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "modbus.md": [("v4: judged by the USART and CRC unit of an STM32G474, 910 requests at 19,200 and 115,200 bit/s", "evidence/board_g474_units_c16c4d8b_20261226/summary.md")],
    "swo.md": [("v4: the receiver took SWO from the trace unit of an STM32G474, NRZ at 125, 250 and 500 kbit/s and Manchester at 125 and 250 kbit/s, 20,000 packets", "evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md")],
    "i2s.md": [("v4: the receiver took I2S from the SAI1 audio unit of an STM32G474 as controller, 694,690 frames checked", "evidence/board_g474_swo_i2s_c16c4d8b_20261226/summary.md")],
    "ps2.md": [("v4: the keyboard `ps2_device.pe` against an STM32G474 (TIM3 and DMA), 6,000 scan codes and 2,000 commands", "evidence/board_g474_lottery_c16c4d8b_20261226/summary.md")],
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


def replays():
    """{firmware file name: verdict} of the replay on the submitted RTL, by the last run of each row"""
    rows = {}
    for f in sorted((f for d in REPLAY for f in glob.glob(os.path.join(ROOT, d, "RESULT_lines.txt"))), key=lambda f: f.split("_2026")[-1]):
        for m in re.finditer(r"^ALLPROTO (\S+) (\S+) run=(\S+)", open(f, encoding="utf8").read(), re.M):
            rows[m[1], m[3]] = m[2]
    out = {}
    for (fw, _), v in rows.items():
        out.setdefault(fw, set()).add(v)
    return {fw: "not passed" if vs - {"PASS", "BOARD_OWN_JUDGE:PASS"} else "PASS" if "PASS" in vs else "PASS (own judge)"
            for fw, vs in out.items()}


def replay_cell(fw, verdict):
    names = [x[len("firmware/"):] for x in fw]
    if not any(n in verdict for n in names):
        return "not run"
    return "<br>".join("%s: %s" % (v, ", ".join("`%s`" % n for n in names if verdict.get(n, "not run") == v))
                       for v in ("PASS", "PASS (own judge)", "not passed", "not run") if any(verdict.get(n, "not run") == v for n in names))


def table():
    tcount = tests()
    verdict = replays()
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
        rows.append("| [%s](%s) | %s | %s | %s | %s | %s |" % (title.replace("|", "/"), f, fw_s, t_s, b_s, replay_cell(fw, verdict), l_s))
    head = ("# Protocols, one row each\n\n"
            "Every protocol page of `docs/` with the firmware files it names, the test modules it names and their tests in the full regression of the submitted design, the RTL in `src/` ([evidence](../%s)), its FPGA board runs, and its section on limits. \\\n"
            "\"Board run\" names the RTL ([revisions.md](revisions.md); v4 is the submitted one) and the other side of each run. \\\n"
            "\"Replay\" is not such a run: a replayer in the same FPGA plays the inputs recorded in the simulation into the submitted RTL (v4, bit `8ead8296`), and the outputs are judged by a sigrok decoder, or only by our own comparison with the simulation (\"own judge\"); no other device takes part ([evidence](../evidence/board_v4_8ead8296_20261223/summary.md), [the functions new in v4](../evidence/board_newfw_8ead8296_20261224/README.md)). \\\n"
            "Four rows, of `psi5.pe`, `rffe.pe` and `sbw.pe`, were left out of these runs: with the v2 RTL their first judgement was SHORT, twice, and a rejudgement of the same capture passes ([evidence](../evidence/board_v2_b9921653_20261222/summary.md)). \\\n"
            "The column also holds the later replays of firmware the first one did not cover, on the same bit ([first set](../evidence/board_rest1_8ead8296_20261225/README.md), NOT_PASS; [second set](../evidence/board_rest2_8ead8296_20261225/README.md), PASS 2 of 2; [third set](../evidence/board_rest3_8ead8296_20261226/README.md), PASS 2 of 2): \"not passed\" there marks rows that failed because the chip and the test side drive one pin at once, which this replayer does not resolve as the simulation does. \\\n"
            "A page that says \"not on a board\" does not count this replay. \\\n"
            "Written by `python3 tools/protocol_table.py write`; `check` compares this page with what it would write. \\\n"
            "A page counts as a protocol page when the ledger entry `docs_protocol_pages` does not exclude it (%d pages); the other pages are listed in [README.md](README.md).\n\n"
            "| Page | Firmware | Tests (tests in the regression) | Board run | Replay, v4 | Limits |\n|---|---|---|---|---|---|\n") % (SUMMARY, len(rows))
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
