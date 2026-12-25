# ZCU104 에서 칩에 abz.pe 를 적재하고 표준 입력의 MOVE 명령마다 이동 하나를 보낸 뒤 칩 계수기 값을 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 abz_board.py images_abz.json
# PADS bit 17: chip P2 (Z) driven on J55-8; P0 (A) and P1 (B) on J55-5 and J55-7.
# stdin: START (load and run), MOVE k (move k of abz_moves.json), END.
import json, sys, time
from pe_demo import open_chip
import abz_seq
img = json.load(open(sys.argv[1]))["abz"]
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_slave(False); chip.p.spi_out(True)
print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "START":
        abz_seq.start(chip, img["words"], img["hart1"])
        time.sleep(0.05)
        print("%.3f STARTED" % time.time(), flush=True)
    elif w[0] == "MOVE":
        k = int(w[1])
        c = abz_seq.move(chip, k, abz_seq.MOVES["moves"][k], chip.p.wait)
        print("%.3f CHIP %d %s" % (time.time(), k, json.dumps(c)), flush=True)
chip.stop(); chip.p.spi_out(False)
print("BOARD_END", flush=True)
