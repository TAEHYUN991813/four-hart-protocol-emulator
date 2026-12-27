# 즉시값, ALU, 플래그, 분기, CRC 명령의 손계산 시험 사례
"""Immediate, ALU, branch and CRC instructions. Every number on the right was worked out by hand from the manual
(A = architecture.md with its line)."""
from isa_check import w


def cases(ck):
    one = ck.one

    # ---- immediate (A160 to A162, A144, A145) ----
    one('ldi r3,0x00', w('0001 011 0 00000000'), after=dict(r3=0x00))            # flags kept
    one('ldi r3,0xFF', w('0001 011 0 11111111'), after=dict(r3=0xFF))
    one('ldi r1,8 (0x1208, O397)', 0x1208, after=dict(r1=0x08))
    one('addi 0x10+0x05', w('0010 000 0 00000101'), after=dict(r0=0x15, z=0, c=0))
    one('addi 0xFF+0x01', w('0010 000 0 00000001'), dict(r0=0xFF), after=dict(r0=0x00, z=1, c=1))
    one('addi 0xFF+0xFF', w('0010 111 0 11111111'), dict(r7=0xFF), after=dict(r7=0xFE, z=0, c=1))
    one('addi 0x00+0x00', w('0010 111 0 00000000'), dict(r7=0x00), after=dict(r7=0x00, z=1, c=0))
    one('cmpi equal', w('0011 010 0 00110010'), after=dict(z=1, c=0))            # r2 = 0x32: Z=1, C=0 (A145)
    one('cmpi below', w('0011 010 0 00110011'), after=dict(z=0, c=1))            # 0x32 < 0x33: borrow
    one('cmpi above', w('0011 010 0 00110001'), after=dict(z=0, c=0))
    one('cmpi 0,0xFF', w('0011 010 0 11111111'), dict(r2=0x00), after=dict(z=0, c=1))
    one('cmpi 0xFF,0', w('0011 010 0 00000000'), dict(r2=0xFF), after=dict(z=0, c=0))

    # ---- ALU, rd in bits 11:9 and rs in bits 8:6 (A163, A145) ----
    one('mov r1,r2', w('0100 001 010 00 0 000'), after=dict(r1=0x32, z=0))       # C kept
    one('mov of 0', w('0100 001 010 00 0 000'), dict(r2=0), after=dict(r1=0, z=1))
    one('mov r7,r0', w('0100 111 000 00 0 000'), after=dict(r7=0x10, z=0))
    one('mov, bit 5 ignored', w('0100 001 010 10 0 000'), after=dict(r1=0x32, z=0))   # A192
    one('add 0x7F+0x01', w('0100 001 010 00 0 001'), dict(r1=0x7F, r2=0x01), after=dict(r1=0x80, z=0, c=0))
    one('add 0x80+0x80', w('0100 001 010 00 0 001'), dict(r1=0x80, r2=0x80), after=dict(r1=0x00, z=1, c=1))
    one('add 0xFF+0xFF', w('0100 001 010 00 0 001'), dict(r1=0xFF, r2=0xFF), after=dict(r1=0xFE, z=0, c=1))
    one('add rd,rd', w('0100 011 011 00 0 001'), after=dict(r3=0x86, z=0, c=0))  # 0x43 + 0x43
    one('sub equal', w('0100 001 010 00 0 010'), dict(r1=0x55, r2=0x55), after=dict(r1=0x00, z=1, c=0))
    one('sub 0x00-0x01', w('0100 001 010 00 0 010'), dict(r1=0x00, r2=0x01), after=dict(r1=0xFF, z=0, c=1))
    one('sub 0x80-0x7F', w('0100 001 010 00 0 010'), dict(r1=0x80, r2=0x7F), after=dict(r1=0x01, z=0, c=0))
    one('sub, bit 5 ignored', w('0100 001 010 10 0 010'), dict(r1=0x80, r2=0x7F), after=dict(r1=0x01, z=0, c=0))
    one('and', w('0100 001 010 00 0 011'), dict(r1=0xF0, r2=0x3C), after=dict(r1=0x30, z=0))
    one('and to 0', w('0100 001 010 00 0 011'), dict(r1=0xF0, r2=0x0F), after=dict(r1=0x00, z=1))
    one('or', w('0100 001 010 00 0 100'), dict(r1=0xF0, r2=0x3C), after=dict(r1=0xFC, z=0))
    one('or to 0', w('0100 001 010 00 0 100'), dict(r1=0, r2=0), after=dict(r1=0x00, z=1))
    one('xor', w('0100 001 010 00 0 101'), dict(r1=0xF0, r2=0x3C), after=dict(r1=0xCC, z=0))
    one('xor rd,rd', w('0100 001 001 00 0 101'), after=dict(r1=0x00, z=1))
    one('shl 0x81', w('0100 100 000 00 0 110'), dict(r4=0x81), after=dict(r4=0x02, z=0, c=1))
    one('shl 0x80', w('0100 100 000 00 0 110'), dict(r4=0x80), after=dict(r4=0x00, z=1, c=1))
    one('shl 0x7F', w('0100 100 000 00 0 110'), dict(r4=0x7F), after=dict(r4=0xFE, z=0, c=0))
    one('shr 0x81', w('0100 100 000 00 0 111'), dict(r4=0x81), after=dict(r4=0x40, z=0, c=1))
    one('shr 0x01', w('0100 100 000 00 0 111'), dict(r4=0x01), after=dict(r4=0x00, z=1, c=1))
    one('shr 0xFE', w('0100 100 000 00 0 111'), dict(r4=0xFE), after=dict(r4=0x7F, z=0, c=0))
    one('cmp equal', w('0100 001 010 00 1 010'), dict(r1=0x55, r2=0x55), after=dict(z=1, c=0))
    one('cmp below', w('0100 001 010 00 1 010'), dict(r1=0x54, r2=0x55), after=dict(z=0, c=1))
    one('cmp above', w('0100 001 010 00 1 010'), dict(r1=0xFF, r2=0x00), after=dict(z=0, c=0))
    one('test hit', w('0100 001 010 00 1 011'), dict(r1=0x81, r2=0x80), after=dict(z=0))
    one('test miss', w('0100 001 010 00 1 011'), dict(r1=0x7F, r2=0x80), after=dict(z=1))

    # ---- extended ALU (A200 to A206) ----
    one('adc 0xFF+0x00+1', 0x4011 | 1 << 9 | 2 << 6, dict(r1=0xFF, r2=0x00, c=1), after=dict(r1=0x00, z=1, c=1))
    one('adc 0xFF+0xFF+1', 0x4011 | 1 << 9 | 2 << 6, dict(r1=0xFF, r2=0xFF, c=1), after=dict(r1=0xFF, z=0, c=1))
    one('adc 0x7F+0x00+0', 0x4011 | 1 << 9 | 2 << 6, dict(r1=0x7F, r2=0x00, c=0), after=dict(r1=0x7F, z=0, c=0))
    one('sbc 0x00-0x00-1', 0x4012 | 1 << 9 | 2 << 6, dict(r1=0x00, r2=0x00, c=1), after=dict(r1=0xFF, z=0, c=1))
    one('sbc 0x00-0xFF-1', 0x4012 | 1 << 9 | 2 << 6, dict(r1=0x00, r2=0xFF, c=1), after=dict(r1=0x00, z=1, c=1))
    one('sbc 0x80-0x7F-1', 0x4012 | 1 << 9 | 2 << 6, dict(r1=0x80, r2=0x7F, c=1), after=dict(r1=0x00, z=1, c=0))
    one('sbc 0x80-0x7F-0', 0x4012 | 1 << 9 | 2 << 6, dict(r1=0x80, r2=0x7F, c=0), after=dict(r1=0x01, z=0, c=0))
    one('cpc 0x20-0x20-1', 0x401A | 1 << 9 | 2 << 6, dict(r1=0x20, r2=0x20, c=1), after=dict(z=0, c=1))
    one('cpc 0x20-0x20-0', 0x401A | 1 << 9 | 2 << 6, dict(r1=0x20, r2=0x20, c=0), after=dict(z=1, c=0))
    one('rlc 0x80, C=0', 0x4016 | 5 << 9, dict(r5=0x80, c=0), after=dict(r5=0x00, z=1, c=1))
    one('rlc 0x40, C=1', 0x4016 | 5 << 9, dict(r5=0x40, c=1), after=dict(r5=0x81, z=0, c=0))
    one('rrc 0x01, C=0', 0x4017 | 5 << 9, dict(r5=0x01, c=0), after=dict(r5=0x00, z=1, c=1))
    one('rrc 0x02, C=1', 0x4017 | 5 << 9, dict(r5=0x02, c=1), after=dict(r5=0x81, z=0, c=0))
    one('par odd', 0x401B | 1 << 9 | 2 << 6, dict(r1=0xFF, r2=0x07), after=dict(z=0, c=1))         # three ones
    one('par even', 0x401B | 1 << 9 | 2 << 6, dict(r1=0xFF, r2=0x81), after=dict(z=0, c=0))        # two ones
    one('par of 0', 0x401B | 1 << 9 | 2 << 6, dict(r1=0xF0, r2=0x0F), after=dict(z=1, c=0))
    one('mov with bit 4, odd', 0x4010 | 1 << 9 | 2 << 6, dict(r2=0x01), after=dict(r1=0x01, z=0, c=1))
    one('mov with bit 4, 0', 0x4010 | 1 << 9 | 2 << 6, dict(r2=0x00), after=dict(r1=0x00, z=1, c=0))
    one('or with bit 4', 0x4014 | 1 << 9 | 2 << 6, dict(r1=0x03, r2=0x04), after=dict(r1=0x07, z=0, c=1))
    one('xor with bit 4', 0x4015 | 1 << 9 | 2 << 6, dict(r1=0x03, r2=0x05), after=dict(r1=0x06, z=0, c=0))
    one('and with bit 4 (A145)', 0x4013 | 1 << 9 | 2 << 6, dict(r1=0x0F, r2=0x38), after=dict(r1=0x08, z=0, c=1))

    one('mov with bit 4, two ones', 0x4010 | 1 << 9 | 2 << 6, dict(r2=0x81), after=dict(r1=0x81, z=0, c=0))
    one('mov with bit 4, eight ones', 0x4010 | 1 << 9 | 2 << 6, dict(r2=0xFF), after=dict(r1=0xFF, z=0, c=0))
    one('and with bit 4, two ones', 0x4013 | 1 << 9 | 2 << 6, dict(r1=0x0F, r2=0x3C), after=dict(r1=0x0C, z=0, c=0))
    one('and with bit 4, 0', 0x4013 | 1 << 9 | 2 << 6, dict(r1=0x0F, r2=0x70), after=dict(r1=0x00, z=1, c=0))
    one('or with bit 4, two ones', 0x4014 | 1 << 9 | 2 << 6, dict(r1=0x40, r2=0x02), after=dict(r1=0x42, z=0, c=0))
    one('or with bit 4, 0', 0x4014 | 1 << 9 | 2 << 6, dict(r1=0x00, r2=0x00), after=dict(r1=0x00, z=1, c=0))
    one('xor with bit 4, three ones', 0x4015 | 1 << 9 | 2 << 6, dict(r1=0x70, r2=0x00), after=dict(r1=0x70, z=0, c=1))
    one('xor with bit 4, 0', 0x4015 | 1 << 9 | 2 << 6, dict(r1=0x70, r2=0x70), after=dict(r1=0x00, z=1, c=0))
    one('par of eight ones', 0x401B | 1 << 9 | 2 << 6, dict(r1=0xFF, r2=0xFF), after=dict(z=0, c=0))
    # LIN parity bits (A211), masks 0x17 and 0x3A; identifier 0x3C: & 0x17 = 0001 0100 (even), & 0x3A = 0011 1000 (odd)
    one('par with mask 0x17', 0x401B | 1 << 9 | 2 << 6, dict(r1=0x3C, r2=0x17), after=dict(z=0, c=0))
    one('par with mask 0x3A', 0x401B | 1 << 9 | 2 << 6, dict(r1=0x3C, r2=0x3A), after=dict(z=0, c=1))

    # ---- branches (A166, A371): the target takes the segment of the PC ----
    one('jmp 0x1FF', w('0101 000 111111111'), after=dict(pc=0x1FF))
    one('jmp 1 (0x5001, O407)', 0x5001, after=dict(pc=0x001))
    one('jmp in segment 1', w('0101 000 000000000'), dict(pc=0x3FF), after=dict(pc=0x200))
    one('jz taken', w('0101 001 100000001'), dict(z=1), after=dict(pc=0x101))
    one('jz not taken', w('0101 001 100000001'), dict(z=0))
    one('jnz taken', w('0101 010 100000001'), dict(z=0), after=dict(pc=0x101))
    one('jnz not taken', w('0101 010 100000001'), dict(z=1))
    one('jc taken', w('0101 011 100000001'), dict(c=1), after=dict(pc=0x101))
    one('jc not taken', w('0101 011 100000001'), dict(c=0))
    one('jnc taken', w('0101 100 100000001'), dict(c=0), after=dict(pc=0x101))
    one('jnc not taken', w('0101 100 100000001'), dict(c=1))
    one('call', w('0101 101 000010000'), after=dict(pc=0x010, ret=0x0A6))
    one('call in segment 1', w('0101 101 000010000'), dict(pc=0x2A5), after=dict(pc=0x210, ret=0x2A6))
    one('call at word 511', w('0101 101 000010000'), dict(pc=0x1FF), after=dict(pc=0x010, ret=0x000))
    one('ret, 10 bits', 0x5C00, after=dict(pc=0x2C7))                            # from segment 0 into segment 1
    one('nop at word 511', 0x0000, dict(pc=0x1FF), after=dict(pc=0x000))         # A371
    one('nop at word 1023', 0x0000, dict(pc=0x3FF), after=dict(pc=0x200))
    one('jtab + 0', 0x5E00 | 3 << 6, dict(r3=0x00), after=dict(pc=0x0A6))        # A207
    one('jtab + 255', 0x5E00 | 3 << 6, dict(r3=0xFF), after=dict(pc=0x1A5))
    one('jtab across word 511', 0x5E00 | 3 << 6, dict(r3=0x02, pc=0x1FE), after=dict(pc=0x001))
    one('jtab across word 1023', 0x5E00 | 3 << 6, dict(r3=0xFF, pc=0x3FF), after=dict(pc=0x2FF))
    one('djnz to 1', w('0110 001 000000101'), dict(r1=2), after=dict(r1=1, pc=0x005))        # the word of O403
    one('djnz to 0', 0x6205, dict(r1=1), after=dict(r1=0))
    one('djnz from 0', 0x6205, dict(r1=0), after=dict(r1=0xFF, pc=0x005))
    one('djnz in segment 1', w('0110 001 111111111'), dict(r1=0x80, pc=0x200), after=dict(r1=0x7F, pc=0x3FF))
    one('ljmp 0x3FF', w('1111 10 1111111111'), after=dict(pc=0x3FF))             # A372
    one('ljmp 0', w('1111 10 0000000000'), dict(pc=0x3FF), after=dict(pc=0x000))
    one('lcall 0x200', w('1111 11 1000000000'), after=dict(pc=0x200, ret=0x0A6))
    one('lcall at word 511', w('1111 11 1000000000'), dict(pc=0x1FF), after=dict(pc=0x200, ret=0x000))
    ck.run('call and ret', {0x000: 0xFC00 | 0x210, 0x210: w('0001 000 0 00000111'), 0x211: 0x5C00, 0x001: 0x5C00}, 4,
           want=dict(pc=0x001, ret=0x001, r0=7))                                 # lcall 0x210; ldi r0,7; ret; ret again
    # 16-bit sum (A211): 0x12FF + 0x0101 = 0x1400; r1:r0 + r3:r2
    ck.run('add lo; adc hi', [w('0100 000 010 00 0 001'), 0x4011 | 1 << 9 | 3 << 6], 2,
           dict(r0=0xFF, r1=0x12, r2=0x01, r3=0x01), want=dict(r0=0x00, r1=0x14, z=0, c=0))
    # unsigned 16-bit compare (A211): 0x0100 below 0x0101 gives C = 1, Z of the high byte
    ck.run('cmp lo; cpc hi', [w('0100 000 010 00 1 010'), 0x401A | 1 << 9 | 3 << 6], 2,
           dict(r0=0x00, r1=0x01, r2=0x01, r3=0x01), want=dict(c=1, z=0))
    ck.run('shl lo; rlc hi', [w('0100 000 000 00 0 110'), 0x4016 | 1 << 9], 2, dict(r0=0x80, r1=0x41),
           want=dict(r0=0x00, r1=0x83, c=0, z=0))
    crc_cases(ck)


def crc_cases(ck):
    one = ck.one
    one('crcset', w('1110 001 010 01 0 000'), after=dict(crc=0x2132))            # {r1, r2} (A130)
    one('crcpoly', w('1110 001 010 01 1 000'), after=dict(poly=0x2132))
    one('crcgh', w('1110 011 000 10 0 000'), after=dict(r3=0x1D))                # A131
    one('crcgl', w('1110 011 000 10 1 000'), after=dict(r3=0x0F))
    # one bit: the bit that leaves (0) xor the bit fed (1) = 1, so 0x1D0F << 1 = 0x3A1E, xor 0x8005 = 0xBA1B
    one('crc rd,1 with a 1', w('1110 001 0 0000 0 000'), dict(r1=0x01), after=dict(crc=0xBA1B))
    one('crc rd,1 with a 0', w('1110 001 0 0000 0 000'), dict(r1=0xFE), after=dict(crc=0x3A1E))
    # LSB first: the bit that leaves is 1; fed 1 gives 0, so 0x1D0F >> 1 = 0x0E87; fed 0 gives 1: xor 0x8005 = 0x8E82
    one('crc.lsb rd,1 with a 1', w('1110 001 0 0000 1 000'), dict(r1=0x01), after=dict(crc=0x0E87))
    one('crc.lsb rd,1 with a 0', w('1110 001 0 0000 1 000'), dict(r1=0xFE), after=dict(crc=0x8E82))
    # n = 2, MSB first: rd[1] then rd[0]. Register 0, polynomial 0x8005, bits 1, 0:
    # 0 -> 0x8005 -> (0x8005 << 1 = 0x000A) xor 0x8005 = 0x800F. Bits 0, 1: 0 -> 0 -> 0x8005
    one('crc rd,2: rd[1] first', w('1110 001 0 0000 0 001'), dict(r1=0x02, crc=0), after=dict(crc=0x800F))
    one('crc rd,2: rd[0] last', w('1110 001 0 0000 0 001'), dict(r1=0x01, crc=0), after=dict(crc=0x8005))
    # n = 2, LSB first with 0xA001: bits 1, 0: 0 -> 0xA001 -> 0x5000 xor 0xA001 = 0xF001; bits 0, 1: 0 -> 0 -> 0xA001
    one('crc.lsb rd,2: rd[0] first', w('1110 001 0 0000 1 001'), dict(r1=0x01, crc=0, poly=0xA001), after=dict(crc=0xF001))
    one('crc.lsb rd,2: rd[1] last', w('1110 001 0 0000 1 001'), dict(r1=0x02, crc=0, poly=0xA001), after=dict(crc=0xA001))
    # The check values of the CRC catalogue for the text "123456789"; register and polynomial as in A300 and A301.
    text = b'123456789'
    for name, lsb, poly, init, final in (('CRC-16/CCITT', 0, 0x1021, 0xFFFF, 0x29B1),
                                         ('CRC-15/CAN', 0, 0x8B32, 0x0000, 0x059E << 1),
                                         ('CRC-16/USB', 1, 0xA001, 0xFFFF, 0xB4C8 ^ 0xFFFF),
                                         ('CRC-5/USB', 1, 0x0014, 0x001F, 0x19 ^ 0x1F)):
        prog = [w('0001 001 0 ' + format(b, '08b')) if i == 0 else 0xE200 | lsb << 3 | 7 for b in text for i in (0, 1)]
        ck.run(name + ' of 123456789', prog, len(prog), dict(crc=init, poly=poly), want=dict(crc=final))
    # the same byte in two parts: 5 bits and 3 bits (MSB first: the high bits first, so rd is shifted by hand)
    # 0x31 = 00110 001: r1 = 00110 = 0x06 with n = 5, then r1 = 001 with n = 3, from 0xFFFF with 0x1021: 0xC782
    ck.run('crc in two parts', [0x1206, 0xE200 | 4, 0x1201, 0xE200 | 2], 4, dict(crc=0xFFFF, poly=0x1021), want=dict(crc=0xC782))
    ck.run('crc in one part', [0x1231, 0xE200 | 7], 2, dict(crc=0xFFFF, poly=0x1021), want=dict(crc=0xC782))
