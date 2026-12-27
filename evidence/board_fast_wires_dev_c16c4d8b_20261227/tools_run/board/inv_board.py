# ZCU104 보드 쪽: images_inv.json 의 칩 프로그램을 PADS bit 18(선 S0~S3)과 함께 올리고 확인한 뒤 pump(칩 뒤의 컴퓨터)를 돌리고, 끝에 LATE 와 STATUS 를 적고 칩을 멈추는 스크립트
# usage (on the board as root, in the folder of pe_demo.py and pump):
#   python3 -B inv_board.py <images_inv.json> <key> <limit s> <computer.txt> <computer.log>
# Files in this folder: K3B_READY is written when the chip runs and the pump waits ("<time> <key> <words> words"), K3B_START
# starts the pump's script, K3B_END (the partner has ended) lets the pump finish. Lines: LOADED, VERIFY, READY, PUMP .., LATE,
# STATUS, END. No verdict. Python 3.6.
import json, os, shutil, subprocess, sys, time
from pe_demo import open_chip

images, key, limit, script, log = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5]
here = os.path.dirname(os.path.abspath(__file__))
path = lambda n: os.path.join(here, n)
READY, START, END, SHM = path("K3B_READY"), path("K3B_START"), path("K3B_END"), "/dev/shm/inv_computer.log"
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % v for v in b)
img = json.load(open(images))[key]
c0, c1 = img["core0"], img.get("core1")
for f in (READY, START, END, SHM, log):
    if os.path.exists(f):
        os.remove(f)

chip = open_chip()                                      # resets the chip, all pins of the chip released
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False)
    chip.p.spi_slave(True)                              # PADS bit 18: S0 to S3 are P0 to P3 (P2 and P3 inputs only)
    chip.stop()
    bad = []
    for core, c in ((0, c0), (1, c1)):
        if c:
            chip.prog_write(c["words"], core=core)
            bad.append(chip.verify(c["words"], core=core))
            (chip.start3 if core else chip.start1)(c["hart1"])
    n = len(c0["words"]) + (len(c1["words"]) if c1 else 0)
    say("LOADED %s %d words, first difference %s" % (key, n, ",".join(str(b) for b in bad)))
    if any(b >= 0 for b in bad):
        raise SystemExit("VERIFY FAIL: the program memory does not hold the program")
    chip.soft_reset()
    chip.run(img["ctrl"])
    time.sleep(0.1)
    p = subprocess.Popen([path("pump"), script, SHM, START, END, "%d" % limit], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True)
    with open(READY + ".new", "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), key, n))
    os.rename(READY + ".new", READY)
    say("READY")
    try:
        out = p.communicate(timeout=limit + 60)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        out = p.communicate()[0] + "PUMP did not end\n"
    for l in out.splitlines():
        say(l)
    say("PUMP_EXIT %d" % p.returncode)
    if os.path.exists(SHM):
        shutil.copy(SHM, log)
    say("LATE %s" % " ".join("%d %d" % chip.late(core) for core in (0, 1)))
    say("STATUS %s STATUS2 %s" % (hexs(chip.status_raw(16)), hexs(chip.status_raw(16, core=1))))
    say("END")
finally:
    try:
        chip.stop()
    finally:
        chip.p.spi_slave(False)
