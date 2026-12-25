// 칩 smbus_host 와 inject_i2c 의 상대로 G474 I2C2 를 SMBus target(주소 42h, 하드웨어 PEC 생성과 검사)으로 두고 거래마다 받은 바이트, 보낸 바이트, PECERR, NACKF 를 기록해 VCP 로 내는 펌웨어
//
// Wiring A (WIRING_ORDER_20261124.md): chip P0 SCL -> J55-5 -> PA9, P1 SDA -> J55-7 -> PA10
// and PA8 (same breadboard column); pull-ups 1.5 k on P0 (new) and P1 (R5).
// G474 pins (CubeMX DB GPIO-STM32G47x): PA9 I2C2_SCL AF4, PA8 I2C2_SDA AF4, open drain, no
// internal pull. PA10 stays analog (reset state). I2C2 kernel clock PCLK1 (CCIPR reset).
// I2C2 (RM0440 39.4.12, 39.4.14, Table 363): own address 1 = 42h (7 bit), SBC = 1, PECEN = 1
// set before PE. No RELOAD, so the target never stretches SCL between data bytes (the
// chip's inject_i2c does not follow clock stretching); only the ADDR stretch, cleared at once.
//   ADDR, write (DIR 0): NBYTES 4, PECBYTE: three data bytes and the PEC, checked by the
//     hardware (ACK if right, NACK and PECERR if wrong).
//   ADDR, read (DIR 1, after a repeated START): the command is the first byte received.
//     NBYTES 3, PECBYTE: data low, data high, then the hardware PEC. For command F0h:
//     NBYTES 3 without PECBYTE, and the third byte is the right PEC XOR 5Ah.
//   STOP: a write of 4 bytes to 20h..2Fh with no PECERR stores the word (low byte first).
//     Then PE is cleared and set again, which clears the PEC (39.9.9) for the next message.
// Registers: c holds (c << 8) | (c ^ FFh) after reset.
// Per transaction it prints, when the bus has been idle for about 20 ms:
//   "I2C T <k> w: xx ... sr <0|1> r: xx ... pecerr <0|1> nackf <0|1>", then "I2C IDLE <n>".
// VCP 'R' clears the record and resets I2C2 (PE 0, then 1); it prints "I2C READY".
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC        0x40021000u
#define RCC_CR      REG(RCC + 0x00)
#define RCC_CFGR    REG(RCC + 0x08)
#define RCC_PLLCFGR REG(RCC + 0x0C)
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_AHB2ENR REG(RCC + 0x4C)
#define RCC_APB1ENR2 REG(RCC + 0x5C)
#define RCC_APB2ENR REG(RCC + 0x60)
#define FLASH_ACR   REG(0x40022000u)
#define GPIOA      0x48000000u
#define GPIOA_MODER   REG(GPIOA + 0x00)
#define GPIOA_OSPEEDR REG(GPIOA + 0x08)
#define GPIOA_AFRL    REG(GPIOA + 0x20)
#define SPI1       0x40013000u
#define SPI1_CR1    REG(SPI1 + 0x00)
#define SPI1_CR2    REG(SPI1 + 0x04)
#define SPI1_SR     REG(SPI1 + 0x08)
#define SPI1_DR8    (*(volatile uint8_t *)(SPI1 + 0x0C))
#define LPUART1    0x40008000u
#define LPU_CR1     REG(LPUART1 + 0x00)
#define LPU_BRR     REG(LPUART1 + 0x0C)
#define LPU_ISR     REG(LPUART1 + 0x1C)
#define LPU_TDR     REG(LPUART1 + 0x28)


static void clock_144mhz(void)
{
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  // 4 WS, prefetch, I and D cache
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 8;                                   // HSION
    while (!(RCC_CR & (1u << 10))) { }                   // HSIRDY
    RCC_PLLCFGR = 2u | (3u << 4) | (72u << 8) | (1u << 24);   // HSI16, M = 4, N = 72, R = 2, PLLREN
    RCC_CR |= 1u << 24;                                  // PLLON
    while (!(RCC_CR & (1u << 25))) { }                   // PLLRDY
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;     // AHB / 2 for the switch above 80 MHz, SW = PLL
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    for (volatile int i = 0; i < 200; i++) { }           // at least 1 us at AHB / 2
    RCC_CFGR &= ~0xF0u;                                  // AHB / 1: 144 MHz
}

static void uart_init(void)
{
    RCC_APB1ENR2 |= 1u;                                  // LPUART1EN, kernel clock PCLK1 (CCIPR reset value)
    GPIOA_MODER = (GPIOA_MODER & ~(0xFu << 4)) | (0xAu << 4);       // PA2, PA3 alternate
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFu << 8)) | (0xCCu << 8);      // AF12
    LPU_BRR = 320000u;                                   // 256 * 144 MHz / 115200
    LPU_CR1 = (1u << 3) | (1u << 2) | 1u;                // TE, RE, UE
}

static void putc_(char c)
{
    while (!(LPU_ISR & (1u << 7))) { }                   // TXFNF
    LPU_TDR = (uint8_t)c;
}

static void puts_(const char *s) { while (*s) putc_(*s++); }

static void puthex(uint8_t v)
{
    static const char h[] = "0123456789abcdef";
    putc_(h[v >> 4]); putc_(h[v & 15]);
}

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}




#define NT 16
#define RCC_APB1ENR1 REG(RCC + 0x58)
#define GPIOA_OTYPER REG(GPIOA + 0x04)
#define GPIOA_PUPDR  REG(GPIOA + 0x0C)
#define GPIOA_AFRH   REG(GPIOA + 0x24)
#define LPU_RDR_ REG(LPUART1 + 0x24)
#define I2C2       0x40005800u
#define I2C2_CR1     REG(I2C2 + 0x00)
#define I2C2_CR2     REG(I2C2 + 0x04)
#define I2C2_OAR1    REG(I2C2 + 0x08)
#define I2C2_TIMINGR REG(I2C2 + 0x10)
#define I2C2_ISR     REG(I2C2 + 0x18)
#define I2C2_ICR     REG(I2C2 + 0x1C)
#define I2C2_PECR    REG(I2C2 + 0x20)
#define I2C2_RXDR    REG(I2C2 + 0x24)
#define I2C2_TXDR    REG(I2C2 + 0x28)
#define ADDR_ 0x42u
#define BAD_CMD 0xF0u
#define BAD_XOR 0x5Au

struct txn { uint8_t nw, nr, sr, pecerr, nackf; uint8_t w[8], r[4]; };
static struct txn tx[NT];
static unsigned nt;
static uint16_t regs[256];

static uint8_t crc8(const uint8_t *p, unsigned n)
{
    uint8_t c = 0;
    for (unsigned i = 0; i < n; i++) {
        c ^= p[i];
        for (int k = 0; k < 8; k++) c = (uint8_t)((c & 0x80u) ? (((unsigned)c << 1) ^ 0x07u) : ((unsigned)c << 1));
    }
    return c;
}

static void i2c_reset(void)
{
    I2C2_CR1 &= ~1u;                                     // PE 0: software reset, clears the PEC
    while (I2C2_CR1 & 1u) { }
    for (volatile int i = 0; i < 10; i++) { }            // at least 3 APB clocks with PE low
    I2C2_CR1 |= 1u;
}

static void i2c_init(void)
{
    RCC_APB1ENR1 |= 1u << 22;                            // I2C2EN
    I2C2_CR1 = 0;
    I2C2_TIMINGR = (15u << 28) | (4u << 20) | (2u << 16); // PRESC 15 (111 ns), SCLDEL 4 (556 ns), SDADEL 2 (222 ns)
    I2C2_OAR1 = 0;
    I2C2_OAR1 = (ADDR_ << 1) | (1u << 15);               // OA1 42h, 7 bit, OA1EN
    I2C2_CR1 = (1u << 16) | (1u << 23);                  // SBC, PECEN (before PE)
    I2C2_CR1 |= 1u;                                      // PE
}

static void print_all(void)
{
    for (unsigned k = 0; k < nt; k++) {
        puts_("I2C T "); putdec(k); puts_(" w:");
        for (unsigned i = 0; i < tx[k].nw && i < 8; i++) { putc_(' '); puthex(tx[k].w[i]); }
        puts_(" sr "); putdec(tx[k].sr); puts_(" r:");
        for (unsigned i = 0; i < tx[k].nr && i < 4; i++) { putc_(' '); puthex(tx[k].r[i]); }
        puts_(" pecerr "); putdec(tx[k].pecerr); puts_(" nackf "); putdec(tx[k].nackf); puts_("\r\n");
    }
    puts_("I2C IDLE "); putdec(nt); puts_("\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    for (unsigned c = 0; c < 256; c++) regs[c] = (uint16_t)((c << 8) | (c ^ 0xFFu));
    GPIOA_OTYPER |= (1u << 8) | (1u << 9);               // PA8, PA9 open drain
    GPIOA_PUPDR &= ~((3u << 16) | (3u << 18));           // no internal pull
    GPIOA_AFRH = (GPIOA_AFRH & ~0xFFu) | 0x44u;          // PA8, PA9 AF4: I2C2_SDA, I2C2_SCL
    GPIOA_MODER = (GPIOA_MODER & ~(0xFu << 16)) | (0xAu << 16);     // PA8, PA9 alternate
    i2c_init();
    puts_("\r\nG474 I2C2 SMBus target 42h with hardware PEC ('R' resets the record)\r\n");
    struct txn cur = {0, 0, 0, 0, 0, {0}, {0}};
    int open_ = 0;
    uint8_t txb[3] = {0, 0, 0};
    unsigned txi = 0, idle = 0;
    for (;;) {
        if (LPU_ISR & (1u << 5)) {
            if ((char)LPU_RDR_ == 'R') { nt = 0; open_ = 0; i2c_reset(); puts_("I2C READY\r\n"); }
        }
        uint32_t isr = I2C2_ISR;
        if (isr & (1u << 2)) {                           // RXNE
            uint8_t v = (uint8_t)I2C2_RXDR;
            if (cur.nw < 8) cur.w[cur.nw] = v;
            cur.nw++;
            continue;
        }
        if (isr & (1u << 3)) {                           // ADDR
            if (!open_) { struct txn z = {0, 0, 0, 0, 0, {0}, {0}}; cur = z; open_ = 1; }
            if (isr & (1u << 16)) {                      // DIR 1: read
                uint8_t cmd = cur.nw ? cur.w[0] : 0;
                uint16_t v = regs[cmd];
                cur.sr = 1;
                txb[0] = (uint8_t)v; txb[1] = (uint8_t)(v >> 8); txi = 0;
                if (cmd == BAD_CMD) {
                    uint8_t m[5] = {(uint8_t)(ADDR_ << 1), cmd, (uint8_t)((ADDR_ << 1) | 1u), txb[0], txb[1]};
                    txb[2] = (uint8_t)(crc8(m, 5) ^ BAD_XOR);
                    I2C2_CR2 = 3u << 16;                 // NBYTES 3, no PECBYTE
                } else {
                    I2C2_CR2 = (3u << 16) | (1u << 26);  // NBYTES 3, PECBYTE
                }
                I2C2_ISR = 1u;                           // TXE: flush TXDR
            } else {
                I2C2_CR2 = (4u << 16) | (1u << 26);      // NBYTES 4, PECBYTE
            }
            I2C2_ICR = 1u << 3;                          // ADDRCF
            continue;
        }
        if (isr & (1u << 1)) {                           // TXIS
            uint8_t v = txi < 3 ? txb[txi] : 0xFFu;
            I2C2_TXDR = v;
            if (cur.nr < 4) cur.r[cur.nr] = v;
            cur.nr++; txi++;
            continue;
        }
        if (isr & (1u << 11)) { cur.pecerr = 1; I2C2_ICR = 1u << 11; }   // PECERR
        if (isr & (1u << 4)) { cur.nackf = 1; I2C2_ICR = 1u << 4; }      // NACKF
        if (isr & (1u << 5)) {                           // STOPF
            I2C2_ICR = 1u << 5;
            if (open_) {
                if (!cur.sr && cur.nw == 4 && !cur.pecerr && cur.w[0] >= 0x20u && cur.w[0] <= 0x2Fu)
                    regs[cur.w[0]] = (uint16_t)(cur.w[1] | (cur.w[2] << 8));
                if (nt < NT) tx[nt++] = cur;
                open_ = 0;
            }
            idle = 0;                                    // count the 20 ms from this STOP
            i2c_reset();
            continue;
        }
        if (isr & (1u << 15)) { idle = 0; continue; }    // BUSY
        if (nt && ++idle == 2000000u) print_all();       // about 20 ms idle
    }
}
