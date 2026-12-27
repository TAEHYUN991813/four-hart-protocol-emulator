// S0 로 받은 UART 글자를 S1 로 곧바로 되보내는 STM32G474 프로그램: 비트 시간(BRR), 한 비트에 보는 횟수(OVER8), 보는 방법(ONEBIT)을 명령으로 바꾸고, 같은 핀에 온 낮은 펄스의 폭을 타이머로 잼
/*
 * USART1 with its pins exchanged (SWAP): RX = PA9 on S0, TX = PA10 on S1 (AF7, push-pull). The chip sends on S0 and listens on S1.
 * The two other wires, S2 (PA5) and S3 (PA4), are held low the whole time.
 * Clock: 144 MHz from the 24 MHz crystal of the board (startup.c). It is also the clock of USART1 (PCLK2).
 *
 * Commands, one a line (console.h: LPUART1, 115200 baud); one answer a line:
 *   hello                          -> P uart_echo ready
 *   set <brr> <over8> <onebit>     -> ok set brr=.. over8=.. onebit=.. cr1=.. cr2=.. cr3=.. isr=..      starts the echo; the counts are 0 again
 *   stat                           -> ok stat n=.. fe=.. ne=.. pe=.. ore=.. late=..
 *   width                          -> ok width                                                          USART1 off; TIM2 measures every low pulse on PA9
 *   stat (after width)             -> ok stat width n=.. lost=.. min=.. max=.. sum=.. base=.. out=.. h=<32 counts>
 *   off                            -> ok off                                                            both off, S0 and S1 are inputs
 *   n    characters that came in, and as many sent back
 *   ne   characters with the noise flag: the three looks at one of their bits were not alike (RM0440 table 373; never set with ONEBIT = 1)
 *   ore  characters lost because nobody took them; late: characters that had to wait because the send queue was full
 * width: the time from the fall to the rise of S0 at the pin that USART1 listens to, in periods of 144 MHz. A late rise makes a pulse longer
 * here than the chip sent it, and moves every zone by the same time. h has the widths base, base + 1, .., base + 31; out counts all others.
 * lost: pulses that were not measured because the program was too slow. After 65535 pulses it stops counting.
 * brr is the register BRR as it is written. Bit time in clocks: BRR with OVER8 = 0; with OVER8 = 1 half of (BRR[15:4], BRR[2:0] x 2).
 * The echo stops while an answer is printed. The PC asks only when the chip sends nothing.
 */
#include <stdint.h>
#include "console.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC_APB1RSTR1 REG(0x40021038u)
#define RCC_APB2RSTR REG(0x40021040u)
#define RCC_APB1ENR1 REG(0x40021058u)
#define RCC_APB2ENR  REG(0x40021060u)
#define RCC_CCIPR    REG(0x40021088u)
#define PA(a)        REG(0x48000000u + (a))
#define PA_MODER     PA(0x00)
#define PA_OTYPER    PA(0x04)
#define PA_OSPEEDR   PA(0x08)
#define PA_PUPDR     PA(0x0C)
#define PA_BSRR      PA(0x18)
#define PA_AFRH      PA(0x24)
#define CYCLES       REG(0xE0001004u)
/* USART1: RM0440 40.8.1 to 40.8.13 */
#define U(a)   REG(0x40013800u + (a))
#define U_CR1  U(0x00)
#define U_CR2  U(0x04)
#define U_CR3  U(0x08)
#define U_BRR  U(0x0C)
#define U_ISR  U(0x1C)
#define U_ICR  U(0x20)
#define U_RDR  U(0x24)
#define U_TDR  U(0x28)
#define CR1_UE     1u
#define CR1_RE     (1u << 2)
#define CR1_TE     (1u << 3)
#define CR1_OVER8  (1u << 15)
#define CR1_FIFOEN (1u << 29)
#define CR2_SWAP   (1u << 15)
#define CR3_ONEBIT (1u << 11)
#define PE 1u
#define FE (1u << 1)
#define NE (1u << 2)
#define ORE (1u << 3)
#define RXFNE (1u << 5)
#define TXFNF (1u << 7)
#define ACKS ((1u << 21) | (1u << 22))                   /* TEACK, REACK */

/* TIM2, 32 bits at 144 MHz: RM0440 30.5 */
#define T(a)    REG(0x40000000u + (a))
#define T_CR1   T(0x00)
#define T_SR    T(0x10)
#define T_CCMR2 T(0x1C)
#define T_CCER  T(0x20)
#define T_ARR   T(0x2C)
#define T_CCR3  T(0x3C)
#define T_CCR4  T(0x40)
#define CC3IF   (1u << 3)
#define CC4IF   (1u << 4)
#define CCOF    ((1u << 11) | (1u << 12))
#define BINS 32u

static uint32_t on, n, n_fe, n_ne, n_pe, n_ore, n_late;     /* on: 0 nothing, 1 echo, 2 width */
static uint32_t fell, have, w_lost, w_min, w_max, w_sum, w_base, w_out, w_h[BINS];

static void mode(uint32_t pin, uint32_t m) { PA_MODER = (PA_MODER & ~(3u << (2 * pin))) | m << (2 * pin); }      /* 0 input, 1 output, 2 alternate */
static void wait_us(uint32_t us) { uint32_t t = CYCLES; while (CYCLES - t < us * 144u) { } }

/* S0 and S1: inputs with a pull-up beside the resistors of the bench. S2 and S3: low. */
static void wires_rest(void)
{
    PA_BSRR = (1u << 4 | 1u << 5) << 16;
    PA_OTYPER &= ~(1u << 4 | 1u << 5);
    PA_PUPDR = (PA_PUPDR & ~(0x3FFu << 12)) | 0x155u << 12;          /* PA6 to PA10 */
    for (uint32_t p = 6; p <= 10; p++) mode(p, 0);
    mode(4, 1); mode(5, 1);
}

static void all_off(void)
{
    wires_rest();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);           /* USART1 reset */
    RCC_APB1RSTR1 |= 1u; RCC_APB1RSTR1 &= ~1u;                       /* TIM2 reset */
    on = 0;
}

static int uart_set(uint32_t brr, uint32_t over8, uint32_t onebit)
{
    all_off();
    RCC_CCIPR &= ~3u;                                    /* clock of USART1: PCLK2 = 144 MHz */
    U_BRR = brr;
    U_CR2 = CR2_SWAP;
    U_CR3 = onebit ? CR3_ONEBIT : 0;
    U_CR1 = CR1_FIFOEN | (over8 ? CR1_OVER8 : 0);        /* these bits are taken only while UE = 0 */
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = CYCLES;
    while ((U_ISR & ACKS) != ACKS) if (CYCLES - t > 144u * 5000u) return 0;
    PA_AFRH = (PA_AFRH & ~0xFF0u) | 0x770u;              /* PA9, PA10: AF7 */
    PA_OTYPER &= ~(1u << 10);
    PA_OSPEEDR = (PA_OSPEEDR & ~(3u << 20)) | 1u << 20;  /* TX: medium speed */
    mode(10, 2); mode(9, 2);                             /* TX rests high now, so the wire makes no pulse */
    wait_us(1000);
    while (U_ISR & RXFNE) (void)U_RDR;                   /* nothing from before */
    U_ICR = PE | FE | NE | ORE;
    n = n_fe = n_ne = n_pe = n_ore = n_late = 0;
    on = 1;
    return 1;
}

static inline void echo(void)
{
    uint32_t s = U_ISR;
    if (s & ORE) { n_ore++; U_ICR = ORE; }
    if (!(s & RXFNE)) return;
    if (s & (PE | FE | NE)) {                            /* the flags of the character that is read next: cleared before, so those of the one behind it stay */
        n_pe += s & 1u; n_fe += s >> 1 & 1u; n_ne += s >> 2 & 1u;
        U_ICR = s & (PE | FE | NE); (void)U_ISR;
    }
    uint32_t c = U_RDR & 0xFFu;
    if (!(U_ISR & TXFNF)) { n_late++; while (!(U_ISR & TXFNF)) { } }
    U_TDR = c;
    n++;
}

/* PA9 is channel 3 of TIM2 (AF10). Its rises go to CCR3, its falls to CCR4. */
static void width_start(void)
{
    all_off();
    T_CCMR2 = 1u | (2u << 8);                            /* CC3S = 01 and CC4S = 10: both take TI3, no filter */
    T_CCER = (1u << 8) | (1u << 12) | (1u << 13);        /* CC3 at the rise, CC4 at the fall */
    T_ARR = 0xFFFFFFFFu;
    PA_AFRH = (PA_AFRH & ~0xF0u) | 0xA0u;
    mode(9, 2);
    T_CR1 = 1u;
    wait_us(1000);
    (void)T_CCR3; (void)T_CCR4; T_SR = 0;                /* an edge from switching the pin does not count */
    n = have = w_lost = w_max = w_sum = w_base = w_out = 0; w_min = 0xFFFFFFFFu;
    for (uint32_t k = 0; k < BINS; k++) w_h[k] = 0;
    on = 2;
}

static void pulse(uint32_t w)
{
    if (!have || n >= 65535u) return;
    if (!n) w_base = w > BINS / 2 ? w - BINS / 2 : 0;
    n++; w_sum += w;
    if (w < w_min) w_min = w;
    if (w > w_max) w_max = w;
    if (w - w_base < BINS) w_h[w - w_base]++; else w_out++;
}

static inline void width(void)
{
    uint32_t s = T_SR, r = 0, f = 0, rise = s & CC3IF, fall = s & CC4IF;
    if (!rise && !fall) return;
    if (rise) r = T_CCR3;                                /* reading takes the flag away */
    if (fall) f = T_CCR4;
    if (T_SR & CCOF) { T_SR = ~CCOF; w_lost++; have = 0; return; }        /* an edge came before the last one was read */
    if (rise && fall && (int32_t)(r - f) > 0) { fell = f; have = 1; fall = 0; }       /* a whole pulse since the last look */
    if (rise) { pulse(r - fell); have = 0; }
    if (fall) { fell = f; have = 1; }
}

static void kv(const char *k, uint32_t v) { put_s(k); put_u(v); }
static void kx(const char *k, uint32_t v) { put_s(k); put_x(v, 8); }

int main(void)
{
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;          /* USART1 */
    RCC_APB1ENR1 |= 1u; (void)RCC_APB1ENR1;              /* TIM2 */
    all_off();
    for (;;) {
        while (!line_poll())
            for (uint32_t k = 0; k < 4; k++) { if (on == 1) echo(); else if (on == 2) width(); }
        const char *l = line_get();
        uint32_t brr, over8, onebit;
        if (get_word(&l, "hello")) put_s("P uart_echo ready");
        else if (get_word(&l, "set")) {
            if (!get_u(&l, &brr) || !get_u(&l, &over8) || !get_u(&l, &onebit) || brr < 16u || brr > 0xFFFFu || over8 > 1u || onebit > 1u ||
                (over8 && (brr & 8u))) { put_s("error usage: set <brr 16..65535> <over8 0|1> <onebit 0|1>; bit 3 of brr is 0 with over8"); put_nl(); continue; }
            put_s(uart_set(brr, over8, onebit) ? "ok set" : "error USART1 does not start");
            kv(" brr=", U_BRR); kv(" over8=", U_CR1 >> 15 & 1u); kv(" onebit=", U_CR3 >> 11 & 1u);
            kx(" cr1=", U_CR1); kx(" cr2=", U_CR2); kx(" cr3=", U_CR3); kx(" isr=", U_ISR);
        } else if (on == 2 && get_word(&l, "stat")) {
            kv("ok stat width n=", n); kv(" lost=", w_lost); kv(" min=", w_min); kv(" max=", w_max); kv(" sum=", w_sum); kv(" base=", w_base); kv(" out=", w_out);
            for (uint32_t k = 0; k < BINS; k++) kv(k ? "," : " h=", w_h[k]);
        } else if (get_word(&l, "stat")) {
            kv("ok stat n=", n); kv(" fe=", n_fe); kv(" ne=", n_ne); kv(" pe=", n_pe); kv(" ore=", n_ore); kv(" late=", n_late);
        } else if (get_word(&l, "width")) { width_start(); put_s("ok width"); }
        else if (get_word(&l, "off")) { all_off(); put_s("ok off"); }
        else put_s("error unknown command");
        put_nl();
    }
}
