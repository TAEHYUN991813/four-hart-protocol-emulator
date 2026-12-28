# CAN and Ethernet on the submitted-chip RTL bitstream (2026-11-18 13:2x)

Bitstream ad022a41 (chip src e0716a4 = F5t; the submitted F5t-d66 834e279 differs only in the
placement setting PL_TARGET_DENSITY_PCT of src/config.json), RTL_REV 0x05.

CAN 250 kbit/s with the KD240 (SocketCAN can0, sample point 0.800), firmware can_gen from
images_can_ovr.json (409 words):
- chip -> KD240: 50/50 frames acknowledged and received, content exact (standard and extended IDs alternating)
- KD240 -> chip: 20/20 frames, content exact
- chip TEC 0, REC 0, bus-off 0, OVR 0; KD240 ERROR-ACTIVE, berr 0/0

Ethernet 10BASE-T, chip -> PC eno1 (UDP broadcast, 64 B, pe_demo.py eth 50), judged by host/eth_judge.py:
- eth2.pcap: 50/50 frames byte-exact, sequence complete -> PASS
- a frame sent while the 10BASE-T link is still coming up is lost
PC -> chip receive is not wired: the receiver parts (SN65LVDS2, socket, 10 k) have not arrived.
