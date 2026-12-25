# B1 PC 쪽 구동기: 보드 상태를 D, R, O 순서로 바꾸며 상태마다 G474 VCP 에 'A' 를 세 번 보내 PA5, PA4 전압 줄을 모아 vcp.txt 에 남기는 도구
# usage: python3 drive_b1.py <out dir>
import os, select, subprocess, sys, time
OUT = sys.argv[1]
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
SEQ = ["D", "R", "O", "ON", "R", "D"]          # state O is measured after O; ON then R and D repeat R and D
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, "drive.log"), "a"); vtxt = open(os.path.join(OUT, "vcp.txt"), "a")
subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                      "cd ~/pe_spis && sudo python3 b1_board.py /home/xilinx/pe_su/images_su_spi_map.json"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

def board_line(want):
    while True:
        l = p.stdout.readline()
        if not l:
            sys.exit("board script ended")
        log.write("B " + l); log.flush()
        if want in l:
            return l

def drain(quiet=0.6, limit=5.0):
    buf, last, end = b"", time.time(), time.time() + limit
    while time.time() < end and time.time() - last < quiet:
        r, _, _ = select.select([vcp], [], [], 0.05)
        if r:
            d = os.read(vcp, 4096)
            if d:
                buf += d; last = time.time()
    return buf.decode(errors="replace").replace("\r", "")

drain(0.3, 1.0)
board_line("BOARD_READY")
for st in SEQ:
    p.stdin.write(st + "\n"); p.stdin.flush()
    board_line("STATE " + st)
    if st == "ON":
        continue
    for i in range(3):
        os.write(vcp, b"A")
        s = drain()
        for ln in s.splitlines():
            if ln.strip():
                vtxt.write("%s %d %s\n" % (st, i, ln.strip()))
        vtxt.flush(); log.write("V %s %d %s\n" % (st, i, s.strip())); log.flush()
p.stdin.write("END\n"); p.stdin.flush()
board_line("BOARD_END")
print(open(os.path.join(OUT, "vcp.txt")).read())
