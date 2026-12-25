// NUCLEO-G474RE 를 SPI1 slave(mode 3, 8 bit, 하드웨어 NSS PA4)로 두고 칩 SU 의 SPI master 가 보낸 바이트를 받아 VCP(LPUART1)로 출력하는 시험 펌웨어
//
// Clock: HSI16 -> PLL (M 4, N 72, R 2) = 144 MHz SYSCLK, AHB and APB at 144 MHz (an SPI slave
// takes SCK up to fPCLK / 2, so 12.5 MHz needs far more than the 16 MHz of reset).
// SPI1 slave, hardware NSS on PA4 (AF5): PA5 SCK, PA6 MISO, PA7 MOSI (AF5).
// MISO: 0x00, 0x01, 0x02 ... from the first byte of each transfer.
// A transfer ends when no byte came for about 1 ms; then one line goes out on the VCP:
//   "SPI <n> bytes: xx xx ...\r\n", and the SPI is reset so the next MISO starts at 0x00 again.
// VCP: LPUART1 PA2 TX, PA3 RX (AF12), 115200 8N1, to the STLINK-V3 of the NUCLEO.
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

#define NBUF 512
static uint8_t rx[NBUF];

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

static uint8_t tx_next;

static void spi_init(void)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);  // reset SPI1: empty FIFOs
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xAAu << 8);     // PA4 NSS, PA5, PA6, PA7 alternate
    GPIOA_OSPEEDR |= 0xFFu << 8;                         // very high speed
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFFu << 16)) | (0x5555u << 16); // AF5 (PA4 SPI1_NSS)
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits
    SPI1_CR1 = 3u;                                      // SSM = 0: hardware NSS on PA4, mode 3 (CPOL 1, CPHA 1), MSB first
    tx_next = 0;
    for (int i = 0; i < 4; i++) SPI1_DR8 = tx_next++;    // MISO of the first bytes, before SCK starts
    SPI1_CR1 |= 1u << 6;                                 // SPE
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    spi_init();
    puts_("\r\nG474 SPI1 slave ready (mode 3, hardware NSS PA4, PA5 SCK, PA6 MISO, PA7 MOSI, 144 MHz)\r\n");
    unsigned n = 0, idle = 0;
    for (;;) {
        uint32_t sr = SPI1_SR;
        if (sr & 1u) {                                   // RXNE
            uint8_t b = SPI1_DR8;
            if (n < NBUF) rx[n] = b;
            n++; idle = 0;
        }
        if (sr & 2u) SPI1_DR8 = tx_next++;               // TXE: keep the TX FIFO full
        if (n && ++idle > 30000u) {                      // about 1 ms without a byte
            puts_("SPI "); putdec(n); puts_(" bytes:");
            for (unsigned i = 0; i < n && i < NBUF; i++) { putc_(' '); puthex(rx[i]); }
            puts_("\r\n");
            n = 0; idle = 0;
            spi_init();
        }
    }
}
