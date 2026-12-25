// W25Q, FRAM, SD-SPI 장치 흉내 칩을 상대로 G474 SPI1 master 가 spidev_seq.json 의 명령 순서를 데이터시트대로 보내고 응답 전체를 VCP 로 내는 펌웨어
//
// Wiring of K3 / G6 (no change): PA5 SCK -> J55-8 -> chip P2, PA7 MOSI -> J55-5 -> P0,
// PA6 MISO <- J55-7 <- P1, PA4 CS (GPIO) -> J55-2 -> P3; the chip in PADS bit 18.
// The steps are the tables of seq.h, written by gen_seq.py from spidev_seq.json (the same
// file the simulation reads). SPI1 master, mode 0, MSB first, 8 bits; SCK 144 MHz / APB2
// divider / 2^(BR + 1) per device; CS low 1 us before the first edge, 2 us high between
// transactions; bytes back to back with at most 3 ahead (as main_sweep.c).
// VCP: 'w' W25Q, 'f' FRAM, 's' SD. Lines:
//   "SPIDEV <dev> <i> <name> T n <bytes>: xx ..."            every reply byte
//   "SPIDEV <dev> <i> <name> P polls <k> done <0|1>: xx ..."  the last reply of a poll
//   "SPIDEV <dev> <i> CRC16 unit <hex> card <hex>"            after an SD block read: the
//      G474 CRC calculation unit (polynomial 0x1021, 16 bit, initial 0) over the 512 data
//      bytes after the FEh token, and the two bytes the card sent after them
//   "SPIDEV <dev> END"
// The G474 judges nothing; judge_spidev.py compares the lines with the prediction.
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
#define GPIOA_BSRR    REG(GPIOA + 0x18)
#define SPI1       0x40013000u
#define SPI1_CR1    REG(SPI1 + 0x00)
#define SPI1_CR2    REG(SPI1 + 0x04)
#define SPI1_SR     REG(SPI1 + 0x08)
#define SPI1_DR8    (*(volatile uint8_t *)(SPI1 + 0x0C))
#define LPUART1    0x40008000u
#define LPU_CR1     REG(LPUART1 + 0x00)
#define LPU_BRR     REG(LPUART1 + 0x0C)
#define LPU_ISR     REG(LPUART1 + 0x1C)
#define LPU_RDR     REG(LPUART1 + 0x24)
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

#include "seq.h"

#define RCC_AHB1ENR REG(RCC + 0x48)
#define GPIOA_BSRR_ REG(GPIOA + 0x18)
#define CRC_DR8  (*(volatile uint8_t *)0x40023000u)
#define CRC_DR   REG(0x40023000u)
#define CRC_CR   REG(0x40023008u)
#define CRC_INIT REG(0x40023010u)
#define CRC_POL  REG(0x40023014u)
#define LPU_RDR_ REG(LPUART1 + 0x24)

static uint8_t rx[600];

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}
static void delay_cycles(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }
static void delay_us(unsigned us) { delay_cycles(us * 30u); }

static void spi_cfg(unsigned br, unsigned apb2div)
{
    RCC_CFGR = (RCC_CFGR & ~(7u << 11)) | ((apb2div == 2 ? 4u : 0u) << 11);   // PPRE2: /1 or /2
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits
    SPI1_CR1 = (1u << 9) | (1u << 8) | (br << 3) | (1u << 2);   // SSM, SSI, BR, MSTR, mode 0
    SPI1_CR1 |= 1u << 6;                                 // SPE with CS high
    delay_us(10);
}

static void spi_master_init(void)
{
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    GPIOA_BSRR_ = 1u << 4;                               // PA4 high (CS idle) before it is an output
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xA9u << 8);     // PA4 output, PA5, PA6, PA7 alternate
    GPIOA_OSPEEDR |= 0xFFu << 8;                         // very high speed
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x555u << 20);  // AF5 on PA5..PA7
}

static void cs(int level) { GPIOA_BSRR_ = level ? (1u << 4) : (1u << 20); }   // cs(0): CS low, cs(1): CS high

static void transfer(const uint8_t *tx, unsigned n)
{
    unsigned t = 0, r = 0;
    while (r < n) {
        uint32_t sr = SPI1_SR;
        if (t < n && (sr & 2u) && t - r < 3) SPI1_DR8 = tx[t++];
        if (sr & 1u) rx[r++] = SPI1_DR8;
    }
    while (SPI1_SR & (1u << 7)) { }
}

static void hexline(unsigned n)
{
    for (unsigned i = 0; i < n; i++) { putc_(' '); puthex(rx[i]); }
    puts_("\r\n");
}

static void crc_check(const char *dev, unsigned i, unsigned n)
{
    unsigned k = 6;
    while (k < n && rx[k] != 0xFE) k++;
    if (k + 1 + 512 + 2 > n) return;
    CRC_POL = 0x1021u; CRC_INIT = 0;
    CRC_CR = (1u << 3) | 1u;                             // POLYSIZE 16 bit, RESET
    for (unsigned j = 0; j < 512; j++) CRC_DR8 = rx[k + 1 + j];
    unsigned c = CRC_DR & 0xFFFFu, card = ((unsigned)rx[k + 513] << 8) | rx[k + 514];
    puts_("SPIDEV "); puts_(dev); putc_(' '); putdec(i); puts_(" CRC16 unit "); puthex((uint8_t)(c >> 8)); puthex((uint8_t)c);
    puts_(" card "); puthex((uint8_t)(card >> 8)); puthex((uint8_t)card); puts_("\r\n");
}

static void run(const char *dev, const struct step *st, unsigned nst, unsigned br, unsigned div, int sd)
{
    spi_cfg(br, div);
    int low = 0;
    for (unsigned i = 0; i < nst; i++) {
        const struct step *s = &st[i];
        if (s->t == 'T') {
            if (!s->lead && !low) { cs(0); delay_us(1); }
            transfer(s->tx, s->n);
            if (!s->hold) { cs(1); delay_us(2); low = 0; } else low = 1;
            puts_("SPIDEV "); puts_(dev); putc_(' '); putdec(i); putc_(' '); puts_(s->name);
            puts_(" T n "); putdec(s->n); putc_(':'); hexline(s->n);
            if (sd && s->n > 520) crc_check(dev, i, s->n);
        } else {
            unsigned k = 0; int done = 0;
            do {
                if (!low) { cs(0); delay_us(1); }
                transfer(s->tx, s->n);
                if (!low) { cs(1); delay_us(2); }
                k++;
                done = (rx[s->at] & s->mask) == s->val;
            } while (!done && k < s->max);
            if (low && !s->hold) { cs(1); delay_us(2); low = 0; }
            puts_("SPIDEV "); puts_(dev); putc_(' '); putdec(i); putc_(' '); puts_(s->name);
            puts_(" P polls "); putdec(k); puts_(" done "); putdec((unsigned)done); putc_(':'); hexline(s->n);
        }
    }
    SPI1_CR1 &= ~(1u << 6);
    RCC_CFGR &= ~(7u << 11);                             // APB2 back to /1
    puts_("SPIDEV "); puts_(dev); puts_(" END\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    RCC_AHB1ENR |= 1u << 12;                             // CRCEN
    uart_init();
    spi_master_init();
    puts_("\r\nG474 SPI1 master for the SPI device bundle (mode 0, PA4 CS; 'w' W25Q, 'f' FRAM, 's' SD)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;
        char c = (char)LPU_RDR_;
        if (c == 'w') run("w25q", w25q_steps, W25Q_N, W25Q_BR, W25Q_APB2DIV, 0);
        else if (c == 'f') run("fram", fram_steps, FRAM_N, FRAM_BR, FRAM_APB2DIV, 0);
        else if (c == 's') run("sd", sd_steps, SD_N, SD_BR, SD_APB2DIV, 1);
    }
}
