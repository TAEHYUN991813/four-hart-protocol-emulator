# ZCU104 에서 칩에 inject_spi 를 시나리오마다 적재해 시작 바이트를 보내고 RES, TRY, 표 계수를 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 inject_board.py images_inject.json inject_cases.json
# PADS bit 17: chip P2 SCK on J55-8, P3 CS on J55-2; P0 MOSI on J55-5, P1 MISO from J55-7.
# stdin: CASE <name> (load with the case's settings, start, wait for RES), END.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["inject_spi"]
C = json.load(open(sys.argv[2]))
LEN = len(C["payload"])
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_slave(False); chip.p.spi_out(True)


def settings(case):
    d = {0: [C["H"], LEN, C["max"]], 8: C["payload"]}
    tab = []
    for i in range(4):
        e = case["table"][i] if i < len(case["table"]) else [0, None, 0, 0, 0]
        t = C["types"][e[1]] if e[1] else 0
        tab += [e[0], t | (e[2] << 4), e[3], e[4]]
    d[0x10] = tab
    return d


print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "CASE":
        case = [c for c in C["cases"] if c["name"] == w[1]][0]
        chip.load(img["words"], 0, settings(case), 1)
        chip.fifo_write([1])
        res = chip.fifo_read(1, polls=5000)[0]
        tries = chip.data_read(3, 1)[0]
        cnts = [chip.data_read(0x13 + 4 * i, 1)[0] for i in range(4)]
        print("%.3f CHIP %s %s" % (time.time(), w[1], json.dumps({"try": tries, "res": res, "counts": cnts})), flush=True)
chip.stop(); chip.p.spi_out(False)
print("BOARD_END", flush=True)
