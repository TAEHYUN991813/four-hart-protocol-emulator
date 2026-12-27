// 놓아 준 선 W0, W1 이 저항만으로 올라가는 시간(5 us 낮게 잡고, 놓고, 0 ~ 0.5 us 뒤에 한 번 읽기를 선마다 2000 번)과 wires.h 의 함수가 걸리는 시간을 재는 프로그램
/*
 * hello -> "P rise ready", new -> "ok", go <s> -> one line for W0, one for W1, six lines SPEED, then "end 8":
 *   RISE W<k> last_low=<ns> first_high=<ns> n=<reads>
 * last_low is the longest time after which the wire still read 0, first_high the shortest one after which it read 1 ("none" if that
 * never happened). The time runs from the write that lets the wire go to the look at the wire.
 *   SPEED <call> least=<ticks> largest=<ticks> simulation=<least>..<largest>
 * A call of wires.h, 1000 times: the ticks (1/144 us) from the time that it was given to its return. For wait_change and record, largest - least + 1
 * is the time from one look to the next. play_late: the time had already passed, with one entry and with two; so their difference is one entry.
 */
#include "wires.h"
#include "console.h"

#define READS 2000

/* The clock is read right behind the write and right before the look. BESIDE: the ticks between these two reads of the clock and the
   write and the look themselves, counted from the assembly (within 3 ticks, 20 ns) and from the costs in sim/iwsim.cpp. */
#ifdef WIRES_SIM
#define BESIDE 9
#define STEPS(k) if (k) wait_to(now() + (k))
#else
#define BESIDE 4
#define STEPS(k) __asm__ volatile(".rept %c0\n\tmov r0, r0\n\t.endr" : : "i"(k))     /* k instructions of one tick each: wait_to looks only every 7 ticks */
#endif

/* A look k ticks later than the earliest possible one. Each k has its own code, so nothing has to be decided behind the write. */
#define LOOK(k) case k: wires_free(wire); let_go = now(); STEPS(k); look = now(); level = wires_get(); break;
#define LOOKS(k) LOOK(k) LOOK(k + 1) LOOK(k + 2) LOOK(k + 3) LOOK(k + 4) LOOK(k + 5) LOOK(k + 6) LOOK(k + 7)

static void put_ns(const char *name, uint32_t ticks)
{
    put_s(name);
    if (ticks == ~0u) put_s("none");
    else put_u((ticks * 1000u + 72u) / 144u);
}

static void measure(uint32_t k)
{
    uint32_t wire = k ? W1 : W0, last_low = ~0u, first_high = ~0u, level = 0, ticks;
    tick let_go = 0, look = 0;
    for (uint32_t n = 0; n < READS; n++) {
        wires_set(wire, 0);
        wait_to(now() + US(5));
        switch (n % 72) { LOOKS(0) LOOKS(8) LOOKS(16) LOOKS(24) LOOKS(32) LOOKS(40) LOOKS(48) LOOKS(56) LOOKS(64) }
        ticks = look - let_go + BESIDE;
        if (level & wire) { if (ticks < first_high) first_high = ticks; }
        else if (last_low == ~0u || ticks > last_low) last_low = ticks;
        wait_to(now() + US(5));
    }
    put_s("RISE W");
    put_u(k);
    put_ns(" last_low=", last_low);
    put_ns(" first_high=", first_high);
    put_s(" n=");
    put_u(READS);
    put_nl();
}

static uint32_t took(uint32_t call)
{
    static edge list[2] = {{0, W0}, {0, W0}};            /* W0 stays let go: nothing changes on the wire */
    static uint32_t n;
    tick when, end, t = now() + 200 + n++ % 97;
    list[0].t = t;
    switch (call) {
    case 0: wait_to(t); end = now(); break;
    case 1: wait_change(W0, W0, t, &when); end = now(); break;
    case 2: record(W0, US(50), t, list, 2); end = now(); break;
    case 3: play(list, 1, W0); end = now(); break;
    case 4: list[0].t = t = now(); play(list, 1, W0); end = now(); break;
    default: list[0].t = list[1].t = t = now(); play(list, 2, W0); end = now();
    }
    return end - t;
}

/* simulation: what this program prints in the co-simulation (sim/run_rise.sh) */
static void speed(uint32_t call, const char *name, const char *simulation)
{
    uint32_t least = ~0u, largest = 0, ticks;
    for (uint32_t n = 0; n < 1000; n++) {
        ticks = took(call);
        if (ticks < least) least = ticks;
        if (ticks > largest) largest = ticks;
    }
    put_s("SPEED ");
    put_s(name);
    put_s(" least=");
    put_u(least);
    put_s(" largest=");
    put_u(largest);
    put_s(" simulation=");
    put_s(simulation);
    put_nl();
}

int main(void)
{
    wires_setup(0, W0 | W1);
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) put_s("P rise ready");
        else if (get_word(&p, "new")) put_s("ok");
        else if (get_word(&p, "go")) {
            measure(0);
            measure(1);
            speed(0, "wait_to", "6..12");
            speed(1, "wait_change", "9..19");
            speed(2, "record", "9..19");
            speed(3, "play", "23..29");
            speed(4, "play_late_1", "55..61");
            speed(5, "play_late_2", "78..84");
            put_s("end 8");
        }
        else put_s("?");
        put_nl();
    }
}
