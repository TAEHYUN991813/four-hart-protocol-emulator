# 보드의 리눅스가 자기 드라이버로 I2C1 버스의 같은 부품을 읽는 모음(at24, ina2xx 또는 ina2xx-adc, gpio-pca953x 의 regmap, i2c-dev)과 인터럽트 수로 리눅스가 버스를 썼는지 보는 함수
"""Python 3.6, root. Devices are found by their names and addresses, never by a fixed bus number."""
import ctypes
import fcntl
import glob
import itertools
import os
import re

I2C_RDWR, I2C_M_RD = 0x0707, 1
DEV = "/sys/bus/i2c/devices"


class Msg(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_uint8))]


class Rdwr(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(Msg)), ("nmsgs", ctypes.c_uint32)]


def text(path):
    with open(path) as f:
        return f.read().strip()


class Linux:
    def __init__(self):
        self.root, self.chan = None, {}
        names = dict((int(d.rsplit("-", 1)[1]), text(d + "/name")) for d in glob.glob(DEV + "/i2c-*"))
        for n, name in names.items():
            if "ff030000" in name:
                self.root = n
        for n, name in names.items():
            m = re.match(r"i2c-(\d+)-mux \(chan_id (\d+)\)", name)
            if m and int(m.group(1)) == self.root:
                self.chan[int(m.group(2))] = n
        if self.root is None or 0 not in self.chan or 3 not in self.chan:
            raise SystemExit("I2C1 (ff030000) or its switch channels not found: %r" % names)
        self.eeprom_path = "%s/%d-0054/eeprom" % (DEV, self.chan[0])
        p = glob.glob("%s/%d-0040/iio:device*/in_voltage1_raw" % (DEV, self.chan[3])) or glob.glob("%s/%d-0040/hwmon/hwmon*/in1_input" % (DEV, self.chan[3]))
        self.ina_path = p[0] if p else None    # the IIO driver gives the register (1.25 mV a step), the hwmon driver mV
        self.tca_path = "/sys/kernel/debug/regmap/%d-0020/registers" % self.root
        if not os.path.exists(self.eeprom_path) or not self.ina_path:
            raise SystemExit("no at24 device at 0x54 or no INA226 driver at 0x40")

    def describe(self):
        return "root i2c-%d, channels %s, eeprom %s (%s), ina %s, tca %s" % (
            self.root, " ".join("%d:i2c-%d" % c for c in sorted(self.chan.items())), self.eeprom_path, text(os.path.dirname(self.eeprom_path) + "/name"),
            self.ina_path, self.tca_path if os.path.exists(self.tca_path) else "i2c-dev")

    # -------------------------------------------------- one transfer through i2c-dev (the kernel's controller and switch drivers)
    def dev(self, bus, a7, wr=(), nrd=0):
        """Bytes read, or the errno as a negative number."""
        msgs, keep = [], []
        for flags, data in ((0, list(wr)), (I2C_M_RD, [0] * nrd)):
            if data:
                buf = (ctypes.c_uint8 * len(data))(*data)
                keep.append(buf)
                msgs.append(Msg(a7, flags, len(data), buf))
        arr = (Msg * len(msgs))(*msgs)
        fd = os.open("/dev/i2c-%d" % bus, os.O_RDWR)
        try:
            fcntl.ioctl(fd, I2C_RDWR, Rdwr(arr, len(msgs)))
        except OSError as e:
            return -e.errno
        finally:
            os.close(fd)
        return list(keep[-1]) if nrd else []

    # -------------------------------------------------- the parts
    def ina_mv(self):
        """Bus voltage in mV from the driver of the INA226, -1 if the driver gives an error. Leaves the switch on channel 3."""
        try:
            v = int(text(self.ina_path))
        except OSError:
            return -1
        return int(round(v * 1.25)) if self.ina_path.endswith("_raw") else v

    def ina_reg(self, reg):
        r = self.dev(self.chan[3], 0x40, [reg], 2)
        return r if isinstance(r, int) else r[0] << 8 | r[1]

    def eeprom(self):
        """The 1,024 bytes from the at24 driver, nothing if the driver gives an error."""
        try:
            with open(self.eeprom_path, "rb") as f:
                return f.read()
        except OSError:
            return b""

    def tca_in(self):
        """Input Port 0 and 1: the register map of the gpio-pca953x driver, or i2c-dev if there is no debugfs."""
        if os.path.exists(self.tca_path):
            r = dict(tuple(int(x, 16) for x in line.split(":")) for line in text(self.tca_path).splitlines()[:8] if re.match(r"^[0-9a-f]+: [0-9a-f]+$", line.strip()))
            if 0 in r and 1 in r:
                return [r[0], r[1]]
        return self.dev(self.root, 0x20, [0], 2)

    def absent(self, a7):
        return self.dev(self.root, a7, (), 1)

    def switch(self):
        r = self.dev(self.root, 0x74, (), 1)
        return r if isinstance(r, int) else r[0]

    def set_switch(self, value):
        """Only for the repair after a failed window: the value read at its start, never channel 2."""
        if value & 0x04:
            raise ValueError("channel 2 refused")
        return self.dev(self.root, 0x74, [value], 0)

    def irqs(self):
        """Interrupts of the I2C1 controller so far: no change means that Linux did not use the bus."""
        line = [x for x in text("/proc/interrupts").splitlines() if "cdns-i2c" in x or "ff030000.i2c" in x]
        n = [int(x) for x in itertools.takewhile(str.isdigit, line[0].split(":")[1].split())] if len(line) == 1 else []
        return sum(n) if n else None

    def currents(self):
        """VCCINT and 3.3 V current in mA (irps5401 driver, switch channel 2): only between two windows."""
        out = []
        for n in (0, 1):
            p = "/sys/class/hwmon/hwmon%d" % n
            out.append(int(text(p + "/curr2_input")) if "irps5401" in text(p + "/name") else -1)
        return out


def main():
    """Linux alone, nothing written: does this board have every reader that the test needs? One line, no EEPROM data."""
    x = Linux()
    ee, mv, tca, ident = x.eeprom(), x.ina_mv(), x.tca_in(), [x.ina_reg(0xFE), x.ina_reg(0xFF)]
    empty, sw, irq = x.absent(0x21), x.switch(), x.irqs()
    ok = len(ee) == 1024 and mv > 1000 and ident[0] == 0x5449 and isinstance(tca, list) and isinstance(empty, int) and sw == 0x08 and irq is not None
    print("LINUX_PARTS %s %s; EEPROM %d bytes, %d not 0xff; INA226 id %s, %d mV; TCA6416A %s; empty address %s; switch %s; interrupts %s" % (
        "OK" if ok else "NOT_OK", x.describe(), len(ee), sum(b != 0xFF for b in ee), ident, mv, tca, empty, sw, irq))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
