# Failure table, blind-3 task 8 (rcmm)

| # | When (UTC) | What was wrong | Clause | Found by | Change | Firmware changed |
|---|---|---|---|---|---|---|
| 1 | correction received 2026-12-13T16:25:21Z | `test/test_rcmm.py` `request()` and `report()` turned the value into `nbits // 8` bytes, so a 12-bit value was put into 1 byte and `int.to_bytes` raised OverflowError: `test_rcmm_tx`, `test_rcmm_rx` and `test_rcmm_rx_boundary` failed for any firmware, before the chip was asked anything. | The test's own host contract (module text): `[0x54, 12, hi, lo]` and `[0xB0, nbits, 2 or 3 bytes]`, i.e. 12 bits in 2 bytes, 24 bits in 3, right aligned. The source (SB-Projects RC-MM) is not involved; the contract and the judging rules are unchanged. | The model session, in a control run with an unrelated firmware (sht1x.pe), where `test_rcmm_tx` failed with this error; independently seen here in run 1 (`evidence/blind3_rcmm_20261214/run1.log`, OverflowError in `request`). | `(nbits + 7) // 8` in both lines: commit 988e087d of `blind3/models-sub3`, cherry-picked alone onto this branch. | no |

Run 1 (before the correction) is kept as `evidence/blind3_rcmm_20261214/run1.log`; the runs after it are kept beside it.
