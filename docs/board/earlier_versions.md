# Earlier versions on the board: setups and screens

The wiring, the logic analyzer screens and the screens of the other device, from runs of earlier versions of the circuit in an FPGA. \
The runs of the submitted circuit are in [Board runs, with figures](README.md); which version a bit file belongs to is in [revisions.md](../revisions.md).

## Board demonstration: earlier RTL against real devices

The screens below are of bits `cc9fbbae` and `f6e7c3de` (earlier RTL). \
The submitted RTL ran against the FPGA's own replayer, in the launcher search against an STM32G474 running our own firmware, over SPI and over I2C (section 8), in eleven protocols against the hardware units of that microcontroller, as the receiver of SWO and I2S from two more of its units, and against the built-in SPI, CAN and I2C controllers of the Zynq device around the FPGA; which RTL met which real device is in the table at the top of this page ([verification.md, section 9](../verification.md#9-fpga-boards)). \
The RTL of `c74b3267` runs on a ZCU104 FPGA board at 50 MHz (bit `cc9fbbae`, built from `1ea8457`; its Verilog differs from `c74b3267` only by SRAM input buffers that are wires on the FPGA and the two declaration lines of `a3aed55`, and from `333edc3a` also by the shift unit, which these runs do not use). \
The shift unit's own run, SPI master against an STM32G474, uses `333edc3a`, the RTL with the shift unit (bit `f6e7c3de`, built from `63329d9`: `src/` `333edc3a` and an SPI pad mode of the FPGA wrapper; the chip reads back `RTL_REV` `0x07`). \
The protocol pins come out on the PMOD connector J55 and go to the other device through a breadboard; the whole wiring is drawn below, and each subsection starts with the setup of its own protocol. \
Each row below has two screens, both taken during the run it shows (2026-11-19 with bit `cc9fbbae`; the shift unit on 2026-11-20 with bit `f6e7c3de`). \
Bit `0eeefc8d` of `333edc3a` ran USB, CAN, SWD and 10BASE-T transmit again on 2026-11-23, with its own ILA captures in [its evidence](../../evidence/board_retest_submitted_0eeefc8d_20261123); the screens here are not from that run.

- **ILA.** \
  The Vivado 2023.1 Hardware Manager screen of the ILA inside the FPGA, at the chip's pads: `pad_in[7:0]`, `pad_oe`, `uio_out`, 16,384 samples at 50 MHz (327 us). \
  The top image is the whole capture; the red boxes mark the parts shown enlarged below it, each enlargement a Vivado screen of its own. \
  The boxes and their labels are the only marks added.
- **The other side.** \
  The other device's own tool, showing what that device received from the chip.

| Protocol | The chip | The other side | Result |
|---|---|---|---|
| [SWD](#swd-the-chip-reads-an-stm32g474) | debugger, `swd_host_gen.pe` | STM32G474RE on a NUCLEO-G474RE | read DPIDR `0x2BA01477`, CPUID `0x410FC241` and DBGMCU_IDCODE `0x20036469` through the MEM-AP; DPIDR 20 of 20; with P0/P1 taken off the pins by the board's loop mode, no reply 0 of 3 (with the SWDIO wire pulled, 0 of 5 on bit `ad022a41`) |
| [USB low speed](#usb-a-pc-enumerates-the-chip) | device, `usb_dev.pe` | a PC's xHCI host (Linux) behind a hub | enumerated and configured 10 of 10, no kernel error |
| [CAN 2.0, 500 kbit/s](#can-the-chip-and-the-kd240-at-500-kbits) | node, `can_gen.pe` | the KD240's CAN controller through an SN65HVD230 transceiver (it runs 496,031 bit/s, sample point 0.714) | chip to KD240 4 of 4 acknowledged, KD240 to chip 3 of 3; TEC, REC and overruns 0 |
| [10BASE-T transmit](#10base-t-a-pc-network-card-receives-the-chip) | the dedicated line unit of an earlier RTL ([revisions.md](../revisions.md)), `net.pe` | a PC network card | 20 of 20 UDP frames received |
| [SPI by the shift unit, 12.5 MHz](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | SPI master, mode 3, `SPI_FW` of `test_su_chip.py` | SPI1 of an STM32G474RE on a NUCLEO-G474RE, as slave | 32 bytes right on the G474 30 of 30; MISO right 10 of 10 at SMP 1 and 2, one bit late at SMP 3 |
| [SPI by the shift unit, 24 hours](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | the same, unattended for 24 hours (2026-11-20 to 21; no ILA, so no screens) | the same | MISO right 1,589,690 of 1,589,702 at 12.5 MHz, SMP 1; the G474 is a slave without NSS here, which counts every SCK edge on the line ([analysis](../../evidence/board_spi24h_analysis_0eeefc8d_20261123); that the other 12 come from this was not shown); MOSI right in 1,508,596 of 1,508,599 lines recorded, none recorded for 4,410 s; at 25 MHz only SMP 3 is right |
| [SPI by the shift unit, hardware NSS](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | the same with the chip's CS (P3, J55-2) on PA4 as the G474's hardware NSS (2026-11-21; the ILA captured one transfer with CS and one without) | the same, firmware `main_nss.c` | CS low: MISO right 20 of 20 at 50 ms and 104 of 104 at 50 to 500 ms between transfers, one G474 line per transfer; CS held high (control): MISO `ff` 10 of 10, nothing received; ILA: 256 of 256 SCK rises inside the CS low of 1,050 samples |
| [SPI device, the shift unit as slave](#spi-the-shift-unit-against-an-stm32g474-at-125-mhz) | external clock mode, mode 3, `early`, `su_spi_slave.pe`; PADS bit 18 brings SCK and CS in (bit `0eeefc8d`, 2026-11-22) | SPI1 of the same G474 as master, `g474_spi_master` | 9 MHz: both directions right 260 of 260 with the G474's pins at medium speed, MOSI 59 and MISO 57 of 60 at very high speed; 18 MHz and 9 MHz without `early`: 0 of 20 and 0 of 10 |

<img src="wiring.png" width="100%" alt="Block diagram of the wiring. This chip, in an FPGA board (ZCU104), uses J55 pins 5, 7 and 8 for one device at a time: an STM32 over SWD or SPI, or a PC over USB through 220 ohm and 220 pF. Pins 2 and 4 go through a CAN transceiver to a KD240, and pins 1 and 3 through 33 ohm and 0.1 uF to a PC network card.">

The outside devices of this section all connect to J55, a pin header on the FPGA board; SWD, SPI and USB share pins 5 and 7 (SPI also uses pin 8), so only one of them is connected at a time. \
Ground, 3.3 V and the 1.5 kΩ pull-up on pin 7 are not drawn. \
Every wire, breadboard hole and part value is in [docs/board/wiring.md](wiring.md).

### SWD: the chip reads an STM32G474

<img src="setup_swd.png" width="100%" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up.">

*The chip is the debugger: it drives the clock, and both sides take turns on the one data wire, which a 1.5 kΩ resistor pulls up to 3.3 V. \
J55 is a pin header on the FPGA board; ground is shared and not drawn.*

The setup: J55-5 (SWCLK) and J55-7 (SWDIO) go through breadboard columns 16 and 15 to CN7-15 (PA14) and CN7-13 (PA13) of the NUCLEO-G474RE, with R5 1.5 kΩ as the SWDIO pull-up and GND shared.

<img src="swd_host_ila.png" width="100%" alt="Vivado ILA of an SWD read by the chip: whole capture, packet, header and ACK, data and parity">

<img src="swd_host_cubeprogrammer.png" width="70%" alt="STM32CubeProgrammer reads 0x20036469 at 0xE0042000">

Above, the ILA: an SWD read of DPIDR by the chip, enlarged at the packet, the request header with its turnaround and ACK, and the data with its parity. \
Below, STM32CubeProgrammer, through the NUCLEO's own ST-LINK, reads `0x20036469` at `0xE0042000`, the DBGMCU_IDCODE the chip read.

### USB: a PC enumerates the chip

<img src="setup_usb.png" width="100%" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up.">

*The chip is a USB device on a PC's port: each of the two data wires, D+ and D-, passes a 220 Ω resistor, with 220 pF to ground on the PC's side. \
The 1.5 kΩ pull-up on D- tells the PC that this is a low-speed device.*

The setup: J55-5 (D+) and J55-7 (D-) go through R3, R4 220 Ω with C1, C2 220 pF to GND, D- has the 1.5 kΩ low-speed pull-up, and a USB-A cable without VBUS goes to a hub on the PC.

<img src="usb_ila.png" width="100%" alt="Vivado ILA of a USB transaction: host packet and the chip's reply">

<img src="usb_wireshark.png" width="70%" alt="Wireshark shows the chip's device descriptor">

Above, the ILA: one transaction, the PC's packet and the chip's reply (`pad_oe` shows when the chip drives D+ and D-). \
Below, Wireshark on the PC's usbmon: the DEVICE descriptor the chip sent, `1209:0001`, USB 1.10.

### CAN: the chip and the KD240 at 500 kbit/s

<img src="setup_can.png" width="100%" alt="CAN setup: this chip, in an FPGA board (ZCU104), sends TXD from J55-2 and receives RXD on J55-4 through a CAN transceiver, whose CANH and CANL go to a KD240 board, the other CAN node, at 500 kbit/s.">

*The chip and the CAN controller of another board, the KD240, exchange frames on a real CAN bus. \
A transceiver turns the chip's two one-way signals, TXD and RXD, into the two bus wires, CANH and CANL.*

The setup: J55-2 (TXD) and J55-4 (RXD) go to an SN65HVD230 transceiver module, whose CANH and CANL go as a twisted pair to J18 of the KD240, with 120 Ω at both ends and a common GND.

<img src="can_ila.png" width="100%" alt="Vivado ILA of a CAN frame sent by the chip">

<img src="can_wireshark.png" width="70%" alt="Wireshark shows the frames on the KD240's can0">

Above, the ILA: a frame the chip sent, enlarged at SOF, identifier and control field, the data field, and CRC, the ACK slot the KD240 drives, and EOF. \
Below, Wireshark on the KD240's `can0`: the chip's frames `0x100`, `0x10000001`, `0x102`, `0x10000003` and the KD240's own `0x123`, `0x18FF1234`, `0x7FF` (these appear twice, the capture also records the KD240's own transmissions).

### 10BASE-T: a PC network card receives the chip

<img src="setup_eth.png" width="100%" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card.">

*Here the chip only sends: TD+ and TD- each go through 33 Ω and 0.1 µF in series to wires 3 and 6 of a LAN cable, and a PC's network card receives. \
There is no ground wire; the capacitors pass only the changing signal.*

The setup: J55-1 (TD+) and J55-3 (TD-) go through R1, R2 33 Ω and C4, C5 0.1 µF to screws 3 and 6 of an RJ45 terminal adapter, and a LAN cable goes to the PC's network card.

<img src="eth_ila.png" width="100%" alt="Vivado ILA of a 10BASE-T frame">

<img src="eth_wireshark.png" width="70%" alt="Wireshark shows 20 UDP frames from the chip">

Above, the ILA: one frame of about 61 us, enlarged at the start of the preamble (Manchester at 10 Mbit/s) and at the end of the frame. \
Below, Wireshark on the PC: 20 frames from `02:00:00:00:00:01`, UDP port 9999, payload `PE chip 10BASE-T #0000` and on.

### SPI: the shift unit against an STM32G474 at 12.5 MHz

<img src="setup_su_spi.png" width="100%" alt="SPI setup: this chip, in an FPGA board (ZCU104), is the SPI master at 12.5 MHz. Data out goes from J55-5 to PA7 of an STM32, data in comes from PA6 to J55-7, and the clock goes from J55-8 to PA5.">

*The chip is the SPI master: the clock and the data out go from the chip to the STM32, and the STM32's data comes back on the third wire. \
The wires go straight across with no part in series; ground is shared and not drawn.*

The setup: J55-5 (P0, MOSI) and J55-7 (P1, MISO) go through breadboard columns 16 and 15 to D11 (PA7) and D12 (PA6) of the NUCLEO-G474RE, J55-8 (P2, SCK) goes straight to D13 (PA5), and GND is shared. \
The STM32 ran at 144 MHz, its SPI1 in mode 3 with software NSS, and printed what it received on its virtual COM port. \
R3 and R4 (220 Ω) of the USB block are taken off, since with C1 and C2 they make an RC longer than half an SCK period, and so is the CAN wire on J55-2, since pad 4 carries CS in the SPI pad mode.

<img src="su_spi_ila.png" width="100%" alt="Vivado ILA of an SPI transfer by the shift unit: whole capture, the 32-byte transfer, the first bytes">

The ILA: one transfer of 32 bytes with the chip driving SCK, enlarged at the whole transfer and at its first bytes; SCK is high between bytes and has 256 rising and 256 falling edges, no other edge. \
The other side is the G474's own output on its VCP: `SPI 32 bytes:` and the bytes of `SU SPI 12.5 MHz from the PE chip`, 30 times of 30 ([log](../../evidence/board_su_spi_f6e7c3de_20261120/logs/vcp_repeat_m3_gap2.txt)). \
The other way, the chip stored the G474's MISO bytes `00` to `1f` right 10 of 10 times with the sample delay SMP 1 and 10 of 10 with SMP 2; with SMP 3 it read each byte one bit late, 10 times of 10, a sample point past the end of the window. \
Both sides use mode 3: the FPGA pull-up of J55 pad 7 holds SCK high while the chip releases the pin during a load, and a mode 0 slave counts that rise as a bit ([fpga/zcu104_demo/g474_spi_slave](../../fpga/zcu104_demo/g474_spi_slave/README.md), [evidence](../../evidence/board_su_spi_f6e7c3de_20261120)).

The same setup then ran unattended for 24 hours (2026-11-20 14:01 to 11-21 14:01, [evidence](../../evidence/board_su_spi_weekend_f6e7c3de_20261120), [counts](../../evidence/board_su_spi_weekend_f6e7c3de_20261120/counts.txt)). \
First a map of SCK by sample delay, 20 transfers each, MISO only: at 6.25 MHz SMP 0 was right 19 of 20 times (the first transfer of the map was seven bits late) and SMP 1 20 of 20; at 12.5 MHz SMP 1 and SMP 2 were right 20 of 20; at 25 MHz only SMP 3 was right, 20 of 20. \
Every other cell was 0 of 20, each byte read one bit early or late (two bits early at 25 MHz SMP 0): the window of right samples moves with SCK, and at 25 MHz it holds one sample delay only, with no margin on either side. \
Then 12.5 MHz at SMP 1 for 24 hours: the chip read the G474's MISO bytes right in 1,589,690 of 1,589,702 transfers, with no timeout. \
The G474 had no NSS in this run, and a slave without NSS counts every SCK edge on the line ([analysis](../../evidence/board_spi24h_analysis_0eeefc8d_20261123)). \
On the MOSI side the G474 printed 1,508,599 lines that the PC recorded, and 1,508,596 of them are the 32 bytes sent. \
From 15:27:09 to 16:40:39 (4,410 s) no MOSI line was recorded.

On 2026-11-21 the chip's CS went to the G474 as well: J55-2 (P3, pad 4) to A2 (PA4), with the G474 firmware changed in three places only, PA4 as SPI1_NSS (AF5), `SSM` = 0 in SPI1_CR1 (hardware NSS) and the banner ([main_nss.c](../../fpga/zcu104_demo/g474_spi_slave/main_nss.c), [evidence](../../evidence/board_su_spi_nss_f6e7c3de_20261121), [counts](../../evidence/board_su_spi_nss_f6e7c3de_20261121/counts.txt)). \
The control image is `SPI_FW` with `low 3` changed to `high 3`, so CS stays high through the same transfer. \
With 50 ms between transfers the chip read MISO `00` to `1f` in 20 of 20 transfers with CS and `ff` (the pull-up; the G474 did not drive MISO) in 10 of 10 without, and the G474 printed one line per transfer with CS, 20, and none for the control; 104 more transfers with CS at 50 to 500 ms between them were right 104 of 104. \
All 130 lines the G474 printed are the 32 bytes sent. \
Two Vivado ILA captures followed (23:50 and 23:58, [decode](../../evidence/board_su_spi_nss_f6e7c3de_20261121/ila/decode.txt)): with CS, CS was low for 1,050 samples (21.0 us at 50 MHz) and all 256 SCK rising edges lay inside it, none outside; without CS, CS stayed high over all 16,384 samples while SCK rose 256 times. \
At the SCK rises the pads read MOSI `SU SPI 12.5 MHz from the PE chip` in both, and MISO `00` to `1f` with CS, all ones without; the G474 printed one line for the capture with CS and none for the other. \
CS raised in the middle of a transfer was not tried. \
The flash read before this load confirms that the 24-hour run used the mode 3 firmware: its first 1,001 bytes equal `g474_spi_slave.bin` (MD5 `9d844cd8`).

On 2026-11-22 the roles turned: the shift unit as SPI device in external clock mode (mode 3, `early`) and SPI1 of the G474 as master, on the same wires, with PADS bit 18 of the FPGA wrapper giving the chip the master's SCK (pad 7) and CS (pad 4) as inputs (bit `0eeefc8d`, built from `e28ae09`; [su_spi_slave](../../fpga/zcu104_demo/su_spi_slave/README.md), [evidence](../../evidence/board_su_spi_device_0eeefc8d_20261122), [counts](../../evidence/board_su_spi_device_0eeefc8d_20261122/counts.txt)). \
At 9 MHz (144 MHz / 16) the chip stored the G474's 32 bytes and the G474 read the chip's 32 bytes right in 260 of 260 transfers once the G474's pins were set to medium speed; at very high speed 59 and 57 of 60. \
At 18 MHz, and at 9 MHz without `early`, no transfer was right (0 of 20, 0 of 10). \
In simulation the chip shows the next bit 62 to 80 ns after the master's sampling edge, so 18 MHz (a 55.6 ns period) reads MISO one bit late, as predicted; MOSI is wrong there as well, which a model of crosstalk from MISO onto SCK reproduces: the settings that do not work are those where MISO changes while SCK is high. \
A Vivado ILA capture of one right transfer at very high speed shows both strings at the pads and one 20 ns high pulse on CS at a falling SCK edge, which the NSS captures, with the chip driving SCK, do not have.

Click an image for the full size. \
Not shown here: SWD with the chip as the target (an ST-Link V2-1 probe with OpenOCD read the chip's DPIDR 10 of 10 times at 480 kHz, on F5t-d66's bit `ad022a41`; no ILA capture of it yet), and 10BASE-T receive (the receiver parts were fitted later, on the KD240 setup, and a receive run on a KD240 bit is named in [evidence/board_submitted_45bdd3f5_20261208](../../evidence/board_submitted_45bdd3f5_20261208/summary.md), but its record is not in this repository). \
The logs, captures and ILA samples behind the table: [evidence](../../evidence/board_ila_gui_cc9fbbae_20261119). \
The earlier runs and their numbers are under [Real external devices](../overview.md#12-conditions-of-use) and in [docs/brief.md](../brief.md).

The setup in photos: the ZCU104 with the J55 and PMOD cables at its lower edge, the KD240 with its CAN transceiver module, the NUCLEO-G474RE with the J55 cables and the breadboard wiring, the RJ45 jack module of 10BASE-T (wired from the breadboard, the cable to the PC), the breadboard up close, and the ST-Link V2-1 probe. \
Labels with serial numbers are blurred.

| | | | | | |
|---|---|---|---|---|---|
| <img src="photos/05_zcu104.jpg" width="150" alt="ZCU104 with the J55 and PMOD cables"> | <img src="photos/06_kd240_can.jpg" width="150" alt="KD240 with the CAN transceiver module"> | <img src="photos/07_nucleo_g474.jpg" width="150" alt="NUCLEO-G474RE, J55 cables and breadboard wiring"> | <img src="photos/08_eth_jack.jpg" width="150" alt="RJ45 jack module of 10BASE-T and the cable to the PC"> | <img src="photos/09_breadboard.jpg" width="150" alt="breadboard up close"> | <img src="photos/01_swd_target_stlink_v21.jpg" width="150" alt="ST-Link V2-1 probe"> |

### Board 1 on 2026-11-27: an earlier step of the Protocol Block RTL, new pins for S1 and USB D+

These runs use two earlier steps of the Protocol Block RTL (`535cab7e` and `d03e8749`, not hardened), not the RTL in `src/` ([evidence](../../evidence/board_int9_s1m9u_20261127)). \
Pins J55-1 to J55-5 and J55-7 of board 1 are damaged, and the wrapper never drives them. \
Two wrapper maps move the signals off them: `s1m9` takes S1, the chip input of the STM32G474 row, on J87-8 (M9) through 220 Ω; `s1m9u` also takes USB D+ on J87-6 (M8) through 33 Ω, with the 1.5 kΩ full-speed pull-up on the cable side (D- stays on J55-6 through 33 Ω). \
The 10BASE-T transmit pins are not used in these maps.

| Run | The chip | The other side | Result |
|---|---|---|---|
| S1 on J87-8 | input `pad_in[3]`, both bits of map `s1m9` (`b5e3a119`, `32aceafc`) | an STM32G474 pin driving 0, 1 and released, its ADC on the same row | `S1_READS_OK` with both bits |
| USB full speed (board bundle 4e, `usb_fs`) | device, on the RTL of `RTL_REV` `0x0A` and before (its USB hardware and firmware are in [revisions.md](../revisions.md)), bit `03b12aa0` (map `s1m9u`) | a PC's xHCI host behind a hub, the HID device opened by a reader on the PC | enumerated as a full-speed HID device and configured 5 of 5; about 125 reports per second (2,001 in 16 s) in every run; the ILA: SYNC, EOP, turnaround 4.32 bit times (prediction 4.20 to 5.88), no overlap of chip and host |

**The same afternoon, with the RTL this branch publishes** (`10a3853f`, bit `82bc7cf2`, map `s1m9u`; [evidence](../../evidence/board_int9_m_82bc7cf2_20261127)): USB full speed again with the firmware of that RTL (its FINE_PRE lines included), `B4E_JUDGE AGREES` 5 of 5 with ILA AGREES; S1 `S1_READS_OK`; G5-a `AGREES`; the F446's debug TAP gives the right IDCODE, `0x4BA00477`; on J87, CAN at 500 kbit/s 4 of 4 acknowledged, the chip as SWD target at 5 of 7 speeds, and the KD240 UART. \
**That evening, with the RXN RTL** (`45aba6af`, the `src/` of `90786402`; bit `173b7c38`, map `s1m9u`; [evidence](../../evidence/board_int9_rxn_173b7c38_20261127)): the same items again, with the same verdicts. \
The captures below are the saved ILA data reopened in Vivado without the board. \
The first one is redrawn from its CSV, with D+ on J87-6 and D- on J55-6: the chip starts its answer, an ACK, 19 samples (380 ns, 4.56 bit times, to within a quarter of a bit) after the PC's packet ends. \
That RTL enabled its pins one sample earlier, at the idle level, so the wires do not show it.

<img src="int9_usbfs_wave.png" width="100%" alt="Waveform of the USB wires D+ and D-. The PC's packet ends, the wires are idle for 380 ns, and then the chip starts to answer, inside the 167 to 542 ns that USB 2.0 allows.">

*A full-speed USB device must start its answer 167 to 542 ns (2 to 6.5 bit times) after the PC's packet ends; here the chip started after 380 ns. \
Captured on the FPGA board, 20 ns per sample, with an earlier RTL, not the submitted one.*

<img src="int9_s1_ila.png" width="100%" alt="Vivado ILA, reopened: S1 on J87-8 falls at the trigger when the G474 drives 0">

<img src="int9_g5a_ila.png" width="100%" alt="Vivado ILA, reopened: the G474 SPI1 MOSI burst on S0 read by the Protocol Block's P6, with the first 0x55 bytes enlarged">

<img src="int9_f446_jtag_ila.png" width="100%" alt="Vivado ILA, reopened: the chip's JTAG scan of the F446, TCK cycles enlarged">

### 4a: SpaceWire on the Protocol Block, board loop test (2026-11-28)

The Protocol Block's SpaceWire firmware (`firmware/spw_pb.pe` with fix A, loaded over SPI) ran on board 1 against a third-party SpaceWire codec, SpaceWire Light (LGPL-2.1-or-later), placed in the FPGA wrapper outside the chip boundary at 60 MHz and 10 Mbit/s (bit `2d74296b`, RTL `66bc7ba3`; [evidence](../../evidence/board_spwloop_2d74296b_20261128)). \
The checks and their predictions, from a simulation of the same loop, were fixed before the board run: the link came up in all four tests; C1, packets both ways, matched 208 of 208 characters with no error; F1, the peer holding its receive FIFO, stopped the chip without a credit error and then matched 201 of 201; E1b, one data bit flipped on a bit boundary, made the chip leave Run with a parity error (LERR 0x20) and come back, as predicted. \
E1, a 100 ns inversion of D not aligned to a bit, gave the predicted verdict (not a clean parity error); the cause code depends on the phase of the inversion (0x10, an escape error, on the board, 0x02 in the simulation), which was written down before the run. \
*Limits:* the loop is inside one FPGA, the peer is a third-party codec and not a separate device, and there are no LVDS drivers, cables or line delays. \
*Not settled:* in both injections the peer's own count names the other cause (disconnect or parity) than the simulation does. \
Fix A of the firmware shortens the time from the stop of transmission to the first reset fall from 660 to 460 ns. \
The captures below were taken for the figures in two later runs, whose results agree; the saved ILA data are reopened in Vivado without the board. \
`spw_peer_probe` bits: [7] D and [6] S from the chip, [5] D and [4] S to the chip, [3] Run, [2] Connecting, [1] Started of the peer, [0] injection.

<img src="int9_spwloop_link_ila.png" width="100%" alt="Vivado ILA, reopened: link start, the chip sends Nulls, the peer goes Started, Connecting and Run">

<img src="int9_spwloop_c1_ila.png" width="100%" alt="Vivado ILA, reopened: data characters both ways in Run">

<img src="int9_spwloop_e1b_ila.png" width="100%" alt="Vivado ILA, reopened: one injected cell, the link leaves Run and starts again">

## Earlier runs, with older RTL

The first measurement on FPGA boards was made with a program memory of 256 words: offsets -40 to +40 clocks passed, in steps of 4 clocks, earlier ones were read one bit early and later ones one bit late. \
The host was neither modified nor a model: Xilinx AXI Quad SPI under Linux, vendor IP in the second FPGA board. \
A script on the bench PC chose the offset of each step, 4 clocks (80 ns) apart (`fpga/board/skew_sweep.tcl`), the firmware `spi_device_pel.pe` launched its MISO edge at that offset, and pass or fail was the data the host read. \
The pass range matched the range that the simulation, committed before the run, had predicted ([prediction and record](../../fpga/board/predictions/sweep50_20261105.en.md)).

On 2026-11-23 the measurement was repeated with `333edc3a` (bit `0eeefc8d`) against another vendor host, the SPI1 peripheral of an STM32G474 running our firmware ([fpga/zcu104_demo/pel_sweep](../../fpga/zcu104_demo/pel_sweep/README.md)). \
The launcher, `src/pe_pel.v`, stayed the same from there to v1; v2 changed it (`6033bf35`, 2026-12-20: an armed launch can write a pin's output enable bit instead of its output bit), and of these earlier runs only the chip's own search was repeated with later RTL: with v2 on 2026-12-23 (below) and with the submitted RTL (above). \
The host was the SPI1 peripheral of an STM32G474. \
It samples MISO at the SCK rise in hardware and was driven by a register-level firmware of ours. \
The prediction was committed and time-stamped (OpenTimestamps) before the board run.

The host firmware keeps SPI1 on, and so SCK driven, from before the first read to after the judged one. \
The run agreed with the prediction (`SWEEP_JUDGE AGREES`, [evidence](../../evidence/board_pel_sweep_g474_0eeefc8d_20261123)):
- at 1.125 MHz the window was -22 to +20 clocks, against -22 to +21 predicted (each end within 1 clock);
- at 562.5 kHz it was -44 to +40, against -44 to +40 predicted (within 4 clocks);
- offsets below the window were read one bit early, and offsets above it one bit late.

Since that run the arithmetic of the period estimate was widened, and a formal property shows that the update cannot wrap ([docs/architecture.md](../architecture.md#predictive-launcher)).

The chip then closed that loop by itself on the board, against the same G474 ([fpga/zcu104_demo/pel_auto](../../fpga/zcu104_demo/pel_auto/README.md), [evidence](../../evidence/board_k3_pel_auto_0eeefc8d_20261123)). \
The G474 firmware only read four bytes and wrote the same four bytes back; it did not judge them and did not know the offset. \
The chip launched read k at the predicted SCK fall + (k - 16) x 4 clocks (k = 0 to 31), compared each write-back with what it had sent, and after 32 rounds chose the middle of the longest passing run. \
The prediction, the chip firmware and the judgement tool were committed and time-stamped before the run, and the run agreed (`AUTO_JUDGE AGREES`):
- at 1.125 MHz the chip's passing range was -20 to +20 clocks and it chose offset 0; at 562.5 kHz -44 to +40, and it chose -4; both as predicted, to the step, and on the 4-clock grid the same windows as the sweep above;
- in every round the chip's verdict equals what the G474 had read;
- a write-back with one bit changed (the control) was marked failed by the chip;
- 1000 more reads at the chosen offset, at each rate, came back the same.

The step there is 4 clocks. \
A reactive reply, which changes MISO only after the SCK fall it sees, was run against the same host and bit (K3c, [evidence](../../evidence/board_k3c_react_vs_launcher_0eeefc8d_20261123)): it passed at both rates, but cannot reach the part of the window before the fall (its earliest change is 4.1 clocks after it in the simulation; the board did not measure that position), while the launcher's window there runs from -22 to +20 clocks. \
A reply that counts clocks from the fall one period before reaches all of it ([with and without the launcher](../overview.md#with-and-without-the-launcher)). \
In the simulation the reactive reply is the faster one (half periods down to 10 clocks against 12). \
A second firmware then went on to one-clock steps across both ends in the same run, still judged by nothing but the host's write-back (48 rounds: the 32 of the 4-clock grid, then 8 across each end; [evidence](../../evidence/board_k3b_pel_auto2_0eeefc8d_20261123)). \
It also agreed with its prediction (`AUTO2_JUDGE AGREES`), the files frozen and time-stamped before the run:
- at 1.125 MHz the chip found the ends -22 and +20 clocks and chose -1; the PC's one-clock sweep above found -22 to +20, the same to the clock;
- at 562.5 kHz it found -44 and +43 and chose -1; the PC's sweep there stepped 4 clocks, passing +40 and failing +44;
- the cells just outside the ends read mixed bytes, as in the PC's sweep (-23 mixed, +21 right in 2 of 10), so an end is not sharper than one clock;
- a write-back of one fine round with one bit changed was marked failed, and 1000 more reads at the chosen offset at each rate came back the same.

The v2 RTL ran the same search on 2026-12-23 with MISO on another pin ([evidence](../../evidence/board_k3b_v2_504654b1_20261223)). \
The host then measured the window itself at fixed offsets: every end is within one clock of what the chip had found. \
The ends move with the wiring, and the chip finds those of the wiring it is in.
