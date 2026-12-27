# 핀 명령, .h 쓰기, twait.t, launcher 발사가 겹치는 경우의 손계산 시험 사례
"""Pin instructions, the late .h writes and launches that fire in clock A or B. A = architecture.md, I = isa3.md.
BEFORE of isa_check.py has out 0x5A = 0101 1010, oe 0x3C = 0011 1100; r1 0x21, r2 0x32, r3 0x43, r7 0x87."""
from isa_check import w


def low(p, h=0):
    return 0x7000 | h << 9 | p << 6


def high(p, h=0):
    return 0x7001 | h << 9 | p << 6


def rel(p, h=0):
    return 0x7003 | h << 9 | p << 6


def fire(clock, pin, val, oe=0):
    f = 'fire_' + clock
    return {f: 1, f + '_pin': pin, f + '_val': val, f + '_oe': oe}


def cases(ck):
    one, run = ck.one, ck.run

    # ---- one pin (A117, A147, A169) ----
    one('low 0 (0x7000, O393)', 0x7000, after=dict(out=0x5A, oe=0x3D))
    one('low 1', low(1), after=dict(out=0x58, oe=0x3E))
    one('low 7', low(7), dict(out=0xFF), after=dict(out=0x7F, oe=0xBC))
    one('high 0 (0x7001, O390)', 0x7001, after=dict(out=0x5B, oe=0x3D))
    one('high 7', high(7), after=dict(out=0xDA, oe=0xBC))
    one('rel 3', rel(3), after=dict(out=0x52, oe=0x34))
    one('rel 7, already released', rel(7), dict(out=0xDA), after=dict(out=0x5A, oe=0x3C))

    # ---- shout (A118, A170), CHOICE 26 for the enable bit ----
    one('shout r1,1: a 0', w('0111 001 001 00 1000'), after=dict(r1=0x42, out=0x58, oe=0x3E))
    one('shout r7,0: a 1', w('0111 111 000 00 1000'), after=dict(r7=0x0F, out=0x5B, oe=0x3D))
    one('shout.lsb r1,7: a 1', w('0111 001 111 00 1100'), after=dict(r1=0x90, out=0xDA, oe=0xBC))
    one('shout.lsb r2,6: a 0', w('0111 010 110 00 1100'), after=dict(r2=0x19, out=0x1A, oe=0x7C))
    one('shout.od r7,3: a 1 is rel', w('0111 111 011 00 1010'), after=dict(r7=0x0F, out=0x52, oe=0x34))
    one('shout.od r1,6: a 0 is low', w('0111 001 110 00 1010'), after=dict(r1=0x42, out=0x1A, oe=0x7C))
    one('shout.lsb.od r1,4: a 1 is rel', w('0111 001 100 00 1110'), after=dict(r1=0x90, out=0x4A, oe=0x2C))
    one('shout.lsb.od r2,0: a 0 is low', w('0111 010 000 00 1110'), after=dict(r2=0x19, out=0x5A, oe=0x3D))
    out = [t[0]['out'] & 1 for t in run('shout 0xA5, MSB first', [0x10A5] + [w('0111 000 000 00 1000')] * 8, 9, want=dict(r0=0xA5))]
    ck.same('shout 0xA5, MSB first', out[1:], [1, 0, 1, 0, 0, 1, 0, 1])
    out = [t[0]['out'] & 1 for t in run('shout 0xC1, LSB first', [0x10C1] + [0x700C] * 8, 9, want=dict(r0=0xC1))]
    ck.same('shout 0xC1, LSB first', out[1:], [1, 0, 0, 0, 0, 0, 1, 1])

    # ---- shin (A119, A146, A171), CHOICE 16 for the end where the bit goes in ----
    one('shin r1,5: high', w('0111 001 101 01 0000'), world=dict(pins=0x20), after=dict(r1=0x43, z=0))
    one('shin r1,5: low', w('0111 001 101 01 0000'), world=dict(pins=0xDF), after=dict(r1=0x42, z=1))
    one('shin.lsb r1,0: high', w('0111 001 000 01 0100'), world=dict(pins=0x01), after=dict(r1=0x90, z=0))
    one('shin.lsb r1,0: low', w('0111 001 000 01 0100'), world=dict(pins=0xFE), after=dict(r1=0x10, z=1))
    bits = [1, 0, 1, 1, 0, 0, 0, 1]                                              # 0xB1 MSB first, 0x8D LSB first
    run('shin 8 bits', [w('0111 010 011 01 0000')] * 8, 8, world=lambda t, st: dict(pins=bits[t] << 3), want=dict(r2=0xB1))
    run('shin.lsb 8 bits', [w('0111 010 011 01 0100')] * 8, 8, world=lambda t, st: dict(pins=bits[t] << 3), want=dict(r2=0x8D))

    # ---- whole port (A120, A172) ----
    one('rdp r3', w('0111 011 0 0001 1000'), world=dict(pins=0xA7), after=dict(r3=0xA7))
    one('rdp r3 of 0', w('0111 011 0 0001 1000'), world=dict(pins=0x00), after=dict(r3=0x00))
    one('wrp r7', w('0111 111 0 0010 0000'), after=dict(out=0x87))
    one('woe r7', w('0111 111 0 0010 1000'), after=dict(oe=0x87))
    one('gpo r7', w('0111 111 0 0011 0000'), ask=dict(gpo=1, gpo_data=0x07))
    one('gpo r6', w('0111 110 0 0011 0000'), ask=dict(gpo=1, gpo_data=0x36))
    one('gpi r3', w('0111 011 0 0011 1000'), world=dict(gpi=0x1F), after=dict(r3=0x1F))
    one('gpi r3 of 0', w('0111 011 0 0011 1000'), after=dict(r3=0x00))
    run('rel, then woe: driven low (A147)', [high(2), rel(2), 0x1004, w('0111 000 0 0010 1000')], 4, want=dict(out=0x00, oe=0x04))

    # ---- .h: nothing moves in clock A, the write lands at the end of clock B (I41) ----
    old = dict(a_out=0x5A, a_oe=0x3C)
    one('low.h 1', low(1, 1), after=dict(out=0x58, oe=0x3E, **old))
    one('high.h 0', high(0, 1), after=dict(out=0x5B, oe=0x3D, **old))
    one('rel.h 3', rel(3, 1), after=dict(out=0x52, oe=0x34, **old))
    one('shout.h r7,0: a 1', w('0111 111 000 00 1001'), after=dict(r7=0x0F, out=0x5B, oe=0x3D, **old))
    one('shout.lsb.h r2,6: a 0', w('0111 010 110 00 1101'), after=dict(r2=0x19, out=0x1A, oe=0x7C, **old))
    one('shout.od.h r7,3: a 1', w('0111 111 011 00 1011'), after=dict(r7=0x0F, out=0x52, oe=0x34, **old))
    one('shout.lsb.od.h r2,0: a 0', w('0111 010 000 00 1111'), after=dict(r2=0x19, out=0x5A, oe=0x3D, **old))
    one('wrp.h r7', w('0111 111 0 0010 0001'), after=dict(out=0x87, **old))
    one('woe.h r7', w('0111 111 0 0010 1001'), after=dict(oe=0x87, **old))
    one('.h lands when the run bit falls in between (CHOICE 19)', low(1, 1), world=dict(run_b=0), after=dict(out=0x58, oe=0x3E, tg_left=49, **old))

    # ---- twait.t (I11): 0000 1ppp 0000 0010 ----
    one('twait.t 3, period not over', 0x0802 | 3 << 8, dict(count=2), after=dict(pc=0x0A5, count=1), ends=0)
    one('twait.t 3', 0x0802 | 3 << 8, dict(count=1), after=dict(out=0x52, count=0x456))
    one('twait.t 0', 0x0802, dict(count=1), after=dict(out=0x5B, count=0x456))
    one('twait.t 7, late', 0x0802 | 7 << 8, dict(count=0), after=dict(out=0xDA, count=0x456, late=1))
    # I23, I55: twait.t and jmp make a half period of two ticks: tset 2; loop: twait.t 1; jmp loop
    tr = run('clock of 2 ticks', [0x9002, 0x0902, 0x5001], 11, want=dict(late=0))
    ck.same('clock of 2 ticks', [t[0]['out'] >> 1 & 1 for t in tr], [0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 1])
    launches(ck, old)


def launches(ck, old):
    one = ck.one

    # ---- a launch alone (A319, A323) ----
    one('launch in A', 0, world=fire('a', 2, 1), after=dict(out=0x5E))
    one('launch in A to 0', 0, world=fire('a', 6, 0), after=dict(out=0x1A))
    one('launch in A, pin released', 0, world=fire('a', 7, 1), after=dict(out=0xDA))
    one('launch in A to 0, pin enabled', 0, world=fire('a', 3, 0), after=dict(out=0x52))
    one('launch in A, enable bit', 0, world=fire('a', 7, 1, 1), after=dict(oe=0xBC))
    one('launch in A, enable bit to 0', 0, world=fire('a', 5, 0, 1), after=dict(oe=0x1C))
    one('launch in B', 0, world=fire('b', 2, 1), after=dict(out=0x5E, a_out=0x5A))
    one('launch in B, pin released', 0, world=fire('b', 7, 1), after=dict(out=0xDA, a_out=0x5A))
    one('launch in B to 0, pin enabled', 0, world=fire('b', 3, 0), after=dict(out=0x52, a_out=0x5A))
    one('no launch, fields set', 0, world=dict(fire_a=0, fire_a_pin=7, fire_a_val=1, fire_a_oe=1, fire_b=0, fire_b_pin=0, fire_b_val=1, fire_b_oe=1))
    one('launch in B, enable bit', 0, world=fire('b', 5, 0, 1), after=dict(oe=0x1C, a_oe=0x3C))
    one('launch with the hart stopped (A319)', 0, world=dict(fire('a', 2, 1), run=0, run_b=0),
        after=dict(out=0x5E, pc=0x0A5, count=0x123, tg_left=50), exec=0, ends=0)

    # ---- against a plain write in the clock of the launch: the launch wins for its bit (A319) ----
    one('low 0 and launch 0 to 1', low(0), world=fire('a', 0, 1), after=dict(out=0x5B, oe=0x3D))
    one('high 7 and launch 7 to 0', high(7), world=fire('a', 7, 0), after=dict(out=0x5A, oe=0xBC))
    one('low 0 and launch 2', low(0), world=fire('a', 2, 1), after=dict(out=0x5E, oe=0x3D))
    one('rel 3 and enable launch 3', rel(3), world=fire('a', 3, 1, 1), after=dict(out=0x52, oe=0x3C))
    one('shout r7,0 and launch 0 to 0', w('0111 111 000 00 1000'), world=fire('a', 0, 0), after=dict(r7=0x0F, out=0x5A, oe=0x3D))
    one('wrp r1 and launch 3', w('0111 001 0 0010 0000'), world=fire('a', 3, 1), after=dict(out=0x29))
    one('woe r1 and enable launch 3', w('0111 001 0 0010 1000'), world=fire('a', 3, 1, 1), after=dict(oe=0x29))
    one('woe r1 and launch 3 of the output', w('0111 001 0 0010 1000'), world=fire('a', 3, 0), after=dict(oe=0x21, out=0x52))
    one('twait.t 3 and launch 3 (CHOICE 27)', 0x0802 | 3 << 8, dict(count=1), fire('a', 3, 1), dict(out=0x5A, count=0x456))
    one('low 0, launch 0 one clock later', low(0), world=fire('b', 0, 1), after=dict(out=0x5B, a_out=0x5A, oe=0x3D))

    # ---- against a .h write: the held write lands later and wins under its mask (I43 to I46) ----
    one('low.h 0, launch 0 in A', low(0, 1), world=fire('a', 0, 1), after=dict(a_out=0x5B, a_oe=0x3C, out=0x5A, oe=0x3D))
    one('high.h 1, launch 1 in A', high(1, 1), world=fire('a', 1, 0), after=dict(a_out=0x58, a_oe=0x3C, out=0x5A, oe=0x3E))
    one('low.h 0, launch 0 in B', low(0, 1), world=fire('b', 0, 1), after=dict(out=0x5A, oe=0x3D, **old))
    one('low.h 0, launch 2 in A', low(0, 1), world=fire('a', 2, 1), after=dict(a_out=0x5E, a_oe=0x3C, out=0x5E, oe=0x3D))
    one('low.h 0, launch 2 in B', low(0, 1), world=fire('b', 2, 1), after=dict(out=0x5E, oe=0x3D, **old))
    # wrp.h r1: 0x5A to 0x21 changes bits 6, 5, 4, 3, 1, 0 and leaves 7 and 2
    wrp_h = w('0111 001 0 0010 0001')
    one('wrp.h, launch 2 in A: left as it was', wrp_h, world=fire('a', 2, 1), after=dict(a_out=0x5E, a_oe=0x3C, out=0x25))
    one('wrp.h, launch 7 in B: left as it was', wrp_h, world=fire('b', 7, 1), after=dict(out=0xA1, **old))
    one('wrp.h, launch 5 in A: changed', wrp_h, world=fire('a', 5, 0), after=dict(a_out=0x5A, a_oe=0x3C, out=0x21))
    one('wrp.h, launch 1 in B: changed', wrp_h, world=fire('b', 1, 1), after=dict(out=0x21, **old))
    # wrp.h r2: 0x5A to 0x32 leaves bits 7, 4, 2 and 1, of which 4 and 1 are 1
    wrp_h2 = w('0111 010 0 0010 0001')
    one('wrp.h, launch 4 in A to 0: left as it was, a 1', wrp_h2, world=fire('a', 4, 0), after=dict(a_out=0x4A, a_oe=0x3C, out=0x22))
    one('wrp.h, launch 1 in B to 0: left as it was, a 1', wrp_h2, world=fire('b', 1, 0), after=dict(out=0x30, **old))
    one('woe.h r1, launch 4 in A to 0', w('0111 001 0 0010 1001'), world=fire('a', 4, 0), after=dict(a_out=0x4A, a_oe=0x3C, out=0x4A, oe=0x21))
    one('woe.h r1, launch 2 in A', w('0111 001 0 0010 1001'), world=fire('a', 2, 1), after=dict(a_out=0x5E, a_oe=0x3C, out=0x5E, oe=0x21))
    # enable launches: they last one clock and are undone, on any pin (I46, A323)
    one('low.h 0, enable launch 6 in A', low(0, 1), world=fire('a', 6, 1, 1), after=dict(a_out=0x5A, a_oe=0x7C, out=0x5A, oe=0x3D))
    one('wrp.h, enable launch 5 in A', wrp_h, world=fire('a', 5, 0, 1), after=dict(a_out=0x5A, a_oe=0x1C, out=0x21, oe=0x3C))
    one('low.h 0, enable launch 6 in B (CHOICE 28)', low(0, 1), world=fire('b', 6, 1, 1), after=dict(out=0x5A, oe=0x3D, **old))
