#!/usr/bin/env python3
# PC 쪽 G474 JTAG 구동기: drand 최신 값을 기록 첫 줄에 쓰고 ZCU104 의 jtag_board.py 를 돌려 TCK 속도마다 TDO 바이트를 jtag.jsonl 에 쓰는 도구
"""usage: python3 drive_jtag.py <out dir>

The board host is ssh xilinx@<private address> with bit 0eeefc8d loaded and ~/pe_spis holding
pe_demo.py (and pehost), jtag_board.py, jtag_seq.py and images_jtag.json. The G474 needs no
firmware of its own (it answers with its JTAG pins in their reset state, see README.md);
nothing may open a debug session on the NUCLEO's ST-LINK during the run.
Writes <out>/jtag.jsonl: a first line with the latest drand round (two relays) and the start
time, then one line per TCK speed: {"half", "idcode", "ir", "bypass", "err"} (TDO bytes);
<out>/drive.log has every line of the board.
"""
import json, os, subprocess, sys, time, urllib.request

CHAIN = "8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce"


def drand():
    out = {}
    for base in ("https://api.drand.sh", "https://drand.cloudflare.com"):
        try:
            req = urllib.request.Request("%s/%s/public/latest" % (base, CHAIN), headers={"User-Agent": "drand-client"})
            out[base] = json.loads(urllib.request.urlopen(req, timeout=10).read().decode())
        except (OSError, ValueError) as e:
            out[base] = {"error": str(e)}
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    log = open(os.path.join(out, "drive.log"), "a")
    rec = open(os.path.join(out, "jtag.jsonl"), "a")
    rec.write(json.dumps({"start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "drand": drand()}) + "\n")
    rec.flush()
    p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                          "cd ~/pe_spis && sudo python3 jtag_board.py images_jtag.json"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    runs = 0
    for l in p.stdout:
        log.write("B " + l); log.flush()
        w = l.split(" ", 2)
        if len(w) == 3 and w[1] == "RUN":
            rec.write(json.dumps(json.loads(w[2])) + "\n"); rec.flush()
            runs += 1
        if l.startswith("BOARD_END"):
            break
    p.wait()
    print("%d runs recorded in %s" % (runs, os.path.join(out, "jtag.jsonl")))
    return 0 if runs else 1


if __name__ == "__main__":
    sys.exit(main())
