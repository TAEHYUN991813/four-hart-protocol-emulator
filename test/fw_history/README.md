# fw_history: copies of firmware/spw_pb.pe from earlier commits, for test_spw_pb_errors_credit_phase

Kept unchanged (byte for byte) so that the controls of `test_spw_pb_errors_credit_phase` run the firmware of those commits:

| file | from | md5 | note |
|---|---|---|---|
| `spw_pb_3de51373.pe` | `git show 3de51373:firmware/spw_pb.pe` | c96c8ca0a009211b9f74c7ac28ed6732 | the same file as `firmware/spw_pb.pe` of 2859ef8b; before the ERRQ clear of d2120eef. `SPW_PB_FW=fw_history/spw_pb_3de51373.pe SPW_PB_K=6` fails (a late ERRQ 2, not cleared, NERR 5, LERR 2) |
| `spw_pb_d2120eef.pe` | `git show d2120eef:firmware/spw_pb.pe` | b8b856e52c7e61f92a7f0cbd7d0ed783 | with the clear; no late write at k = 0 to 39 with that stimulus (a control, not evidence for the fix) |
