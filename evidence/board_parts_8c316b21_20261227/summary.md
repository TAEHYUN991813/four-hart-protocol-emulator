# board_parts_8c316b21_20261227

When this test was planned, the submitted circuit had met one partner on real wires: a microcontroller, running programs that we wrote or public drivers that we chose. It had not talked to a finished product.

The FPGA board (AMD ZCU104) carries finished parts that we did not make and cannot program. Does the chip talk to them without an error? Yes, with all five parts.

| Part on the board | What is not ours | What the chip runs |
|---|---|---|
| FTDI FT4232H, channel D: USB to serial | the converter's transmitter and receiver, and the Linux driver `ftdi_sio` of the PC, which counts parity and framing errors | `uart_echo.pe`: it sends back every character that it receives (the program of the earlier test with the microcontroller, unchanged) |
| ST M24C08-W: EEPROM, 1,024 bytes, addresses 0x54 to 0x57 | the part, and its contents, which the board's maker wrote | `i2c_master_gen.pe` of the repository, unchanged |
| TI INA226: power monitor, address 0x40 | the part, its identity registers, and the voltage that it measures | the same |
| TI TCA6416A: port expander, address 0x20 | the part and the levels at its 16 pins | the same |
| TI TCA9548A: I2C switch, address 0x74 | the part. The EEPROM and the power monitor are behind it | the same |

The chip is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The Linux of the board reads the same I2C parts with its own drivers, just before and just after the chip. The comparison is with these readings.

**The answer.** I2C (EEPROM, power monitor, port expander, switch): yes. UART (the FT4232H and the Linux driver of the PC): yes.

**Result:** `PARTS_JUDGE i2c PASS`, `PARTS_JUDGE uart PASS`. The circuit reported `RTL_REV 0x10` (I2C bit) and `RTL_REV 0x10` (UART bit). The chip is the submitted design in an FPGA, not silicon.

## I2C, the judge's lines

```
I2C 100 kHz PASS: 20 of 20 windows good, 20480 EEPROM bytes read, window at most 131 ms
I2C 400 kHz PASS: 20 of 20 windows good, 20480 EEPROM bytes read, window at most 108 ms
I2C control PASS: the EEPROM holds 38 bytes that are not 0xff, 34 of 1024 differ after a turn by one byte (at least 32), sha256 bdd26100255fa3e7
I2C values: INA226 bus voltage 12130 to 12132 mV, TCA6416A inputs ['7efb']
PARTS_JUDGE i2c PASS
```

## UART, the judge's lines

```
UART 115200_8N1      PASS sent 131072 got 131072 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 460800_8N1      PASS sent 262144 got 262144 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 921600_8N1      PASS sent 1048576 got 1048576 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 921600_8E1      PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 921600_8O1      PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 921600_7E1      PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 921600_8N2      PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 1000000_8N1     PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 3100000_8N1     PASS sent 1048576 got 1048576 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART 3100000_8E1     PASS sent 524288 got 524288 wrong 0; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART ctl_pc_parity   PASS (control) sent 2048 got 0 wrong 2048; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 255 both 0 break 0
UART ctl_pc_rate     PASS (control) sent 2048 got 522 wrong 2046; driver frame 24 parity 0 overrun 0 break 1; chip ovr 0 framing 255 parity 0 both 0 break 0
UART ctl_chip_parity PASS (control) sent 65536 got 65536 wrong 0; driver frame 0 parity 799 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART ctl_chip_bit    PASS (control) sent 65536 got 65536 wrong 20032; driver frame 0 parity 0 overrun 0 break 0; chip ovr 0 framing 0 parity 0 both 0 break 0
UART bytes echoed without an error: 5636096
PARTS_JUDGE uart PASS
```

## What it cannot show

- An FPGA is not the chip.
- There is one example of each part, on one board, at room temperature.
- The two UART lines pass a level shifter (TXS0108E), and the I2C lines pass another one (PCA9306). The test says nothing about the chip's own pads.
- The USB side is not ours and is not tested. The driver counts errors once per USB packet, so its number of errors is a lower limit. Only "zero" and "more than zero" are used.
- On I2C the chip only reads the memory, the power monitor and the port expander; it writes to the switch. Writing to the EEPROM is not tested. The speed "400 kHz" is the setting; with the rise times of the model the clock is about 350 kHz.
- The 3 Mbaud of the plan is not possible with this converter and this clock together; 3.1 Mbaud is the nearest rate that both can make.
- The EEPROM may hold the board's serial number and network address. Its contents are not published, only the hash and the counts.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/PREREG_parts.md) before the run. Its time stamp: 09:44:31 on 2026-12-27. The table of files: 25 of 25 are the ones that ran ([registration_check.txt](registration_check.txt)).
- The bits are the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, one for each part ([bitstream.sha256](bitstream.sha256)).
- The judge run again prints for I2C the same lines, for UART the same lines ([`rerun/`](rerun/same.txt)). The I2C judge needs the EEPROM image, which is not published, so it was run again on the original data; `run_i2c/04_capture_data/raw_public.jsonl` has every other field.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run_i2c/`, `run_uart/` | the runs: the runner's lines, the judge, the board's and the PC's logs, the files that ran (`05_scripts/`) |
| `rerun/` | the judge run again |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that, the raw I2C data included |
