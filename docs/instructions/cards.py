# 명령어마다 예제 한 줄, 실행 전 값, 실행 후 값, 쓰는 곳을 적은 카드 목록
# SPDX-License-Identifier: Apache-2.0
"""One card for every instruction of tools/peasm.py. check.py and test_cards.py run them; the tables of README.md are made from them.

before and after use the same words: r0 to r7, the flags Z and C, m5 = byte 5 of the data memory, P0 = the pin (in before: what the
other device drives; in after: what the chip drives, z = it lets go), gpo and gpi = the general pins, sent = the byte that the host gets.
What a card does not name in after must not change. Other keys:
  sub     lines after the program, such as a subroutine       setup   lines that run before the example
  probe   lines that run after it, to make a result visible   ticks   how long the example takes (default: one tick a line, None: not fixed)
  device  [(clocks after the start, pin, level)]              edge    clocks from the start to the change of P0
  width   clocks between the two changes of P0               late    the changes of P0 come in the probe lines
  given   what the reader must know before the example; the lines of setup make it so
  free    registers and flags that the probe lines use up    idiom   several lines that belong together
  host    bytes that the host sends                           core1   the program of the other core
  model   False: the reference model has no such block        see     no example of its own: where the instruction is used
"""
CARDS = []


def group(title, text):
    CARDS.append({"group": title, "text": text})


def card(name, does, example, before, after, use, **more):
    CARDS.append(dict(name=name, does=does, example=example.split(" / ") if example else [], before=before, after=after, use=use, **more))


group("Registers and memory", "Every hart has eight registers of one byte, r0 to r7. The two harts of a core share the data memory, at addresses 0 to 31 and 160 to 255. `ldx` and `stx` reach the whole shared memory of a core: 1 KB, as four pages of 256 bytes. The data memory is the first half of page 0, the frame buffer for packets the first half of page 2.")
card("ldi rd, n", "rd = n, a number from -128 to 255", "ldi r0, 25", "", "r0=25", "Constants, loop counters, start values")
card("mov rd, rs", "rd = rs", "mov r0, r1", "r1=7", "r0=7 Z=0", "Keep a copy before the original changes")
card("ld rd, addr", "rd = the byte at this address (0 to 127: data memory up to 31, then the frame buffer)", "ld r0, 5", "m5=42", "r0=42", "Settings that the host wrote, such as a bit time")
card("ld rd, [ra]", "rd = the byte whose address is in ra (0 to 255)", "ld r0, [r1]", "r1=5 m5=42", "r0=42", "Go through a list: load, add 1 to ra, repeat")
card("st rs, addr", "Store rs at this address (as `ld`)", "st r0, 6", "r0=9", "m6=9", "Results that the host reads later")
card("st rs, [ra]", "Store rs at the address in ra", "st r0, [r1]", "r0=9 r1=6", "m6=9", "Fill a buffer byte by byte")
card("ldx rd, p:[ra]", "rd = byte ra of page p (0 to 3) of the 1 KB memory", "ldx r0, 1:[r1]", "r1=3", "r0=77", "Long messages, tables of up to 256 bytes", given="byte 3 of page 1 is 77",
     setup="ldi r2, 77 / stx r2, 1:[r1] / ldi r2, 0xB2")
card("stx rs, p:[ra]", "Store rs as byte ra of page p", "stx r0, 1:[r1]", "r0=77 r1=3", "r2=77", "The same memory, written",
     probe="ldx r2, 1:[r1]", note="read back into r2")

group("Arithmetic", "One byte at a time. Z = 1 says that the result is 0. C is the carry of an addition or the borrow of a subtraction, and it links two bytes to a 16-bit number.")
card("add rd, rs", "rd = rd + rs; C = carry", "add r0, r1", "r0=200 r1=100", "r0=44 C=1 Z=0", "Sums, moving an address")
card("addi rd, n", "rd = rd + n; C = carry", "addi r0, 5", "r0=10", "r0=15 C=0 Z=0", "Step a pointer or a counter. n may be negative; then C = 0 says that the result went below 0")
card("adc rd, rs", "rd = rd + rs + C", "adc r0, r1", "r0=1 r1=2 C=1", "r0=4 C=0 Z=0", "High byte of a 16-bit sum, after `add` on the low bytes")
card("sub rd, rs", "rd = rd - rs; C = borrow", "sub r0, r1", "r0=10 r1=3", "r0=7 C=0 Z=0", "Differences, lengths")
card("sbc rd, rs", "rd = rd - rs - C", "sbc r0, r1", "r0=5 r1=2 C=1", "r0=2 C=0 Z=0", "High byte of a 16-bit difference, after `sub`")
card("cmp ra, rb", "Compare: flags of ra - rb, nothing written", "cmp r0, r1", "r0=3 r1=5", "C=1 Z=0", "Before a jump: Z = 1 equal, C = 1 ra is below rb")
card("cmpi rd, n", "Compare with a number", "cmpi r0, 8", "r0=8", "C=0 Z=1", "Which command is this? Is the counter at its end?")
card("cpc ra, rb", "Flags of ra - rb - C, nothing written", "cpc r0, r1", "r0=2 r1=2 C=1", "C=1 Z=0", "High byte of a 16-bit compare, after `cmp`. C answers for all 16 bits, Z only for the high byte")

group("Bits", "For masks, for taking a byte apart and for parity.")
card("and rd, rs", "rd = rd AND rs", "and r0, r1", "r0=0b11001010 r1=0b00001111", "r0=0b00001010 Z=0", "Keep some bits, clear the rest")
card("or rd, rs", "rd = rd OR rs", "or r0, r1", "r0=0b11000000 r1=0b00000011", "r0=0b11000011 Z=0", "Set some bits")
card("xor rd, rs", "rd = rd XOR rs", "xor r0, r1", "r0=0b11001010 r1=0b11111111", "r0=0b00110101 Z=0", "Turn bits over; 0 if two bytes are equal")
card("test ra, rb", "Z = 1 if ra AND rb is 0, nothing written", "test r0, r1", "r0=0b11001010 r1=0b00000001", "Z=1", "Is this bit set?")
card("shl rd", "Shift left; the top bit goes to C", "shl r0", "r0=0b10000001", "r0=0b00000010 C=1 Z=0", "Times 2; look at the bits from the top")
card("shr rd", "Shift right; the low bit goes to C", "shr r0", "r0=0b00000011", "r0=0b00000001 C=1 Z=0", "Divide by 2; look at the bits from the bottom")
card("rlc rd", "Shift left; C comes in at the bottom", "rlc r0", "r0=0b01000000 C=1", "r0=0b10000001 C=0 Z=0", "High byte of a 16-bit shift, after `shl`")
card("rrc rd", "Shift right; C comes in at the top", "rrc r0", "r0=0b00000010 C=1", "r0=0b10000001 C=0 Z=0", "Low byte of a 16-bit shift, after `shr`")
card("par rd", "C = 1 if rd has an odd number of ones, Z = 1 if rd is 0", "par r0", "r0=0b00000111", "C=1 Z=0", "Parity bit of a UART byte")
card("par ra, rb", "The same for the bits that are 1 in rb", "par r0, r1", "r0=0b00000111 r1=0b00000011", "C=0 Z=0", "Parity of some bits, as in a LIN address")

group("Jumps, loops and subroutines", "Without these a hart goes from one word to the next. The memory has two halves of 512 words, and only `ljmp` and `lcall` cross from one to the other. The assembler uses them for a far `jmp` or `call`, and makes two words of a far `jz`, `jnz`, `jc` or `jnc`; a far `djnz` is an error. A name such as `there` is a label in the program; the assembler puts its address into the word. In the words below `there` is word 20 (hexadecimal 14) and `twice` word 30; for `ljmp` and `lcall` both are word 600.")
card("jmp addr", "Go to addr", "jmp there", "", "goes to there", "Endless loops, skipping the else part")
card("jz addr", "Go to addr if Z = 1", "jz there", "Z=1", "goes to there", "If equal, if the result is 0")
card("jnz addr", "Go to addr if Z = 0", "jnz there", "Z=0", "goes to there", "If not equal")
card("jc addr", "Go to addr if C = 1", "jc there", "C=1", "goes to there", "If below, if a sum went past 255")
card("jnc addr", "Go to addr if C = 0", "jnc there", "C=0", "goes to there", "If not below")
card("djnz rd, addr", "rd = rd - 1; go to addr if rd is not 0 then", "djnz r1, there", "r1=8", "r1=7 goes to there", "Loops: eight times for the bits of a byte")
card("call addr", "Go to a subroutine and remember the next word", "call twice", "r0=5", "r0=10 C=0 Z=0", "Code that is needed in several places; one level, the next `call` forgets the first",
     sub="twice: shl r0 / ret", ticks=3)
card("ret", "Go back to the word after the last `call`", "call twice", "r0=6", "r0=12 C=0 Z=0", "The end of a subroutine", sub="twice: shl r0 / ret", ticks=3)
card("jtab rs", "Skip rs words", "jtab r1 / jmp first / jmp second / jmp there", "r1=2", "goes to there", "A case list: one jump for every value of rs, two ticks for any case",
     sub="first: halt / second: halt", ticks=2)
card("ljmp addr", "Jump to any of the 1024 words", "ljmp there", "", "goes to there", "From one half of the memory to the other", far=True)
card("lcall addr", "Call any of the 1024 words", "lcall twice", "r0=5", "r0=10 C=0 Z=0", "The same for a subroutine",
     sub=".org 512 / twice: shl r0 / ret", ticks=3)
card("nop", "Nothing, for one tick", "nop", "", "nothing changes", "A delay of exactly 40 ns")
card("halt", "The hart stops", "halt", "", "the hart stops here", "The end of a program; the other harts go on", stops=True)

group("Pins", "P0 to P7 are the wires of the protocol. A pin changes at the end of the 20 ns clock in which the instruction runs. `z` means that the chip does not drive the pin; it then reads 1 if the board has a pull-up resistor on it, as in these examples. A pin is low if any hart drives it low.")
card("low pin", "Drive the pin to 0", "low P0", "", "P0=0", "A start bit, a chip select, a clock edge", edge=2)
card("high pin", "Drive the pin to 1", "high P0", "", "P0=1", "The level at rest, a clock edge")
card("rel pin", "Let go of the pin", "rel P0", "", "P0=z", "Buses with a pull-up (I2C, 1-Wire); give the line to the other side", setup="low P0", edge=2)
card("low.h pin", "The same change one clock (20 ns) later; also `high.h rel.h shout.h wrp.h woe.h`", "low.h P0", "", "P0=0", "Edges on a grid of 20 ns instead of 40 ns", edge=3, note="20 ns later than with `low`")
card("shout rd, pin", "Put the top bit of rd on the pin, then rotate rd left", "shout r0, P0", "r0=0b10110000", "r0=0b01100001 P0=1", "Send a byte, top bit first: SPI, I2C")
card("shout.lsb rd, pin", "Put the low bit on the pin, then rotate rd right", "shout.lsb r0, P0", "r0=0b10110000", "r0=0b01011000 P0=0", "Send a byte, low bit first: UART")
card("shout.od rd, pin", "As `shout`, but a 1 lets go of the pin", "shout.od r0, P0", "r0=0b10000000", "r0=0b00000001 P0=z", "Send on a bus with a pull-up")
card("shin rd, pin", "Shift rd left and take the pin in at the bottom; Z = 1 if the pin is 0", "shin r0, P1", "r0=0b00000101 P1=1", "r0=0b00001011 Z=0", "Receive a byte, top bit first")
card("shin.lsb rd, pin", "Shift rd right and take the pin in at the top", "shin.lsb r0, P1", "r0=0b10100000 P1=1", "r0=0b11010000 Z=0", "Receive a byte, low bit first")
card("rdp rd", "rd = all eight pins", "rdp r0", "P1=0 P3=0", "r0=0b11110101", "Parallel buses, keypads", mark=False)
card("wrp rs", "The levels for all eight pins; `woe` says which are driven", "wrp r0", "r0=0b00000101", "P0=1 P1=0 P2=1 P3=0", "Change several pins in the same clock", given="P0 to P3 are driven",
     setup="ldi r1, 0b00001111 / woe r1 / ldi r1, 0xB1", mark=False)
card("woe rs", "Drive the pins whose bit is 1, let go of the others", "woe r0", "r0=0b00000011", "P0=0 P1=0 P2=z P3=z", "Take or give up several wires at once", mark=False, given="all levels are 0")
card("gpo rs", "The six general outputs = bits 5 to 0", "gpo r0", "r0=0b00101101", "gpo=0b101101", "Lamps, relays, a direction pin")
card("gpi rd", "rd = the five general inputs", "gpi r0", "gpi=0b10011", "r0=0b00010011", "Switches, an address set by solder bridges")

group("Exact time", "Each hart has a timer that counts ticks of 40 ns. `twait` ends when the period is over, whatever the work before it took, as long as that work fits in the period. So small differences do not add up from bit to bit. If the work does not fit, a flag tells the host. A second timer counts clocks of 20 ns and fractions of them (`tfn` to `twait.f.nb`).")
card("tset n", "Start periods of n ticks (0 to 4095)", "tset 50 / twait", "", "`twait` ends 50 ticks after `tset`", "The time of one bit: 50 ticks are 2 us", ticks=51)
card("twait", "Wait until the period is over; the next one starts", "tset 50 / low P0 / twait / high P0", "", "P0=1", "Between two edges: here P0 is low for exactly 2 us", ticks=52, edge=4, width=(100, 100))
card("tsetr ra, rb", "The same with a 16-bit number, ra the high byte", "tsetr r0, r1 / twait", "r0=1 r1=44", "`twait` ends 300 ticks after `tsetr`", "Bit times that the host sets or that the program measured", ticks=301)
card("tpre n", "Count in units of 2^n ticks (n = 0 to 7)", "tpre 3 / tset 10 / twait", "", "`twait` ends 80 ticks after `tset`", "Long times: up to 335 ms", ticks=82)
card("tgetl rd", "rd = what is left of the period, low byte", "tset 300 / nop / nop / tgetl r0", "", "r0=42", "Measure a pulse: start the timer, wait for the edge, read what is left (here 298 = 1 x 256 + 42)")
card("tgeth rd", "The high byte", "tset 300 / nop / nop / tgeth r0", "", "r0=1", "The other half. To read both of one moment, stop the count first with `waitp.frz`")
card("twait.t pin", "`twait`, and a pin that the hart drives turns over in the tick in which the period ends", "tset 50 / twait.t P0", "P0=0", "P0=1", "A clock output from two instructions", setup="low P0", ticks=51, edge=102)
card("tfn ra, rb", "Start the second timer: a beat every N clocks, N = ra x 256 + rb", "tfn r0, r1", "r0=0 r1=101", "a beat every 101 clocks", "Bit times that are no whole number of ticks",
     probe="twait.f / low P0 / twait.f / twait.f / high P0", late=True, width=(202, 202))
card("tfk ra, rb", "Add k/M of a clock to N: this sets k (0 to 4095). Set k and M before `tfn`", "tfk r0, r1", "r0=0 r1=1", "with N = 100 and M = 3: three beats in 301 clocks", "Rates that do not divide the clock, such as 44.1 kHz audio",
     setup="ldi r2, 0 / ldi r3, 3 / tfm r2, r3", probe="ldi r3, 100 / tfn r2, r3 / twait.f / low P0 / twait.f / twait.f / twait.f / high P0", late=True, width=(300, 302), free="r2 r3")
card("tfm ra, rb", "This sets M (0 to 4095)", "tfm r0, r1", "r0=0 r1=4", "with N = 100 and k = 2: two beats in 201 clocks", "The divider of the fraction",
     setup="ldi r2, 0 / ldi r3, 2 / tfk r2, r3", probe="ldi r3, 100 / tfn r2, r3 / twait.f / low P0 / twait.f / twait.f / twait.f / twait.f / high P0", late=True, width=(402, 402), free="r2 r3")
card("twait.f", "Wait for the next beat of `tfn`", "twait.f", "a beat every 200 clocks", "goes on at the next one", "Each bit of a stream at a fractional rate", setup="ldi r0, 0 / ldi r1, 200 / tfn r0, r1 / ldi r0, 0xB0 / ldi r1, 0xB1", ticks=None, clocks=(170, 206))
card("twait.f.nb", "Take a beat if one is there; Z = 1 if not", "twait.f.nb", "", "Z=1", "Look without waiting", given="no beat yet", setup="ldi r0, 15 / ldi r1, 0 / tfn r0, r1 / ldi r0, 0xB0 / ldi r1, 0xB1")

group("Waiting for the other side", "A hart that waits costs the others nothing. `.to` gives up at the end of the timer period and says so with Z = 1. `.frz` stops the timer at the moment of the match, to measure it. Every wait of this table takes both.")
card("waitp pin, level", "Wait until the pin has this level", "waitp P1, 0", "P1=1, then 0", "goes on when P1 is 0", "The clock edge of the other side, a start bit", device=[(40, 1, 0)], ticks=None, clocks=(42, 48))
card("waitp.to pin, level", "The same, but not longer than the period; Z = 1 if it gave up", "tset 20 / waitp.to P1, 0", "P1=1", "Z=1", "A device that does not answer must not stop the program", ticks=21)
card("waitp.frz pin, level", "As `waitp`, and the timer stops at the match", "tset 1000 / waitp.frz P1, 0", "P1=1, then 0", "the count stands still from that moment until the next `tset`", "Measure the time to an edge", device=[(40, 1, 0)], ticks=None, clocks=(44, 50), probe="tgetl r2 / nop / nop / nop / tgetl r3 / cmp r2, r3 / jz same / halt / same: nop", free="r2 r3 Z C")
card("waitp2 pa, la, pb, lb", "Wait for one of two pins; C = 1 if it was pb", "waitp2 P1, 0, P2, 0", "P1=1, P2=1, then P2=0", "C=1", "The next clock edge or the end of the transfer, what comes first", device=[(40, 2, 0)], ticks=None, clocks=(42, 48))
card("waitm ra, rb", "Wait until the pins that are 1 in ra have the levels in rb", "waitm r0, r1", "r0=0b00000110 r1=0b00000100 P1=1, P2=1, then P1=0", "goes on when P2 P1 are 1 0", "A pattern on several wires, such as an I2C start", device=[(40, 1, 0)], ticks=None, clocks=(42, 48))
card("waitm.ne ra, rb", "Wait until they differ", "waitm.ne r0, r1", "r0=0b00000110 r1=0b00000110 P1=1, P2=1, then P1=0", "goes on when one of them changes", "Any change of several wires", device=[(40, 1, 0)], ticks=None, clocks=(42, 48))
card("waite ra", "Wait for one of the events in ra: bit 1 a byte from the host, 2 room for one to the host, 3 the end of the period, 4 to 7 the flags of `evs`", "waite r0", "r0=0b00000010", "goes on when the host has sent a byte", "Sleep until there is work", host=[0x41], ticks=None)
card("evs n", "Set event flag n (4 to 7) of the core", "evs 4 / waite r0", "r0=0b00010000", "`waite` ends at once", "One hart wakes the other")
card("evc n", "Clear it", "evs 4 / evc 4 / tset 20 / waite.to r0", "r0=0b00010000", "Z=1", "Ready for the next time; here `waite` finds no flag and gives up", ticks=23)

group("Bytes to and from the host and the other core", "Each queue holds four bytes. `.nb` does not wait and says with Z = 1 that nothing moved.")
card("rxb rd", "Take a byte from the host; wait if there is none", "rxb r0", "the host sends 0x41", "r0=0x41 Z=0", "The next byte to send on the wire", host=[0x41], ticks=None)
card("rxb.nb rd", "Take one if it is there", "rxb.nb r0", "nothing sent", "Z=1", "Look for a command between two jobs")
card("txb rs", "Give a byte to the host; wait if the queue is full", "txb r0", "r0=0x42", "sent=0x42 Z=0", "Each byte that came over the wire")
card("txb.nb rs", "Give one if there is room; Z = 1 if the queue is full", "txb.nb r0", "r0=0x42", "sent=0x42 Z=0", "When the timing must not wait for the host")
card("rxp rd", "Take a byte from the other core (`.nb` as above)", "rxp r0", "the other core sends 0x33", "r0=0x33 Z=0", "Two cores share one job", core1="ldi r0, 0x33 / txp r0 / halt", ticks=None)
card("txp rs", "Give a byte to the other core (`.nb` as above)", "txp r0", "r0=0x34", "r1=0x34 Z=0", "The same in the other direction", core1="rxp r0 / txp r0 / halt", probe="rxp r1", note="the other core sends it back into r1")

group("Checksums", "One CRC unit for each hart, for any polynomial of up to 16 bits. The order is `crcpoly`, `crcset`, `crc` for each byte, then `crcgh` and `crcgl`. The example is CRC-16/CCITT of the letter A, with the start value 0xFFFF: 0xB915. How to write a shorter polynomial, or one for low bit first, is in [CRC](../architecture.md#crc).")
card("crcpoly ra, rb", "The polynomial, ra the high byte", "crcpoly r0, r1", "r0=0x10 r1=0x21", "r2=0xB9 r3=0x15", "Once, before the first byte",
     setup="ldi r2, 0xFF / crcset r2, r2 / ldi r2, 0xB2", probe="ldi r2, 0x41 / crc r2, 8 / crcgh r2 / crcgl r3", note="the CRC of the letter A")
card("crcset ra, rb", "The start value", "crcset r0, r1 / crcgh r2 / crcgl r3", "r0=0xFF r1=0xFF", "r2=0xFF r3=0xFF", "At the start of each message")
card("crc rd, n", "Feed the low n bits of rd (1 to 8), bit n-1 first; `.lsb`: bit 0 first", "crc r0, 8", "r0=0x41", "r2=0xB9 r3=0x15", "Each byte, when it goes out or comes in",
     setup="ldi r2, 0x10 / ldi r3, 0x21 / crcpoly r2, r3 / ldi r2, 0xFF / crcset r2, r2", probe="crcgh r2 / crcgl r3", note="read with `crcgh r2` and `crcgl r3`")
card("crcgh rd", "rd = high byte of the CRC", "crcgh r2", "", "r2=0xB9", "Send it after the data, or compare it",
     setup="ldi r2, 0x10 / ldi r3, 0x21 / crcpoly r2, r3 / ldi r2, 0xFF / crcset r2, r2 / ldi r2, 0x41 / crc r2, 8 / ldi r2, 0xB2 / ldi r3, 0xB3", note="after the letter A")
card("crcgl rd", "rd = low byte of the CRC", "crcgl r3", "", "r3=0x15", "The other half",
     setup="ldi r2, 0x10 / ldi r3, 0x21 / crcpoly r2, r3 / ldi r2, 0xFF / crcset r2, r2 / ldi r2, 0x41 / crc r2, 8 / ldi r2, 0xB2 / ldi r3, 0xB3", note="after the letter A")

LOCK = "pelsel P1, 0 / ldi r7, 40 / lock: waitp P1, 1 / waitp P1, 0 / djnz r7, lock / ldi r7, 0xB7 / low P0 / waitp P1, 1 / waitp P1, 0"
group("The launcher: a pin change at a predicted edge", "The launcher measures the period of a clock on one pin and predicts its next edge. In the examples the other side sends a clock of 40 x 20 ns on P1. All four harts share one launcher.")
card("pelsel pin, pol", "Watch this pin: pol 0 = its falling edge, 1 = rising; `.oe`: a launch of 1 pulls the pin low, 0 lets go", "pelsel P1, 0", "", "r0=40", "Once, at least 33 clock edges before the first launch",
     clock=40, model=False, probe="ldi r7, 40 / lock: waitp P1, 1 / waitp P1, 0 / djnz r7, lock / ldi r7, 0xB7 / pelper r0, int", note="the period that it measures then, read with `pelper`")
card("plaunch pin, value, n", "Change the pin n clocks (-64 to 63) after the next predicted edge", "plaunch P0, 1, -4", "P0=0", "P0 goes to 1 four clocks (within one) before P1 falls", "Answer before the other side reads, earlier than any reaction to its edge",
     setup=LOCK, clock=40, model=False, launch=-4)
card("plaunchr pin, value, rs", "The same with n in a register (-128 to 127)", "plaunchr P0, 1, r2", "r2=6", "P0 goes to 1 six clocks (within one) after P1 falls", "Try one offset after the other and see which the other side accepts",
     setup=LOCK, clock=40, model=False, launch=6)
card("pelper rd, part", "rd = the measured period: `int` whole clocks, `frac` 1/256 clock, `hi` the upper bits", "pelper r0, int", "", "r0=40", "Follow the clock of the other side", setup=LOCK, clock=40, model=False)

group("Fine delay", "P0 to P3 have delay lines with steps of less than a clock: tap 5 of the example is 5 of the 25 steps that make one clock in simulation.")
card("dlyw n, rs", "Delay line n = rs: bit 7 on, bits 5 to 0 the tap; n = 0 to 3 outputs, 4 to 7 inputs of P0 to P3", "dlyw 0, r0", "r0=0x85", "r1=0x85", "Shift an edge by a part of a clock", probe="dlyr r1, 0", note="read back into r1")
card("dlyr rd, n", "rd = the setting of delay line n", "dlyr r1, 0", "", "r1=0x85", "See what is set", given="line 0 is set to 0x85", setup="ldi r0, 0x85 / dlyw 0, r0 / ldi r0, 0xB0")
card("dlyr.cal rd", "How many steps one clock has: bit 7 valid, bits 5 to 0 the number", "dlyr.cal r0", "", "r0=0x99", "Turn a time into a tap (0x99: valid, 25 steps)")

group("The helper for whole bits and frames", "The Protocol Block moves bits by rules that the program sets, and the frame buffer holds a whole packet. The Protocol Block of a core answers one of its harts, the first one unless the host chooses the other. The packet and recording instructions work on core 0.")
card("pbwrite reg, rs", "Write a register of the Protocol Block", "pbwrite DIVI, r0", "r0=25", "r1=25 Z=0", "Set the bit time, the line code and the stuffing; hand over bytes to send", probe="pbread r1, DIVI", note="read back into r1")
card("pbread rd, reg", "Read one", "pbread r1, DIVI", "", "r1=25 Z=0", "Received bytes and the state", given="DIVI holds 25", setup="ldi r0, 25 / pbwrite DIVI, r0 / ldi r0, 0xB0")
card("txframe rs", "Send rs bytes of the frame buffer as one packet, with start pattern and CRC", "", "the bytes are in the buffer", "the packet goes out", "Ethernet and USB packets", see="tcp_echo.pe")
card("rxarm", "Be ready for one packet", "", "", "the next packet goes to the frame buffer", "Before each packet", see="tcp_echo.pe")
card("rxwait", "Wait until it is there; Z = 0 if its CRC is right", "", "", "Z tells if it is good", "After `rxarm`", see="tcp_echo.pe")
card("rxbytes rd", "rd = its length", "", "", "rd = the number of bytes", "After `rxwait`", see="tcp_echo.pe")
card("capon", "Start the recording of the pins", "capon", "", "the changes of P0 are kept", "See on the host what happened on the wires", model=False, capture=1, probe="low P0 / high P0 / low P0")
card("capoff", "Stop it", "capoff", "", "later changes are not", "Keep the part that matters", model=False, capture=0, setup="capon", probe="low P0 / high P0 / low P0")

group("Lines that belong together", "")
card("If r0 is 8 put 1 into r1, else 2", "", "cmpi r0, 8 / jnz other / ldi r1, 1 / jmp end / other: ldi r1, 2 / end: nop", "r0=8", "r1=1 C=0 Z=1", "", ticks=5, idiom=True)
card("A loop: count the ones of r0 in r2 (r3 = 0)", "", "ldi r1, 8 / ldi r2, 0 / again: shl r0 / adc r2, r3 / djnz r1, again", "r0=0b10110001 r3=0", "r0=0 r1=0 r2=4 C=0 Z=0", "", ticks=26, idiom=True)
card("Add 16-bit numbers: r1 (high byte) and r0, plus r3 and r2", "", "add r0, r2 / adc r1, r3", "r1=0x12 r0=0xF0 r3=0x01 r2=0x20", "r1=0x14 r0=0x10 C=0 Z=0", "", idiom=True)
card("Is the 16-bit number r1 r0 below r3 r2?", "", "cmp r0, r2 / cpc r1, r3 / jc there", "r1=2 r0=0 r3=3 r2=0", "C=1 Z=0 goes to there", "", idiom=True)
card("Shift the 16-bit number r1 r0 left", "", "shl r0 / rlc r1", "r1=0x12 r0=0x81", "r1=0x25 r0=0x02 C=0 Z=0", "", idiom=True)
card("Wait for P1 = 0, at most 1,000 ticks", "", "tset 1000 / waitp.to P1, 0 / jz there", "P1=1", "Z=1 goes to there", "", ticks=1002, idiom=True)
card("Send the eight bits of r0, 50 ticks each", "", "tset 50 / ldi r1, 8 / bit: twait / shout.lsb r0, P0 / djnz r1, bit / twait", "r0=0b01001101", "r1=0 P0=0", "", ticks=451, idiom=True)
card("Take a byte from the host, add 1, give it back", "", "rxb r0 / addi r0, 1 / txb r0", "the host sends 0x41", "r0=0x42 sent=0x42 C=0 Z=0", "", host=[0x41], ticks=None, idiom=True)
