/* STM32G474RE 의 플래시에서 도는 프로그램의 메모리 배치(링커 스크립트) */
/* STM32G474RE flash image (board_known_answer_zone g474_ka/g474.ld, copied): 512 KB flash at 0x08000000, 96 KB SRAM1 + SRAM2 at 0x20000000 */
MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 512K  RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 96K }
_estack = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS {
  .isr_vector : { KEEP(*(.isr_vector)) } > FLASH
  .text : { *(.text*) *(.rodata*) } > FLASH
  _sidata = LOADADDR(.data);
  .data : { _sdata = .; *(.data*) _edata = .; } > RAM AT > FLASH
  .bss (NOLOAD) : { _sbss = .; *(.bss*) *(COMMON) _ebss = .; } > RAM
  /DISCARD/ : { *(.note*) *(.comment) *(.ARM.attributes) }
}
