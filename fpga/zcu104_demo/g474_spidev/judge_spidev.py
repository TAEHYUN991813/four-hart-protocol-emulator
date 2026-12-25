#!/usr/bin/env python3
# SPI 장치 흉내 묶음 보드 기록(spidev.log)을 시뮬 예측과 데이터시트 값에 대조해 장치마다 판정하는 도구
"""usage: python3 judge_spidev.py <spidev.log> [<spidev_prediction_20261123.json>]

For every device in the log:
  (a) each T step's reply bytes equal the prediction (simulation of the same steps);
  (b) each P step finished (done 1) with the predicted last reply (the number of polls is a
      timing and is only printed);
  (c) datasheet values: W25Q JEDEC ID EF 40 18 (W25Q128JV 8.2.27), WEL after 06h, the
      programmed bytes read back; FRAM RDID 04 7F 03 02 (MB85RS64V), the roll-over
      1FFFh -> 0000h, BP = 11 refuses the write; SD R1 01 after CMD0, R7 echo 00 00 01 AA
      after CMD8, R1 00 for the third ACMD41, OCR C0 FF 80 00 when ready;
  (d) SD block reads: the CRC16 of the G474's CRC calculation unit over the 512 data bytes
      equals the two CRC bytes the card sent, and equals the CRC of the expected block.
The first line must carry a drand round. Prints the checks and 'SPIDEV_JUDGE AGREES' or
'SPIDEV_JUDGE DIFFERS'.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r"SPIDEV (\w+) (\d+) (\w+) (T n \d+|P polls (\d+) done ([01])):((?: [0-9a-f]{2})*)$")
CRCL = re.compile(r"SPIDEV (\w+) (\d+) CRC16 unit ([0-9a-f]{4}) card ([0-9a-f]{4})")


def hexs(b):
    return " ".join("%02x" % x for x in b)


def main(argv):
    if not 1 <= len(argv) <= 2:
        print(__doc__)
        return 2
    lines = open(argv[0], errors="replace").read().splitlines()
    pred = json.load(open(argv[1] if len(argv) > 1 else os.path.join(HERE, "spidev_prediction_20261123.json")))["results"]
    seq = json.load(open(os.path.join(HERE, "spidev_seq.json")))
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    head = lines[0] if lines else ""
    rounds = []
    if head.startswith("DRAND "):
        rounds = [v.get("round") for v in json.loads(head[6:]).get("drand", {}).values() if isinstance(v, dict)]
    say(any(rounds), "drand at start: rounds %s" % rounds)
    got, crcs, ended = {}, {}, set()
    for l in lines:
        m = LINE.match(l)
        if m:
            got.setdefault(m.group(1), {})[int(m.group(2))] = {
                "rx": [int(x, 16) for x in m.group(7).split()], "p": m.group(5) is not None,
                "polls": int(m.group(5)) if m.group(5) else None, "done": m.group(6) == "1" if m.group(6) else None}
        m = CRCL.match(l)
        if m:
            crcs.setdefault(m.group(1), {})[int(m.group(2))] = (int(m.group(3), 16), int(m.group(4), 16))
        m = re.match(r"SPIDEV (\w+) END", l)
        if m:
            ended.add(m.group(1))
    for dev, steps in pred.items():
        g = got.get(dev, {})
        say(dev in ended and len(g) == len(steps), "%s: %d of %d steps, END %s" % (dev, len(g), len(steps), dev in ended))
        for st in steps:
            i, b = st["step"], g.get(st["step"])
            if b is None:
                continue
            if "rx" in st:
                same = b["rx"] == st["rx"]
                if not same:
                    say(False, "%s %d %s: %s, predicted %s" % (dev, i, st["name"], hexs(b["rx"][:24]), hexs(st["rx"][:24])))
            else:
                same = b["done"] and b["rx"] == st["last"]
                say(same, "%s %d %s: poll done %s after %s polls (simulation %d), last %s"
                    % (dev, i, st["name"], b["done"], b["polls"], st["polls"], hexs(b["rx"])))
        nt = sum(1 for st in steps if "rx" in st and g.get(st["step"]) and g[st["step"]]["rx"] == st["rx"])
        say(nt == sum(1 for st in steps if "rx" in st), "%s: %d of %d transactions equal to the prediction byte for byte"
            % (dev, nt, sum(1 for st in steps if "rx" in st)))

    def rx(dev, name):
        for st in seq["devices"][dev]["steps"]:
            if st["name"] == name:
                i = seq["devices"][dev]["steps"].index(st)
                return got.get(dev, {}).get(i, {}).get("rx", [])
        return []
    if "w25q" in pred:
        say(rx("w25q", "jedec_id")[1:4] == [0xEF, 0x40, 0x18], "W25Q JEDEC ID %s (EF 40 18)" % hexs(rx("w25q", "jedec_id")[1:4]))
        say(rx("w25q", "status_wel")[1:2] == [0x02], "W25Q status after 06h: %s (WEL 02)" % hexs(rx("w25q", "status_wel")[1:2]))
        say(rx("w25q", "read_programmed")[4:] == seq["blocks"]["pat2"][:8], "W25Q page program read back")
    if "fram" in pred:
        say(rx("fram", "rdid")[1:5] == [0x04, 0x7F, 0x03, 0x02], "FRAM RDID %s (04 7F 03 02)" % hexs(rx("fram", "rdid")[1:5]))
        say(rx("fram", "read_0000")[3:7] == [0x55, 0x66, 0x77, 0x88], "FRAM roll-over 1FFFh -> 0000h: %s" % hexs(rx("fram", "read_0000")[3:7]))
        say(rx("fram", "rdsr_bp")[1:2] == [0x0C] and rx("fram", "read_after_protected")[3:] == [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88],
            "FRAM BP = 11: status 0C, protected write refused")
    if "sd" in pred:
        say(0x01 in rx("sd", "cmd0")[6:], "SD CMD0 R1 01: %s" % hexs(rx("sd", "cmd0")[6:]))
        r7 = rx("sd", "cmd8")[6:]
        say(any(r7[k:k + 5] == [0x01, 0x00, 0x00, 0x01, 0xAA] for k in range(len(r7))), "SD CMD8 R7: %s" % hexs(r7))
        say(0x00 in rx("sd", "acmd41_3")[6:], "SD third ACMD41 R1 00: %s" % hexs(rx("sd", "acmd41_3")[6:]))
        r3 = rx("sd", "cmd58_ready")[6:]
        say(any(r3[k:k + 5] == [0x00, 0xC0, 0xFF, 0x80, 0x00] for k in range(len(r3))), "SD OCR when ready: %s" % hexs(r3))
        c = crcs.get("sd", {})
        want = {seq["devices"]["sd"]["steps"].index(st): None for st in seq["devices"]["sd"]["steps"] if st["name"].startswith("cmd17")}
        exp = [seq["blocks"]["crc16_blk1"], seq["blocks"]["crc16_blk2"]]
        for (i, _), e in zip(sorted(want.items()), exp):
            u, card = c.get(i, (None, None))
            say(u is not None and u == card == e, "SD block read step %d: CRC16 unit %s, card %s, expected %04x"
                % (i, "%04x" % u if u is not None else None, "%04x" % card if card is not None else None, e))
    print("SPIDEV_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
