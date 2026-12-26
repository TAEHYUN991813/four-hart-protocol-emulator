# The waveform of the invented protocol inv_cd in the README

`docs/fig/wave_inv_cd.png` shows the first request frame of the frozen test `example_1` of `heldout/invented/inv_cd/tests/test_inv_cd.py`, run on the RTL in `src/` with the firmware `heldout/invented/inv_cd/inv_cd.pe` (Icarus Verilog 11.0, cocotb 2.0.1). `heldout/invented/example/make_example.py` ran the test unchanged with a recorder of the wires beside it, decoded HDR and LEN from the levels of DATA at the falls of CLK, compared them with the command of the test and drew the figure only after that comparison passed.

- `src/` tree `8c316b21`, firmware SHA-256 `464e4e5aed7aaaf4`, test `example_1` passed.
- `record.tsv`: every change of P0 (CLK) and P1 (DATA) in the whole test, time in ps; per wire the level, the chip's enable and output, the test's enable and output.
- `check.txt`: the comparison. The command was `01 5A 02 48 69`; the wires carried HDR 0x5A and LEN 0x02 with the right parity bits, HDR bit 7 = 0. In the drawn span only the chip drove CLK, and DATA was driven low by the chip or released.
- Times in the run: CLK low 1240 ns, fall to fall 2480 ns, DATA set 640 ns before each fall (the text asks for 1250, 2500 and 625 ns, each +/- 100 ns).

Again: `python3 heldout/invented/example/make_example.py . out --mode chip` (needs cocotb 2.0.1, Icarus Verilog and draw.io).
