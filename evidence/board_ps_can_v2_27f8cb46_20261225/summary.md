# board_ps_can_v2_27f8cb46_20261225

The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 `27f8cb46`, not a chip) runs `firmware/can_gen.pe` unchanged as one CAN node. The other node is the CAN controller of the Zynq UltraScale+ processing system inside the same device (CAN0), driven by the vendor's bare-metal driver (embeddedsw `canps`, unmodified, built into the user program `ps_can_bm`). The bus is two wires inside the programmable logic (EMIO).

## 1. Main measurement (first run): 40 of 40 frames at each rate

Registered in `registration/PREREG_ps_can_v2.md` (OpenTimestamps proof of 2026-12-25 08:22:30); run folder `run_first/`, runner output written 2026-12-25 08:22:37 to 2026-12-25 08:55:57. 20 frames each way per rate, standard and extended identifiers:

- `125: CAN_BM BM_INIT OK normal ref 46875000 rate 125000 actual 125000.0 (+0.000 %) tq/bit 15 brp 24 ts1 9 ts2 3 sjw 3 (register values) sample point 0.733`
- `125: CAN_SUMMARY 40/40 frames right; state ERROR-ACTIVE berr tx 0 rx 0`
- `250: CAN_BM BM_INIT OK normal ref 46875000 rate 250000 actual 250668.4 (+0.267 %) tq/bit 17 brp 10 ts1 11 ts2 3 sjw 3 (register values) sample point 0.765`
- `250: CAN_SUMMARY 40/40 frames right; state ERROR-ACTIVE berr tx 0 rx 0`

Recount from the raw files (`evidence/board_ps_can_v2_27f8cb46_20261225/tools/recount_ps_can_v2.py`; the chip's records and the PS driver's own log, no judge):

- MAIN 125 kbit/s: chip->PS 20/20 (record 0x81 and the PS driver got the same id, IDE, DLC), PS->chip 20/20 (sent ok, record 0x01, same id, IDE, DLC); 40/40 frames right, 20 of them extended; PS driver lines BM_RECV 20, send 20; last PS status active tec 0 rec 0
- MAIN 250 kbit/s: chip->PS 20/20 (record 0x81 and the PS driver got the same id, IDE, DLC), PS->chip 20/20 (sent ok, record 0x01, same id, IDE, DLC); 40/40 frames right, 20 of them extended; PS driver lines BM_RECV 20, send 20; last PS status active tec 0 rec 0

## 2. The first run's controls were empty because of a time limit

Control C1 (chip at 125 kbit/s, PS at 250 kbit/s) never finished, and control C2 did not start. From the raw files: `PS driver log ends after 1 command(s): [('recv', None)]; c1.txt absent; C2 chip up: BS_LOCK_TIMEOUT`. The runner stopped with `PS_STOP chip up (C2)`, so the registered judge gave no verdict (`rerun/judge_can_v2_on_first_run_information.txt` runs it on this folder for information only).

The cause, found in the code (`registration/PREREG_ps_can_v2_ADD1.md` section 2): the chip re-sends a frame that gets no ACK until it is acknowledged, and sends a record of every attempt to the host; the host's write of the next request then waited without end. The board-side time limit (1,800 s) was longer than the PC side (900 s), so the board command kept the board lock after the PC gave up, and the next step timed out waiting for it.

## 3. Addendum: only the two controls again, both differ

`registration/PREREG_ps_can_v2_ADD1.md` (proof of 2026-12-25 09:00:21) re-ran only C1 (one frame, time limits of 5 s) and C2, with the board-side limit shorter than the PC side; run folder `run_add1/`, runner output written 2026-12-25 09:00:41 to 2026-12-25 09:04:10. **`CAN_ADD1_JUDGE PASS`** (`run_add1/judge.txt`, made again by this tool byte for byte: `rerun/judge_can_v2_add1.txt`).

- `C1: CAN_C1 one chip -> PS frame id 00000226: fifo_write ok; PS recv NOTHING; chip record status 0x22; chip TXREQ 52 TEC 128 REC 8 STATE 1 OVR 255`
- `C1: CAN_C1_VERDICT DIFFERS: chip record status 0x22, PS NOTHING; PS before state ERROR-ACTIVE berr tx 0 rx 0`
- `C1: CAN_SUMMARY 0/1 frames right; state BUS-OFF berr tx 0 rx 128`
- `C2: CAN_NOACK one PS frame with the chip stopped (send timeout): before state ERROR-ACTIVE berr tx 0 rx 0; after 1 s state BUS-OFF berr tx 128 rx 0`
- `after_c1: PS_CAN_V2_DOWN`
- `after_c2: PS_CAN_V2_DOWN`

Recount:

- ADD1 C1: PS driver received NOTHING; PS status before active tec 0 rec 0, after busoff tec 0 rec 128; chip record status 0x22, TXREQ 52, TEC 128, REC 8, STATE 1, OVR 255 -> DIFFERS (no frame got across)
- ADD1 C2: chip stopped, the PS driver sends 1 frame(s): ['timeout']; PS status before active tec 0 rec 0, after busoff tec 128 rec 0 -> tx error count > 0
- ADD1 stop lines PS_CAN_V2_DOWN: 2 (down.txt)
- CURRENT first run 3.3 V mA: [750] (27 samples 2026-12-25 08:22:38 to 2026-12-25 08:49:01)
- CURRENT ADD1 3.3 V mA: [750] (2 samples 2026-12-25 09:00:42 to 2026-12-25 09:01:43)
- CLK ADD1 start vs end: file byte for byte the same; clock rows 197 197, rates same

The chip's record status 0x22 (its frame lost arbitration, then a stuff error) is the status the simulation of the same shape gave (`evidence/board_ps_can_v2_27f8cb46_20261225/tools/sim/run_084851c19_add1.log`).

- Pin gate (first run): `2026-12-25 08:22:40 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_can_v2`
- Pin gate (first run): `2026-12-25 08:54:59 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_can_v2`
- Pin gate (ADD1): `2026-12-25 09:00:43 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_can_v2_add1`
- Pin gate (ADD1): `2026-12-25 09:03:09 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_can_v2_add1`

## 4. Before these runs

- The first registration (`registration/PREREG_ps_can.md`, proof of 2026-12-25 07:43:48) used the Linux driver and a device-tree overlay. Its attempt (`attempt_0745/`) stopped before the test: the kernel refused the overlay (`request failed for node 47: -13`); the boot image's PMU firmware has no access entry for CAN0.
- A development measurement before the v2 stamp (`devmeas_0815/`, no chip, no verdict): the PS CAN controller alone in its internal loopback, 125 kbit/s sent 10/10, received right 10/10; 250 kbit/s sent 10/10, received right 10/10.

## What this shows and what it does not (registration v2, section 6)

- Shown: the CAN controller of the processing system inside the same device and the vendor's driver (embeddedsw canps, unmodified) exchanged standard and extended frames both ways with the unchanged `can_gen.pe` at 125 and 250 kbit/s, with error counters 0 (two nodes, a bus inside the FPGA); the two controls (wrong bit rate, no partner to acknowledge) differ as they must.
- Not shown: a transceiver, an external wire or bus, propagation delay and the synchronisation margin of a real bus, an external device, a Linux driver, silicon.

## Files

- `registration/`: the first registration, registration v2 and its addendum 1, each with its OpenTimestamps proof, byte for byte; `registration_check.txt`: their sha256 lists against the files at build time.
- `run_first/`, `run_add1/`, `devmeas_0815/`, `attempt_0745/`: the run folders (result lines, logs of the chip side and of the PS driver) and each runner's standard output. `rerun/`: the judges run again here. `recount/`: the recount's output.
- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): `run_first/05_scripts.tar.xz` (19 files), `run_add1/05_scripts.tar.xz` (20 files), `devmeas_0815/05_scripts.tar.xz` (6 files), `attempt_0745/05_scripts.tar.xz` (12 files) (the scripts each runner copied); beside each, `<name>.tar.xz.sha256` lists its members.
- `tools/`: the files named in the three registrations, the runners, judges, board-side programs, the PS program and the shim around the vendor driver, the wrapper RTL, the bit gates, the simulations (`evidence/board_ps_can_v2_27f8cb46_20261225/tools/sim/`), this tool. `bitstream.sha256`: the bit (not copied). `original_files.sha256`: the hash of every original copied.
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`; `redactions.tsv` gives the hash of each file before the change.
