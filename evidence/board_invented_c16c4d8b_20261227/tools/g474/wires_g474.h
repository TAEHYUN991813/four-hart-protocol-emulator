// wires.h 의 실제 쪽: PA7, PA6, PA5, PA4 를 레지스터로 직접 움직이고(한 번의 BSRR 쓰기가 보이는 변화 전부) DWT 사이클 계수기로 시간을 잼
/*
 * All wires of the program stay in output mode. "Let go" is open drain with the output bit 1, "driven" is push-pull (OTYPER). So the
 * moment at which a wire changes is always the one write of BSRR, for all wires of a call, whether they were driven or let go before:
 *   let go -> low, low -> let go, low -> high, high -> low   BSRR
 *   let go -> high, high -> let go                           OTYPER, a few ticks beside it: no change of the level unless the other side pulls
 * RM0440: MODER 9.4.1, OTYPER 9.4.2, OSPEEDR 9.4.3, PUPDR 9.4.4, IDR 9.4.5, ODR 9.4.6, BSRR 9.4.7.
 */
#ifndef WIRES_G474_H
#define WIRES_G474_H
#define PA_REG(a) (*(volatile uint32_t *)(0x48000000u + (a)))
#define PA_MODER   PA_REG(0x00)
#define PA_OTYPER  PA_REG(0x04)
#define PA_OSPEEDR PA_REG(0x08)
#define PA_PUPDR   PA_REG(0x0C)
#define PA_IDR     PA_REG(0x10)
#define PA_BSRR    PA_REG(0x18)
#define CYCLES     (*(volatile uint32_t *)0xE0001004u)   /* DWT_CYCCNT, one count a clock */

static uint32_t wires_pp;                                /* port bits of the push-pull wires */

WIRES_FN uint32_t wires_rbit(uint32_t x) { uint32_t r; __asm__("rbit %0, %1" : "=r"(r) : "r"(x)); return r; }
/* mask of wires -> bits of port A: Wk is pin 7 - k */
WIRES_FN uint32_t wires_pins(uint32_t m)
{
    if (__builtin_constant_p(m)) return (m & 1u) << 7 | (m & 2u) << 5 | (m & 4u) << 3 | (m & 8u) << 1;
    return wires_rbit(m & 15u) >> 24;
}
WIRES_FN uint32_t wires_of(uint32_t pins) { return wires_rbit(pins) >> 24 & 15u; }
WIRES_FN uint32_t wires_bsrr(uint32_t mask, uint32_t level) { return wires_pins(mask & level) | wires_pins(mask & ~level) << 16; }

/* Every pin on W0 (PA7, PA9) and W1 (PA6, PA8, PA10) has its internal pull-up on (25 to 55 kOhm each), beside the resistor of the bench: a wire
   that is let go rises a little faster. The ones that drive nothing are inputs, because a pin in analog mode has no pull-up (RM0440 9.3.12). */
#define PULLED 0x3FF000u                                 /* the two mode bits of PA6 to PA10 */
#define PULL_UP 0x155000u                                /* 01 in each of them */
WIRES_FN void wires_setup(uint32_t push_pull, uint32_t open_drain)
{
    uint32_t use = (push_pull | open_drain) & 15u, low = ~use & (W2 | W3), m1 = 0, m3 = PULLED;
    for (uint32_t k = 0; k < 4; k++) if ((use | low) >> k & 1u) { m1 |= 1u << (2 * (7 - k)); m3 |= 3u << (2 * (7 - k)); }
    wires_pp = wires_pins((push_pull & 15u) | low);
    PA_MODER |= m3;                                      /* analog: nothing is driven while the rest is set */
    PA_BSRR = wires_pins(use) | wires_pins(low) << 16;
    PA_OTYPER = (PA_OTYPER & ~wires_pins(low)) | wires_pins(use);
    PA_OSPEEDR = (PA_OSPEEDR & ~m3) | m1;                /* medium speed */
    PA_PUPDR = (PA_PUPDR & ~m3) | PULL_UP;
    PA_MODER = (PA_MODER & ~m3) | m1;                    /* outputs: the used wires let go, the unused W2 and W3 low. PA8 to PA10: inputs */
}

WIRES_FN void wires_set(uint32_t mask, uint32_t level)
{
    PA_BSRR = wires_bsrr(mask, level);
    PA_OTYPER &= ~(wires_pins(mask) & wires_pp);
}

WIRES_FN void wires_free(uint32_t mask)
{
    uint32_t p = wires_pins(mask);
    PA_OTYPER |= p;
    PA_BSRR = p;
}

WIRES_FN uint32_t wires_get(void) { return wires_of(PA_IDR); }

WIRES_FN tick now(void) { return CYCLES; }

WIRES_LOOP void wait_to(tick t) { while ((int32_t)(CYCLES - t) < 0) { } }

WIRES_LOOP uint32_t wait_change(uint32_t mask, uint32_t was, tick until, tick *when)
{
    uint32_t pm = wires_pins(mask), pw = wires_pins(was), p;
    tick t;
    if (was & ~mask & 15u) pw = ~0u;                     /* a bit outside the mask: every look differs */
    do {
        p = PA_IDR & pm;
        t = CYCLES;
        if (__builtin_expect(p != pw, 0)) {
            if (when) *when = t;
            return wires_of(p);
        }
    } while (__builtin_expect((int32_t)(t - until) < 0, 1));
    if (when) *when = until;
    return was;
}

WIRES_LOOP uint32_t record(uint32_t mask, tick quiet, tick until, edge *list, uint32_t max)
{
    uint32_t pm = wires_pins(mask), last = PA_IDR & pm, p, n = 0;
    tick t = CYCLES, end;
    while (n < max) {
        end = (int32_t)(until - (t + quiet)) < 0 ? until : t + quiet;  /* the earlier of the two limits */
        do {
            p = PA_IDR & pm;
            t = CYCLES;
            if (__builtin_expect(p != last, 0)) goto change;
        } while (__builtin_expect((int32_t)(t - end) < 0, 1));
        break;
change:
        last = p;
        list[n].t = t;
        list[n].level = wires_of(p);
        n++;
    }
    return n;
}

#ifdef WIRES_QUICK
/* Lets W0 go and says when it rose, to 2 ticks: eight looks with nothing but their own bit between them, the clock read right before and right
   after all of them (wait_change would need about 25 ticks to its first look, and the wire is high after 14). *when is the middle between the last
   look that showed it low and the first that showed it high. Returns W0, or 0 when it is still low after some 35 ticks: the other side holds it. */
WIRES_FN uint32_t wires_free_rise(tick *when)
{
    uint32_t see = 0, a, b, look;
    wires_free(W0);
#define LOOK_W0 "ldr %[l], [%[p], #16]\n ubfx %[l], %[l], #7, #1\n orr %[s], %[l], %[s], lsl #1\n"      /* 4 ticks: IDR, bit 7 */
    __asm__ volatile("ldr %[a], [%[c], #4]\n" LOOK_W0 LOOK_W0 LOOK_W0 LOOK_W0 LOOK_W0 LOOK_W0 LOOK_W0 LOOK_W0 "ldr %[b], [%[c], #4]\n"
                     : [a] "=&r"(a), [b] "=&r"(b), [l] "=&r"(look), [s] "+&r"(see) : [p] "r"(0x48000000u), [c] "r"(0xE0001000u));
#undef LOOK_W0
    if (!see) return 0;
    *when = a + (((b - a) * ((uint32_t)__builtin_clz(see) - 24u)) >> 3);
    return W0;
}
#endif

/* From the look at the clock that ends wait_to to the write of BSRR: 8 to 9 ticks, and that look comes 0 to 7 late. */
#define PLAY_LEAD 12u
WIRES_LOOP void play(const edge *list, uint32_t n, uint32_t mask)
{
    uint32_t b;
    if (!n) return;
    b = wires_bsrr(mask, list[0].level);
    wait_to(list[0].t - PLAY_LEAD);
    PA_BSRR = b;
    PA_OTYPER &= ~(wires_pins(mask) & wires_pp);
    for (uint32_t k = 1; k < n; k++) {
        b = wires_bsrr(mask, list[k].level);
        wait_to(list[k].t - PLAY_LEAD);
        PA_BSRR = b;
    }
}
#endif
