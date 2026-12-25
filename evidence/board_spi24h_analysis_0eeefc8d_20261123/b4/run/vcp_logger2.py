# NUCLEO-G474RE VCP 줄을 PC 시각과 함께 남기는 기록기, USB 재열거(ttyACM 번호 바뀜)와 끊김 뒤에도 by-id 경로로 다시 연다
import os, sys, time, termios
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
out, hours = sys.argv[1], float(sys.argv[2])
end = time.time() + hours * 3600


def note(f, msg):
    f.write("%s LOGGER %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)); f.flush()


with open(out, "a") as f:
    while time.time() < end:
        try:
            fd = os.open(DEV, os.O_RDONLY | os.O_NOCTTY)
        except OSError as e:
            note(f, "open failed: %s" % e); time.sleep(5); continue
        a = termios.tcgetattr(fd); a[4] = a[5] = termios.B115200
        a[3] &= ~(termios.ICANON | termios.ECHO); a[6][termios.VMIN] = 1; a[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, a)
        note(f, "opened %s" % os.path.realpath(DEV))
        buf = b""
        try:
            while time.time() < end:
                chunk = os.read(fd, 4096)
                if not chunk:          # EOF: device gone
                    raise OSError("EOF")
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line.decode(errors="replace").strip())); f.flush()
        except OSError as e:
            note(f, "lost device: %s" % e)
        finally:
            os.close(fd)
        time.sleep(2)
