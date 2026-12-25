#!/usr/bin/env python3
# 보드 map 래퍼의 핀 층 preset(PADS[23:20])을 PE_PRESET 으로 고르고, 뒤의 패드 쓰기에서도 그 비트를 지키는 open_chip(RTL_REV 0x0D 판 시연용)
"""open_chip for the demonstration maps (fpga/zcu104_demo/maps/), run on the ZCU104 next to pe_demo.py.

The map top (maps/*/rtl/zcu104_demo_top.v) takes its pin layer preset from PADS[23:20]. pe_demo.py
stays the board evidence script of the chips up to RTL_REV 0x0A and does not write those bits; its
pad writes keep only the loop, SPI and SPI device bits. Here DemoPins keeps PADS[23:20] in the same
writes, and open_chip writes the preset from the environment before the chip comes out of reset:

    sudo env PE_PRESET=<n> python3 pe_demo_pb.py ...      (pe_demo_pb.py imports open_chip from here)
    from pe_demo_preset import open_chip                   (other runs)

Without PE_PRESET the preset bits are left as they are (0 after the bit is loaded: the demo layer).
"""
import os

from pe_demo import (DemoChip, DemoPins, ID_VALUE, Mmio, PADS_LOOP, PADS_SPI, PADS_SPIS,
                     R_ID, R_PADS)

PADS_PRESET = 0xF00000  # PADS[23:20]: pin layer preset of the map top (wire preset = pads[23:20])


class PresetPins(DemoPins):
    """DemoPins whose pad writes keep the preset bits."""

    def uio_drive(self, oe, value):
        keep = self.io.rd(R_PADS) & (PADS_LOOP | PADS_SPI | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, keep | ((oe & 0xFF) << 8) | (value & 0xFF))

    def loop(self, on):
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_SPI | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_LOOP if on else 0))
        self.UIO_MASK = 0xFF if on else 0x03

    def spi_out(self, on):
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_LOOP | PADS_SPIS | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_SPI if on else 0))

    def spi_slave(self, on):
        v = self.io.rd(R_PADS) & (0xFFFF | PADS_LOOP | PADS_SPI | PADS_PRESET)
        self.io.wr(R_PADS, v | (PADS_SPIS if on else 0))

    def preset(self, n):
        """Pin layer preset of the map top (0 = the demo layer)."""
        v = self.io.rd(R_PADS) & ~PADS_PRESET
        self.io.wr(R_PADS, v | ((n & 0xF) << 20))


def open_chip(release=True):
    io = Mmio()
    ident = io.rd(R_ID)
    if ident != ID_VALUE:
        raise SystemExit("AXI ID 0x%08X, want 0x%08X: is the demo bit loaded?" % (ident, ID_VALUE))
    pins = PresetPins(io)
    if os.environ.get("PE_PRESET"):  # choose the pin layer before the chip leaves reset
        pins.preset(int(os.environ["PE_PRESET"]))
    chip = DemoChip(pins)
    if release:
        chip.hard_reset(50)
    return chip
