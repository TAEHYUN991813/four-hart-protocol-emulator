// 둘째 진단판: 'P' 는 원래 순서, 'Q' 는 UG 가 끝난 뒤 CNT 를 쓰는 순서. 둘 다 시작 직전의 CNT(C0)와 첫 update 를 센 때의 TIM3(U1)을 냄
//
// Based on main_autooff2.c (K3b host): the same clock set-up (PLL to 144 MHz, AHB = APB = 144 MHz,
// so the timers count at 144 MHz), the same LPUART1 VCP at 115200 and the same flash settings.
// Two changes of method (PREREG_board_clkfollow 2): the PLL takes the 24 MHz crystal of the Nucleo
// (HSE, X3, UM2505 7.5.1: 20 ppm) when it starts within the timeout, else HSI16 as in
// main_autooff2.c; the banner and the 'I' answer name the source. Build with -DCF_FORCE_HSI for the
// HSI-only image. SPI1 is not used: PA4 and PA7 are inputs with pull-down, PA6 an input.
//
// Pins (K3b wiring, unchanged): PA5 -> chip P2 (J55-8), PA6 <- chip P1 (J87-8, driven by the FPGA
// only while PADS bit 18 is on), PA7 -> P0 and PA4 -> P3 not used (inputs, pull-down).
//   PA5 = TIM2_CH1 (AF1), PA6 = TIM3_CH1 (AF2): DS12288 Rev 6 Table 13 "Alternate function".
//
// VCP commands (one at a time; the host waits for "CF END"):
//   'I'            -> "CF ID CLK HSE24|HSI16 TIMHZ 144000000"
//   'P' digits ';' -> burst: TIM2 CH1 PWM mode 1, ARR = p - 1, CCR1 = h = p / 2 (high first), 65 rising
//                     edges, then low. TIM3 (16 bit, free running) starts from TIM2's TRGO (enable,
//                     ITR1 = tim2_trgo, RM0440 Table 291) and captures both edges on PA6.
//                     TIM2's counter starts at p - 2, so rising edge n (1..65) is at TIM2 time
//                     2 + (n - 1) p ticks; TIM3 runs from the same enable (a fixed lag of a few ticks).
//                     p from 100 to 20000 ticks.
//   'C'            -> TIM3 alone, started by software: capture up to 64 edges on PA6 (the cf_cal image).
// Output of 'P' and 'C' (the G474 judges nothing):
//   "CF RUN P <p> H <h> UPD <updates seen> W <TIM2 CNT when CCR1 was set to 0> L <1: update 66 had already
//    come when CCR1 was set to 0, so a 66th rising edge may have gone out> CAP <n> OVF <0|1> X <edges after the 64th>"
//   "CF CAL CAP <n> OVF <0|1> X <edges after the 64th>"
//   "CF T <n values, 4 hex digits each: TIM3 CCR1 of every captured edge, in order>"
//   "CF END"
// The capture window of 'P' is (65 + 70) p + 100000 ticks from the start, that of 'C' 10,000,000
// ticks; edges after the 64th inside the window are counted in X. Timeouts use the core cycle
// counter (DWT CYCCNT, 144 MHz like the timers).
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC        0x40021000u
#define RCC_CR      REG(RCC + 0x00)
#define RCC_CFGR    REG(RCC + 0x08)
#define RCC_PLLCFGR REG(RCC + 0x0C)
#define RCC_AHB2ENR REG(RCC + 0x4C)
#define RCC_APB1ENR1 REG(RCC + 0x58)
#define RCC_APB1ENR2 REG(RCC + 0x5C)
#define FLASH_ACR   REG(0x40022000u)
#define GPIOA      0x48000000u
#define GPIOA_MODER   REG(GPIOA + 0x00)
#define GPIOA_OSPEEDR REG(GPIOA + 0x08)
#define GPIOA_PUPDR   REG(GPIOA + 0x0C)
#define GPIOA_AFRL    REG(GPIOA + 0x20)
#define LPUART1    0x40008000u
#define LPU_CR1     REG(LPUART1 + 0x00)
#define LPU_BRR     REG(LPUART1 + 0x0C)
#define LPU_ISR     REG(LPUART1 + 0x1C)
#define LPU_ICR     REG(LPUART1 + 0x20)
#define LPU_RDR     REG(LPUART1 + 0x24)
#define LPU_TDR     REG(LPUART1 + 0x28)
// TIM2 (32 bit) and TIM3 (16 bit), RM0440 30.5 register map
#define TIM2 0x40000000u
#define TIM3 0x40000400u
#define T_CR1(t)   REG((t) + 0x00)
#define T_CR2(t)   REG((t) + 0x04)
#define T_SMCR(t)  REG((t) + 0x08)
#define T_SR(t)    REG((t) + 0x10)
#define T_EGR(t)   REG((t) + 0x14)
#define T_CCMR1(t) REG((t) + 0x18)
#define T_CCER(t)  REG((t) + 0x20)
#define T_CNT(t)   REG((t) + 0x24)
#define T_PSC(t)   REG((t) + 0x28)
#define T_ARR(t)   REG((t) + 0x2C)
#define T_CCR1(t)  REG((t) + 0x34)
#define SR_UIF   (1u << 0)
#define SR_CC1IF (1u << 1)
#define SR_CC1OF (1u << 9)
#define OC1M_FORCE_LOW (4u << 4)
#define OC1M_PWM1      (6u << 4)
#define OC1PE          (1u << 3)
// core cycle counter
#define DEMCR      REG(0xE000EDFCu)
#define DWT_CTRL   REG(0xE0001000u)
#define DWT_CYCCNT REG(0xE0001004u)

#define REF_EDGES 65
#define NCAP 140

static const char *clk_name = "HSI16";

static void clock_144mhz(void)
{
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);  // 4 WS, prefetch, I and D cache
    while ((FLASH_ACR & 0xFu) != 4u) { }
    RCC_CR |= 1u << 8;                                   // HSION
    while (!(RCC_CR & (1u << 10))) { }                   // HSIRDY
    uint32_t pll = 2u | (3u << 4) | (72u << 8) | (1u << 24);   // HSI16, M = 4, N = 72, R = 2, PLLREN
#ifndef CF_FORCE_HSI
    RCC_CR |= 1u << 16;                                  // HSEON (crystal, HSEBYP 0)
    for (volatile uint32_t i = 0; i < 400000u && !(RCC_CR & (1u << 17)); i++) { }   // HSERDY, about 0.1 s at 16 MHz
    if (RCC_CR & (1u << 17)) {
        pll = 3u | (5u << 4) | (72u << 8) | (1u << 24);  // HSE 24 MHz, M = 6, N = 72, R = 2: 144 MHz
        clk_name = "HSE24";
    } else {
        RCC_CR &= ~(1u << 16);                           // no crystal: HSE off, HSI16 as main_autooff2.c
    }
#endif
    RCC_PLLCFGR = pll;
    RCC_CR |= 1u << 24;                                  // PLLON
    while (!(RCC_CR & (1u << 25))) { }                   // PLLRDY
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;     // AHB / 2 for the switch above 80 MHz, SW = PLL
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    for (volatile int i = 0; i < 200; i++) { }           // at least 1 us at AHB / 2
    RCC_CFGR &= ~0xF0u;                                  // AHB / 1: 144 MHz (APB1, APB2 / 1: timers at 144 MHz)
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

static void putdec(uint32_t v)
{
    char b[10]; unsigned n = 0;
    do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (n) putc_(b[--n]);
}

static void puthex4(uint32_t v)
{
    static const char h[] = "0123456789abcdef";
    for (int s = 12; s >= 0; s -= 4) putc_(h[(v >> s) & 15]);
}

static char getc_(void)
{
    for (;;) {
        uint32_t isr = LPU_ISR;
        if (isr & (1u << 3)) LPU_ICR = 1u << 3;          // ORE: clear, keep receiving
        if (isr & (1u << 5)) return (char)LPU_RDR;       // RXNE
    }
}

static void pins_timers_init(void)
{
    RCC_APB1ENR1 |= 3u;                                  // TIM2EN, TIM3EN
    // PA4, PA7 input with pull-down (not used); PA5 AF1 TIM2_CH1; PA6 AF2 TIM3_CH1 with pull-down
    GPIOA_PUPDR = (GPIOA_PUPDR & ~(0xFFu << 8)) | (0x82u << 8) | (0x2u << 12);  // PA4 10, PA5 00, PA6 10, PA7 10
    GPIOA_OSPEEDR |= 3u << 10;                           // PA5 very high speed
    GPIOA_AFRL = (GPIOA_AFRL & ~(0xFFu << 20)) | (0x21u << 20);     // PA5 AF1, PA6 AF2
    // TIM2 CH1: output held low (forced inactive) before PA5 becomes alternate
    T_CR1(TIM2) = 0;
    T_CR2(TIM2) = 1u << 4;                               // MMS 001: TRGO = enable
    T_PSC(TIM2) = 0;
    T_CCMR1(TIM2) = OC1M_FORCE_LOW | OC1PE;
    T_CCER(TIM2) = 1u;                                   // CC1E, active high
    // TIM3 CH1: input capture of TI1, both edges, no filter, no prescaler
    T_CR1(TIM3) = 0;
    T_PSC(TIM3) = 0;
    T_ARR(TIM3) = 0xFFFFu;
    T_CCMR1(TIM3) = 1u;                                  // CC1S 01: IC1 = TI1
    T_CCER(TIM3) = 1u | (1u << 1) | (1u << 3);           // CC1E, CC1P and CC1NP: both edges
    GPIOA_MODER = (GPIOA_MODER & ~(0xFFu << 8)) | (0x28u << 8);     // PA4 in, PA5 AF, PA6 AF, PA7 in
    DEMCR |= 1u << 24;                                   // TRCENA
    DWT_CYCCNT = 0;
    DWT_CTRL |= 1u;                                      // CYCCNTENA
}

static uint16_t cap[NCAP];

// TIM3 counter stopped and cleared, flags cleared; sms: 1 = start on TIM2 TRGO (trigger mode)
static void tim3_arm(int sms)
{
    T_CR1(TIM3) = 0;
    T_SMCR(TIM3) = sms ? ((1u << 4) | 6u) : 0u;          // TS 00001 (ITR1 = tim2_trgo), SMS 0110 trigger mode
    T_CNT(TIM3) = 0;
    T_SR(TIM3) = 0;
}

// poll one capture; returns 1 when an edge was taken
static int poll_cap(unsigned *n, unsigned *x, unsigned *ovf)
{
    uint32_t sr = T_SR(TIM3);
    if (!(sr & SR_CC1IF)) return 0;
    uint16_t v = (uint16_t)T_CCR1(TIM3);                 // reading CCR1 clears CC1IF
    if (sr & SR_CC1OF) { *ovf = 1; T_SR(TIM3) = ~SR_CC1OF; }
    if (*n < NCAP) cap[(*n)++] = v; else (*x)++;
    return 1;
}

static void print_caps(unsigned n)
{
    puts_("CF T");
    for (unsigned i = 0; i < n; i++) { putc_(' '); puthex4(cap[i]); }
    puts_("\r\nCF END\r\n");
}

static void burst(uint32_t p, int fix)
{
    uint32_t h = p / 2, upd = 0, w = 0xFFFFFFFFu, late = 0;
    unsigned n = 0, x = 0, ovf = 0;
    T_CR1(TIM2) = 0;
    T_CCMR1(TIM2) = OC1M_FORCE_LOW | OC1PE;
    T_ARR(TIM2) = p - 1;
    T_CCR1(TIM2) = h;
    uint32_t c0 = 0, u1 = 0;
    if (fix) {
        T_SR(TIM2) = 0;
        T_EGR(TIM2) = 1u;
        while (!(T_SR(TIM2) & SR_UIF)) { }               // the update that UG makes has come
        do { T_CNT(TIM2) = p - 2; } while (T_CNT(TIM2) != p - 2);
    } else {
        T_EGR(TIM2) = 1u;
        T_CNT(TIM2) = p - 2;
    }
    T_SR(TIM2) = 0;
    T_CCMR1(TIM2) = OC1M_PWM1 | OC1PE;                   // CNT >= CCR1: the line stays low
    tim3_arm(1);
    uint32_t t0 = DWT_CYCCNT, win = (REF_EDGES + 70u) * p + 100000u;
    c0 = T_CNT(TIM2);
    T_CR1(TIM2) = 1u;                                    // CEN: TRGO starts TIM3
    while (DWT_CYCCNT - t0 < win) {
        if (upd <= REF_EDGES && (T_SR(TIM2) & SR_UIF)) {
            T_SR(TIM2) = ~SR_UIF;
            upd++;
            if (upd == 1) u1 = T_CNT(TIM3);
            if (upd == REF_EDGES) {                     // from update 66 on: no more rising edges
                T_CCR1(TIM2) = 0; w = T_CNT(TIM2);
                if (T_SR(TIM2) & SR_UIF) late = 1;
            }
            if (upd == REF_EDGES + 1) { T_CCMR1(TIM2) = OC1M_FORCE_LOW | OC1PE; T_CR1(TIM2) = 0; }
        }
        poll_cap(&n, &x, &ovf);
    }
    T_CR1(TIM2) = 0;
    T_CCMR1(TIM2) = OC1M_FORCE_LOW | OC1PE;
    T_CR1(TIM3) = 0;
    puts_("CF DBG "); putc_(fix ? 'Q' : 'P'); puts_(" C0 "); putdec(c0); puts_(" U1 "); putdec(u1); puts_("\r\n");
    puts_("CF RUN P "); putdec(p); puts_(" H "); putdec(h); puts_(" UPD "); putdec(upd);
    puts_(" W "); putdec(w); puts_(" L "); putdec(late); puts_(" CAP "); putdec(n); puts_(" OVF "); putdec(ovf);
    puts_(" X "); putdec(x); puts_("\r\n");
    print_caps(n);
}

static void cal(void)
{
    unsigned n = 0, x = 0, ovf = 0;
    tim3_arm(0);
    uint32_t t0 = DWT_CYCCNT;
    T_CR1(TIM3) = 1u;                                    // CEN by software
    while (DWT_CYCCNT - t0 < 10000000u) poll_cap(&n, &x, &ovf);
    T_CR1(TIM3) = 0;
    puts_("CF CAL CAP "); putdec(n); puts_(" OVF "); putdec(ovf); puts_(" X "); putdec(x); puts_("\r\n");
    print_caps(n);
}

int main(void)
{
    clock_144mhz();
    RCC_AHB2ENR |= 1u;                                   // GPIOAEN
    uart_init();
    pins_timers_init();
    puts_("\r\nG474 clkfollow host (TIM2 CH1 PA5 reference, TIM3 CH1 PA6 capture; 'I', 'P'<ticks>';', 'C') CLK ");
    puts_(clk_name); puts_("\r\n");
    for (;;) {
        char c = getc_();
        if (c == 'I') {
            puts_("CF ID CLK "); puts_(clk_name); puts_(" TIMHZ 144000000\r\nCF END\r\n");
        } else if (c == 'C') {
            cal();
        } else if (c == 'P' || c == 'Q') {
            uint32_t p = 0; int bad = 0;
            for (;;) {
                char d = getc_();
                if (d == ';') break;
                if (d < '0' || d > '9' || p > 100000u) bad = 1; else p = p * 10u + (uint32_t)(d - '0');
            }
            if (bad || p < 100u || p > 20000u) { puts_("CF BAD P\r\nCF END\r\n"); continue; }
            burst(p, c == 'Q');
        }
    }
}
