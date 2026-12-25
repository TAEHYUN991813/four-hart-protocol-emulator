# ZCU104 에서 칩에 spi_master_gen 을 모드마다 적재해 8 바이트 한 프레임(KEEP 4 + 4)을 보내고 MISO 응답 8 바이트를 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 smg_board.py images_smg.json smg_cases.json
# PADS bit 17: chip P2 SCK on J55-8, P3 CS on J55-2; P0 MOSI on J55-5, P1 MISO from J55-7.
# stdin: CASE <name> (load with MODE and HALF, one frame, print the reply), END.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["spi_master_gen"]
C = json.load(open(sys.argv[2]))
KEEP = 0x20
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_slave(False); chip.p.spi_out(True)


def mosi_bytes(m):
    return [(0xA1 + 0x2B * m + 0x35 * i) & 0xFF for i in range(8)]


print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "CASE":
        case = [c for c in C["cases"] if c["name"] == w[1]][0]
        m = case["mode"]
        chip.load(img["words"], 0, {0: [m, 0, C["half"], 0]}, 1)
        d = mosi_bytes(m)
        chip.fifo_write([KEEP, 4] + d[:4])
        got = chip.fifo_read(4, polls=5000)
        chip.fifo_write([0, 4] + d[4:])
        got += chip.fifo_read(4, polls=5000)
        late = chip.late()
        print("%.3f CHIP %s %s" % (time.time(), w[1], json.dumps({"reply": got, "late": late})), flush=True)
chip.stop(); chip.p.spi_out(False)
print("BOARD_END", flush=True)
