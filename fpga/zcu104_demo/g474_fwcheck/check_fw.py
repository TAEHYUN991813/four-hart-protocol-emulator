#!/usr/bin/env python3
# G474 bin 세 가지(spidev master, Microwire master, inject slave)를 fw_emu 로 실행해 핀 AF, CS 극성, SPI 모드, EXTI/CRC 설정과 프레임 판정을 시뮬 모델과 따로 검사하는 도구
"""usage: python3 check_fw.py spidev <g474_spidev.bin>
       python3 check_fw.py mw <g474_mw.bin> <mw_seq.json>
       python3 check_fw.py inject <g474_inject.bin> <inject_prediction_20261123.json>
       python3 check_fw.py smg <g474_smg.bin> <smg_prediction_20261123.json>
       python3 check_fw.py i2c <g474_i2c.bin> <i2c_prediction_20261123.json>
       python3 check_fw.py uart <g474_uart.bin> <uart_cases.json> <uart_prediction_20261123.json>

Each prints its checks and 'FWCHECK <kind> PASS' or 'FWCHECK <kind> FAIL' (exit 1).
  spidev: every SPI byte goes out with PA4 an output and LOW (the devices' CS is active low);
          SPI1 master, CPOL 0, CPHA 0, MSB first; PA5..PA7 AF5.
  mw:     every byte with PA4 an output and HIGH (Microwire CS is active high), PA4 low before
          it became an output, PA4 low between steps; the bytes are the steps' bytes in order;
          master mode 0, MSB first, BR of the sequence; PA6 pull-up.
  inject: SPI1 slave with hardware NSS (SSM 0), mode 0, MSB first, 8 bit, RXNE at 8 bits;
          PA4..PA7 AF5; EXTI line 5 rising; CRC unit polynomial 07h, 8 bit, initial 0, no
          reversal. Then the predicted frames are played (SCK rises by EXTI pending bit, MOSI
          bytes by RXNE after every 8 rises, CS by IDR bit 4); the printed frame lines must
          equal the prediction, and the second TX byte loaded before every status read must be
          the predicted status.
  smg:    for every case, after "M<d>": SPI1 slave, SSM 0, CPHA, CPOL and LSBFIRST of mode d;
          PA4..PA7 AF5; EXTI line 5 on both edges. The predicted frame is played in (SCK at
          the CPOL level in IDR bit 5, 128 edges by the EXTI pending bit, a MOSI byte by RXNE
          after every 16 edges); the frame line must give mode d, the CPOL level at the CS
          fall and rise, 128 edges and the MOSI bytes; the first 8 TX bytes of the frame must
          be the predicted MISO bytes.
  i2c:    PA8, PA9 AF4 open drain without pull, PA10 left analog; I2C2 clock on; own address
          42h enabled; SBC 1, PECEN 1, NOSTRETCH 0, PE 1. Every step's recorded bus
          transactions are played into the I2C2 target model of fw_emu (after 'R'); the ACK
          the firmware's settings give to every written byte and every byte it sends must be
          the recorded ones, and its transaction lines must match the bus record.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw_emu import G474, I2CTarget, Usart, decode_cr1, pin_af  # noqa: E402

OK = [True]


def say(good, text):
    OK[0] &= bool(good)
    print(("ok    " if good else "WRONG ") + text)


class Scenario:
    def __init__(self, uart=""):
        self.uart = list(uart)

    def uart_pending(self):
        return bool(self.uart)

    def uart_take(self):
        return ord(self.uart.pop(0)) if self.uart else 0

    def idr(self, g):
        return 0xFFFF

    def exti_pr(self, g):
        return 0

    def exti_clear(self, g, v):
        pass

    def slave_rx_ready(self, g):
        return False

    def slave_rx_take(self, g):
        return 0

    def master_byte(self, g, b, cs):
        return 0xFF

    def on_text(self, g):
        pass

    def done(self, g):
        return False


def last_cr1(g):
    return [v for n, v in g.writes if n == "SPI1_CR1"][-1]


def check_master_pins(g):
    moder, afrl = g.r(0x48000000), g.r(0x48000020)
    for pin, name in ((5, "SCK"), (6, "MISO"), (7, "MOSI")):
        m, af = pin_af(afrl, moder, pin)
        say(m == 2 and af == 5, "PA%d %s: mode %d AF%d (want alternate, AF5)" % (pin, name, m, af))
    m, _ = pin_af(afrl, moder, 4)
    say(m == 1, "PA4 CS: mode %d (want 1, output)" % m)


def spidev(binp):
    class S(Scenario):
        def done(self, g):
            return "SPIDEV sd END" in "".join(g.uart_out[-20:])
    g = G474(binp, S("wfs"))
    g.run(60_000_000)
    txt = "".join(g.uart_out)
    say("SPIDEV sd END" in txt, "ran w25q, fram, sd to 'SPIDEV sd END' (%d SPI bytes)" % len(g.spi_tx))
    check_master_pins(g)
    c = decode_cr1(last_cr1(g))
    say(c["MSTR"] == 1 and c["CPOL"] == 0 and c["CPHA"] == 0 and c["LSBFIRST"] == 0, "SPI1_CR1 %s" % c)
    high = [i for i, (_, lvl, mode, _) in enumerate(g.spi_tx) if lvl != 0 or mode != 1]
    # the SD start sends 80 clocks with CS high on purpose: 10 bytes FFh before CMD0
    sd_dummy = [i for i in high if g.spi_tx[i][0] == 0xFF]
    say(len(high) == len(sd_dummy) == 10, "CS (PA4) low at every SPI byte except the SD card's 10 bytes FFh of 80 clocks: %d bytes with CS high" % len(high))


def mw(binp, seqp):
    seq = json.load(open(seqp))

    class S(Scenario):
        def done(self, g):
            return "MW END" in "".join(g.uart_out[-10:])
    g = G474(binp, S("m"))
    g.run(20_000_000)
    txt = "".join(g.uart_out)
    lines = re.findall(r"MW \d+ \S+ [TP][^\r\n]*", txt)
    say("MW END" in txt and len(lines) == len(seq["steps"]), "ran to 'MW END', %d step lines (steps %d)" % (len(lines), len(seq["steps"])))
    check_master_pins(g)
    m6 = (g.r(0x4800000C) >> 12) & 3
    say(m6 == 1, "PA6 PUPDR %d (want 1, pull-up)" % m6)
    c = decode_cr1(last_cr1(g))
    say(c["MSTR"] == 1 and c["CPOL"] == 0 and c["CPHA"] == 0 and c["LSBFIRST"] == 0 and c["BR"] == seq["device"]["br"] and c["SSM"] == 1 and c["SSI"] == 1,
        "SPI1_CR1 %s (BR want %d)" % (c, seq["device"]["br"]))
    bad = [i for i, (_, lvl, mode, _) in enumerate(g.spi_tx) if lvl != 1 or mode != 1]
    say(not bad, "CS (PA4) output and HIGH at all %d SPI bytes" % len(g.spi_tx))
    want = [b for s in seq["steps"] for b in s["tx"]]
    say([b for b, _, _, _ in g.spi_tx] == want, "SPI bytes equal the steps' bytes in order (%d)" % len(want))
    # PA4 low before it became an output, and the BSRR order: set, reset per step
    odr4, first_out, order = 0, None, []
    for n, v in g.writes:
        if n == "GPIOA_BSRR":
            if v & (1 << 4):
                odr4 = 1; order.append("H")
            if v & (1 << 20):
                odr4 = 0; order.append("L")
        if n == "GPIOA_MODER" and first_out is None and (v >> 8) & 3 == 1:
            first_out = odr4
    say(first_out == 0 and order[0] == "L", "PA4 driven low before it became an output (level %s, first BSRR %s)" % (first_out, order[:1]))
    say("".join(order[1:]) == "HL" * len(seq["steps"]), "PA4 high then low once per step (%s...)" % "".join(order[1:9]))


def inject(binp, predp):
    pred = json.load(open(predp))["cases"]
    script = []                      # ("clear",) or ("frame", rises, bytes, case, k)
    for name, c in pred.items():
        script.append(("clear", name))
        for k, f in enumerate(c["frames"]):
            script.append(("frame", f["bits"], f["bytes"], name, k))
        script.append(("idle", name))

    class S(Scenario):
        def __init__(self):
            super().__init__()
            self.i, self.state, self.high_reads = 0, "high", 0
            self.rises = self.taken = self.used = 0
            self.pending = 0
            self.frame_tx = []           # (case, k, loaded TX bytes at the frame's start)
            self.waiting = None

        def cur(self):
            return script[self.i] if self.i < len(script) else None

        def advance(self, g):
            self.i += 1
            self.state, self.high_reads = "high", 0
            ev = self.cur()
            if ev and ev[0] == "clear":
                self.uart.append("C"); self.waiting = "INJ CLEARED"
            elif ev and ev[0] == "idle":
                self.waiting = "INJ IDLE"

        def on_text(self, g):
            if self.waiting and "".join(g.uart_out).endswith(self.waiting) and self.cur():
                self.waiting = None
                self.advance(g)

        def idr(self, g):
            ev = self.cur()
            if ev is None or ev[0] != "frame" or self.waiting:
                return 0xFFFF
            if self.state == "high":
                self.high_reads += 1
                if self.high_reads < 3:
                    return 0xFFFF
                self.state, self.rises, self.taken, self.used, self.pending = "low", 0, 0, 0, 0
                self.frame_tx.append((ev[3], ev[4], [b for b, _, _, _ in g.spi_tx[-4:]]))
                return 0xFFEF
            if self.rises < ev[1] or self.pending or self.taken < len(ev[2]):
                return 0xFFEF
            self.advance(g)
            return 0xFFFF

        def exti_pr(self, g):
            ev = self.cur()
            if self.state == "low" and not self.pending and self.rises < ev[1] and self.taken * 8 >= self.rises - 7 - 0:
                # the next rise comes once the byte before it was read (the slave's RX FIFO is not modelled deeper)
                if self.rises < (self.taken + 1) * 8 or self.rises >= len(ev[2]) * 8:
                    self.rises += 1; self.pending = 1
            return self.pending << 5

        def exti_clear(self, g, v):
            if v & (1 << 5):
                self.pending = 0

        def slave_rx_ready(self, g):
            ev = self.cur()
            return self.state == "low" and self.taken < len(ev[2]) and self.rises >= (self.taken + 1) * 8

        def slave_rx_take(self, g):
            ev = self.cur()
            b = ev[2][self.taken]; self.taken += 1
            return b

        def master_byte(self, g, b, cs):
            return None

        def done(self, g):
            return self.i >= len(script)

    sc = S()
    sc.i = -1
    g = G474(binp, sc)
    sc.advance(g)
    g.run(400_000_000)
    txt = "".join(g.uart_out)
    say(sc.i >= len(script), "played %d events of %d (cases %s)" % (sc.i, len(script), list(pred)))
    moder, afrl = g.r(0x48000000), g.r(0x48000020)
    for pin, name in ((4, "NSS"), (5, "SCK"), (6, "MISO"), (7, "MOSI")):
        m, af = pin_af(afrl, moder, pin)
        say(m == 2 and af == 5, "PA%d SPI1_%s: mode %d AF%d (want alternate, AF5)" % (pin, name, m, af))
    c = decode_cr1(last_cr1(g))
    say(c["MSTR"] == 0 and c["SSM"] == 0 and c["CPOL"] == 0 and c["CPHA"] == 0 and c["LSBFIRST"] == 0 and c["SPE"] == 1, "SPI1_CR1 %s" % c)
    cr2 = [v for n, v in g.writes if n == "SPI1_CR2"][-1]
    say((cr2 >> 8) & 15 == 7 and (cr2 >> 12) & 1 == 1, "SPI1_CR2 %04x: 8-bit data, FRXTH" % cr2)
    say(g.r(0x40010408) & (1 << 5) and g.r(0x40010400) & (1 << 5), "EXTI line 5: rising %d, unmasked %d" % (g.r(0x40010408) >> 5 & 1, g.r(0x40010400) >> 5 & 1))
    pol = [v for n, v in g.writes if n == "CRC_POL"]; ini = [v for n, v in g.writes if n == "CRC_INIT"]; ccr = [v for n, v in g.writes if n == "CRC_CR"]
    say(pol and set(pol) == {7} and set(ini) == {0} and all((v >> 3) & 3 == 2 and (v >> 5) & 7 == 0 for v in ccr),
        "CRC unit: POL %s, INIT %s, CR %s (POLYSIZE 8 bit, no REV)" % (sorted(set(pol)), sorted(set(ini)), sorted(set(ccr))))
    # frame lines per case, split by "INJ CLEARED"
    parts = txt.split("INJ CLEARED")[1:]
    for (name, c), part in zip(pred.items(), parts):
        got = [(m[0], int(m[1]), [int(x, 16) for x in m[2].split()], int(m[3]))
               for m in re.findall(r"INJ FRAME \d+ (data|status) bits (\d+) bytes((?: [0-9a-f]{2})*) status (\d+)", part)]
        want = [(f["kind"], f["bits"], f["bytes"] if f["kind"] == "data" else f["bytes"][:f["bits"] // 8], f.get("status", f.get("sent"))) for f in c["frames"]]
        want = [(k, b, by, s) for k, b, by, s in want]
        say(got == want, "%s: G474 frame lines %s" % (name, [(k, b, s) for k, b, _, s in got]))
        if got != want:
            print("      predicted %s" % [(k, b, s) for k, b, _, s in want])
    for name, k, tx in sc.frame_tx:
        f = pred[name]["frames"][k]
        if f["kind"] == "status":
            say(len(tx) == 4 and tx[1] == f["sent"], "%s frame %d (status read): TX loaded %s, second byte want %d" % (name, k, tx, f["sent"]))


def smg(binp, predp):
    pred = json.load(open(predp))["cases"]
    names = list(pred)

    class S(Scenario):
        def __init__(self):
            super().__init__()
            self.ci, self.state, self.edges, self.taken, self.pending, self.highs = 0, "mode", 0, 0, 0, 0
            self.cr1_at, self.tx_at = {}, {}
            self.uart = list("M%d" % pred[names[0]]["mode"])

        def case(self):
            return pred[names[self.ci]] if self.ci < len(names) else None

        def on_text(self, g):
            t = "".join(g.uart_out)
            c = self.case()
            if c is None:
                return
            if self.state == "mode" and t.endswith("SMG MODE %d\r\n" % c["mode"]):
                self.state, self.highs = "wait", 0
                self.cr1_at[names[self.ci]] = [v for n, v in g.writes if n == "SPI1_CR1"][-1]
            elif self.state == "done" and t.endswith("\r\n") and "SMG IDLE" in t.rsplit("\r\n", 2)[-2]:
                self.ci += 1
                if self.case() is not None:
                    self.state = "mode"
                    self.uart += list("M%d" % self.case()["mode"])
                else:
                    self.state = "end"

        def idr(self, g):
            c = self.case()
            if c is None:
                return 0xFFFF
            cpol = (c["mode"] >> 1) & 1
            sck = cpol << 5
            if self.state == "wait":
                self.highs += 1
                if self.highs < 3:
                    return 0xFFDF | sck
                self.state, self.edges, self.taken, self.pending = "low", 0, 0, 0
                self.tx0 = len(g.spi_tx) - 4
                return 0xFFCF | sck
            if self.state == "low":
                if self.edges < 128 or self.pending or self.taken < 8:
                    return 0xFFCF | sck
                self.tx_at[names[self.ci]] = [b for b, _, _, _ in g.spi_tx[self.tx0:self.tx0 + 8]]
                self.state = "done"
            return 0xFFDF | sck

        def exti_pr(self, g):
            if self.state == "low" and not self.pending and self.edges < 128 and self.edges < (self.taken + 1) * 16:
                self.edges += 1; self.pending = 1
            return self.pending << 5

        def exti_clear(self, g, v):
            if v & (1 << 5):
                self.pending = 0

        def slave_rx_ready(self, g):
            return self.state == "low" and self.taken < 8 and self.edges >= (self.taken + 1) * 16

        def slave_rx_take(self, g):
            b = self.case()["slave_frames"][0][self.taken]; self.taken += 1
            return b

        def master_byte(self, g, b, cs):
            return None

        def done(self, g):
            return self.state == "end"

    sc = S()
    g = G474(binp, sc)
    g.run(400_000_000)
    txt = "".join(g.uart_out)
    say(sc.state == "end", "played %d cases of %d" % (sc.ci, len(names)))
    moder, afrl = g.r(0x48000000), g.r(0x48000020)
    for pin, name in ((4, "NSS"), (5, "SCK"), (6, "MISO"), (7, "MOSI")):
        m, af = pin_af(afrl, moder, pin)
        say(m == 2 and af == 5, "PA%d SPI1_%s: mode %d AF%d (want alternate, AF5)" % (pin, name, m, af))
    say(g.r(0x40010408) >> 5 & 1 and g.r(0x4001040C) >> 5 & 1 and g.r(0x40010400) >> 5 & 1, "EXTI line 5 rising, falling, unmasked")
    for name in names:
        c = pred[name]; m = c["mode"]
        cr = decode_cr1(sc.cr1_at.get(name, 0xFFFF))
        say(cr["MSTR"] == 0 and cr["SSM"] == 0 and cr["CPHA"] == m & 1 and cr["CPOL"] == (m >> 1) & 1 and cr["LSBFIRST"] == (m >> 2) & 1 and cr["SPE"] == 1,
            "%s: SPI1_CR1 %s" % (name, cr))
        mm = re.search(r"SMG FRAME 0 mode (\d+) idle_fall (\d) idle_rise (\d) edges (\d+) rx:((?: [0-9a-f]{2})*)\r\nSMG IDLE 1", txt.split("SMG MODE %d" % m, 1)[1] if "SMG MODE %d" % m in txt else "")
        want = (m, (m >> 1) & 1, (m >> 1) & 1, 128, c["slave_frames"][0])
        got = (int(mm[1]), int(mm[2]), int(mm[3]), int(mm[4]), [int(x, 16) for x in mm[5].split()]) if mm else None
        say(got == want, "%s: frame line %s (want %s)" % (name, got, want))
        say(sc.tx_at.get(name) == c["reply"], "%s: MISO bytes loaded %s (the chip's predicted reply %s)" % (
            name, " ".join("%02x" % x for x in sc.tx_at.get(name, [])), " ".join("%02x" % x for x in c["reply"])))


def i2c_expect(txns, addr=0x42, bad_cmd=0xF0):
    out = []
    for t in txns:
        if not t or t[0] == "Sr" or t[0][0] >> 1 != addr or t[0][1] != "A":
            continue
        w, r, sr, nackf, k = [], [], 0, 0, 1
        while k < len(t) and t[k] != "Sr":
            w.append(t[k][0]); k += 1
        if k < len(t):
            sr = 1
            rd = t[k + 2:]
            r = [x[0] for x in rd]
            nackf = int(bool(rd) and rd[-1][1] == "N")
            if not (w and w[0] == bad_cmd):
                r = r[:-1]                         # the hardware PEC is not a TXDR byte
        pecerr = int(not sr and len(w) == 4 and t[4][1] == "N")
        out.append((w, sr, r, pecerr, nackf))
    return out


def i2c(binp, predp):
    pred = json.load(open(predp))["steps"]

    class S(Scenario):
        def __init__(self):
            super().__init__()
            self.i2c = I2CTarget()
            self.k, self.state = 0, "reset"
            self.uart = ["R"]
            self.texts = []

        def on_text(self, g):
            t = "".join(g.uart_out)
            if self.state == "reset" and t.endswith("I2C READY\r\n"):
                st = pred[self.k]
                self.i2c.add(st["wire"])
                self.want = i2c_expect(st["wire"])
                self.state = "play"
                self.mark = len(t)
            elif self.state == "wait" and t.endswith("\r\n") and "I2C IDLE" in t.rsplit("\r\n", 2)[-2]:
                self.texts.append(t[self.mark:])
                self.next_step()

        def next_step(self):
            self.k += 1
            if self.k < len(pred):
                self.state = "reset"; self.uart.append("R")
            else:
                self.state = "end"

        def done(self, g):
            if self.state == "play" and self.i2c.idle() and self.i2c.hold <= -1000:
                if self.want:
                    self.state = "wait"
                else:
                    self.texts.append("")
                    self.next_step()
            if self.state == "play":
                self.i2c.step(g)        # keep the model moving while the firmware polls other things
            return self.state == "end"

    sc = S()
    g = G474(binp, sc)
    sc_i2c = sc.i2c
    g.i2c = sc_i2c
    g.run(6_000_000_000)             # each step ends with the firmware's 20 ms idle count (2 M loops)
    say(sc.state == "end", "played %d steps of %d" % (sc.k, len(pred)))
    moder, afrh = g.r(0x48000000), g.r(0x48000024)
    for pin, name in ((8, "SDA"), (9, "SCL")):
        m, af = (moder >> (2 * pin)) & 3, (afrh >> (4 * (pin - 8))) & 15
        od, pu = (g.r(0x48000004) >> pin) & 1, (g.r(0x4800000C) >> (2 * pin)) & 3
        say(m == 2 and af == 4 and od == 1 and pu == 0, "PA%d I2C2_%s: mode %d AF%d open drain %d pull %d (want 2, 4, 1, 0)" % (pin, name, m, af, od, pu))
    m10 = (moder >> 20) & 3
    say(m10 == 3, "PA10 mode %d (want 3, analog: it shares the P1 column)" % m10)
    say(g.r(0x40021058) >> 22 & 1, "RCC_APB1ENR1 I2C2EN")
    oar = g.r(0x40005808); cr1 = g.r(0x40005800)
    say(oar & 0x87FF == 0x8000 | (0x42 << 1), "I2C2_OAR1 %04x: OA1EN, 7 bit, 42h" % oar)
    say(cr1 & 1 and cr1 >> 16 & 1 and cr1 >> 23 & 1 and not cr1 >> 17 & 1, "I2C2_CR1 %06x: PE, SBC, PECEN, NOSTRETCH 0" % cr1)
    for m in sc_i2c.mismatch:
        say(False, "bus: " + m)
    say(not sc_i2c.mismatch, "every ACK and every sent byte of %d transactions as recorded" % len(sc_i2c.seen))
    for st, txt in zip(pred, sc.texts):
        got = [([int(x, 16) for x in m[0].split()], int(m[1]), [int(x, 16) for x in m[2].split()], int(m[3]), int(m[4]))
               for m in re.findall(r"I2C T \d+ w:((?: [0-9a-f]{2})*) sr (\d) r:((?: [0-9a-f]{2})*) pecerr (\d) nackf (\d)", txt)]
        want = i2c_expect(st["wire"])
        say(got == want, "%s: G474 lines %s" % (st["name"], got))
        if got != want:
            print("      want %s" % want)


def uart(binp, casesp, predp):
    C = json.load(open(casesp))
    pred = json.load(open(predp))["formats"]
    fm = C["formats"]

    class S(Scenario):
        def __init__(self):
            super().__init__()
            self.usart = Usart()
            self.k, self.state, self.cfg, self.texts, self.sent = 0, "fmt", {}, {}, {}
            self.uart = list("F0")

        def on_text(self, g):
            t = "".join(g.uart_out)
            if not t.endswith("\r\n"):
                return
            last = t.rsplit("\r\n", 2)[-2]
            f = fm[self.k] if self.k < len(fm) else None
            if self.state == "fmt" and last == "UART FMT %d" % self.k:
                self.cfg[f["name"]] = (g.r(0x40013800), g.r(0x40013804), g.r(0x4001380C))
                for v in pred[f["name"]]["g474_rx"]:
                    d = v["value"]
                    word = d
                    if f["par"]:
                        p = bin(d).count("1") & 1
                        if f["par"] == 1:
                            p ^= 1
                        word |= p << f["nbits"]
                    self.usart.rx.append((word, 0))
                self.state, self.mark = "rx", len(t)
            elif self.state == "rx" and last.startswith("UART IDLE"):
                self.texts[f["name"]] = t[self.mark:]
                self.state, self.n0 = "tx", len(self.usart.sent)
                self.uart.append("T")
            elif self.state == "tx" and last.startswith("UART TX"):
                self.sent[f["name"]] = self.usart.sent[self.n0:]
                self.k += 1
                if self.k < len(fm):
                    self.state = "fmt"; self.uart += list("F%d" % self.k)
                else:
                    self.state = "end"

        def done(self, g):
            return self.state == "end"

    sc = S()
    g = G474(binp, sc)
    g.run(3_000_000_000)
    say(sc.state == "end", "played %d formats of %d" % (sc.k, len(fm)))
    moder, afrh = g.r(0x48000000), g.r(0x48000024)
    for pin in (9, 10):
        m, af = (moder >> (2 * pin)) & 3, (afrh >> (4 * (pin - 8))) & 15
        say(m == 2 and af == 7, "PA%d: mode %d AF%d (want 2, AF7)" % (pin, m, af))
    say((moder >> 16) & 3 == 3, "PA8 mode %d (want 3, analog: it shares the P1 column)" % ((moder >> 16) & 3))
    say(g.r(0x40021060) >> 14 & 1, "RCC_APB2ENR USART1EN")
    for f in fm:
        n = f["name"]
        cr1, cr2, brr = sc.cfg.get(n, (0, 0, 0))
        word = f["nbits"] + (1 if f["par"] else 0)
        m = ((cr1 >> 28) & 1) << 1 | ((cr1 >> 12) & 1)
        want_m = {8: 0, 9: 1, 7: 2}[word]
        ok = (m == want_m and (cr1 >> 10) & 1 == (1 if f["par"] else 0) and (not f["par"] or (cr1 >> 9) & 1 == (1 if f["par"] == 1 else 0))
              and cr1 & 0x2000000D == 0x2000000D and (cr2 >> 15) & 1 and (cr2 >> 12) & 3 == (2 if f["stop"] == 2 else 0) and brr == f["brr"])
        say(ok, "%s: CR1 %08x (M %d want %d), CR2 %04x (SWAP, STOP), BRR %d (want %d)" % (n, cr1, m, want_m, cr2, brr, f["brr"]))
        mm = re.search(r"UART RX (\d+):((?: [0-9a-f]{2}/\d+)*)", sc.texts.get(n, ""))
        got = [(int(x.split("/")[0], 16), int(x.split("/")[1])) for x in mm[2].split()] if mm else None
        want = [(v["value"], 0) for v in pred[n]["g474_rx"]]
        say(got == want, "%s: G474 RX line %s" % (n, got))
        say(sc.sent.get(n) == pred[n]["g474_sent"], "%s: TDR bytes %s (want %s)" % (n, sc.sent.get(n), pred[n]["g474_sent"]))


def main(argv):
    kinds = {"spidev": (spidev, 2), "mw": (mw, 3), "inject": (inject, 3), "smg": (smg, 3), "i2c": (i2c, 3), "uart": (uart, 4)}
    if not argv or argv[0] not in kinds or len(argv) != kinds[argv[0]][1]:
        print(__doc__)
        return 2
    kinds[argv[0]][0](*argv[1:])
    print("FWCHECK", argv[0], "PASS" if OK[0] else "FAIL")
    return 0 if OK[0] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
