# ZCU104 보드 쪽: 찾기 옆 세 하트 시험에서 두 코어를 적재하고 deep capture(시작/끝)와 FIFO 재충전을 하며 READY/END 약속을 지키는 스크립트(k3b_board.py 바탕)
# usage (board, through zcu_exec mmio, from the folder of pe_demo.py):
#   python3 beside_board.py <images_beside.json> together <key> <seconds> <log.jsonl> [gap_ms]
#       all four harts; capture 'joint' at the start; PADS bit 18 on; READY; FIFO refill rounds
#       every gap_ms (default 10) until END or the time limit; capture 'joint' again; STATUS;
#       bit 18 off; stop
#   python3 beside_board.py <images_pel_auto2.json> solo <key> <seconds> <log.jsonl>
#       hart 0 alone with the sealed image (as k3b_board.py), for the open settings of rule 2
#   python3 beside_board.py <images_beside.json> cap <run> <log.jsonl>
#       one capture run of beside_seq.RUNS (joint, solo_uart, solo_i2c, ctl_nop); bit 18 stays off
# Every mode first writes PADS[15:8] = 0 (uio_drive(0, 0)), reads PADS back and stops unless
# PADS[15:8] is 0. READY and END files as k3b_board.py (K3B_READY, K3B_END next to the script),
# so run_ka.sh's board_up and board_down work unchanged.
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pe_demo
import beside_seq as S

here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")


def log_line(path, obj):
    obj["t"] = round(time.time(), 3)
    with open(path, "a") as f:
        f.write(json.dumps(obj) + "\n")


def pads_zero(chip, path):
    chip.p.uio_drive(0, 0)
    v = chip.p.io.rd(pe_demo.R_PADS)
    ok = (v >> 8) & 0xFF == 0
    log_line(path, {"kind": "pads", "pads": "0x%06x" % v, "ok": ok})
    print("%.3f BESIDE_PADS 0x%06x %s" % (time.time(), v, "OK" if ok else "NOT ZERO"), flush=True)
    if not ok:
        raise SystemExit("PADS[15:8] is not 0 after uio_drive(0, 0)")


def init(chip):
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)


def wait_end(limit, every=None):
    t0 = time.time()
    while time.time() - t0 < limit and not os.path.exists(end):
        if every:
            every()
        else:
            time.sleep(0.2)
    return time.time() - t0


def mark_ready(key, words):
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, words))
    print("%.3f K3B_BOARD_READY %s %d words" % (time.time(), key, words), flush=True)


def main(argv):
    images = json.load(open(argv[1]))
    mode = argv[2]
    for f in (ready, end):
        if os.path.exists(f):
            os.remove(f)
    chip = pe_demo.open_chip()
    init(chip)
    if mode == "solo":
        key, limit, path = argv[3], float(argv[4]), argv[5]
        pads_zero(chip, path)
        img = images[key]
        chip.load(img["words"], img.get("hart1", 0), None, img.get("harts", 1))
        chip.p.spi_slave(True)
        mark_ready(key, len(img["words"]))
        took = wait_end(limit)
        chip.p.spi_slave(False)
        st0 = chip.status_raw(16, 0)
        chip.stop()
        log_line(path, {"kind": "end", "mode": mode, "status0": list(st0), "after_s": round(took, 1)})
        print("%.3f K3B_BOARD_END after %.1f s" % (time.time(), took), flush=True)
        return 0
    if mode == "cap":
        run, path = argv[3], argv[4]
        pads_zero(chip, path)
        v = S.start(chip, images, S.RUNS[run]["image"], S.RUNS[run]["harts"])
        res = S.capture(chip, run, S.Traffic())
        res["verify"] = list(v)
        chip.stop()
        log_line(path, res)
        print("%.3f BESIDE_CAP %s entries %d full %s late %#x %#x verify %s traffic %s" % (
            time.time(), run, res["cap_count"], res["full"], res["late0"], res["late1"], v, res["traffic_ok"]), flush=True)
        return 0
    if mode != "together":
        raise SystemExit("mode is together, solo or cap")
    key, limit, path = argv[3], float(argv[4]), argv[5]
    gap = (float(argv[6]) if len(argv) > 6 else 10.0) / 1000.0
    pads_zero(chip, path)
    v = S.start(chip, images, "beside", S.H_ALL)
    t = S.Traffic()
    res = S.capture(chip, "joint", t)
    res["name"], res["verify"] = "start", list(v)
    log_line(path, res)
    print("%.3f BESIDE_CAP start entries %d full %s late %#x %#x verify %s traffic %s" % (
        time.time(), res["cap_count"], res["full"], res["late0"], res["late1"], v, res["traffic_ok"]), flush=True)
    chip.p.spi_slave(True)
    mark_ready(key, len(images["images"]["beside"]["core0"]["words"]))
    errors = []

    def one_round():
        try:
            t.round(chip)
        except Exception as e:
            if len(errors) < 20:
                errors.append("%s %s" % (type(e).__name__, e))
            else:
                errors.append(None)
        time.sleep(gap)
    took = wait_end(limit, one_round)
    log_line(path, {"kind": "refill", "rounds": t.k, "i2c_ok": t.i2c_ok, "i2c_bad": len(t.i2c_bad),
                    "i2c_bad_first": [b for b in t.i2c_bad if b][:20], "errors": len(errors),
                    "errors_first": [e for e in errors if e][:20], "after_s": round(took, 1)})
    res = S.capture(chip, "joint", t)
    res["name"] = "end"
    log_line(path, res)
    print("%.3f BESIDE_CAP end entries %d full %s late %#x %#x traffic %s" % (
        time.time(), res["cap_count"], res["full"], res["late0"], res["late1"], res["traffic_ok"]), flush=True)
    st0, st1 = chip.status_raw(16, 0), chip.status_raw(16, 1)
    chip.p.spi_slave(False)
    chip.stop()
    log_line(path, {"kind": "end", "mode": mode, "status0": list(st0), "status1": list(st1),
                    "late0": st0[3] & 0x88, "late1": st1[3] & 0x88, "after_s": round(took, 1)})
    print("%.3f K3B_BOARD_END after %.1f s (%s), rounds %d, i2c ok %d bad %d, errors %d" % (
        time.time(), took, "END file" if os.path.exists(end) else "time limit", t.k, t.i2c_ok,
        len(t.i2c_bad), len(errors)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
