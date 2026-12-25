# External judges of the fourth blind round: commands and inputs

Two picks had a third-party decoder that reads the chip's pins: ds1302 (sigrok `spi`) and cbm_iec (DSView `iec`). The coordinator ran both on the pick's official commit after the result. The scripts are kept outside the repository; their commands are given here in full so the same check can be run again. The tests ran on the v2 RTL (`src` tree `a3aca5e2`). Nothing here was run on the board.

## ds1302: sigrok spi

- Tree: `git archive 0641ffca src macro test tools firmware info.yaml` (the official commit), `firmware/ds1302.pe` sha256 `46ca9868f781b9c3ab7a54c685367d21da46da729d9c4c48df4d24628aa2cb26`, `test/ds1302_model.py` sha256 `8c74a18bbdd4e9789f70924ec4e0de42bd46cecaccf05d3cf53f8bd64bfaa404`.
- Run: in `test/`, `env -i HOME=<dir> LANG=C.UTF-8 PATH=<cocotb venv>/bin:/usr/local/bin:/usr/bin:/bin make -B COCOTB_TEST_MODULES=test_ds1302 COCOTB_TESTCASE=test_ds1302_judge`, which leaves `test/tb.fst`; `tools/sigrok_judge.py` `vcd_from_fst` turns it into `judge.vcd` (sha256 `3cacb36305efc016c463242e47f1dcbe144759276797be16275f28e38b5e1a87`).
- Decode: `sigrok-cli -i judge.vcd -I vcd -A spi=mosi-data -P spi:clk=p1:mosi=p2:cs=p0:cs_polarity=active-high:cpol=0:cpha=0:bitorder=lsb-first:wordsize=8` (sigrok-cli 0.7.2). The bytes are the `spi-1: XX` lines; the expected bytes are `JUDGE_BYTES` of the frozen `test/ds1302_model.py`, read without importing cocotb.
- Result (run_1223T033634Z): test 1 of 1 pass; `EXTERNAL PASS bytes 48 expected 48`. Controls: one expected byte changed (byte 20, bit 0) is a mismatch, as it must be; the same capture decoded with `cpha=1` differs, as it must.

## cbm_iec: DSView iec

- Tree: `git archive 50412aad src macro test tools firmware info.yaml`, `firmware/cbm_iec.pe` sha256 `abf99860be10c56155c0f9469965a5850f1d2df2d25d2eb9e528327f2c4548e7`, `test/test_cbm_iec.py` sha256 `eb6b31be64f3e976793b52697769e86302d06d1edad46624bd27b70a4f32c1e0`.
- Run: in `test/`, `env -i HOME=<dir> LANG=C.UTF-8 CBM_IEC_VCD=<dir>/vcd PATH=... make -B NODUMP=1 COCOTB_TEST_MODULES=test_cbm_iec COCOTB_TESTCASE=test_cbm_iec_session`, which writes `vcd/chip_session.vcd` (sha256 `49118250ba2efe4d45b72ecbce8e53ae9b0c78c6c6ecda53abead869414fd020`).
- Decoder: DSView's `iec` decoder (`dsview_pd.py`, unchanged, sha256 `6ac34c0864783e54ea3743859ba16d4786984f035b9dbb795c89364ecbe10132`; DSView commit `3b027abe`) under a subclass `pd.py` (sha256 `6fdc20b6e991da1a43ccde10bbb25bd1162e82021d4f6456f49e715b88b355f0`) that only changes the type of its field `matched` so that the standard libsigrokdecode can run it.
- Decode: `SIGROKDECODE_DIR=<decw> sigrok-cli -I vcd -i chip_session.vcd -P iec:data=p2:clk=p1:atn=p0 -A iec`, three annotation lines per byte joined with `|`; the expected rows are `SESSION` of the frozen `test/test_cbm_iec.py`.
- Result (run_1223T042227Z): test 1 of 1 pass; `EXTERNAL PASS chip_session.vcd bytes 14 expected 14`. Controls: one expected row changed differs, as it must; one low pulse of DATA removed, at 78 places: 75 read differently and 3 read the same. The 3 are the data-accepted pulses (20.7 us each) of the last byte before ATN is released; the decoder reads only the byte values and does not look at them, and the frozen test's model checks that signal. This limit of the external judge was published with the result (coordinator's note of 13:31 KST).
