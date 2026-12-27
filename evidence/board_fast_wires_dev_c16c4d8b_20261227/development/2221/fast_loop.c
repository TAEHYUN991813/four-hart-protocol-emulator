// 칩 없이 fast.h 를 스스로 확인하는 프로그램: 내보낸 변화를 같은 선에서 되받아 시각을 견주고, DMA 의 한계와 선 사이의 어긋남을 잼
/*
 * No protocol in here. The chip has no program and drives nothing. After "go" one line for each check:
 *   LOOP pair <ticks> all|half bad=<runs with a wrong wave> of <runs> worst=<ticks>    W0 changes twice in every <ticks>, 100 times: how short a pair may be (all: every own edge recorded, half: the normal setting). inv_f2 needs 22
 *   LOOP bits bad=.. of .. worst=..     W0, 96 random bits of 130 ns with a change in the middle, as inv_f2 sends them
 *   LOOP after the overload, first wrong run: <n>, LOOP bits ...   the same again right after the pairs that are too short
 *   LOOP three bad=.. of .. worst=..    W0 a clock of 340 ns with 152 periods, W2 random data at its rises, W3 low around it, as inv_fs
 *   LOOP moved <ticks> noticed=<0|1>    one edge of the list differs by so many ticks from what was sent: 0 to 2 pass, 3 and more must be noticed (two neighbours are moved, for one of them is recorded)
 *   LOOP w1 n=.. worst=..               a square wave of 22 ticks on W1, recorded: distance of every change from 11 ticks
 *   LOOP zero <ticks>                   when the recorder notes an edge of time 0 (FAST_ZERO)
 *   LOOP skew W0=.. W2=.. W3=..         when an edge of one time comes back on each wire, all on the clock of the three senders, rise and fall
 *   LOOP cost load=.. go=.. wait=.. edges=..  the longest time of each call in us, beside the time it has to wait: a list of 306 entries for three wires (inv_fs)
 *   LOOP rise <ticks>                   W0 let go at the end of a shared frame: from the time of the list to high
 */
#define FAST_PAIR 6u
#include "fast.h"
#include "console.h"

static edge list[420], seen[500];
static uint32_t random_state = 1;
static uint32_t coin(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; random_state ^= random_state << 5; return random_state >> 16 & 1u; }
static uint32_t send(uint32_t length) { fast_go(now() + US(20)); return fast_wait(length); }

static void report(uint32_t bad, uint32_t runs, uint32_t worst) { put_s(" bad="); put_u(bad); put_s(" of "); put_u(runs); put_s(" worst="); put_u(worst); put_nl(); }

static void pairs(uint32_t ticks)
{
    uint32_t bad = 0, worst = 0;
    for (uint32_t run = 0; run < 20; run++) {
        for (uint32_t i = 0; i < 200; i++) { list[i].t = US(2) + (i * ticks + 1u) / 2u; list[i].level = i & 1u; }
        if (fast_load(W0, list, 200)) bad++;
        else { bad += send(US(30)) != 0; if (fast_worst > worst) worst = fast_worst; }
    }
    put_s("LOOP pair "); put_u(ticks); put_s(fast_thin ? " half" : " all"); report(bad, 20, worst);
}

static void bits(uint32_t after)
{
    uint32_t bad = 0, worst = 0, first = 0;
    for (uint32_t run = 0; run < 100; run++) {
        uint32_t n = 0, t = 2000;
        for (uint32_t i = 0; i < 96; i++, t += 130) {
            uint32_t one = i ? coin() : 0;
            list[n].t = NS(t - 65); list[n++].level = !one;
            list[n].t = NS(t); list[n++].level = one;
        }
        list[n].t = NS(t - 65); list[n++].level = W0;
        if (fast_load(W0, list, n)) bad++;
        else { bad += send(US(20)) != 0; if (fast_worst > worst) worst = fast_worst; }
        if (bad && !first) first = run + 1u;
    }
    if (after) { put_s("LOOP after the overload, first wrong run: "); put_u(first); put_s(", "); }
    put_s(fast_thin ? "LOOP bits half" : "LOOP bits all"); report(bad, 100, worst);
}

static void three(void)
{
    uint32_t bad = 0, worst = 0, cost[4] = {0, 0, 0, 0};
    for (uint32_t run = 0; run < 50; run++) {
        uint32_t n = 0;
        tick t[5];
        list[n].t = US(2); list[n++].level = W2;                             /* W3 falls */
        for (uint32_t i = 0; i < 152; i++) {
            uint32_t d = coin() ? W2 : 0;
            list[n].t = NS(7000 + 340 * i); list[n++].level = W0 | d;
            list[n].t = NS(7170 + 340 * i); list[n++].level = d;
        }
        list[n].t = US(60); list[n++].level = W2 | W3;
        t[0] = now();
        if (fast_load(W0 | W2 | W3, list, n)) bad++;
        t[1] = now();
        t[2] = fast_go(t[1]);
        bad += fast_wait(US(70)) != 0;
        t[3] = now();
        (void)fast_edges(W0, seen, 500);
        t[4] = now();
        if (fast_worst > worst) worst = fast_worst;
        t[4] -= t[3]; t[3] -= t[2] + US(70); t[2] -= t[1]; t[1] -= t[0];
        for (uint32_t i = 0; i < 4; i++) if (t[i + 1] > cost[i]) cost[i] = t[i + 1];
    }
    put_s("LOOP three"); report(bad, 50, worst);
    put_s("LOOP cost load="); put_u(cost[0] / 170u + 1u); put_s(" go="); put_u(cost[1] / 170u + 1u); put_s(" wait="); put_u(cost[2] / 170u + 1u); put_s(" edges="); put_u(cost[3] / 170u + 1u); put_nl();
}

static void moved(void)
{
    for (uint32_t d = 0; d < 5; d++) {
        for (uint32_t i = 0; i < 100; i++) { list[i].t = US(2) + i * 20u; list[i].level = i & 1u; }
        put_s("LOOP moved "); put_u(d);
        if (fast_load(W0, list, 100)) { put_s(" list?\n"); continue; }
        fast_go(now() + US(20));
        wait_to(now() + US(20));                     /* all is sent; now the list says something else */
        fast_ccr[0][20] = (uint16_t)(fast_ccr[0][20] + d);
        fast_ccr[0][21] = (uint16_t)(fast_ccr[0][21] + d);
        put_s(" noticed="); put_u(fast_wait(US(25))); put_nl();
    }
}

static void w1_record(void)
{
    uint32_t n, worst = 0;
    F_CR1(F_TIM3) = 0;
    F_CCMR1(F_TIM3) = 6u << 4 | 1u << 3;             /* channel 1, PA6 */
    F_ARR(F_TIM3) = 21; F_CCR(F_TIM3, 1) = 11; F_EGR(F_TIM3) = 1; F_CCER(F_TIM3) = 1;
    F_SMCR(F_TIM3) = 6;
    fast_pin(F_PA, 6, 2, 2);
    fast_go(now() + US(20));
    wait_to(now() + US(13));
    F_CR1(F_TIM3) = 0;                           /* the wave stops before the changes are counted: rises and falls are counted one after the other */
    n = fast_wait(US(15));
    F_CR1(F_TIM3) = 0; F_SMCR(F_TIM3) = 0;
    fast_pin(F_PA, 6, 0, 0);
    put_s("LOOP w1 lost="); put_u(n);
    n = fast_edges(W1, seen, 500);
    for (uint32_t i = 1; i < n; i++) { uint32_t d = seen[i].t - seen[i - 1].t; d = d > 11 ? d - 11 : 11 - d; if (d > worst) worst = d; }
    put_s(" n="); put_u(n); put_s(" worst="); put_u(worst); put_nl();
}

/* one pulse on a wire, its two changes captured by a timer that the same trigger starts */
static void pulse(uint32_t wire, uint32_t tim, uint32_t ch, uint32_t pin, uint32_t function, uint32_t back)
{
    uint32_t rest = fast_rest & wire, r[2];
    for (uint32_t i = 0; i < 2; i++) {               /* i = 0: the change away from rest, 1: back */
        list[0].t = 1000; list[0].level = ~rest; list[1].t = 1600; list[1].level = rest;
        (void)fast_load(wire, list, 2);
        F_CR1(tim) = 0; F_CR2(tim) = 0; F_CNT(tim) = 0; F_ARR(tim) = 0xFFFF; F_CCER(tim) = 0;
        if (ch < 3) F_CCMR1(tim) = 1u << (8 * (ch - 1)); else F_CCMR2(tim) = 1u << (8 * (ch - 3));
        F_EGR(tim) = 1;
        F_CCER(tim) = (1u | ((rest != 0) != i ? 2u : 0)) << (4 * (ch - 1));
        F_SR(tim) = 0;
        F_SMCR(tim) = 6;
        fast_pin(F_PA, pin, 2, function);
        (void)send(US(15));
        r[i] = F_CCR(tim, ch) - list[i].t;
        F_CR1(tim) = 0; F_SMCR(tim) = 0; F_CCER(tim) = 0;
        fast_pin(F_PA, pin, back, 6);
    }
    put_u(r[0]); put_s(","); put_u(r[1]);
}

static void rise(void)
{
    uint32_t n;
    fast_setup(W2 | W3, W0 | W1, W2 | W3);
    list[0].t = US(2); list[0].level = 0; list[1].t = US(3); list[1].level = W0;
    (void)fast_load(W0, list, 2);
    fast_drive(US(2), US(3) - NS(100));
    n = send(US(10));
    put_s("LOOP rise bad="); put_u(n); n = fast_edges(W0, seen, 4); put_s(" n="); put_u(n); put_s(" ticks="); put_u(n == 2 ? seen[1].t - list[1].t : 0); put_nl();
}

int main(void)
{
    fast_setup(W0 | W2 | W3, 0, W0 | W2 | W3);
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) put_s("P loop ready\n");
        else if (get_word(&p, "new")) put_s("ok\n");
        else if (get_word(&p, "x")) put_s("ok 0\n");
        else if (get_word(&p, "go")) {
            static const uint8_t tries[] = {24, 22, 20, 18, 16, 14, 12, 10};
            for (fast_thin = 0; fast_thin < 2; fast_thin++) bits(0);      /* before any pair that is too short for the DMA */
            for (fast_thin = 0; ; fast_thin = 1) {
                for (uint32_t i = 0; i < sizeof tries; i++) pairs(tries[i]);
                bits(1);
                if (fast_thin) break;
            }
            moved();
            put_s("LOOP zero "); put_u(fast_zero); put_nl();
            put_s("LOOP skew W0="); pulse(W0, F_TIM2, 3, 9, 10, 2);
            put_s(" W2="); pulse(W2, F_TIM2, 1, 5, 1, 3);
            fast_setup(W0 | W2 | W3, 0, W0 | W2 | W3);
            fast_pin(F_PA, 7, 3, 0);                   /* PA7 is an input of the same channel as PA4 */
            put_s(" W3="); pulse(W3, F_TIM3, 2, 4, 2, 3);
            put_nl();
            w1_record();
            fast_setup(W0 | W2 | W3, 0, W2 | W3);
            three();
            rise();
            put_s("end 0\n");
        } else put_s("?\n");
    }
}
