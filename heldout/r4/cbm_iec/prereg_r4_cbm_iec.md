# Preregistration: round 4, cbm_iec (Commodore serial bus device)

Written before the first assembly and before the first simulation.

- Start: 2026-12-23T00:58:13Z (`date -u`, first command of the session). Limit: 8 hours.
- Frozen tests: commit `e05d42f2c68ecf3a49cd889ecaeb5459f42d8fd2` (`TEST_COMMIT`), files
  `frozen/test_cbm_iec.py` and `frozen/cbm_iec_model.py`.

## What was read

- `run`, `TEST_COMMIT`
- `read/README.md`, `read/isa3.md`, `read/peasm_header.txt`, `read/Bench_of_test.py`, `read/Makefile`,
  `read/tb.v`, `read/ws2812_uart_of_test_su_chip.py`
- `read/architecture.md`: from the start up to the section "Two cores" (long lines cut at 1,200 to
  1,500 characters). Not read: `read/pblock.md`, `read/tickgen.md` (this bus is slow, neither unit is planned).
- `source/KERNAL_C64_03_serial4.0.txt` whole, parts of `..._open.txt` and `..._save.txt`
- `source/C64_Programmers_Reference_Guide_1982.pdf`: printed pages 360 to 366 as text, and pages 364 and 365
  (Figure 6-4, table SERIAL BUS TIMING) as pictures
- both frozen files, whole

Nothing outside the work folder was opened. Two things that reached the session without being asked for: the
harness put the user's global instructions and the one-line index of the memory folder into the context (no
line of it describes this chip's instructions or this bus), and it saved a copy of one long `cat` output of the
frozen model outside the folder; that copy was not opened, the file was read again in the folder.

## Plan

One hart of core 0, no Protocol Block, no tick generator. Timer unit 0.32 us (`tpre 3`), so that one `tset`
reaches 1,310 us.

- Every wait also watches ATN: `waitm.ne` on {ATN, CLK} where the receiver is shared by command bytes (ATN low)
  and data bytes (ATN high), `waitp2` and `waitp.to` in the talker.
- Listener: hold DATA low, wait for CLK high, release DATA, wait until the line DATA is high (another listener
  may hold it), then 250 us for CLK low; if it does not come, the EOI response of 100 us. Sample DATA after each
  rise of CLK. Pull DATA low at once after the eighth fall, then report. A report that finds the FIFO full
  waits in registers with DATA low, while ATN is still watched, and no byte is taken before it is out.
- Talker: turnaround after CLK is released, CLK low 100 us; next byte only when the host has given both bytes of
  a pair; TNE 40 us, TRY 30 us, TS 70 us, TV 65 us, TBB 110 us, TFR 70 us; no data accepted within 1,020 us is a
  frame error. TS and TV are both at least 60 us, so that both readings of note 4 (its mark on TS, its text on
  TV) are met.
- A byte that ATN cut before it was accepted stays in the chip and is sent after the next TALK (the interface
  leaves this open; a controller that reads one byte per TALK needs it).
- First command byte after ATN falls: a rise of CLK counts as ready to send only when CLK stays high for 250 us,
  because a talker that was cut releases CLK before the controller may have pulled it.

## Tests to add (`extra/test_cbm_iec_edge.py`)

Both ends of every row of the table that the controller sets (TNE 0 and 200, TS and TV 20, TBB 100, TRY 0 and
60, TF 0 and 1,000, TYE 200, TEI 60, TTK 20 and 100, TR 20, TH 0 and long); ATN at every phase of a byte in
both directions, with the cut byte sent again; a host that does not read across an attention; all byte values;
all addresses 4 to 30; another talker cut by ATN.

## Planted-bug controls, with the test that must fail

| Copy | Change | Must fail |
|---|---|---|
| `cbm_iec_bug_tv.pe` | TV 50 us instead of 65 us | `test_cbm_iec_talk` |
| `cbm_iec_bug_tye.pe` | EOI timeout 190 us instead of 250 us | `test_cbm_iec_listen_range` |
| `cbm_iec_bug_rfd.pe` | does not wait for the line DATA to be high before it counts and takes bits | `test_cbm_iec_listen_to_device` |
| `cbm_iec_bug_hold.pe` | reports (and waits for the host) before it pulls DATA low for data accepted | `test_cbm_iec_listen_holdoff` |

## Expected

- Will work: all 14 frozen tests (12 on the chip, 2 of the model alone). The times are long against the 40 ns
  tick, so I expect mistakes in the order of steps and in the ATN paths, not in the times.
- Most at risk on the first run: `listen_to_device` (turnaround clocks taken for bits), `atn_interrupts`,
  `listen_holdoff`.
- Will not be shown: TPR (no diagram shows it, the frozen model does not measure it), SRQ and RESET lines, rise
  times of a real cable, the external decoder of the frozen test's docstring (not in this folder).
- Size: about 150 to 200 words, one hart.

## Addendum, 2026-12-23T01:11:17Z, before any control was run

The controls are made by `extra/make_bugs_cbm_iec.py`. Two more copies, for two edge tests:

| Copy | Change | Must fail |
|---|---|---|
| `cbm_iec_bug_drop.pe` | a byte that ATN cut is forgotten | `test_cbm_iec_edge_talk_cut` |
| `cbm_iec_bug_gap.pe` | the first rise of CLK after ATN counts as ready to send at once | `test_cbm_iec_edge_talker_cut_by_atn` |
