# G474 배선 판 I2C 시뮬레이션 로그(out/g474_tr*/cocotb.log)의 결과 줄을 표로 모으는 도구. usage: summ_i2c.py <out 폴더>
import glob, os, re, sys

pat = re.compile(r"LOW ([\d.]+) HIGH ([\d.]+) t_read ([\d.]+) ns: bitmap (\w+) lo (-?\d+) \(true (-?[\d.]+)\) hi (-?\d+) \(true (-?[\d.]+)\) "
                 r"offset (-?\d+) period ([\d.]+) \(true ([\d.]+)\)(?: tr (\d+))? (OK|WRONG)")
print("| tr (ns) | LOW, HIGH, t_read (ns) | 참 LO | 찾은 LO | 참 HI | 찾은 HI | 참 주기 | 찾은 주기 | 시험 판정 (1.5 clock) |")
print("|---:|---|---:|---:|---:|---:|---:|---:|---|")
rows = []
for f in glob.glob(sys.argv[1] + "/g474_tr*/cocotb.log"):
    for line in open(f, errors="replace"):
        m = pat.search(line)
        if m:
            low, high, tr, _, lo, elo, hi, ehi, _, per, eper, rise, ok = m.groups()
            rows.append((int(rise or 0), float(low), float(high), float(tr), float(elo), int(lo), float(ehi), int(hi), float(eper), float(per), ok))
for r in sorted(rows):
    hi = "127 (상한)" if r[7] == 127 else str(r[7])
    print(f"| {r[0]} | {r[1]:.0f}, {r[2]:.0f}, {r[3]:.0f} | {r[4]:.1f} | {r[5]} | {r[6]:.1f} | {hi} | {r[8]:.2f} | {r[9]:.2f} | {r[10]} |")
print(f"\n결과 {len(rows)} 개, OK {sum(r[10] == 'OK' for r in rows)} 개")
