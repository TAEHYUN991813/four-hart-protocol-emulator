# PECI (Platform Environment Control Interface)

| File | Role | Words |
|---|---|---|
| `firmware/peci.pe` | Hart 0 is a PECI originator: any message from the host (address, write length, read length, write bytes), timing negotiation bits, bit times exact to the clock, the AW FCS added for an Assured Write, the client's Write FCS checked (good, no client, Abort FCS, wrong), read bytes and Read FCS. Hart 1 is a PECI client: measures tBIT from the negotiation bits, answers Ping, GetDIB, GetTemp, RdPkgConfig and WrPkgConfig (with the AW FCS check), drives the Write FCS, the read bytes and the Read FCS, and the Abort FCS for anything it does not take. The two pins sit on one PECI wire, so the two harts are a loopback. | 387 of 512 (hart 0 148, hart 1 239) |

No RTL change: existing instructions only (`twait` grid, `high`/`rel`, `shin`, `waitp`/`waitp.to`/`waitp.frz`, `tgeth`/`tgetl` to time the negotiation bits, the CRC unit as CRC-8, `ld`/`st` with a register address, host FIFO). Checked in simulation only, not on a board.

## Sources

The PECI specification is not public (Linux `Documentation/peci/peci.rst`: "part of External Design Specification ... usually not publicly available"). Everything below comes from public documents that describe it; the bit order inside a byte and the value of the message timing bit were not found in any of them.

| Source | Used for |
|---|---|
| Intel Xeon E5-1600/E5-2600/E5-4600 Datasheet Vol 1, 326508-002 (May 2012), 2.5 | bus idles near 0 V, every bit begins with a driven rising edge, 2 kbit/s to 2 Mbit/s; the two FCS bytes are returned by the client, the first covers address, WL, RL and write bytes, the second the read data; Ping WL 0 RL 0, with no client the host reads all zeros (2.5.3.1); GetDIB F7h (1, 8), GetTemp 01h (1, 2) 2's complement 1/64 degree LSB first, RdPkgConfig A1h (5, 5), WrPkgConfig A5h (10, 1, AW FCS); completion codes 40h, 90h (Tables 2-21, 2-22); Figure 2-4 Ping(30h) FCS E1h, Figure 2-9 GetTemp FCS EFh, data 80h FDh, Read FCS 4Bh |
| Microchip PECI module DS00002372A (2017), Table 3-1; Maxim MAX6618 data sheet 19-0730 Rev 4, timing characteristics | tBIT 0.495 to 500 us; high time of a 1 0.6 to 0.8 tBIT, of a 0 0.2 to 0.4 tBIT, relative to the tBIT of the negotiation pulse; the client asserts a 1 within 0.2 tBIT; the message stop is two bit times without a rising edge; at least 2 tBIT low before a message |
| US 8,165,160 B2 (Intel, 2012), col. 2-4 and FIG. 2 | two address timing negotiation bits, address, one message timing bit, WL, RL, write data; Write FCS and Read FCS driven by the client; AW FCS = the FCS of the bytes before it with the most significant bit inverted; worked example 20 04 00 10 E2 39: FCS D0h, AW FCS 50h, Write FCS 89h |
| Andigilog aSC7531A/B (SST 1.0, the same wire layer), 70A05012 (2006) | the negotiation bits are 0s; CRC-8 x^8 + x^2 + x + 1 from 0; the Abort FCS is the one's complement of the right FCS (an SST rule; for PECI only the existence of an "abort FCS" is public) |
| Linux `drivers/peci/request.c`, `internal.h`, older OpenBMC `peci-core.c` | command codes and lengths, addresses 30h..37h, AW FCS = crc8(address, WL, RL, write bytes before it) ^ 80h, MSB-first table with polynomial 07h |

| Rule | Firmware |
|---|---|
| Idle low, a driver drives high or lets go (wired-OR) | `high`/`rel` only; a pull-down holds the wire low (the bench checks that no pin is ever driven low) |
| Each bit: rising edge, high 1/4 (a 0) or 3/4 (a 1) of tBIT | originator: one `twait` grid period is tBIT/4; pulses exactly 1 or 3 periods |
| Two negotiation 0s, address, one timing bit, WL, RL, write bytes | originator sends the message timing bit as 0 (value not found in public text) |
| Client bits: the originator makes the rising edge and a 0-length pulse, the client holds the line high for a 1 | originator: 1/4 high then lets go, reads at 1/2; client: drives from the edge to 5/8 tBIT |
| Write FCS over address, WL, RL, write bytes; Read FCS over read bytes; CRC-8 07h from 0 | CRC unit with polynomial `0x0700` |
| AW FCS = CRC-8 of the bytes before it XOR 80h | originator adds it; client checks it on WrPkgConfig |
| Abort FCS for a message the client does not take | client: complement of the right Write FCS |
| Bytes MSB first (not found; chosen), multi-byte values LSB first | both |

## Pins

| Pin | Use |
|---|---|
| P0 (`PO`) | originator, drives high or lets go |
| P1 (`PC`) | client, drives high or lets go |

Both pins go on the one PECI wire with a pull-down (on a real bus a level shifter to VTT). Since neither pin ever drives low, two harts can share the wire; on one pin they could not, because a `rel` by one hart would also drop the other's high (`docs/jtag_tap.md`, "Two harts on one chip"). The bench ties P0 and P1 into one wire for the loopback test.

## Timing

Originator: data memory `0x00` holds tBIT/4 in ticks (0 = 50: tBIT 8 us, 125 kbit/s). Before each message it keeps the wire low for 2 tBIT. A 0 is high for one period, a 1 for three, a bit is four; the firmware raises and lowers the wire on that grid, exact to the clock (high pulses of 100 and 300 clocks at the default before the pad rule). Since branch `int3` ([revisions](verification.md#revisions)) a push-pull `high` from release is enabled one clock after the instruction ([dual_role.md](dual_role.md#pad-timing)); the wire idles low, so it shows it: every high pulse is one clock shorter, 99 and 299 clocks (0.2475 and 0.7475 tBIT; Table 3-1: 0.2 to 0.4 and 0.6 to 0.8), and the bit period, rise to rise, stays 400 clocks. For client bits it is high for one period, lets go, and reads at the start of the third period. The longest code between two `twait` is the AW FCS step (22 ticks), so the quarter bit must be at least 24 ticks (tBIT 3.84 us, 260 kbit/s); the late flag shows when it is not.

Client: tBIT is the time from the rising edge of the first negotiation bit to that of the second, read with `waitp.frz` and `tgeth`/`tgetl`. It reads each bit at tBIT/2 after the rising edge; for a 1 it drives the line 8 to 9 clocks after the edge (7 to 8 before the pad rule; the wire is already high from the originator's pulse then) and lets go at 5/8 tBIT after it (about 0.65 tBIT of high time with the latency). Between the last write bit and the Write FCS it has half a bit for its decision, which sets the shortest tBIT it follows: 3 us works, 2 us does not. A message ends when the wire has no rising edge for 2 tBIT; the next negotiation bit is taken after that.

| Parameter | Value |
|---|---|
| Originator tBIT | 400 clocks (8 us) by default, 4 x data memory `0x00` ticks |
| Originator 0 / 1 high time | 99 / 299 clocks = 0.2475 / 0.7475 tBIT exactly: the grid's 100 / 300 less the clock of the pad rule |
| Client 1 high time | 0.636 to 0.707 tBIT (limits 0.6 to 0.8) from tBIT 20 us down to 3 us |
| Client drive after the rising edge | 8 to 9 clocks (limit 0.2 tBIT = 80 clocks at 8 us) |
| Client tBIT range checked | 3 us to 20 us; 2 us fails |

## Host interface

Originator (hart 0): host to chip `address, WL, RL, write bytes`; bit 7 of WL asks for an Assured Write, the chip then computes the last write byte (the AW FCS) and the host sends WL - 1 bytes. Chip to host: `status, RL bytes`. Status 0 good, 1 Write FCS all 0 (no client), 2 Abort FCS, 3 another wrong Write FCS (no read bits are sent after 1 to 3), 4 wrong Read FCS (the bytes are still given). Data memory `0x01` and `0x02`: the Write FCS and Read FCS as received.

| Command | Host bytes | Answer |
|---|---|---|
| Ping() | `30 00 00` | status |
| GetDIB() | `30 01 08 F7` | status, 8 bytes |
| GetTemp() | `30 01 02 01` | status, temperature LSB, MSB |
| RdPkgConfig() | `30 05 05 A1 hostid index param_lo param_hi` | status, completion code, 4 bytes |
| WrPkgConfig() | `30 8A 01 A5 hostid index param_lo param_hi d0 d1 d2 d3` | status, completion code |

Client (hart 1), data memory:

| Address | Use |
|---|---|
| `0x03` | client address (0 = 30h) |
| `0x04`, `0x05` | GetTemp value, LSB first (host `DATA_W`, or two host bytes LSB, MSB while it waits for a message) |
| `0x06`-`0x0D` | GetDIB bytes |
| `0x0E` | messages answered |
| `0x0F` | Abort FCS sent |
| `0x1F` | package config writes |
| `0xC0`-`0xD3` | four package config dwords (index 0 to 3), each after its completion code 40h: `0xC1`, `0xC6`, `0xCB`, `0xD0` |

RdPkgConfig and WrPkgConfig of another index answer completion code 90h. The four dwords are a store for the test, not Intel's index meanings.

## Words

| Part | Words |
|---|---|
| Hart 0: set-up | 9 |
| Hart 0: host bytes | 18 |
| Hart 0: 2 tBIT low, negotiation, address, timing bit, WL, RL | 26 |
| Hart 0: write bytes, AW FCS | 18 |
| Hart 0: Write FCS check | 17 |
| Hart 0: read bytes, Read FCS | 19 |
| Hart 0: answer | 14 |
| Hart 0: bit out, bit in | 27 |
| Hart 1: set-up, completion codes | 26 |
| Hart 1: end of message, idle, host temperature | 18 |
| Hart 1: tBIT from the negotiation bits, 2 tBIT, tBIT/2, 5/8 tBIT | 30 |
| Hart 1: address, timing bit, WL, RL, Ping | 25 |
| Hart 1: write bytes, expected AW FCS | 13 |
| Hart 1: command decision | 49 |
| Hart 1: Write FCS, read bytes, Read FCS, package write, counters | 47 |
| Hart 1: 16-bit shift, byte in, byte out | 31 |
| Total (`tools/peasm.py`) | 387 |

## Tests

`test/test_peci.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_peci

The models are written from the sources above, not from the firmware: CRC-8 and the AW FCS, a client answer function (commands, lengths, completion codes, Abort FCS), a wire that ORs the two chip pins and the model (and records every chip drive, failing on a low drive), an originator model with any tBIT and high times, and a client model that measures tBIT, decodes at half a bit, waits for the 2 tBIT stop, and drives its 1s from 2 % to 70 % of tBIT. Only the pins, host bytes and data memory addresses come from the firmware header.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `b4edcc2`; wall times with two simulations sharing a machine at load about 22):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_peci_model` | the model alone: Ping E1h, GetTemp EFh and 4Bh (E5 Figures 2-4, 2-9), the AW example D0h / 50h / 89h (US 8,165,160) | PASS | | 1 s |
| `test_peci_client` | hart 1, model originator at 8 us: Ping, GetTemp, GetDIB, RdPkgConfig, WrPkgConfig with the right AW FCS and a read back, a wrong AW FCS, an unknown command, a GetTemp with RL 3, a message for 31h, a temperature from host bytes | PASS | Ping Write FCS E1h, GetTemp EFh / 80 FD / 4Bh (the E5 figures exactly); DEADBEEF written and read back; 3 Abort FCS (complements); 31h reads 0; F640h read back; counters 7 answered, 3 aborted, 1 write; client 1s 0.647 to 0.650 tBIT, driven 7 to 8 clocks after the edge | 76 s |
| `test_peci_client_rates` | hart 1: GetTemp at tBIT 4 and 20 us, at 8 us with the originator's high times at 0.2 / 0.6 and 0.4 / 0.8 tBIT, then 3 and 2 us | PASS | right at 4, 20, 8 (both limit pairs) and 3 us; client 1s 0.68, 0.636, 0.65, 0.65, 0.707 tBIT; 2 us not followed (reported, not required) | 36 s |
| `test_peci_originator` | hart 0 at its default, model client 30h: Ping, GetTemp, GetDIB, RdPkgConfig, WrPkgConfig (AW added by the chip) and its read back, Ping to 31h, an unknown command | PASS | answers as the model gives them; the model found the AW FCS right; status 1 for 31h, 2 for the unknown command; every chip pulse 100 or 300 clocks (0.25 / 0.75 tBIT), bit period 400 clocks; late flag 0 | 52 s |
| `test_peci_originator_rfcs` | hart 0 at quarter 24 ticks (tBIT 3.84 us): WrPkgConfig, then GetTemp from a model client with a wrong Read FCS | PASS | the write taken; status 4 with the data 80 FD; pulses 48 / 144 clocks; late flag 0 | 12 s |
| `test_peci_loopback` | both harts on one wire: Ping, GetTemp, GetDIB, WrPkgConfig with AW FCS, RdPkgConfig of it, an unknown command | PASS | `0, 0 40 F5, 0 DIB, 0 40, 0 40 78 56 34 12, 2 0 0`; client counters 5 answered, 1 aborted; no pin driven low; late flags 0 | 35 s |

On the RTL of branch `int3` (the pad rule of [dual_role.md](dual_role.md#pad-timing); run on branch `int3fix`, whose `src/` is that of `0a07d60`) all six tests pass: the originator's pulses are 99 and 299 clocks (0.2475 and 0.7475 tBIT), 47 and 143 at the quarter of 24 ticks, the bit period 400 clocks; the client drives its 1s 8 to 9 clocks after the edge and they are 0.647 to 0.650 tBIT on the wire. The two originator tests check every pulse against Table 3-1 and to the clock against the grid less the clock of the rule; until they did, they asked for the int2 values (100 and 300) and failed on int3.

## Controls

Each control is a copy of `peci.pe` with one planted change, run with `PECI_FW=<path>`. All fail, each at the check it aims at.

| Planted change | Test | First failure |
|---|---|---|
| The originator's 1 is high for half the bit | `test_peci_originator` | Table 3-1 window: chip pulse 200 clocks = 0.500 tBIT (int2 RTL); on int3 the pulse is 199 clocks, the model client reading at half the bit takes every 1 as a 0 and answers nothing (answers `1, 1, 0, 0, 1, ...`) |
| The originator's 0 rises one tick late (a `nop` before its `high`) | `test_peci_originator` | chip pulses `[97, 99, 299]` clocks: 97 = 0.2425 tBIT is inside Table 3-1, the clock check finds it |
| The client leaves RL out of the Write FCS | `test_peci_client` | Ping Write FCS F9h, not E1h (E5 Figure 2-4) |
| The originator does not invert the MSB of the AW FCS | `test_peci_originator` | the model client answers the WrPkgConfig with the Abort FCS (status 2) and the read back gives the old dword |
| The client does not check the AW FCS | `test_peci_client` | the WrPkgConfig with a wrong AW FCS gets the right Write FCS 8Eh instead of the Abort FCS |

The RTL without the first half of the pad rule (the change of `test/controls.sh` `w12_up_both`) fails `test_peci_originator` with chip pulses `[100, 300]` clocks, the int2 values: the clock check follows the rule.

## Limits

- The bit order inside a byte (MSB first) and the value of the message timing bit (0) are choices; no public source states them. The Abort FCS as a complement is an SST rule carried over.
- The client measures tBIT once per message from the address negotiation bits and does not stretch the negotiation pulse (a slow client may do so); the message timing bit is read as a data bit and not timed.
- Client commands: Ping, GetDIB, GetTemp, RdPkgConfig and WrPkgConfig of four dwords; no PCI config, MSR or mailbox commands, no retry bit handling, no completion codes other than 40h and 90h.
- The originator stops after a wrong Write FCS and does not retry; it does not check the client's high times.
- tBIT: originator 3.84 us and up, client 3 us and up (the specification allows 0.495 us).
- Simulation only: no board, no gate-level run.
