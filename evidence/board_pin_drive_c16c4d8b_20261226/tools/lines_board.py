# ZCU104 보드 쪽 진단: 칩에 toggle3 를 올리고 PADS bit 17 로 S0, S2, S3 을 구동한 채 END 파일이나 시간 한도까지 기다리는 스크립트
# usage: python3 -B lines_board.py <images.json> <key> <seconds>
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
chip, t0 = open_chip(), time.time()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.load(img["words"], 0, {0: img["data"]}, 1)
    chip.p.spi_out(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(img["words"])))
    print("%.3f LINES_BOARD_READY %s" % (time.time(), sys.argv[2]), flush=True)
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.2)
    st = chip.status()
    print("%.3f LINES_BOARD_STATUS pc0 %d late0 %d" % (time.time(), st.pc0, st.late0))
finally:
    chip.p.spi_out(False)
    chip.stop()
    print("%.3f LINES_BOARD_END" % time.time(), flush=True)
