# 65,536 개 명령어 단어 전부를 설명서의 비트 배치 표와 대조하고 UART 예제를 통째로 돌리는 시험 사례
"""The decoder against the layouts of the manual, for all 65,536 words, and the UART listing of overview.md as a program.
A letter in a layout is a free bit. The number behind it is the number of words, worked out by hand. The five NOTHING rows
of 1111 0xxx 1110 1xxx are the 62 words of T177: all but 0xF0E8 and 0xF0E9."""
import os

from isa_check import ASKS, BEFORE, HERE, REGS, STATE, form_names

LAYOUTS = """
NOP 0000 0000 0000 0000 1
HALT 0000 0000 0000 0001 1
TWAIT 0000 0000 0000 0010 1
CAPON 0000 0000 0000 0101 1
CAPOFF 0000 0000 0000 0110 1
RXARM 0000 0000 0000 1000 1
RXWAIT 0000 0000 0000 1010 1
TGETH 0000 ddd0 0000 0011 8
TGETL 0000 ddd0 0000 0100 8
TXFRAME 0000 ddd0 0000 1001 8
RXBYTES 0000 ddd0 0000 1011 8
PELSEL 0000 000p ppoe 0111 32
TPRE 0000 0000 0nnn 1100 8
TWAIT_T 0000 1ppp 0000 0010 8
EVS 0000 01nn 0000 1101 4
EVC 0000 01nn 0000 1110 4
NOTHING 0000 xxxx xxxx 1111 256
LDI 0001 ddd0 iiii iiii 2048
ADDI 0010 ddd0 iiii iiii 2048
CMPI 0011 ddd0 iiii iiii 2048
MOV 0100 ddds ssy0 0000 128
ADD 0100 ddds ssy0 0001 128
SUB 0100 ddds ssy0 0010 128
AND 0100 ddds ssy0 0011 128
OR 0100 ddds ssy0 0100 128
XOR 0100 ddds ssy0 0101 128
SHL 0100 ddd0 00y0 0110 16
SHR 0100 ddd0 00y0 0111 16
CMP 0100 aaab bby0 1010 128
TEST 0100 aaab bby0 1011 128
MOV_P 0100 ddds ssy1 0000 128
ADC 0100 ddds ssy1 0001 128
SBC 0100 ddds ssy1 0010 128
AND_P 0100 ddds ssy1 0011 128
OR_P 0100 ddds ssy1 0100 128
XOR_P 0100 ddds ssy1 0101 128
RLC 0100 ddd0 00y1 0110 16
RRC 0100 ddd0 00y1 0111 16
CPC 0100 aaab bby1 1010 128
PAR 0100 aaab bby1 1011 128
JMP 0101 000t tttt tttt 512
JZ 0101 001t tttt tttt 512
JNZ 0101 010t tttt tttt 512
JC 0101 011t tttt tttt 512
JNC 0101 100t tttt tttt 512
CALL 0101 101t tttt tttt 512
RET 0101 1100 0000 0000 1
JTAB 0101 111s ss00 0000 8
DJNZ 0110 dddt tttt tttt 4096
LOW 0111 000p pp00 0000 8
HIGH 0111 000p pp00 0001 8
REL 0111 000p pp00 0011 8
LOW_H 0111 001p pp00 0000 8
HIGH_H 0111 001p pp00 0001 8
REL_H 0111 001p pp00 0011 8
SHOUT 0111 dddp pp00 1lo0 256
SHOUT_H 0111 dddp pp00 1lo1 256
SHIN 0111 dddp pp01 0l00 128
RDP 0111 ddd0 0001 1000 8
WRP 0111 ddd0 0010 0000 8
WRP_H 0111 ddd0 0010 0001 8
WOE 0111 ddd0 0010 1000 8
WOE_H 0111 ddd0 0010 1001 8
GPO 0111 ddd0 0011 0000 8
GPI 0111 ddd0 0011 1000 8
WAITP 1000 xxxp pp0x 0zev 1024
WAITP2 1000 qqqp pp1w 0zev 1024
WAITM 1000 aaab bb00 1zen 512
WAITE 1000 aaa0 0010 1ze0 32
TSET 1001 iiii iiii iiii 4096
TSETR 1010 aaab bb00 0000 64
RXB 1011 ddd0 0000 00n0 16
TXB 1011 ddd0 0000 00n1 16
RXP 1011 ddd0 0000 01n0 16
TXP 1011 ddd0 0000 01n1 16
PLAUNCH 1100 pppv 0iii iiii 2048
PLAUNCHR 1100 pppv 1000 0rrr 128
LD_A 1101 ddd0 0iii iiii 1024
ST_A 1101 ddd1 0iii iiii 1024
LD_R 1101 ddd0 1000 0rrr 64
ST_R 1101 ddd1 1000 0rrr 64
CRC 1110 ddd0 0000 0nnn 64
CRC_LSB 1110 ddd0 0000 1nnn 64
CRCSET 1110 aaab bb01 0000 64
CRCPOLY 1110 aaab bb01 1000 64
CRCGH 1110 ddd0 0010 0000 8
CRCGL 1110 ddd0 0010 1000 8
NOTHING 1110 xxxx xx11 xxxx 1024
LJMP 1111 10tt tttt tttt 1024
LCALL 1111 11tt tttt tttt 1024
LDX 1111 0ddd 0pp0 0rrr 256
STX 1111 0sss 1pp0 0rrr 256
DLYR 1111 0ddd 0000 1ccc 64
PELPER 1111 0ddd 0100 1001 8
PELPER 1111 0ddd 0100 101s 16
DLYR_CAL 1111 0ddd 0100 1000 8
DLYR_CAL 1111 0ddd 0100 11ss 32
DLYW 1111 0sss 1000 1ccc 64
PBREAD 1111 0ddd 0nS1 cccc 512
PBWRITE 1111 0sss 1nS1 cccc 512
TFN 1111 0aaa 0010 1bbb 64
TFK 1111 0aaa 0110 1bbb 64
TFM 1111 0aaa 1010 1bbb 64
TWAIT_F 1111 0000 1110 1000 1
TWAIT_FN 1111 0000 1110 1001 1
NOTHING 1111 0xxx 1110 11xx 32
NOTHING 1111 0xxx 1110 101x 16
NOTHING 1111 01xx 1110 100x 8
NOTHING 1111 001x 1110 100x 4
NOTHING 1111 0001 1110 100x 2
NOTHING 1111 0xxx 1100 1xxx 64
"""
DEFINED = 33088


def cases(ck):
    # ---- layouts: '0' and '1' must be there, a letter is free; no two rows may meet ----
    want, free = {}, 0
    for line in LAYOUTS.strip().split('\n'):
        name, bits, count = line.split()[0], ''.join(line.split()[1:5]), int(line.split()[5])
        assert len(bits) == 16, line
        mask = int(''.join('1' if b in '01' else '0' for b in bits), 2)
        value = int(''.join('1' if b == '1' else '0' for b in bits), 2)
        words = [x for x in range(65536) if x & mask == value]
        free += count
        if len(words) != count:
            ck.fail('layouts', '%s has %d words, by hand %d' % (name, len(words), count))
        for x in words:
            if x in want:
                ck.fail('layouts', '%04X is in %s and in %s' % (x, want[x], name))
            want[x] = name
    ck.cases += 1
    names = form_names(os.path.join(HERE, 'isa_step.v'))
    st = dict(BEFORE, z=0, c=0)
    seen = {}
    for x in range(65536):
        new, o = ck.raw(x, st, {})
        got = names[o['form']]
        seen[got] = seen.get(got, 0) + 1
        if got != want.get(x, 'NONE') or o['defined'] != (x in want):
            ck.fail('words', '%04X is %s, in the manual %s' % (x, got, want.get(x, 'NONE')))
    ck.same('words', (65536 - seen['NONE'], len(want), free), (DEFINED, DEFINED, DEFINED))

    # ---- a hart that does not run changes nothing and asks for nothing, whatever the word ----
    ck.cases += 1
    for x in range(65536):
        new, o = ck.raw(x, st, dict(run=0, run_b=0, in_empty=0, peer_empty=0, pb_owner=1, rx_good=1))
        if any(new[k] != st[k] for k in STATE + REGS) or any(o['q_' + a] for a in ASKS) or o['ends'] or o['exec']:
            ck.fail('stopped hart', '%04X does something' % x)
    uart(ck)


def uart(ck):
    """O390 to O401 with the byte of O406, 0x4D = 0100 1101. By hand: high in tick 0, rxb 1, tset 2, low 3, ldi 4, twait to
    tick 2 + 50 = 52, the eight shout in ticks 53, 103, ... 403, djnz ends the loop in 404, twait to 452, high in 453,
    twait to 502, jmp 503, and rxb waits from tick 504 on."""
    words = [0x7001, 0xB000, 0x9032, 0x7000, 0x1208, 0x0002, 0x700C, 0x6205, 0x0002, 0x7001, 0x0002, 0x5001]
    level = [1] * 3 + [0] * 50 + [b for b in (1, 0, 1, 1, 0, 0, 1, 0) for _ in range(50)] + [1] * 57
    tr = ck.run('UART, 0x4D', words, 510, fifo_in=(0x4D,), want=dict(pc=1, late=0, r0=0x4D, r1=0))
    ck.same('UART, 0x4D', [t[0]['out'] & 1 for t in tr], level)
    ck.same('UART, 0x4D: the pin is driven', set(t[0]['oe'] for t in tr), {1})
    # two bytes: the second start bit falls when rxb, tset, low have run: ticks 504, 505, 506
    tr = ck.run('UART, two bytes', words, 1010, fifo_in=(0xFF, 0x00), want=dict(pc=1, late=0))
    level = [1] * 3 + [0] * 50 + [1] * 453 + [0] * 450 + [1] * 54
    ck.same('UART, two bytes', [t[0]['out'] & 1 for t in tr], level)
