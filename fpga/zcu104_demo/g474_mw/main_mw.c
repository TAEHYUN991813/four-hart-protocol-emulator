// 93LC46B Microwire 흉내 칩을 상대로 G474 SPI1 master 가 mw_seq.json 의 명령 순서를 CS active-high 로 보내고 응답 전체를 VCP 로 내는 펌웨어
//
// Wiring of K3 (no change), chip in PADS bit 18: PA5 SCK -> J55-8 -> P2 (CLK), PA7 MOSI ->
// J55-5 -> P0 (DI), PA6 MISO <- J55-7 <- P1 (DO), PA4 GPIO -> J55-2 -> P3 (CS).
// Microwire CS is active HIGH (93LC46B datasheet 2.1): cs_assert() drives PA4 high,
// cs_release() low; PA4 is set low before it becomes an output, so the device sees CS low
// (idle) from reset. SPI1 master, mode 0 (MOSI changes at the CLK fall, MISO is sampled at the
// rise), MSB first, 8 bits, SCK 144 MHz / 2^(MW_BR + 1). A T step: CS high 1 us before the
// first edge, the bytes, half a period, CS low, 2 us. A P step: CS high, 00h bytes until the
// reply byte is FFh (ready) or the count runs out, CS low.
// PA6 has its internal pull-up (about 40 k), so a released DO reads 1 as in the simulation.
// VCP 'm' runs the steps. Lines:
//   "MW <i> <name> T n <bytes>: xx ..." and "MW <i> <name> P polls <k> done <0|1>: xx ...",
//   then "MW END". The G474 judges nothing; judge_mw.py compares the lines with the prediction.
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

#include "seq_mw.h"

#define GPIOA_BSRR_ REG(GPIOA + 0x18)
#define GPIOA_PUPDR REG(GPIOA + 0x0C)
#define LPU_RDR_ REG(LPUART1 + 0x24)

static uint8_t rx[64];
static void delay_cycles(unsigned n) { for (volatile unsigned i = 0; i < n; i++) { } }
static void delay_us(unsigned us) { delay_cycles(us * 30u); }

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}

static void cs_assert(void)  { GPIOA_BSRR_ = 1u << 4; }     // PA4 high: Microwire CS active
static void cs_release(void) { GPIOA_BSRR_ = 1u << 20; }    // PA4 low: CS idle

static void pins_init(void)
{
    RCC_APB2ENR |= 1u << 12;                             // SPI1EN
    cs_release();                                        // PA4 low before it becomes an output
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0xA9u << 8);     // PA4 output, PA5..PA7 alternate
    GPIOA_OSPEEDR |= 0xFFu << 8;
    GPIOA_PUPDR = (GPIOA_PUPDR & ~(3u << 12)) | (1u << 12);         // PA6 pull-up: DO released reads 1, as the simulation's pull-up
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x555u << 20);  // AF5: SCK, MISO, MOSI
}

static void spi_on(void)
{
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);
    SPI1_CR2 = (7u << 8) | (1u << 12);                   // 8-bit data, RXNE at 8 bits
    SPI1_CR1 = (1u << 9) | (1u << 8) | (MW_BR << 3) | (1u << 2);   // SSM, SSI, BR, MSTR; CPOL 0, CPHA 0
    SPI1_CR1 |= 1u << 6;
    delay_us(10);
}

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

static void line(unsigned i, const struct step *s, const char *kind, unsigned k, int done)
{
    puts_("MW "); putdec(i); putc_(' '); puts_(s->name);
    if (kind[0] == 'T') { puts_(" T n "); putdec(s->n); }
    else { puts_(" P polls "); putdec(k); puts_(" done "); putdec((unsigned)done); }
    putc_(':');
    for (unsigned j = 0; j < s->n; j++) { putc_(' '); puthex(rx[j]); }
    puts_("\r\n");
}

static void run(void)
{
    spi_on();
    for (unsigned i = 0; i < MW_N; i++) {
        const struct step *s = &mw_steps[i];
        cs_assert();
        delay_us(1);
        unsigned k = 0; int done = 1;
        if (s->t == 'T') {
            transfer(s->tx, s->n);
        } else {
            do { transfer(s->tx, s->n); k++; done = (rx[s->at] & s->mask) == s->val; } while (!done && k < s->max);
        }
        delay_us(1);
        cs_release();
        delay_us(2);
        line(i, s, s->t == 'T' ? "T" : "P", k, done);
    }
    SPI1_CR1 &= ~(1u << 6);
    puts_("MW END\r\n");
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    pins_init();
    puts_("\r\nG474 SPI1 master for the Microwire 93LC46B (mode 0, CS active high on PA4; 'm' runs)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;
        if ((char)LPU_RDR_ == 'm') run();
    }
}
