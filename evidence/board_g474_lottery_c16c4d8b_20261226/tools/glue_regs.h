// ds1302_glue.cpp 가 쓰는 G474 GPIO·시간 함수 다섯 개의 선언(정의는 g474_ds1302_unit.c, GPIOA 만)
#ifndef LOTTERY5_GLUE_REGS_H
#define LOTTERY5_GLUE_REGS_H
#include <stdint.h>
void glue_pin_mode(uint32_t bit, uint32_t mode);
void glue_pin_od(uint32_t bit, int od);
void glue_bsrr(uint32_t v);
uint32_t glue_idr(void);
void glue_delay_us(uint32_t us);
#endif
