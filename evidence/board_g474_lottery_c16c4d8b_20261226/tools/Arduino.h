// 공개 DS1302 드라이버(arduino-ds1302)를 고치지 않고 G474 에서 돌리려고 주는 Arduino 핀 함수 다섯 개의 선언
#ifndef LOTTERY5_ARDUINO_SHIM_H
#define LOTTERY5_ARDUINO_SHIM_H
#include <stdint.h>
#define HIGH   1
#define LOW    0
#define INPUT  0
#define OUTPUT 1
/* the pins of the driver: 0 = CE, 1 = IO, 2 = SCLK (defined in ds1302_glue.cpp) */
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t value);
int digitalRead(uint8_t pin);
void delayMicroseconds(unsigned int us);
#endif
