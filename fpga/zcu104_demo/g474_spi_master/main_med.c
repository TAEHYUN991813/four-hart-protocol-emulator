// g474_spi_master 의 main.c 에서 PA4~PA7 핀 속도만 medium 으로 낮춘 SPI1 master 시험 펌웨어(브레드보드에서 edge 를 늦춤)
//
// Clock: HSI16 -> PLL (M 4, N 72, R 2) = 144 MHz SYSCLK, AHB, APB1 and APB2 (as g474_spi_slave).
// SPI1 master on APB2 (PCLK2 144 MHz), mode 3 (CPOL 1, CPHA 1), 8 bits, MSB first, software
// slave management (SSM = 1, SSI = 1: no mode fault from the NSS pin): PA5 SCK, PA6 MISO,
// PA7 MOSI (AF5); CS on PA4 as a GPIO output, high when idle.
// SCK: BR = 3, fPCLK / 16 = 9 MHz; BR = 2, fPCLK / 8 = 18 MHz (RM0440, SPI_CR1 BR[2:0]).
// VCP (LPUART1 PA2 TX, PA3 RX, 115200 8N1): '1' runs one transfer at 9 MHz, '2' one at 18 MHz.
// A transfer: SPI1 on, CS low, 1 us or more, 32 bytes of MOSI (MOSI_TEXT), CS high; then one line:
//   "MASTER <f> MHz MISO: xx xx ...\r\n" with the 32 bytes the chip sent.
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

static const char MOSI_TEXT[33] = "G474 SPI1 master to the PE chip.";
static uint8_t rx[32];

static void delay_cycles(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }

static void spi_master_init(void)
{
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    GPIOA_BSRR = 1u << 4;                                // PA4 high (CS idle) before it is an output
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xA9u << 8);     // PA4 output, PA5, PA6, PA7 alternate
    GPIOA_OSPEEDR = (GPIOA_OSPEEDR & ~(0xFFu << 8)) | (0x55u << 8);  // medium speed (01): slower edges on the breadboard
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x555u << 20);  // AF5 on PA5..PA7
}

// one transfer of 32 bytes at fPCLK / 2^(br + 1)
static void transfer(unsigned br)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);  // reset SPI1: empty FIFOs
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits (FRXTH)
    SPI1_CR1 = (1u << 9) | (1u << 8) | (br << 3) | (1u << 2) | 3u;  // SSM, SSI, BR, MSTR, CPOL, CPHA
    SPI1_CR1 |= 1u << 6;                                 // SPE while CS is high: SCK settles at its idle high
    delay_cycles(150);
    GPIOA_BSRR = 1u << 20;                               // CS low
    delay_cycles(150);                                   // 1 us or more before the first SCK edge
    unsigned t = 0, r = 0;
    while (r < 32) {
        uint32_t sr = SPI1_SR;
        if (t < 32 && (sr & 2u) && t - r < 3) SPI1_DR8 = (uint8_t)MOSI_TEXT[t++];   // TXE, at most 3 ahead
        if (sr & 1u) rx[r++] = SPI1_DR8;                 // RXNE
    }
    while (SPI1_SR & (1u << 7)) { }                      // BSY
    SPI1_CR1 &= ~(1u << 6);                              // SPE off
    GPIOA_BSRR = 1u << 4;                                // CS high
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    spi_master_init();
    puts_("\r\nG474 SPI1 master ready (medium speed, mode 3, PA4 CS, PA5 SCK, PA6 MISO, PA7 MOSI; '1' 9 MHz, '2' 18 MHz)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;            // RXNE
        char c = (char)LPU_RDR;
        if (c != '1' && c != '2') continue;
        transfer(c == '1' ? 3u : 2u);
        puts_(c == '1' ? "MASTER 9 MHz MISO:" : "MASTER 18 MHz MISO:");
        for (unsigned i = 0; i < 32; i++) { putc_(' '); puthex(rx[i]); }
        puts_("\r\n");
    }
}
