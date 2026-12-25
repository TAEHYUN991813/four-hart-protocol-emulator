# 첫 시험 펌웨어와 이 시험 펌웨어의 .elf 를 함수 단위로 역어셈블해, 주소·literal 을 지운 뒤 명령이 다른 함수와 다른 줄만 찍는 비교 도구
# 사용: python3 -I fw_diff.py <첫 시험 g474_ka.elf> <이 시험 g474_ka.elf>
import difflib, re, subprocess, sys
OBJDUMP = "/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin/arm-none-eabi-objdump"


def funcs(elf):
    d, fn = {}, None
    for l in subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", elf], capture_output=True, text=True, check=True).stdout.splitlines():
        if m := re.match(r"^[0-9a-f]+ <(.*)>:$", l.strip()):
            fn = m.group(1); d[fn] = []; continue
        if fn and re.match(r"^\s*[0-9a-f]+:\t", l):
            l = l.split("\t", 1)[1]
            l = re.sub(r"[0-9a-f]{7,8} <([A-Za-z_0-9.]+)(\+0x[0-9a-f]+)?>", r"<\1>", l)   # branch targets: keep the function, drop the address
            l = re.sub(r"\[pc, #\d+\]", "[pc,#N]", l); l = re.sub(r";.*$", "", l); l = re.sub(r"\.word\t0x[0-9a-f]+", ".word", l)
            d[fn].append(l.strip())
    return d


o, n = funcs(sys.argv[1]), funcs(sys.argv[2])
for f in sorted(set(o) | set(n), key=lambda x: list(o).index(x) if x in o else 999):
    print("%-24s %s" % (f, "same instructions" if o.get(f) == n.get(f) else "DIFFERENT (%d -> %d instructions)" % (len(o.get(f, [])), len(n.get(f, [])))))
for f in o:
    if o[f] != n.get(f) and f != "draw.constprop.0":
        print("--- %s" % f); print("\n".join(l for l in difflib.unified_diff(o[f], n[f], lineterm="", n=1) if not l.startswith(("---", "+++"))))
