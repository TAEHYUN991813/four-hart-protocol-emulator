# Architecture

This page describes the whole chip. \
The chip runs serial protocols as firmware: four harts (processors) in two cores drive and read eight pins. \
Each hart has fixed clocks, so a program knows when a pin changes. \
Read this page to write firmware or a host program.

![Block diagram of the whole chip. Your PC or microcontroller reaches it through the host link, an SPI device, which loads the programs and moves bytes to and from the queues of the two cores. Each core has a program memory, a shared memory, byte queues, two harts and a Protocol Block, the one of core 1 smaller; two 4-byte queues join the cores. In green, the way out: both cores and the edge launcher, which a hart arms, meet in a wired AND, then delay lines on P0 to P3, then the eight pins. In blue, the way in: pins, delay lines, a synchronizer of two flip-flops, and from there both cores, the edge launcher and the capture, which the host link reads.](fig/chip0_full.png)

*The whole chip. \
Green is the way out to the pins, blue the way in. \
Every hart reaches all eight pins, and where two of them drive the same pin, a 0 wins, as on an open-drain bus. \
Not drawn: the general inputs and outputs, the self-test of the memories, the debug unit and the reset logic.*

## Why it is built this way

| Decision | What it gives | What it costs |
|---|---|---|
| Two programs take turns on one core, clock by clock | Every instruction ends at a known clock, whatever the other programs do; that is [proved for every program](verification.md).<br>No interrupts | A program gets every second clock: one instruction every 40 ns |
| Instructions that act on pins: set, shift, wait for an edge, wait for an exact time | A protocol reads almost like its timing diagram, and new protocols need no new hardware | A bit takes three to seven instructions, so a program alone ends near 3 MHz |
| One general [Protocol Block](pblock.md) per core in place of a unit per protocol | The program sets its line rules: lanes, codes, stuffing, checks.<br>In simulation it runs USB at 12 Mb/s, 10BASE-T and SPI at 25 MHz | The two blocks hold almost half of the flip-flops; one program of a core can use its block at a time |
| A [launcher](#predictive-launcher) that predicts the next edge of the other side's clock | A reply can change before the edge that it belongs to, so the chip can find where the other side reads | One launcher for four programs.<br>It has to see about 34 edges of a steady clock first |
| Programs and data in five SRAM macros | 1,024 instructions per core, and a record of 512 changes on the pins | A quarter of the core area.<br>A memory has one port: when the host reads the data memory, a program may wait one step, and a flag records it |
| Each pin is the wired AND of all four programs | Programs can be separate devices on one bus, as on an open-drain bus | A program that holds a pin low holds it low for all |
| Delay lines on four pins | Changes in steps of about 1 ns, where the clock gives 20 ns | They need a calibration, since the step depends on voltage and temperature |

## Structure

The chip is two cores around shared pins, with one host link. \
The table gives each block its instance name in `src/project.v`:

| Part | Instances | Notes |
|---|---|---|
| Host link | `u_host` (`pe_hostif`) | one SPI device for both cores; a command code names the core it is for ([Host SPI](#host-spi)) |
| Core 0 | `u_core` (`pe_core`: harts 0 and 1), `u_prog` (1024 x 16 SRAM), `u_shm` (512 x 16 SRAM), `u_in_fifo`, `u_out_fifo` | owns the capture, the Protocol Block and the frame buffer; its pad registers form the pins of all four harts |
| Core 1 | `u_core1` (the same `pe_core`: harts 2 and 3), `u_prog1`, `u_shm1`, `u_in_fifo1`, `u_out_fifo1` | the same firmware runs on it; its capture and frame instructions do nothing ([Two cores](#two-cores)) |
| Protocol Block, core 1 | `u_pblock1` (`pe_pblock` with `ADV = 0`) | the G4 functions of the Protocol Block for the hart of core 1 that `SU_OWN` bit 1 names; its pins join the same wired AND; no page 1 to 3, line mode or fine edges ([pblock.md](pblock.md#second-protocol-block-core-1-adv-0)) |
| Between the cores | `u_p01`, `u_p10` (`pe_fifo`) | four bytes each way, `txp` and `rxp` |
| Shared by all harts | pad registers and input synchronizers, `u_pel`, the general outputs, the delay line registers of `u_dly` (P0 to P3, [dly.md](dly.md)) | a write of core 0 wins over one of core 1 in the same clock |
| Core 0 only | `u_capture` with `u_capmem` (512 x 16 SRAM) | the capture |
| Protocol Block, core 0 | `u_pblock` (`pe_pblock`), `u_pulse` (`pe_pulse`), `u_frule` (`pe_frule`), `u_sym` (`pe_sym`) | the general line logic: lanes, clock phase, half-clock units, a waveform table, stuffing, sample point, line mode, edge-resynchronized sampling, pulses, frame rules and a symbol layer ([pblock.md](pblock.md)); used by the hart the host names with `SU_OWN` |
| Reset | `rst_m`, `rst_s` in `src/project.v` | synchronized release ([Timing](#timing)) |

**No dedicated protocol unit.** The RTL in `src/` has no line unit. \
The line functions are general functions of the Protocol Block (RTL revision `0x10`), each with its tests and proofs ([pblock.md](pblock.md)). \
These protocols are firmware on the block: USB full speed `firmware/usb_fs_pb.pe`, 10BASE-T `firmware/eth_pb.pe`, RMII at 10 and 100 Mbit/s `firmware/rmii_pb.pe` and SpaceWire `firmware/spw_pb.pe` ([usb_fs.md](usb_fs.md), [ethernet_pb.md](ethernet_pb.md), [rmii.md](rmii.md), [spacewire.md](spacewire.md)).

| Kind | Modules in `src/` now |
|---|---|
| Dedicated protocol units still in the RTL | none |
| The general block and its sub-modules | `pe_pblock` (the Protocol Block), `pe_sym` (symbol layer, G12), `pe_pulse` (pulses, G8), `pe_frule` (frame rules, G10) |
| General measuring tools | `pe_pel` (predictive launcher), `pe_capture` (capture) |
| Base | the cores, memories, FIFOs, host SPI, pads, delay lines (`pe_dly`), tick generators, debug unit and SRAM self test |

The first lines of `firmware/usb_fs_pb.pe` (FINE_PRE) set the delay lines of `pe_dly`, which is base logic, not the Protocol Block.

Five SRAM macros hold the larger storage; everything else is flip-flops (the register files of 16 bytes per core, six 4-byte FIFOs, the state of the harts and the blocks).

![Five memories between the host above and the cores below: program and shared memory of core 0, the capture memory fed by pins P0 to P7, shared and program memory of core 1.](fig/fig13a_memories.png)

*Each core has its own program memory and shared memory, and a fifth memory records changes on the pins (32 by default, up to 512). \
They are drawn in their order on the die.*

![Byte map of the shared memory of core 0: data memory from 0x000, used with the host; frame buffer from 0x200, used by the host and the Protocol Block; the other 768 bytes used by programs only. Programs can read and write all 1 KB.](fig/fig13b_sharedmap.png)

*Two areas of 128 bytes have a fixed use: the data memory for settings and results, and the frame buffer for packets. \
The rest is free for programs; on core 1 the frame buffer area is free too.*

`src/pe_ffmem.v`, a flip-flop memory, is in `src/` and in the source lists, but no block instantiates it.

## Pins

| Pin | Use |
|---|---|
| `ui[0:2]` | Host SPI SCK, CS_N, MOSI |
| `ui[3:7]` | General inputs |
| `uo[0]` | Host SPI MISO |
| `uo[1]` | Core has data for the host |
| `uo[2:7]` | General outputs |
| `uio[0:7]` | Protocol pins P0 to P7 |

Each of the four harts drives P0 to P7 through its own output and enable registers. \
A pin is enabled when any hart enables it and is low when any hart drives it low, high when one drives it high and none low (a wired AND, like an open-drain bus with a pull-up), so the harts can be several devices on one bus: `docs/dual_role.md`. \
Core 0's pad registers form the pins from the drives of both cores. \
`low`, `high`, `rel`, `shout`, `wrp` and `woe` change only the registers of the hart that runs them; `rdp`, `shin`, `waitp` and the capture read the pins after the synchronizer, as all harts see them. \
A launch (`plaunch`) changes the output bit of the hart that armed it, or with `pelsel.oe` its enable bit. \
The host never drives `uio`. \
No pad changes its output and its enable bit at the same clock edge where the state in between would be low: a push-pull drive from release sets the output bit one clock before the enable, a release from push-pull high clears the enable one clock before the output bit, so the pads show no pulse whatever the delays of the two paths ([dual_role.md](dual_role.md#pad-timing)).

## Timing

The clock is 50 MHz. \
One tick is two clocks, or 40 ns. \
Each hart runs one instruction per tick unless it stalls. \
Inputs pass through two synchronizer flip-flops. \
The check of the delay lines on P0 to P3 that an input has been still uses three flip-flops of its own ([dly.md, Calibration](dly.md#calibration)).

Reset: `rst_n` low resets every flip-flop at once, with or without a clock (all outputs 0, no protocol pin enabled). \
Its release is synchronized (`rst_m`, `rst_s` in `src/project.v`). \
The blocks leave reset at the second rising clock edge after `rst_n` rises, wherever in the clock period it rose. \
All leave at the same edge, a whole clock after the internal reset moved (half a clock for the few falling-edge flip-flops). \
What this means for a user:

- The first clock in which anything moves is two clocks later than `rst_n`. \
  Two is an even number, so the harts' clocks keep their phase against a count from the release.
- The zero fill of the shared SRAMs ends 130 clocks after `rst_n` rises. \
  A host access in that window is not served.
- `rst_n` must stay high for two clock edges before anything starts. \
  A low pulse of any width, also between two edges, resets everything.

`test/test_reset_sync.py` releases `rst_n` at 24 points of the clock period and checks the time of the internal release to the picosecond. \
A zero-delay simulation cannot show a recovery violation, so the timing itself is for the static timing report (recovery and removal of `rst_s`).

![Core 0. A red path shows one instruction: program memory, the switch that gives hart 0 and hart 1 their turns, hart 0, the pin registers, the eight pins. The host loads the program memory and shares the 1 KB memory with both harts. Core 1 is the same with harts 2 and 3. Below, four clocks of 20 ns: the harts run in turn, and in each clock the next word of the other hart is fetched.](fig/chip2_core.png)

*Inside one core. \
The red path is one instruction: fetched, run by the hart whose turn it is, written into the pin registers, and on the pins at the end of that 20 ns clock. \
The two harts take turns, so each runs one instruction every 40 ns.*

![Timing of the four harts: harts 0 and 2 run in one clock, harts 1 and 3 in the next; hart 1 waits for three of its turns while the other three run in all of theirs.](fig/fig03_barrel.png)

*Each hart (processor) has its own fixed clocks and gets one turn every 40 ns. \
Here hart 1 waits, and the other three still run in every one of their turns.*

The two harts of a core own alternating clocks (`slot` in `src/pe_core.v`), so a hart that waits or stalls uses only its own clocks. \
Both cores step on the same clocks: harts 0 and 2 execute in one clock, harts 1 and 3 in the next. \
The fetch from the SRAM program memory fits in the same rhythm (Memory choice, below).

Which hart of a core takes the first clock after a start follows from this. \
`slot` keeps toggling from the last soft reset, and a hart executes only in its own clock and only while its run bit is set (`exec` in `src/pe_core.v`). \
A CTRL byte that sets the run bits without the soft-reset bit therefore starts the two harts of a core one clock apart in either order, by the parity of the clock in which the byte ends. \
A CTRL byte with the soft-reset bit and the run bits together loads both in the same clock (`S_CTRL` in `src/pe_hostif.v`); that clock executes nothing and leaves `slot` at 0, so harts 0 and 2 always take the first clock. \
That soft reset also empties the host FIFOs and disarms the capture. \
On the board the first case gave the four-hart run of 2026-11-23 two phases, about half the repetitions each ([fpga/zcu104_demo/four_harts](../fpga/zcu104_demo/four_harts/README.md#board-run-1-2026-11-23-version-1-four_judge-differs)).

`tset P` sets a period of P ticks. \
Each `twait` ends exactly P ticks after the previous one, whatever ran in between, as long as that code takes less than P ticks. \
If it takes P ticks or more, the `twait` comes late: it ends at the next unit edge (at once with `tpre 0`), the next period starts from there, and the hart's sticky late flag records it (STATUS byte 3 bit 3 for hart 0, bit 7 for hart 1, cleared by soft reset). \
A host can run a protocol at its fastest setting and read this flag to see whether the firmware kept up. \
The same question can be asked before a program is loaded: `tools/petime.py` reads a `.pe` file and decides for every `twait` a hart can reach whether this flag can be set there ([petime.md](petime.md)).

`tpre n` (n = 0 to 7) makes the timer unit 2^n ticks for the hart that runs it: `tset`, `tsetr`, `twait`, every `.to` wait, the period event of `waite`, `tgeth` and `tgetl` all count units, so the longest period grows from 65535 ticks (2.6 ms) to 65535 x 128 ticks (335.5 ms). \
The unit restarts at `tset`, `tsetr` and `tpre` (the tick of a `tpre` still counts in the old unit: if it is the last tick of that unit, the count drops); the count drops on the last tick of each unit, and a period ends (a `twait` returns, a `waitp.to` gives up) only on such a tick. \
A period of P is therefore exactly P x 2^n ticks from one `twait` to the next and from `tset` to the first, and a late `twait` ends at the next unit edge. \
The two harts have their own prescaler. \
Soft reset sets n = 0, the timing of the first instruction set.

## Instructions

| Instruction | Meaning |
|---|---|
| `nop halt twait capon capoff` | System |
| `tgeth rd`, `tgetl rd` | Read the high or the low byte of the timer's count: the units left of the period, as they stand before this tick |
| `ldi rd,imm` / `addi rd,imm` / `cmpi rd,imm` | Immediate |
| `mov add sub and or xor rd,rs` / `shl shr rd` | ALU |
| `cmp test ra,rb` | ALU, flags only |
| `jmp jz jnz jc jnc call addr`, `ret` | Branch to word 0 to 511 of the PC's segment (512 words), one level of call: `call` keeps the address of the next word (after word 511 of a segment, word 0 of it), the next `call` overwrites it, `ret` jumps there and leaves it as it is |
| `ljmp addr`, `lcall addr` | Jump or call to any of the 1024 words; `ret` returns to a 10-bit address |
| `ldx rd, p:[ra]`, `stx rs, p:[ra]` | Load or store byte `{p, ra}` of the core's 1 KB shared SRAM, as `ld`/`st` in time |
| `dlyw sel, rs`, `dlyr rd, sel`, `dlyr.cal rd` | Write or read delay line register `sel` (0 to 3 the outputs of P0 to P3, 4 to 7 their inputs; `{enable, 0, tap[5:0]}`; bit 6 of register 0 turns the fine USB edges on), or read the calibration value `{in range, 0, taps per clock[5:0]}` ([dly.md](dly.md)) |
| `pelper rd, frac\|int\|hi` | Read a byte of the launcher's period estimate: the fraction (/256), the integer clocks mod 256, or their upper 7 bits ([below](#period-estimate-in-a-firmware)) |
| `tfn ra, rb`, `tfk ra, rb`, `tfm ra, rb`, `twait.f`, `twait.f.nb` | Set N (and start), k or M of the hart's fractional tick generator to `{ra, rb}` (a tick every N + k/M clocks); wait for the next tick, or take a pending one without waiting (Z = 1 if none was pending; a stopped generator gives Z = 0) ([Tick generators](#tick-generators)) |
| `djnz rd,addr` | Decrement `rd`, and branch if the result is not 0 (a 0 becomes 255 and branches) |
| `low high rel pin` | Drive low, drive high, release |
| `shout[.lsb][.od] rd,pin` | Put bit 7 of `rd` (`.lsb`: bit 0) on the pin and rotate `rd` left (`.lsb`: right) by one.<br>A 0 acts on the pin like `low`, a 1 like `high`, with `.od` like `rel`: so `shout` also enables its pin |
| `shin[.lsb] rd,pin` | Shift `rd` left and take the pin into bit 0 (`.lsb`: shift right, into bit 7), Z=1 if the pin is low |
| `rdp wrp woe gpo gpi reg` | Whole port: `rdp` reads P7 to P0, `wrp` and `woe` write the hart's output and enable bits, `gpo` writes bits 5 to 0 to gpo5 to gpo0 and ignores bits 7 and 6, `gpi` reads gpi4 to gpi0 into bits 4 to 0 and 0 into bits 7 to 5 |
| `waitp[.to][.frz] pin,level` | Wait for a level.<br>`.to` gives up when the timer ends and sets Z=1; a match sets Z=0 (and wins when both happen in one tick).<br>`.frz` stops the count on a match.<br>The ticks inside a `tpre` unit go on: with the count at 0 or 1, a `twait` or a `.to` wait still ends at the next unit edge.<br>A `.to` that gives up does not reload the timer: the count stays at its end, so the next `.to` wait (of `waitp`, `waitp2`, `waitm` or `waite`) gives up at the next timer unit, and a `twait` after it ends there too and sets the late flag; `tset`, `tsetr` or that `twait` (which reloads the period when it ends) starts the next period (`src/pe_core.v` 406, 439-440, 608-610, 617, 624) |
| `waitp2[.to][.frz] pa,la,pb,lb` | Wait until pin `pa` is at level `la` or pin `pb` at level `lb`, checked in every tick like `waitp`.<br>C = 1 when `pb` is at `lb` as it ends (also when `pa` matches in the same tick), C = 0 when only `pa` matched or on a timeout.<br>`.to` and `.frz` as for `waitp` |
| `tset imm`, `tsetr ra,rb` | Set the period and the count, and unfreeze the timer (nothing else but a soft reset does: a `twait` that ends while the timer is frozen loads the count and leaves it frozen): `imm` is 12 bits (0 to 4095), `{ra, rb}` 16 bits |
| `rxb[.nb] rd`, `txb[.nb] rs` | Host FIFO.<br>`.nb` sets Z instead of stalling, and `rxb.nb` then leaves `rd` as it was |
| `plaunch pin,val,off`, `plaunchr pin,val,rs` | Launch: change `pin` to `val` at the next predicted reference edge plus `off` clocks (`off` -64..63 immediate, or -128..127 signed in `rs`).<br>Stalls while a launch is pending |
| `pelsel[.oe] pin,pol` | Reference edge of the launcher: `pin`, `pol` 1 for rising, 0 for falling.<br>`.oe`: launches armed afterwards change the enable bit instead of the output bit (open drain), see Predictive launcher |
| `ld rd,addr`, `ld rd,[ra]`, `st rs,addr`, `st rs,[ra]` | Byte at `addr` (0 to 127) or at the address in `ra` (0 to 255), see Load/store address space |
| `rxarm`, `txframe rs`, `rxwait`, `rxbytes rd` | Frame buffer line: arm the receiver, send `rs` bytes from the frame buffer, wait for the receiver (Z=0: a good frame), read the received length (255 if longer).<br>In line mode for the Protocol Block (10BASE-T: [ethernet_pb.md](ethernet_pb.md), USB packets: [usb_fs.md](usb_fs.md), RMII: [rmii.md](rmii.md)) |
| `crc[.lsb] rd,n` | Feed the low `n` (1 to 8) bits of `rd` into the CRC register, MSB first (`rd[n-1]` first) or LSB first (`rd[0]` first) |
| `crcset ra,rb`, `crcpoly ra,rb` | CRC register or polynomial = `{ra, rb}` |
| `crcgh rd`, `crcgl rd` | Read the CRC register, high or low byte |
| `adc sbc rd,rs`, `cpc ra,rb` | Add, subtract with C in (C out; after `sbc` and `cpc` C is the borrow).<br>`cpc` writes nothing |
| `rlc rd`, `rrc rd` | Rotate left or right through C |
| `par rd`, `par ra,rb` | C = parity of `rd` (of `ra` AND `rb`), Z = 1 if that is 0; writes nothing |
| `jtab rs` | Jump to the word after `jtab` plus `rs` (0 to 255): a table of `jmp` |
| `tpre n` | Timer unit of this hart: 2^n ticks, n = 0 to 7 |

`tools/peasm.py` also accepts the aliases `erxon`, `etx`, `erxw`, `erxl`, `sur`, `suw` for `rxarm`, `txframe`, `rxwait`, `rxbytes`, `pbread`, `pbwrite` and assembles them to the same words.

### Flags and state

These rules fill gaps of the table above; the reference model `tools/peiss` (`docs/iss.md`, choices 1 to 8) was written with them and the lockstep test checks them against the RTL.

- Z and C belong to each hart. \
  The table says for every instruction what becomes of them. \
  An instruction that waits changes no flag before its last tick.

  | Instructions | Z | C |
  |---|---|---|
  | `nop halt twait twait.t twait.f tgeth tgetl tset tsetr tpre` | kept | kept |
  | `tfn tfk tfm`, `evs evc` | kept | kept |
  | `ldi`, `djnz`, `jmp jz jnz jc jnc call ret jtab ljmp lcall` | kept | kept |
  | `low high rel shout wrp woe` (`.h` too), `rdp gpo gpi` | kept | kept |
  | `ld st ldx stx`, `dlyw dlyr dlyr.cal pelper` | kept | kept |
  | `crc crcset crcpoly crcgh crcgl` | kept | kept |
  | `plaunch plaunchr pelsel`, `capon capoff`, `rxarm txframe rxbytes` | kept | kept |
  | words that do nothing | kept | kept |
  | `add addi adc` | 1 if the result is 0 | carry out |
  | `sub cmp cmpi sbc cpc` | 1 if the result is 0 | borrow (1: the unsigned result is below 0) |
  | `shl shr rlc rrc` | 1 if the result is 0 | the bit shifted out |
  | `mov and or xor test` | 1 if the result is 0 | kept |
  | `mov and or xor` with bit 4, `par` | 1 if the result is 0 | parity of the result (1: an odd number of ones) |
  | `shin` | 1 if the pin is low | kept |
  | `rxb txb rxp txp` | 0 when the byte moves; `.nb`: 1 if the FIFO is empty (`rxb rxp`) or full (`txb txp`) | kept |
  | `waitp waitm waite` | with `.to`: 0 on a match, 1 on a timeout; without `.to` kept | kept |
  | `waitp2` | as `waitp` | 1 if the second pin is at its level as the wait ends, else 0 (0 on a timeout) |
  | `rxwait` | 0 if a good frame is in the buffer, else 1; 1 for the hart that does not own the Protocol Block | kept |
  | `twait.f.nb` | 1 if the generator runs and no tick was pending, else 0 (0 with a stopped generator) | kept |
  | `pbread pbwrite` | 0 when the access completes; `.nb`: 1 if it would stall. \
  For the hart that is not the owner: `.nb` 1, plain form kept | kept |

- Every ALU instruction sets Z from its 8-bit result, `mov` too. \
  `and`, `or`, `xor`, `mov` and `test` keep C (their bit-4 forms set C to the parity instead). \
  `add`, `addi` and `adc` set C to the carry out; `sub`, `sbc`, `cmp`, `cpc` and `cmpi` set C to the borrow (1 when the unsigned result goes below 0, so equal operands give Z=1, C=0); `shl`, `shr`, `rlc`, `rrc` put the bit shifted out in C. \
  `shl` and `shr` shift a 0 in, `rlc` and `rrc` the old C.
- `shin` sets Z=1 when the pin is low. \
  `rxb` and `txb` set Z=0 when the byte moves (also the blocking forms); the `.nb` forms set Z=1 when the FIFO is empty or full. \
  `waitp` without `.to` keeps Z. \
  `waitp2` sets C as it ends (1: the second pin is at its level) and, without `.to`, keeps Z.
- `rel` releases the pin and also clears the hart's output bit for it (it is the open-drain form of `high`), so a later `woe` alone does not drive that pin high.
- The timer of a hart counts only in the ticks the hart runs: its run bit set and not halted, including the tick of a `halt`, a stalled tick and the tick in which `waitp.frz` matches.
- What an instruction has begun is finished: the byte of a load and a held `.h` write also land when the run bit of the hart is cleared in the clock after the instruction.
- After a `halt` the PC of the hart stays on the `halt`; STATUS shows this address.
- Soft reset acts on both cores. \
  It clears the harts' PCs (hart 1 to START1, hart 3 to START3), return addresses, flags, halted, late, timer, period, freeze, prescale, CRC and polynomial registers, the harts' pin registers (every pin released, output bit 0), the general outputs, the launcher and its reference pin, the host and peer FIFOs, and stops the Ethernet transmitter and receiver. r0 to r7, the data memory, the frame buffer and the program memory keep their contents (a load's late register write still lands), and the steal flag clears. \
  No instruction runs in the soft reset cycle.

### Encoding

Every instruction is one 16-bit word; bits 15 to 12 are the opcode. \
The layouts below are those of `tools/peasm.py`, written MSB first in groups of four bits. \
Field letters: `d` the register written or sent (`rd`, or `rs` for `txb`, `st` and `txframe`), `s` a second register, `a`/`b` the two registers of `cmp`, `test`, `tsetr`, `crcset`, `crcpoly` (`ra`, `rb`), `r` an address or offset register, `p` a pin (P0 to P7), `i` an immediate (8 bits for `ldi`, `addi`, `cmpi`: -128 to 255, kept modulo 256; 12 bits for `tset`; 7 bits for the `plaunch` offset and the `ld`/`st` address), `t` a 9-bit word address, `f` a function or sub-code; other letters are given in the row. \
Registers are r0 to r7, eight bytes per hart.

| Instruction | Bits 15..0 | Fields |
|---|---|---|
| `nop`, `halt`, `twait`, `capon`, `capoff`, `rxarm`, `rxwait` | `0000 0000 0000 ffff` | f = 0, 1, 2, 5, 6, 8, 10 |
| `tgeth rd`, `tgetl rd`, `txframe rs`, `rxbytes rd` | `0000 ddd0 0000 ffff` | f = 3, 4, 9, 11 |
| `pelsel[.oe] pin,pol` | `0000 000p ppoe 0111` | o = 1 rising, 0 falling; e = 1 for `.oe` (an RTL before revision `0x0E` ignores it) |
| `ldi rd,imm` | `0001 ddd0 iiii iiii` | |
| `addi rd,imm` | `0010 ddd0 iiii iiii` | |
| `cmpi rd,imm` | `0011 ddd0 iiii iiii` | |
| `mov add sub and or xor rd,rs` | `0100 ddds ss00 0fff` | f = 0 to 5 |
| `shl rd`, `shr rd` | `0100 ddd0 0000 0fff` | f = 6, 7 |
| `cmp ra,rb`, `test ra,rb` | `0100 aaab bb00 1fff` | f = 2 (`sub`), 3 (`and`); bit 3 = flags only, no write |
| `jmp jz jnz jc jnc call addr` | `0101 ffft tttt tttt` | f = 0 to 5 |
| `ret` | `0101 1100 0000 0000` | f = 6 |
| `djnz rd,addr` | `0110 dddt tttt tttt` | |
| `low pin`, `high pin`, `rel pin` | `0111 000p pp00 00ov` | `low` o v = 0 0, `high` 0 1, `rel` 1 1 |
| `shout[.lsb][.od] rd,pin` | `0111 dddp pp00 1lo0` | l = LSB first, o = open drain |
| `shin[.lsb] rd,pin` | `0111 dddp pp01 0l00` | l = LSB first |
| `rdp wrp woe gpo gpi rd` | `0111 ddd0 00ff f000` | f = 3 to 7 |
| `waitp[.to][.frz] pin,level` | `1000 000p pp00 0zev` | v = level, e = `.to`, z = `.frz` |
| `waitp2[.to][.frz] pa,la,pb,lb` | `1000 qqqp pp1w 0zev` | p, v = `pa`, `la`; q, w = `pb`, `lb`; e, z as `waitp` |
| `tset imm` | `1001 iiii iiii iiii` | 12-bit period in ticks |
| `tsetr ra,rb` | `1010 aaab bb00 0000` | period = `{ra, rb}` |
| `rxb[.nb] rd`, `txb[.nb] rs` | `1011 ddd0 0000 00nx` | x = 1 `txb`, n = `.nb` |
| `rxp[.nb] rd`, `txp[.nb] rs` | `1011 ddd0 0000 01nx` | x = 1 `txp`, n = `.nb`; the peer FIFOs of the other core |
| `plaunch pin,val,off` | `1100 pppv 0iii iiii` | 7-bit signed offset |
| `plaunchr pin,val,rs` | `1100 pppv 1000 0rrr` | offset in `rs` |
| `ld rd,addr`, `st rs,addr` | `1101 dddw 0iii iiii` | w = 1 store; address 0 to 127 |
| `ld rd,[ra]`, `st rs,[ra]` | `1101 dddw 1000 0rrr` | address in `ra` |
| `crc[.lsb] rd,n` | `1110 ddd0 0000 lnnn` | l = LSB first, nnn = n - 1 |
| `crcset ra,rb`, `crcpoly ra,rb` | `1110 aaab bbff f000` | f = 2, 3 |
| `crcgh rd`, `crcgl rd` | `1110 ddd0 00ff f000` | f = 4, 5 |
| `tpre n` | `0000 0000 0nnn 1100` | f = 12 |
| `adc rd,rs`, `sbc rd,rs` | `0100 ddds ss01 0fff` | f = 1, 2; bit 4 = with C |
| `cpc ra,rb` | `0100 aaab bb01 1010` | `sbc`, flags only |
| `rlc rd`, `rrc rd` | `0100 ddd0 0001 0fff` | f = 6, 7 |
| `par ra,rb` | `0100 aaab bb01 1011` | `and`, flags only; `par rd` = `par rd,rd` |
| `jtab rs` | `0101 111s ss00 0000` | f = 7 |

Bit 8 of the branch and `djnz` words is bit 8 of the target, so a program inside the first 256 words assembles to words with that bit 0. \
Opcode `0xF` holds `ljmp`, `lcall`, `ldx` and `stx` (section [1024-word program](#1024-word-program)) and `dlyw`, `dlyr` and `dlyr.cal` (bit 11 = 0, bits 5:3 = 001; [Delay lines](#delay-lines-of-p0-to-p3)). \
`dlyw` needs bits 7:6 = 10 and `dlyr` bit 7 = 0. \
Bits 5:3 = 101 are the [tick generator](#tick-generators) rows. \
Each of the 65,536 words has a defined effect. \
These words do nothing, and the PC advances: system code 15, `evs` and `evc` with n below 4, functions 6 and 7 of opcode `0xE`, `1111 0xxx 1100 1xxx`, and `1111 0xxx 1110 1xxx` but for `twait.f` and `twait.f.nb`. \
An ALU word with bit 3 = 1 and a function other than 2 and 3 sets the flags of that function and writes no register. \
A `low`, `high` or `rel` word with o v = 1 0 does what `low` does. \
The core ignores the bits in the table below; write them as 0.

| Opcode | Instructions | Bits that the core ignores |
|---|---|---|
| `0x0` | `nop halt capon capoff rxarm rxwait` | 11 to 4 |
| `0x0` | `twait` | 10 to 4 |
| `0x0` | `tgeth tgetl txframe rxbytes` | 8 to 4 |
| `0x0` | `pelsel` | 11 to 9 |
| `0x0` | `tpre` | 11 to 7 |
| `0x0` | `evs evc` | 11, 7 to 4 |
| `0x0` | `twait.t` | 7 to 4 |
| `0x1` | `ldi` | 8 |
| `0x2` | `addi` | 8 |
| `0x3` | `cmpi` | 8 |
| `0x4` | `mov add sub and or xor cmp test mov.p adc sbc and.p or.p xor.p cpc par` | 5 |
| `0x4` | `shl shr rlc rrc` | 8 to 5 |
| `0x5` | `ret` | 8 to 0 |
| `0x5` | `jtab` | 5 to 0 |
| `0x7` | `low high rel low.h high.h rel.h` | 11, 10, 2 |
| `0x7` | `shin` | 1, 0 |
| `0x7` | `rdp gpo gpi` | 8 to 6, 2 to 0 |
| `0x7` | `wrp wrp.h woe woe.h` | 8 to 6, 2, 1 |
| `0x8` | `waitp` | 11 to 9, 4 |
| `0x8` | `waitm` | 4 |
| `0x8` | `waite` | 8 to 6, 4, 0 |
| `0xA` | `tsetr` | 5 to 0 |
| `0xB` | `rxb txb rxp txp` | 8 to 3 |
| `0xC` | `plaunchr` | 6 to 3 |
| `0xD` | `ld.r st.r` | 6 to 3 |
| `0xE` | `crc crc.lsb` | 8 to 6 |
| `0xE` | `crcset crcpoly` | 2 to 0 |
| `0xE` | `crcgh crcgl` | 8 to 6, 2 to 0 |

`mov.p`, `and.p`, `or.p` and `xor.p` are names for the words with bit 4 set (`0x4010`, `0x4013`, `0x4014`, `0x4015` for r0, r0). \
The assembler `tools/peasm.py` has no such mnemonics: it drops an ending that it does not know, without a message, and makes `mov.p` a plain `mov`.

### Extended instructions

These use encodings the first instruction set left free: ALU bit 4, branch condition 7, system code 12, and bit 5 of `waitp` with bits 11 to 9 and 4 (the assembler of that set wrote them as 0). \
Every program written for the first instruction set assembles to the same words (`test/check_asm_compat.py` compares all firmware files and every program the tests assemble, old assembler against new), and opcode `0xF` serves the 1024-word program. \
Each takes one tick, like every instruction that does not wait.

| Instruction | Encoding | Operation | Z | C | Ticks |
|---|---|---|---|---|---|
| `adc rd,rs` | `0x4011` + rd, rs | rd = rd + rs + C | result = 0 | carry out | 1 |
| `sbc rd,rs` | `0x4012` + rd, rs | rd = rd - rs - C | result = 0 | borrow out | 1 |
| `cpc ra,rb` | `0x401A` + ra, rb | ra - rb - C, nothing written | result = 0 | borrow out | 1 |
| `rlc rd` | `0x4016` + rd | rd = {rd[6:0], C} | result = 0 | old rd[7] | 1 |
| `rrc rd` | `0x4017` + rd | rd = {C, rd[7:1]} | result = 0 | old rd[0] | 1 |
| `par ra,rb` | `0x401B` + ra, rb | ra AND rb, nothing written | value = 0 | parity (1 = odd number of ones) | 1 |
| `mov`, `or`, `xor` with bit 4 | `0x4010`, `0x4014`, `0x4015` + rd, rs | as without bit 4 | result = 0 | parity of the result | 1 |
| `jtab rs` | `0x5E00` + rs | PC = PC + 1 + rs, modulo 512 | unchanged | unchanged | 1 |
| `tpre n` | `0x000C` + n << 4 | timer unit 2^n ticks, unit count restarts | unchanged | unchanged | 1 |
| `waitp2 pa,la,pb,lb` | `0x8020` + pa << 6, la, pb << 9, lb << 4 (`.to` + 2, `.frz` + 4) | ends when `pa` is at `la` or `pb` at `lb` | `.to`: 0 on a match, 1 on a timeout; else unchanged | 1: `pb` at `lb`; 0: only `pa`, or timeout | 1 per tick until it ends, as `waitp` |

"+ rd, rs" means rd in bits 11 to 9 and rs in bits 8 to 6, as in the table above. \
A 16-bit add is `add lo; adc hi`, a subtract `sub lo; sbc hi`, an unsigned compare `cmp lo; cpc hi` (C = 1: below); Z then refers to the high byte. \
`shl lo; rlc hi` shifts a 16-bit value left. \
A table jump is `jtab r` followed by `jmp` entries (two ticks to the case). \
LIN PID parity bits are `par id,mask` with mask `0x17` and `0x3A`. \
`test/test_isa2.py` checks each against Python models, including all 256 parity values, carries in both states at 0x00, 0x7F, 0x80 and 0xFF, a table across word 256, a jump past word 511, and prescaled periods measured on a pin for n = 0 to 7.

`waitp2` lets one hart wait for two events at once. \
With per-hart pin registers (dual_role.md) a hart that drives a pin must also be the one that releases it, so a hart that waits for the next clock edge of a bus must see the end of the transfer in the same wait. \
`firmware/eeprom93.pe` waits for each CLK edge of a read with `waitp2 CLK, level, CS, 0` and releases DO on C = 1 (TCZ 140 to 160 ns at the end of a read instead of 1000 to 1390 ns, [eeprom93.md](eeprom93.md)). \
Its wake-up delay is that of `waitp` on either pin. \
`test/test_isa2.py` `test_waitp2` checks Z and C for a wake by the first pin, the second and both in one tick, with and without `.to`, the timeout (Z = 1, C = 0), `.frz`, and the delay from the pin change to the next instruction against `waitp` for both pins at eight phases of the tick.

## Host SPI

A transaction ends when CS_N has been high for four clocks in a row (80 ns at 50 MHz). \
A shorter high pulse inside a transaction, a glitch on the line, is ignored and the bytes after it stay data of the same command (`test_int6_cross.test_cs_glitch_ignored`).

The command list is at the top of `src/pe_hostif.v`. \
A bit marked reserved is ignored when it is written (no flip-flop takes it) and should be written 0; `LINE_CFG` and the other configuration bytes are write-only, with no command that reads them back. \
In short:

| Byte | Command |
|---|---|
| `0x01` | CTRL: bit 0 runs hart 0, bit 1 runs hart 1, bit 2 is a soft reset (it also stops the Protocol Block at once, see Ethernet), bits 3 and 4 run harts 2 and 3 of core 1 |
| `0x02` | START1: hart 1 start address; one byte below 256, or bits 9:8 then the low byte |
| `0x04` | START3: hart 3 start address, as START1 |
| `0x05` | STATUS2: STATUS with the hart fields of core 1 in the same places: flags `{halted[3:2], run[3:2], ...}`, pc2, pc3, `{late3, in1 count, late2, out1 count}`, byte 6 `{0 x2, steal, wdrop, pc3[9], pc2[9], pc3[8], pc2[8]}`, ID `0x51` in byte 5; the revision in byte 11 as in STATUS |
| `0x14` to `0x17`, `0x22`, `0x23` | PROG_W, PROG_R, DATA_W, DATA_R, FIFO_W, FIFO_R of core 1, as `0x10` to `0x13`, `0x20`, `0x21` |
| `0x03` | STATUS: flags `{halted, run, eth busy, launcher locked, capture state}`, pc0, pc1, `{late1, in count, late0, out count}`, `{launcher err, 0, capture count[5:0]}`, ID `0x50`, `{0 x2, steal, wdrop, pc1[9], pc0[9], pc1[8], pc0[8]}`, `{triggered, deep, 0 x4, capture count[9:8]}`, capture count[7:0], `{0 x7, trigger index[8]}`, trigger index[7:0], the RTL revision (byte 11), then `0x50` up to byte 15; the 16 bytes repeat. for `wdrop` and the revision see [below](#status-revision-byte-and-dropped-writes) |
| `0x10`, `0x11` | PROG_W, PROG_R: program memory, a one-byte start address (0 to 255) then hi, lo pairs; the auto increment goes on to word 1023, so a program of more than 256 words is written from 0.<br>Both only while both harts of the core are stopped: a PROG_W word is otherwise dropped (`wdrop`), and a PROG_R returns the words the running core fetches, not the ones asked for |
| `0x12`, `0x13` | DATA_W, DATA_R: data memory at the load/store addresses below, address then bytes with auto increment.<br>DATA_W writes only while both harts of the core are stopped (a byte is otherwise dropped, `wdrop`); DATA_R reads at any time (0 at the frame buffer addresses) |
| `0x18`, `0x1C` | DATA_RD of core 0, core 1: address, one dummy byte (answered `0x00`), then bytes as DATA_R; the first byte is read ahead during the dummy byte ([host_read_steal.md](host_read_steal.md#draft-build-v3)).<br>An RTL before revision `0x0F` ignores the code and takes the address byte as the next command, so a host reads the revision first |
| `0x20`, `0x21` | FIFO_W, FIFO_R: bytes to and from the core |
| `0x30` | CAP_CFG: pin mask, `{pre-trigger[2:0], deep, prescale[3:0]}`, then optionally trigger mask, trigger value, `{0 x3, falling, rising, edge pin[2:0]}`.<br>The second byte clears the trigger, so two bytes mean the capture without trigger ([capture.md](capture.md)) |
| `0x31`, `0x33` | CAP_ARM, CAP_STOP |
| `0x32` | CAP_R: word address 0 to 63 (capture entries in 0 to 31, or the frame buffer; an entry is shown at word w while frame buffer word w has not been written after it, [capture.md](capture.md#default-capture-in-the-sram)), then hi, lo pairs.<br>A first address byte with bit 7 set reads the deep capture memory instead: `0x80 \| entry[8]`, then `entry[7:0]`, entry 0 = the oldest kept |
| `0x34` | PEL_R: launcher period estimate, hi byte (integer clocks mod 256) then lo byte (fraction /256), repeating |
| `0x35` | CONT_R: pin contention flags P7..P0, one byte per byte clocked; the flags are cleared when the chip takes them for the next byte, also if the host stops before that byte (see Pin contention flags); an RTL before revision `0x0E` ignores the code |
| `0x36` | CAP_RD: as CAP_R with one dummy byte (answered `0x00`) after the address byte or bytes.<br>Before revision `0x0F`: as for `0x18` |
| `0x40` | FRAME_W: word address, then hi, lo byte pairs.<br>Frame byte 2k is the hi byte of word k |
| `0x41` | FRAME_TX: length in bytes after the SFD (max 128; a larger value is ignored and nothing is sent), starts sending |
| `0x42` | LINE_CFG: bits 4 to 0 are reserved (0); the FCS and the address filter of Ethernet are settings of the Protocol Block's firmware ([ethernet_pb.md](ethernet_pb.md), [rmii.md](rmii.md)).<br>Bits 7 to 5 are reserved: the byte is taken and ignored, no value selects a unit (the value 4 is kept for a CAN FD bit engine, designed but not built: [canfd.md](canfd.md)) |
| `0x43` | RX_ARM: bit 0 = 1 arms the receiver for one frame (ignored while transmitting or while the capture is armed, and in line mode unless the Protocol Block's EDGE emode is 2 or 3, [pblock.md](pblock.md)), 0 cancels.<br>Either write, when it is taken, clears done, fcs ok and len of `RX_STATUS`; an arm that is not taken clears them too while no receive is in progress (it means the frame before has been read) and changes nothing during a receive, and fcs ok has a meaning only while done is set (it reads 0 otherwise): the ABI of every receiver, the line mode of the Protocol Block included ([pblock.md](pblock.md) "Line mode in the chip") |
| `0x44` | RX_STATUS: `{receiving, done, fcs ok, 0, 0, len[10:8]}`, `len[7:0]`, repeating.<br>The first 128 bytes are read with CAP_R |
| `0x45` | RX_MATCH: reserved; the six bytes that follow are taken and kept by no flip-flop (the station address of the address rule is a setting of `eth_pb.pe` or `rmii_pb.pe`, written with `DATA_W`) |
| `0x47` | LINE_W: a line setting address (0 to 15), then bytes written with auto increment into the line settings of the Protocol Block of core 0 (pe_pblock, [pblock.md](pblock.md) "Line mode in the chip").<br>While its settings take frames from the buffer (fb_tx) or receive into it (fb_rx), `FRAME_TX`/`txframe` and `RX_ARM`/`rxarm` run it, on the same buffer and `RX_STATUS` |
| `0x48` | MBIST: one byte `cfg` = `{0 x3, alg, allbg, macro[2:0]}` starts the self test of one SRAM macro (`alg` 0 March C-, 1 March SS; `allbg` 1 five data backgrounds; macro 0 core 0 program, 1 core 0 shared SRAM, 2 capture SRAM, 3 core 1 program, 4 core 1 shared SRAM), then the result bytes as MBIST_R.<br>Nothing starts while any run bit of CTRL is set, while a test runs, or for macro 5 to 7.<br>While a test runs, CTRL leaves the run bits 0 and PROG_W and DATA_W are dropped with `wdrop`.<br>The test destroys the contents of the macro ([mbist.md](mbist.md)) |
| `0x49` | MBIST_R: result bytes 0 to 11 of the last test with auto increment: `{busy, done, fail, alg, allbg, macro[2:0]}`, failing reads (2 bytes), first failure `{element[2:0], op[2:0], address[9:8]}`, `address[7:0]`, syndrome (2 bytes), `{background[2:0], 0, bit[3:0]}`, clocks of the run (3 bytes), `0x4D`; bytes 12 to 15 read 0, then byte 0 again |
| `0x50` | DBG_W: a debug register number (0 to 15), then bytes written with auto increment: breakpoints, single steps, the hart and word of an injected instruction, stop bits ([debug.md](debug.md#host-commands)).<br>The same code is the ID byte of STATUS; as a command byte it is DBG_W |
| `0x51` | DBG_R: a debug register number, then bytes read with auto increment; register 13 holds Z and C of the four harts, register 14 reads `0xDB` ([debug.md](debug.md#host-commands)) |

`host/pehost/chip.py` also defines CMD_ETH_W, CMD_ETH_TX, CMD_ETH_CFG, CMD_ETH_RXC, CMD_ETH_RXS and CMD_ETH_MAC as aliases of the codes `0x40` to `0x45`.

### STATUS: revision byte and dropped writes

STATUS and STATUS2 carry the RTL revision and a flag for dropped writes.

- **Byte 11 is the RTL revision** (`RTL_REV` in `src/pe_hostif.v`, `0x10` in this tree), in STATUS and in STATUS2. \
  A host reads it to know which commands the RTL has ([list of values](#how-it-got-here)). \
  An RTL from before the byte answers the filler `0x50` there, so `0x50` is never a revision. \
  Bytes 12 to 15 are `0x50`.
- **Byte 6 bit 4 is `wdrop`**, set when a PROG_W word or a DATA_W byte was dropped because a hart of the core it was for was running. \
  It is one flip-flop for both cores, shown in STATUS and STATUS2 alike, sticky, and cleared by a soft reset, like `steal` beside it and the late flags. \
  A write that is taken, a DATA_W to an address that is not data memory (`0x20` to `0x9F`, never written), and reads do not set it. \
  A host that loads a program can read it once afterwards instead of reading the program back.

The host must read MISO before it raises SCK: the chip loads the next byte into its shift register a few clocks after the 8th SCK rise of a byte, not at the following SCK fall, so a host that raises SCK and samples MISO later than about 80 ns reads the first bit of the next byte in place of the last bit of each byte ([bringup.md](bringup.md#two-things-a-host-must-know)). \
A hardware SPI master in mode 0, which samples at the rising edge, is not affected.

`test/test_status_ext.py` checks both additions on the pins, for both cores; `test/controls.sh` `st_*` has eight weakened copies (the revision left as the filler or in byte 12, the flag never set, not for DATA_W, for any DATA_W address, for core 0's run bits only, not sticky, not cleared), each caught.

## Load/store address space

| Address | Contents |
|---|---|
| `0x00` to `0x1F` | Data memory, bytes 0 to 31 |
| `0x20` to `0x9F` | Frame buffer byte `address - 0x20` (the Ethernet buffer).<br>A `st` here is dropped while the capture is armed or recording, the Protocol Block feeds a frame from the buffer or its receiver holds it (`rx_lock`); a later `ld` reads the old byte ([capture.md](capture.md)) |
| `0xA0` to `0xFF` | Data memory, bytes 32 to 127 (the byte index is `address[6:0]`) |

An absolute `ld`/`st` reaches 0 to 127, which covers every Ethernet, ARP, IP and ICMP header field; the register form reaches all 256. \
A store to the frame buffer follows the same rule as `FRAME_W`: it is dropped while the capture is armed or running, while the transmitter is busy and while the receiver owns the buffer. \
A dropped store does not ask for the SRAM port: it takes one tick, is never refused and does not set the steal flag. \
With the line settings of the Protocol Block the receive area and `rx_lock` decide whether stores go on while a receive is armed (USB full speed: [usb_fs.md](usb_fs.md)).

## Data memory

128 bytes for `ld` and `st` (32 at `0x00` to `0x1F`, 96 at `0xA0` to `0xFF`) in each core, shared by the two harts of the core. \
It is part of the core's shared SRAM ([below](#shared-sram)). \
A store is visible to a load of either hart in the next tick, so one hart can fill a buffer and the other can send it, with a byte in the memory as the flag between them. \
Soft reset keeps the contents, like the program memory. \
The host writes it with `DATA_W` while both harts are stopped, which is how settings reach a firmware without assembling it again (speed, mode, address; the `.equ` values are only defaults), and reads it with `DATA_R` at any time, for results or a register map that a device firmware serves. \
The hart isolation proof treats the data memory like the FIFOs: it is a channel between the harts on purpose, so the proof shows that hart 0 reads and writes the same addresses whatever hart 1 does, and takes the byte a load returns as an input.

<a id="shared-sram-branch-int5"></a>

## Shared SRAM

The data memory and the frame buffer live in one SRAM macro per core, `RM_IHPSG13_1P_512x16_c2_bm_bist` in `src/pe_shm.v` (`u_shm`, 1 KB). \
Bytes `0x000` to `0x07F` are the data memory and `0x200` to `0x27F` the 128-byte frame buffer of the Protocol Block. \
The rest is free for firmware, which reaches it with `ldx` and `stx`. \
The macro has one port and a synchronous read, and `ld` and `st` are timed around it:

- A `ld` or `st` goes to the SRAM at the edge that ends its cycle. \
  A store is therefore visible to a load of either hart of the core in the next tick.
- A load's byte comes out of the SRAM after that edge and is written into the register file at the next edge, through a second write port (`src/pe_rf.v`), in the other hart's cycle. \
  The loading hart's next instruction is two clocks away, so it reads the loaded value. \
  The register changes one clock later than the load's cycle; the reference model in `tools/peiss` follows this ([iss.md](iss.md)).
- Only the hart that owns a clock can execute a `ld`/`st` in it, so the two harts of a core never meet at the SRAM port.
- The host and the Protocol Block of core 0 share the port. \
  An edge goes, in this order, to the zero fill after reset (128 clocks: data memory and frame buffer to 0), the host (an SPI byte is answered one clock later, so its access cannot wait), the Protocol Block when it cannot wait (its write queue full or its oldest word waiting 7 clocks, or its read cache missing the current or the next word for 3 clocks), the executing hart, then a queued word, the host's read-ahead and the cache fill at free edges. \
  A hart refused at its edge waits one tick like any stall (only its timer moves) and the sticky steal flag (STATUS byte 6 bit 5, cleared by soft reset) records it. \
  With the flag at 0 no hart was ever refused, so every hart's timing is exact. \
  What one hart does can decide that the other one is refused: an edge it takes with a `ld` or `st` is not free for the queue, the cache or the host's read-ahead, which may then need the next edge, the other hart's. (A comment in `src/pe_shm.v` says that the grant never depends on what a hart did. That is wrong; the RTL is frozen, so the comment stays.)
- The host reads ahead: the next `DATA_R` byte is known one SPI byte (at least 64 clocks) early and the first one when 7 address bits are in; the next `CAP_R` frame buffer word one word early. \
  `pe_shm` reads such a word at a free edge and keeps it until the access comes or a write changes it, so a host read takes a hart's edge only when the harts left no free edge in between (both harts doing `ld`/`st` in every tick), or for the first word of a `CAP_R`. \
  Host writes (`DATA_W` only while both harts are stopped, `FRAME_W`) take their edge.
- The Protocol Block reads the frame through a cache of four words and write it through a queue of four words, filled and drained at free edges. \
  RMII at 100 Mbit/s moves one word every 8 clocks; the repository's firmware holds the port for at most 19 edges in a row (two harts, 9 `ld`/`st` each in a row, from a static count over 129 files). \
  A load or a host read of a word that is still in the queue gets the queued word, and a store or `FRAME_W` to it also changes the queued copy, so a read always returns the last write. \
  A receiver counts as owning the buffer until its queue is empty (`rx_own` in `src/project.v`), so `rxwait`, `RX_STATUS`, a send and a capture arm see the whole frame in the SRAM.
- `DATA_R` of a frame buffer address reads 0 and `DATA_W` there is dropped.

The SRAM has no reset: bytes outside the two zero-filled areas start unknown (`ld`/`st` reach none of them; `ldx`/`stx` do).

A host read can still take an edge from a hart when no edge is free in its read-ahead window (8 clocks for the first DATA_R byte); the commands DATA_RD and CAP_RD give the first byte the window of a whole SPI byte, and [host_read_steal.md](host_read_steal.md#draft-build-v3) states when a read still steals.

## CRC

Each hart has a 16-bit CRC register and a 16-bit polynomial register, so the harts can check different protocols at once. \
For each bit that `crc` feeds, the register shifts by one and takes a 0 in; if the bit that left it differs from the fed bit, the polynomial is XORed into the register. \
`crc rd,n` shifts `n` bits through the register in one tick, so a byte costs one instruction and a bit-serial protocol can feed each bit as it arrives. \
Any CRC up to 16 bits fits:

- MSB first (`crc`): the w-bit CRC and its polynomial are left aligned. \
  CRC-15/CAN uses polynomial `0x8B32` (0x4599 << 1), init 0, and the result is the register >> 1. \
  CRC-16/CCITT uses `0x1021`, init `0xFFFF`.
- LSB first (`crc.lsb`): the reflected polynomial and the CRC sit in the low w bits. \
  CRC-16/USB uses `0xA001`, init `0xFFFF`, result inverted. \
  CRC-5/USB uses `0x14`, init `0x1F`, result inverted.

Any final XOR is one `xor` in the firmware. \
Soft reset clears both registers. \
`firmware/crc.pe` computes the CRC of a message from the host; `test/test.py` checks it against the catalogue check values of six standard CRCs and against a bit-by-bit model.

## Capture

`0x30` sets the pin mask and a prescale of 2^n clocks. \
`0x31` or `capon` arms it. \
The first watched change writes entry 0, and each later change writes `{pins, dt}`. \
A dt of 255 with unchanged pins is a filler entry for long gaps. \
Capture stops after 32 entries. \
The prescaler restarts at arm, so the tick grid is aligned to the arm and the same pin pattern after an arm always gives the same dt values.

Deep mode (`CAP_CFG` byte 2 bit 4) records the same entries into a second SRAM macro, 512 of them, read in time order with `CAP_R`. \
Both modes take a trigger (a pin pattern, an edge of one pin, or both), and deep mode can keep up to 448 entries from before the trigger in a ring. \
Details, host sequences and the checks are in [capture.md](capture.md).

## Predictive launcher

![Top, six steps in a row: the other side's clock, measure its period, predict the next edge, add an offset in steps of 20 ns, change the pin, the other side reads. A hart arms the change. Below, the same in time: the clock with one measured period, the next edge predicted one period later, and three replies that change three steps before that edge, on it, and three steps after it.](fig/chip3_launcher.png)

*The launcher measures the period of the host's clock and predicts its next edge (dashed). \
The reply can then change before, on or after that edge, in steps of 20 ns.*

`src/pe_pel.v` watches one protocol pin chosen by `pelsel` (after the synchronizer), measures the interval between its reference edges and keeps a period estimate `per` (15.8 fixed point, 8 to 32767 clocks) with a phase accumulator that predicts the next edge. \
An interval is consistent when it is within -8 to +7 clocks of the integer part of `per`. \
It moves `per` toward itself by 1/4 of the error for the first 8 updates and by 1/16 afterwards, and sets the phase correction `dph` (6.8 fixed point, so the prediction can be up to 63 clocks off `per`) to 7/8 of (`dph` minus the error). \
The error, the interval minus `per`, is -2303 to 1792 in 1/256 clock, and neither it nor `dph` wraps (`formal/pe_pel_props.sv`, property 6). \
It locks after 32 consistent intervals and drops the lock when two periods pass without an edge. \
The edge counter stops at 32768 clocks, so for periods above 16384 clocks the lock is kept until the next edge instead. \
An interval more than 7 clocks too long is a pause: the edge that ends it re-anchors the phase and keeps the period, so the lock returns at that edge. \
An interval more than 8 clocks too short, or a second long one in a row, restarts the estimate. \
The kept period is not learned again: a new period within -8 to +7 clocks of it is a consistent interval, followed with the gain 1/16 while the launcher stays locked, and the phase correction first moves the prediction further the wrong way. \
`test/test_pel_step.py` measures it on the chip (lock at 100 clocks, a pause of 3,000 clocks, then 100 + s clocks): for s = -8, -7, -4, -2, -1, +1, +2, +4, +7 the predicted edge is off by up to +33, +29, +16, +8, +4, -5, -9, -17, -30 clocks (positive: late) and more than 1 clock off up to the 64th, 62nd, 53rd, 42nd, 30th, 41st, 52nd, 63rd and 72nd edge after the pause, with `locked` 1 and `err` 0 throughout, equal to an integer model of the estimator edge for edge [measured, RTL, Icarus 11]. \
This is kept on purpose: the lock needs 32 consistent intervals, so a launcher that learned again after every pause would never lock for a host that sends a few bytes at a time, and with the kept estimate it takes a slightly changed period like jitter and follows it slowly. \
A host that changes its clock soft-resets the chip; a firmware that must follow a new period makes the launcher start again by looking away twice: `pelsel` on an idle pin over one reference edge, twice, so that it sees two intervals of two periods and one of one period, of which one is a second long interval or a short one (`clkfollow_tx.pe`; `margin_i2c.pe` puts in one short interval instead). \
After either, every launch of the test is within 1 clock of its reference edge from the first one; a control without the look-away is up to 6 clocks off on the same edges. \
With an estimate of 32761 clocks or more a pause reads as a consistent interval, since the counter stops at 32768 (integer model only). \
The RTL is not changed for this.

`plaunch` reserves one pin change at the predicted next edge plus a signed offset in clocks. \
The pin changes in the clock where `pin_out` is written, so the host sees it at edge + offset within one clock (the firmware must have enabled the pin). \
The reservation is relative to the last edge seen at arm time, so later edges do not move it. \
"Next edge" means the next one the launcher has not seen yet: an arm placed within the synchronizer delay (three clocks) after a launch at offset 0 still targets the edge that launch was placed on. \
Only one reservation exists and all four harts share it: `plaunch` stalls the arming hart while one is pending, and `pelsel` from any hart changes the reference for all. \
A launch changes the output bit of the hart that armed it (with `pelsel.oe` the enable bit, below); if that hart writes the same pin with a plain write (`low`, `high`, `rel`, `shout`, `wrp`, `woe`, `twait.t`) in the clock where the launch fires, the launch wins for that bit. \
A `.h` write lands one clock later and wins over the launch ([isa3.md](isa3.md#how-h-is-built)). \
Clearing the run bits does not touch the launcher; a pending launch still fires. \
Soft reset clears the launcher state, the reference pin selection and `err`. \
The sticky `err` flag (STATUS byte 4 bit 7, cleared by soft reset) records an arm without lock, an arm whose time had already passed, or a reservation cancelled by a lost lock. \
`0x34` reads the period estimate, and a firmware can read it with `pelper` ([below](#period-estimate-in-a-firmware)); `clkfollow_tx.pe` does, `pelsel` is used by `clkfollow_tx.pe`, `i2c_target_pelwin.pe`, `margin_i2c.pe` and `spi_device_pel.pe`, and `i2c_target_pelwin.pe` arms open-drain launches (`pelsel.oe`).

The error term of the estimator has 13 bits and `dph` is 6.8; a formal property shows that the update cannot wrap ([mutation.md](mutation.md#findings-beyond-the-score)).

Open-drain launches (`pelsel.oe`): the mode bit is stored with the reference pin and polarity (shared by both cores like them) and copied into each reservation at arm time, so a later `pelsel` does not change a pending launch. \
A launch armed in this mode writes `val` to the enable bit of `pin` (1 pulls the line, 0 releases it) and leaves the output bit alone; the firmware keeps the output bit at 0 (`low pin` then `rel pin`). \
Known defect: if the hart that armed the launch executes a `.h` pin write in the clock in which it fires, the launch lasts one clock and is then undone ([erratum 1](errata.md#1-a-h-pin-write-can-undo-an-open-drain-launch)). \
While such a launch is pending, that hart should use the plain writes, or another hart should arm the launch. \
Without `.oe` a launch changes the output bit. \
`test/test_v2_c1.py` checks both modes against the predicted edge plus offset (75 launches each, all within 1.5 clocks); a copy whose fire ignores the mode fails the enable test.

`firmware/spi_device_pel.pe` uses it as an SPI device: the first bit of each MISO byte is placed by `shout` after the SCK fall, the other seven by `plaunchr` at the predicted next SCK fall plus `(N - 16) * 4` clocks, where N is the GPI value, so the host can sweep the MISO edge across its sampling point. \
The launcher needs about 34 SCK falls after reset before it locks (one 5-byte transfer). \
After a pause the lock returns at the first SCK fall with the period kept; if the host changed the SCK period by less than 8 clocks meanwhile, the launches are off by up to 4 to 5 times the change for 30 to 72 falls (measured at a period of 100 clocks), with no `err` (above: a host that changes its clock soft-resets the chip). \
`firmware/i2c_target_pelwin.pe` has the same limit on SCL. \
On the boards, with the older 256-word RTL, N 6 to 26 passed, N 0 to 5 were read one bit early and N 27 to 31 one bit late. \
The figure is the later measurement with the submitted RTL, in steps of one clock.

This firmware was swept against Xilinx AXI Quad SPI under Linux on the boards (256-word design; [verification.md section 9](verification.md#9-fpga-boards)). \
On the boards a script on the bench PC set N for each step (`fpga/board/skew_sweep.tcl`) and the host's read data gave pass or fail. \
`firmware/margin_i2c.pe` does a scan of the same kind as I2C controller, with the chip stepping the offset and judging each step itself, in simulation ([margin.md](margin.md)).

![Two rows, one for the range a PC script found with the STM32G474 host and one for what the chip found by itself. In both, the reply may change at the same 40 positions, from 24 steps before the fall of the host's clock to 15 steps after it; the host reads one bit just before them and the next bit just after them.](fig/fig20_pelwin.png)

*Measured with the submitted RTL in an FPGA, at 1.125 MHz. \
Position 0 is the fall of the host's clock, and one position is 20 ns. \
A script on a PC and then the chip by itself found the same 40 positions; each read of the host falls in the remaining 4.4 positions of its clock period. \
The middle of the range lies 4.5 positions before the clock's fall because signals take time between the two boards.*

<a id="period-estimate-in-a-firmware-v4"></a>

### Period estimate in a firmware

`pelper rd, frac`, `pelper rd, int` and `pelper rd, hi` read `per[7:0]`, `per[15:8]` and `{0, per[22:16]}` in one tick, on both cores, flags untouched. \
The word is that of `dlyr.cal` with 1, 2, 3 in bits 2:0, `1111 0ddd 0100 1sss`; 0 and 4 to 7 read the calibration value, as before. \
No flip-flop was added: two byte selections in `src/project.v`.

A read is one byte and the estimate changes between reads, at a reference edge, all bits in one clock. \
A firmware reads integer, fraction, integer, one directly after the other, and starts again when the two integers differ; from 256 clocks on it reads hi, integer, fraction, integer, hi and compares both pairs. \
`formal/run_formal_pelper.sh` proves that a value taken this way is the estimate of one clock from the first to the last read, for reference edges at least 8 clocks apart, and that a hart executes such words two clocks apart whatever else runs. \
It does not hold when the host stops the hart or injects a word between the reads. \
The bytes go into the tick generator as they are: N = the integer part, k = the fraction, M = 256, and the hart sends at the rate of the reference without a host access.

- The firmware does not see the lock: `locked` is in STATUS only. \
  It counts the reference edges itself (the lock and the gain of 1/16 need 32 updates). \
  Before the second edge `pelper` reads what was there before: 0 after `rst_n`, the last estimate after a soft reset. \
  Without a soft reset a pause does not restart the estimate (above): a firmware that reads a new period must first make the launcher start again (`clkfollow_tx.pe` looks away with `pelsel` over one reference edge, twice).
- The estimate of a reference of a whole number of clocks can stay up to 8/256 clock off, since a smaller error does not move it (5/256 in the test); with another period the changing intervals average this out.
- A rate made of one read keeps the error of that read, up to 1/16 clock per period. \
  Reading again in every period and writing k alone follows the reference; a new N restarts the generator.

`test/test_pel.py` `test_pel_read_*` checks the bytes against `PEL_R` from 8 to 30,000 clocks, 1,000 reads per core while the reference changes (none torn; without the comparison some are), and the mean period of 400 ticks against a reference of 57.3 clocks (with the integer part alone it is 0.3 clock off).

`firmware/clkfollow_tx.pe` (r6) uses the estimate to follow a host's clock. \
The host sends a reference of rising edges on P4. \
The firmware first makes the launcher start again from whatever it held (the period kept over a pause, above): it selects its own idle output P5 (low, no edges) as the reference over one edge of P4 and comes back while P4 is low, twice, so the launcher sees two intervals of two periods and one of one period. \
It then counts 40 further edges itself (it cannot see the lock, above), reads the estimate after the 45th edge in the order hi, integer, fraction, integer, hi until both pairs agree, and puts it into a tick generator as N = {hi, integer} and k = the fraction, M = 256 ([tickgen.md](tickgen.md)). \
Every further reference edge restarts the grid; when no edge comes for 1.5 periods the reference has stopped, and the firmware sends 64 bits (0xAA repeated) on P5, bit j on tick j + 2 after the last reference edge. \
`test/test_clkfollow.py` checks nine reference periods, 36.652, 37.4, 38.148, 207.466, 211.7, 215.934, 980.294, 1000.3 and 1020.306 clocks: in every case all 64 response edges stay within i/16 + 2 clocks of the reference grid continued from its last edge, the largest error 2.51 clocks at edge 57 of the 38.148-clock case (bound 5.56) [measured, RTL, Icarus 11]. \
A control that drops the fraction (k = 0) leaves the bound in all nine cases, first at edge 3 to 35 depending on the period. \
`test_clkfollow_change` loads the program once and changes the period between bursts by +7.5, +3.2 and +1.1 clocks and back, at 37.4 and 211.7 clocks, and by +7.5 at 1000.3 clocks: every response edge of every burst stays within the bound. \
Its control, the same firmware that never looks away, leaves the bound at the last edge of every burst after a step of 5.5 or 3.2 clocks (up to 22.1 clocks off). \
The first firmware (r5), which counted 40 edges without looking away, fails `test_clkfollow_change`; the sweep over every period on the board found it (2026-12-24). \
`pelsel` is shared by all four harts and both cores, so the firmware must be the launcher's only user. \
Limits: the firmware needs 45 reference edges before it can send (a LIN sync byte, four falls, is too short for the lock), and the reference must run at least two periods after the 45th edge; periods 32 to 32,700 clocks, high at least 4 clocks and low at least 8; a reference of a whole number of clocks can be read up to 8/256 clock off (above; none of the nine cases is one); the estimate is read once, and a reference whose period drifts while the firmware follows it was not tested. \
On the board, in FPGA emulation on the ZCU104 (the chip RTL, `RTL_REV` 0x10, at 50 MHz; not a chip), an STM32G474 host swept every whole period of 107 to 10,079 ticks of its 144 MHz timer (about 37 to 3,500 clocks): 9,973 of 9,973 periods judged, all 29,919 bursts within the bound (the worst at 0.928 of it), the mean period off by at most 0.0784 clock, and the control over the bound in 649 of 649. \
The first firmware had 121 of the 29,919 bursts outside in the same sweep; after steps between near periods of 9, 13 and 17 ticks (3.1, 4.5 and 5.9 clocks) it was outside in 360 of 360 bursts, the fixed firmware inside in 1,140 of 1,140 ([evidence](../evidence/board_clkfollow_c16c4d8b_20261224)).

<a id="pin-contention-flags-v2"></a>

## Pin contention flags

`src/project.v` keeps one sticky flag per protocol pin. \
Flag i is set when the chip has driven Pi high (enable and output 1 at the pad registers) in the two clocks that decide the synchronized level, and that level is 0: something outside holds the line low against the chip's 1. \
The synchronized level `pins_s` is the pad level of two clocks before, so the flag compares it with the drive of two and of three clocks before; a drive change never sets a flag as long as the line reaches the input in time. \
The limit is two clocks (40 ns) from the pad register to the synchronizer, or one and a half (30 ns) for a Protocol Block with half-clock units. \
Pads, board and the taps of both delay lines (P0 to P3) count in it, and above it every rise of the pin sets its flag. \
With a line of 25 ns this begins at 20 taps when one delay line is on and at 10 taps each when both are; with half-clock units at 7 and 4 taps [measured, RTL, 0.77 ns a tap] ([evidence](../evidence/mutation_survivors_8c316b21_20261227/summary.md#delay-lines-and-the-pin-conflict-flags)). \
The host reads them with CONT_R (`0x35`): every byte it clocks after the command carries the eight flags and clears them in the clock they are loaded into the send register (a flag set in that clock stays). \
Known defect: the next byte is loaded as soon as one has been clocked out, so what is loaded after the last byte of a read is lost, and a conflict that begins and ends during that byte is reported by no read ([erratum 2](errata.md#2-a-pin-conflict-can-go-unreported-while-the-host-reads-the-flags)). \
The host should read the flags while the pins are quiet. \
Reset and soft reset clear them. \
The harts do not read the flags: they are for the host and the judging bench, and a hart read would add a write path into the register file of both cores. \
A pin the chip drives low or releases never sets its flag.

`test/test_v2_c2.py` (wired-AND bench, `make WAND=1`, the line reaching the chip 25 ns late) checks: no flag while a hart toggles P4 and the bench leaves the pins alone, no flag for a bench 0 on a released pin or on a pin the chip drives low, only P1 flagged after a bench 0 against a chip 1, and a read that clears (the second CONT_R byte after a contention is 0). \
Controls: a copy without the three-clock term flags the P4 toggles, and a copy whose read does not clear fails the clear test.

## Memory choice

The memories are IHP SRAM macros with one port and a synchronous read. \
The program memory of each core is the 1024-word macro ([below](#1024-word-program)). \
The shared SRAMs ([above](#shared-sram)) and the capture memory (`u_capmem`, [capture.md](capture.md); default and deep mode) are `RM_IHPSG13_1P_512x16_c2_bm_bist` (236.8 x 191.3 um). \
The five macros stand side by side, each 5 x 67.44 um from the next, so that every one meets the power stripes at the same place. \
The PC is 10 bits.

The program memory macro takes its address at the clock edge, so the fetch asks for a word one cycle earlier than an asynchronous memory would: while a hart executes, the address is its next PC (the one it is writing into its PC register), the word comes out during the other hart's cycle and is registered for the hart's next turn. \
A hart that does not run gives its PC as it stands. \
The host announces a soft reset one cycle ahead (it is registered from the CTRL byte), so word 0 is asked for in that cycle and word START1 in the soft reset cycle: both harts start at the same clocks as with an asynchronous memory, which keeps the phase of every firmware against the pins unchanged. \
PROG_R gives the macro the address `prog_addr` is about to take, so a read byte is ready as early as with an asynchronous memory. \
With both harts stopped and no PROG_W/PROG_R going on, the core keeps fetching, so a run started later finds its first word.

Each macro has its own power pins (Metal4, like the block's stripes), so the block's vertical power stripes are placed through the macros' power columns; `src/config.json` and `src/pdn_cfg.tcl` hold that setup. \
The macro views in `macro/` are copied from the IHP Open PDK at commit `2bbec755`, the one the cmos5l flow uses; `src/RM_IHPSG13_1P_512x16_c2_bm_bist.v` is a port-only blackbox for synthesis, the PDK functional model is used in simulation, and the FPGA build uses a block RAM model with the same ports (`fpga/common/`).

<a id="1024-word-program-branch-int5"></a>

## 1024-word program

The program memory is `RM_IHPSG13_1P_1024x16_c2_bm_bist` (1024 x 16, 236.8 x 336.46 um, the same column layout as the 512x16, so the power stripes pass through it the same way). \
The organisers (Jane Street) answered on 2026-11-21 that the 1024x16 macro has no known issues and that the number of macros is limited only by area. \
The PC and the return address have 10 bits, and the memory is two segments of 512 words (PC bit 9):

- The sequential step, the near branches (`jmp`, `jz` .. `jnc`, `call`, `djnz`, 9-bit targets) and `jtab` stay in the segment of the PC: 511 is followed by 0 and 1023 by 512. \
  Programs written for 512 words run unchanged in segment 0 (`test/check_asm_compat.py --rev 067e608`: all 117 firmware files of that revision give the same words).
- `ljmp t` (`1111 10 t[9:0]`) and `lcall t` (`1111 11 t[9:0]`) reach any word; `ret` uses all 10 bits of the return address, so it returns across the segments.
- `ldx rd, p:[ra]` (`1111 0 ddd 0 pp 00 aaa`) and `stx rs, p:[ra]` (`1111 0 sss 1 pp 00 aaa`) reach byte `{p, ra}` of the core's 1 KB shared SRAM: page 0 is the data memory (bytes 0 to 127, then 128 to 255 for `ldx`/`stx` only), page 1 the extension area, pages 2 and 3 the frame buffer area (bytes 0 to 127 of page 2 are the frame buffer, `ld`/`st` 0x20 to 0x9F). \
  A `stx` into pages 2 and 3 follows the frame buffer rule (dropped while the capture is armed, a transmitter runs or a receiver owns the buffer). \
  They take the same time as `ld`/`st` (a load writes rd one clock later, a steal stalls one tick).
- Hart 1 can start anywhere (START1 bits 9:8); STATUS byte 6 shows bit 9 of both PCs.
- `tools/peasm.py`: `.org N`; a near branch or `djnz` whose target is in the other segment is assembled as `ljmp`/`lcall` (`jmp`, `call`, one word), as the opposite branch over an `ljmp` (`jz` .. `jnc`, two words, the layout settles in a few passes) or refused (`djnz`); code that would run from word 511 into word 512 is refused. \
  A two-hart program gets 512 words per hart by putting `hart1:` at `.org 512`.

<a id="two-cores-branch-int5"></a>

## Two cores

The chip has two cores of two harts each: core 0 (harts 0 and 1, `u_core`) and core 1 (harts 2 and 3, `u_core1`). \
Each core has its own 1024-word program SRAM (`u_prog`, `u_prog1`), its own 1 KB shared SRAM (`u_shm`, `u_shm1`) and its own host FIFOs, so all four harts keep their 40 ns tick and every firmware runs unchanged on either core. \
Both cores step on the same clocks: harts 0 and 2 own the even clocks after a soft reset, harts 1 and 3 the odd ones; CTRL's soft reset restarts both.

- Between the cores: two peer FIFOs of four bytes, `txp rs` / `rxp rd` (with `.nb` as for `txb`/`rxb`; the host FIFO instructions with bit 2 set): core 0's `txp` feeds core 1's `rxp` and back.
- Pins: a pin is the wired AND of all four harts' drives; core 0's pad registers form it with the pad timing rule ([dual_role.md](dual_role.md#pad-timing)), so the rule holds with four harts.
- Shared registers: the general outputs, the launcher reference and the eight delay line registers are written by both cores; in the same clock core 0's write wins. \
  A launcher arm of core 1 in the clock core 0 arms waits a tick, as for a busy launcher; a fire goes to the hart that armed it (2-bit hart number).
- Core 0 alone owns the capture and the frame path of the Protocol Block (its shared SRAM holds the frame buffer); core 1's `capon`, `capoff`, `rxarm` and `txframe` start nothing and its `rxwait` finds an idle receiver. \
  In core 1's shared SRAM the frame buffer area is plain memory.
- The host addresses core 1 with its own command codes (table above); `uo_out[1]` stays core 0's "data ready", STATUS2 gives core 1's FIFO counts.
- Isolation: whatever one hart runs, the other three do the same things at the same clocks, except through what they share (next section). \
  It is proved for every program and any length of time, in both directions between the cores and in both directions between the harts of a core ([evidence](../evidence/noninterference_8c316b21_20261225)). \
  Two older checks cover one direction each: hart 1 to hart 0 inside a core (`formal/run_formal_iso.sh`, a proof), and core 1 to core 0 (`formal/run_formal_coreiso.sh`, a bounded model check from reset).

### What the harts share

![Four programs, one on each hart. The two programs of a core share its memory, its Protocol Block, the event flags and the queues to the host, and in core 0 the capture unit. Two queues join the cores. All four programs share the pins, the launcher, the delays of P0 to P3 and the general outputs.](fig/fig22_shared.png)

*One program can reach another one only through the yellow and orange boxes.*

| Shared by | What | What one hart can do to another there |
|---|---|---|
| all four harts | the pins | A pin is the wired AND of everything that drives it, and every hart reads every pin |
| all four harts | the launcher, with its `pelsel` settings | There is one.<br>An arm waits while another launch is pending.<br>A `pelsel` sets the reference and the kind of launch for all, and can cancel a waiting launch by breaking the lock |
| all four harts | the eight delay line registers | A new delay moves the moment at which P0 to P3 change or are read |
| all four harts | the general outputs | The last write stays |
| the two cores | the two peer FIFOs | Bytes, full and empty |
| the two harts of a core | the host FIFOs, the core's side of the peer FIFOs, the event flags | Bytes, full, empty, flags |
| the two harts of a core | the shared SRAM | Its bytes.<br>Also time: while the host reads it, or a frame moves in core 0, a `ld` or `st` of one hart can make a `ld` or `st` of the other wait one tick.<br>The sticky steal flag records every such wait |
| the two harts of a core | the Protocol Block | It answers only to its owner, which the host picks: for the other hart its registers read as 0, and a `pbwrite`, `txframe` or `rxarm` does nothing.<br>A new owner finds it as the old one left it |
| harts 0 and 1 | the capture | Either one can start and stop it.<br>A store to the frame buffer is dropped while a capture or a frame uses it |

Everything else of a hart is its own: its program counter, registers, flags, timers, CRC unit, tick generator, output and enable registers. \
The host reaches all four harts: it picks the owner of each Protocol Block, tells the debug unit which hart to hold, and can reset all of them. \
A host that answers one hart depending on another one connects them too.

<a id="delay-lines-of-p0-to-p3-branch-int5"></a>

## Delay lines of P0 to P3

[dly.md](dly.md) describes them. \
`src/pe_dly.v` (`u_dly`) puts a line of 46 taps (a tap is two delay cells, 0.54 to 1.19 ns by the liberty, corner dependent) with a tap multiplexer and a bypass multiplexer on the output bit, the output enable and the input of each of P0 to P3. \
The output bit and the enable of a pin share one register and one tap, so the pad timing rule holds behind the lines. \
Eight registers `{enable, 0, tap[5:0]}`, written and read by all four harts with `dlyw` and `dlyr` (core 0 wins a write of the same register in the same clock), are 0 after reset and soft reset: every line is bypassed, and the pin path is the one of the chip without lines plus one multiplexer cell. \
A calibration chain measures once in 64 clocks how many taps an edge passes in one clock (`dlyr.cal`); outside 12 to 45 a line is bypassed whatever its register holds, but only once its input has been still for three clocks: a line whose input changes at least every two clocks keeps its tap until the input pauses, and a line set longer than about three clocks can have a pulse cut when it switches ([dly.md, Calibration](dly.md#calibration)).

<a id="tick-generators-branch-int6"></a>

## Tick generators

Each hart has a fractional tick generator, `src/pe_tickgen.v` (`u_tg0`, `u_tg1` in each `pe_core`), described in [tickgen.md](tickgen.md): a tick at fclk / (N + k/M) with N of 16 bits and k, M of 12 bits, so any M consecutive periods take exactly M N + k clocks. \
`tfn ra, rb` (`1111 0aaa 0010 1bbb`) sets N = `{ra, rb}` and starts the grid (N = 0 stops it), `tfk` (`1111 0aaa 0110 1bbb`) and `tfm` (`1111 0aaa 1010 1bbb`) set k and M from `{ra[3:0], rb}`; `twait.f` (`0xF0E8`) holds the PC until a tick is pending and uses it, `twait.f.nb` (`0xF0E9`) uses a pending tick if there is one and sets Z = 1 if there was none (with a stopped generator Z = 0). \
The other words of `1111 0xxx 1110 1xxx` and the words `1111 0xxx 1100 1xxx` do nothing. \
A generator counts in every clock while its hart's run bit is set and the hart is not halted, keeps its state otherwise, and a soft reset stops and clears it. \
A tick that comes while one is still pending sets the generator's late flag, which is ORed into the hart's late flag (STATUS byte 3 bits 3 and 7, STATUS2 for harts 2 and 3). \
A hart sees a tick 1 or 2 clocks after its edge (its slot), so pin edges made after `twait.f` lie within one clock of a fixed offset from the generator's grid, and the mean rate is exact.

## Ethernet

10BASE-T is `firmware/eth_pb.pe` on the Protocol Block of core 0 in line mode, set up by the host ([ethernet_pb.md](ethernet_pb.md)): TD+ on P4, TD- on P5, the receive line (one level from an external LVDS receiver) on P6. \
The preamble, SFD, Manchester code, CRC-32 (appended and checked), the end of frame (TP_IDL), the link pulses (the pulse sub-module) and the address filter (a frame rule) are settings of the block; no RTL is specific to Ethernet. \
The frame buffer and the host commands `FRAME_W`, `FRAME_TX`, `RX_ARM`, `RX_STATUS` are those of every line-mode protocol. \
The chip does not pad: a frame shorter than 60 bytes before the FCS must be padded by whoever fills the buffer. \
The host SPI (at most clk/8, about 0.78 MB/s) is slower than the line (1.25 MB/s), so the whole frame is loaded first and then sent.

The frame buffer is 128 bytes, enough for a default ping from Linux (98-byte frame) or Windows (74 bytes) with its FCS. \
The default capture records into the capture SRAM, but the rules below still keep capture and frame apart. \
`FRAME_W` writes are ignored while a capture is armed or running. \
While the transmitter is busy (STATUS flag bit 3) the memory holds the frame: `FRAME_W` writes are ignored, a default-mode capture pauses (no entry is written and its dt does not count, so pin changes in that window are lost; a deep capture writes its own SRAM and goes on), and `CAP_R` of words 0 to 63 reads the frame instead of capture entries. \
A soft reset stops the transmitter at once: a frame being sent is dropped and the busy flag clears (`test/test_eth.py` `test_eth_soft_reset_stops_frame`).

Firmware drives the receiver and transmitter of the frame buffer (the Protocol Block in line mode): `rxarm` arms the receiver (waiting while a frame is being sent), `rxwait` waits until the receiver has stopped and sets Z=0 if a frame with a good FCS is in the buffer, `rxbytes` reads its length, the hart reads and rewrites the frame with `ld`/`st` at `0x20` + byte, and `txframe rs` sends `rs` bytes (waiting while a frame is being sent; the unit appends the FCS when its setting says so). \
A frame can thus be answered in place without the host. \
While the receiver is armed or receiving it owns the buffer: capture arming (from the host or `capon`), `FRAME_W`, `FRAME_TX`, `txframe` and frame buffer stores are ignored. \
Arming is ignored while the transmitter is busy or the capture is armed. \
Soft reset clears the receiver. \
These four instructions follow the ownership rule of `pbread`/`pbwrite` (G11): only the hart that owns the Protocol Block (`SU_OWN`) reaches the line; for the other hart `txframe` and `rxarm` do nothing and do not wait, `rxwait` sets Z = 1 without waiting and `rxbytes` writes 0 (`test_su_linemode_owner`).

Sources for the timing: IEEE 802.3 Clause 14 (14.2.1.1, 14.3.1.2.1, Figures 14-10 and 14-12), as quoted by the UNH-IOL 10BASE-T MAU test suites v5.3 and 10BASE-Te v1.1 (link pulse every 16 ms +- 8 ms, also from start of TP_IDL; 0 V +- 50 mV between pulses; receivers accept link pulses 0.6 to 2.0 bit times wide and spaced between link_test_min 2 to 7 ms and link_test_max 25 to 150 ms). \
The 250 ns minimum for the positive start of TP_IDL comes from PHY datasheets and test notes, not from the standard text itself. \
The line rules as the Protocol Block meets them, and its tests: [ethernet_pb.md](ethernet_pb.md).

## RMII

RMII (RMII Specification Rev. 1.2) at 10 or 100 Mbit/s (simulation; 100 Mbit/s on a real chip not claimed) is `firmware/rmii_pb.pe` on the Protocol Block with the host's line settings: TX_EN, TXD0 and TXD1 on uio P0 to P2, RXD0, RXD1 and CRS_DV on P4 to P6, REF_CLK = the chip clock. \
`firmware/net.pe` answers ARP and ping on it unchanged. \
Pins, host procedure, timing, the frame buffer bandwidth at 100 Mbit/s, tests and limits: [rmii.md](rmii.md).

## SpaceWire

SpaceWire (ECSS-E-ST-50-12C Rev.1) is `firmware/spw_pb.pe` on the Protocol Block: Data-Strobe on a lane pair (D and S out on uio P4 and P5, in on P6 and P7), characters, parity and Nulls in the symbol layer `pe_sym`, disconnect detection by the quiet watch; the firmware does the link state machine, flow control, packets and time-codes on two harts and echoes packets. \
Pins, host procedure, RUNL, tests and limits: [spacewire.md](spacewire.md).

## USB full speed

USB 2.0 full speed (12 Mb/s) on `uio[0]` (D+) and `uio[1]` (D-) is `firmware/usb_fs_pb.pe` on the Protocol Block in line mode, set up by the host preset `usb_fs` (`tools/line_presets.py`): NRZI, bit stuffing, SYNC, EOP, clock recovery from samples on both clock edges and the CRC16 are settings of the block, the token checks are frame rules and firmware. \
Its edges are on a 10 ns grid (both clock edges) with the fine edges of the delay lines on top. \
Interface, jitter calculation, tests and limits: [usb_fs.md](usb_fs.md).

## How it got here

The chip grew in steps; [revisions.md](revisions.md) lists which commit added what and what was run on it.

- The program memory was first 256 words of flip-flops, then the macro `RM_IHPSG13_1P_512x16_c2_bm_bist` (512 x 16 bits, one port, synchronous read; about 1/7 of the area of the flip-flop memory), then 1024 words. \
  The PC grew from 9 to 10 bits. \
  A spare bit of the branch and `djnz` words, `ins[8]`, became bit 8 of the target, so older binaries mean the same.
- The data memory and the frame buffer were 2,048 flip-flops with combinational read ports (193,746 um2 in synthesis) before the shared SRAM. \
  The timing of `ld` and `st` that a firmware sees did not change.
- The frame buffer was the capture memory (64 x 16 bits = 128 bytes; the capture used the first 32 words). \
  Growing it from 64 to 128 bytes added 1,024 flip-flops; a 64-byte buffer held neither ping.
- Before the reset synchronizer, the release of `rst_n` went to every flip-flop directly, so a release close to a clock edge could have let some start one clock before the others. \
  The zero fill then ended 128 clocks after `rst_n` rose.
- Before the tick generators, every word `1111 0xxx` with bits 4:3 = 01 was `dlyw` or `dlyr`, by bit 7.
- The estimator of the launcher first had a 12-bit error term. \
  On the RTL of `422ec10` an interval 8 clocks short of the integer period (d = -8) with a non-zero fraction of `per` wrapped it, and the estimate and phase moved the wrong way.
- Values of STATUS byte 11: `0x01` the reset synchronizer and this byte; `0x02` the delay lines of P0 to P3; `0x03` since 46 taps and the fine USB edges (`fd6911b`); `0x04` the debug unit, the instruction additions, the tick generators and the SRAM self test (`0346f7f`); `0x05` the fixes of the panel review of 2026-11-14 (`d0e2559`); `0x06` the shift unit (first name of the Protocol Block), relay paths and delay line fixes (`9f571c2`); `0x07` from `d88c29b` (`333edc3a`); `0x08` from `ba4a7119` (the absorption into the Protocol Block, the G4 follow-up); `0x09` from `f82386ac` (G4 follow-ups 2 and 3: after a raw entry the table code goes on from the raw lane 0 level, W00 to W11 and LVL written between frames only); `0x0A` from the commit after `8101a224` (G5-a edge timing, G8 pulse, G10 frame rules and G12 lane pair and symbol link); `0x0B` from the commit after `06f17f6b` (in line mode `RX_ARM` clears done, fcs ok and len of `RX_STATUS`); `0x0C` the removal of the SpaceWire line unit (no line unit left, `LINE_CFG` taken and ignored); `0x0D` the second Protocol Block in core 1 (`SU_OWN` bit 1 names its owner); `0x0E` the open-drain launch `pelsel.oe` and the contention flags of `CONT_R`; `0x0F` `DATA_RD` and `CAP_RD`; `0x10` `pelper`. \
  The hardened one-core design (`422ec10`) and its FPGA bits have no revision byte.
