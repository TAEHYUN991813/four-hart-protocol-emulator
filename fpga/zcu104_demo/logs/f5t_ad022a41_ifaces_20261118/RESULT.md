# CAN and Ethernet on the submitted-chip RTL bitstream (2026-11-18 13:2x)

Bitstream ad022a41 (chip src e0716a4 = F5t; the submitted F5t-d66 834e279 differs only in the
placement setting PL_TARGET_DENSITY_PCT of src/config.json), RTL_REV 0x05.

CAN 250 kbit/s with the KD240 (SocketCAN can0, sample point 0.800), firmware can_gen from
images_can_ovr.json (409 words, the receive-overrun fix):
- chip -> KD240: 50/50 frames acknowledged and received, content exact (standard and extended IDs alternating)
- KD240 -> chip: 20/20 frames, content exact
- chip TEC 0, REC 0, bus-off 0, OVR 0; KD240 ERROR-ACTIVE, berr 0/0
- control: the older can_gen of images_demo.json (398 words, before the overrun fix) stopped taking
  host requests after 15 frames (input FIFO stays full) -- zcu_can.log / kd_can.log. The board
  record must use the fixed image.

Ethernet 10BASE-T, chip -> PC eno1 (UDP broadcast, 64 B, pe_demo.py eth 50), judged by host/eth_judge.py:
- eth2.pcap: 50/50 frames byte-exact, sequence complete -> PASS
- eth.pcap (first run, eno1 brought up 4 s before): 49/49 byte-exact, the first frame missing
  while the 10BASE-T link was coming up -> sequence FAIL; kept as the record of the link-up loss.
PC -> chip receive is not wired: the receiver parts (SN65LVDS2, socket, 10 k) have not arrived.
