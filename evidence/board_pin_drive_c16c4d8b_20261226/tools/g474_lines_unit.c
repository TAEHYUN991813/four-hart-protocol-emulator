// NUCLEO-G474RE 진단 프로그램: 공유 줄 S0/S2/S3 의 G474 쪽 마디를 ADC2 로 표본하고 TIM2 외부 클럭으로 edge 를 셈 (판정 없음)
/*
 * Commands (one line each, one or more answer lines that start with "N_"):
 *   nstat                      -> N_STAT ok ...
 *   edges <0|2|3> <ms>         rising edges on the line in <ms> ms: TIM2 external clock mode 1 (RM0440 30.4.3)
 *                              S0: not available, S2: PA15 = TIM2_CH1 (AF1), S3: PB3 = TIM2_CH2 (AF1)
 *   adc <0|1|2|3> <n>          n samples (up to 2048) of the line, back to back: ADC2, PA7 = IN4 (S0), PA6 = IN3 (S1), PA5 = IN13 (S2),
 *                              PA4 = IN17 (S3); ADC clock HCLK / 4 = 36 MHz, 6.5 + 12.5 cycles = 528 ns a sample
 *   noff                       every pin analog
 */
#include "common.h"

#define RCC_APB1RSTR1_ REG(RCC + 0x38)
#define TIM2     0x40000000u
#define T_CR1    REG(TIM2 + 0x00)
#define T_SMCR   REG(TIM2 + 0x08)
#define T_EGR    REG(TIM2 + 0x14)
#define T_CCMR1  REG(TIM2 + 0x18)
#define T_CCER   REG(TIM2 + 0x20)
#define T_CNT    REG(TIM2 + 0x24)
#define T_PSC    REG(TIM2 + 0x28)
#define T_ARR    REG(TIM2 + 0x2C)
#define ADC2     0x50000100u
#define ADC12_CCR REG(0x50000308u)
#define A_ISR    REG(ADC2 + 0x00)
#define A_CR     REG(ADC2 + 0x08)
#define A_CFGR   REG(ADC2 + 0x0C)
#define A_SMPR1  REG(ADC2 + 0x14)
#define A_SMPR2  REG(ADC2 + 0x18)
#define A_SQR1   REG(ADC2 + 0x30)
#define A_DR     REG(ADC2 + 0x40)

static uint16_t buf[2048];
static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void wait_us(uint32_t us) { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(us)) { } }

static void edges(uint32_t line, uint32_t ms)
{
    RCC_APB1RSTR1_ |= 1u; RCC_APB1RSTR1_ &= ~1u;
    if (line == 2u) { pin_af(GPIOA, 15, 1); pin_mode(GPIOA, 15, 2); }
    else { pin_af(GPIOB, 3, 1); pin_mode(GPIOB, 3, 2); }
    T_CCMR1 = 1u | (1u << 8);                            /* CC1S = 01 (TI1), CC2S = 01 (TI2), no filter */
    T_CCER = 0;                                          /* rising edges */
    T_SMCR = 7u | ((line == 2u ? 5u : 6u) << 4);         /* SMS = 0111 external clock mode 1, TS = 00101 TI1FP1 or 00110 TI2FP2 */
    T_ARR = 0xFFFFFFFFu; T_PSC = 0; T_EGR = 1u; T_CR1 = 1u;
    wait_us(20);
    uint32_t c0 = T_CNT, t0 = cyc();
    while (cyc() - t0 < US_CYC(1000) * ms) { }
    uint32_t c1 = T_CNT;
    T_CR1 = 0; bus_pins_detach();
    kv("N_EDGES s", line); kv(" ms=", ms); kv(" rising=", c1 - c0); endl();
}

static void adc(uint32_t line, uint32_t n)
{
    static const uint8_t ch[4] = {4, 3, 13, 17};
    uint32_t c = ch[line], ovr = 0, lo = 4095, hi = 0, sum = 0, hist[16];
    A_SQR1 = c << 6;                                     /* one conversion, SQ1 */
    A_CFGR = (1u << 13) | (1u << 12);                    /* CONT, OVRMOD */
    A_ISR = 0x7FFu;
    A_CR |= 1u << 2;                                     /* ADSTART */
    uint32_t t0 = cyc();
    for (uint32_t i = 0; i < n; i++) {
        while (!(A_ISR & (1u << 2))) { }
        if (A_ISR & (1u << 4)) { A_ISR = 1u << 4; ovr++; }
        buf[i] = (uint16_t)A_DR;
    }
    uint32_t dt = cyc() - t0;
    A_CR |= 1u << 4; while (A_CR & (1u << 4)) { }        /* ADSTP */
    for (int i = 0; i < 16; i++) hist[i] = 0;
    for (uint32_t i = 0; i < n; i++) { uint32_t v = buf[i]; sum += v; if (v < lo) lo = v; if (v > hi) hi = v; hist[v >> 8]++; }
    kv("N_ADC s", line); kv(" n=", n); kv(" cycles=", dt); kv(" ovr=", ovr); kv(" min=", lo); kv(" max=", hi); kv(" avg=", sum / n);
    puts_(" hist="); for (int i = 0; i < 16; i++) { putu(hist[i]); if (i < 15) putc_(','); } endl();
    for (uint32_t i = 0; i < n && i < 512u; i += 64u) {
        kv("N_RAW s", line); kv(" ", i); putc_(' ');
        for (uint32_t k = i; k < i + 64u && k < n; k++) puthex(buf[k], 3);
        endl();
    }
}

int main(void)
{
    sys_init();
    RCC_APB1ENR1 |= 1u;                                  /* TIM2EN */
    RCC_AHB2ENR |= 1u << 13; (void)RCC_AHB2ENR;          /* ADC12EN */
    ADC12_CCR = 3u << 16;                                /* CKMODE = 11: HCLK / 4 */
    A_CR &= ~(1u << 29); A_CR |= 1u << 28; wait_us(50);  /* DEEPPWD off, ADVREGEN on */
    A_CR |= 1u << 31; while (A_CR & (1u << 31)) { }      /* ADCAL */
    wait_us(5);
    A_ISR = 1u; A_CR |= 1u; while (!(A_ISR & 1u)) { }    /* ADEN, ADRDY */
    A_SMPR1 = 0x09249249u; A_SMPR2 = 0x01249249u;        /* 6.5 cycles, every channel */
    puts_("N_INIT ok"); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[2];
        if (word_is(l, "nstat")) { puts_("N_STAT ok lines"); endl(); }
        else if (word_is(l, "edges") && parse_u(&a, &v[0], 10) && parse_u(&a, &v[1], 10) && (v[0] == 2u || v[0] == 3u) && v[1] <= 1000u) edges(v[0], v[1]);
        else if (word_is(l, "adc") && parse_u(&a, &v[0], 10) && parse_u(&a, &v[1], 10) && v[0] < 4u && v[1] >= 1u && v[1] <= 2048u) adc(v[0], v[1]);
        else if (word_is(l, "noff")) { bus_pins_detach(); puts_("N_OFF ok"); endl(); }
        else { puts_("N_ERR unknown command"); endl(); }
    }
}
