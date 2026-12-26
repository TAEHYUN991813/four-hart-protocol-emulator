# The host: Zephyr, unchanged

The microcontroller ran Zephyr v4.5.1 (`https://github.com/zephyrproject-rtos/zephyr`, commit `4e66dbffab0d56bca34990519c5d1cdcc98dcf36`, license Apache-2.0): its SD driver over SPI (`drivers/sdhc/sdhc_spi.c`), its FAT file system and its file system shell, not one line changed. The source of Zephyr is not copied here.

Ours are two files that choose the pins and the clock: `tools/host/sdslot.overlay` and `tools/host/sdslot.conf`. `tools/host/build.sh` builds the images again from the shell sample `zephyr/samples/subsys/shell/fs` for the board `nucleo_g474re`; `tools/host/images/SHA256SUMS` has the sums of our build.

| Image | SHA-256 | In this folder |
|---|---|---|
| `host/images/max_1400000/zephyr.bin` | `6a0b2eed2a61527e9d05a6ffa5aedb6d817b10f51589172f127eca0777ecf4cd` | `tools/host/images/max_1400000/zephyr.bin` |
| `host/images/max_2700000/zephyr.bin` | `50abbd57606a7d6422eb1ebcfa6c6fcc6e4d2ebb0b74a6889fa5c2b11647f329` | `tools/host/images/max_2700000/zephyr.bin` |
| `host/images/max_700000/zephyr.bin` | `24a011ed32045d6d13fef1cef679c21322e652343a8634a5180b8cc90a16feab` | `tools/host/images/max_700000/zephyr.bin` |
