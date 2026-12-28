# CAN at 250 and 500 kbit/s both ways (2026-11-18 21:2x)

Bitstream ad022a41 (the submitted-chip RTL, as in [f5t_ad022a41_ifaces_20261118](../f5t_ad022a41_ifaces_20261118/RESULT.md)),
firmware `firmware/can_gen.pe` of commit `fe85164` (md5 1ce65447, 512 of 512 words, hart 1 at
45), host writes that read the output FIFO while they wait and the 0x81 rule for an own frame
whose record was dropped (docs/can.md). KD240 SocketCAN can0, at 500 kbit/s 496,031 bit/s with
the sample point 0.714. Each run: the chip sends 50 frames and the KD240 sends 20, both at once.

| Run | Settings read back | KD240 -> chip (records 0x01) | chip -> KD240 (records 0x81; KD240 rx) | TEC, REC, OVR |
|---|---|---|---|---|
| 250 kbit/s (`zcu_250.log`, `kd_250.log`) | ok | 20 of 20 | 50; 50 | 0, 0, 0 |
| 500 kbit/s (`zcu_500_r2.log`, `kd_500_r2.log`) | ok | 20 of 20 | 50; 50 | 0, 0, 0 |
| 500 kbit/s (`zcu_500_r3.log`, `kd_500_r3.log`) | ok | 20 of 20 | 50; 50 | 0, 0, 0 |

Contents exact in every recorded frame; no record with an error status in any run.

Start the other node after the chip is loaded, as the harness does.


## How it was run

- Chip side (ZCU104, `fpga/zcu104_demo/host/`): `sudo python3 can_sp.py images_can_sof.json 10 <kbps> <50 frames>`
  ([can_sp.py](../../host/can_sp.py); the 50 frames as `ID:HEX` arguments, standard and extended
  identifiers alternating, as listed in the `zcu_*.log` files). `images_can_sof.json` (beside
  this file) holds `can_gen` assembled from `firmware/can_gen.pe`: its 512 words and hart 1 at 45
  equal what `tools/peasm.py` gives for the file of this tree.
- `can_sp.py` writes the 26-byte settings of the current `can_gen.pe` (`pe_demo.can_settings`
  still writes the earlier 19-byte layout and does not fit it); `CAN_RATES` holds 500 kbit/s as
  BIT 50, SP 38, SJW 6 ticks of 40 ns. Its `write_draining` does what `fifo_write` of
  `host/pehost/chip.py` does since `ff405ac`: while the input FIFO is full it reads the output
  FIFO (it hands those bytes to the caller, `fifo_write` keeps them for `fifo_read`). When the
  0x81 record of a request does not come within two frames of 160 bits it reads TXREQ (data 18)
  and OVR (data 23): TXREQ 0 with OVR above its value before the request counts as "acked,
  record dropped" (the host rule of docs/can.md).
- KD240 side: `python3 kd_can.py 14 <plan of 20 frames>` ([kd_can.py](../../host/kd_can.py)), with
  `ip link set can0 type can bitrate 500000 sample-point 0.714` (the controller makes 496,031
  bit/s at 0.714) and `bitrate 250000` for the 250 kbit/s run.
- The KD240's transmit error count, read by hand with `ip -d link show can0` after each run (not
  saved as a file): it fell by 20 in each of the two 500 kbit/s runs above, one per frame the KD240
  sent without error, so neither run added an error. It was 0 after the 250 kbit/s run that followed.
