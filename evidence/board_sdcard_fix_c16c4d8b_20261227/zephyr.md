# The host: Zephyr

The microcontroller ran Zephyr v4.5.1 (`https://github.com/zephyrproject-rtos/zephyr`, commit `4e66dbffab0d56bca34990519c5d1cdcc98dcf36`, license Apache-2.0): its SD driver over SPI (`drivers/sdhc/sdhc_spi.c`), its FAT file system and its file system shell. No source file of Zephyr was changed, and the source is not copied here.

| Images | What is ours |
|---|---|
| `tools/host/images/max_*` (rows `dma_*`) | the images of the first registration: `tools/host/sdslot.overlay` and `tools/host/sdslot.conf` choose the pins and the clock |
| `tools/board_next/host_nodma/images/nodma_*` | the same, and `tools/board_next/host_nodma/nodma.conf`: one more line, the DMA of the SPI driver off |
| `tools/board_next/host_nodma/images/paced_*` | the image of the row `dma_2656_*`, and `tools/board_next/host_nodma/paced.overlay`: in the devicetree the transmit channel is asked by timer 6 (DMA request 8) instead of by SPI1 (11); the shell commands `devmem` of the plan set timer 6. This host is not called an unchanged Zephyr: its DMA request number and the timer are ours |

`tools/host/build.sh` and `tools/board_next/host_nodma/build.sh` build the images again from the shell sample `zephyr/samples/subsys/shell/fs` for the board `nucleo_g474re`; the two `SHA256SUMS` have the sums of our build.

| Image | SHA-256 | In this folder |
|---|---|---|
| `board_next/host_nodma/images/nodma_1400000/zephyr.bin` | `23a0c6a3d9ffe04274abc1798197d914e3ee33e078eee17cddfb0772c4976f18` | `tools/board_next/host_nodma/images/nodma_1400000/zephyr.bin` |
| `board_next/host_nodma/images/nodma_2700000/zephyr.bin` | `effa10710cc7d340f75f00dfe161cc8626d112d12eeea4402ee20fa1ba21c7cb` | `tools/board_next/host_nodma/images/nodma_2700000/zephyr.bin` |
| `board_next/host_nodma/images/nodma_700000/zephyr.bin` | `ccc7140c199494275e51c21c3c7f00a6e227cc4c0ce0818cd1160ed32d9286c0` | `tools/board_next/host_nodma/images/nodma_700000/zephyr.bin` |
| `board_next/host_nodma/images/paced_2700000/zephyr.bin` | `ad47c0b0249372a31c69b31c90db15661534373a1f65c313d6434e3887ecb3fc` | `tools/board_next/host_nodma/images/paced_2700000/zephyr.bin` |
| `host/images/max_1400000/zephyr.bin` | `6a0b2eed2a61527e9d05a6ffa5aedb6d817b10f51589172f127eca0777ecf4cd` | `tools/host/images/max_1400000/zephyr.bin` |
| `host/images/max_2700000/zephyr.bin` | `50abbd57606a7d6422eb1ebcfa6c6fcc6e4d2ebb0b74a6889fa5c2b11647f329` | `tools/host/images/max_2700000/zephyr.bin` |
| `host/images/max_700000/zephyr.bin` | `24a011ed32045d6d13fef1cef679c21322e652343a8634a5180b8cc90a16feab` | `tools/host/images/max_700000/zephyr.bin` |
