# Registration: eight hours with an outside device, again, after the test bench was corrected

Written 2026-12-26 21:39 (KST), before the run. A time stamp (`PREREG_soak.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

The [first run of this kind](../../board_g474_soak_c16c4d8b_20261226/summary.md) failed: `SOAK_JUDGE FAIL rounds finished 10, with a wrong row 2, not finished 0; rows 550, controls 220; 8.29 hours`. Later tests pointed to two causes, both in our test bench and not in the chip (below). They are likely, not proved.

This run repeats the same list for eight hours with new data, to see whether the errors stay away once both causes are removed. At the end of every round one more row measures the voltage of the two wires for about two minutes, so that a round that goes wrong again leaves the voltage of that round behind. That row is recorded only: it is not part of the judged list.

## What was found

- Four of the five wrong rows (three UART rows and one SPI row): most likely the second microcontroller board on the same wires. A separate test on 2026-12-26 (its expectations were time-stamped before it) left the line S3 undriven, as the first run did. While characters ran on S0 and S1, the debug port of that board went from JTAG to SWD mode by itself. After a line reset it disturbed 144 of 7,765 bursts of 32 characters in SWD mode, and none of 7,164 in JTAG mode. The line S0 stood at 0.86 V while the chip sent a 1. A record of an error, made earlier that evening, shows 0.85 V.
- What speaks for a rare event: 5,000,000 characters in each mode, sent without a line reset, showed no error at all. How often the board does this in a long run was not measured. The first run did not record the voltage, so we cannot prove that it happened there.
- The fifth wrong row (`spic_m1_500`, one byte missing in one of 2,000 transfers, none wrong): most likely our own program on the microcontroller. It gave up a transfer when no byte came for 3 ms. The Linux of the FPGA board, which hands the bytes to the chip, paused longer than that in 35 of the 80 rows of this kind (7.3 ms at most). In an emulator the same program, unchanged, loses exactly one byte if a pause of 4.5 ms comes just before the last byte of a transfer, and none if it comes earlier.

## What is different from the first run

- In the 14 rows of each round in which the chip is the SPI controller, the program of the microcontroller is a copy that also writes down each wrong transfer and measures the data line at 2.4 million samples a second (`g474/g474_spic_diag_unit.c`). It counts in the same way as before, but waits longer for a late byte (below). The measurement loads the data line a little: by our calculation from the data sheet it pulls the line down by at most 0.55 V for at most 68 ns.
- After the last row of each round, the row `volt_scope` (the list `plans_run/`): the microcontroller program `g474/g474_uart_scope_unit.c` watches the two wires for one minute while they rest after bursts of characters and for one minute of characters both ways, and keeps the samples around every dip or error. **It is recorded only**: the judges read the list `plans/`, which holds the same rows as the first run and not this one, so it changes no verdict; `judge_units.py`, which has no rule for it and would call it MISSING, never sees it: `run_units.sh` judges each round with its list less the `volt_` rows (`plan_judged.tsv` in the round's folder), and `judge_soak.py` judges with `plans/`. The row takes about 200 s a round, so a round lasts about 53 minutes instead of 50. In the eight hours about 10 rounds start; in the first run it was 10.
- The seeds are new.
- Everything else is byte for byte what it was, 83 files, among them the judge, its rules, the programs of the chip and the bit of the FPGA.

## The bench, changed

The chip, its programs, the list and the judges are those of the first run. What changed is on the other side of the wires:

- The second microcontroller board (NUCLEO-F446RE) stays wired to the same lines. Twice a round, before the first row and right after the SPI rows, the microcontroller is written with `g474/g474_uart_scope3_unit.c` and sends the sequence that puts the debug port of the second board back in JTAG mode (`f446 jtag 10 7`); the port must then leave ten reads of its identity unanswered. The line `F446_SLEEP ... OK` is kept in each round's `RESULT_lines.txt`; if it is not OK, the round stops and counts as a round that did not finish.
- For every program of the microcontroller that does not use the line S3 (all but SPI, which uses it as chip select, and the smart card, which uses it as reset), the debugger makes the pin PA4 of the microcontroller (on S3) an output at low, right after the program is written. It then locks the settings of this pin until the next reset (`s3_lock.cfg`), because the programs release every shared pin when they set themselves up. The pin is read back at the start and again after the last row of the program. The lines `S3_LOW ... START OK` and `S3_LOW ... END OK` are kept; if either is not OK, the round stops.
- In the program for the rows in which the chip is the SPI controller (`g474/g474_spic_diag_unit.c`), one number changed: it now gives up a transfer after 12 ms without a byte, not after 3 ms. A byte that is really missing is still counted, because the transfers are 20 ms apart.
- The voltage row at the end of each round is the one described above.

**How the corrected bench was checked.** Three short lists ran on it before this text was written; none of their numbers is used for a claim. The first (20:26) and the second (20:58) stopped by themselves, because S3 was not held at low: first the debugger's tool could not write the register, then the program of the microcontroller released the pin. That is why the settings of the pin are now written in another way and locked. The third list (21:22) had one row of each of ten programs, and the voltage row. All ten rows were right, the second board was asleep both times, the pin was low and locked at the start and at the end of every program that does not use S3, and the voltage row saw no dip.

## The run

`SOAK_GO=1 bash run_soak.sh`, once. A round is the whole list, 55 settings and 22 controls. Each round has its own seeds, which come from a hash of a fixed text and the number of the round. After eight hours no round starts; the one that runs then is finished.

If a tool fails in a round (the cable, the debugger, the board's network), that round is named and counts for nothing, and the next one starts. After two such rounds in a row the run ends. A run that ended in this way is started again once, and both are kept and told. A wrong count is not a tool failure.

**Both eight-hour runs are told, whatever this one shows.** A pass here does not take back the failure of the first one.

## The rules

```
  1. The last round ends at least eight hours after the start.
  2. The judge of the registered list says PASS for every round that finished: every row right, every control noticed.
  3. At most one round did not finish. A round that did not finish because a tool failed is named, and it counts for nothing.
```

A wrong transfer is put into one of these classes by `classify_spic.py`, from what the microcontroller kept: all bits low or high, only the first byte wrong, shifted by one bit, the data of another transfer, or something else. The voltage of the data line in that transfer is told beside it. The classes do not change the verdict.

## What it cannot show

- An FPGA is not the chip, and the microcontroller and the wires are one example each.
- Every row loads its program anew, so no single program runs for eight hours without a pause.
- A pass will not prove that the two causes were the right ones. In the first run two of ten rounds had errors. If they came by chance at that rate and nothing had been corrected, ten clean rounds would still happen about once in nine runs (0.8 to the power of 10).

## The files

| File | SHA-256 |
|---|---|
| plans/round_01.tsv | `4ebb25539c5c60c73b1eea290be9e8f87f8d21169d533b54f0fed0080d9f5f0e` |
| plans/round_02.tsv | `80c752dbb9f74475ba1d11890b68615ddaa3630de98a69e1b94c96b2d06cd85f` |
| plans/round_03.tsv | `6788eb897dcd4d1aef07a3b741233cd48d59eee532966c6f9e5af3cc4fcb6d17` |
| plans/round_04.tsv | `b95c447800aadacc4d656a71812c56071d2e9153c314dcff322303cbaf50aa00` |
| plans/round_05.tsv | `1fee716cd45649c077e32bf70397283579b558dbdcd437e914450952e4f7c8b6` |
| plans/round_06.tsv | `8bbbf22a0aa1c2358414570e882a5a54019b38beda074a266b5bc5d165d9223f` |
| plans/round_07.tsv | `76731248f9eb76adeec65d995942c234d7ecc5c84c8ddefd08d10f04715843e4` |
| plans/round_08.tsv | `8bc5b5df7da7a920f67a9d38c0b495eed0117fd6cf547c1cfaec81a248af4783` |
| plans/round_09.tsv | `167b871f115de793db80ddbad181964f38e9def1b5e0eaa2009cd0f880716958` |
| plans/round_10.tsv | `1618d32d186da93d2c6da951da13fbdd7091496906fbb4f35457b28cdbbed656` |
| plans/round_11.tsv | `bcbde7bf6533886196dbf6dc9446bcc07469f4d755d1aa672a8ac652c13cb2aa` |
| plans/round_12.tsv | `9dd9aab3b4dc3a6de957aec21976d08a8835b58fd339d90ff5c42e3038939239` |
| plans/round_13.tsv | `138de80d18ba1efc2bbc09777e91b216ae4bb092b5f47adf98c44ff14fe9b65b` |
| plans/round_14.tsv | `9e17b0d6989bbfd2c72e3f6eaf4d6b6ff523eda092ef2f27c4b54c2bd3e92cd3` |
| plans_run/round_01.tsv | `a5503831dd98764ab6e0b95ce785ea973914747158a9877c9abd8562a737b894` |
| plans_run/round_02.tsv | `cbb52d34f0668237a5776627ddce6490f3995bf11ebe9439114c624eb0f05216` |
| plans_run/round_03.tsv | `63af6163531d42123842a375dd4f57de0e17c82a98d4a65cbd5de767bf169da5` |
| plans_run/round_04.tsv | `20fe680eab58da3d23d19ce0e7dc034c1c985e8e02ef5d86ea342b3fff5e7a3b` |
| plans_run/round_05.tsv | `481e4fb206fb0385c24192b28c9dbccc34f8a40ab79812429365890b31893269` |
| plans_run/round_06.tsv | `05c748b2cbba081fe2c7ec399255ef01d5b41b12afe983e0e4bf69e50e797642` |
| plans_run/round_07.tsv | `fe10a5eed8724728bb2de31308e3a769562d022f1ebac285b851fa1090183da9` |
| plans_run/round_08.tsv | `9ba808206d65e4fa9f1e9fe7fa474ef55d079416064800b7d0638fc5758c86ce` |
| plans_run/round_09.tsv | `a04b59b1811b0269d17f7b7345afa18e762e07448e84ef9edf603a4116573fc9` |
| plans_run/round_10.tsv | `560ae5541416abc330ee075bc4d8f284f391990b220717f758fc4172b4992bf2` |
| plans_run/round_11.tsv | `3525e426a93ff0c5ab57623d40173fcb7a9fcfd3229602dbba7002b72894c0a5` |
| plans_run/round_12.tsv | `48b9d4e4752b8ff95c12b991ec2d78c2149de58e5782f54d0964da9251d489f8` |
| plans_run/round_13.tsv | `02f00589953de8d5f4a29c252b9f7ca48b411f4e83ffdd6c1c6053f55e75ac8b` |
| plans_run/round_14.tsv | `c4515202f26ce2d8d0f02b8d535f51defbea49ea4beb504cb926dac2efac6426` |
| run_soak.sh | `7b76d09bd1345191ff2794196eb638b47808411b905f7a02f6c17c61a2eff4df` |
| judge_soak.py | `5d8c9075956862e990fe4d813f94a784070eb6689a54abb3a086508a645756d2` |
| run_units.sh | `c04e2af6b42b9cf721f99b9095545240b6ad690a0cdc8e6f116897e58fcd0d18` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| board/can_board.py | `3e0b67165f3e33def637f42a8dd86cc7231c3a7b010c6416cb7d57464833f31f` |
| board/can_frames.py | `868c711e38f892d052a564dcbbce1c356e00553b8532692056a4ea5109f14f2f` |
| board/card_board.py | `00728ae86cad884986a6f321a9d113a0c21b8cce14899ded74a75b26dfef5128` |
| board/dmx_board.py | `6830153ddb7048c8399acf081833ac6eaa002fccdb2066fd67928ea414611e83` |
| board/i2c_board.py | `b295125319d84abbd9e7b526b861e82cbe24b65648f3cbb8eeab37c322a8d1cc` |
| board/lin_board.py | `52bc8749f0f840d98e880b3d02a02c91dbdc71502b50cdb6e0536ec6478f4cac` |
| board/modbus_board.py | `5c990df342d8795a4fe145e2b70458639216cc23e67a245e88be7a1fada876e3` |
| board/smbt_board.py | `7308995922b16621a3848f8644c9365513bf47056ae2370109eb03cc73ab21c6` |
| board/spi_board.py | `6d06097b4615d148ddb58a4a5b9dbf22687dacac1f4795c46395c72da8607f93` |
| board/spic_board.py | `a031601bbea9ca0a92ca829f9b39486d30bbb3cbbd736d4471b8726bebf43f6a` |
| board/spidpb_board.py | `4d50ad61bccc2853097aedcc8af2a5e8aae2fe1634f5c49e445c3eaa7b796011` |
| board/uart_scope_board.py | `42bad7013104a8c7a3b1702361ad2da43e4d2e7346ff85b432455c1eb1772812` |
| board/units_board.py | `d210791a5efa2fc0a5a6ce3c7cec9151391c7512a4b80737336be69674bb8c8b` |
| chip/can_gen_bug_crc.pe | `00462ab2758511902974ccfaab77356b628671ade35d783d567f760f390b3cd5` |
| chip/can_gen_join.pe | `f384357711cdf239aad23a521807afd54571eff19931c1812a8ef32108a556e0` |
| chip/dmx512_tx_bug_bit.pe | `c3520b303a62f7dd2aafa807e98a49e3aa7229e3854ab0bb0570a3a1492fe94a` |
| chip/i2c_master.pe | `e0ca96d2c544e6e910a0ed2bcc6cc56b4b46a85990e0338808f0ad75ea47dab8` |
| chip/i2c_master_bug_nack.pe | `912738d15575266dad593ef7d64130a79e5078be2e26420b2a3f0cb5585bcc03` |
| chip/iso7816_card.pe | `d5774b7cfd7db78673384e15c51051c5353046b325b31157a2d05fb14f8d6db7` |
| chip/iso7816_card_bug_parity7.pe | `50f7b3281808089327d8c1f09c98658a29e640a38fc4f96ae38cd09b641134b3` |
| chip/lin_9600.pe | `fe85ee78bbd9122023bc862bae09e8fe28bcaaa3908f63f2d07ca1d05d324083` |
| chip/lin_bug_carry.pe | `de7d65437bbb421cf7317718b5b37ed47b0bf0ec8ef54a4ab5223fd7ebb9206a` |
| chip/modbus_115k.pe | `c435258c4607aa7db9df4f710b2db001599a95f60fee40515b08b3f26975ce7b` |
| chip/modbus_bug_par.pe | `ae70675101b2d6b88521659bcfc96dbbba552bffb3aec7bafad96d030260621a` |
| chip/relay2.pe | `b12f906b4529a4a1414bed91f3dbbeac899244c1e6ade8cf0631c9f5f779c86e` |
| chip/relay_p1p0.pe | `25f20a1c0a4f67edc2ec983e300edb9800cd52b06d20dc74c40d0a56db9546d5` |
| chip/smbus_host.pe | `764855c41d5fe764654509ad32149f879098bb80149631646091a1a2d481756d` |
| chip/smbus_host_bug_poly.pe | `19010072a9a1ee1b2f2546bcde697898d085c9611c58773151fbe4ac4e0ffab0` |
| chip/smbus_target_g474.pe | `139a8791955c817967c6275b8008087479a3dcb28680b7dd7e09949ed16bc730` |
| chip/spi_device_mode_g474.pe | `17930dfcd000f766685aff733926e02e014f70d46f47b62c56c72918e8a7b757` |
| chip/spi_device_mode_g474_bug_level.pe | `c3a3652999b1163072a909da42c7fc206c423c74d4fce33a89410d8137ba2cd5` |
| chip/spi_master_gen_g474.pe | `a0b8e293a0b7ad0c4bce00fabdefb45c8062dca88c8c2b2439b157a8c240229d` |
| chip/spi_master_gen_g474_bug_order.pe | `ff2083b7dd6f9304691b3ae1118ad353ec9c0e067d0fedef3955160ff0167e92` |
| chip/su_spi_master_g474.pe | `a348680826385d9ae107e1fe9abbc144472f033160beb789e13c7a5db7223b44` |
| chip/su_spi_slave_g474.pe | `0828a23088a197bf34fce952aa795a9be419ca62b099b6017fc9b15be3b03180` |
| chip/uart_echo.pe | `43e9cbd617ddb74279152132e36cf63f951e5b98b82a9434c9d3886a8770823d` |
| chip/uart_echo_bug_bit.pe | `3a536419e57a153b438ac4d9a72f0f47595dff195258acae7b9c461860f18889` |
| chip/uart_echo_bug_parity.pe | `f77d5078cbf1c1c78b3c7fe888669741260217bb02afa4ccf80cec3a5ea40875` |
| classify_scope.py | `03a690ef76f971c40a77d2566edab3adad0c81508d0983ed53309b049bc15977` |
| classify_spic.py | `bdb6dfe2911c6252e55a841a08f4c514585691db3fec50837fe6df236ef39fd6` |
| g474/build/g474_can_unit_flash.bin | `7ca76965866c197ae3f9659d19b83560bf3003175c13df29d389cda879771ee4` |
| g474/build/g474_card_unit_flash.bin | `eea2d7c332c017711d9edc208e67bea1143c5dcb46e8a677c658875dc98bb617` |
| g474/build/g474_dmx_unit_flash.bin | `2e47fb15261aa164de15f76a76720f31077ef21a0eef91f893d09d8774e055f3` |
| g474/build/g474_i2c_unit_flash.bin | `21369246085dca47c5000ca549bdfc02932e9fd452e518169b15a97497b12b91` |
| g474/build/g474_lin_unit_flash.bin | `5b9dddf8cd228b76ace5c3cfacd63d88ec4724d9baff4a97c379d02b26aebb02` |
| g474/build/g474_modbus_unit_flash.bin | `53dc7a9e55a5fe3220021a516a813805fceb084ee52099df9fa3c6a8cc27dbd0` |
| g474/build/g474_smbt_unit_flash.bin | `4b8c44d9af6edc57a0525e92295b3c4c46ffb51c8335043f5cff34caa03da401` |
| g474/build/g474_spi_unit_flash.bin | `d7e5611094d0a9cc89e8715549b68733c566f75209559f2c83f6c4cbebe3a4f9` |
| g474/build/g474_spic_unit_flash.bin | `e8e8967f708f018e42fc1543f95d4fe7ba47994d59e760daa8410970ec115d6c` |
| g474/build/g474_spicd_unit_flash.bin | `73970974cea6fd0a08bd2a861463802c2f3d566be5345bd169e896b37ca0daf0` |
| g474/build/g474_uart_scope3_unit_flash.bin | `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c` |
| g474/build/g474_uart_scope_unit_flash.bin | `8450b0d7092a9e6046a2b134552b9119912a44a3b79e912aab1b21eae7e55308` |
| g474/build/g474_uart_unit_flash.bin | `8e57be8f10c0c01a891c472aa60c106db927b3729b615d9cdb4a5ccda28c5985` |
| g474/common.h | `96393d9252b2e3d3e3edafb88a0a13174db5d979372666829d83a70e6c919b9e` |
| g474/g474_can_unit.c | `df177fb90c49e57923cd878a61c658c0ce0ae7f9e83338118cd52faa1f1b2922` |
| g474/g474_card_unit.c | `1e5e467b683ca458c07961d5ac82a6afcc4f515b627149bc8dfd4906eced5045` |
| g474/g474_dmx_unit.c | `4b8564419f2e61d754642911c0cfe591f4dbb0a29d452716cabd9277bf352769` |
| g474/g474_i2c_unit.c | `fb22d3d3beedf97fbc61c06486b6cdc7b98fa81941293ea7e18d835bd98fd5eb` |
| g474/g474_lin_unit.c | `fdd31707e01cfc6ea0eb28abfdb0c6c538665d163db36247d561c63fd2dfe6ac` |
| g474/g474_modbus_unit.c | `162c4bd1acfdb0cc643419943c0a6623dc16620b3277a08bb1d28e62e10906c3` |
| g474/g474_smbt_unit.c | `251b149bc3d8547ac3bfb628c70d1eec7dc6dac1f07c1664b09aeb2b0ad141fe` |
| g474/g474_spi_unit.c | `b605294a6d1744fe852c997ff177d0f5557f30c79b38462896604df5e69bb52a` |
| g474/g474_spic_diag_unit.c | `0081f534e5c5e141d8c1f1290709533972c1c17f0a37a878dc524a9164c54d14` |
| g474/g474_spic_unit.c | `7d76038713b91138935d9f3cc1b8bda6c584512a8156a583041e93a39d3d6f36` |
| g474/g474_uart_scope3_unit.c | `fc73ff0d337f151f56801e2c6bb87a26577efe188f3d028218d5005e11662d86` |
| g474/g474_uart_scope_unit.c | `0114117181ac2fab0bbe43822e297d5700ee39ff090d3db91cb16e00386efc6e` |
| g474/g474_uart_unit.c | `d5b7d952df1683350aa60e406a8dfceaa9adbd5e661ee730051df27fa8bdfcd0` |
| g474/startup_flash.c | `b73ef977496bc0dbd38e5935c95a5610eb322a2029ae02c3ea894702dddfd55c` |
| images_can.json | `ac31c75ce25746f260272ccbaa8f3c31604c728ea0faf41c4146163d6e9ce89d` |
| images_card.json | `518178695edb70020993cfe2237084a99ecd58f0514ee70ddc0ebb2b516cf090` |
| images_dmx.json | `dc923044a010fd52b3a3c99a56ca017beb7ea08d063f6eb478a2475c8ed00ea7` |
| images_i2c.json | `7bfc3f8ee1508f39b79e03fcc17a71d6e556e3445dcae7cc312e98c8cab61978` |
| images_lin.json | `512f3e7fa67c88b5b94488589fb0f6b719d53329c448fd91645958aeb28b01e3` |
| images_modbus.json | `d40c57351c442e5a3004174467b58fa368f414e5f10efb821c56c68d1f43da7d` |
| images_smbt.json | `b2f3d0a8670888e20acc25622200bff3abae985be161b41deb773eb36f24063e` |
| images_spi.json | `94e4f814c30375b00ba613ff661c95b91cc8e5615b3b11c69abc505729e8621e` |
| images_spic.json | `ea07387ad9fc707f99be2768fd1360f5ae5b4a47a47a3bc605ea1b6832385b56` |
| images_spidpb.json | `7a41ef026cacbb6c51365927b21c3ffa284b73f9d3c6c762651b74bbbfabca1a` |
| images_uart.json | `5fbe5a4be99aeee4fdf9b21bf741a554497471e40ccbd058b5a4edcb74e1137d` |
| judge_units.py | `39015cc6bdd4ecaaafbd47628895200137b392d615a50e6e8786e39425b9bd76` |
| pc/can_pc.py | `3c20bd3eaf434af242b5c6166c415d8e82cee6424017a76883544d6ae7344daf` |
| pc/card_pc.py | `aeebf2f35c1af62b66337bf49245530e5f221b970e56da5b3e0d28afdb69299f` |
| pc/dmx_pc.py | `30670091923948dec1b919c48499935433da0014e022e2011bb12785f8a50da5` |
| pc/i2c_pc.py | `f9bae4e22ce781f2b756a802b98e0bd486449aa28ca7605eb5e51b2103d9ab64` |
| pc/lin_pc.py | `d6a24cb7750f779f9b16a723e01296f3cf6e6f4372eabf019482193068b091c3` |
| pc/modbus_pc.py | `51c4c9a4dacbe8ad9183cd8eaa796caa10c83ff853217a43ae815aafdaac4f77` |
| pc/smbt_pc.py | `9b50ef3b4963b4f9636485ad00d7a8bd1361ed886235cf511fdd6f53fa3c0f86` |
| pc/spi_pc.py | `54f1836995d6f57fcdb6aa6838989005fc58e75bec65de336ca6a40dfa404321` |
| pc/spic_diag_pc.py | `be962507ef2aaa037e23e4341c29fc80a3541fa338f1c47d0f0adbd6c400f697` |
| pc/spic_pc.py | `85442fb31b63b5e46ef7b98cbf0919195e37276f0525e3fdec1ea5e02eb239d3` |
| pc/spidpb_pc.py | `3bb389f23fe3a7be124dc292ceec7578a3a4077e2a9d34b5ca92483148221ab4` |
| pc/uart_scope_pc2.py | `9ed1c17c63cbfb92cb8d438ed53501247ad55d6315f894e6c1c3b8dafc5fafe6` |
| pc/units_pc.py | `b3f5368141d2799f8ff95f5212cc5587ab27e9ecbb5ef37fba06a3d2e444e82d` |
| s3_lock.cfg | `4ad8b8489279b5fbe414fdfe1a09fba827296a1c4fbc5cc82e3e3e8aeb35e7a2` |
