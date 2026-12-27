# 공유 선 네 가닥을 누가 구동할 수 있는지 정적 검사: 호스트 이미지의 devicetree 와 .config, 칩 프로그램의 핀 명령을 보고, 보드에서 읽어 견줄 레지스터 값(expected_pins.json)을 만드는 스크립트
"""usage: python3 -B check_pins.py [--check]  prints the table and PINS_CHECK PASS or FAIL, writes expected_pins.json beside this file;
--check writes nothing and fails if the file is not what the images give
Shared lines (sources in notes_C.md): S0 J87-2 MOSI: PA7, PA9; S1 J87-8 MISO: PA6, PA8, PA10; S2 J55-8 SCK: PA5, PA15; S3 J87-4 CS: PA4, PB3.
Microcontroller: a pin is set up only by a node that is "okay", has pinctrl-0 and whose driver is built (.config); a node of a kind that is not in
the table KIND below is an error, not a guess. All host images have to give the same pins.
Chip: every instruction of the programs is either in the list that cannot change a pin, or names a pin, and that pin has to be MISO (P1).
One exception: the meter (sd_card1_meter.pe) drives P7, its mark for the logic analyser of the FPGA. P7 leads to no wire of the board: the source of the
bit (zcu104_demo_top.v) uses only the chip's outputs 0 to 3 one by one, which is looked up here; the others go into the model of open pads and into the analyser."""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGES = os.path.join(os.path.dirname(HERE), "host", "images")
NODMA = os.path.join(HERE, "host_nodma", "images")
KIND = {"st,stm32-spi": "SPI_STM32", "st,stm32-spi-fifo": "SPI_STM32", "st,stm32-usart": "UART_STM32", "st,stm32-uart": "UART_STM32", "st,stm32-lpuart": "UART_STM32",
        "st,stm32-dac": "DAC", "st,stm32-pwm": "PWM", "st,stm32-i2c-v2": "I2C", "st,stm32-fdcan": "CAN", "st,stm32-adc": "ADC"}
SHARED = {"PA4": "S3 CS", "PB3": "S3 CS", "PA5": "S2 SCK", "PA15": "S2 SCK", "PA7": "S0 MOSI", "PA9": "S0 MOSI", "PA6": "S1 MISO", "PA8": "S1 MISO", "PA10": "S1 MISO"}
WANT = {"PA4": "output of the SPI driver (chip select), high", "PA5": "AF5 SPI1 SCK", "PA6": "AF5 SPI1 MISO (input of a master)", "PA7": "AF5 SPI1 MOSI",
        "PA15": "AF6 SPI3 NSS (input while SPI3 is off)", "PA8": "analog", "PA9": "analog", "PA10": "analog", "PB3": "AF0 after reset: JTDO, floating without trace"}
QUIET = set("ldi st ld jmp jz jnz jc jnc waitp waitp2 waite waite.to cmpi cmp addi add adc sub sbc test djnz mov shl shr rrc and or xor crc crcset crcpoly crcgh crcgl"
            " ldx stx txp rxp evs evc pelper pelsel jtab call ret tset nop shin rlc cpc tgeth tgetl waitp2.to waitp2.to.frz waitp.to tpre".split())
MARK = "sd_card1_meter.pe"                                  # the only program that may drive P_MARK, and P_MARK has to be P7
TOP = "<work>/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/source_scratch/zcu104_demo/rtl/zcu104_demo_top.v"
PIN = {"high": 0, "low": 0, "rel": 0, "shout": 1, "plaunch": 0, "plaunchr": 0}                       # number of the operand that names the pin
bad = []


def nodes(text):
    """Every node of the generated devicetree as (name, own properties). One line of this file is one property, one opening or one closing."""
    out, stack = [], []
    for line in re.sub(r"/\*.*?\*/", "", text, flags=re.S).splitlines():
        line = line.strip()
        m = re.match(r"(?:(\w+): )*([\w,.+@/-]+) \{$", line)
        if m:
            stack.append({"_name": m[2], "_up": stack[-1].get("compatible") or stack[-1].get("_more", "") if stack else ""})
        elif line == "};":
            out.append(stack.pop())
        elif stack:
            m = re.match(r"([\w,#.-]+)(?: = (.*?))?;$", line)
            if m:
                stack[-1][m[1]] = m[2] or ""
            elif line and not line.startswith("}"):
                stack[-1]["_more"] = stack[-1].get("_more", "") + line
    return out


def pins_of(folder):
    """{pin: (mode, AF, what)} that the built drivers set up at boot."""
    text = open(os.path.join(folder, "zephyr.dts")).read()
    conf = open(os.path.join(folder, ".config")).read()
    all_nodes = nodes(text)
    mux = {n["_name"]: int(re.search(r"0x[0-9a-f]+", n["pinmux"])[0], 16) for n in all_nodes if "pinmux" in n}
    pins, idle = {}, []
    for n in all_nodes:
        if "pinctrl-0" not in n or n.get("status") != '"okay"':
            continue
        first = re.search(r'"([^"]+)"', n.get("compatible") or n.get("_more") or n["_up"])          # adc1 has only the kind of the node above it
        kind = KIND.get(first[1]) if first else None
        if kind is None:
            bad.append("%s: node %s of a kind that this script does not know" % (os.path.basename(folder), n["_name"]))
            continue
        names = re.findall(r"&(\w+)", n["pinctrl-0"])
        if "CONFIG_%s=y" % kind not in conf.splitlines():
            if "# CONFIG_%s is not set" % kind not in conf.splitlines():
                bad.append("CONFIG_%s is neither on nor off" % kind)
            idle.append("%s (%s)" % (n["_name"], " ".join(names)))
            continue
        for k in names:
            v = mux[k]
            pin = "P%s%d" % ("ABCDEFG"[v >> 9], v >> 5 & 15)
            if v & 31 > 15:
                bad.append("%s: pin function %d" % (k, v & 31))
            pins[pin] = (2, v & 15, "%s %s" % (n["_name"], k))
        if "cs-gpios" in n:
            m = re.fullmatch(r"< &gpio(\w) 0x([0-9a-f]+) 0x1 >", n["cs-gpios"])            # flag 1: active low
            if not m:
                bad.append("chip select of %s: %s" % (n["_name"], n["cs-gpios"]))
            else:
                pins["P%s%d" % (m[1].upper(), int(m[2], 16))] = (1, 0, n["_name"] + " chip select")
    return pins, idle


def main():
    first = None
    for folder in sorted(glob.glob(os.path.join(IMAGES, "max_*"))) + sorted(glob.glob(os.path.join(NODMA, "nodma_*")) + glob.glob(os.path.join(NODMA, "paced_*"))):
        pins, idle = pins_of(folder)
        if first is None:
            first = pins
            print("built drivers set up: " + ", ".join("%s mode %d AF%d (%s)" % ((p,) + pins[p]) for p in sorted(pins)))
            print("\"okay\" in the devicetree, driver not built: " + ", ".join(idle))
        elif pins != first:
            bad.append("%s: other pins than the first image" % os.path.basename(folder))
        print("image %s: %d pins" % (os.path.basename(folder), len(pins)))
    if first is None:
        bad.append("no host image in " + IMAGES)
        first = {}
    reset = {"A": 0xABFFFFFF, "B": 0xFFFFFEBF}                       # MODER after reset, RM0440 GPIOx_MODER
    mode, af = dict(reset), {"A": 0, "B": 0}
    for p, (m, f, _) in first.items():
        if p[1] in mode:
            k = int(p[2:])
            mode[p[1]] = mode[p[1]] & ~(3 << 2 * k) | m << 2 * k
            af[p[1]] |= f << 4 * k
    want = {"PA4": (1, 0), "PA5": (2, 5), "PA6": (2, 5), "PA7": (2, 5), "PA15": (2, 6), "PA8": (3, 0), "PA9": (3, 0), "PA10": (3, 0), "PB3": (2, 0)}
    for p, s in SHARED.items():
        k = int(p[2:])
        have = (mode[p[1]] >> 2 * k & 3, af[p[1]] >> 4 * k & 15)
        print("%-5s %-8s mode %d AF%d  %s" % (p, s, have[0], have[1], WANT[p] if have == want[p] else "NOT AS EXPECTED"))
        if have != want[p]:
            bad.append("%s is %s" % (p, have))
    mask = lambda port, width: sum((1 << width) - 1 << width * int(p[2:]) for p in list(SHARED) + ["PA13", "PA14", "PB5"] if p[1] == port)
    lo, hi = 0xFFFFFFFF, 32
    regs = [["GPIOA_MODER", 0x48000000, mask("A", 2), mode["A"]], ["GPIOA_AFRL", 0x48000020, mask("A", 4) & lo, af["A"] & lo], ["GPIOA_AFRH", 0x48000024, 0xF0000000, af["A"] >> hi],
            ["GPIOA_ODR", 0x48000014, 1 << 4, 1 << 4], ["GPIOB_MODER", 0x48000400, mask("B", 2), mode["B"]],
            ["SPI2_CR1", 0x40003800, 1 << 6, 0], ["SPI3_CR1", 0x40003C00, 1 << 6, 0], ["SPI3_CR2", 0x40003C04, 1 << 2, 0], ["DBGMCU_CR", 0xE0042004, 1 << 5, 0]]
    regs = [[n, "0x%08x" % a, "0x%08x" % m, "0x%08x" % (v & m)] for n, a, m, v in regs]
    out = os.path.join(HERE, "expected_pins.json")
    if sys.argv[1:] == ["--check"]:
        if not os.path.exists(out) or json.load(open(out)) != regs:
            bad.append("expected_pins.json is not what the images give")
    else:
        json.dump(regs, open(out, "w"), indent=1)
    for path in sorted(glob.glob(os.path.join(HERE, "fw", "*.pe"))):
        seen = {}
        for k, line in enumerate(open(path, encoding="utf8"), 1):
            w = re.sub(r"^\s*\w+:", "", line.split(";")[0]).split(None, 1)
            if not w or w[0].startswith("."):
                continue
            if w[0] in PIN:
                pin = w[1].split(",")[PIN[w[0]]].strip()
                seen[w[0] + " " + pin] = seen.get(w[0] + " " + pin, 0) + 1
                if pin != "MISO" and not (pin == "P_MARK" and os.path.basename(path) == MARK):
                    bad.append("%s:%d drives %s" % (os.path.basename(path), k, pin))
            elif w[0] not in QUIET:
                bad.append("%s:%d instruction %s is not in the list" % (os.path.basename(path), k, w[0]))
        text = open(path, encoding="utf8").read()
        if any("MISO" in x for x in seen) and not re.search(r"^\.equ MISO, 1\b", text, re.M):
            bad.append("%s: MISO is not P1" % os.path.basename(path))
        if any("P_MARK" in x for x in seen):
            used = sorted(set(re.findall(r"uio_o(?:ut|e)\[(\w+)\]", re.sub(r"//.*", "", open(TOP, encoding="utf8").read()))))
            print("the bit's top level uses the chip's outputs %s one by one" % ", ".join(used))
            if not re.search(r"^\.equ P_MARK, 7\b", text, re.M) or used != ["0", "1", "2", "3"]:
                bad.append("%s: the mark is not P7, or P7 leads to a wire" % os.path.basename(path))
        print("chip %s: %s" % (os.path.basename(path), ", ".join("%s x%d" % x for x in sorted(seen.items())) or "no instruction that changes a pin"))
    print("\n".join("PINS_BAD " + b for b in bad) + ("\n" if bad else "") + "PINS_CHECK " + ("FAIL" if bad else "PASS"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
