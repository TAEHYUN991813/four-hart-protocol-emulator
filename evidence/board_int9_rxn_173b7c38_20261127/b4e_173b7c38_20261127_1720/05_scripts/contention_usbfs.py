#!/usr/bin/env python3
# [s1m9u 판: D+ 를 J87-6 으로 옮긴 배선(11-27 지휘, 아티팩트 v24), contention_check.py 를 s1m9u 로 바꿔 넣은 뒤 이 파일로 바꿔 넣음] 묶음 4e contention 검사 래퍼: 공용 검사기가 s1m9u 판인지 확인하고 그대로 돌려 USB host 쌍(TURNAROUND, preset 1 칩 패드만)과 위반을 세는 래퍼
"""usage: contention_usbfs.py [--fw idle] [--presets 1]
s1m9u wiring: J87-6 (M8) -> 41j -> R34 33 ohm -> cable D+ (R36 1.5 kOhm D+ pull-up), J55-6 -> R35 33 ohm -> D-; J55-4 has no wire.
The shared checker (s1m9u) already holds the 33 ohm rows and the TURNAROUND rule, narrowed to a chip USB pad of preset 1;
a bit that always drives J87-6 (TD+ of the s1m9 bits, --bits map1c_tdp) against the host stays a VIOLATION.
This wrapper stops (exit 3) when contention_check.py is not the s1m9u one; it does not change any row."""
import io, sys, contextlib
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/PMOD_HEALTH_20261125")
import contention_check as cc  # noqa: E402
if not any(d[0].startswith("USB host D+ (usbfs s1m9u") for d in cc.FAR.get("J87-6", [])) or cc.FAR.get("J55-4") or "J87-8 (S1)" not in cc.FPGA:
    print("CONTENTION_CHECK_USBFS STOP: contention_check.py is not the s1m9u one (move contention_check.py.s1m9u in first)")
    sys.exit(3)
args = sys.argv[1:] or ["--fw", "idle", "--presets", "1"]
sys.argv = ["contention_check.py"] + args
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    try:
        cc.main()
    except SystemExit:
        pass
viol = 0
for l in buf.getvalue().splitlines():
    if l.startswith("VIOLATION"):
        viol += 1
    if not l.startswith("CONTENTION_CHECK"):
        print(l)
print("CONTENTION_CHECK_USBFS %s: %d violations besides the USB turnaround pairs (s1m9u checker, args %s)" % ("PASS" if not viol else "FAIL", viol, " ".join(args)))
sys.exit(0 if not viol else 1)
