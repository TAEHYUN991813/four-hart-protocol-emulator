// 정답을 아는 시험의 G474 호스트: TIM2 로 SPI 클록을 만들고 DMA 로 MISO 를 정한 순간에 읽으며, 클록 주기와 읽는 순간을 난수로 골라 해시로 봉인한 뒤 칩의 답을 찍고 나서야 봉투를 여는 펌웨어
//
// An SPI master (mode 0) whose reading moment can be moved. The SPI peripheral of the STM32 always
// reads MISO at the SCK rise, so it is not used here:
//   SCK   PA5 = TIM2_CH1 (AF1), PWM mode 2: low from tick 0 to T / 2, high to the end of the bit (T ticks)
//   MISO  PA6 = GPIO input; the compare event of channel 2 at tick S makes DMA1 channel 1 copy GPIOA_IDR
//   MOSI  PA7 = GPIO output; the compare event of channel 3 makes DMA1 channel 2 write GPIOA_BSRR
//   CS    PA4 = GPIO output
// The update event at the end of every bit makes DMA1 channel 3 load the next compare value of channel 1,
// so the last bit is followed by a period without a pulse and the core is not needed for the timing.
// All times are ticks of the 144 MHz timer clock (6.944 ns), which comes from the 24 MHz crystal of the
// Nucleo (clock_144mhz as in main_clkfollow.c). Wiring as K3b: PA7 -> P0, PA6 <- P1, PA5 -> P2, PA4 -> P3.
//
// One search is the traffic of main_autooff2.c (K3b), so the chip's firmware is the same file: a 5-byte
// read, a pause, 48 rounds of a 5-byte read and a 5-byte write of the four bytes just read, and the
// 10-byte result read. CS is high for at least 1 ms before it, which makes the chip start over.
//
// Commands on the VCP (115200), one at a time:
//   I          KA ID CLK HSE24|HSI16 TIMHZ 144000000 SCKSPEED <d>
//   D d        KA SPEED <d>: speed setting of the SCK pin (OSPEEDR, 0 = slowest edges to 3 = fastest). The start value is
//              SCK_SPEED. Used in development run 2 only, to show that the SCK rise itself moves the upper end of the window
//   E ttt      KA EDGE T <T> R <T / 2> S0 <first S> N <per S the number of 40 reads that found SCK high, 2 hex digits>
//              (CS stays high; the host reads its own SCK line, which shows the fixed delay of the DMA)
//   O ttt sss  KA <n> SET <T> <S>, then the CHIP line: a trial with an open setting
//   H          KA <n> SEAL <SHA-256 of the envelope>, then the CHIP line: a trial with a hidden setting.
//              The setting is drawn by the random number generator of the G474 (ka_core.h); in 1 trial of 16
//              the envelope holds a setting that was not used. Nothing printed before V tells which.
//   V          KA <n> ENV <the 16 bytes of the envelope> USED <T> <S>
// CHIP line:   KA <n> CHIP <the 10 bytes of the result read> HOST <48-bit map of the rounds read right> ERR <flags>
// It is printed KA_FIXED_MS after the start of the search, so its time does not tell the setting either.
#include <stdint.h>
#include "ka_core.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC          0x40021000u
#define RCC_CR       REG(RCC + 0x00)
#define RCC_CFGR     REG(RCC + 0x08)
#define RCC_PLLCFGR  REG(RCC + 0x0C)
#define RCC_AHB1ENR  REG(RCC + 0x48)
#define RCC_AHB2ENR  REG(RCC + 0x4C)
#define RCC_APB1ENR1 REG(RCC + 0x58)
#define RCC_APB1ENR2 REG(RCC + 0x5C)
#define RCC_CCIPR    REG(RCC + 0x88)
#define RCC_CRRCR    REG(RCC + 0x98)
#define FLASH_ACR    REG(0x40022000u)
#define GPIOA        0x48000000u
#define GPIOA_MODER   REG(GPIOA + 0x00)
#define GPIOA_OSPEEDR REG(GPIOA + 0x08)
#define GPIOA_IDR_A  (GPIOA + 0x10)
#define GPIOA_BSRR_A (GPIOA + 0x18)
#define GPIOA_BSRR    REG(GPIOA_BSRR_A)
#define GPIOA_AFRL    REG(GPIOA + 0x20)
#define LPUART1      0x40008000u
#define LPU_CR1       REG(LPUART1 + 0x00)
#define LPU_BRR       REG(LPUART1 + 0x0C)
#define LPU_ISR       REG(LPUART1 + 0x1C)
#define LPU_ICR       REG(LPUART1 + 0x20)
#define LPU_RDR       REG(LPUART1 + 0x24)
#define LPU_TDR       REG(LPUART1 + 0x28)
#define TIM2         0x40000000u
#define TIM_CR1       REG(TIM2 + 0x00)
#define TIM_DIER      REG(TIM2 + 0x0C)
#define TIM_SR        REG(TIM2 + 0x10)
#define TIM_EGR       REG(TIM2 + 0x14)
#define TIM_CCMR1     REG(TIM2 + 0x18)
#define TIM_CCMR2     REG(TIM2 + 0x1C)
#define TIM_CCER      REG(TIM2 + 0x20)
#define TIM_CNT       REG(TIM2 + 0x24)
#define TIM_PSC       REG(TIM2 + 0x28)
#define TIM_ARR       REG(TIM2 + 0x2C)
#define TIM_CCR1_A   (TIM2 + 0x34)
#define TIM_CCR1      REG(TIM_CCR1_A)
#define TIM_CCR2      REG(TIM2 + 0x38)
#define TIM_CCR3      REG(TIM2 + 0x3C)
#define OC1M_LOW     (4u << 4)           // forced inactive
#define OC1M_PWM2    (7u << 4)           // low while CNT < CCR1
#define OC1PE        (1u << 3)
#define DIER_UDE     (1u << 8)
#define DIER_CC2DE   (1u << 10)
#define DIER_CC3DE   (1u << 11)
#define DMA1         0x40020000u
#define DMA_ISR       REG(DMA1 + 0x00)
#define DMA_IFCR      REG(DMA1 + 0x04)
#define DMA_CCR(c)    REG(DMA1 + 0x08 + 20u * ((c) - 1u))
#define DMA_CNDTR(c)  REG(DMA1 + 0x0C + 20u * ((c) - 1u))
#define DMA_CPAR(c)   REG(DMA1 + 0x10 + 20u * ((c) - 1u))
#define DMA_CMAR(c)   REG(DMA1 + 0x14 + 20u * ((c) - 1u))
#define DMAMUX_CCR(c) REG(0x40020800u + 4u * ((c) - 1u))      // DMAMUX channel c - 1 feeds DMA1 channel c
#define DMA_EN       1u
#define DMA_M2P      (1u << 4)
#define DMA_MINC     (1u << 7)
#define DMA_P16M16   ((1u << 8) | (1u << 10))
#define DMA_P32M32   ((2u << 8) | (2u << 10))
#define DMA_PL(n)    ((uint32_t)(n) << 12)
#define DMA_TEIFS    ((1u << 3) | (1u << 7) | (1u << 11))     // transfer error of channels 1 to 3
#define RNG          0x50060800u
#define RNG_CR        REG(RNG + 0x00)
#define RNG_SR        REG(RNG + 0x04)
#define RNG_DR        REG(RNG + 0x08)
#define DEMCR         REG(0xE000EDFCu)
#define DWT_CTRL      REG(0xE0001000u)
#define DWT_CYCCNT    REG(0xE0001004u)

#define US(n)        ((uint32_t)(n) * 144u)
#define PA4_LOW      (1u << 20)
#define PA4_HIGH     (1u << 4)
#define PA7(b)       ((b) ? 1u << 7 : 1u << 23)
#define MOSI_AT      20u                 // MOSI changes this many ticks after the SCK fall: away from the update event and from every S
#define NEVER        0xFFFFFFFFu         // compare value of a period without a pulse
#define EXTRA        2u                  // periods the DMA still serves after the last bit, so that no request is left pending
#define NBITS        (8u * 10u)
#define ROUNDS       48u
#define GAP_US       100u
#define KA_FIXED_MS  32u
#ifndef SCK_SPEED
#define SCK_SPEED    3u                  // as main_autooff2.c (K3b)
#endif

static const char *clk_name = "HSI16";
static uint32_t sck_speed;

static void clock_144mhz(void)
{
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  // 4 WS, prefetch, I and D cache
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 8;                                   // HSION
    while (!(RCC_CR & (1u << 10))) { }                   // HSIRDY
    uint32_t pll = 2u | (3u << 4) | (72u << 8) | (1u << 24);   // HSI16, M = 4, N = 72, R = 2, PLLREN
    RCC_CR |= 1u << 16;                                  // HSEON (crystal, HSEBYP 0)
    for (volatile uint32_t i = 0; i < 400000u && !(RCC_CR & (1u << 17)); i++) { }   // HSERDY, about 0.1 s at 16 MHz
    if (RCC_CR & (1u << 17)) {
        pll = 3u | (5u << 4) | (72u << 8) | (1u << 24);  // HSE 24 MHz, M = 6, N = 72, R = 2: 144 MHz
        clk_name = "HSE24";
    }
    RCC_PLLCFGR = pll;
    RCC_CR |= 1u << 24;                                  // PLLON
    while (!(RCC_CR & (1u << 25))) { }                   // PLLRDY
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;     // AHB / 2 for the switch above 80 MHz, SW = PLL
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    for (volatile int i = 0; i < 200; i++) { }           // at least 1 us at AHB / 2
    RCC_CFGR &= ~0xF0u;                                  // AHB / 1: 144 MHz (APB1, APB2 / 1: timers at 144 MHz)
}

static void wait_cycles(uint32_t n) { uint32_t t0 = DWT_CYCCNT; while (DWT_CYCCNT - t0 < n) { } }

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

static void putdec(uint32_t v)
{
    char b[10]; unsigned n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}

static void puthex(const uint8_t *p, unsigned n)
{
    static const char h[] = "0123456789abcdef";
    for (unsigned i = 0; i < n; i++) { putc_(h[p[i] >> 4]); putc_(h[p[i] & 15]); }
}

static char getc_(void)
{
    for (;;) {
        uint32_t isr = LPU_ISR;
        if (isr & (1u << 3)) LPU_ICR = 1u << 3;          // ORE: clear, keep receiving
        if (isr & (1u << 5)) return (char)LPU_RDR;       // RXNE
    }
}

static uint32_t get3(void)                               // three decimal digits; anything else gives 9999
{
    uint32_t v = 0;
    for (int i = 0; i < 3; i++) {
        char c = getc_();
        v = c >= '0' && c <= '9' && v < 1000u ? v * 10u + (uint32_t)(c - '0') : 9999u;
    }
    return v;
}

static uint32_t rnd(void)
{
    while (!(RNG_SR & 1u)) { }                           // DRDY; a seed or clock error stops the trial here (no answer, not a wrong one)
    return RNG_DR;
}

static void rng_init(void)
{
    RCC_CRRCR |= 1u;                                     // HSI48 on
    while (!(RCC_CRRCR & 2u)) { }
    RCC_CCIPR &= ~(3u << 26);                            // CLK48SEL 00: HSI48
    RCC_AHB2ENR |= 1u << 26;
    (void)RCC_AHB2ENR;
    RNG_CR = 1u << 2;                                    // RNGEN
    (void)rnd();
}

static void set_sck_speed(uint32_t d)
{
    sck_speed = d;
    GPIOA_OSPEEDR = (GPIOA_OSPEEDR & ~(3u << 10)) | (d << 10);    // PA5
}

static void pins_timer_dma_init(void)
{
    RCC_APB1ENR1 |= 1u;                                  // TIM2EN
    RCC_AHB1ENR |= 7u;                                   // DMA1EN, DMA2EN, DMAMUX1EN
    (void)RCC_AHB1ENR;
    DEMCR |= 1u << 24;                                   // TRCENA
    DWT_CYCCNT = 0;
    DWT_CTRL |= 1u;                                      // CYCCNTENA
    TIM_CR1 = 0;
    TIM_PSC = 0;
    TIM_CCMR1 = OC1M_LOW | OC1PE;                        // SCK low before PA5 becomes the timer's; channel 2: compare only
    TIM_CCMR2 = 0;                                       // channel 3: compare only
    TIM_CCER = 1u;                                       // CC1E, active high
    GPIOA_BSRR = PA4_HIGH | PA7(0);
    GPIOA_OSPEEDR |= 0xF3u << 8;                         // PA4, PA6, PA7 very high speed, as main_autooff2.c
    set_sck_speed(SCK_SPEED);
    GPIOA_AFRL = (GPIOA_AFRL & ~(0xFu << 20)) | (1u << 20);         // PA5 AF1
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0x49u << 8);     // PA4 output, PA5 alternate, PA6 input, PA7 output
    DMAMUX_CCR(1) = 57; DMA_CPAR(1) = GPIOA_IDR_A;       // TIM2_CH2: read the pins
    DMAMUX_CCR(2) = 58; DMA_CPAR(2) = GPIOA_BSRR_A;      // TIM2_CH3: MOSI
    DMAMUX_CCR(3) = 60; DMA_CPAR(3) = TIM_CCR1_A;        // TIM2_UP: compare value of the period after the next
}

static uint8_t tx[10], rx[10];
static uint16_t pins[NBITS + EXTRA];                     // GPIOA_IDR at every reading moment
static uint32_t mosi[NBITS + EXTRA], cmp[NBITS + EXTRA];
static uint32_t errs;                                    // 1 a request was pending before the start, 2 timeout, 4 DMA counters, 8 DMA bus error

static void dma_start(unsigned c, uint32_t mem, uint32_t n, uint32_t cfg)
{
    DMA_CMAR(c) = mem; DMA_CNDTR(c) = n; DMA_CCR(c) = cfg | DMA_MINC | DMA_EN;
}

// n bytes of tx, MISO into rx, with the setting (t, s). cs = 0 leaves CS high.
static void transfer(unsigned n, uint32_t t, uint32_t s, int cs)
{
    uint32_t nb = 8u * n, all = nb + EXTRA;
    for (uint32_t i = 0; i < all; i++) {
        mosi[i] = i < nb ? PA7((tx[i / 8] >> (7 - i % 8)) & 1) : PA7(0);
        cmp[i] = i + 2 < nb ? t / 2 : NEVER;             // the update at the end of bit i loads the value of bit i + 2
    }
    TIM_CR1 = 0;
    TIM_CCMR1 = OC1M_LOW | OC1PE;
    TIM_ARR = t - 1;
    TIM_CCR1 = t / 2; TIM_CCR2 = s; TIM_CCR3 = MOSI_AT;
    TIM_CNT = 0;
    TIM_SR = 0;
    TIM_EGR = 1u;                                        // UG: the first compare value into the shadow register
    while (!(TIM_SR & 1u)) { }                           // UG clears the counter a few clocks later; wait for its update
    TIM_SR = 0;
    TIM_CCMR1 = OC1M_PWM2 | OC1PE;                       // CNT = 0: SCK stays low; the preload register keeps t / 2 for bit 1
    DMA_IFCR = 0xFFFu;
    dma_start(1, (uint32_t)pins, all, DMA_P16M16 | DMA_PL(3));
    dma_start(2, (uint32_t)mosi, all, DMA_P32M32 | DMA_PL(1) | DMA_M2P);
    dma_start(3, (uint32_t)cmp, all, DMA_P32M32 | DMA_PL(2) | DMA_M2P);
    TIM_DIER = DIER_UDE | DIER_CC2DE | DIER_CC3DE;
    GPIOA_BSRR = mosi[0];
    if (cs) GPIOA_BSRR = PA4_LOW;
    wait_cycles(US(3));                                  // CS to the start of the first bit
    if (DMA_CNDTR(1) != all || DMA_CNDTR(2) != all || DMA_CNDTR(3) != all) errs |= 1u;
    uint32_t t0 = DWT_CYCCNT, limit = (all + 2u) * t + US(10);
    TIM_CR1 = 1u;
    while (DMA_CNDTR(3) > EXTRA)                         // until the update at the end of the last bit: SCK fell and stays low
        if (DWT_CYCCNT - t0 > limit) { errs |= 2u; break; }
    TIM_CR1 = 0;
    TIM_DIER = 0;
    uint32_t left1 = DMA_CNDTR(1), left2 = DMA_CNDTR(2);
    if (left1 > EXTRA || left1 == 0 || left2 > EXTRA || left2 == 0) errs |= 4u;
    if (DMA_ISR & DMA_TEIFS) errs |= 8u;
    for (unsigned c = 1; c <= 3; c++) DMA_CCR(c) = 0;
    wait_cycles(US(2));
    GPIOA_BSRR = PA4_HIGH;
    for (unsigned k = 0; k < n; k++) {
        uint8_t v = 0;
        for (unsigned i = 0; i < 8; i++) v = (uint8_t)(v << 1 | ((pins[8 * k + i] >> 6) & 1));
        rx[k] = v;
    }
}

static void read_cmd(unsigned n, setting_t x)
{
    tx[0] = 0x80;
    for (unsigned i = 1; i < n; i++) tx[i] = 0;
    transfer(n, x.t, x.s, 1);
}

static uint8_t host[6];                                  // bit k: round k read A5 5A C3 3C

static void search(setting_t x)
{
    uint32_t t0 = DWT_CYCCNT;
    errs = 0;
    for (unsigned i = 0; i < 6; i++) host[i] = 0;
    wait_cycles(US(1000));                               // CS high: the chip starts over
    read_cmd(5, x);                                      // the launcher locks on SCK
    wait_cycles(US(2000));
    for (unsigned k = 0; k < ROUNDS; k++) {
        read_cmd(5, x);
        if (rx[1] == 0xA5 && rx[2] == 0x5A && rx[3] == 0xC3 && rx[4] == 0x3C) host[k / 8] |= (uint8_t)(1u << (k % 8));
        wait_cycles(US(GAP_US));
        tx[0] = 0x00;                                    // write: the four bytes as received
        for (unsigned i = 1; i < 5; i++) tx[i] = rx[i];
        transfer(5, x.t, x.s, 1);
        wait_cycles(US(GAP_US));
    }
    read_cmd(10, x);
    while (DWT_CYCCNT - t0 < US(1000u * KA_FIXED_MS)) { }
}

static uint32_t trial;

static void begin_line(void) { puts_("KA "); putdec(trial); putc_(' '); }

static void chip_line(void)
{
    begin_line(); puts_("CHIP "); puthex(rx, 10); puts_(" HOST "); puthex(host, 6);
    puts_(" ERR "); putdec(errs); puts_("\r\n");
}

static void edge(uint32_t t)
{
    uint8_t cnt[41];
    uint32_t r = t / 2;
    errs = 0;
    for (unsigned i = 0; i < 5; i++) tx[i] = 0;
    for (unsigned k = 0; k < 41; k++) {
        transfer(5, t, r - 20u + k, 0);
        cnt[k] = 0;
        for (unsigned i = 0; i < 40; i++) cnt[k] = (uint8_t)(cnt[k] + ((pins[i] >> 5) & 1));
        wait_cycles(US(20));
    }
    puts_("KA EDGE T "); putdec(t); puts_(" R "); putdec(r); puts_(" S0 "); putdec(r - 20u);
    puts_(" N "); puthex(cnt, 41); puts_(" ERR "); putdec(errs); puts_("\r\n");
}

int main(void)
{
    static uint8_t env[16], seal[32];
    static setting_t used, sealed;
    int closed = 0;
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    pins_timer_dma_init();
    rng_init();
    puts_("\r\nKA HOST CLK "); puts_(clk_name); puts_("\r\n");
    for (;;) {
        char c = getc_();
        if (c == 'I') {
            puts_("KA ID CLK "); puts_(clk_name); puts_(" TIMHZ 144000000 SCKSPEED "); putdec(sck_speed); puts_("\r\n");
        } else if (c == 'D') {
            uint32_t d = (uint32_t)(getc_() - '0');
            if (d > 3u) { puts_("KA BAD\r\n"); continue; }
            set_sck_speed(d);
            puts_("KA SPEED "); putdec(d); puts_("\r\n");
        } else if (c == 'E') {
            uint32_t t = get3();
            if (t < T_MIN || t > T_MAX) puts_("KA BAD\r\n"); else edge(t);
        } else if (c == 'O') {
            uint32_t t = get3(), s = get3();
            if (t < T_MIN || t > T_MAX || s < 30u || s > t - 16u) { puts_("KA BAD\r\n"); continue; }
            used.t = (uint16_t)t; used.s = (uint16_t)s; closed = 0;
            trial++;
            begin_line(); puts_("SET "); putdec(t); putc_(' '); putdec(s); puts_("\r\n");
            search(used);
            chip_line();
        } else if (c == 'H') {
            draw_trial(rnd, &used, &sealed);
            envelope(rnd, sealed, env);
            sha256_16(env, seal);
            closed = 1;
            trial++;
            begin_line(); puts_("SEAL "); puthex(seal, 32); puts_("\r\n");
            search(used);
            chip_line();
        } else if (c == 'V') {
            if (!closed) { puts_("KA BAD\r\n"); continue; }
            closed = 0;
            begin_line(); puts_("ENV "); puthex(env, 16); puts_(" USED "); putdec(used.t); putc_(' '); putdec(used.s); puts_("\r\n");
        }
    }
}
