# Rebuilding the board wiring

The wiring of the runs of 2026-11-17 to 11-19, with the changes made for SPI on 11-20 to 11-22 (table 4). It uses a half breadboard: 30 columns, rows j to f above the centre groove and e to a below it. The five holes of a column on one side of the groove are joined inside the board, so any free one of the five will do. Later runs on board 1 use other pins ([overview.md](earlier_versions.md#board-1-on-2026-11-27-an-earlier-step-of-the-protocol-block-rtl-new-pins-for-s1-and-usb-d)).

**1. J55, the pin header of the ZCU104.** The odd pins are one row (transmit, USB, SWD, SPI data), the even pins the other (CAN, SPI clock and CS, Ethernet receive).

| J55 pin | FPGA pin | Chip pin | Signal | Goes to |
|---|---|---|---|---|
| 1 | G8 | `uo_out[6]` | TD+ | hole 3g |
| 3 | H8 | `uo_out[7]` | TD- | hole 4f |
| 5 | G7 | P0 | USB D+, SWCLK or MOSI | hole 16e |
| 7 | H7 | P1 | USB D-, SWDIO or MISO | hole 15e |
| 9 | | | GND | lower - rail, column 1 |
| 11 | | | 3.3 V | lower + rail, column 2 |
| 2 | G6 | P0 with CAN routed, P3 in the SPI pad mode | CAN TXD, or SPI CS | CAN module TX, or NUCLEO A2 |
| 4 | H6 | P1 with CAN routed | CAN RXD | CAN module RX |
| 6 | J6 | `ui_in[7]` | Ethernet receive (planned) | hole 25j |
| 8 | J7 | P2 in the SPI pad mode | SPI SCK | NUCLEO D13 |
| 10 | | | GND | CAN module GND |
| 12 | | | 3.3 V | CAN module 3V3 |

**2. Parts on the breadboard.**

| Part | Value | Marking | From | To | Use |
|---|---|---|---|---|---|
| R1 | 33 Ω | orange orange black gold | 3h | 7h | TD+, in series |
| C4 | 0.1 µF | 104 | 7g | 11g | TD+, in series |
| R2 | 33 Ω | orange orange black gold | 4i | 8i | TD-, in series |
| C5 | 0.1 µF | 104 | 8f | 12f | TD-, in series |
| R3 | 220 Ω | red red brown gold | 16d | 19d | D+, in series |
| R4 | 220 Ω | red red brown gold | 15c | 20c | D-, in series |
| C1 | 220 pF | 221 | 19b | lower - rail, between columns 19 and 20 | D+ to GND |
| C2 | 220 pF | 221 | 20b | lower - rail, between columns 20 and 21 | D- to GND |
| R5 | 1.5 kΩ | brown green red gold | 15b | lower + rail, column 15 | pull-up of D- and SWDIO |

**3. Wires.**

| From | To | Signal |
|---|---|---|
| lower + rail, column 13 | upper + rail, column 13 | 3.3 V |
| lower - rail, column 14 | upper - rail, column 14 | GND |
| 11j | RJ45 terminal adapter (BF633), screw 3 | TD+ |
| 12j | RJ45 terminal adapter, screw 6 | TD- |
| 19a | USB-A cable (Adafruit 4448), green | D+ |
| 20a | USB-A cable, white | D- |
| lower - rail, column 28 | USB-A cable, black | GND |
| not connected | USB-A cable, red | VBUS |
| 16a | NUCLEO-G474RE CN7-15 (PA14) | SWCLK |
| 15d | NUCLEO-G474RE CN7-13 (PA13) | SWDIO |
| lower - rail, column 25 | NUCLEO-G474RE CN7-19 | GND |
| J55-2, J55-4, J55-10, J55-12 | CAN module TX (CTX), RX (CRX), GND, 3V3 | four jumpers, not through the breadboard |
| CAN module CANH, CANL | KD240 J18 CANH, CANL | twisted pair |
| lower - rail, column 10 | KD240 J18 GND | common GND |

- The eight screws of the RJ45 adapter are the cable wires 1 to 8; it has no GND.
- The USB-A cable goes to a USB hub (NEXT-614U3, port 1) on the PC, not to the port that carries JTAG and UART.
- The CAN module is a SEENGREAT SN65HVD230 with its 120 Ω jumper on. The KD240 has its own transceiver behind J18, its termination (J19, J20) on, and shows the bus in Linux as `can0`.

**4. What changes with the device.**

| Device | Change |
|---|---|
| STM32 over SWD | The USB-A cable is unplugged from the PC; R3, R4, C1, C2 and R5 stay. The NUCLEO is powered by its own USB, its 3.3 V is not connected. |
| STM32 over SPI | R3 and R4 are taken off, and so is the CAN wire on J55-2. 16a goes to D11 (PA7, CN10-15), 15a to D12 (PA6, CN10-13), J55-8 straight to D13 (PA5, CN10-11), GND to CN10-9 or CN7-19; check the CN10 numbers against the board's print. R5 may stay. The first runs had no CS wire; from 2026-11-21 J55-2 goes to A2 (PA4). |
| STM32 as the SPI master (2026-11-22) | The same wires; SCK and CS now come from the STM32. |

**5. Ethernet receive circuit: planned, not built in these runs.**

| Part | Value | From | To |
|---|---|---|---|
| U2 | SN65LVDS2 in an 8-pin socket across the groove | pins 1 to 4 at 24e to 27e | pins 8 to 5 at 24f to 27f |
| C6 | 0.1 µF (104) | 24h | 27h |
| R6, R7 | 220 Ω each | RJ45 adapter, screw 1 | screw 2 |
| R8 | 220 Ω | 22c | 24c |
| R9 | 220 Ω | 23d | 25d |
| R10 | 1.5 kΩ | 25b | 29b |
| R11 | 1.5 kΩ | 24a | 30a |
| R12 | 10 kΩ (brown black orange gold) | 21b | 23b |
| R13 | 10 kΩ (brown black orange gold) | 23a | lower - rail, column 23 |
| wire | 3.3 V | 24j | upper + rail, column 24 |
| wire | GND | 27j | upper - rail, column 27 |
| wire | RXD, the output of U2 | 25j | J55-6 |
| wire | link | 22e | 23e |
| wire | 3.3 V | 21a | lower + rail, column 21 |
| wire | RX+ | RJ45 adapter, screw 1 | 29e |
| wire | RX- | RJ45 adapter, screw 2 | 30d |
