// 칩 inject_spi 가 주입한 오류를 G474 SPI1 slave(하드웨어 NSS) 와 CRC 계산 유닛이 프레임마다 판정하고 상태 바이트로 돌려주며 기록을 VCP 로 내는 펌웨어
//
// Wiring of K3 (no change), chip as SPI master with PADS bit 17: chip P2 SCK -> J55-8 -> PA5,
// P3 CS -> J55-2 -> PA4, P0 MOSI -> J55-5 -> PA7, P1 MISO <- J55-7 <- PA6.
// G474 pins (data sheet AF table, RM0440): PA4 SPI1_NSS, PA5 SPI1_SCK, PA6 SPI1_MISO, PA7
// SPI1_MOSI, all AF5. SPI1 slave, hardware NSS (SSM = 0), mode 0 (CPOL = CPHA = 0), MSB
// first, 8 bits. The CS level is read from GPIOA IDR bit 4 (the input works in AF mode); the
// SCK rises are counted from the EXTI line 5 pending bit (PA5, rising edge), polled.
// Rules of a frame (CS low), as test/test_inject.py's SPI device model:
//   bits = SCK rises; a frame of 16 bits whose first byte is 05h is a status read, and its
//   second MISO byte is the last data frame's status; any other frame is a data frame with
//   status 2 if bits is not a multiple of 8, else 4 if it is not LEN + 1 = 5 bytes, else 1 if
//   the CRC-8 (CRC calculation unit: polynomial 07h, 8 bit, initial 0) of the first 4 bytes is
//   not the 5th, else 0.
// After every CS rise SPI1 is reset and the TX FIFO loaded with 00h and the status, so the
// next frame's second MISO byte is the status. The frames are kept and printed when CS has
// been high for 20 ms: "INJ FRAME <k> <data|status> bits <b> bytes <hex...> status <s>",
// then "INJ IDLE <frames>". VCP 'C' clears the record.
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


#define LEN 4
#define NFR 64
#define RCC_AHB1ENR REG(RCC + 0x48)
#define GPIOA_IDR   REG(GPIOA + 0x10)
#define EXTI_IMR1  REG(0x40010400u)
#define EXTI_RTSR1 REG(0x40010408u)
#define EXTI_PR1   REG(0x40010414u)
#define CRC_DR8  (*(volatile uint8_t *)0x40023000u)
#define CRC_DR   REG(0x40023000u)
#define CRC_CR   REG(0x40023008u)
#define CRC_INIT REG(0x40023010u)
#define CRC_POL  REG(0x40023014u)
#define LPU_RDR_ REG(LPUART1 + 0x24)

struct frame { uint8_t kind, status, n; uint16_t bits; uint8_t b[12]; };
static struct frame fr[NFR];
static unsigned nfr;
static uint8_t status;

static void spi_slave_init(void)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);     // reset SPI1: FIFOs and bit counter
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits
    SPI1_CR1 = 0;                                        // slave, SSM = 0 (NSS pin), mode 0, MSB first
    SPI1_DR8 = 0x00;                                     // MISO byte 1
    SPI1_DR8 = status;                                   // MISO byte 2: the last data frame's status
    SPI1_DR8 = 0x00; SPI1_DR8 = 0x00;
    SPI1_CR1 |= 1u << 6;                                 // SPE
}

static uint8_t crc8(const uint8_t *p, unsigned n)
{
    CRC_POL = 0x07u; CRC_INIT = 0;
    CRC_CR = (2u << 3) | 1u;                             // POLYSIZE 8 bit, RESET
    for (unsigned i = 0; i < n; i++) CRC_DR8 = p[i];
    return (uint8_t)(CRC_DR & 0xFFu);
}

static void print_all(void)
{
    for (unsigned k = 0; k < nfr; k++) {
        puts_("INJ FRAME "); putdec(k); puts_(fr[k].kind ? " status bits " : " data bits "); putdec(fr[k].bits);
        puts_(" bytes");
        for (unsigned i = 0; i < fr[k].n && i < 12; i++) { putc_(' '); puthex(fr[k].b[i]); }
        puts_(" status "); putdec(fr[k].status); puts_("\r\n");
    }
    puts_("INJ IDLE "); putdec(nfr); puts_("\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    RCC_AHB1ENR |= 1u << 12;                             // CRCEN
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    uart_init();
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xAAu << 8);     // PA4..PA7 alternate
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFFu << 16)) | (0x5555u << 16); // AF5: SPI1 NSS, SCK, MISO, MOSI
    EXTI_RTSR1 |= 1u << 5;                               // PA5 rising (EXTICR reset value: port A)
    EXTI_IMR1 |= 1u << 5;                                // pending bit only, no NVIC
    status = 0;
    spi_slave_init();
    puts_("\r\nG474 SPI1 slave for inject_spi (mode 0, hardware NSS PA4, CRC-8 07h; 'C' clears)\r\n");
    unsigned idle = 0;
    for (;;) {
        if (LPU_ISR & (1u << 5)) { if ((char)LPU_RDR_ == 'C') { nfr = 0; status = 0; spi_slave_init(); puts_("INJ CLEARED\r\n"); } }
        if (GPIOA_IDR & (1u << 4)) {                     // CS high
            if (nfr && ++idle == 2000000u) print_all();  // about 20 ms
            continue;
        }
        idle = 0;
        EXTI_PR1 = 1u << 5;
        struct frame f = {0, 0, 0, 0, {0}};
        while (!(GPIOA_IDR & (1u << 4))) {               // CS low: count rises, take bytes
            if (EXTI_PR1 & (1u << 5)) { EXTI_PR1 = 1u << 5; f.bits++; }
            if (SPI1_SR & 1u) { uint8_t v = SPI1_DR8; if (f.n < 12) f.b[f.n] = v; f.n++; }
        }
        if (EXTI_PR1 & (1u << 5)) { EXTI_PR1 = 1u << 5; f.bits++; }
        while (SPI1_SR & 1u) { uint8_t v = SPI1_DR8; if (f.n < 12) f.b[f.n] = v; f.n++; }
        if (f.bits == 16 && f.b[0] == 0x05) {
            f.kind = 1; f.status = status;
        } else {
            unsigned nb = f.bits / 8;
            status = (f.bits % 8) ? 2 : (nb != LEN + 1 ? 4 : (crc8(f.b, LEN) != f.b[LEN] ? 1 : 0));
            f.status = status;
            f.n = (uint8_t)nb;
        }
        spi_slave_init();
        if (nfr < NFR) fr[nfr++] = f;
    }
}
