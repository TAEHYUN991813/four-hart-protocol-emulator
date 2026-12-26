# Registration: eight hours with an outside device

Written 2026-12-26 11:16 (KST), before the run. A time stamp (`PREREG_soak.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

An earlier eight-hour run of the submitted version had no outside device connected. Here the chip works for eight hours with a microcontroller of another maker, an STM32G474, whose hardware units look for errors. Does everything that was right once stay right?

The list is the one of the [registered test](../../board_g474_units_c16c4d8b_20261226/summary.md) before it: 55 settings and 22 controls. The programs of the chip, of the board and of the microcontroller and the wires are the same. The data are new, and one rule of the judge is corrected.

## The rule that was wrong

The registered test ended with `UNITS_JUDGE FAIL rows=55 controls=22 pass=76 fail=1 missing=0`. Every setting was right. The row that failed is the control `ctl_smb_poly`, and the mistake was ours: in this control the chip makes the packet error code of each SMBus message with a wrong polynomial, and our rule wanted every one of these codes to be refused. But the code has only 8 bits, so in about one message of 256 it is the right one by chance. In that run this happened in two of the 40 messages that the chip wrote, `84 30 04 d1 6b 08 ba` and `84 10 d8`: both polynomials give the same code for them. The microcontroller took these two and refused the other 38, as it should.

The rule is corrected here, before this run. The judge now finds from the seed which codes are right by chance (`smb_chance` in `judge_units.py`), and wants exactly these messages to be taken and all the others to be refused, at both sides. Nothing else in the judge is changed. With the corrected rule the recorded data of the registered test give `UNITS_JUDGE PASS rows=55 controls=22 pass=77 fail=0 missing=0`. Its own verdict stays FAIL and is told as such.

## The run

`SOAK_GO=1 bash run_soak.sh`, once. A round is the whole list. Each round has its own seeds, which come from a hash of a fixed text and the number of the round. After eight hours no round starts; the one that runs then is finished. Between two rounds the runner checks the pins of the board, writes back the program that was in the microcontroller before, and loads the bit of the chip again.

If a tool fails in a round (the cable, the debugger, the board's network), that round is named and counts for nothing, and the next one starts. After two such rounds in a row the run ends. A run that ended in this way is started again once, and both are kept and told. A wrong count is not a tool failure.

## The rules

```
  1. The last round ends at least eight hours after the start.
  2. The judge of the registered list says PASS for every round that finished: every row right, every control noticed.
  3. At most one round did not finish. A round that did not finish because a tool failed is named, and it counts for nothing.
```

## What it cannot show

- An FPGA is not the chip, and the microcontroller and the wires are one example each.
- Every row loads its program anew, so no single program runs for eight hours without a pause.

## The files

| File | SHA-256 |
|---|---|
| plans/round_01.tsv | `0f655592b2708e28320bdded04699d654fe3867afcb9791e346d8649d4c4cefe` |
| plans/round_02.tsv | `5f4d86d5b0c0bdbd4c8097f0ae83048248055687913d9b45ea9495804b741d06` |
| plans/round_03.tsv | `6daf5105f66a56a684373def2b4f82aed960d324e484a30535b9a702af95697f` |
| plans/round_04.tsv | `00ce9ef97c7d2bfce79ec584039cb48c72108f7e217a25b4bcc8a091554c38fb` |
| plans/round_05.tsv | `02ecb5f554836a73a0112ee1332753cfb184dc85a8e8493c571ad97c9fd7786d` |
| plans/round_06.tsv | `96f81d4a767a3faed565f5ef3472061ca53648b7ace80be59d58406aadcfa4df` |
| plans/round_07.tsv | `144fdf7cc4fd0ca73bfd39500763ae83edb21a9b61378a71d1727cee88d51f39` |
| plans/round_08.tsv | `a5748bfcec32a2f266ee5050b8140944d2277a5b34c6c08f70de4970ed0dcba1` |
| plans/round_09.tsv | `dda403c0b3629c0ea470d42c56c06b22385e15ae10ae58f00fc3ee3b270b72b0` |
| plans/round_10.tsv | `2fc25fcc86eca0bc897bcd2a20421186e019aadc2a2e5e5ad132eb871be62d88` |
| plans/round_11.tsv | `c065f5d266024139cc40b5aa9c84eed727dd144d102e49f5249f2fa9c821b6db` |
| plans/round_12.tsv | `7462d8ab441ffe2919e8202d4e49531a4967f06883582e20a5cc97c251d71a1b` |
| plans/round_13.tsv | `3d0e01b3871e31b7f1e28a0c83fa191bf660b75fa9eef7f576e1294fd459a86b` |
| plans/round_14.tsv | `46176a33df5a834143b871e5f8e04ad97a5735c635654793ea0eb623413bab4c` |
| run_soak.sh | `3a43c7e5a8e34c943b53ed96465e18517300c7e4bdd9ec92b3d4a95d30455e74` |
| judge_soak.py | `5d8c9075956862e990fe4d813f94a784070eb6689a54abb3a086508a645756d2` |
| run_units.sh | `d428d7d1a48127c32c077518162ba15e2bc56d6cedad9d56984d0070db40ea0f` |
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
| g474/build/g474_can_unit_flash.bin | `7ca76965866c197ae3f9659d19b83560bf3003175c13df29d389cda879771ee4` |
| g474/build/g474_card_unit_flash.bin | `eea2d7c332c017711d9edc208e67bea1143c5dcb46e8a677c658875dc98bb617` |
| g474/build/g474_dmx_unit_flash.bin | `2e47fb15261aa164de15f76a76720f31077ef21a0eef91f893d09d8774e055f3` |
| g474/build/g474_i2c_unit_flash.bin | `21369246085dca47c5000ca549bdfc02932e9fd452e518169b15a97497b12b91` |
| g474/build/g474_lin_unit_flash.bin | `5b9dddf8cd228b76ace5c3cfacd63d88ec4724d9baff4a97c379d02b26aebb02` |
| g474/build/g474_modbus_unit_flash.bin | `53dc7a9e55a5fe3220021a516a813805fceb084ee52099df9fa3c6a8cc27dbd0` |
| g474/build/g474_smbt_unit_flash.bin | `4b8c44d9af6edc57a0525e92295b3c4c46ffb51c8335043f5cff34caa03da401` |
| g474/build/g474_spi_unit_flash.bin | `d7e5611094d0a9cc89e8715549b68733c566f75209559f2c83f6c4cbebe3a4f9` |
| g474/build/g474_spic_unit_flash.bin | `e8e8967f708f018e42fc1543f95d4fe7ba47994d59e760daa8410970ec115d6c` |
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
| g474/g474_spic_unit.c | `7d76038713b91138935d9f3cc1b8bda6c584512a8156a583041e93a39d3d6f36` |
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
| pc/spic_pc.py | `85442fb31b63b5e46ef7b98cbf0919195e37276f0525e3fdec1ea5e02eb239d3` |
| pc/spidpb_pc.py | `3bb389f23fe3a7be124dc292ceec7578a3a4077e2a9d34b5ca92483148221ab4` |
| pc/units_pc.py | `b3f5368141d2799f8ff95f5212cc5587ab27e9ecbb5ef37fba06a3d2e444e82d` |
