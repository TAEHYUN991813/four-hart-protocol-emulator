# ZCU104 보드 쪽: 펄스 재기 프로그램을 칩에 올리고 설정 20 바이트를 쓴 뒤 끝날 때까지 기록(8 바이트씩)을 읽어 그대로 적고 핀을 끄는 스크립트 (판정 없음, Python 3.6)
"""usage (on the board as root, in the folder of pe_demo.py): python3 -B um_board.py <image.json> <preset> <limit s> <settings, 40 hex digits>
preset 0: P0 drives the bench wire S0, P1 listens on S1 (this script never lets the chip drive S1). preset 11: P0 and P1 are the lines of the USB converter.
Lines: LOADED, SETTING, REC <8 bytes> for every record of the chip, STATUS, LATE, END. The words are those of the simulation's log."""
import json
import sys
import time
from pe_demo import open_chip


def say(s):
    print(s)
    sys.stdout.flush()


def hexs(b):
    return "".join("%02x" % x for x in b)


def main(argv):
    img, preset, limit, setting = json.load(open(argv[1])), int(argv[2]), float(argv[3]), bytearray.fromhex(argv[4])
    if preset not in (0, 11) or len(setting) != 20:
        raise SystemExit("preset is 0 or 11, and there are 20 settings")
    chip = open_chip()                                       # resets the chip: it drives no pin
    try:
        chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False); chip.p.uio_drive(0, 0)
        chip.p.preset(preset)                                # the pins before the program: the line is at 1 before and after
        chip.stop()
        chip.prog_write(img["words"])
        diff = chip.verify(img["words"])
        say("LOADED %d words, first difference %d, preset %d, time %.3f" % (len(img["words"]), diff, preset, time.time()))
        if diff >= 0:
            raise SystemExit("the program memory does not hold the program")
        chip.start1(img["hart1"])
        chip.soft_reset()
        chip.data_write(0, list(setting))
        say("SETTING %s" % hexs(chip.data_read(0, 20)))
        t0, rec, n, end = time.time(), [], 0, False
        chip.run(3)
        while not end and time.time() - t0 < limit:
            got = chip.fifo_drain()
            if not got:
                time.sleep(0.0002)
                continue
            rec += got
            while len(rec) >= 8 and not end:
                print("REC " + hexs(rec[:8]))
                end = rec[0] & 0xF0 == 0xF0
                rec, n = rec[8:], n + 1
        t1 = time.time()
        time.sleep(0.001)
        say("STATUS %s" % hexs(chip.status_raw(16)))
        say("LATE %d %d" % chip.late(0))
        say("END %s records=%d left=%d seconds=%.2f" % ("complete" if end else "TIME_IS_UP", n, len(rec), t1 - t0))
    finally:
        chip.hard_reset(50)
        chip.p.preset(0)
        chip.stop()
    return 0 if end else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
