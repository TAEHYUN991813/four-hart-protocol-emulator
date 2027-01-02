# The instructions, one by one

What a program for this chip looks like, what goes into the program memory, and a table of every instruction with an example that runs.

Most of it is the assembly language of any small processor: load, add, compare, jump.
What is special comes after that: instructions that change a pin, wait for an exact moment, or wait for the other side.

- [One instruction inside the chip](#one-instruction-inside-the-chip)
- [From a line of text to the program memory](#from-a-line-of-text-to-the-program-memory)
- [An ordinary program: a sum](#an-ordinary-program-a-sum)
- [Every instruction](#every-instruction)
- [Lines that belong together](#lines-that-belong-together)
- [Check it yourself](#check-it-yourself)

## One instruction inside the chip

![Word 7 of the program memory, 0x6205, is fetched. It means djnz r1, 5: take 1 from r1 and go to word 5 if the result is not 0. The ALU computes 8 - 1 = 7, r1 becomes 7, and word 5 is asked for next. Below, the clock as a waveform and the two harts of the core: while one runs an instruction, the next word of the other arrives.](../fig/core_inside.png)

*The last line of a loop in the [UART program](../overview.md#example-a-uart-transmitter-in-twelve-words), in the first of its eight rounds: r1 goes from 8 to 7. \
At each rising edge of the clock (20 ns) the two harts change places, so each of them runs one instruction every 40 ns.*

A **hart** is one of the four small processors of the chip. Two of them share a core.

1. **Fetch.** The program memory gives the 16-bit word at the hart's address.
2. **Run.** The first four bits say what kind of work it is, the others say with which registers or number. The ALU, the part that adds, compares and shifts, computes the result.
3. **Write.** At the next rising edge of the clock the result is in the register, and a pin that the instruction sets has its new level.
4. **Next address.** Already during step 2 the hart asks for its next word: the one after this, or the target of a jump. The word arrives during the clock of the other hart, so nobody waits for the memory.

| Word | Meaning |
|---|---|
| `r0` to `r7` | The eight registers of a hart, one byte each: 0 to 255 |
| `Z` | A flag: 1 if the result of the last calculation or compare was 0. Instructions that can give up use it for their answer |
| `C` | A flag: the carry of an addition, the borrow of a subtraction, or the bit that a shift pushed out |
| | `ldi`, `ld`, `djnz` and jumps change neither flag |
| clock | 20 ns |
| word | One instruction: 16 bits, written here as four hexadecimal digits |
| tick | 40 ns: two clocks, the time of one instruction |
| data memory | 128 bytes for each core, at addresses 0 to 31 and 160 to 255. The host writes them while the core is stopped and reads them at any time |
| label | A name for an address in the program, such as `next:` |

## From a line of text to the program memory

![The line add r0, r4 becomes the word 0x4101: 0100 means ALU, 000 is r0, 100 is r4, 001 means add. The word goes to address 6 of the program memory. When a hart runs it, r0 = 100 and r4 = 200 give r0 = 44 and C = 1, which is 300.](../fig/word_fields.png)

*The assembler turns each line into one word, and the host writes the words into the program memory. \
The three bits without a name are 0 here; `adc` and `cmp` set one of them.*

Nothing else goes in: no operating system, no library. The program memory of a core has 1,024 words.

The first hart of a core starts at word 0. The second starts where the label `hart1` is (`hart3` on core 1); the host gives this address to the chip. The host also says which harts run, so the program below needs only one.

This is the whole memory image of the program in the next section, made by `python3 tools/peasm.py docs/instructions/sum.pe`:

<!-- made by check.py: listing sum.pe -->
| Address | Word | In bits | Line of the program | What it does |
|---|---|---|---|---|
| 0 | `D600` | `1101 0110 0000 0000` | `ld r3, 0` | how many bytes are left |
| 1 | `1401` | `0001 0100 0000 0001` | `ldi r2, 1` | address of the next byte |
| 2 | `1000` | `0001 0000 0000 0000` | `ldi r0, 0` | the sum, low byte |
| 3 | `1200` | `0001 0010 0000 0000` | `ldi r1, 0` | the sum, high byte |
| 4 | `1A00` | `0001 1010 0000 0000` | `ldi r5, 0` | a zero to add the carry with |
| 5 | `D882` | `1101 1000 1000 0010` | `next: ld r4, [r2]` | take one byte of the list |
| 6 | `4101` | `0100 0001 0000 0001` | `add r0, r4` | add it to the low byte; C = 1 if that went past 255 |
| 7 | `4351` | `0100 0011 0101 0001` | `adc r1, r5` | high byte + 0 + C |
| 8 | `2401` | `0010 0100 0000 0001` | `addi r2, 1` | the next address |
| 9 | `6605` | `0110 0110 0000 0101` | `djnz r3, next` | one byte less; back to next while some are left |
| 10 | `D110` | `1101 0001 0001 0000` | `st r0, 16` | store the sum |
| 11 | `D311` | `1101 0011 0001 0001` | `st r1, 17` |  |
| 12 | `0001` | `0000 0000 0000 0001` | `halt` |  |
<!-- end -->

The first group of four bits is the kind of instruction: `1101` memory, `0001` a number into a register, `0100` ALU, `0010` add a number, `0110` count and jump, `0000` system.

## An ordinary program: a sum

[`sum.pe`](sum.pe) adds a list of bytes. The host writes how many there are at address 0 and the bytes from address 1 on, here 100, 200, 50 and 7, starts the hart, and reads the sum at addresses 16 and 17. The list has at most 15 bytes, because the sum is stored behind it.

One byte holds at most 255, so the sum takes two registers: `r0` for the low byte and `r1` for the high byte. `add` puts the overflow into C, and `adc` adds C to the high byte.

<!-- made by check.py: rounds -->
| Round | `r4`, the byte | `r1` x 256 + `r0`, the sum | `C` after `add` | `r2`, the address | `r3`, bytes left |
|---|---|---|---|---|---|
| 1 | 100 | 0 x 256 + 100 = 100 | 0 | 2 | 3 |
| 2 | 200 | 1 x 256 + 44 = 300 | 1 | 3 | 2 |
| 3 | 50 | 1 x 256 + 94 = 350 | 0 | 4 | 1 |
| 4 | 7 | 1 x 256 + 101 = 357 | 0 | 5 | 0 |

The whole program takes 28 instructions, one tick each: 1.12 us.
<!-- end -->

Two more programs of this kind, with a comment on every line:

| Program | What it does | New in it |
|---|---|---|
| [`largest.pe`](largest.pe) | Finds the largest byte of a list | `cmp` and `jnc`: an if |
| [`multiply.pe`](multiply.pe) | Multiplies two bytes, 200 x 123 = 24,600 | `shl`, `rlc`: a 16-bit shift, bit by bit |

A protocol is the same kind of program with pins and time in it: [a UART transmitter in twelve words](../overview.md#example-a-uart-transmitter-in-twelve-words), then [your first protocol](../first_protocol/README.md).

## Every instruction

How to read the tables:

- **Example and its word**: the line that you write, and the word that the assembler makes of it.
- **Before**, **After**: values that were there, and everything that the example changed. What is not named did not change, the flags included.
- An instruction takes one tick unless it waits ([the one exception](../overview.md#why-the-timing-is-exact)). `P0` to `P7` are names for 0 to 7, which a program gives with lines such as `.equ P0, 0`.

### Registers and memory

<!-- made by check.py: cards Registers and memory -->
Every hart has eight registers of one byte, r0 to r7. The two harts of a core share the data memory, at addresses 0 to 31 and 160 to 255. `ldx` and `stx` reach the whole shared memory of a core: 1 KB, as four pages of 256 bytes. The data memory is the first half of page 0, the frame buffer for packets the first half of page 2.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `ldi rd, n` | rd = n, a number from -128 to 255 | `ldi r0, 25` 1019 | | r0&nbsp;=&nbsp;25 | Constants, loop counters, start values |
| `mov rd, rs` | rd = rs | `mov r0, r1` 4040 | r1&nbsp;=&nbsp;7 | r0&nbsp;=&nbsp;7<br>Z&nbsp;=&nbsp;0 | Keep a copy before the original changes |
| `ld rd, addr` | rd = the byte at this address (0 to 127: data memory up to 31, then the frame buffer) | `ld r0, 5` D005 | byte&nbsp;5&nbsp;=&nbsp;42 | r0&nbsp;=&nbsp;42 | Settings that the host wrote, such as a bit time |
| `ld rd, [ra]` | rd = the byte whose address is in ra (0 to 255) | `ld r0, [r1]` D081 | r1&nbsp;=&nbsp;5<br>byte&nbsp;5&nbsp;=&nbsp;42 | r0&nbsp;=&nbsp;42 | Go through a list: load, add 1 to ra, repeat |
| `st rs, addr` | Store rs at this address (as `ld`) | `st r0, 6` D106 | r0&nbsp;=&nbsp;9 | byte&nbsp;6&nbsp;=&nbsp;9 | Results that the host reads later |
| `st rs, [ra]` | Store rs at the address in ra | `st r0, [r1]` D181 | r0&nbsp;=&nbsp;9<br>r1&nbsp;=&nbsp;6 | byte&nbsp;6&nbsp;=&nbsp;9 | Fill a buffer byte by byte |
| `ldx rd, p:[ra]` | rd = byte ra of page p (0 to 3) of the 1 KB memory | `ldx r0, 1:[r1]` F021 | r1&nbsp;=&nbsp;3<br>byte 3 of page 1 is 77 | r0&nbsp;=&nbsp;77 | Long messages, tables of up to 256 bytes |
| `stx rs, p:[ra]` | Store rs as byte ra of page p | `stx r0, 1:[r1]` F0A1 | r0&nbsp;=&nbsp;77<br>r1&nbsp;=&nbsp;3 | r2&nbsp;=&nbsp;77<br>(read back into r2) | The same memory, written |
<!-- end -->

### Arithmetic

<!-- made by check.py: cards Arithmetic -->
One byte at a time. Z = 1 says that the result is 0. C is the carry of an addition or the borrow of a subtraction, and it links two bytes to a 16-bit number.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `add rd, rs` | rd = rd + rs; C = carry | `add r0, r1` 4041 | r0&nbsp;=&nbsp;200<br>r1&nbsp;=&nbsp;100 | r0&nbsp;=&nbsp;44<br>C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | Sums, moving an address |
| `addi rd, n` | rd = rd + n; C = carry | `addi r0, 5` 2005 | r0&nbsp;=&nbsp;10 | r0&nbsp;=&nbsp;15<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | Step a pointer or a counter. n may be negative; then C = 0 says that the result went below 0 |
| `adc rd, rs` | rd = rd + rs + C | `adc r0, r1` 4051 | r0&nbsp;=&nbsp;1<br>r1&nbsp;=&nbsp;2<br>C&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;4<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | High byte of a 16-bit sum, after `add` on the low bytes |
| `sub rd, rs` | rd = rd - rs; C = borrow | `sub r0, r1` 4042 | r0&nbsp;=&nbsp;10<br>r1&nbsp;=&nbsp;3 | r0&nbsp;=&nbsp;7<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | Differences, lengths |
| `sbc rd, rs` | rd = rd - rs - C | `sbc r0, r1` 4052 | r0&nbsp;=&nbsp;5<br>r1&nbsp;=&nbsp;2<br>C&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;2<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | High byte of a 16-bit difference, after `sub` |
| `cmp ra, rb` | Compare: flags of ra - rb, nothing written | `cmp r0, r1` 404A | r0&nbsp;=&nbsp;3<br>r1&nbsp;=&nbsp;5 | C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | Before a jump: Z = 1 equal, C = 1 ra is below rb |
| `cmpi rd, n` | Compare with a number | `cmpi r0, 8` 3008 | r0&nbsp;=&nbsp;8 | C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;1 | Which command is this? Is the counter at its end? |
| `cpc ra, rb` | Flags of ra - rb - C, nothing written | `cpc r0, r1` 405A | r0&nbsp;=&nbsp;2<br>r1&nbsp;=&nbsp;2<br>C&nbsp;=&nbsp;1 | C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | High byte of a 16-bit compare, after `cmp`. C answers for all 16 bits, Z only for the high byte |
<!-- end -->

### Bits

<!-- made by check.py: cards Bits -->
For masks, for taking a byte apart and for parity.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `and rd, rs` | rd = rd AND rs | `and r0, r1` 4043 | r0&nbsp;=&nbsp;0b11001010<br>r1&nbsp;=&nbsp;0b00001111 | r0&nbsp;=&nbsp;0b00001010<br>Z&nbsp;=&nbsp;0 | Keep some bits, clear the rest |
| `or rd, rs` | rd = rd OR rs | `or r0, r1` 4044 | r0&nbsp;=&nbsp;0b11000000<br>r1&nbsp;=&nbsp;0b00000011 | r0&nbsp;=&nbsp;0b11000011<br>Z&nbsp;=&nbsp;0 | Set some bits |
| `xor rd, rs` | rd = rd XOR rs | `xor r0, r1` 4045 | r0&nbsp;=&nbsp;0b11001010<br>r1&nbsp;=&nbsp;0b11111111 | r0&nbsp;=&nbsp;0b00110101<br>Z&nbsp;=&nbsp;0 | Turn bits over; 0 if two bytes are equal |
| `test ra, rb` | Z = 1 if ra AND rb is 0, nothing written | `test r0, r1` 404B | r0&nbsp;=&nbsp;0b11001010<br>r1&nbsp;=&nbsp;0b00000001 | Z&nbsp;=&nbsp;1 | Is this bit set? |
| `shl rd` | Shift left; the top bit goes to C | `shl r0` 4006 | r0&nbsp;=&nbsp;0b10000001 | r0&nbsp;=&nbsp;0b00000010<br>C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | Times 2; look at the bits from the top |
| `shr rd` | Shift right; the low bit goes to C | `shr r0` 4007 | r0&nbsp;=&nbsp;0b00000011 | r0&nbsp;=&nbsp;0b00000001<br>C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | Divide by 2; look at the bits from the bottom |
| `rlc rd` | Shift left; C comes in at the bottom | `rlc r0` 4016 | r0&nbsp;=&nbsp;0b01000000<br>C&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;0b10000001<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | High byte of a 16-bit shift, after `shl` |
| `rrc rd` | Shift right; C comes in at the top | `rrc r0` 4017 | r0&nbsp;=&nbsp;0b00000010<br>C&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;0b10000001<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | Low byte of a 16-bit shift, after `shr` |
| `par rd` | C = 1 if rd has an odd number of ones, Z = 1 if rd is 0 | `par r0` 401B | r0&nbsp;=&nbsp;0b00000111 | C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0 | Parity bit of a UART byte |
| `par ra, rb` | The same for the bits that are 1 in rb | `par r0, r1` 405B | r0&nbsp;=&nbsp;0b00000111<br>r1&nbsp;=&nbsp;0b00000011 | C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | Parity of some bits, as in a LIN address |
<!-- end -->

### Jumps, loops and subroutines

<!-- made by check.py: cards Jumps, loops and subroutines -->
Without these a hart goes from one word to the next. The memory has two halves of 512 words, and only `ljmp` and `lcall` cross from one to the other. The assembler uses them for a far `jmp` or `call`, and makes two words of a far `jz`, `jnz`, `jc` or `jnc`; a far `djnz` is an error. A name such as `there` is a label in the program; the assembler puts its address into the word. In the words below `there` is word 20 (hexadecimal 14) and `twice` word 30; for `ljmp` and `lcall` both are word 600.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `jmp addr` | Go to addr | `jmp there` 5014 | | goes to there | Endless loops, skipping the else part |
| `jz addr` | Go to addr if Z = 1 | `jz there` 5214 | Z&nbsp;=&nbsp;1 | goes to there | If equal, if the result is 0 |
| `jnz addr` | Go to addr if Z = 0 | `jnz there` 5414 | Z&nbsp;=&nbsp;0 | goes to there | If not equal |
| `jc addr` | Go to addr if C = 1 | `jc there` 5614 | C&nbsp;=&nbsp;1 | goes to there | If below, if a sum went past 255 |
| `jnc addr` | Go to addr if C = 0 | `jnc there` 5814 | C&nbsp;=&nbsp;0 | goes to there | If not below |
| `djnz rd, addr` | rd = rd - 1; go to addr if rd is not 0 then | `djnz r1, there` 6214 | r1&nbsp;=&nbsp;8 | r1&nbsp;=&nbsp;7<br>goes to there | Loops: eight times for the bits of a byte |
| `call addr` | Go to a subroutine and remember the next word | `call twice` 5A1E<br>...<br>`twice: shl r0` 4006<br>`ret` 5C00 | r0&nbsp;=&nbsp;5 | r0&nbsp;=&nbsp;10<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | Code that is needed in several places; one level, the next `call` forgets the first |
| `ret` | Go back to the word after the last `call` | `call twice` 5A1E<br>...<br>`twice: shl r0` 4006<br>`ret` 5C00 | r0&nbsp;=&nbsp;6 | r0&nbsp;=&nbsp;12<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | The end of a subroutine |
| `jtab rs` | Skip rs words | `jtab r1` 5E40<br>`jmp first` 5004<br>`jmp second` 5005<br>`jmp there` 5014<br>`first: halt` 0001<br>`second: halt` 0001 | r1&nbsp;=&nbsp;2 | goes to there | A case list: one jump for every value of rs, two ticks for any case |
| `ljmp addr` | Jump to any of the 1024 words | `ljmp there` FA58 | | goes to there | From one half of the memory to the other |
| `lcall addr` | Call any of the 1024 words | `lcall twice` FE58<br>...<br>`twice: shl r0` 4006<br>`ret` 5C00 | r0&nbsp;=&nbsp;5 | r0&nbsp;=&nbsp;10<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 | The same for a subroutine |
| `nop` | Nothing, for one tick | `nop` 0000 | | nothing changes | A delay of exactly 40 ns |
| `halt` | The hart stops | `halt` 0001 | | the hart stops here | The end of a program; the other harts go on |
<!-- end -->

### Pins

<!-- made by check.py: cards Pins -->
P0 to P7 are the wires of the protocol. A pin changes at the end of the 20 ns clock in which the instruction runs. `z` means that the chip does not drive the pin; it then reads 1 if the board has a pull-up resistor on it, as in these examples. A pin is low if any hart drives it low.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `low pin` | Drive the pin to 0 | `low P0` 7000 | | P0&nbsp;=&nbsp;0 | A start bit, a chip select, a clock edge |
| `high pin` | Drive the pin to 1 | `high P0` 7001 | | P0&nbsp;=&nbsp;1 | The level at rest, a clock edge |
| `rel pin` | Let go of the pin | `rel P0` 7003 | | P0&nbsp;=&nbsp;z | Buses with a pull-up (I2C, 1-Wire); give the line to the other side |
| `low.h pin` | The same change one clock (20 ns) later; also `high.h rel.h shout.h wrp.h woe.h` | `low.h P0` 7200 | | P0&nbsp;=&nbsp;0<br>(20 ns later than with `low`) | Edges on a grid of 20 ns instead of 40 ns |
| `shout rd, pin` | Put the top bit of rd on the pin, then rotate rd left | `shout r0, P0` 7008 | r0&nbsp;=&nbsp;0b10110000 | r0&nbsp;=&nbsp;0b01100001<br>P0&nbsp;=&nbsp;1 | Send a byte, top bit first: SPI, I2C |
| `shout.lsb rd, pin` | Put the low bit on the pin, then rotate rd right | `shout.lsb r0, P0` 700C | r0&nbsp;=&nbsp;0b10110000 | r0&nbsp;=&nbsp;0b01011000<br>P0&nbsp;=&nbsp;0 | Send a byte, low bit first: UART |
| `shout.od rd, pin` | As `shout`, but a 1 lets go of the pin | `shout.od r0, P0` 700A | r0&nbsp;=&nbsp;0b10000000 | r0&nbsp;=&nbsp;0b00000001<br>P0&nbsp;=&nbsp;z | Send on a bus with a pull-up |
| `shin rd, pin` | Shift rd left and take the pin in at the bottom; Z = 1 if the pin is 0 | `shin r0, P1` 7050 | r0&nbsp;=&nbsp;0b00000101<br>P1&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;0b00001011<br>Z&nbsp;=&nbsp;0 | Receive a byte, top bit first |
| `shin.lsb rd, pin` | Shift rd right and take the pin in at the top | `shin.lsb r0, P1` 7054 | r0&nbsp;=&nbsp;0b10100000<br>P1&nbsp;=&nbsp;1 | r0&nbsp;=&nbsp;0b11010000<br>Z&nbsp;=&nbsp;0 | Receive a byte, low bit first |
| `rdp rd` | rd = all eight pins | `rdp r0` 7018 | P1&nbsp;=&nbsp;0<br>P3&nbsp;=&nbsp;0 | r0&nbsp;=&nbsp;0b11110101 | Parallel buses, keypads |
| `wrp rs` | The levels for all eight pins; `woe` says which are driven | `wrp r0` 7020 | r0&nbsp;=&nbsp;0b00000101<br>P0 to P3 are driven | P0&nbsp;=&nbsp;1<br>P1&nbsp;=&nbsp;0<br>P2&nbsp;=&nbsp;1<br>P3&nbsp;=&nbsp;0 | Change several pins in the same clock |
| `woe rs` | Drive the pins whose bit is 1, let go of the others | `woe r0` 7028 | r0&nbsp;=&nbsp;0b00000011<br>all levels are 0 | P0&nbsp;=&nbsp;0<br>P1&nbsp;=&nbsp;0<br>P2&nbsp;=&nbsp;z<br>P3&nbsp;=&nbsp;z | Take or give up several wires at once |
| `gpo rs` | The six general outputs = bits 5 to 0 | `gpo r0` 7030 | r0&nbsp;=&nbsp;0b00101101 | gpo&nbsp;=&nbsp;0b101101 | Lamps, relays, a direction pin |
| `gpi rd` | rd = the five general inputs | `gpi r0` 7038 | gpi&nbsp;=&nbsp;0b10011 | r0&nbsp;=&nbsp;0b00010011 | Switches, an address set by solder bridges |
<!-- end -->

### Exact time

<!-- made by check.py: cards Exact time -->
Each hart has a timer that counts ticks of 40 ns. `twait` ends when the period is over, whatever the work before it took, as long as that work fits in the period. So small differences do not add up from bit to bit. If the work does not fit, a flag tells the host. A second timer counts clocks of 20 ns and fractions of them (`tfn` to `twait.f.nb`).

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `tset n` | Start periods of n ticks (0 to 4095) | `tset 50` 9032<br>`twait` 0002 | | `twait` ends 50 ticks after `tset` | The time of one bit: 50 ticks are 2 us |
| `twait` | Wait until the period is over; the next one starts | `tset 50` 9032<br>`low P0` 7000<br>`twait` 0002<br>`high P0` 7001 | | P0&nbsp;=&nbsp;1 | Between two edges: here P0 is low for exactly 2 us |
| `tsetr ra, rb` | The same with a 16-bit number, ra the high byte | `tsetr r0, r1` A040<br>`twait` 0002 | r0&nbsp;=&nbsp;1<br>r1&nbsp;=&nbsp;44 | `twait` ends 300 ticks after `tsetr` | Bit times that the host sets or that the program measured |
| `tpre n` | Count in units of 2^n ticks (n = 0 to 7) | `tpre 3` 003C<br>`tset 10` 900A<br>`twait` 0002 | | `twait` ends 80 ticks after `tset` | Long times: up to 335 ms |
| `tgetl rd` | rd = what is left of the period, low byte | `tset 300` 912C<br>`nop` 0000<br>`nop` 0000<br>`tgetl r0` 0004 | | r0&nbsp;=&nbsp;42 | Measure a pulse: start the timer, wait for the edge, read what is left (here 298 = 1 x 256 + 42) |
| `tgeth rd` | The high byte | `tset 300` 912C<br>`nop` 0000<br>`nop` 0000<br>`tgeth r0` 0003 | | r0&nbsp;=&nbsp;1 | The other half. To read both of one moment, stop the count first with `waitp.frz` |
| `twait.t pin` | `twait`, and a pin that the hart drives turns over in the tick in which the period ends | `tset 50` 9032<br>`twait.t P0` 0802 | P0&nbsp;=&nbsp;0 | P0&nbsp;=&nbsp;1 | A clock output from two instructions |
| `tfn ra, rb` | Start the second timer: a beat every N clocks, N = ra x 256 + rb | `tfn r0, r1` F029 | r0&nbsp;=&nbsp;0<br>r1&nbsp;=&nbsp;101 | a beat every 101 clocks | Bit times that are no whole number of ticks |
| `tfk ra, rb` | Add k/M of a clock to N: this sets k (0 to 4095). Set k and M before `tfn` | `tfk r0, r1` F069 | r0&nbsp;=&nbsp;0<br>r1&nbsp;=&nbsp;1 | with N = 100 and M = 3: three beats in 301 clocks | Rates that do not divide the clock, such as 44.1 kHz audio |
| `tfm ra, rb` | This sets M (0 to 4095) | `tfm r0, r1` F0A9 | r0&nbsp;=&nbsp;0<br>r1&nbsp;=&nbsp;4 | with N = 100 and k = 2: two beats in 201 clocks | The divider of the fraction |
| `twait.f` | Wait for the next beat of `tfn` | `twait.f` F0E8 | a beat every 200 clocks | goes on at the next one | Each bit of a stream at a fractional rate |
| `twait.f.nb` | Take a beat if one is there; Z = 1 if not | `twait.f.nb` F0E9 | no beat yet | Z&nbsp;=&nbsp;1 | Look without waiting |
<!-- end -->

### Waiting for the other side

<!-- made by check.py: cards Waiting for the other side -->
A hart that waits costs the others nothing. `.to` gives up at the end of the timer period and says so with Z = 1. `.frz` stops the timer at the moment of the match, to measure it. Every wait of this table takes both.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `waitp pin, level` | Wait until the pin has this level | `waitp P1, 0` 8040 | P1&nbsp;=&nbsp;1<br>then 0 | goes on when P1 is 0 | The clock edge of the other side, a start bit |
| `waitp.to pin, level` | The same, but not longer than the period; Z = 1 if it gave up | `tset 20` 9014<br>`waitp.to P1, 0` 8042 | P1&nbsp;=&nbsp;1 | Z&nbsp;=&nbsp;1 | A device that does not answer must not stop the program |
| `waitp.frz pin, level` | As `waitp`, and the timer stops at the match | `tset 1000` 93E8<br>`waitp.frz P1, 0` 8044 | P1&nbsp;=&nbsp;1<br>then 0 | the count stands still from that moment until the next `tset` | Measure the time to an edge |
| `waitp2 pa, la, pb, lb` | Wait for one of two pins; C = 1 if it was pb | `waitp2 P1, 0, P2, 0` 8460 | P1&nbsp;=&nbsp;1<br>P2&nbsp;=&nbsp;1<br>then P2&nbsp;=&nbsp;0 | C&nbsp;=&nbsp;1 | The next clock edge or the end of the transfer, what comes first |
| `waitm ra, rb` | Wait until the pins that are 1 in ra have the levels in rb | `waitm r0, r1` 8048 | r0&nbsp;=&nbsp;0b00000110<br>r1&nbsp;=&nbsp;0b00000100<br>P1&nbsp;=&nbsp;1<br>P2&nbsp;=&nbsp;1<br>then P1&nbsp;=&nbsp;0 | goes on when P2 P1 are 1 0 | A pattern on several wires, such as an I2C start |
| `waitm.ne ra, rb` | Wait until they differ | `waitm.ne r0, r1` 8049 | r0&nbsp;=&nbsp;0b00000110<br>r1&nbsp;=&nbsp;0b00000110<br>P1&nbsp;=&nbsp;1<br>P2&nbsp;=&nbsp;1<br>then P1&nbsp;=&nbsp;0 | goes on when one of them changes | Any change of several wires |
| `waite ra` | Wait for one of the events in ra: bit 1 a byte from the host, 2 room for one to the host, 3 the end of the period, 4 to 7 the flags of `evs` | `waite r0` 8028 | r0&nbsp;=&nbsp;0b00000010 | goes on when the host has sent a byte | Sleep until there is work |
| `evs n` | Set event flag n (4 to 7) of the core | `evs 4` 040D<br>`waite r0` 8028 | r0&nbsp;=&nbsp;0b00010000 | `waite` ends at once | One hart wakes the other |
| `evc n` | Clear it | `evs 4` 040D<br>`evc 4` 040E<br>`tset 20` 9014<br>`waite.to r0` 802A | r0&nbsp;=&nbsp;0b00010000 | Z&nbsp;=&nbsp;1 | Ready for the next time; here `waite` finds no flag and gives up |
<!-- end -->

### Bytes to and from the host and the other core

<!-- made by check.py: cards Bytes to and from the host and the other core -->
Each queue holds four bytes. `.nb` does not wait and says with Z = 1 that nothing moved.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `rxb rd` | Take a byte from the host; wait if there is none | `rxb r0` B000 | the host sends 0x41 | r0&nbsp;=&nbsp;0x41<br>Z&nbsp;=&nbsp;0 | The next byte to send on the wire |
| `rxb.nb rd` | Take one if it is there | `rxb.nb r0` B002 | nothing sent | Z&nbsp;=&nbsp;1 | Look for a command between two jobs |
| `txb rs` | Give a byte to the host; wait if the queue is full | `txb r0` B001 | r0&nbsp;=&nbsp;0x42 | sent&nbsp;=&nbsp;0x42<br>Z&nbsp;=&nbsp;0 | Each byte that came over the wire |
| `txb.nb rs` | Give one if there is room; Z = 1 if the queue is full | `txb.nb r0` B003 | r0&nbsp;=&nbsp;0x42 | sent&nbsp;=&nbsp;0x42<br>Z&nbsp;=&nbsp;0 | When the timing must not wait for the host |
| `rxp rd` | Take a byte from the other core (`.nb` as above) | `rxp r0` B004 | the other core sends 0x33 | r0&nbsp;=&nbsp;0x33<br>Z&nbsp;=&nbsp;0 | Two cores share one job |
| `txp rs` | Give a byte to the other core (`.nb` as above) | `txp r0` B005 | r0&nbsp;=&nbsp;0x34 | r1&nbsp;=&nbsp;0x34<br>Z&nbsp;=&nbsp;0<br>(the other core sends it back into r1) | The same in the other direction |
<!-- end -->

### Checksums

<!-- made by check.py: cards Checksums -->
One CRC unit for each hart, for any polynomial of up to 16 bits. The order is `crcpoly`, `crcset`, `crc` for each byte, then `crcgh` and `crcgl`. The example is CRC-16/CCITT of the letter A, with the start value 0xFFFF: 0xB915. How to write a shorter polynomial, or one for low bit first, is in [CRC](../architecture.md#crc).

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `crcpoly ra, rb` | The polynomial, ra the high byte | `crcpoly r0, r1` E058 | r0&nbsp;=&nbsp;0x10<br>r1&nbsp;=&nbsp;0x21 | r2&nbsp;=&nbsp;0xB9<br>r3&nbsp;=&nbsp;0x15<br>(the CRC of the letter A) | Once, before the first byte |
| `crcset ra, rb` | The start value | `crcset r0, r1` E050<br>`crcgh r2` E420<br>`crcgl r3` E628 | r0&nbsp;=&nbsp;0xFF<br>r1&nbsp;=&nbsp;0xFF | r2&nbsp;=&nbsp;0xFF<br>r3&nbsp;=&nbsp;0xFF | At the start of each message |
| `crc rd, n` | Feed the low n bits of rd (1 to 8), bit n-1 first; `.lsb`: bit 0 first | `crc r0, 8` E007 | r0&nbsp;=&nbsp;0x41 | r2&nbsp;=&nbsp;0xB9<br>r3&nbsp;=&nbsp;0x15<br>(read with `crcgh r2` and `crcgl r3`) | Each byte, when it goes out or comes in |
| `crcgh rd` | rd = high byte of the CRC | `crcgh r2` E420 | | r2&nbsp;=&nbsp;0xB9<br>(after the letter A) | Send it after the data, or compare it |
| `crcgl rd` | rd = low byte of the CRC | `crcgl r3` E628 | | r3&nbsp;=&nbsp;0x15<br>(after the letter A) | The other half |
<!-- end -->

### The launcher: a pin change at a predicted edge

<!-- made by check.py: cards The launcher: a pin change at a predicted edge -->
The launcher measures the period of a clock on one pin and predicts its next edge. In the examples the other side sends a clock of 40 x 20 ns on P1. All four harts share one launcher.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `pelsel pin, pol` | Watch this pin: pol 0 = its falling edge, 1 = rising; `.oe`: a launch of 1 pulls the pin low, 0 lets go | `pelsel P1, 0` 0047 | | r0&nbsp;=&nbsp;40<br>(the period that it measures then, read with `pelper`) | Once, at least 33 clock edges before the first launch |
| `plaunch pin, value, n` | Change the pin n clocks (-64 to 63) after the next predicted edge | `plaunch P0, 1, -4` C17C | P0&nbsp;=&nbsp;0 | P0 goes to 1 four clocks (within one) before P1 falls | Answer before the other side reads, earlier than any reaction to its edge |
| `plaunchr pin, value, rs` | The same with n in a register (-128 to 127) | `plaunchr P0, 1, r2` C182 | r2&nbsp;=&nbsp;6 | P0 goes to 1 six clocks (within one) after P1 falls | Try one offset after the other and see which the other side accepts |
| `pelper rd, part` | rd = the measured period: `int` whole clocks, `frac` 1/256 clock, `hi` the upper bits | `pelper r0, int` F04A | | r0&nbsp;=&nbsp;40 | Follow the clock of the other side |
<!-- end -->

[How the launcher works](../architecture.md#predictive-launcher).

### Fine delay

<!-- made by check.py: cards Fine delay -->
P0 to P3 have delay lines with steps of less than a clock: tap 5 of the example is 5 of the 25 steps that make one clock in simulation.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `dlyw n, rs` | Delay line n = rs: bit 7 on, bits 5 to 0 the tap; n = 0 to 3 outputs, 4 to 7 inputs of P0 to P3 | `dlyw 0, r0` F088 | r0&nbsp;=&nbsp;0x85 | r1&nbsp;=&nbsp;0x85<br>(read back into r1) | Shift an edge by a part of a clock |
| `dlyr rd, n` | rd = the setting of delay line n | `dlyr r1, 0` F108 | line 0 is set to 0x85 | r1&nbsp;=&nbsp;0x85 | See what is set |
| `dlyr.cal rd` | How many steps one clock has: bit 7 valid, bits 5 to 0 the number | `dlyr.cal r0` F048 | | r0&nbsp;=&nbsp;0x99 | Turn a time into a tap (0x99: valid, 25 steps) |
<!-- end -->

[How the delay lines work](../dly.md).

### The helper for whole bits and frames

<!-- made by check.py: cards The helper for whole bits and frames -->
The Protocol Block moves bits by rules that the program sets, and the frame buffer holds a whole packet. The Protocol Block of a core answers one of its harts, the first one unless the host chooses the other. The packet and recording instructions work on core 0.

| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |
|---|---|---|---|---|---|
| `pbwrite reg, rs` | Write a register of the Protocol Block | `pbwrite DIVI, r0` F094 | r0&nbsp;=&nbsp;25 | r1&nbsp;=&nbsp;25<br>Z&nbsp;=&nbsp;0<br>(read back into r1) | Set the bit time, the line code and the stuffing; hand over bytes to send |
| `pbread rd, reg` | Read one | `pbread r1, DIVI` F114 | DIVI holds 25 | r1&nbsp;=&nbsp;25<br>Z&nbsp;=&nbsp;0 | Received bytes and the state |
| `txframe rs` | Send rs bytes of the frame buffer as one packet, with start pattern and CRC | in [tcp_echo.pe](../../firmware/tcp_echo.pe) | the bytes are in the buffer | the packet goes out | Ethernet and USB packets |
| `rxarm` | Be ready for one packet | in [tcp_echo.pe](../../firmware/tcp_echo.pe) | | the next packet goes to the frame buffer | Before each packet |
| `rxwait` | Wait until it is there; Z = 0 if its CRC is right | in [tcp_echo.pe](../../firmware/tcp_echo.pe) | | Z tells if it is good | After `rxarm` |
| `rxbytes rd` | rd = its length | in [tcp_echo.pe](../../firmware/tcp_echo.pe) | | rd = the number of bytes | After `rxwait` |
| `capon` | Start the recording of the pins | `capon` 0005 | | the changes of P0 are kept | See on the host what happened on the wires |
| `capoff` | Stop it | `capoff` 0006 | | later changes are not | Keep the part that matters |
<!-- end -->

[The Protocol Block and its registers](../pblock.md), [the recording of the pins](../capture.md).

## Lines that belong together

<!-- made by check.py: cards Lines that belong together -->
| To do this | Write | Before | After |
|---|---|---|---|
| If r0 is 8 put 1 into r1, else 2 | `cmpi r0, 8`<br>`jnz other`<br>`ldi r1, 1`<br>`jmp end`<br>`other: ldi r1, 2`<br>`end: nop` | r0&nbsp;=&nbsp;8 | r1&nbsp;=&nbsp;1<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;1 |
| A loop: count the ones of r0 in r2 (r3 = 0) | `ldi r1, 8`<br>`ldi r2, 0`<br>`again: shl r0`<br>`adc r2, r3`<br>`djnz r1, again` | r0&nbsp;=&nbsp;0b10110001<br>r3&nbsp;=&nbsp;0 | r0&nbsp;=&nbsp;0<br>r1&nbsp;=&nbsp;0<br>r2&nbsp;=&nbsp;4<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 |
| Add 16-bit numbers: r1 (high byte) and r0, plus r3 and r2 | `add r0, r2`<br>`adc r1, r3` | r1&nbsp;=&nbsp;0x12<br>r0&nbsp;=&nbsp;0xF0<br>r3&nbsp;=&nbsp;0x01<br>r2&nbsp;=&nbsp;0x20 | r1&nbsp;=&nbsp;0x14<br>r0&nbsp;=&nbsp;0x10<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 |
| Is the 16-bit number r1 r0 below r3 r2? | `cmp r0, r2`<br>`cpc r1, r3`<br>`jc there` | r1&nbsp;=&nbsp;2<br>r0&nbsp;=&nbsp;0<br>r3&nbsp;=&nbsp;3<br>r2&nbsp;=&nbsp;0 | C&nbsp;=&nbsp;1<br>Z&nbsp;=&nbsp;0<br>goes to there |
| Shift the 16-bit number r1 r0 left | `shl r0`<br>`rlc r1` | r1&nbsp;=&nbsp;0x12<br>r0&nbsp;=&nbsp;0x81 | r1&nbsp;=&nbsp;0x25<br>r0&nbsp;=&nbsp;0x02<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 |
| Wait for P1 = 0, at most 1,000 ticks | `tset 1000`<br>`waitp.to P1, 0`<br>`jz there` | P1&nbsp;=&nbsp;1 | Z&nbsp;=&nbsp;1<br>goes to there |
| Send the eight bits of r0, 50 ticks each | `tset 50`<br>`ldi r1, 8`<br>`bit: twait`<br>`shout.lsb r0, P0`<br>`djnz r1, bit`<br>`twait` | r0&nbsp;=&nbsp;0b01001101 | r1&nbsp;=&nbsp;0<br>P0&nbsp;=&nbsp;0 |
| Take a byte from the host, add 1, give it back | `rxb r0`<br>`addi r0, 1`<br>`txb r0` | the host sends 0x41 | r0&nbsp;=&nbsp;0x42<br>sent&nbsp;=&nbsp;0x42<br>C&nbsp;=&nbsp;0<br>Z&nbsp;=&nbsp;0 |
<!-- end -->

Which bits of a word mean what is in [Encoding](../architecture.md#encoding), for the newer waits and the `.h` forms in [isa3.md](../isa3.md), and for `pbread` and `pbwrite` in [pblock.md](../pblock.md#instructions). \
What every instruction does to Z and C is in [Flags and state](../architecture.md#flags-and-state).

## Check it yourself

The tables are not written by hand. [`cards.py`](cards.py) holds each example with its values before and after, and two tests run them.

```sh
python3 docs/instructions/check.py      # two seconds, Python only: the assembler and the reference model
```

It also fails if the assembler has an instruction without a card, or if a table on this page differs from the cards.

On the circuit, after the commands of [Try it](../../README.md#try-it) up to `pip install`:

```sh
export PYTHONPATH=$PWD/docs/instructions
(cd test && make NODUMP=1 COCOTB_TEST_MODULES=test_cards)      # about ten minutes; PART=0/8 before make runs every eighth card
```

Here a host loads each example over SPI, runs it twice, with both flags 0 and with both flags 1, and reads back all registers, the flags, the pins and the time it took.
A [job on GitHub](../../.github/workflows/instructions.yaml) runs both tests.
The four packet instructions have no example of their own: [`tcp_echo.pe`](../../firmware/tcp_echo.pe) uses them, and [`test_tcp_echo.py`](../../test/test_tcp_echo.py) runs it.
