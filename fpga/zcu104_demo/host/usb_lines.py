# bu_pins 펌웨어로 P0(D+), P1(D-)을 하나씩 Low 로 구동하고 다른 선이 따라가는지 보아 두 선의 단락과 pull 상태를 가리는 점검
import json
from pe_demo import open_chip
img = json.load(open("images_demo.json"))["bu_pins"]
chip = open_chip()
chip.p.route_can(False)
chip.load(img["words"], 0, None, 1)
def pins(out, oe):
    chip.fifo_write([out, oe])
    return chip.fifo_read(1)[0] & 0x03
for name, out, oe in (("released", 0, 0), ("P0 (D+) low", 0, 1), ("P1 (D-) low", 0, 2),
                      ("P0 high", 1, 1), ("P1 high", 2, 2), ("both low", 0, 3), ("released", 0, 0)):
    v = pins(out, oe)
    print("%-12s -> D+ %d  D- %d" % (name, v & 1, (v >> 1) & 1))
chip.stop()
