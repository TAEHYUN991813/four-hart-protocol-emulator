#!/usr/bin/env python3
# ETH-A 구성(CAN 선 뽑고 J87-5/7 에 TD 회로)과 ETH-A 비트(map1c_f446_b1pb_s1m9u_eth)의 핀별 구동 충돌 검사: 공용 contention_check.py 의 표를 가져와 J87-5/7 두 줄만 바꿔 같은 판정 규칙으로 돌리는 스크립트
"""usage: contention_check_etha.py [--fw ...] [--presets 0,...,7] [--bits map1c_eth,health_input,idle]
FPGA: the ETH-A bit is the s1m9u bit except J87-5/7, which are IOBUFs driven only in preset 7 while the chip enables
P4/P5 (T = !(preset == 7 && uio_oe[4/5]), zcu104_demo_top.v of map1c_f446_b1pb_s1m9u_eth); every other pin as map1c.
Far side (ETH-A wiring): the CAN module wires are unplugged; J87-5 -> R1 33 ohm -> C4 0.1 uF -> RJ45 3 and J87-7 -> R2 33 ohm
-> C5 0.1 uF -> RJ45 6: the PC dongle's receive pair, AC coupled, which drives nothing. The wiring condition is not
checked here: this checker is valid only in the ETH-A configuration (WIRING_ETH_A.md)."""
import os, sys
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125")
import contention_check as cc  # noqa: E402
for pin, rows in list(cc.FPGA.items()):
    new = [("map1c_eth",) + r[1:] for r in rows if r[0] == "map1c" and pin not in ("J87-5", "J87-7")]
    cc.FPGA[pin] = rows + new
cc.FPGA["J87-5"] = cc.FPGA.get("J87-5", []) + [("map1c_eth", {7}, "chip P4 (uio_oe[4]) = 10BASE-T TD+, preset 7 only")]
cc.FPGA["J87-7"] = cc.FPGA.get("J87-7", []) + [("map1c_eth", {7}, "chip P5 (uio_oe[5]) = 10BASE-T TD-, preset 7 only")]
cc.FAR["J87-5"] = [("TD circuit R1 33 ohm + C4 0.1 uF to the dongle's receive pair (ETH-A)", {"*": None}, 33)]
cc.FAR["J87-7"] = [("TD circuit R2 33 ohm + C5 0.1 uF to the dongle's receive pair (ETH-A)", {"*": None}, 33)]
if not any(a.startswith("--bits") for a in sys.argv[1:]):
    sys.argv += ["--bits", "map1c_eth,health_input,idle"]
if not any(a.startswith("--presets") for a in sys.argv[1:]):
    sys.argv += ["--presets", "0,1,2,3,4,5,6,7"]
cc.main()
