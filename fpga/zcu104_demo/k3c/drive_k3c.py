# PC 쪽 K3c 구동기: ZCU104 의 k3c_board.py 에 값을 보내고, 값마다 G474 VCP 로 6 또는 7 을 보내 판정 줄을 모아 sweep.tsv 를 쓰는 도구
# usage: python3 drive_k3c.py <image react|reactd|pel8> <out dir> <br 6|7> <repeats> <value ...|from:to:step>
# ../pel_sweep/drive_pel_sweep.py (G6) with the chip image as the first argument; the board
# folder ~/pe_spis must also hold k3c_board.py and images_k3c.json.
# The G474 runs g474_spi_sweep.bin; the board host is ssh xilinx@<private address> with the chip
# bit 0eeefc8d (PADS bit 18) loaded and ~/pe_spis holding pe_demo.py, pel_sweep_board.py and
# images_pel_sweep.json. Nothing else may read the VCP during the run.
import os, select, subprocess, sys, time
IMG = sys.argv.pop(1)
OUT, BR, REP = sys.argv[1], sys.argv[2], int(sys.argv[3])
offs = []
for a in sys.argv[4:]:
    if ":" in a:
        f, t, s = (int(x) for x in a.split(":"))
        offs += list(range(f, t + 1, s))
    else:
        offs.append(int(a))
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
WANT = "00 a5 5a c3 3c"
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, "drive.log"), "a")
tsv = open(os.path.join(OUT, "sweep.tsv"), "a")
if tsv.tell() == 0:
    tsv.write("br\toff\trun\tmiso\tok\ttime\n")
subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                      "cd ~/pe_spis && sudo python3 k3c_board.py images_k3c.json " + IMG],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

def board_line(want):
    while True:
        l = p.stdout.readline()
        if not l:
            sys.exit("board script ended")
        log.write("B " + l); log.flush()
        if want in l:
            return l

buf = b""
def vcp_line(timeout=3.0):
    global buf
    end = time.time() + timeout
    while time.time() < end:
        if b"\n" in buf:
            l, buf = buf.split(b"\n", 1)
            s = l.decode(errors="replace").strip()
            if s:
                log.write("V " + s + "\n"); log.flush()
                return s
            continue
        r, _, _ = select.select([vcp], [], [], 0.1)
        if r:
            buf += os.read(vcp, 4096)
    return None

board_line("BOARD_READY")
for off in offs:
    p.stdin.write(f"OFF {off}\n"); p.stdin.flush()
    board_line("READY off")
    ok = 0
    for k in range(REP):
        os.write(vcp, BR.encode())
        s = vcp_line()
        while s is not None and not s.startswith("SWEEP"):
            s = vcp_line()
        miso = s.split("MISO:")[1].strip() if s else "TIMEOUT"
        good = miso == WANT
        ok += good
        tsv.write(f"{BR}\t{off}\t{k}\t{miso}\t{int(good)}\t{time.strftime('%T')}\n"); tsv.flush()
    print(f"BR {BR} off {off:+d}: {ok}/{REP}", flush=True)
p.stdin.write("END\n"); p.stdin.flush()
board_line("BOARD_END")
