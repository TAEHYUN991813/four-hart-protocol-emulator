# FIFO, 공유 메모리, launcher, 지연선, 캡처, 프레임 선, Protocol Block 요청의 손계산 시험 사례
"""Everything an instruction asks of the units outside the hart. A = architecture.md, B = pblock.md, D = dly.md,
T = tickgen.md. BEFORE of isa_check.py has r0 0x10, r1 0x21, r2 0x32, r3 0x43, r4 0x54, r5 0x65, r6 0x76, r7 0x87, PC 0x0A5."""
from isa_check import w

PC = 0x0A5


def cases(ck):
    fifos(ck)
    memory(ck)
    launcher(ck)
    frame_line(ck)


def fifos(ck):
    one, run = ck.one, ck.run
    # ---- host FIFO: 1011 ddd0 0000 00nx (A124, A146, A177) ----
    rxb, txb = w('1011 011 0 0000 0000'), w('1011 111 0 0000 0001')              # rxb r3, txb r7
    one('rxb: a byte', rxb, world=dict(in_empty=0, in_data=0xC7), after=dict(r3=0xC7, z=0), ask=dict(in_pop=1))
    one('rxb: empty', rxb, world=dict(in_empty=1, in_data=0xC7), after=dict(pc=PC), ends=0)
    one('rxb: empty, the timer counts', rxb, dict(count=1), after=dict(pc=PC, count=0), ends=0)                       # A148
    one('rxb.nb: a byte', rxb + 2, world=dict(in_empty=0, in_data=0x00), after=dict(r3=0x00, z=0), ask=dict(in_pop=1))
    one('rxb.nb: empty', rxb + 2, world=dict(in_empty=1, in_data=0xC7), after=dict(z=1))                              # CHOICE 18
    one('txb: room', txb, after=dict(z=0), ask=dict(out_push=1, fifo_data=0x87))
    one('txb: full', txb, world=dict(out_full=1), after=dict(pc=PC), ends=0)
    one('txb.nb: room', txb + 2, after=dict(z=0), ask=dict(out_push=1, fifo_data=0x87))
    one('txb.nb: full', txb + 2, world=dict(out_full=1), after=dict(z=1))
    # ---- peer FIFO: bit 2 (A383) ----
    one('rxp: a byte', rxb + 4, world=dict(peer_empty=0, peer_data=0x9C), after=dict(r3=0x9C, z=0), ask=dict(peer_pop=1))
    one('rxp: empty, the host FIFO is not', rxb + 4, world=dict(in_empty=0, peer_empty=1), after=dict(pc=PC), ends=0)
    one('rxp.nb: a byte', rxb + 6, world=dict(peer_empty=0, peer_data=0x9C), after=dict(r3=0x9C, z=0), ask=dict(peer_pop=1))
    one('rxp.nb: empty', rxb + 6, world=dict(in_empty=0), after=dict(z=1))
    one('txp: room', txb + 4, world=dict(out_full=1), after=dict(z=0), ask=dict(peer_push=1, fifo_data=0x87))
    one('txp: full', txb + 4, world=dict(peer_full=1), after=dict(pc=PC), ends=0)
    one('txp.nb: room', txb + 6, after=dict(z=0), ask=dict(peer_push=1, fifo_data=0x87))
    one('txp.nb: full', txb + 6, world=dict(peer_full=1), after=dict(z=1))
    # rxb r0; txb r0; txp r0; jmp 0, and at the end it waits in rxb
    run('echo of 3 bytes', [0xB000, 0xB001, 0xB005, 0x5000], 20, fifo_in=(0x00, 0x7F, 0xFF), want=dict(pc=0, r0=0xFF))
    ck.same('echo of 3 bytes', (ck.fout, ck.pout), ([0x00, 0x7F, 0xFF], [0x00, 0x7F, 0xFF]))


def memory(ck):
    one, run = ck.one, ck.run

    def ld(name, word, addr, **state):
        """A load: the request in clock A, and the byte in rd after clock B (A284, A285)."""
        one(name, word, state, dict(mem_rdata=0xE9), dict(r3=0xE9), ask=dict(mem=1, mem_we=0, mem_addr=addr))

    def st(name, word, addr, drop, **state):
        """A store of r7 = 0x87, with the frame buffer free and then locked: drop = 1 if the rule covers the address."""
        one(name, word, state, ask=dict(mem=1, mem_we=1, mem_addr=addr, mem_wdata=0x87))
        one(name + ', frame buffer locked', word, state, dict(fb_locked=1),
            ask=dict(mem=1, mem_we=1, mem_addr=addr, mem_wdata=0x87, mem_drop=drop))

    # ---- the map of ld and st (A268 to A270, A282): 0x00 to 0x1F, 0x20 to 0x9F, 0xA0 to 0xFF ----
    a = w('1101 011 0 0000 0000')                                                # ld r3,0
    for addr, byte in ((0x00, 0x000), (0x1F, 0x01F), (0x20, 0x200), (0x7F, 0x25F)):
        ld('ld r3,0x%02X' % addr, a + addr, byte)
    for addr, byte in ((0x00, 0x000), (0x1F, 0x01F), (0x20, 0x200), (0x7F, 0x25F), (0x80, 0x260), (0x9F, 0x27F), (0xA0, 0x020),
                       (0xFF, 0x07F)):
        ld('ld r3,[r2] at 0x%02X' % addr, w('1101 011 0 1000 0010'), byte, r2=addr)
    one('ld r3,[r3]', w('1101 011 0 1000 0011'), dict(r3=0x05), dict(mem_rdata=0xE9), dict(r3=0xE9), ask=dict(mem=1, mem_addr=0x005))
    a = w('1101 111 1 0000 0000')                                                # st r7,0
    for addr, byte, drop in ((0x00, 0x000, 0), (0x1F, 0x01F, 0), (0x20, 0x200, 1), (0x7F, 0x25F, 1)):
        st('st r7,0x%02X' % addr, a + addr, byte, drop)
    for addr, byte, drop in ((0x1F, 0x01F, 0), (0x20, 0x200, 1), (0x9F, 0x27F, 1), (0xA0, 0x020, 0), (0xFF, 0x07F, 0)):
        st('st r7,[r2] at 0x%02X' % addr, w('1101 111 1 1000 0010'), byte, drop, r2=addr)
    one('ld of a locked frame buffer', w('1101 011 0 0010 0000'), world=dict(fb_locked=1, mem_rdata=0xE9), after=dict(r3=0xE9),
        ask=dict(mem=1, mem_addr=0x200))

    # ---- ldx, stx (A373): 1111 0ddd wpp0 0aaa ----
    for page, off, byte in ((0, 0x00, 0x000), (0, 0xFF, 0x0FF), (1, 0x20, 0x120), (2, 0x7F, 0x27F), (3, 0xFF, 0x3FF)):
        ld('ldx r3,%d:[r2] at 0x%02X' % (page, off), w('1111 0011 0000 0010') | page << 5, byte, r2=off)
        st('stx r7,%d:[r2] at 0x%02X' % (page, off), w('1111 0111 1000 0010') | page << 5, byte, page >> 1, r2=off)

    # ---- the port is refused: one tick more, only the timer moves, the steal flag (A287) ----
    for name, word, we in (('ld', w('1101 011 0 0000 0101'), 0), ('st', w('1101 111 1 0000 0101'), 1),
                           ('ld [r]', w('1101 011 0 1000 0010'), 0), ('st [r]', w('1101 111 1 1000 0010'), 1),
                           ('ldx', w('1111 0011 0000 0010'), 0), ('stx', w('1111 0111 1000 0010'), 1)):
        one(name + ' refused', word, dict(r2=0x05), dict(mem_refused=1, mem_rdata=0xE9), dict(pc=PC), ends=0,
            ask=dict(mem=1, mem_we=we, mem_addr=0x005, steal=1))
    one('refused, but no load', 0, world=dict(mem_refused=1))

    # st r7,0x10; ld r1,0x10; mov r2,r1 (the next instruction reads the loaded byte, A285); ldx r4,0:[r0] with r0 = 0x10
    run('store and load', [w('1101 111 1 0001 0000'), w('1101 001 0 0001 0000'), w('0100 010 001 00 0 000'), 0xF400], 4,
        dict(r0=0x10, r7=0xA5), want=dict(r1=0xA5, r2=0xA5, r4=0xA5))
    # st to 0xA0 is byte 32: ldx page 0 at 0x20; st to 0x20 is the frame buffer: ldx page 2 at 0
    run('two views of a byte', [w('1101 111 1 1000 0000'), w('1101 110 1 0010 0000'), 0xF100 | 1, 0xF240 | 2], 4,
        dict(r0=0xA0, r1=0x20, r2=0x00, r7=0x11, r6=0x22), want=dict(r1=0x11, r2=0x22))


def launcher(ck):
    one = ck.one
    # ---- plaunch pin,val,off: 1100 pppv 0iii iiii; plaunchr: 1100 pppv 1000 0rrr (A125, A178, A179) ----
    for off, byte in ((-64, 0xC0), (-1, 0xFF), (0, 0x00), (63, 0x3F)):
        one('plaunch 5,1,%d' % off, w('1100 101 1 0000 0000') | off & 0x7F, ask=dict(arm=1, arm_pin=5, arm_val=1, arm_off=byte))
    one('plaunch 7,0,1', w('1100 111 0 0000 0001'), ask=dict(arm=1, arm_pin=7, arm_val=0, arm_off=0x01))
    one('plaunch while one is pending', w('1100 101 1 0000 0000'), world=dict(pel_busy=1), after=dict(pc=PC), ends=0)
    for off in (0x80, 0x7F, 0xFF):                                               # -128, 127, -1
        one('plaunchr 0,1,r2 of 0x%02X' % off, w('1100 000 1 1000 0010'), dict(r2=off), ask=dict(arm=1, arm_pin=0, arm_val=1, arm_off=off))
    one('plaunchr while one is pending', w('1100 000 1 1000 0010'), world=dict(pel_busy=1), after=dict(pc=PC), ends=0)
    # ---- pelsel[.oe] pin,pol: 0000 000p ppoe 0111 (A126, A159) ----
    one('pelsel 5,1', w('0000 000 101 1 0 0111'), ask=dict(pelsel=1, pelsel_pin=5, pelsel_pol=1, pelsel_oe=0))
    one('pelsel 0,0', w('0000 000 000 0 0 0111'), ask=dict(pelsel=1, pelsel_pin=0, pelsel_pol=0, pelsel_oe=0))
    one('pelsel 1,0', w('0000 000 001 0 0 0111'), ask=dict(pelsel=1, pelsel_pin=1, pelsel_pol=0, pelsel_oe=0))
    one('pelsel 6,1', w('0000 000 110 1 0 0111'), ask=dict(pelsel=1, pelsel_pin=6, pelsel_pol=1, pelsel_oe=0))
    one('pelsel.oe 2,0', w('0000 000 010 0 1 0111'), world=dict(pel_busy=1), ask=dict(pelsel=1, pelsel_pin=2, pelsel_pol=0, pelsel_oe=1))
    # ---- pelper, dlyr.cal: 1111 0ddd 0100 1sss (A337, D72) ----
    per = dict(per=0x5A3C7E, cal=0x9D)
    for s, v in ((1, 0x7E), (2, 0x3C), (3, 0x5A), (0, 0x9D), (4, 0x9D), (5, 0x9D), (6, 0x9D), (7, 0x9D)):
        one('pelper or dlyr.cal, sss = %d' % s, w('1111 0011 0100 1000') | s, world=per, after=dict(r3=v))
    one('pelper hi, the largest', w('1111 0011 0100 1011'), world=dict(per=0x7FFFFF), after=dict(r3=0x7F))
    # ---- dlyr, dlyw (D70, D71) ----
    for sel in range(8):
        one('dlyr r3,%d' % sel, w('1111 0011 0000 1000') | sel, world=dict(dly=0xB7A695843322110F), after=dict(
            r3=(0x0F, 0x11, 0x22, 0x33, 0x84, 0x95, 0xA6, 0xB7)[sel]))
        one('dlyw %d,r7' % sel, w('1111 0111 1000 1000') | sel, ask=dict(dly=1, dly_sel=sel, dly_data=0x87))
    # ---- capture (A157, A307, A406) ----
    one('capon', 0x0005, ask=dict(cap_on=1))
    one('capoff', 0x0006, ask=dict(cap_off=1))


def frame_line(ck):
    one = ck.one
    own, other = dict(pb_owner=1), dict(pb_owner=0)
    # ---- rxarm, txframe, rxwait, rxbytes (A128, A157, A158, A428) ----
    txframe, rxbytes = w('0000 111 0 0000 1001'), w('0000 011 0 0000 1011')
    one('rxarm', 0x0008, world=own, ask=dict(rx_arm=1))
    one('rxarm while a frame is sent', 0x0008, world=dict(own, tx_busy=1), after=dict(pc=PC), ends=0)
    one('rxarm, not the owner', 0x0008, world=dict(other, tx_busy=1))
    one('txframe r7', txframe, world=own, ask=dict(tx_frame=1, tx_len=0x87))
    one('txframe while a frame is sent', txframe, world=dict(own, tx_busy=1), after=dict(pc=PC), ends=0)
    one('txframe, not the owner', txframe, world=dict(other, tx_busy=1))
    one('rxwait: receiving', 0x000A, world=dict(own, rx_busy=1), after=dict(pc=PC), ends=0)
    one('rxwait: a good frame', 0x000A, world=dict(own, rx_good=1), after=dict(z=0))
    one('rxwait: a bad frame', 0x000A, world=own, after=dict(z=1))
    one('rxwait, not the owner', 0x000A, world=dict(other, rx_busy=1, rx_good=1), after=dict(z=1))
    for n, v in ((0, 0), (1, 1), (255, 255), (256, 255), (1024, 255), (2047, 255)):
        one('rxbytes of %d' % n, rxbytes, world=dict(own, rx_len=n), after=dict(r3=v))
    one('rxbytes, not the owner', rxbytes, world=dict(other, rx_len=64), after=dict(r3=0))

    # ---- pbread[.nb] rd,sel: 1111 0ddd 0nS1 cccc; pbwrite[.nb] sel,rs: 1111 0sss 1nS1 cccc (B206, B207) ----
    rd, wr = w('1111 0011 0001 0000'), w('1111 0111 1001 0000')
    for sel in (0, 15, 16, 31):
        bits = (sel & 16) << 1 | sel & 15
        one('pbread r3,%d' % sel, rd | bits, world=dict(own, pb_rdata=0x6B), after=dict(r3=0x6B, z=0), ask=dict(pb_rd=1, pb_nb=0, pb_sel=sel))
        one('pbwrite %d,r7' % sel, wr | bits, world=own, after=dict(z=0), ask=dict(pb_wr=1, pb_nb=0, pb_sel=sel, pb_wdata=0x87))
    nb, busy = 1 << 6, dict(own, pb_ready=0, pb_rdata=0x6B)
    one('pbread waits (B51)', rd, world=busy, after=dict(pc=PC), ends=0, ask=dict(pb_rd=1))
    one('pbwrite waits (B51)', wr, world=busy, after=dict(pc=PC), ends=0, ask=dict(pb_wr=1, pb_wdata=0x87))
    one('pbread.nb served', rd | nb, world=dict(own, pb_rdata=0x6B), after=dict(r3=0x6B, z=0), ask=dict(pb_rd=1, pb_nb=1))
    one('pbread.nb would stall: Z = 1, nothing done (B213)', rd | nb, world=busy, after=dict(z=1), ask=dict(pb_rd=1, pb_nb=1))
    one('pbwrite.nb served', wr | nb, world=own, after=dict(z=0), ask=dict(pb_wr=1, pb_nb=1))
    one('pbwrite.nb would stall', wr | nb, world=busy, after=dict(z=1), ask=dict(pb_wr=1, pb_nb=1))
    # the hart that is not the owner (B215): pbread writes 0, .nb sets Z = 1, neither stalls
    for ready in (0, 1):
        away = dict(other, pb_ready=ready, pb_rdata=0x6B)
        one('pbread, not the owner (CHOICE 24)', rd, world=away, after=dict(r3=0))
        one('pbread.nb, not the owner', rd | nb, world=away, after=dict(r3=0, z=1))
        one('pbwrite, not the owner (CHOICE 24)', wr, world=away)
        one('pbwrite.nb, not the owner', wr | nb, world=away, after=dict(z=1))
