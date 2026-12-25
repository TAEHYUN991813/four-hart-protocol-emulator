# ZCU104 에서 칩에 jtag.pe(TCK=P0, TMS=P2, TDI=P3, TDO=P1)를 적재하고 G474 TAP 두 개의 IDCODE, IR, BYPASS 스캔을 TCK 속도 두 가지로 돌려 TDO 바이트를 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 jtag_board.py images_jtag.json
# PADS bit 17: chip P2 (TMS) on J55-8 and P3 (TDI) on J55-2; P0 (TCK) on J55-5, P1 (TDO in) on J55-7.
# Prints BOARD_READY, one 'RUN {json}' line per TCK speed, BOARD_END.
import json, sys, time
from pe_demo import open_chip
import jtag_seq
img = json.load(open(sys.argv[1]))["jtag"]
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_slave(False); chip.p.spi_out(True)
print("BOARD_READY", flush=True)
for half in jtag_seq.HALVES:
    r = jtag_seq.run(chip, img["words"], half)
    print("%.3f RUN %s" % (time.time(), json.dumps(r)), flush=True)
chip.stop(); chip.p.spi_out(False)
print("BOARD_END", flush=True)
