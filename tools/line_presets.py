# Protocol Block line mode 의 host 프리셋 표(LINE_W 설정과 LINE_CFG(4e: UNIT_CFG)): 시험과 보드 스크립트가 같은 표를 쓰게 하는 도구
"""Host-side presets of the Protocol Block's line mode (PE_SU_ABSORB_PLAN 31.2: the presets
live in the host tools, not in the RTL). A preset is what the host writes before a firmware
runs: LINE_CFG, and the line settings through LINE_W (0x47: a setting address, then bytes with
auto increment; docs/pblock.md, Line mode in the chip). The unit's own registers (pins, timing, line
code, EDGE, frame rules) are written by the owner hart and are listed here only as documentation
(`hart`), each with the test that measured it.

    python3 tools/line_presets.py show usb_fs      the commands, one per line
"""
import sys

LINE_W = 0x47
LINE_CFG = 0x42          # 4e name: UNIT_CFG

# line settings (src/pe_pblock.v cfg_sel): 0 LCFG {fb_tx, fb_rx, crc_tx, crc_rx, crc_i1, crc_xo,
# pre_on, len0_off}, 1 CRC width - 1, 2..5 generator, 6..9 residue, 10 TXBASE {fast (bit 7,
# 4b R-A), rx_lock (bit 6, 4c), buffer word (bits 5..0)}, 11 {pre_n, crc_skip}, 12 pre_b,
# 13 pre_last, 14 TAIL {on, raw entry bits 6..0}. A tree without R-A or 4c reads only bits 5..0
# of TXBASE (src/pe_pblock.v txbase[5:0]), so the same preset runs there.
PRESETS = {
    "usb_fs": {
        "eth_cfg": 0x00,                 # no line unit
        "line": [0xFF,                   # fb_tx fb_rx crc_tx crc_rx crc_i1 crc_xo pre_on len0_off
                                         # (len0_off: txframe 0 sends nothing, the DATA path's PEND 0)
                 15,                     # CRC-16
                 0x01, 0xA0, 0x00, 0x00,  # generator 0xA001 (reflected, USB 2.0 8.3.5.2)
                 0x01, 0xB0, 0x00, 0x00,  # residue 0xB001 (USB 2.0 8.3.5.2)
                 0x90,                   # TXBASE: fast 1 (R-A), rx_lock 0 (USB stores to the
                                         # buffer while armed), word 16 = frame byte 32
                                         # (usb_fs_pb.pe layout)
                 0x01,                   # pre_n 0, crc_skip 1: the PID is not in the CRC
                 0x00, 0x80,             # prefix: no repeated byte, then 0x80 (SYNC)
                 0x84],                  # tail: a raw entry of two units at lanes 00 (SE0, EOP)
        "hart": {
            "PINS": "0x88 txp 0, rxp 0 (D+), released between frames, enabled 1 clock early (test_su_usb_ref)",
            "CLKC": "0x13 idle level, half-clock units, fine taps; sel 30 FSEL 0x30: P0 and P1 take them",
            "DIVI/DIVK/DIVM, finit": "8/1/3, 2 (test_su_usb_ref)",
            "W00..W11, LVL": "1, 0, 1, 0; 0xFE: NRZI in table mode (test_su_usb_ref)",
            "STUF, SMP": "0xD6 tx and rx, a 0 after six 1s; 0x80 receive NRZI (test_su_usb_rx)",
            "EDGE": "0xD0 emode 3, bit 4 eend (4b A1, test_usb_pb_done_eend; 719bb94a crc_ok)",
            "ECNT": "3: three alternating bits end the hunt as the old unit's ZMIN 3; ECNT 5 lost "
                    "late arming (test_usb_pb_rx_late_arm, 2026-11-30: ECNT 3 takes 0 to 4 SYNC "
                    "states lost, as the old unit; ECNT 5 0 to 2)",
            "ENDGAP": "100 half clocks (test_su_usb_rx)",
            "LPAT, LRUN": "0x63 report + rearm on both lanes low, 2 (4b A1)",
            "frame rules": "none: SOF packets reach the firmware, which clears PEND (4b row 19)",
            "TAIL2": "0x81 page 2 sel 28: J (lanes 01) for 1 unit after the SE0 tail, the EOP's J "
                     "(4b R-C, test_su_linemode_tail2); ignored by a tree without R-C",
            "SPVH": "0x50 bit 6 se_on, bit 5 se_val 0: the sync ends on a repeated K (4b feature 3, "
                    "test_su_sync_end); bit 4 sbad: a stuffing error makes the line-mode ok 0 "
                    "(4b row 16, test_usb_pb_rx_stuff_value_line_sbad)",
            "SPMH, QIET": "0xC0 bit 6 qevt, 129: 2.6 us of SE0 is a receive event (4b B, "
                          "test_usb_pb_reset_qevt); bit 7 rbw: every received byte written in its "
                          "clock (4b R-B, test_usb_pb_rx_flush)",
            "ITAB1..3": "0xD2 ACK, 0x5A NAK, 0x1E STALL (txframe 0x81, 0x82, 0x83)",
            "CTRL": "0xAC on, table mode, differential, LSB first",
        },
    },
}


def commands(name):
    """Host commands of a preset, in order: LINE_CFG, then one LINE_W of every setting."""
    p = PRESETS[name]
    return [[LINE_CFG, p["eth_cfg"]], [LINE_W, 0] + list(p["line"])]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "show":
        for c in commands(sys.argv[2]):
            print(" ".join(f"{x:#04x}" for x in c))
        for k, v in PRESETS[sys.argv[2]]["hart"].items():
            print(f"hart {k}: {v}")
    else:
        print(__doc__)
