// 빠른 지어낸 프로토콜의 상대 프로그램이 쓰는 함수: 타이머와 DMA 로 선 네 줄의 전송 하나를 통째로 내보내고, 칩이 낸 변화의 시각을 통째로 받아 적음
/*
 * The same program file, unchanged, is built for the microcontroller and for the co-simulation (which runs its machine code).
 * 170 MHz: one tick is 5.88 ns. No interrupts.
 *
 *   W0 = chip P0   W1 = chip P1     1.5 kOhm to 3.3 V: a wire that is let go is high after 0.1 to 0.2 us
 *   W2 = chip P2   W3 = chip P3     only the microcontroller drives them
 *
 * One exchange:
 *   1. fast_load(...)     what your wires do, as a list of levels with times. Time 0 is the start of the exchange.
 *   2. fast_go(at)        starts all of it at the time `at` of now(). The recorder of W0 and W1 starts with it.
 *   3. fast_wait(end)     returns when `end` ticks of the exchange are over, with 0 if nothing went wrong.
 *   4. fast_edges(...)    every change of W0 or W1, on the same time axis as your list.
 * The processor has nothing to do between 2 and 3: timers make and note every edge, the DMA brings and fetches the numbers.
 *
 * How exact it is
 *   sent      every edge lies on a tick. NS() rounds to the nearest one: at most 2.94 ns off. Round the sum, NS(3 * 130), and not the part, 3 * NS(130).
 *   recorded  to one tick, 5.9 ns. When you drive W0, its first edge is the zero of the record: a time that you read is the distance
 *             on the wire from your own edges, whatever the start took. If W0 is shared, every edge of it is in the record. If W0 is yours alone
 *             (push_pull), only every second fall and every second rise is, which fast_wait compares with your list: that spares the DMA.
 *   fast_go   the start is a few ticks late or early against now(), which matters only for the pauses between exchanges.
 */
#ifndef FAST_H
#define FAST_H
#include <stdint.h>

typedef uint32_t tick;                               /* 170 ticks are 1 us; wraps after 25.2 s: use differences only */
#define TICKS_PER_US 170
#define NS(x) ((tick)(((uint32_t)(x) * 17u + 50u) / 100u))      /* ns to ticks, rounded; whole numbers up to 252 ms */
#define US(x) ((tick)((x) * 170))                    /* us to ticks, constants (1.5 is allowed) or whole numbers */

enum { W0 = 1, W1 = 2, W2 = 4, W3 = 8 };             /* masks */
typedef struct { tick t; uint32_t level; } edge;     /* from time t on, the wires have the levels of `level` (bit k = Wk) */

#define FAST_END   US(370)                           /* an exchange, with what you want to record, ends before this */
#ifndef FAST_PAIR
#define FAST_PAIR  20u                               /* ticks from a change away from rest to the next but one, at least (118 ns) */
#endif
#define FAST_PAIRS 420u                              /* times that one wire may leave its rest level in one exchange */
#define FAST_ROOM  512u                              /* rises, and falls, that are recorded on one wire */

/* Call it once, first. push_pull: wires that you always drive. shared: W0 or W1, let go at rest (their rest level is high). rest: the rest levels
   of the push-pull wires. W0 and W1 are recorded in any case. W2 and W3 that you do not name are driven low for good.
   W1 and W3 cannot both be sent (one timer makes them). Calls: inv_f2 (W0, 0, W0), inv_fs (W0 | W2 | W3, 0, W2 | W3), inv_fp (0, W0 | W1, 0). */
static void fast_setup(uint32_t push_pull, uint32_t shared, uint32_t rest);

/* Hands over the list for the wires of mask: at list[k].t they take the levels list[k].level (other bits are not looked at). One call for several
   wires, or one call for each. The times rise; the first one is US(1) or later; at the end every wire is back at rest. A wire without
   a list stays at rest. The list is copied. Returns 0, or why the list cannot be sent (nothing is sent then):
   1 not in order, or two changes of a wire too close; 2 too many changes; 3 a wire is not at rest at the end; 4 too early or too late; 5 not your wire. */
static uint32_t fast_load(uint32_t mask, const edge *list, uint32_t n);

/* Only for shared wires, before fast_go: they are push-pull from `from` to `to`, and open drain (low, or let go) before and after. Each switch comes
   0.03 to 0.25 us after its time. Give the start of your frame as `from`, and as `to` a time early in the last bit: then the last edge of your list lets the low wire
   go, at its exact time. */
static void fast_drive(tick from, tick to);

static tick fast_go(tick at);                        /* returns the time (of now()) that is time 0 of the exchange */

/* 0 = all well. Bit 0: W0 did not do what your list says (then the exchange is worth nothing). Bit 1: the recorder missed an edge. */
static uint32_t fast_wait(tick end);

/* The changes of W0 or W1 up to the last fast_wait, in order: time and level (0 or the mask of the wire). Returns how many. */
static uint32_t fast_edges(uint32_t wire, edge *list, uint32_t max);

/* How many changes the wire has made since the last fast_wait: nobody should have touched it. Look before the next fast_go. */
static uint32_t fast_strays(uint32_t wire);

static uint32_t fast_levels(void);                   /* the four wires now, bit k = Wk */
static inline tick now(void) { return *(volatile uint32_t *)0xE0001004u; }
static __attribute__((unused, noipa)) void wait_to(tick t) { while ((int32_t)(now() - t) < 0) { } }

/* ------------------------------------------------------------------------------------------------------------------------------------
 * How it works (RM0440 28 to 30 timers, 12 DMA, 13 DMAMUX, 9 GPIO). A wire's timer runs in PWM mode 1 with one period for each time that the
 * wire leaves its rest level: rest for CCR ticks, away until the period ends (ARR). Both registers are preloaded. Each update event makes
 * two DMA requests, one for ARR on DMA1 and one for CCR on DMA2 (CCDS = 1), which bring the numbers of the period after the next edge pair. So the DMA
 * may be late by nearly a whole period and no edge moves. The last period has CCR > ARR: rest for ever.
 *   W0 TIM3_CH2 PA7 AF2    W1 TIM2_CH4 PA10 AF10    W2 TIM8_CH1 PA15 AF2    W3 TIM2_CH2 PB3 AF1
 * TIM1 records: PA9 (W0) falls in capture 1, rises in 2; PA10 (W1) rises in 3, falls in 4. TIM1 starts the others by its trigger (ITR0).
 * TIM4 switches OTYPER for shared wires. W1 cannot be recorded while it is sent (PA10 has one function at a time). */
#define F_REG(a)      (*(volatile uint32_t *)(a))
#define F_TIM1 0x40012C00u
#define F_TIM2 0x40000000u
#define F_TIM3 0x40000400u
#define F_TIM4 0x40000800u
#define F_TIM8 0x40013400u
#define F_CR1(t)   F_REG((t) + 0x00u)
#define F_CR2(t)   F_REG((t) + 0x04u)
#define F_SMCR(t)  F_REG((t) + 0x08u)
#define F_DIER(t)  F_REG((t) + 0x0Cu)
#define F_SR(t)    F_REG((t) + 0x10u)
#define F_EGR(t)   F_REG((t) + 0x14u)
#define F_CCMR1(t) F_REG((t) + 0x18u)
#define F_CCMR2(t) F_REG((t) + 0x1Cu)
#define F_CCER(t)  F_REG((t) + 0x20u)
#define F_CNT(t)   F_REG((t) + 0x24u)
#define F_ARR(t)   F_REG((t) + 0x2Cu)
#define F_CCR(t, c) F_REG((t) + 0x30u + 4u * (c))
#define F_BDTR(t)  F_REG((t) + 0x44u)
#define F_PA 0x48000000u
#define F_PB 0x48000400u
#define F_OTYPER   F_REG(F_PA + 0x04u)
/* DMA channel c = 0 to 15: 0 to 7 are channels 1 to 8 of DMA1, 8 to 15 those of DMA2; the same number in the DMAMUX */
#define F_DMA(c)   (0x40020008u + ((c) >> 3) * 0x400u + ((c) & 7u) * 20u)
#define F_DCCR(c)  F_REG(F_DMA(c))
#define F_DNDT(c)  F_REG(F_DMA(c) + 4u)
#define F_DPAR(c)  F_REG(F_DMA(c) + 8u)
#define F_DMAR(c)  F_REG(F_DMA(c) + 12u)
#define F_MUX(c)   F_REG(0x40020800u + 4u * (c))

typedef struct { uint32_t tim, ch, up, cc, a, b; } fast_way;   /* timer, channel, requests of update and compare 1, DMA channels for ARR and CCR */
static const fast_way fast_ways[4] = { {F_TIM3, 2, 65, 61, 0, 8}, {F_TIM2, 4, 60, 56, 3, 11}, {F_TIM8, 1, 53, 49, 4, 12}, {F_TIM2, 2, 60, 56, 3, 11} };
static uint16_t fast_arr[4][FAST_PAIRS + 1], fast_ccr[4][FAST_PAIRS + 1];
static uint32_t fast_n[4];                           /* periods of the list, 0 = none */
static uint16_t fast_cap[4][FAST_ROOM];              /* W0 falls, W0 rises, W1 rises, W1 falls */
static uint32_t fast_had[4];                         /* how many of them belong to the last exchange */
static uint32_t fast_mine, fast_share, fast_rest, fast_own, fast_push, fast_open, fast_pp, fast_od, fast_on;
static tick fast_zero, fast_t0;
static uint32_t fast_worst;                          /* the largest distance of an own edge on W0 from its time in the last exchange, in ticks */
static uint32_t fast_thin = 1;                       /* W0 of the partner alone: 1 edge of 2^fast_thin of each direction is recorded */
#define FAST_ZERO 4u                                 /* the record's time of an edge of the list at 0, to 8 ticks; fast_loop measures it. The exact one comes from the edges on W0 */

static void fast_pin(uint32_t port, uint32_t pin, uint32_t mode, uint32_t af)
{
    volatile uint32_t *r = &F_REG(port + 0x20u + (pin >> 3) * 4u);
    uint32_t s = (pin & 7u) * 4u;
    *r = (*r & ~(15u << s)) | af << s;
    F_REG(port + 0x08u) |= 2u << (2 * pin);          /* high speed */
    F_REG(port) = (F_REG(port) & ~(3u << (2 * pin))) | mode << (2 * pin);
}

static void fast_dma(uint32_t c, uint32_t request, uint32_t reg, const volatile void *mem, uint32_t n, uint32_t mode)
{
    F_DCCR(c) = 0;
    F_MUX(c) = request;
    F_DPAR(c) = reg;
    F_DMAR(c) = (uint32_t)(uintptr_t)mem;
    F_DNDT(c) = n;
    if (n) F_DCCR(c) = mode | 1u;
}
#define F_SEND 0x3690u                               /* to the timer: very high priority, memory 16 bits, register 32, memory address counts */
#define F_NOTE 0x2680u                               /* from the timer: high priority */
#define F_WORD 0x3A10u                               /* one word to OTYPER */

static void fast_setup(uint32_t push_pull, uint32_t shared, uint32_t rest)
{
    uint32_t low = ~push_pull & (W2 | W3);
    fast_share = shared & (W0 | W1);
    fast_mine = (push_pull | fast_share) & 15u;
    fast_rest = (rest & ~fast_share) | fast_share;
    F_CR2(F_TIM1) = 1u << 4;                         /* MMS = 001: the enable bit is the trigger of the others */
    F_ARR(F_TIM1) = 0xFFFFu;
    F_CCMR2(F_TIM1) = 1u | 2u << 8;                  /* capture 3 and 4 from input 3 */
    for (uint32_t k = 0; k < 4; k++) {
        const fast_way *w = &fast_ways[k];
        uint32_t m = 6u << 4 | 1u << 3, s = 4u * (w->ch - 1u);
        if (!(fast_mine >> k & 1u)) continue;
        F_CR1(w->tim) = 1u << 7 | 1u << 2;           /* ARPE; only the end of a period makes requests */
        F_CR2(w->tim) = 1u << 3;                     /* CCDS */
        if (w->ch == 1) F_CCMR1(w->tim) = m;
        else if (w->ch == 2) F_CCMR1(w->tim) = m << 8;
        else F_CCMR2(w->tim) = m << 8;
        F_ARR(w->tim) = 0xFFFEu;
        F_CCR(w->tim, w->ch) = 0xFFFFu;
        F_EGR(w->tim) = 1;
        F_CCER(w->tim) = (1u | (fast_rest >> k & 1u ? 0 : 2u)) << s;
        if (w->tim == F_TIM8) F_BDTR(w->tim) = 1u << 15;
    }
    /* unused W2 and W3: PA5 and PA4 low, as in the slower test. Shared wires: open drain */
    F_REG(F_PA + 0x18u) = ((low & W2 ? 1u << 5 : 0) | (low & W3 ? 1u << 4 : 0)) << 16;
    if (low & W2) { fast_pin(F_PA, 15, 3, 0); fast_pin(F_PA, 5, 1, 0); }
    if (low & W3) { fast_pin(F_PB, 3, 3, 0); fast_pin(F_PA, 4, 1, 0); }
    fast_pp = F_OTYPER & ~(1u << 7 | 1u << 10 | 1u << 15 | 1u << 5 | 1u << 4);
    fast_od = fast_pp | (fast_share & W0 ? 1u << 7 : 0) | (fast_share & W1 ? 1u << 10 : 0);
    F_OTYPER = fast_od;
    F_REG(F_PA + 0x0Cu) = (F_REG(F_PA + 0x0Cu) & ~0x3FF000u) | 0x155000u;      /* pull-ups on PA6 to PA10, as in the slower test */
    fast_pin(F_PA, 6, 0, 0);
    fast_pin(F_PA, 8, 0, 0);
    fast_pin(F_PA, 9, 2, 6);
    fast_pin(F_PA, 10, 2, 6);
    if (fast_mine & W0) fast_pin(F_PA, 7, 2, 2); else fast_pin(F_PA, 7, 0, 0);
    if (fast_mine & W2) fast_pin(F_PA, 15, 2, 2);
    if (fast_mine & W3) fast_pin(F_PB, 3, 2, 1);
}

static __attribute__((unused, noipa)) uint32_t fast_load(uint32_t mask, const edge *list, uint32_t n)
{
    if (mask & ~fast_mine) return 5;
    for (uint32_t k = 0; k < 4; k++) {
        uint32_t rest = fast_rest >> k & 1u, away = 0, m = 0, start = 0, leave = 0, last = 0;
        if (!(mask >> k & 1u)) continue;
        fast_n[k] = 0;
        for (uint32_t i = 0; i < n; i++) {
            uint32_t t = list[i].t;
            if (i && (int32_t)(t - list[i - 1].t) < 0) return 1;
            if (((list[i].level >> k & 1u) != rest) == away) continue;       /* no change of this wire */
            if (t < US(1) || t > FAST_END) return 4;
            if (t < last + 2u) return 1;
            last = t;
            if (!away) { leave = t; away = 1; continue; }
            if (t - start < FAST_PAIR) return 1;
            if (m == FAST_PAIRS) return 2;
            fast_ccr[k][m] = (uint16_t)(leave - start);
            fast_arr[k][m++] = (uint16_t)(t - start - 1u);
            start = t;
            away = 0;
        }
        if (away) return 3;
        if (!m) continue;
        fast_ccr[k][m] = 0xFFFFu;
        fast_arr[k][m++] = 0xFFFEu;
        fast_n[k] = m;
    }
    return 0;
}

static __attribute__((unused)) void fast_drive(tick from, tick to) { fast_push = from; fast_open = to; }

static __attribute__((unused, noipa)) tick fast_go(tick at)
{
    static const uint8_t from[4] = {42, 43, 44, 45}, where[4] = {9, 1, 2, 10};     /* requests of capture 1 to 4, their DMA channels */
    tick t;
    F_CR1(F_TIM1) = 0;
    F_DIER(F_TIM1) = 0;
    F_CNT(F_TIM1) = 0;
    F_CCER(F_TIM1) = 0;                              /* this also sets the prescalers of the captures back */
    F_CCMR1(F_TIM1) = (2u | 1u << 8) | (fast_share & W0 ? 0 : fast_thin * (1u << 2 | 1u << 10));      /* capture 1 and 2 from input 2 */
    F_CCER(F_TIM1) = 1u | 2u | 1u << 4 | 1u << 8 | 1u << 12 | 2u << 12;                               /* 1 and 4: falls */
    F_SR(F_TIM1) = 0;
    fast_on = 0;
    for (uint32_t k = 0; k < 4; k++) {
        const fast_way *w = &fast_ways[k];
        if (!fast_n[k]) continue;
        fast_on |= 1u << k;
        F_CR1(w->tim) = 1u << 7 | 1u << 2;
        F_DIER(w->tim) = 0;
        F_ARR(w->tim) = fast_arr[k][0];
        F_CCR(w->tim, w->ch) = fast_ccr[k][0];
        F_EGR(w->tim) = 1;                           /* the first period is loaded, the second one waits in the preload registers */
        for (uint32_t i = 0; i < 4; i++) (void)F_SR(w->tim);      /* the load takes some clocks: a write to ARR right behind it was taken instead of the first period (board, 27 December, 22:11) */
        F_ARR(w->tim) = fast_arr[k][1];
        F_CCR(w->tim, w->ch) = fast_ccr[k][1];
        F_SR(w->tim) = 0;
        fast_dma(w->a, w->up, w->tim + 0x2Cu, &fast_arr[k][2], fast_n[k] - 2u, F_SEND);
        fast_dma(w->b, w->cc, w->tim + 0x30u + 4u * w->ch, &fast_ccr[k][2], fast_n[k] - 2u, F_SEND);
        F_DIER(w->tim) = 1u << 8 | 1u << 9;          /* UDE, CC1DE */
        F_SMCR(w->tim) = 6;                          /* the trigger of TIM1 sets the enable bit */
    }
    if (fast_on & W1) fast_pin(F_PA, 10, 2, 10);
    if (fast_open) {
        F_CR1(F_TIM4) = 0;
        F_DIER(F_TIM4) = 0;
        F_CNT(F_TIM4) = 0;
        F_ARR(F_TIM4) = 0xFFFFu;
        F_CCR(F_TIM4, 1) = fast_push;
        F_CCR(F_TIM4, 2) = fast_open;
        F_SR(F_TIM4) = 0;
        fast_dma(5, 67, F_PA + 0x04u, &fast_pp, 1, F_WORD);
        fast_dma(13, 68, F_PA + 0x04u, &fast_od, 1, F_WORD);
        F_DIER(F_TIM4) = 1u << 9 | 1u << 10;
        F_SMCR(F_TIM4) = 6;
    }
    for (uint32_t c = 0; c < 4; c++) fast_dma(where[c], from[c], F_TIM1 + 0x34u + 4u * c, fast_cap[c], FAST_ROOM, F_NOTE);
    F_DIER(F_TIM1) = 15u << 9;
    wait_to(at - 6u);
    F_CR1(F_TIM1) = 1;
    t = now();
    fast_t0 = t;
    return t;
}

static uint32_t fast_took(uint32_t c)
{
    static const uint8_t where[4] = {9, 1, 2, 10};
    return FAST_ROOM - F_DNDT(where[c]);
}

/* edge i of one wire from its two lists: the record is in order, so the earlier of the next rise and the next fall comes first */
static uint32_t fast_merge(uint32_t wire, edge *list, uint32_t max, uint32_t zero)
{
    uint32_t r = wire == W0 ? 1 : 2, f = wire == W0 ? 0 : 3, i = 0, j = 0, n = 0;
    while (n < max && (i < fast_had[r] || j < fast_had[f])) {
        uint32_t rise = i < fast_had[r] && (j == fast_had[f] || fast_cap[r][i] < fast_cap[f][j]);
        list[n].t = (rise ? fast_cap[r][i++] : fast_cap[f][j++]) - zero;
        list[n++].level = rise ? wire : 0;
    }
    return n;
}

static __attribute__((unused, noipa)) uint32_t fast_wait(tick end)
{
    uint32_t bad = 0, pushed = fast_on & W1;
    if (pushed) {                                    /* W1 has been sent: its pin listens again as soon as the list is over */
        tick over = 0;
        for (uint32_t i = 0; i + 1u < fast_n[1]; i++) over += fast_arr[1][i] + 1u;
        wait_to(fast_t0 + over + 60u);
        fast_pin(F_PA, 10, 2, 6);
    }
    wait_to(fast_t0 + end);
    for (uint32_t c = 0; c < 4; c++) { fast_had[c] = fast_took(c); if (fast_had[c] >= FAST_ROOM) bad |= 2; }
    if (F_SR(F_TIM1) & 15u << 9) bad |= 2;
    for (uint32_t k = 0; k < 4; k++) if (fast_on >> k & 1u) { F_SMCR(fast_ways[k].tim) = 0; F_CR1(fast_ways[k].tim) = 1u << 7 | 1u << 2; F_DIER(fast_ways[k].tim) = 0; }
    F_SMCR(F_TIM4) = 0;
    F_CR1(F_TIM4) = 0;
    fast_open = 0;
    fast_zero = FAST_ZERO;
    fast_worst = 0;
    fast_own = 0;
    if (fast_on & W0) {                              /* what W0 did against the list. The last edge of a shared wire is a slow rise and is not compared */
        uint32_t rest = fast_rest & 1u, n = fast_n[0] - 1u, at = 0, step = fast_share & W0 ? 1u : 1u << fast_thin, p = 0, q = 0;
        const uint16_t *leave = fast_cap[rest ? 0 : 1], *back = fast_cap[rest ? 1 : 0];
        uint32_t nl = fast_had[rest ? 0 : 1], nb = fast_had[rest ? 1 : 0];
        if (step > 1) {                              /* which one of the first `step` edges was taken */
            while (p < step && p < n && leave[0] - at - fast_ccr[0][p] - FAST_ZERO + 8u > 16u) at += fast_arr[0][p++] + 1u;
            if (p == step || p == n) bad |= 1;
        }
        if (nl < (n - p + step - 1u) / step || nb < (n - p + step - 1u) / step || (!(fast_share & W0) && nl + nb > 2u * ((n - p + step - 1u) / step))) bad |= 1;
        if (!(bad & 1u)) {
            fast_zero = leave[0] - at - fast_ccr[0][p];
            for (uint32_t i = p; i < n; i++) {
                uint32_t start = at;
                int32_t d, e;
                at += fast_arr[0][i] + 1u;
                if ((i - p) % step) continue;
                d = (int32_t)(leave[q] - fast_zero - start - fast_ccr[0][i]);
                e = (int32_t)(back[q++] - fast_zero - at);
                if (d < 0) d = -d;
                if (e < 0) e = -e;
                if ((fast_share & W0) && i + 1u == n) e = 0;
                if ((uint32_t)d > fast_worst) fast_worst = (uint32_t)d;
                if ((uint32_t)e > fast_worst) fast_worst = (uint32_t)e;
            }
            if (fast_worst > 2) bad |= 1;
            fast_own = 2u * q;
        }
    }
    for (uint32_t k = 0; k < 4; k++) fast_n[k] = 0;
    return bad;
}

static __attribute__((unused, noipa)) uint32_t fast_edges(uint32_t wire, edge *list, uint32_t max) { return fast_merge(wire, list, max, fast_zero); }

static __attribute__((unused)) uint32_t fast_strays(uint32_t wire)
{
    return wire == W0 ? fast_took(0) + fast_took(1) - fast_had[0] - fast_had[1] : fast_took(2) + fast_took(3) - fast_had[2] - fast_had[3];
}

static __attribute__((unused)) uint32_t fast_levels(void)
{
    uint32_t a = F_REG(F_PA + 0x10u);
    return (a >> 9 & 1u) | (a >> 10 & 1u) << 1 | (a >> 5 & 1u) << 2 | (a >> 4 & 1u) << 3;
}
#endif
