// NUCLEO-G474RE 의 USART1(글자를 연속으로 보내며 칩이 돌려보낸 글자를 비교), TIM3(encoder 계수), TIM2(PWM 주기와 high 시간 포착)를 VCP 명령으로 쓰는 플래시 실행 펌웨어
/*
 * Built by uart_agent/build.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13): USART1 with TX and RX swapped: TX on PA10 (S1, AF7, push-pull), RX on PA9 (S0, AF7). TIM3_CH1 = PA6 (S1), TIM3_CH2 = PA7 (S0), AF2.
 * TIM2_CH3 = PA9 (S0), AF10. Every pin of the shared lines is analog at the start, after uoff, after enc off and after pwm.
 * Commands:
 *   uart <brr> <8N1|8E1|8O1>                 USART1 on, bit time <brr> periods of PCLK2 = 144 MHz        -> U_CFG ok fmt=.. brr=.. cr1=0x.. cr2=0x.. cr3=0x.. isr=0x..
 *   echo <n> <seed hex> <block> <gap_bits>   sends n characters of xorshift32 in blocks back to back, an idle gap between blocks (0: none),
 *                                            and compares what comes back in order; ends 20 ms after the last character or when all came back
 *                                            -> U_ECHO sent= got= bad= first_bad= pe= fe= ne= ore= us=   (first_bad -1: none; us: first character written to last one received)
 *   ustat                                    -> U_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x..
 *   uoff                                     USART1 off, pins analog                                     -> U_OFF ok
 *   enc on | enc read | enc off              TIM3 counts every edge of both inputs (16 bits)             -> U_ENC on ok | U_ENC cnt=.. dir=<0 up, 1 down> | U_ENC off ok
 *   pwm <n>                                  n periods on S0, both edges captured by TIM2 (32 bits, 144 MHz)
 *                                            -> U_PWM ok periods= pmin= pmax= hmin= hmax= lost=          (timer counts; lost: captures overwritten before they were read)
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* USART1 (RM0440 2.2.2, 40.8.1 to 40.8.13) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
#define CR1_FIFOEN (1u << 29)
#define CR1_M0     (1u << 12)                            /* M[1:0] = 01: 9 bits after the start bit, with PCE = 1 the 9th is the parity (40.8.1, table 376) */
#define CR1_PCE    (1u << 10)
#define CR1_PS     (1u << 9)                             /* 1: odd */
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
#define CR2_SWAP   (1u << 15)                            /* TX and RX pins swapped (40.8.3) */
#define ISR_PE     1u                                    /* the bits of 40.8.9 (FIFO mode); PE, FE and NE have the same places in ICR (40.8.11) */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXFNE  (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXFNF  (1u << 7)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
/* TIM2 and TIM3 (RM0440 2.2.2, 30.5) */
#define TIM2 0x40000000u
#define TIM3 0x40000400u
#define T_CR1(t)   REG((t) + 0x00)
#define T_SMCR(t)  REG((t) + 0x08)
#define T_SR(t)    REG((t) + 0x10)
#define T_CCMR1(t) REG((t) + 0x18)
#define T_CCMR2(t) REG((t) + 0x1C)
#define T_CCER(t)  REG((t) + 0x20)
#define T_CNT(t)   REG((t) + 0x24)
#define T_ARR(t)   REG((t) + 0x2C)
#define T_CCR3(t)  REG((t) + 0x3C)
#define T_CCR4(t)  REG((t) + 0x40)
#define SR_CC3IF   (1u << 3)                             /* 30.5.5: set by a capture, cleared by reading CCR */
#define SR_CC4IF   (1u << 4)
#define SR_CC3OF   (1u << 11)                            /* a capture while CCxIF was still set; cleared by writing 0 */
#define SR_CC4OF   (1u << 12)

#define ECHO_LIMIT_S 600u                                /* the longest echo run */

static int uart_on;

/* one step of xorshift32; the character is the low byte of the new x (sim/uart_model.py has the same) */
static uint32_t next_x(uint32_t x)
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

/* v / d without the 64-bit division of libgcc: this toolchain has it only in ARM state, which a Cortex-M4 cannot run. The result fits in 32 bits. */
static uint32_t div64(uint64_t v, uint32_t d)
{
    uint32_t w[2] = {(uint32_t)(v >> 32), (uint32_t)v}, q = 0, r = 0;
    for (int k = 0; k < 2; k++)
        for (uint32_t m = 1u << 31; m; m >>= 1) { r = (r << 1) | ((w[k] & m) != 0); q <<= 1; if (r >= d) { r -= d; q |= 1u; } }
    return q;
}

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

/* everything off: the timers and USART1 reset, every pin of the shared lines analog */
static void all_off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);   /* USART1RST (7.4.13) */
    RCC_APB1RSTR1 |= 3u; RCC_APB1RSTR1 &= ~3u;           /* TIM2RST, TIM3RST (7.4.11) */
    uart_on = 0;
}

/* par: 0 none, 1 odd, 2 even */
static int uart_cfg(uint32_t brr, int par)
{
    all_off();
    RCC_CCIPR &= ~3u;                                    /* USART1SEL = 00: PCLK2 (7.4.26) */
    U_BRR = brr;                                         /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_CR2 = CR2_SWAP;                                    /* STOP = 00: one stop bit */
    U_CR1 = CR1_FIFOEN | (par ? CR1_M0 | CR1_PCE : 0) | (par == 1 ? CR1_PS : 0);
    U_CR1 |= CR1_UE;                                     /* the bits above are written with UE = 0, TE after UE (40.5.5) */
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    /* TX idles high now (40.5.5): the pins change over without a pulse */
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);   /* push-pull, medium speed (9.4.2, 9.4.3) */
    pin_af(GPIOA, 10, 7); pin_mode(GPIOA, 10, 2);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    t = cyc(); while (cyc() - t < US_CYC(100)) { }       /* the lines settle before the first character */
    uart_on = 1;
    return 1;
}

/* sends and receives at the same time, polling; the FIFOs (8 deep each way) cover the longest pass through the loop */
static void echo(uint32_t n, uint32_t seed, uint32_t block, uint32_t gap_bits)
{
    enum { SEND, LAST_OUT, GAP, REST } st = SEND;
    uint32_t xt = seed, xr = seed, sent = 0, got = 0, bad = 0, first = 0, pe = 0, fe = 0, ne = 0, ore = 0, left = block;
    uint32_t gap = gap_bits * U_BRR, t_mark = 0, last;
    uint64_t total = 0, t_rx = 0;                        /* clocks since the start: the 32-bit counter wraps after 29.8 s */
    int over = 0;
    U_RQR = 1u << 3;                                     /* RXFRQ: drop what came before (40.8.8) */
    U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
    last = cyc();
    for (;;) {
        uint32_t s = U_ISR, now = cyc();
        total += now - last; last = now;
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; }
        if (s & ISR_RXFNE) {
            if (s & (ISR_PE | ISR_FE | ISR_NE)) {        /* the flags of the character in RDR: cleared before it is read, so those of the next one stay */
                pe += s & 1u; fe += (s >> 1) & 1u; ne += (s >> 2) & 1u;
                U_ICR = s & (ISR_PE | ISR_FE | ISR_NE); (void)U_ISR;
            }
            uint32_t c = U_RDR & 0xFFu;                  /* with parity bit 8 is the parity bit (40.8.12) */
            xr = next_x(xr);
            if (c != (xr & 0xFFu) || got >= sent) { if (!bad) first = got; bad++; }
            got++; t_rx = total;
        }
        if (st == SEND) {
            if (s & ISR_TXFNF) {
                xt = next_x(xt); U_TDR = xt & 0xFFu; sent++;
                if (sent == n) st = REST, t_mark = now;
                else if (--left == 0) { left = block; if (gap) st = LAST_OUT; }
            }
        } else if (st == LAST_OUT) {
            if (s & ISR_TC) { st = GAP; t_mark = now; }  /* the stop bit of the block's last character is over */
        } else if (st == GAP) {
            if (now - t_mark >= gap) st = SEND;
        } else {
            if (got >= n) break;
            if (!(s & ISR_TC)) t_mark = now;             /* characters still going out */
            else if (now - t_mark > US_CYC(20000)) break;
        }
        if (total > (uint64_t)ECHO_LIMIT_S * SYSCLK_HZ) { over = 1; break; }
    }
    puts_("U_ECHO"); if (over) puts_(" fail time limit");
    kv(" sent=", sent); kv(" got=", got); kv(" bad=", bad); if (bad) kv(" first_bad=", first); else puts_(" first_bad=-1");
    kv(" pe=", pe); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore); kv(" us=", div64(t_rx, SYSCLK_HZ / 1000000u)); endl();
}

static void enc_on(void)
{
    all_off();
    T_SMCR(TIM3) = 3u;                                   /* SMS = 0011: encoder mode 3, both edges of both inputs (30.4.18, 30.5.3) */
    T_CCMR1(TIM3) = 1u | (1u << 8);                      /* CC1S = 01: TI1, CC2S = 01: TI2, no filter (30.5.7) */
    T_CCER(TIM3) = 0;                                    /* not inverted (30.5.11) */
    T_ARR(TIM3) = 0xFFFFu;
    pin_af(GPIOA, 6, 2); pin_af(GPIOA, 7, 2); pin_mode(GPIOA, 6, 2); pin_mode(GPIOA, 7, 2);
    uint32_t t = cyc(); while (cyc() - t < US_CYC(10)) { }   /* the inputs settle before the counter starts */
    T_CNT(TIM3) = 0;
    T_CR1(TIM3) = 1u;                                    /* CEN */
}

/* the rising edges of S0 go to CCR3, the falling edges to CCR4: a free running 32-bit count of 144 MHz */
static void pwm(uint32_t n)
{
    uint32_t r0 = 0, have = 0, periods = 0, pmin = 0xFFFFFFFFu, pmax = 0, hmin = 0xFFFFFFFFu, hmax = 0, lost = 0;
    all_off();
    T_CCMR2(TIM2) = 1u | (2u << 8);                      /* CC3S = 01: IC3 on TI3, CC4S = 10: IC4 on TI3, no filter, no prescaler (30.5.9) */
    T_CCER(TIM2) = (1u << 8) | (1u << 12) | (1u << 13);  /* CC3E rising, CC4E with CC4P falling (30.5.11) */
    T_ARR(TIM2) = 0xFFFFFFFFu;
    pin_af(GPIOA, 9, 10); pin_mode(GPIOA, 9, 2);
    T_CR1(TIM2) = 1u;
    /* The input reads 0 while the pin is analog (9.3.12), so connecting it while the line is high is captured as a rising edge.
       Wait and drop what was captured: the first edge that counts is a real one. */
    uint32_t t = cyc(); while (cyc() - t < US_CYC(10)) { }
    (void)T_CCR3(TIM2); (void)T_CCR4(TIM2); T_SR(TIM2) = 0;
    t = cyc(); uint32_t t_all = t;
    while (periods < n && cyc() - t < US_CYC(100000) && cyc() - t_all < US_CYC(20000000)) {   /* 100 ms without an edge or 20 s in all end it */
        uint32_t s = T_SR(TIM2), r = 0, f = 0;
        int rise = (s & SR_CC3IF) != 0, fall = (s & SR_CC4IF) != 0;
        if (!rise && !fall) continue;
        if (rise) r = T_CCR3(TIM2);
        if (fall) f = T_CCR4(TIM2);
        t = cyc();
        if (T_SR(TIM2) & (SR_CC3OF | SR_CC4OF)) {        /* read after the data (30.4.7): a capture was overwritten, start again */
            T_SR(TIM2) = ~(SR_CC3OF | SR_CC4OF); lost++; have = 0; continue;
        }
        if (fall && !(rise && (int32_t)(f - r) > 0)) {   /* alone, or before the rising edge read with it */
            if (have) { uint32_t h = f - r0; if (h < hmin) hmin = h; if (h > hmax) hmax = h; }
            fall = 0;
        }
        if (rise) {
            if (have) { uint32_t p = r - r0; if (p < pmin) pmin = p; if (p > pmax) pmax = p; periods++; }
            r0 = r; have = 1;
        }
        if (fall) { uint32_t h = f - r0; if (h < hmin) hmin = h; if (h > hmax) hmax = h; }
    }
    all_off();
    puts_(periods == n ? "U_PWM ok" : "U_PWM fail no edge for 100 ms or 20 s over");
    kv(" periods=", periods); kv(" pmin=", periods ? pmin : 0); kv(" pmax=", pmax); kv(" hmin=", hmax ? hmin : 0); kv(" hmax=", hmax); kv(" lost=", lost); endl();
}

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;          /* USART1EN (7.4.19) */
    RCC_APB1ENR1 |= 3u; (void)RCC_APB1ENR1;              /* TIM2EN, TIM3EN (7.4.17); timer clock = PCLK1 = 144 MHz (APB1 / 1, 7.2.13) */
    all_off();
    puts_("U_INIT ok usart1 tx pa10 rx pa9, tim3 pa6 pa7, tim2 pa9, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "uart")) {
            int par = -1; const char *f = a;
            if (parse_u(&f, &v[0], 10)) { f = skip_sp(f); par = word_is(f, "8N1") ? 0 : word_is(f, "8O1") ? 1 : word_is(f, "8E1") ? 2 : -1; }
            if (par < 0 || v[0] < 16u || v[0] > 65535u) { puts_("U_CFG fail usage: uart <brr 16..65535> <8N1|8E1|8O1>"); endl(); continue; }
            puts_(uart_cfg(v[0], par) ? "U_CFG ok" : "U_CFG fail no TEACK or REACK"); puts_(par == 0 ? " fmt=8N1" : par == 1 ? " fmt=8O1" : " fmt=8E1");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "echo")) {
            if (!uart_on) { puts_("U_ECHO fail no uart command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) ||
                v[0] < 1u || v[0] > 1000000u || !v[1] || !v[2] || v[3] > 10000u) {
                puts_("U_ECHO fail usage: echo <n 1..1000000> <seed hex, not 0> <block> <gap_bits 0..10000>"); endl(); continue; }
            echo(v[0], v[1], v[2], v[3]);
        } else if (word_is(l, "ustat")) {
            kv("U_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "uoff")) {
            all_off(); puts_("U_OFF ok"); endl();
        } else if (word_is(l, "enc") && word_is(a, "on")) {
            enc_on(); puts_("U_ENC on ok"); endl();
        } else if (word_is(l, "enc") && word_is(a, "read")) {
            if (!(T_CR1(TIM3) & 1u)) { puts_("U_ENC fail not on"); endl(); continue; }
            uint32_t c = T_CNT(TIM3), d = (T_CR1(TIM3) >> 4) & 1u;   /* DIR (30.5.1) */
            kv("U_ENC cnt=", c & 0xFFFFu); kv(" dir=", d); endl();
        } else if (word_is(l, "enc") && word_is(a, "off")) {
            all_off(); puts_("U_ENC off ok"); endl();
        } else if (word_is(l, "pwm")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 1u || v[0] > 1000000u) { puts_("U_PWM fail usage: pwm <n 1..1000000>"); endl(); continue; }
            pwm(v[0]);
        } else { puts_("U_ERR unknown command"); endl(); }
    }
}
