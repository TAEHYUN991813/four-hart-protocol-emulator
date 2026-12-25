# [k3b_v2 사본(sub2 12-23): 원본 PMOD_HEALTH_20261125/contention_check.py 에 J87-8 의 "k3b" 행 하나만 더함] [s1m9u 판: D+ 를 J55-4(H6, 입력 고장)에서 J87-6(M8)으로 옮긴 배선(11-27 지휘, 아티팩트 v24), 배선 뒤 contention_check.py 로 바꿔 넣음] 1 호기 map1c 래퍼의 preset 별 FPGA 출력 가능 핀과 BENCH 배선의 상대 장치 구동(G474 펌웨어별 핀 모드, KD240, CAN, ST-Link, USB, NIC)을 겹쳐, 직렬 저항 없이 양쪽이 같은 줄을 모는 조합을 나열하는 정적 검사기
"""Static contention check for board 1 (map1c wiring, BENCH 18, director 11-26 10:20).

FPGA side: which header pins the map1c bit (BOARD_STAGE_PIPELINE/map1c_src/zcu104_demo/rtl/
zcu104_demo_top.v) can drive, per preset and mode. "chip" means the pin is driven when the chip's
uio_oe bit is 1, which this check takes as possible (worst case, any chip image).
Far side: what drives each net, per G474 firmware (pin modes from the sources and BENCH 10-1) and per
other device, with the series resistance between that driver and the FPGA pin.
A pair is a VIOLATION when both sides can drive at the same time and the series resistance between
them is below LIMIT_OHM; with a resistor at or above it the pair is listed as PROTECTED.
usage: contention_check.py [--fw idle,g5b,...] [--presets 0,1,3,4,5] [--bits map1c,health_input,idle]
exit 0 only with 0 violations (the condition for loading map1c on board 1)."""
import argparse
import sys

LIMIT_OHM = 100

# ---- FPGA drive (map1c). key: header pin -> list of (bit, preset set or None for every preset, condition)
# map1c_f446 (director 11-26 16:00) is map1c_h7iob plus preset 6 (P0 -> S3, P1 <-> S0, P2 -> S2, P3 <- S1);
# its preset 6 rows are marked below, presets 0..5 are unchanged.
# map1c_h7iob (the board 1 bit since 11-26 13:40, md5 68c5f795) has this same drive table: it differs only in the
# J55-7 input path (an IOB input flip-flop), and J55-7 stays T = const 1. "map1c" below stands for both.
FPGA = {
    "J87-2 (S0)": [("map1c", {0}, "chip P0 (uio_oe[0]) when not pads_loop and not route_can"),
                   ("map1c", {2}, "chip P0 (uio_oe[0])"),
                   ("map1c", {6}, "chip P1 (uio_oe[1]): JTAG TMS / SWD SWDIO (map1c_f446)")],
    "J55-7": [],                                        # s1m9: no wire; IOBUF T=1 in every preset
    # s1m9: S1 is J87-8 (M9). map1c_f446_b1pb_s1m9 never drives it (IOBUF T=1, IOB input flip-flop). Bits of the older maps
    # (map1c .. map1c_f446_b1pb, e.g. a84646a5, 7f406b1a) drive J87-8 always (uo_out[7] TD-): "map1c_old", protected by R33 220 ohm.
    "J87-8 (S1)": [("map1c_old", None, "older map bits only: always an output uo_out[7] (TD-)"),
                   # k3b_v2 (sub2 12-23): the K3b bit drives J87-8 from chip P1 (uio_oe[1]) only with pads_spis
                   ("k3b", {0}, "chip P1 (uio_oe[1]) with pads_spis (preset 0, PADS bit 18, not route_can, not pads_loop)")],
    "J55-8 (S2)": [("map1c", {0}, "chip P2 (uio_oe[2]) with pads_spi and not pads_spis, not route_can"),
                   ("map1c", {2}, "chip P3 (uio_oe[3])"),
                   ("map1c", {6}, "chip P2 (uio_oe[2]): JTAG TDI (map1c_f446)")],
    "J87-4 (S3)": [("map1c", {0}, "chip P3 (uio_oe[3]) with pads_spi and not pads_spis, not route_can"),
                   ("map1c", {6}, "chip P0 (uio_oe[0]): JTAG TCK / SWD SWCLK (map1c_f446)")],
    # J55-4 (H6) input damaged (11-27, reads 0 always; BENCH 14): in s1m9u D+ moved to J87-6, J55-4 is an undriven input
    # s1m9u: J55-4 has no wire (its D+ wire is pulled) and map1c_f446_b1pb_s1m9u never drives it (IOBUF T=1)
    "J55-4": [],
    "J55-6": [("map1c", {1}, "chip P1 (uio_oe[1]); usb_detach forces 0 driven")],
    "J87-3": [("map1c", {3, 4}, "chip P1 (uio_oe[1])")],
    "J87-5": [("map1c", None, "always an output: CAN TX with route_can in preset 0, else recessive 1")],
    # s1m9u: J87-6 (M8) is pad 5, USB D+ in preset 1 (map1c_f446_b1pb_s1m9u). The s1m9 bits (b5e3a119, 32aceafc) and every older
    # map drive J87-6 always as TD+ (uo_out[6]): "map1c_tdp" and "map1c_old"; against the USB host that is a real contention
    "J87-6": [("map1c", {1}, "chip P0 (uio_oe[0]); usb_detach forces 0 driven (s1m9u: USB D+)"),
              ("map1c_tdp", None, "s1m9 bits: always an output uo_out[6] (TD+)"),
              ("map1c_old", None, "older map bits: always an output uo_out[6] (TD+)")],
    "J87-1": [], "J87-7": [], "J55-1": [], "J55-2": [], "J55-3": [], "J55-5": [],
}
# pmod_health input mode and the idle bit (pmod_health_pd) drive nothing; drive mode only with every wire off
FPGA_OTHER = {"health_input": "drives nothing (input mode)", "idle": "drives nothing (VIO oe 0)",
              "health_drive": "drives one pin at a time: only with every external wire off (BENCH 17)"}

# ---- far side. key: header pin -> list of (device, when it drives, series ohm between it and the FPGA pin)
R220 = 220
FAR = {
    "J87-2 (S0)": [("G474 PA7", {"g5b": "GPIO out 1 between bursts, SPI1 MOSI in bursts",
                                 "b3": "GPIO push-pull lane 1 ('W', 'Q'; bundle 3 firmware, chip P1 input in preset 6)",
                                 "spi_master": "SPI1 MOSI", "uart": None, "i2c": None, "idle": None,
                                 "b4": "GPIO out 1 between bursts, SPI1 MOSI in bursts ('E' 0x55 x8, 'm' Manchester; bundle 4a/4b, preset 5)",
                                 # bundle 4c/4d (11-27): 'ko' makes PA7 open drain before kline.pe is loaded; the G474 and the
                                 # chip (P0 tester preset 2, P1 ECU preset 6) only pull low or release: no high driver on S0
                                 "b4kl": None}, R220),
                   ("G474 PA9", {"uart": "USART1 TX? no: SWAP makes PA9 RX (BENCH 10-1)", "i2c": "I2C2 SCL open drain (low only)",
                                 "g5b": None, "spi_master": None, "idle": None}, R220),
                   ("G474 PA14", {"*": "only when the PA14 strand is plugged (JTAG/SWD host); out on board 1"}, R220),
                   ("F446 PA13 SWDIO/TMS", {"*": "SW-DP drives SWDIO for ACK and RDATA while the chip host clocks it (preset 6); TMS is an input"}, R220 + R220)],   # R24 + R30
    "J87-8 (S1)": [("G474 PA6", {"g5b_y": "GPIO push-pull 0/1 ('Y0'/'Y1', J55-7 read check)", "g5b": None, "idle": None,
                                 "spi_slave": "SPI1 slave MISO push-pull (g474_smg / g474_inject, NSS low only)",
                                 "spi_master": None, "uart": None, "i2c": None}, R220),   # s1m9: R33 220 ohm between J87-8 and row 9
                   ("G474 PA8/PA10/PA13", {"*": "various"}, R220),
                   ("F446 PB3 TDO", {"*": "JTAG TDO in Shift-IR/DR with nTRST high (R31 220 ohm to the row)"}, R220 + R220)],     # R33 + R31
    "J55-8 (S2)": [("G474 PA5", {"spi_master": "SPI1 SCK out", "g5b": "SPI1 SCK push-pull out during a burst (G, M, L; f1ce370f, 11-26 13:40)",
                                 "g5b_y": "SPI1 SCK push-pull out during a burst", "uart": None, "i2c": None, "idle": None}, R220),
                   ("G474 PA15", {"*": "JTDI (debug AF, input)"}, R220),
                   ("F446 PA15 TDI", {"*": None}, R220)],                                            # input (reset AF, pull-up)
    "J87-4 (S3)": [("G474 PA4", {"spi_master": "CS GPIO out", "b3": "GPIO push-pull lane 0 ('W', 'Q'; bundle 3, chip P0 input in preset 6)", "g5b": None, "uart": None, "i2c": None, "idle": None}, R220),
                   ("G474 PB3", {"*": "JTDO/SWO (debug AF, driven only while the TAP shifts)"}, R220),
                   ("F446 PA14 TCK/SWCLK", {"*": None}, R220)],                                      # input (reset AF, pull-down)
    # s1m9 (v19, 11-27 11:2x): USB FS upper block, J55-4 -> R34 33 ohm -> cable D+ (R36 1.5 kOhm D+ pull-up), J55-6 -> R35 33 ohm -> D-;
    # the old LS parts (R3, R4 220 ohm, C1, C2, R14) stay on a-e with no wire. USB host pairs are TURNAROUND (see main).
    "J55-6": [("USB host D- (usbfs s1m9 wiring: R35 33 ohm)", {"*": "while a USB device test runs (half duplex)"}, 33)],
    # J87-3: R21 (10 kOhm SWDIO pull-up, 17b~14b) is NOT fitted (user, 11-26 11:45); a pull-up would not count as a driver anyway
    "J87-3": [("ST-Link SWDIO", {"*": "while ST-Link talks"}, 1500),               # R20
              ("FTDI RXD / KD240 J2-3 sin", {"*": None}, 0)],                       # inputs
    "J87-1": [("FTDI TXD", {"*": "always"}, 1500), ("ST-Link SWCLK", {"*": "while ST-Link talks"}, 1500)],
    "J87-5": [("CAN module TXD", {"*": None}, 0)],                                  # an input of the module
    "J87-7": [("CAN module RXD", {"*": "always (push-pull)"}, 0)],
    # s1m9u: the J87-6 wire board end moved 34e -> 41j (R34 33 ohm -> cable D+, R36 1.5 kOhm D+ pull-up); no NIC TD+ any more
    "J87-6": [("USB host D+ (usbfs s1m9u wiring: J87-6 -> 41j, R34 33 ohm, R36 1.5 kOhm D+ pull-up)", {"*": "while a USB device test runs (half duplex)"}, 33)],
}
# far side against far side (both on the breadboard row, not through the FPGA pin): (row, A, A states, B, B states, ohm)
# the G474 state f446_hold ('H' of 0beca184) leaves PA4..PA10 analog; 'J<c>' drives PB5 (row 8, F446 nTRST)
G474_DRIVES = {"S0": {"g5b": "PA7 GPIO 1 / MOSI", "b3": "PA7 GPIO lane 1", "b4": "PA7 GPIO 1 / MOSI", "b4kl": "PA7 open drain (low only)", "spi_master": "PA7 MOSI", "i2c": "PA9 SCL open drain"},
               "S1": {"g5b_y": "PA6 GPIO 0/1", "uart": "PA10 TX", "i2c": "PA8 SDA open drain", "spi_slave": "PA6 SPI1 MISO"},
               "S2": {"g5b": "PA5 SCK in bursts", "g5b_y": "PA5 SCK in bursts", "spi_master": "PA5 SCK"},
               "S3": {"spi_master": "PA4 CS", "b3": "PA4 GPIO lane 0"}}
F446_ROW = {"S0": ("F446 PA13 SWDIO", R220), "S1": ("F446 PB3 TDO", R220)}   # R30, R31; S2/S3 F446 pins are inputs
NIC_CABLE_OUT = True     # BENCH 18: the LAN cable is pulled; with it in, the NIC is AC coupled through C4/C5 anyway


def far_drives(entry, fw):
    when = entry[1]
    if "*" in when:
        return when["*"]
    return when.get(fw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw", default="idle,g5b", help="G474 firmware states to check (idle, g5b, b3, b4, b4kl, g5b_y, spi_master, spi_slave, uart, i2c, f446_hold)")
    ap.add_argument("--presets", default="0,1,2,3,4,5,6")
    ap.add_argument("--bits", default="map1c,health_input,idle")
    a = ap.parse_args()
    fws, presets, bits = a.fw.split(","), {int(x) for x in a.presets.split(",")}, a.bits.split(",")
    viol, prot, turn = [], [], []
    for pin, fpga in FPGA.items():
        for bit, pset, cond in fpga:
            if bit not in bits:
                continue
            ps = presets if pset is None else (pset & presets)
            if not ps:
                continue
            for dev in FAR.get(pin, []):
                if dev[0].startswith("NIC") and NIC_CABLE_OUT:
                    continue
                for fw in fws:
                    w = far_drives(dev, fw)
                    if not w or w.startswith("only when") or "(debug AF, input)" in w:
                        continue
                    if "SWAP makes PA9 RX" in w:
                        continue
                    line = f"{pin}: FPGA {bit} preset {sorted(ps)} ({cond}) vs {dev[0]} [{fw}: {w}], series {dev[2]} ohm"
                    # USB host vs chip: host and device never drive in the same bit time (bus turnaround, USB 2.0 7.1.18);
                    # a fault at 33 ohm would be 3.3 V / (33 + 33 + two drivers) ~ 25 to 40 mA. Same rule and words as contention_usbfs.py
                    # s1m9u: only a chip USB pad of preset 1 (usb_detach, half duplex) is TURNAROUND; a pin the bit always drives
                    # (TD+ of the s1m9 bits on J87-6) against the host is a VIOLATION
                    if dev[0].startswith("USB host") and dev[2] < LIMIT_OHM and pset == {1} and "usb_detach" in cond:
                        turn.append(line)
                    else:
                        (viol if dev[2] < LIMIT_OHM else prot).append(line)
    func = []
    for row, (dev, ohm) in F446_ROW.items():
        for fw in fws:
            w = G474_DRIVES[row].get(fw)
            if w:
                (viol if ohm < LIMIT_OHM else prot).append(f"{row} row: G474 [{fw}: {w}] vs {dev} (driven only by the chip host in preset 6), series {ohm} ohm")
    if 6 in presets:
        for fw in fws:
            rows = [r for r in G474_DRIVES if G474_DRIVES[r].get(fw)]
            if rows:
                func.append(f"preset 6 (F446 JTAG/SWD) with G474 [{fw}] drives {rows}: send 'H' (state f446_hold) first")
    for b in bits:
        if b in FPGA_OTHER:
            print(f"INFO {b}: {FPGA_OTHER[b]}")
    if 6 in presets:
        print("INFO row 8 (F446 nTRST, no FPGA pin): G474 PB5 push-pull ('J0'/'J1') or analog ('Jz', boot) -> F446 PB4 input "
              "(reset AF, pull-up) + R32 1.5 kOhm to GND: one driver only, 'J1' costs 2.2 mA in R32; nTRST low = TAP reset, TDO Hi-Z")
        print("INFO F446 power: CN6 3V3 from the G474 CN6 3V3; with the G474 off, a driven S3/S2/S0 back-powers the F446 "
              "through 220 to 440 ohm and its clamp diodes: load and run preset 6 only with the G474 powered")
    for l in prot:
        print("PROTECTED " + l)
    for l in turn:
        print("TURNAROUND " + l + " (USB half duplex, not counted)")
    for l in viol:
        print("VIOLATION " + l)
    for l in func:
        print("FUNCTION " + l)
    print(f"CONTENTION_CHECK {'PASS' if not viol else 'FAIL'}: {len(viol)} violations, {len(prot)} protected pairs, {len(turn)} USB turnaround pairs "
          f"(fw {a.fw}, presets {sorted(presets)}, bits {a.bits}, limit {LIMIT_OHM} ohm)")
    sys.exit(0 if not viol else 1)


if __name__ == "__main__":
    main()
