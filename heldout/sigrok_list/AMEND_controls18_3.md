# Amendment 3 to PLAN_controls18.md (written after the flip runs, before these two records are decoded again)

controls18.tsv gave every row the whole decoder as annotation classes. For two rows that failed:
- spdif: the decoder printed only one "Signal Bitrate" line (952 Mbit/s) and no sample; the first verdict DETECTED compared
  that line only and is NOT counted.
- graycode: sigrok-cli 0.7.2 crashed (`free(): invalid pointer`) with all classes.
Both records (runs_ctl18/<row>/rec, not run again) are decoded once more with the settings of the earlier record in
GATE/allproto_board_20261216/expect (decode18.tsv): spdif `spdif=samples` with input `skip=157476`, graycode
`graycode=count:increment`. The flip rule is unchanged. The first results stay in ctl.json as `flip_first`.
No other row changes. sdcard_sd, jtag, mdio, ps2, usb_signalling, ir_rc5 and ir_nec keep their first results.
