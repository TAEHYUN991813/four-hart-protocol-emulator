# USB 시험 폴더에서 회차마다 펌웨어 시작부터 새 장치까지의 시간과 sysfs 장치 번호 대조를 뽑는 읽기 전용 도구
import re, sys, os, datetime as dt
L = sys.argv[1] + "/03_logs/"
for k in range(1, 6):
    if not os.path.exists(L + f"run_{k}.kernel.txt"): continue
    b, n, s = (open(L + f"run_{k}.{x}.txt").read() for x in ("board", "kernel", "sysfs"))
    t0 = float(re.search(r"([\d.]+) START", b).group(1))
    m = re.search(r"(\d\d):(\d\d):([\d.]+) .*new full-speed USB device number (\d+)", n)
    if not m: print(k, "no new device"); continue
    d = dt.datetime.fromtimestamp(t0); t = d.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0).timestamp() + float(m[3])
    y = re.search(r"NUMBER (\d+) SPEED (\S*)", s); drv = re.search(r"DRIVER (\S+)", s)
    print(f"run {k}: START {d:%H:%M:%S}, new device {m[4]} after {t-t0:.2f} s; sysfs number {y and y[1]} speed {y and y[2]} driver {drv and drv[1]} -> {'SAME device' if y and y[1]==m[4] else 'OTHER device'}")
