// 공개 DS1302 드라이버(arduino-ds1302, 고치지 않음)에 G474 핀 함수(pinMode, digitalWrite, digitalRead, delayMicroseconds)를 주고 g474_ds1302_unit.c 가 부르는 C 함수로 감싸는 연결 코드
/*
 * Pins of the driver (DS1302(ce, io, sclk) below): 0 = CE on PA15 (S2 = chip P2), 1 = I/O on PA7 (S0 = chip P0, the only line of
 * the three that the chip drives), 2 = SCLK on PA4 (S3 = chip P3). CE and SCLK: push-pull outputs (RM0440 9.4.1, 9.4.2). I/O:
 * OUTPUT is an open-drain output (a 1 is the 1.5 kOhm pull-up of S0, so that the G474 never drives against the chip), INPUT is
 * an input without pull. delayMicroseconds counts the DWT cycle counter.
 */
#include "Arduino.h"
#include "DS1302.h"

extern "C" {
#include "glue_regs.h"
}

static const uint8_t PIN_PORT_BIT[3] = {15, 7, 4};

void pinMode(uint8_t pin, uint8_t mode)
{
    uint32_t b = PIN_PORT_BIT[pin];
    if (pin == 1) glue_pin_od(b, 1);
    glue_pin_mode(b, mode == OUTPUT ? 1u : 0u);
}

void digitalWrite(uint8_t pin, uint8_t value)
{
    glue_bsrr(value ? (1u << PIN_PORT_BIT[pin]) : (1u << (PIN_PORT_BIT[pin] + 16u)));
}

int digitalRead(uint8_t pin)
{
    return (int)((glue_idr() >> PIN_PORT_BIT[pin]) & 1u);
}

void delayMicroseconds(unsigned int us)
{
    glue_delay_us(us);
}

extern "C" {

void ds_init(void)
{
    DS1302 d(0, 1, 2);
    (void)d;
}

uint8_t ds_read_reg(uint8_t reg)
{
    DS1302 d(0, 1, 2);
    return d.readRegister(reg);
}

void ds_write_reg(uint8_t reg, uint8_t v)
{
    DS1302 d(0, 1, 2);
    d.writeRegister(reg, v);
}

void ds_write_protect(int on)
{
    DS1302 d(0, 1, 2);
    d.writeProtect(on != 0);
}

void ds_halt(int on)
{
    DS1302 d(0, 1, 2);
    d.halt(on != 0);
}

/* t: year (0..99 after 2000), month, date, hour, minute, second, day of the week */
void ds_time_set(const uint8_t *t)
{
    DS1302 d(0, 1, 2);
    Time x((uint16_t)(2000u + t[0]), t[1], t[2], t[3], t[4], t[5], (Time::Day)t[6]);
    d.time(x);
}

void ds_time_get(uint8_t *t)
{
    DS1302 d(0, 1, 2);
    Time x = d.time();
    t[0] = (uint8_t)(x.yr - 2000u); t[1] = x.mon; t[2] = x.date; t[3] = x.hr; t[4] = x.min; t[5] = x.sec; t[6] = (uint8_t)x.day;
}

void ds_ram_write_bulk(const uint8_t *p, int n)
{
    DS1302 d(0, 1, 2);
    d.writeRamBulk(p, n);
}

void ds_ram_read_bulk(uint8_t *p, int n)
{
    DS1302 d(0, 1, 2);
    d.readRamBulk(p, n);
}

void ds_ram_write(uint8_t a, uint8_t v)
{
    DS1302 d(0, 1, 2);
    d.writeRam(a, v);
}

uint8_t ds_ram_read(uint8_t a)
{
    DS1302 d(0, 1, 2);
    return d.readRam(a);
}

}
