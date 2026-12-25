#!/usr/bin/env python3
# KD240 쪽: AXI UART16550(8250) 포트를 임의 baud(termios2 BOTHER)로 열고 J2-1 enable GPIO 를 켠 뒤, 정해진 바이트를 보내고 칩이 보낸 바이트를 읽어 출력하는 도구
# usage: sudo python3 kd_uart.py <tty> <baud> <hex bytes to send> <seconds>
import array, fcntl, glob, os, sys, termios, time
tty, baud, tx, secs = sys.argv[1], int(sys.argv[2]), bytes.fromhex(sys.argv[3]), float(sys.argv[4])
# J2-1 driver enable: the 1-bit AXI GPIO at 0xa0030000 (sysfs gpiochip whose label names it)
chip = None
for g in glob.glob("/sys/class/gpio/gpiochip*"):
    if "a0030000" in open(g + "/label").read():
        chip = int(open(g + "/base").read())
if chip is None:
    sys.exit("no gpiochip for 0xa0030000")
if not os.path.exists("/sys/class/gpio/gpio%d" % chip):
    open("/sys/class/gpio/export", "w").write(str(chip))
open("/sys/class/gpio/gpio%d/direction" % chip, "w").write("out")
fd = os.open(tty, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
TCGETS2, TCSETS2, BOTHER = 0x802C542A, 0x402C542B, 0o010000
buf = array.array("i", [0] * 64)
fcntl.ioctl(fd, TCGETS2, buf, True)
buf[0] = 0; buf[1] = 0                       # iflag, oflag raw
buf[2] = (buf[2] & ~(termios.CBAUD | termios.CSIZE | termios.PARENB | termios.CSTOPB | termios.CRTSCTS)) | BOTHER | termios.CS8 | termios.CREAD | termios.CLOCAL
buf[3] = 0                                   # lflag raw
buf[9] = baud; buf[10] = baud                # c_ispeed, c_ospeed (struct termios2: 4 flags, line, 19 cc, then speeds)
fcntl.ioctl(fd, TCSETS2, buf)
fcntl.ioctl(fd, TCGETS2, buf, True)
print("KD_UART tty %s set ispeed %d ospeed %d" % (tty, buf[9], buf[10]), flush=True)
open("/sys/class/gpio/gpio%d/value" % chip, "w").write("1")   # drive J2-1
time.sleep(0.5)
termios.tcflush(fd, termios.TCIFLUSH)
os.write(fd, tx)
print("KD_UART sent %s" % tx.hex(), flush=True)
got = b""; t0 = time.time()
while time.time() - t0 < secs:
    try:
        got += os.read(fd, 256)
    except BlockingIOError:
        time.sleep(0.01)
print("KD_UART got %s" % got.hex(), flush=True)
open("/sys/class/gpio/gpio%d/value" % chip, "w").write("0")   # release J2-1
os.close(fd)
