# USB low-speed enumeration on the submitted-chip RTL bitstream (2026-11-18)

Bitstream ad022a41 (chip src e0716a4 = F5t; differs from the submitted F5t-d66 834e279 only in
src/config.json PL_TARGET_DENSITY_PCT, a placement setting, so the chip logic is the same),
RTL_REV 0x05. Firmware usb_dev on hart 0, PS feeder pe_demo.py usb. Host: PC xHCI behind a
USB 2.1 hub (port 1-3.4.3), cable through the breadboard USB block (R3/R4 220 ohm, R5 1.5 k on D-,
C1/C2 220 pF).

The idle bus reads D+ 0, D- 1, the low-speed J state.

Ten runs, each a detach / firmware load / re-attach (13:21:22 to 13:23:58, dmesg_1319_1324.txt):

| | count |
|---|---|
| host "New USB device found 1209:0001, Product: PE chip USB LS demo" | 10/10 |
| reached configuration 1 with no host error | 8/10 |
| host error, then recovered by the host's own retry | 1/10 |
| failed SET_CONFIGURATION | 1/10 |

The PS feeder is Python, about 6 us per access; whether the two host errors come from it or from the chip was not separated.
