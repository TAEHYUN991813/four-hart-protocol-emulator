# 6.1 CAN 송수신 결과를 11-30 j87 CAN 판정(칩 RESULT 01:3 81:4, TEC 0 bus-off 0, KD240 RX 4)과 대조하는 판정기
import re, sys
L = sys.argv[1]
b = open(L + "/board_can.txt").read(); import glob; k = open(sorted(glob.glob(L + "/kd240_kd_can_*.log"))[-1]).read()
res = re.search(r"^RESULT (.*)$", b, re.M); st = re.search(r"^TEC (\d+) bus-off (\d+) REC (\d+) STATE (\d+) OVR (\d+)", b, re.M)
kdrx = len(re.findall(r"^\s*[\d.]+ RX ", k, re.M)); kdtx = len(re.findall(r"^\s*[\d.]+ TX ", k, re.M))
counts = dict(x.split(":") for x in res.group(1).split()) if res else {}
want_rx = ["std id=0x123 dlc=8 data=11 22 33 44 55 66 77 88", "ext id=0x18FF1234 dlc=4 data=A1 A2 A3 A4", "std id=0x7FF dlc=1 data=55"]
want_kd = ["std id=0x100 dlc=8 data=0123456789abcdef", "ext id=0x10000001 dlc=8 data=0123456789abcdee", "std id=0x102 dlc=8 data=0123456789abcded", "ext id=0x10000003 dlc=8 data=0123456789abcdec"]
chk = [("settings ok", "settings ok" in b), ("chip RESULT 01:3 81:4", counts == {"01": "3", "81": "4"}),
       ("TEC 0 bus-off 0", bool(st) and st.group(1) == "0" and st.group(2) == "0"),
       ("chip rx frames", all(w in b for w in want_rx)), ("KD240 TX 3", kdtx == 3), ("KD240 RX 4", kdrx == 4),
       ("KD240 RX frames", all(w in k for w in want_kd))]
for n, ok in chk: print("%-5s %s" % ("ok" if ok else "WRONG", n))
print("B(reference, chip TX only):", "AGREES" if chk[2][1] and counts.get("81") == "4" and kdrx == 4 else "DIFFERS")
print("CAN_JUDGE", "AGREES" if all(ok for _, ok in chk) else "DIFFERS", "(A: 11-30 j87 CAN; RESULT %s; %s; KD240 RX %d TX %d)" % (res.group(1) if res else "none", st.group(0) if st else "no TEC line", kdrx, kdtx))
