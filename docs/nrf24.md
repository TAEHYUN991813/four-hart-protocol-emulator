# nRF24L01+ register protocol

| File | Role | Words |
|---|---|---|
| `firmware/nrf24.pe` | The nRF24L01+ seen from its MCU: SPI commands with STATUS shifted out during the command byte, the register map with its reset values, two-level TX and RX FIFOs, CE timing (Thce, Tstby2a), auto acknowledgement with retransmissions, MAX_RT, REUSE_TX_PL, IRQ with the CONFIG masks. The chip's host plays the air. One hart. | 511 of 512 |
| `firmware/nrf24_drv.pe` | The MCU side: power-on wait, power-up delay, the Appendix A setup, one payload sent with a CE pulse, IRQ awaited, STATUS cleared (FLUSH_TX after MAX_RT), then PRX, the payload read, RX_DR cleared. One hart. | 160 of 512 |

These protocols were not part of the design when the RTL was written. They use only existing instructions (`shin` as a pin test, `shout`, `low`/`high`/`rel`, `tset`/`tsetr`/`twait`, `tgeth`/`tgetl` for a polled timer, `waitp.to`, the host FIFO, `ld`/`st` on the data memory and the frame buffer); the RTL is unchanged. The device and the driver do not fit in one program together (671 words), so they run against models, not against each other. Checked in simulation only, not on a board.

There is no radio. The device hands each payload it transmits to the host as `[length, bytes]` and waits for a verdict byte when auto acknowledgement is on (non-zero: ACK received, 0: lost); the host sends a received packet as `[pipe, length, bytes]` and gets `1` (stored) or `0` (not received) back. Addresses are not sent over this "air": the host names the pipe.

Section and table numbers are those of the Nordic nRF24L01+ Product Specification v1.0 (September 2008).

| Spec item | Section | Firmware |
|---|---|---|
| Every command starts with a CSN fall; STATUS shifted out while the command byte goes in; command MSBit first, data LSByte first | 8.3.1 | `nrf24.pe` `spi`; `nrf24_drv.pe` `tr` |
| R_REGISTER 000AAAAA, W_REGISTER 001AAAAA (1 to 5 bytes), R_RX_PAYLOAD 61h (payload deleted after it is read), W_TX_PAYLOAD A0h, FLUSH_TX E1h, FLUSH_RX E2h, REUSE_TX_PL E3h, NOP FFh | Table 20 | `spi`, `csh` |
| A multi-byte register written with fewer bytes keeps its unwritten MSBytes | 8.3.1 | `cwm` copies only the bytes written |
| SPI mode 0, Tcwh 50 ns, MISO high Z after CSN rises | 8.3.2, Table 22 | `xb` (MISO changed after the SCK fall), `csh` releases MISO |
| Register map and reset values; read-only OBSERVE_TX, RPD, FIFO_STATUS | 9.1, Table 28 | start-up code; `post` recomputes STATUS, OBSERVE_TX, FIFO_STATUS |
| STATUS: RX_DR, TX_DS, MAX_RT (write 1 to clear), RX_P_NO (111 when empty), TX_FULL | Table 28 | `post`, `cwst` |
| IRQ active low while a STATUS flag is set and not masked in CONFIG | 8.5, Table 28 | end of `post` |
| TX: PWR_UP 1, PRIM_RX 0, a payload, CE high at least 10 us (Thce); standby to TX/RX 130 us (Tstby2a) | 6.1.5, Tables 15 and 16 | `s0`, `s1` (a shorter pulse is dropped and counted), `s2` |
| Auto acknowledgement on pipe 0, ARD in 250 us steps, up to ARC retransmissions, then MAX_RT with the payload kept; no transmission until MAX_RT is cleared; ARC_CNT per packet, PLOS_CNT per MAX_RT, reset by writing RF_CH | 7.4.2, Appendix A | `s3`, `s4`, `maxrt` |
| TX_REUSE: the payload stays after TX_DS until W_TX_PAYLOAD or FLUSH_TX | Table 20, Table 28 | `txok`, `ch5` |
| RX: listening 130 us after CE rises; pipe enabled in EN_RXADDR; static payload width RX_PW_Px; RX FIFO full drops the packet | 6.1.4, Appendix A | RX states 5 and 6, `hrx` |
| Driver: TPOR, then CONFIG with PWR_UP, Tpd2stby before CE (1.5 ms, up to 4.5 ms with an Ls = 90 mH crystal), W_REGISTER only with CE low, TX_ADDR = RX_ADDR_P0 for the ACK, CE pulse of at least 10 us, Tpece2csn 4 us from a CE rise to a CSN fall | 5.7 Table 14, 6.1.7 Table 16, Table 20, Appendix A | `nrf24_drv.pe` |

Not implemented: dynamic payload length (DYNPD, EN_DPL, R_RX_PL_WID), ACK payloads (W_ACK_PAYLOAD), W_TX_PAYLOAD_NO_ACK, addresses on the air (the host names the pipe), auto acknowledgement towards the host for received packets, air time (TX_DS comes Tstby2a after the CE rise), RPD, the third FIFO level.

## Pins

| Constant | Default | Use |
|---|---|---|
| `SCK` | P2 | SPI clock from the MCU |
| `MOSI` | P3 | MCU to device |
| `MISO` | P4 | device to MCU, push-pull while CSN is low, released while CSN is high |
| `CSN` | P5 | active low |
| `CE` | P6 | chip enable from the MCU |
| `IRQ` | P7 | active low, push-pull |

## Timing

Hart 0 polls CSN, SCK and CE with `shin` into a scratch register (Z = the pin is low), four ticks per poll, so the timer is free for Thce, Tstby2a and ARD while SPI runs. The emulation is slower than the chip in three places, which an MCU driving it must allow for:

- The first STATUS bit is out about 1 us after the CSN fall (the idle loop and the transaction start), so the first SCK rise must come at least 2 us after the CSN fall (Tcc is 2 ns on the chip). `nrf24_drv.pe` waits two half periods.
- After a CSN rise the device finishes the command (copies a W_REGISTER, moves a FIFO, recomputes STATUS and IRQ) for up to about 4 us; the next command's first SCK rise must come at least 5 us after the CSN rise. The tests use 3 us of CSN high plus 2 us of setup. IRQ goes high 3.3 us after the CSN rise of the STATUS write.
- The command decode must end before the first rise of the next byte. At 500 kHz (50 ticks per period) the first data bit of an R_REGISTER is on MISO 17 clocks (0.34 us) before the SCK rise, so 500 kHz is near the limit; the chip itself runs to 10 MHz.

While the device hands a payload to the host or reads a host packet it does not watch the SPI pins (a few us when the host keeps up).

## Host interface

`nrf24.pe`: the FIFO bytes above, and in the data memory:

| Address | Use |
|---|---|
| `0x11` | payloads handed to the host (retransmissions included) |
| `0x12` | packets stored |
| `0x13` | host packets not received |
| `0x14` | CE pulses shorter than 10 us |
| `0xA0..0xBF` | the registers 00h to 1Fh (`0xC0`, `0xC5`, `0xCA`: RX_ADDR_P0, RX_ADDR_P1, TX_ADDR, five bytes each) |
| frame buffer `0x20..0x9F` | TX FIFO slots at `0x20`, `0x40`, RX FIFO slots at `0x60`, `0x80` |

`nrf24_drv.pe` settings and results:

| Address | Use |
|---|---|
| `0x00` | SPI half period in ticks (0: 25, 500 kHz) |
| `0x01`, `0x02`, `0x03` | RF_CH, SETUP_RETR, payload width (1 to 16) |
| `0x04`, `0x05` | power-on wait and IRQ wait in ms (0: 256) |
| `0x06` | result: bit 7 done, bit 0 no IRQ after the CE pulse, bit 1 no IRQ in PRX |
| `0x09`, `0x0A` | STATUS after the transmission and before RX_DR is cleared |
| `0x0B`, `0x0C`, `0x0D` | CONFIG read back, OBSERVE_TX, FIFO_STATUS |
| `0x10..0x14` | the address, LSByte first |
| `0xA0..0xAF`, `0xB0..0xBF` | payload to send, payload received |

## Words

| Part | Words |
|---|---|
| `nrf24.pe`: reset values | 38 |
| idle loop, PTX and PRX states, retransmission, MAX_RT | 150 |
| host packet in, verdict | 62 |
| command decode and data bytes | 71 |
| end of command (W_REGISTER, FIFO moves, FLUSH, REUSE) | 99 |
| STATUS, FIFO_STATUS, OBSERVE_TX, IRQ | 69 |
| timer test, address fill, byte exchange | 22 |
| Total | 511 |
| `nrf24_drv.pe`: setup sequence and transmission | 71 |
| reception, results | 24 |
| IRQ wait, delay, transaction entry points and bytes | 65 |
| Total | 160 |

## Tests

`test/test_nrf24.py` (cocotb). The MCU model and the device model are written from the product specification (sections in the module docstring). Only the pins, the host-as-air byte layout and the data memory addresses are taken from this page. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T COCOTB_TESTCASE=<test> make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_nrf24

| Test | What | Result (2026-11-12) |
|---|---|---|
| `test_nrf_dev_registers` | Every register of Table 28 read after reset (five bytes for 0Ah, 0Bh, 10h), STATUS with every command, W_REGISTER round trips, a one-byte write to RX_ADDR_P0, writes to OBSERVE_TX, RPD, FIFO_STATUS, MISO high Z and mode 0 timing | PASS: 26 reset values and STATUS 0Eh right; the one-byte write kept the four MSBytes; read-only registers unchanged; MISO released with CSN high; every MISO change in an SCK low phase, at least 17 clocks before the next rise at 500 kHz |
| `test_nrf_dev_tx` | PTX: TX_FULL with two payloads, a third ignored; a 5 us CE pulse; a 15 us pulse; TX_DS and IRQ; MASK_TX_DS; ARD 500 us, ARC 2 with every packet lost; RF_CH write; REUSE_TX_PL; FLUSH_TX | PASS: 5 us pulse sent nothing and was counted; CE rise to the TX_DS IRQ 6794 clocks (135.9 us; Tstby2a 130 us plus 5.9 us of firmware); IRQ high 163 clocks after the CSN rise of the STATUS write; three transmissions, each 540 us after the lost verdict as seen by the host (device timer 2 x 6250 ticks, the host polls every 10 to 15 us), then MAX_RT with OBSERVE_TX 12h and the payload kept, nothing sent while MAX_RT is set; PLOS_CNT 0 after RF_CH; the reused payload sent twice with ARC_CNT 0 |
| `test_nrf_dev_rx` | PRX: a packet before and after Tstby2a, pipes 0 and 1, FIFO full, wrong length, disabled pipe, R_RX_PAYLOAD with RX_P_NO, MASK_RX_DR, FLUSH_RX, CE low | PASS: a packet 111 us after CE rose not received, 155 us after received; RX_P_NO 0 then 1; FIFO full, wrong length, disabled pipe and CE low answered 0; counters (0, 3, 6) |
| `test_nrf_drv_session` | The driver against the device model: setup, transmission (ACK), reception | PASS: commands 20 24 25 26 21 22 31 30 2A E1 E2 27 00 A0 27 08 20 61 27 17; PWR_UP to CE 282570 clocks (5.65 ms, Tpd2stby 4.5 ms max); TX CE pulse 754 clocks (15.1 us, Thce 10 us); CE rise to the next CSN fall at least 130.6 us (Tpece2csn 4 us); CSN high at least 68 clocks; no W_REGISTER with CE high; no MOSI change while SCK high; STATUS 2Eh after TX and 4Eh after RX; the received payload stored |
| `test_nrf_drv_maxrt` | The device model answers MAX_RT and sends no payload | PASS: STATUS 1Eh and OBSERVE_TX 13h kept, MAX_RT cleared before FLUSH_TX, the TX FIFO empty; result 82h (RX IRQ timeout) |

## Controls

Each change was made in a copy and run with `NRF_FW` or `NRFD_FW` pointing at it. All fail, each at the check it aims at:

| Change | Test | Caught by |
|---|---|---|
| STATUS not shifted out with the command (`ldi r1, 0`) | `test_nrf_dev_registers` | STATUS 00h with every R_REGISTER |
| No Tstby2a before listening (`tset 1` in PRX) | `test_nrf_dev_rx` | the packet 111 us after CE rose is stored |
| No Thce check (`tset 1` in state 1) | `test_nrf_dev_tx` | a payload sent after the 5 us CE pulse |
| Driver CE pulse 5 us (`tset 125`) | `test_nrf_drv_session` | CE pulse 254 clocks, below Thce |
| Driver power-up delay 1 ms | `test_nrf_drv_session` | PWR_UP to CE 82570 clocks, below 4.5 ms |
| Driver without FLUSH_TX after MAX_RT | `test_nrf_drv_maxrt` | no FLUSH_TX after the STATUS write |

## Limits

- No radio: the host stands for the air, there is no air time, address matching or CRC on the air, and the device does not acknowledge towards the host.
- Two FIFO levels instead of three; static payload width only.
- SCK checked at 500 kHz, near the limit of the command decode; at least 2 us from CSN fall to the first SCK rise and 5 us from a CSN rise to the next command's first SCK rise (the chip needs nanoseconds).
- The device firmware leaves one word free; the driver does not fit beside it, so there is no loopback on one chip.
- Simulation only: no board, no gate-level run.

## Sources

| Document | Edition | Used for |
|---|---|---|
| Nordic Semiconductor nRF24L01+ Single Chip 2.4GHz Transceiver Product Specification | v1.0, September 2008 (sections 5.7, 6.1, 7.4, 8.3 to 8.5, 9.1, Appendix A) | everything above (original text) |
