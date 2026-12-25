// g474_spi_master 를 칩 예측 발사기 sweep 용으로 바꾼 SPI1 master 펌웨어: VCP 명령마다 잠금용 읽기 한 번 뒤 판정용 읽기 0x80 + 4 바이트를 하고 받은 MISO 를 출력
//
// The same clock, VCP and SPI1 set-up as main.c (PA4 GPIO CS) but mode 0 (CPOL 0, CPHA 0), as
// the chip's spi_device_pel firmware needs; and the transfer differs.
// VCP command '6': SCK fPCLK / 128 = 1.125 MHz (BR 6); '7': fPCLK / 256 = 562.5 kHz (BR 7).
// Each command: one 5-byte read 0x80 00 00 00 00 (the chip's launcher locks on its SCK
// falls), about 2 ms, then the judged 5-byte read, and one line:
//   "SWEEP BR<b> MISO: xx xx xx xx xx\r\n" (the chip answers 00, then A5 5A C3 3C).
// The SPI1 peripheral samples MISO at the SCK rise in hardware (RM0440); this firmware only
// sets its registers and moves bytes.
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

static const uint8_t CMD[5] = {0x80, 0, 0, 0, 0};
static uint8_t rx[5];

static void delay_cycles(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }

static void spi_master_init(void)
{
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    GPIOA_BSRR = 1u << 4;                                // PA4 high (CS idle) before it is an output
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xA9u << 8);     // PA4 output, PA5, PA6, PA7 alternate
    GPIOA_OSPEEDR |= 0xFFu << 8;                         // very high speed
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x555u << 20);  // AF5 on PA5..PA7
}

// SPI1 on at fPCLK / 2^(br + 1). SCK is driven (idle low) only while SPE is set; with SPE
// off the pin floats and the FPGA pad's pull-up takes it high, so switching SPE on gives an
// SCK fall the chip's launcher counts as a reference edge (G6 run of 2026-11-23).
static void spi_on(unsigned br)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);  // reset SPI1: empty FIFOs
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits (FRXTH)
    SPI1_CR1 = (1u << 9) | (1u << 8) | (br << 3) | (1u << 2);  // SSM, SSI, BR, MSTR; mode 0 (CPOL 0, CPHA 0)
    SPI1_CR1 |= 1u << 6;                                 // SPE while CS is high: SCK settles at its idle low
    delay_cycles(150);
}

static void spi_off(void) { SPI1_CR1 &= ~(1u << 6); }   // SPE off: SCK released

// one transfer of n bytes of CMD with SPI1 on; SCK stays driven low afterwards
static void transfer(unsigned n)
{
    GPIOA_BSRR = 1u << 20;                               // CS low
    delay_cycles(150);                                   // 1 us or more before the first SCK edge
    unsigned t = 0, r = 0;
    while (r < n) {
        uint32_t sr = SPI1_SR;
        if (t < n && (sr & 2u) && t - r < 3) SPI1_DR8 = CMD[t++];   // TXE, at most 3 ahead
        if (sr & 1u) rx[r++] = SPI1_DR8;                 // RXNE
    }
    while (SPI1_SR & (1u << 7)) { }                      // BSY
    GPIOA_BSRR = 1u << 4;                                // CS high
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    spi_master_init();
    puts_("\r\nG474 SPI1 master for the launcher sweep (mode 0, PA4 CS; '6' 1.125 MHz, '7' 562.5 kHz)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;            // RXNE
        char c = (char)LPU_RDR;
        if (c != '6' && c != '7') continue;
        unsigned br = (unsigned)(c - '0');
        spi_on(br);                                      // one SCK fall here, before the lock read
        transfer(5);                                     // lock the launcher
        delay_cycles(60000);                             // about 2 ms, SCK held low
        transfer(5);
        spi_off();
        puts_(c == '6' ? "SWEEP BR6 MISO:" : "SWEEP BR7 MISO:");
        for (unsigned i = 0; i < 5; i++) { putc_(' '); puthex(rx[i]); }
        puts_("\r\n");
    }
}
