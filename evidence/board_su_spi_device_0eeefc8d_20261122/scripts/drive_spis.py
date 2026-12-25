# 칩 SPI device 시험 구동기: ZCU104 의 su_spi_slave_run.py 출력에서 ARMED 를 볼 때마다 G474 VCP 로 '1'(9 MHz) 또는 '2'(18 MHz)를 보낸다
# usage: python3 drive_spis.py <key early|std> <char 1|2> <repeat> <log>
import os, subprocess, sys, time
key, ch, rep, log = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
DEV = "/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_003A00503233511739363634-if02"
cmd = ["env", "-u", "LD_LIBRARY_PATH", "ssh", "-o", "BatchMode=yes", "xilinx@<private address>",
       "cd ~/pe_spis && sudo python3 su_spi_slave_run.py images_su_spi_slave.json %s --repeat %d --wait 5" % (key, rep)]
fd = os.open(DEV, os.O_WRONLY | os.O_NOCTTY)
with open(log, "a") as f:
    f.write("PC %s start key %s char %s repeat %d\n" % (time.strftime("%F %T"), key, ch, rep)); f.flush()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        f.write(line); f.flush(); print(line, end="", flush=True)
        if "ARMED" in line:
            time.sleep(0.3)
            os.write(fd, ch.encode())
            f.write("PC %s sent %r\n" % (time.strftime("%T"), ch)); f.flush()
    f.write("PC %s end rc %s\n" % (time.strftime("%F %T"), p.wait()))
os.close(fd)
