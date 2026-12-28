# Figure sources

The figures of `docs/fig/` and `docs/board/` are drawn by hand in draw.io; their sources are the `.drawio` files of this folder and of [`docs/board/src/`](../../board/src). One PNG is exported with

    drawio -x -f png -s 2 -b 12 -o <png> <drawio>

(for example `drawio -x -f png -s 2 -b 12 -o docs/fig/chip1_flow.png docs/fig/src/chip1_flow.drawio`). Most figures carry no number of the evidence; where one does, the same number stands in the text beside it, with its record. `fig17_die.drawio` is the final layout itself: the script [`die/die_map.py`](die/die_map.py) reads the placement (DEF) and the netlist of a layout run and writes the table [`die/die_flops.tsv`](die/die_flops.tsv), one row for each flip-flop with its place and its block, and the picture; the labels are drawn on it in draw.io. The files read were those of the official run 51475500121 (artifact `GDS_logs`); the local run placed all 45,442 logic cells at the same places. The other exceptions are `fig_known_answer.drawio` and `fig_two_sealed_runs.drawio`: their bars are the data of two board runs. [`tools/known_answer_fig.py`](../../../tools/known_answer_fig.py) draws them from the raw logs in `evidence/`, and with `--check` it compares the files here with a new drawing.

## The waveforms

The lines of the ten protocol waveforms (`docs/fig/wave_*.png`) are recorded pins, not sketches; the names, the bit values and the arrows are added by hand in draw.io. Each table in [`waves/`](waves) holds every change of the pins in the span that its figure draws. In seven of them the inputs of a simulated test were played into the submitted circuit on an FPGA board and all eight pins were recorded at every clock ([how](../../../evidence/board_v4_8ead8296_20261223/summary.md)); the other three are the pins of a simulation.

| Figure | Where the pins were recorded | Data |
|---|---|---|
| UART, and the sending half alone (`wave_uart_send`) | FPGA, row `126_uart` | [wave_uart.tsv](waves/wave_uart.tsv) |
| SPI device | FPGA, row `111_spi_device` | [wave_spi.tsv](waves/wave_spi.tsv) |
| I2C target | FPGA, row `036_i2c_target` | [wave_i2c.tsv](waves/wave_i2c.tsv) |
| CAN | FPGA, row `007_can` | [wave_can.tsv](waves/wave_can.tsv) |
| JTAG | FPGA, row `055_jtag_idcode` | [wave_jtag.tsv](waves/wave_jtag.tsv) |
| SWD target | FPGA, row `121_swd_target` | [wave_swd.tsv](waves/wave_swd.tsv) |
| PS/2 host | FPGA, row `084_ps2_host` | [wave_ps2.tsv](waves/wave_ps2.tsv) |
| USB full speed | simulation, `test_usb_fs_turn_pb` in `test/test_usb_fs.py` | [wave_usb.tsv](waves/wave_usb.tsv) |
| 10BASE-T | simulation, `test/test_eth_pb.py` | [wave_eth.tsv](waves/wave_eth.tsv) |
| inv_cd (invented) | simulation, `example_1` of `heldout/invented/inv_cd/tests/test_inv_cd.py`; names and bits drawn by `heldout/invented/example/make_example.py` | [wave_inv_cd.tsv](waves/wave_inv_cd.tsv) |
