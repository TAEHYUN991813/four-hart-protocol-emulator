# Bounds the documents state, asserted by their tests (v4, src/ 8c316b21)

Ten tests did not assert a bound that a document states as a limit of the chip (nine printed it, the SpaceWire test did not measure it); they now assert it. Each changed test ran once, apart from the 189-run regression (which used the test files of a637e2c4), on a copy of the v4 tree with the changed file: the SPI device test on 2026-12-23 18:52, the other nine from 19:3x to 20:01, one test function each (`COCOTB_TEST_FILTER`; the other tests of the module are skipped by the filter, `summary.tsv`).

| Test | Document | Asserted now | Value of this run |
|---|---|---|---|
| `test_spi_device_mode_mosi_hold` | docs/spi.md | MOSI hold 6 clocks works, 4 does not, every mode | 6 True, 4 False in all four modes |
| `test_mdio_phy_speed` | docs/mdio.md | MDC 3.57 MHz passes, 4.17 MHz fails; hold 80 ns passes, 70 ns fails | as stated |
| `test_can_gen_rates` | docs/can.md | 1 Mbit/s fails both ways | TX FAIL, RX FAIL |
| `test_w25q_quad_mode3_speed` | docs/w25q_quad.md | right up to 1.25 MHz, wrong at 1.39 MHz | as stated |
| `test_fram_mode3_speed` | docs/eeprom256_fram.md | 1.25 MHz right, 1.39 MHz wrong | as stated |
| `test_i2c_target_speed_and_stretch` | docs/i2c.md | without stretching, half period 900 ns is the fastest (800 ns fails) | 900 ns |
| `test_spi_master_miso_delay` | docs/spi.md | MISO may change up to 7 clocks at HALF 4 and 19 at HALF 10 | 7, 19 |
| `test_tap_loopback` | docs/jtag_tap.md | HALF 5 and 4 fail | both fail |
| `test_pic_target_session` | docs/picicsp.md | read data at most 20 clocks after an ICSPCLK rise | 20 |
| `test_spw_pb_rx_rate` | docs/spacewire.md | the receive FIFO at most 8 entries for a node that keeps the credit rules at 25 Mbit/s (a FIFO watch added to that case) | 8 (2 at 12.5 Mbit/s) |

Machines: taehyun and linux-mini, Icarus Verilog 11.0, cocotb 2.0.1, nice 19. `first_attempt/test_i2c_taehyun_no_spec.log` is a first try whose copy of the tree lacked `spec/`: the module stopped at import, no test ran.
