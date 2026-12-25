# Board 1, 2026-11-27: S1 read on its new pin, and USB full speed with the RTL of `int9_line`

ZCU104 board 1, the RTL of branch `int9_line` in the FPGA wrapper. Copies of the bench folders
(`40_BOARD_EVIDENCE_20261119/s1_read_20261127_1232`, `b4e_03b12aa0_20261127_{1254,1259,1315,1319}`);
the ILA CSVs are compressed with xz, nothing else is changed.

## Wiring of this day (board 1)

- Damaged pins of J55 on this board: J55-1, -2, -3, -5 (earlier, BENCH 14), J55-7 (its input reads a low level
  as 1 with one bit, `s1_read_20261127_0306`), and J55-4 (input read 0 with the line pulled up, found today; with no wire
  after the move it read 0 in 27 gates and 1 in one (14:15), so the gates mask it). The wrapper never drives them.
- `map1c_f446_b1pb_s1m9`: S1 (pad 3, chip input) moved from J55-7 to J87-8 (M9), with 220 ohm (R33) to the
  breadboard row; J87-8 is an input only, through an IOB input flip-flop.
- `map1c_f446_b1pb_s1m9u`: in addition USB D+ (pad 5, preset 1) moved from J55-4 to J87-6 (M8): R34 33 ohm to
  the cable's D+, 1.5 kOhm (R36) to 3.3 V on the cable side; D- stays on J55-6 with R35 33 ohm. J55-4 is an
  undriven input. The 10BASE-T transmit pins (TD+, TD-) are not on any pin in these maps.
- Pin health gate before and after every run (the pins read with FPGA pull-up and pull-down, nothing driven).

## S1 read (`s1_read/`)

Known levels on S1 from an STM32G474 pin (`Y0`, `Y1`, `Yz`, and its ADC on the same row), the chip's input
`pad_in[3]` captured by the ILA, for both bits of map `s1m9`: `b5e3a119` (RTL `d03e8749`) and `32aceafc`
(RTL `535cab7e`). Verdict `S1_READS_OK` for both (`s1_read/03_logs/judge.txt`).

## USB full speed (`usbfs/`)

Board bundle 4e (`usb_fs`; not step 4e of the absorption). The USB here is the dedicated line unit `pe_usb_fs` (`ETH_CFG` bit 4, `etx`/`erx`), not the Protocol Block: this is the board baseline of the dedicated unit before step 4b moves USB onto the block; the block's USB runs on the same wiring and bench after 4b.

Firmware `usb_fs.pe` (no fine edges on an FPGA: the delay lines are wires), bit `03b12aa0` (RTL `535cab7e`,
map `s1m9u`), PC host through a hub; five runs per attempt, the first one with the ILA on D+/D- and the chip's
output enables. The prediction is the RTL simulation of the same image (`usbfs_prediction_535cab7e.txt`).

| Folder | Result | What changed before it |
|---|---|---|
| `1254` | enumerated (full speed, usbhid), but the ILA judge said DIFFERS: SYNC read as `KJKJKJ`; runs 2 to 5 not started | first run |
| `1259` | ILA AGREES; the run judge DIFFERS: configured, but no report taken (sequence 0) in every run | **the ILA judge was changed after the 1254 result** (below) |
| `1315` | stopped before the runs (the ZCU104 did not answer after a JTAG load; recovered by a PS reset) | none |
| `1319` | **B4E_JUDGE AGREES**: 5 of 5 configured, sequence 124 to 134, speed 12 Mb/s, driver usbhid; the PC read 2001 reports in 16 s in every run (about 125 per second); ILA AGREES | **the bench opened the HID device on the PC (`hidraw_reader.py`)**, added after the 1259 result |

Changes made after seeing results; the verdicts of `1254` and `1259` are kept as they were:

1. **ILA judge (`ila_usbfs.py`, 13:00).** The USB unit enables its pins with J one clock before the first K
   (`docs/usb_fs.md`, `src/pe_usb_fs.v`); at 50 MHz the ILA sees that J as one sample. The old judge counted that
   zero-bit run among the seven runs of the SYNC and lost its final KK. The new judge allows at most two samples
   of J before the first K, reads the SYNC from the first K, and measures the turnaround to the first K, as the
   prediction does (the old value is printed beside it). Controls on edited copies of the `1254` CSV: SYNC with
   the last K missing, J lead of three samples and one SYNC bit changed are each WRONG.
2. **Bench (`hidraw_reader.py`, 13:12).** Linux usbhid polls the interrupt endpoint only while the HID device is
   open; without a reader the chip stayed configured with no report taken. The run judge was not changed.

The second byte of every report is 0x10 on the board and changes in the prediction: it is the chip's general
inputs `gpi` when the report is staged (`ui[7:3]`); the simulation steps them, the board has `ui[7]` on S0
(pulled up, 1) and `ui[6:3]` from the wrapper's AXI register (0). The run judge does not read the report bytes.
