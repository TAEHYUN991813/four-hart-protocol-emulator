#!/usr/bin/env python3
# 칩 프로그램 다섯 개를 준비: 저장소의 jtag.pe·swd_host_gen.pe 는 그대로, 사본 셋(짧은 high, 짧은 low, parity 를 일부러 틀리는 대조군)은 정해진 줄만 바꿔 chip/ 에 쓰고 모두 어셈블해 images_f446dbg.json 을 만드는 도구
"""usage: make_images.py <repository>      (reads firmware/ and tools/peasm.py, writes chip/*.pe and images_f446dbg.json here)

jtag, swd_host_gen          firmware/jtag.pe and firmware/swd_host_gen.pe of the repository, unmodified
swd_host_gen_shorthigh      the same bits at the same rate, SWCLK rests low and is high for one tick (40 ns). Reason: this
                            bench has shown that the target can count one more clock edge when its own output falls
                            while SWCLK is high; this copy keeps that time short.
jtag_shortlow               the same bits at the same rate, TCK rests high and is low for one tick (40 ns). Reason: the same
                            fault was seen on TCK, and TDO of a TAP changes while TCK is low.
swd_ctl_parity              swd_host_gen plus two command bits: bit 5 inverts the parity bit of the request, bit 6 the parity
                            bit of the write data. Reason: the controls need wrong parity, which the firmware never sends.
Every change is an exact replacement that must match a fixed number of times, so a changed source stops this tool."""
import hashlib, json, os, sys
K = os.path.dirname(os.path.abspath(__file__))
R = os.path.realpath(sys.argv[1])
sys.path.insert(0, os.path.join(R, "tools"))
from peasm import assemble

swd = open(os.path.join(R, "firmware", "swd_host_gen.pe"), encoding="utf8").read()
jtg = open(os.path.join(R, "firmware", "jtag.pe"), encoding="utf8").read()


def edit(src, head, pairs):
    first, rest = src.split("\n", 1)
    for old, new, n in pairs:
        assert rest.count(old) == n, (rest.count(old), n, old)
        rest = rest.replace(old, new)
    return head + "\n" + rest


HI = "; F446 시험용 사본: SWCLK 를 low 로 쉬게 하고 high 를 한 tick(40 ns)만 두는 swd_host_gen (비트 순서와 주기는 원본 그대로)\n" \
     "; Copy of firmware/swd_host_gen.pe made by make_images.py: SWCLK rests low and is high for one tick (40 ns); the period\n" \
     "; stays 2 x HALF, the host changes SWDIO in the low phase and reads it just before the rising edge."
shorthigh = edit(swd, HI, [
    ("h1:     tsetr r7, r6\n        high CLK\n", "h1:     tsetr r7, r6\n        low CLK                 ; short high: SWCLK rests low\n", 1),
    ("        twait                   ; turnaround: release on the falling edge\n        low CLK\n        rel IO\n        twait\n        high CLK\n",
     "        twait                   ; turnaround: release in the low phase\n        rel IO\n        twait\n        high CLK\n        low CLK\n", 1),
    ("wbits:  twait\n        low CLK\n        shout.lsb r0, IO\n        twait\n        high CLK\n",
     "wbits:  twait\n        shout.lsb r0, IO\n        twait\n        high CLK\n        low CLK\n", 1),
    ("rbits:  twait\n        low CLK\n        twait\n        high CLK\n        shin.lsb r0, IO\n",
     "rbits:  twait\n        twait\n        shin.lsb r0, IO\n        high CLK\n        low CLK\n", 1)])
LO = "; F446 시험용 사본: TCK 를 high 로 쉬게 하고 low 를 한 tick(40 ns)만 두는 jtag (비트 순서와 주기는 원본 그대로)\n" \
     "; Copy of firmware/jtag.pe made by make_images.py: TCK rests high and is low for one tick (40 ns); the period stays\n" \
     "; 2 x HALF, TMS and TDI change half a period before the falling edge, TDO is read half a period after the rising edge."
shortlow = edit(jtg, LO, [
    ("        low TCK\n        low TDI\n        high TMS\n", "        high TCK                ; short low: TCK rests high\n        low TDI\n        high TMS\n", 1),
    ("sb1:    shout.lsb r0, TDI\n        twait\n        shin.lsb r4, TDO\n        high TCK\n        twait\n        low TCK\n",
     "sb1:    shout.lsb r0, TDI\n        twait\n        low TCK\n        high TCK\n        twait\n        shin.lsb r4, TDO\n", 1),
    ("tb1:    shout.lsb r0, TMS\n        twait\n        high TCK\n        twait\n        low TCK\n",
     "tb1:    shout.lsb r0, TMS\n        twait\n        low TCK\n        high TCK\n        twait\n", 1)])
CT = "; F446 시험 대조군용 사본: 명령 bit 5 는 요청의 parity 를, bit 6 은 쓰기 data 의 parity 를 뒤집는 swd_host_gen (나머지는 원본 그대로)\n" \
     "; Copy of firmware/swd_host_gen.pe made by make_images.py for the controls: command bit 5 inverts the parity bit of the\n" \
     "; request, command bit 6 the parity bit of the write data. With both bits 0 it sends what the original sends."
ctl = edit(swd, CT, [
    ("h2:     ldi r0, 0\n", "h2:     ldi r1, 0x20            ; control: command bit 5 inverts the request parity\n        test r5, r1\n        jz h2a\n        xor r4, r1\nh2a:    ldi r0, 0\n", 1),
    ("        crcgl r0\n        ldi r1, 1\n        call wbits              ; parity\n",
     "        crcgl r0\n        ldi r1, 0x40            ; control: command bit 6 inverts the data parity\n        test r5, r1\n        jz wd1\n        ldi r1, 1\n        xor r0, r1\nwd1:    ldi r1, 1\n        call wbits              ; parity\n", 1)])
out = {}
for name, src, own in (("jtag", jtg, 0), ("swd_host_gen", swd, 0), ("swd_host_gen_shorthigh", shorthigh, 1), ("jtag_shortlow", shortlow, 1), ("swd_ctl_parity", ctl, 1)):
    if own:
        open(os.path.join(K, "chip", name + ".pe"), "w", encoding="utf8").write(src)
    w = [int(x) for x in assemble(src, {})[0]]
    sha = hashlib.sha256(b"".join(x.to_bytes(2, "big") for x in w)).hexdigest()
    out[name] = {"words": w, "source": ("chip/" if own else "firmware/") + name + ".pe", "source_sha256": hashlib.sha256(src.encode()).hexdigest(), "words_sha256": sha}
    print("%-24s %4d words  words sha256 %s  %s" % (name, len(w), sha[:16], out[name]["source"]))
json.dump(out, open(os.path.join(K, "images_f446dbg.json"), "w"), indent=0, sort_keys=True)
