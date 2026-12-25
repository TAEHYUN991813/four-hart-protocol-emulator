#!/usr/bin/env python3
# ZCU104 쪽 USB 재열거 두 번째 시험의 실행기(처음 5 초 동안 칩 상태를 0.5 초마다 적는 것만 첫 시험과 다름): 래퍼의 떼기(usb_detach)를 쓰지 않고 칩에 USB 펌웨어를 올려 돌리며, 칩의 설정 번호와 보고 순번을 기록함. STOP 파일이 생기면 바로 래퍼로 두 선을 내리고 끝냄
"""usage (ZCU104, as root, env PE_PRESET=1): usbre_board.py <images json> idle | run <image> <seconds> | end
  idle  chip reset and stopped, pins released; prints RTL_REV and the wrapper's detach bit
  run   chip reset, the image loaded and read back, line settings as in usbfs_board_pb.py, hart 0 started; the wrapper's
        detach is never used, so every level on D+/D- is the chip's, the pull-up's or the host's. The chip keeps running
        when this program ends.
  end   the wrapper holds both lines low (the host sees the device go)"""
import json, os, sys, time
from pe_demo import open_chip, R_CTRL, CTRL_DETACH
STOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "STOP")
images, mode = json.load(open(sys.argv[1])), sys.argv[2]
chip = open_chip()                              # resets the chip: nothing runs, all its pins are released
chip.p.route_can(False); chip.p.spi_out(False); chip.p.spi_slave(False)


def detach_bit():
    return 1 if chip.p.io.rd(R_CTRL) & CTRL_DETACH else 0


def status():
    return " ".join("%02x" % b for b in chip.status_raw(4))


if mode == "idle":
    chip.stop()
    print("IDLE RTL_REV 0x%02x detach %d STATUS %s" % (chip.status().rtl_rev or 0, detach_bit(), status()), flush=True)
elif mode == "end":
    chip.p.usb_detach(True)
    time.sleep(0.3)
    chip.stop()
    print("DETACHED detach %d" % detach_bit(), flush=True)
elif mode == "run":
    name, secs = sys.argv[3], float(sys.argv[4])
    im = images[name]
    if detach_bit():
        raise SystemExit("detach bit is set: this run would not be the chip's own")
    chip.stop()
    chip.prog_write(im["words"])
    same = list(chip.prog_read(len(im["words"]))) == im["words"]
    chip.xfer([0x46, 0])                        # SU_OWN: hart 0
    chip.xfer([0x02, 0])                        # hart 0 PC 0
    chip.xfer([0x01, 4])                        # soft reset (clears the line settings)
    for c in im["host"]:                        # tools/line_presets.py usb_fs
        chip.xfer(c)
    if not same:
        raise SystemExit("program read back differs, not started")
    chip.xfer([0x01, 1])                        # run hart 0
    t0 = time.time()
    print("%.3f START %s %d words read back same, detach %d, STATUS %s" % (t0, name, len(im["words"]), detach_bit(), status()), flush=True)
    last, tick = None, 0.0
    while time.time() - t0 < secs:
        if os.path.exists(STOP):
            chip.p.usb_detach(True)
            print("%.3f STOPPED by the STOP file, lines held low by the wrapper" % (time.time() - t0), flush=True)
            chip.stop(); sys.exit(3)
        cfg, seq = chip.data_read(0x08, 2)
        cur = (cfg, seq // 50)
        now = time.time() - t0
        if now < 5 and now >= tick:             # where the program waits (byte 2 of the status), in the first 5 s
            print("%.3f STATUS %s cfg %d" % (now, status(), cfg), flush=True); tick += 0.5
        if cur != last:
            print("%.3f STATE cfg %d seq %d status %s" % (time.time() - t0, cfg, seq, status()), flush=True)
            last = cur
        time.sleep(0.05)
    cfg, seq = chip.data_read(0x08, 2)
    print("%.3f FINAL cfg %d seq %d late %d detach %d" % (time.time() - t0, cfg, seq, (chip.status_raw(4)[3] >> 3) & 1, detach_bit()), flush=True)
else:
    raise SystemExit(__doc__)
