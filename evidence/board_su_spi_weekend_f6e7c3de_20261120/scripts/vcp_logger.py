# 주말 무인 시험 동안 NUCLEO-G474RE VCP(/dev/ttyACM0) 줄을 PC 시각과 함께 파일에 남기는 기록기 (usage: python3 vcp_logger.py <out> <hours>)
import os, sys, time, termios
out, hours = sys.argv[1], float(sys.argv[2])
fd = os.open("/dev/ttyACM0", os.O_RDONLY | os.O_NOCTTY)
a = termios.tcgetattr(fd); a[4] = a[5] = termios.B115200; a[3] &= ~(termios.ICANON | termios.ECHO); termios.tcsetattr(fd, termios.TCSANOW, a)
end = time.time() + hours * 3600; buf = b""
with open(out, "a") as f:
    while time.time() < end:
        buf += os.read(fd, 4096)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line.decode(errors="replace").strip())); f.flush()
