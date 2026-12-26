# A host that pauses between the bytes of a block (simulation)

Made on 2026-12-26, after the registered run, with the program of the chip that ran there ([`sd_card0.pe`](../tools/board/fw/sd_card0.pe)) and a model of the host that follows Zephyr's driver line by line. The host of the board run reads each block with DMA, in one piece. The model here waits after each byte, as a host without DMA may do. Each run mounts the card, prints a file and reads 60 blocks.

| SPI clock | Pause after each byte | Range that the card found | Range of a host without pauses | Blocks read again | Blocks of the 60 that reached the reader with wrong data |
|---|---:|---|---|---:|---:|
| 0.664 MHz | 100 ns | -36 to 28 | -40.45 to 31.30 | 6 | 0 |
| 0.664 MHz | 160 ns | -31 to 30 | -40.45 to 31.30 | 6 | 0 |
| 0.664 MHz | 300 ns | -20 to 30 | -40.45 to 31.30 | 6 | 0 |
| 0.664 MHz | 500 ns | -10 to 30 | -40.45 to 31.30 | 6 | 0 |
| 0.664 MHz | 700 ns | 0 to 30 | -40.45 to 31.30 | 6 | 0 |
| 1.328 MHz | 100 ns | -16 to 10 | -21.62 to 12.47 | 8 | 0 |
| 1.328 MHz | 160 ns | -13 to 11 | -21.62 to 12.47 | 6 | 0 |
| 1.328 MHz | 300 ns | -1 to 11 | -21.62 to 12.47 | 6 | 0 |
| 1.328 MHz | 500 ns | none | -21.62 to 12.47 | 2 | 0 |
| 1.328 MHz | 700 ns | none | -21.62 to 12.47 | 2 | 0 |
| 2.656 MHz | 100 ns | -7 to -2 | -12.21 to 3.06 | 16 | 4 |
| 2.656 MHz | 160 ns | -3 to 0 | -12.21 to 3.06 | 6 | 0 |
| 2.656 MHz | 300 ns | none | -12.21 to 3.06 | 2 | 0 |
| 2.656 MHz | 500 ns | none | -12.21 to 3.06 | 2 | 0 |
| 2.656 MHz | 700 ns | none | -12.21 to 3.06 | 2 | 0 |

Ranges are chip clocks of 20 ns from the falling clock edge. The launcher counts bits of one length, so with pauses the range comes out too narrow, and with long ones the card says that there is none and answers in the ordinary way.

**The four wrong blocks.** At 2.656 MHz with pauses of 100 ns the bits of some blocks slipped so far that the chip was still sending when the stop command came, and did not answer it. The driver then sends the stop command once more. When that one is answered, the driver returns success, although the check sum of the block was wrong. So four blocks reached the reader with wrong data and without an error.

`log/` has the output of each run, `list.txt` the settings.
