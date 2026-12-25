# PC 쪽 K3b 구동기: ZCU104 에 1 clock 정밀 단계 펌웨어를 적재해 두고 G474 VCP 로 명령 순서를 보내 출력 전부를 vcp.txt 에 남기는 도구
# usage: python3 drive_k3.py <out dir> <command ...>     e.g. 6 7 F16 6 R 6 R 7
# The G474 runs g474_spi_autooff2.bin; the board host is ssh xilinx@<private address> with bit 0eeefc8d loaded
# and ~/pe_spis holding pe_demo.py, pel_auto2_board.py and images_pel_auto2.json. Nothing else may read the VCP.
import os, select, subprocess, sys, time
OUT, CMDS = sys.argv[1], sys.argv[2:]
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, "drive.log"), "a")
vtxt = open(os.path.join(OUT, "vcp.txt"), "a")
subprocess.run(["stty", "-F", DEV, "115200", "raw", "-echo"], check=True)
vcp = os.open(DEV, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
p = subprocess.Popen(["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
                      "cd ~/pe_spis && sudo python3 pel_auto2_board.py images_pel_auto2.json"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

def board_line(want):
    while True:
        l = p.stdout.readline()
        if not l:
            sys.exit("board script ended")
        log.write("B " + l); log.flush()
        if want in l:
            return l

def drain(quiet=2.0, limit=60.0):
    """Collect VCP output until it has been silent for `quiet` seconds."""
    buf, last, end = b"", time.time(), time.time() + limit
    while time.time() < end and time.time() - last < quiet:
        r, _, _ = select.select([vcp], [], [], 0.1)
        if r:
            d = os.read(vcp, 65536)
            if d:
                buf += d; last = time.time()
    s = buf.decode(errors="replace").replace("\r", "")
    vtxt.write(s); vtxt.flush(); log.write("V " + s.replace("\n", "\nV ") + "\n"); log.flush()
    return s

drain(0.5, 2.0)                      # anything left from before
board_line("BOARD_READY")
for c in CMDS:
    log.write("%.3f SEND %s\n" % (time.time(), c)); log.flush()
    os.write(vcp, c.encode())
    if c[0] in "67":
        s = drain()
        if "RESULT" not in s:
            log.write("NO RESULT after %s\n" % c); log.flush()
    else:
        drain(0.5, 3.0)
p.stdin.write("END\n"); p.stdin.flush()
board_line("BOARD_END")
print("done; vcp lines:", sum(1 for _ in open(os.path.join(OUT, "vcp.txt"))))
