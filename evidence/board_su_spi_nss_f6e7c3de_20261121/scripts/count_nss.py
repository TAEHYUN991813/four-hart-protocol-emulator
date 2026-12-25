# 하드웨어 NSS 시험의 보드 로그와 VCP 기록에서 전송별 MISO 판정과 G474 수신 줄 수를 세어 counts.txt 를 출력하는 도구
import collections, os, re, sys
E = sys.argv[1]
L = lambda f: open(os.path.join(E, "logs", f), errors="replace").read().splitlines()
WANT = " ".join("%02x" % i for i in range(32))
FF = " ".join(["ff"] * 32)
MOSI = " ".join("%02x" % b for b in b"SU SPI 12.5 MHz from the PE chip")

def miso(lines):
    c = collections.Counter()
    for l in lines:
        m = re.search(r"(1cs|1nocs)\b.*MISO ((?:[0-9a-f]{2} ?){32})", l)
        if m:
            got = m.group(2).strip()
            c[(m.group(1), "00..1f" if got == WANT else "ff" if got == FF else "other")] += 1
    return dict(sorted(c.items()))

print("run1 (old su_spi_run.py, no wait):", miso(L("board_nss_run1.txt")))
print("run2 (50 ms):", miso(L("board_nss_run2.txt")))
gap = collections.Counter()
for f in ("board_nss_gap.txt", "board_nss_gap2.txt", "board_nss_gap3.txt"):
    for l in L(f):
        gap["OK"] += len(re.findall(r"\bOK\b", l))
        gap["DIFF"] += len(re.findall(r"\bDIFF\b", l))
print("gap runs (cs only):", dict(gap))
iv = [int(x) for l in L("board_nss_gap3.txt") for x in re.findall(r"\b(\d+)\b", l.split("interval ms:")[1])] if any("interval" in l for l in L("board_nss_gap3.txt")) else []
print("measured intervals of gap 0.05 to 0.07 (ms): min %d max %d" % (min(iv), max(iv)))
v = [l for l in L("vcp_nss.txt") if "SPI " in l and "bytes:" in l]
print("VCP SPI lines:", len(v), "equal to the 32 MOSI bytes:", sum(l.endswith("SPI 32 bytes: " + MOSI) for l in v))
print("VCP SPI lines by minute:", dict(sorted(collections.Counter(l[11:16] for l in v).items())))
runs = [l for l in v if l[11:16] <= "23:48"]
print("VCP SPI lines of the runs (to 23:48):", len(runs), "equal to the 32 MOSI bytes:",
      sum(l.endswith("SPI 32 bytes: " + MOSI) for l in runs))
print("VCP SPI lines during the ILA captures (23:50 and 23:58):", [l[:19] for l in v if l[11:16] > "23:48"])
