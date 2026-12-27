/* STM32G474RE flash image: 512 KB flash at 0x08000000, 96 KB SRAM1 + SRAM2 at 0x20000000, 32 KB CCM SRAM at 0x10000000. The vectors and
   the start code (.boot) stay in the flash. The program itself runs from the CCM SRAM, which has no wait states (RM0440 2.4 and 3.3), and
   its constants lie in SRAM1, so that reading them does not disturb the fetch of the code. startup.c copies both before main. */
MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 512K  CCM (rwx) : ORIGIN = 0x10000000, LENGTH = 32K  RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 96K }
_estack = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
  .isr_vector : { KEEP(*(.isr_vector)) *(.boot*) } > FLASH
  .fast : ALIGN(8) { _sfast = .; *(.text*) . = ALIGN(8); _efast = .; } > CCM AT > FLASH
  _sifast = LOADADDR(.fast);
  .data : ALIGN(8) { _sdata = .; *(.rodata*) *(.data*) . = ALIGN(8); _edata = .; } > RAM AT > FLASH
  _sidata = LOADADDR(.data);
  .bss (NOLOAD) : { _sbss = .; *(.bss*) *(COMMON) _ebss = .; } > RAM
  /DISCARD/ : { *(.note*) *(.comment) *(.ARM.attributes) }
}
