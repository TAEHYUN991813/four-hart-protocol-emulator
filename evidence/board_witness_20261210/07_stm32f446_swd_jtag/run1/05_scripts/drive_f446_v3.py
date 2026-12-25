#!/usr/bin/env python3
# [zcu_exec 사본 11-30: 원본 BOARD_STAGE_F446_17af48b9/drive_f446_v3.py, 보드 쪽 실행만 board_side.sh mmio 로 바꿈] PC 쪽 F446 구동기(v2: ZCU104 의 f446_board_v3.py 를 부름): ZCU104 의 f446_board.py 를 한 번(모드 하나, 속도 여러 개) 돌리고 RUN 줄마다 nTRST 상태를 붙여 f446.jsonl 에 덧붙이는 도구
"""usage: python3 drive_f446.py <out dir> <ntrst 1|0|z> <jtag|swd> [half ...]
Board host: ssh xilinx@<private address>, folder ~/pe_f446 (pe_demo.py, pehost, jtag_seq.py, f446_board.py,
images_f446.json) with the map1c_f446 bit already loaded. Writes <out>/f446.jsonl and <out>/drive.log."""
import json, os, subprocess, sys


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    out, nt, mode, halves = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "f446.jsonl"), "a")
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "timeout", "120", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "sudo bash ~/jane_exec/board_side.sh mmio pe_f446 env PE_PRESET=6 PYTHONDONTWRITEBYTECODE=1 python3 -B f446_board_v3.py images_f446.json %s %s" % (mode, " ".join(halves))],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    runs = 0
    for l in p.stdout:
        log.write("B nTRST %s %s" % (nt, l)); log.flush()
        w = l.split(" ", 2)
        if len(w) == 3 and w[1] == "RUN":
            rec.write(json.dumps({"ntrst": nt, "run": json.loads(w[2])}) + "\n"); rec.flush()
            runs += 1
    p.wait()
    print("%d runs (%s, nTRST %s) in %s" % (runs, mode, nt, os.path.join(out, "f446.jsonl")))
    return 0 if runs else 1


if __name__ == "__main__":
    sys.exit(main())
