# i2c1_linux.py 를 가짜 sysfs·debugfs·/dev 로 돌려 보는 마른 시험(보드 없이 이름 찾기, 레지스터 읽기, 인터럽트 셈, i2c-dev 구조체 크기)
"""usage: t_linux.py            LINUX_DRY_TEST PASS"""
import builtins, ctypes, os, sys, tempfile, types
sys.dont_write_bytecode = True
TMP = tempfile.TemporaryDirectory(); ROOT = TMP.name; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
def w(p, s, mode="w"):
    p = ROOT + p; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, mode).write(s)
D = "/sys/bus/i2c/devices"
w(D + "/i2c-0/name", "Cadence I2C at ff030000\n")
for c in range(8): w(D + "/i2c-%d/name" % (c + 1), "i2c-0-mux (chan_id %d)\n" % c)
w(D + "/i2c-20/name", "ZynqMP DP AUX\n")
w(D + "/1-0054/name", "24c08\n"); w(D + "/1-0054/eeprom", bytes(range(256)) * 4, "wb")
w(D + "/4-0040/hwmon/hwmon2/in1_input", "12011\n")
w("/sys/kernel/debug/regmap/0-0020/registers", "".join("%02x: %02x\n" % (i, v) for i, v in enumerate([0xCF, 0xFF, 0xFF, 0xFF, 0, 0, 0xFF, 0xFF])))
w("/proc/interrupts", "           CPU0       CPU1       CPU2       CPU3\n 15:       2011          3          0          1     GICv2  50 Level     cdns-i2c\n 17:   99    0  0  0     GICv2  53 Level     xuartps\n")
for n, name in ((0, "irps5401"), (1, "irps5401"), (2, "ina226")): w("/sys/class/hwmon/hwmon%d/name" % n, name + "\n"); w("/sys/class/hwmon/hwmon%d/curr2_input" % n, "%d\n" % (2900 + n))
ro, rg, re_ = builtins.open, __import__("glob").glob, os.path.exists
import i2c1_linux as L, glob
fix = lambda p: ROOT + p if isinstance(p, str) and p.startswith(("/sys", "/proc")) else p
L.open = lambda p, *a: ro(fix(p), *a)
L.glob = types.SimpleNamespace(glob=lambda p: [x[len(ROOT):] for x in rg(fix(p))])
L.os = types.SimpleNamespace(path=types.SimpleNamespace(exists=lambda p: re_(fix(p)), dirname=os.path.dirname), open=lambda p, f: calls.append(p) or 99, close=lambda f: None, O_RDWR=2)
calls, sent = [], []
def ioctl(fd, req, arg):
    m = [(arg.msgs[i].addr, arg.msgs[i].flags, arg.msgs[i].len, [arg.msgs[i].buf[k] for k in range(arg.msgs[i].len)]) for i in range(arg.nmsgs)]
    sent.append((calls[-1], req, m))
    if m[0][0] == 0x21: raise OSError(6, "No such device or address")
    if m[-1][1] == 1:
        for k in range(m[-1][2]): arg.msgs[arg.nmsgs - 1].buf[k] = 0x54 + k
    return arg.nmsgs
L.fcntl = types.SimpleNamespace(ioctl=ioctl)
x = L.Linux(); assert x.ina_path.endswith("hwmon2/in1_input")
w(D + "/4-0040/iio:device1/in_voltage1_raw", "9609\n"); y = L.Linux(); assert y.ina_path.endswith("iio:device1/in_voltage1_raw") and y.ina_mv() == 12011
print(y.describe())
print("sizes", ctypes.sizeof(L.Msg), ctypes.sizeof(L.Rdwr), "(kernel, 64 bit: 16 16)")
assert (ctypes.sizeof(L.Msg), ctypes.sizeof(L.Rdwr)) == (16, 16)
assert x.ina_mv() == 12011 and len(x.eeprom()) == 1024 and x.tca_in() == [0xCF, 0xFF] and x.irqs() == 2015 and x.currents() == [2900, 2901]
assert x.ina_reg(0xFE) == 0x5455 and x.absent(0x21) == -6 and x.switch() == 0x54 and x.set_switch(8) == []
for s in sent: print(s)
assert sent == [("/dev/i2c-4", 0x707, [(0x40, 0, 1, [0xFE]), (0x40, 1, 2, [0, 0])]), ("/dev/i2c-0", 0x707, [(0x21, 1, 1, [0])]), ("/dev/i2c-0", 0x707, [(0x74, 1, 1, [0])]), ("/dev/i2c-0", 0x707, [(0x74, 0, 1, [8])])]
try: x.set_switch(4); raise SystemExit("channel 2 was accepted")
except ValueError as e: print("refused:", e)
os.remove(ROOT + "/sys/kernel/debug/regmap/0-0020/registers"); assert x.tca_in() == [0x54, 0x55]; print("without debugfs:", sent[-1])
sent[:] = []; L.Linux.absent = lambda self, a: -6; L.Linux.ina_reg = lambda self, r: {0xFE: 0x5449, 0xFF: 0x2260}[r]; L.Linux.switch = lambda self: 8
assert L.main() == 0
print("LINUX_DRY_TEST PASS")
