# G474 firmware checked by running the binary (2026-11-23)

The simulations judge the chip RTL against Python models of the G474. Those models are written beside the G474 firmware, not from it, so a bug of the firmware is not in them: board run 1 of `g474_spidev` had CS inverted in `main_spidev.c`, and the simulation passed.

`fw_emu.py` runs the `.bin` itself with unicorn 2.1.4 (Cortex-M4, Thumb) and small models of the peripherals after RM0440: RCC ready bits, GPIOA (MODER, PUPDR, AFRL, BSRR, IDR), EXTI PR1, LPUART1, SPI1 (master and slave, with the slave's 4-byte TX FIFO level FTLVL), the CRC unit, an I2C2 target that plays a recorded bus transaction (`I2CTarget`) and USART1 in FIFO mode (`Usart`). Every SPI1 data write records the level and mode of PA4 at that moment. `check_fw.py` checks:

| Kind | Binary | Checks | Result |
|---|---|---|---|
| spidev | `../g474_spidev/g474_spidev.bin` (6128ac0b) | PA5..PA7 AF5, PA4 output; master, CPOL 0, CPHA 0, MSB first; CS low at every byte except the SD card's 80 clocks | PASS (9857 bytes) |
| mw | `../g474_mw/g474_mw.bin` (63278702) | the same pins; BR 7; PA6 pull-up; CS high at every byte; PA4 low before it is an output and low between steps; bytes equal the steps | PASS (49 bytes) |
| inject | `../g474_inject/g474_inject.bin` (15b09c92) | PA4..PA7 AF5; slave, SSM 0, mode 0, 8 bit; EXTI line 5 rising; CRC unit 07h, 8 bit, initial 0; the predicted frames played in give the predicted frame lines and status bytes | PASS |
| i2c | `../g474_i2c/g474_i2c.bin` (0d11642e) | PA8, PA9 AF4 open drain without pull, PA10 analog; I2C2 clock; own address 42h; SBC, PECEN, PE, NOSTRETCH 0; the predicted bus record played in: the ACK the settings give to every written byte (the PEC compared by the model's hardware PEC) and every byte sent must be the recorded ones, and the transaction lines must match | PASS (7 steps, 8 transactions) |
| uart | `../g474_uart/g474_uart.bin` (254bcf21) | PA9, PA10 AF7, PA8 analog; USART1 clock; per format SWAP, STOP, BRR, M (data plus parity), PCE, PS, FIFOEN, TE, RE, UE; the chip's characters played into RDR as whole words give the masked values with no flag, and the TDR bytes are the predicted ones | PASS (7 formats) |
| smg | `../g474_smg/g474_smg.bin` (641c718c) | after each `M<d>`: slave, SSM 0, CPHA, CPOL, LSBFIRST of mode d; PA4..PA7 AF5; EXTI line 5 both edges; the predicted frame played in (SCK at CPOL, 128 edges) gives the predicted frame line, and the MISO bytes loaded are the chip's predicted reply | PASS |

Controls:

- The bin of board run 1 of `g474_spidev` (`cfdb2302`, from commit `efcfa1b`): FAIL, CS high at 9847 bytes.
- Copies of the sources changed by one line, built and checked (in the scratch folder, not kept):
  - mw with CS inverted, with CPHA 1, with a pull-down on PA6;
  - inject with CPHA 1, with CRC polynomial 31h, with SSM 1, with LEN 5;
  - smg with CPHA and CPOL swapped, with LSBFIRST left out, with SSM 1, with the falling-edge EXTI left out.
  - i2c without PECEN, without SBC, with own address 43h, with the write's PECBYTE left out, with push-pull pins;
  - uart without SWAP, with the data mask left out, with AF1 in place of AF7.
- The i2c check first stopped at step 2 with the bin `a4dccf01`: the firmware cleared its 20 ms idle count only on a BUSY-only status read, which the model, moving one bus event per status read, never shows. Real hardware shows BUSY for a whole byte time, but the firmware now also clears the count at every STOP (`0d11642e`), so neither depends on that.
  - Every one FAILs.

What this cannot catch: the peripheral models are written from RM0440 by the same author, so a misreading of the manual would be in both; the timing of the peripherals (the emulator has no clock); and the board wiring.

Run with a Python that has `unicorn` (on this machine `99_KEPT_20261122/venv_emu`):

    python check_fw.py spidev ../g474_spidev/g474_spidev.bin
    python check_fw.py mw ../g474_mw/g474_mw.bin ../g474_mw/mw_seq.json
    python check_fw.py inject ../g474_inject/g474_inject.bin ../g474_inject/inject_prediction_20261123.json
    python check_fw.py smg ../g474_smg/g474_smg.bin ../g474_smg/smg_prediction_20261123.json
    python check_fw.py i2c ../g474_i2c/g474_i2c.bin ../g474_i2c/i2c_prediction_20261123.json
    python check_fw.py uart ../g474_uart/g474_uart.bin ../g474_uart/uart_cases.json ../g474_uart/uart_prediction_20261123.json
