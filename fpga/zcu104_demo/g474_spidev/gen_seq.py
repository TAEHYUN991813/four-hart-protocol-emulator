#!/usr/bin/env python3
# W25Q, FRAM, SD-SPI 장치 흉내 시험의 G474 master 명령 순서를 데이터시트대로 만들어 spidev_seq.json 과 G474 펌웨어용 seq.h 로 쓰는 생성기
"""Write the command sequences of the SPI device bundle once, for both sides:

  spidev_seq.json  read by the simulation (test_spidev_board.py) and the judge
  seq.h            the same steps as C tables for the G474 firmware (main_spidev.c)

Per device: the firmware with its pin defines (PADS bit 18: P0 MOSI in, P1 MISO out, P2 SCK
in, P3 CS in), the G474 SPI1 prescaler BR and APB2 divider, the frame buffer preset and the
data memory settings the host writes before the run (W25Q busy times: tPP 0.2 ms, tSE 0.5 ms,
tCE 1 ms; SD: INIT 2, BT 25 = 1 ms). A step is T (one transaction: CS low, the bytes, CS high unless `hold`), or P (poll: the
same transaction again, up to `max` times, until byte `at` of the reply AND `mask` equals
`val`). A step with `lead` keeps CS high (the clocks before CMD0); a step with `hold` leaves
CS low for the next step. Every transaction is full duplex; all reply bytes are kept. The
SD card firmware is told INIT = 2 (two busy ACMD41s, its default), so the third ACMD41 is
the first ready one. Sources:
- W25Q128JV datasheet Rev F (2018): 9Fh JEDEC ID, 05h status 1, 06h WREN, 04h WRDI,
  20h sector erase, 02h page program, 03h read (sections 8.2.x).
- Fujitsu MB85RS64V DS501-00015-4v0-E: RDID 9Fh, RDSR 05h, WREN 06h, WRDI 04h, WRSR 01h,
  READ 03h, WRITE 02h, 13-bit address in two bytes, roll-over 1FFFh -> 0000h, BP bits.
- SD Physical Layer Simplified Specification 9.10, chapter 7: 74 or more clocks with CS high,
  CMD0 (CRC 95h), CMD8 (1AAh, CRC 87h), CMD58, CMD55 + ACMD41 (HCS) until R1 = 00h,
  CMD17 read block (R1, start token FEh, 512 bytes, CRC16), CMD24 write block (FEh, 512
  bytes, CRC16, data response xxx0010 1b, busy 00h), CRC7 on every command.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PAT1 = [(i * 7 + 3) & 0xFF for i in range(64)]     # preset window (frame buffer) of W25Q and SD
PAT2 = [(0xA5 ^ (i * 13)) & 0xFF for i in range(64)]
FRAM_DATA = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88]


def crc7(bs):
    c = 0
    for b in bs:
        for i in range(8):
            bit = ((b >> (7 - i)) & 1) ^ ((c >> 6) & 1)
            c = ((c << 1) & 0x7F) ^ (0x09 if bit else 0)
    return (c << 1) | 1


def crc16(bs):
    c = 0
    for b in bs:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


def T(tx, name, hold=False, lead=0):
    return {"t": "T", "name": name, "tx": tx, "hold": hold, "lead": lead}


def P(tx, name, at, mask, val, mx, hold=False):
    return {"t": "P", "name": name, "tx": tx, "at": at, "mask": mask, "val": val, "max": mx, "hold": hold}


def sdcmd(idx, arg, extra):
    c = [0x40 | idx, (arg >> 24) & 0xFF, (arg >> 16) & 0xFF, (arg >> 8) & 0xFF, arg & 0xFF]
    return c + [crc7(c)] + [0xFF] * extra


def build():
    w25q = [
        T([0x9F, 0, 0, 0], "jedec_id"),
        T([0x05, 0], "status"),
        T([0x06], "wren"),
        T([0x05, 0], "status_wel"),
        T([0x20, 0, 0, 0], "sector_erase_0"),
        P([0x05, 0], "busy_erase", 1, 0x01, 0x00, 2000),
        T([0x03, 0, 0, 0] + [0] * 8, "read_erased"),
        T([0x06], "wren2"),
        T([0x02, 0, 0, 0x10] + PAT2[:8], "page_program"),
        P([0x05, 0], "busy_program", 1, 0x01, 0x00, 2000),
        T([0x03, 0, 0, 0x10] + [0] * 8, "read_programmed"),
        T([0x03, 0, 0, 0x30] + [0] * 8, "read_preset"),
        T([0x04], "wrdi"),
        T([0x05, 0], "status_end"),
    ]
    fram = [
        T([0x9F, 0, 0, 0, 0], "rdid"),
        T([0x05, 0], "rdsr"),
        T([0x06], "wren"),
        T([0x05, 0], "rdsr_wel"),
        T([0x02, 0x00, 0x10] + FRAM_DATA, "write_0010"),
        T([0x05, 0], "rdsr_after_write"),
        T([0x03, 0x00, 0x10] + [0] * 8, "read_0010"),
        T([0x06], "wren2"),
        T([0x02, 0x1F, 0xFC] + FRAM_DATA, "write_rollover_1ffc"),
        T([0x03, 0x1F, 0xFC] + [0] * 8, "read_rollover_1ffc"),
        T([0x03, 0x00, 0x00] + [0] * 4, "read_0000"),
        T([0x06], "wren3"),
        T([0x01, 0x0C], "wrsr_bp11"),
        T([0x05, 0], "rdsr_bp"),
        T([0x06], "wren4"),
        T([0x02, 0x00, 0x10] + [0xEE] * 8, "write_protected"),
        T([0x03, 0x00, 0x10] + [0] * 8, "read_after_protected"),
        T([0x06], "wren5"),
        T([0x01, 0x00], "wrsr_clear"),
        T([0x05, 0], "rdsr_end"),
    ]
    blk1 = PAT1 + [0] * (512 - 64)
    blk2 = PAT2 + [0] * (512 - 64)
    c2 = crc16(blk2)
    sd = [
        T([0xFF] * 10, "clocks_cs_high", lead=1),
        T(sdcmd(0, 0, 3), "cmd0"),
        T(sdcmd(8, 0x1AA, 7), "cmd8"),
        T(sdcmd(58, 0, 7), "cmd58_idle"),
        T(sdcmd(55, 0, 3), "cmd55_1"),
        T(sdcmd(41, 0x40000000, 3), "acmd41_1"),
        T(sdcmd(55, 0, 3), "cmd55_2"),
        T(sdcmd(41, 0x40000000, 3), "acmd41_2"),
        T(sdcmd(55, 0, 3), "cmd55_3"),
        T(sdcmd(41, 0x40000000, 3), "acmd41_3"),
        T(sdcmd(58, 0, 7), "cmd58_ready"),
        T(sdcmd(17, 0, 4 + 512 + 2), "cmd17_block0"),
        T(sdcmd(24, 0, 2) + [0xFF, 0xFE] + blk2 + [c2 >> 8, c2 & 0xFF, 0xFF], "cmd24_block0", hold=True),
        P([0xFF], "busy_write", 0, 0xFF, 0xFF, 5000),
        T(sdcmd(17, 0, 4 + 512 + 2), "cmd17_block0_after_write"),
        T(sdcmd(13, 0, 3), "cmd13"),
    ]
    return {
        "devices": {
            "w25q": {"fw": "w25q.pe", "defines": {"CLK": 2, "DI": 0, "DO": 1, "CS": 3}, "br": 6, "apb2div": 1,
                     "frame": PAT1, "data": {"00": [0, 0], "a0": [0, 250, 0, 20], "a4": [0, 250, 0, 50], "a8": [0, 250, 0, 100]},
                     "steps": w25q},
            "fram": {"fw": "fram.pe", "defines": {"SCK": 2, "SI": 0, "SO": 1, "CS": 3}, "br": 7, "apb2div": 1,
                     "data": {}, "steps": fram},
            "sd": {"fw": "sdspi.pe", "defines": {"SCK": 2, "DI": 0, "DO": 1, "CS": 3}, "br": 7, "apb2div": 2,
                   "frame": PAT1, "data": {"04": [2], "08": [25]}, "steps": sd},
        },
        "blocks": {"pat1": PAT1, "pat2": PAT2, "crc16_blk2": c2, "crc16_blk1": crc16(blk1)},
    }


def c_tables(seq):
    out = ["// generated by gen_seq.py from the steps of spidev_seq.json; do not edit", "#include <stdint.h>",
           "struct step { char t; uint8_t hold, lead, at, mask, val; uint16_t max, n; const uint8_t *tx; const char *name; };"]
    for dev, d in seq["devices"].items():
        for i, s in enumerate(d["steps"]):
            out.append("static const uint8_t %s_%d[%d] = {%s};" % (dev, i, len(s["tx"]), ",".join(str(b) for b in s["tx"])))
        out.append("static const struct step %s_steps[] = {" % dev)
        for i, s in enumerate(d["steps"]):
            out.append('    {\'%s\', %d, %d, %d, %d, %d, %d, %d, %s_%d, "%s"},' % (
                s["t"], int(s["hold"]), s.get("lead", 0), s.get("at", 0), s.get("mask", 0), s.get("val", 0),
                s.get("max", 1), len(s["tx"]), dev, i, s["name"]))
        out.append("};")
        out.append("#define %s_N %d" % (dev.upper(), len(d["steps"])))
        out.append("#define %s_BR %d" % (dev.upper(), d["br"]))
        out.append("#define %s_APB2DIV %d" % (dev.upper(), d["apb2div"]))
    return "\n".join(out) + "\n"


def main():
    seq = build()
    with open(os.path.join(HERE, "spidev_seq.json"), "w") as f:
        json.dump(seq, f, indent=1)
        f.write("\n")
    with open(os.path.join(HERE, "seq.h"), "w") as f:
        f.write(c_tables(seq))
    print({k: len(v["steps"]) for k, v in seq["devices"].items()}, "crc16 blk2 %04x" % seq["blocks"]["crc16_blk2"])


if __name__ == "__main__":
    main()
