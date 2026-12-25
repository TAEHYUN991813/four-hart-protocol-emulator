# USB low-speed enumeration on the submitted-chip RTL bitstream (2026-11-18)

Bitstream ad022a41 (chip src e0716a4 = F5t; differs from the submitted F5t-d66 834e279 only in
src/config.json PL_TARGET_DENSITY_PCT, a placement setting, so the chip logic is the same),
RTL_REV 0x05. Firmware usb_dev on hart 0, PS feeder pe_demo.py usb. Host: PC xHCI behind a
USB 2.1 hub (port 1-3.4.3), cable through the breadboard USB block (R3/R4 220 ohm, R5 1.5 k on D-,
C1/C2 220 pF).

Wiring fix before this run: J55-5 (chip D+) and J55-7 (chip D-) were on each other's breadboard
columns. With the host attached the chip read the idle bus as D+ 1, D- 0 (the opposite of the
low-speed J state). After the two wires were swapped the idle read became D+ 0, D- 1
(usb_lines2_*_swapped.txt).

Ten runs, each a detach / firmware load / re-attach (13:21:22 to 13:23:58, dmesg_1319_1324.txt):

| | count |
|---|---|
| host "New USB device found 1209:0001, Product: PE chip USB LS demo" | 10/10 |
| reached configuration 1 with no host error | 8/10 |
| host error, then recovered by the host's own retry | 1/10 (run 9: can't read configurations, -32, re-enumerated) |
| failed SET_CONFIGURATION | 1/10 (run 1: can't set config #1, -75; chip log: descriptor 3/1 cut, IN not taken) |

The first manual run at 13:19 to 13:20 also reached configuration 1 (usb_enum_1319.log) after
-71 errors that came while the wire-swap watcher was still loading the pin test firmware.
Open: the two failing runs show "cut" / "poke not applied" lines in the chip-side log, which point
at the PS feeder timing (Python, about 6 us per access) rather than the chip; not yet separated.
