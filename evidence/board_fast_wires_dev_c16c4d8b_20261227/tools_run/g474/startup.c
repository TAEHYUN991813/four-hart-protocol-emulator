// 상대 장치 프로그램의 시작 코드(느린 시험 것에서 클럭 170 MHz 와 타이머, DMA 클럭만 바꿈): 벡터 표, 프로그램을 CCM SRAM 으로 복사, 170 MHz 클럭(HSE 24 MHz), 공용 선의 모든 핀을 아날로그로, LPUART1 115200, 사이클 계수기를 켠 뒤 main 을 부름
/* The clock and the serial line are the ones of the earlier board tests (RM0440: RCC 7.4, FLASH_ACR 3.7.1, LPUART 41). */
#include <stddef.h>
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC           0x40021000u
#define RCC_CR        REG(RCC + 0x00)
#define RCC_CFGR      REG(RCC + 0x08)
#define RCC_PLLCFGR   REG(RCC + 0x0C)
#define RCC_AHB1ENR   REG(RCC + 0x48)
#define RCC_AHB2ENR   REG(RCC + 0x4C)
#define RCC_APB1ENR1  REG(RCC + 0x58)
#define RCC_APB1ENR2  REG(RCC + 0x5C)
#define RCC_APB2ENR   REG(RCC + 0x60)
#define FLASH_ACR     REG(0x40022000u)
#define PWR_CR3       REG(0x40007008u)
#define PWR_CR5       REG(0x40007080u)
#define GPIOA 0x48000000u
#define GPIOB 0x48000400u
#define G_MODER(p)    REG((p) + 0x00)
#define G_PUPDR(p)    REG((p) + 0x0C)
#define G_AFRL(p)     REG((p) + 0x20)
#define LPUART1       0x40008000u
#define LPU_CR1       REG(LPUART1 + 0x00)
#define LPU_BRR       REG(LPUART1 + 0x0C)
#define DEMCR         REG(0xE000EDFCu)
#define DWT_CTRL      REG(0xE0001000u)
#define DWT_CYC       REG(0xE0001004u)
#define SCB_VTOR      REG(0xE000ED08u)

extern uint32_t _sifast, _sfast, _efast, _sidata, _sdata, _edata, _sbss, _ebss, _estack;
extern const void *const vectors[16];
int main(void);

/* Code that runs before the program is in the CCM SRAM: it stays in the flash, and the compiler makes no memcpy of its loops. */
#define BOOT __attribute__((section(".boot"), optimize("no-tree-loop-distribute-patterns")))

BOOT static void pin_mode(uint32_t port, uint32_t pin, uint32_t mode)       /* 2 alternate, 3 analog */
{
    G_MODER(port) = (G_MODER(port) & ~(3u << (2 * pin))) | mode << (2 * pin);
}

/* Every pin of the four shared lines analog (nothing driven, no pull), until fast_setup takes its own and pulls W0 and W1 up.
   S0: PA7, PA9. S1: PA6, PA10, PA8. S2: PA5, PA15. S3: PA4, PB3. Also PB5 and PB13. PA13 and PA14 (SWD) are never touched. */
BOOT static void pins_detach(void)
{
    static const uint8_t pa[] = {4, 5, 6, 7, 8, 9, 10, 15}, pb[] = {3, 5, 13};
    for (uint32_t i = 0; i < sizeof pa; i++) { G_PUPDR(GPIOA) &= ~(3u << (2 * pa[i])); pin_mode(GPIOA, pa[i], 3); }
    for (uint32_t i = 0; i < sizeof pb; i++) { G_PUPDR(GPIOB) &= ~(3u << (2 * pb[i])); pin_mode(GPIOB, pb[i], 3); }
}

BOOT static void system_start(void)
{
    SCB_VTOR = (uint32_t)vectors;
    RCC_APB1ENR1 |= 1u << 28;                            /* PWREN */
    PWR_CR3 |= 1u << 14;                                 /* UCPD1_DBDIS: no 5.1 kOhm pull-down on PB4/PB6 */
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  /* 4 wait states, prefetch, caches */
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 16;                                  /* HSEON: 24 MHz crystal, 20 ppm */
    while (!(RCC_CR & (1u << 17))) { }
    RCC_CR &= ~(1u << 24);                               /* PLL off before it is changed */
    while (RCC_CR & (1u << 25)) { }
    RCC_PLLCFGR = 3u | (5u << 4) | (85u << 8) | (1u << 24);   /* HSE, M = 6, N = 85: VCO 340 MHz, R = 2: 170 MHz, PLLREN */
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & (1u << 25))) { }
    RCC_CFGR = (RCC_CFGR & ~0xF0u) | (8u << 4);          /* AHB / 2, then range 1 boost mode, then the switch (RM0440 6.1.5) */
    PWR_CR5 &= ~(1u << 8);                               /* R1MODE = 0: needed above 150 MHz */
    RCC_CFGR = (RCC_CFGR & ~3u) | 3u;                    /* SW = PLL */
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    DEMCR |= 1u << 24; DWT_CYC = 0; DWT_CTRL |= 1u;
    while (DWT_CYC < 300u) { }                           /* at least 1 us at AHB / 2 */
    RCC_CFGR &= ~0xF0u;                                  /* AHB / 1: 170 MHz, APB1 = APB2 = 170 MHz */
    RCC_AHB1ENR |= 7u;                                   /* DMA1, DMA2, DMAMUX1 */
    RCC_APB1ENR1 |= 7u;                                  /* TIM2, TIM3, TIM4 */
    RCC_APB2ENR |= 1u << 11 | 1u << 13;                  /* TIM1, TIM8 */
    RCC_AHB2ENR |= 3u;                                   /* GPIOA, GPIOB */
    (void)RCC_AHB2ENR;
    pins_detach();
    RCC_APB1ENR2 |= 1u;                                  /* LPUART1, kernel clock PCLK1 (CCIPR reset value) */
    (void)RCC_APB1ENR2;
    G_AFRL(GPIOA) = (G_AFRL(GPIOA) & ~0xFF00u) | 0xCC00u; /* PA2 TX, PA3 RX: AF12 */
    pin_mode(GPIOA, 2, 2); pin_mode(GPIOA, 3, 2);
    LPU_BRR = 377778u;                                   /* 256 * 170 MHz / 115200 */
    LPU_CR1 = 1u << 29;                                  /* FIFOEN: 8 characters, only with UE = 0 */
    LPU_CR1 |= (1u << 3) | (1u << 2) | 1u;               /* TE, RE, UE */
}

/* the four functions that the compiler may call by itself */
#define PLAIN __attribute__((used, optimize("no-tree-loop-distribute-patterns")))
PLAIN void *memcpy(void *d, const void *s, size_t n) { uint8_t *a = d; const uint8_t *b = s; while (n--) *a++ = *b++; return d; }
PLAIN void *memset(void *d, int c, size_t n) { uint8_t *a = d; while (n--) *a++ = (uint8_t)c; return d; }
PLAIN void *memmove(void *d, const void *s, size_t n)
{
    uint8_t *a = d; const uint8_t *b = s;
    if (a < b) while (n--) *a++ = *b++;
    else while (n--) a[n] = b[n];
    return d;
}
PLAIN int memcmp(const void *p, const void *q, size_t n)
{
    const uint8_t *a = p, *b = q;
    for (; n--; a++, b++) if (*a != *b) return *a - *b;
    return 0;
}

BOOT void Reset_Handler(void)
{
    uint32_t *s = &_sifast;
    for (uint32_t *d = &_sfast; d < &_efast; ) *d++ = *s++;
    s = &_sidata;
    for (uint32_t *d = &_sdata; d < &_edata; ) *d++ = *s++;
    for (uint32_t *d = &_sbss; d < &_ebss; ) *d++ = 0;
    __asm__ volatile("dsb\n\tisb");
    system_start();
    main();
    for (;;) { }
}
BOOT static void Default_Handler(void) { for (;;) { } }
__attribute__((section(".isr_vector"), used))
const void *const vectors[16] = {
    &_estack, Reset_Handler, Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, 0, 0, 0, 0, Default_Handler, Default_Handler, 0, Default_Handler, Default_Handler,
};
