// 칩의 증분 encoder ABZ 출력을 G474 TIM3 encoder 하드웨어(A, B)와 TIM2 외부 클록(Z)으로 세어 VCP 로 내는 계수 펌웨어(보드 실증 폭 넓히기)
//
// Wiring of K3 (no change): chip P0 = A -> J55-5 -> PA7, P1 = B -> J55-7 -> PA6, P2 = Z -> J55-8
// -> PA5 (the chip drives P2 on J55-8 with PADS bit 17).
// - TIM3 in encoder mode, SMS = 0011 (x4: counts on both edges of TI1 and TI2), TI1 = CH1 = PA6
//   (B), TI2 = CH2 = PA7 (A), AF2, no filter, CC1P = CC2P = 0, ARR 0xFFFF. RM0440 Table 296:
//   forward (A leads B) counts down by one per state, reverse counts up.
// - TIM2 in external clock mode 2 on ETR = PA5 (AF2), rising edges: counts the Z pulses.
// The peripherals count in hardware; this firmware only sets them up and reads them.
// VCP commands: 'Z' sets both counters to 0 and prints "ABZ ZERO"; 'C' prints
//   "ABZ CNT <TIM3 CNT, 0..65535> Z <TIM2 CNT>".
// Clock, VCP and the rest are those of ../g474_spi_slave/main.c.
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

static void putdec(unsigned v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}


#define LPU_RDR_   REG(LPUART1 + 0x24)
#define RCC_APB1ENR1 REG(RCC + 0x58)
#define TIM2 0x40000000u
#define TIM3 0x40000400u
#define T_CR1(t)   REG((t) + 0x00)
#define T_SMCR(t)  REG((t) + 0x08)
#define T_CCMR1(t) REG((t) + 0x18)
#define T_CCER(t)  REG((t) + 0x20)
#define T_CNT(t)   REG((t) + 0x24)
#define T_ARR(t)   REG((t) + 0x2C)
#define T_EGR(t)   REG((t) + 0x14)

static void counters_init(void)
{
    RCC_APB1ENR1 |= 3u;                                  // TIM2EN, TIM3EN
    GPIOA_MODER = (GPIOA_MODER & ~(0x3Fu << 10)) | (0x2Au << 10);   // PA5, PA6, PA7 alternate
    GPIOA_AFRL  = (GPIOA_AFRL & ~(0xFFFu << 20)) | (0x222u << 20);  // AF2: TIM2_ETR, TIM3_CH1, TIM3_CH2
    T_ARR(TIM3) = 0xFFFFu;
    T_CCMR1(TIM3) = 1u | (1u << 8);                      // CC1S = 01 (TI1), CC2S = 01 (TI2), no filter
    T_CCER(TIM3) = 0;                                    // CC1P = CC2P = 0
    T_SMCR(TIM3) = 3u;                                   // SMS = 0011: encoder x4
    T_CR1(TIM3) = 1u;                                    // CEN
    T_ARR(TIM2) = 0xFFFFFFFFu;
    T_SMCR(TIM2) = 1u << 14;                             // ECE: external clock mode 2 (ETR), rising, no filter, no prescaler
    T_CR1(TIM2) = 1u;
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    counters_init();
    puts_("\r\nG474 ABZ counter ready (TIM3 encoder x4 on PA6 B, PA7 A; TIM2 ETR on PA5 Z)\r\n");
    for (;;) {
        if (!(LPU_ISR & (1u << 5))) continue;
        char c = (char)LPU_RDR_;
        if (c == 'Z') {
            T_CNT(TIM3) = 0; T_CNT(TIM2) = 0;
            puts_("ABZ ZERO\r\n");
        } else if (c == 'C') {
            unsigned a = T_CNT(TIM3) & 0xFFFFu, z = T_CNT(TIM2);
            puts_("ABZ CNT "); putdec(a); puts_(" Z "); putdec(z); puts_("\r\n");
        }
    }
}
