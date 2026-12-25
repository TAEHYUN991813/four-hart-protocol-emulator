# ZCU104 시연 비트에서 네 hart 동시 실행 시험 v2(slot 위상 고정)의 모든 run 을 정해진 횟수만큼 돌리고 host 가 읽은 원자료를 한 줄씩 JSON 으로 남기는 보드 실행기
"""Run on the ZCU104 (PYNQ, Python 3.6) as root, with pe_demo.py, a copy of host/pehost,
four_seq_v2.py and images_v2.json in one folder (or from the repository tree as it is).

    sudo python3 four_board_v2.py images_v2.json LOG [--repeat N]
    e.g. sudo python3 four_board_v2.py images_v2.json four_board_v2.log --repeat 100

The pins are set as pe_demo.py bringup sets them: CAN routing off, USB detach off, PADS 0,
loop mode on (P0..P7 are the FPGA's pad models: J55-2/4/5/7 released, so the wiring of the
SPI device demonstration may stay; stop the G474's SPI loop first). Then N times every run
of images_v2.json in order (four_seq_v2.run_once, which starts the harts with soft
reset and run in one CTRL byte). LOG gets a first line with the SHA-256 of
images_v2.json and the board clock, one JSON line per run with what the host read, and a
last line "FOUR_BOARD DONE <repetitions> <runs>". It judges nothing: judge_four.py does.
"""
import argparse
import datetime
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "host"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "host"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("images")
    ap.add_argument("log")
    ap.add_argument("--repeat", type=int, default=100)
    a = ap.parse_args()
    import pe_demo
    import four_seq_v2 as four_seq

    with open(a.images, "rb") as f:
        raw = f.read()
    imgs = json.loads(raw.decode())
    chip = pe_demo.open_chip()
    chip.p.route_can(False)
    chip.p.usb_detach(False)
    chip.p.io.wr(pe_demo.R_PADS, 0)
    chip.p.loop(True)
    with open(a.log, "a") as log:
        def w(obj):
            s = obj if isinstance(obj, str) else json.dumps(obj)
            log.write(s + "\n")
            log.flush()
        w({"images_sha256": hashlib.sha256(raw).hexdigest(), "rule": imgs["rule"],
           "start_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "repeat": a.repeat})
        try:
            for rep in range(a.repeat):
                for run in imgs["runs"]:
                    res = four_seq.run_once(chip, imgs, run)
                    res["rep"] = rep
                    w(res)
                print("repetition %d of %d done" % (rep + 1, a.repeat), flush=True)
        finally:
            chip.stop()
            chip.p.loop(False)
            chip.p.io.wr(pe_demo.R_PADS, 0)
        w("FOUR_BOARD DONE %d %d" % (a.repeat, len(imgs["runs"])))


if __name__ == "__main__":
    main()
