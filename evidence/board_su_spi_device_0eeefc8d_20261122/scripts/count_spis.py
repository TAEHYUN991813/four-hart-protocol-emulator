# 칩 SPI device 보드 시험의 묶음별 로그와 G474 VCP 기록에서 칩이 받은 MOSI 와 G474 가 받은 MISO 의 맞은 수를 세어 counts.txt 를 출력하는 도구
import os, re, sys
E = sys.argv[1]
L = lambda f: open(os.path.join(E, "logs", f), errors="replace").read().splitlines()
WANT_MISO = " ".join("%02x" % b for b in b"SU SPI device: PE chip to G474..")
vcp = [l for l in L("vcp_spis.txt") if "MASTER" in l]
SETS = [("board_spis_9mhz_early.txt", "very high"), ("board_spis_9mhz_early_50.txt", "very high"),
        ("board_spis_18mhz_early.txt", "very high"), ("board_spis_9mhz_std.txt", "very high"),
        ("board_spis_ila.txt", "very high"), ("board_spis_9mhz_early_med.txt", "medium"),
        ("board_spis_18mhz_early_med.txt", "medium"), ("board_spis_9mhz_std_med.txt", "medium"),
        ("board_spis_9mhz_early_med200.txt", "medium")]
tot = {}
used = 0
for f, speed in SETS:
    lines = L(f)
    start = re.search(r"start key (\w+) char (\d) repeat (\d+)", lines[0])
    key, ch, rep = start.group(1), start.group(2), int(start.group(3))
    t0 = lines[0].split()[2]; t1 = [l for l in lines if " end rc " in l][0].split()[2]
    runs = [l for l in lines if "halted MOSI" in l or "NOT HALTED" in l]
    mosi = sum(l.endswith(" OK") for l in runs)
    halted = sum("NOT HALTED" not in l for l in runs)
    mhz = "9" if ch == "1" else "18"
    v = [l for l in vcp if t0 <= l[11:19] <= t1 and f"MASTER {mhz} MHz" in l]
    used += len(v)
    miso = sum(l.split("MISO: ")[1].strip() == WANT_MISO for l in v)
    name = f"{speed}, {mhz} MHz, {'early' if key == 'early' else 'std'}"
    a = tot.setdefault(name, [0, 0, 0, 0])
    a[0] += len(runs); a[1] += mosi; a[2] += miso; a[3] += halted
    print(f"{f}: {name}: runs {len(runs)} (repeat {rep}), halted {halted}, MOSI right {mosi}, G474 lines {len(v)}, MISO right {miso}")
print("G474 MASTER lines:", len(vcp), "matched to the runs:", used)
for name, (n, mo, mi, h) in tot.items():
    print(f"TOTAL {name}: runs {n}, halted {h}, MOSI right {mo}, MISO right {mi}")
