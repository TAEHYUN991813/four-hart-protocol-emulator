// inv_fd 의 상대(partner) 프로그램: SEL, CK, PD 로 전송을 만들고, 노드가 당기는 ND(응답 표시, 응답 비트, 놓는 시각)를 시각과 함께 적음
/*
 * Written from specs/fd/spec.md alone. ND = W0 (nodes pull it low, this program only looks), CK = W1, PD = W2, SEL = W3.
 * The text names the wires SEL P0, CK P1, PD P2, ND P3; INTERFACE.md section 3 puts them on W3, W1, W2, W0.
 *
 * x <gap ns> <lead ns> <looks> <pd ticks> <high ticks> <clocks> <tail ns> <back ns> <hold ns> <second ns> <second clocks> <bits>
 *   <second bits>          one transfer; lists/fd.py explains the fields
 *
 * r <k> <fall> <low> <before> <nd> <second nd> <lead> <high min> <high max> <low min> <low max> <changes> <time> <level> <blind> ...
 *   <early> <when>         (all times in ticks of 1/144 us)
 *   fall      SEL fall, counted from "go"; low: how long SEL was low
 *   before    ND at the last look before SEL fell (1 = high)
 *   nd        ND right after each CK fall, the first bit is the lowest; second nd: the same for the clocks after a missing end
 *   lead      the shortest time that was left when the program was ready for its next change: before each CK rise of the exact clocks, and
 *             at each call of play() for the end of the transfer (from 45 ticks on play() is exact)
 *   high ...  the shortest and the longest CK half between two clock edges, high or low, read back (only if <looks> is 1). The two pairs
 *             hold the same
 *   changes   of ND outside the clocks, from this SEL fall to the next one. The first four with their time after SEL fell, the level
 *             then, and how long before that look the wire was last seen unchanged
 *   early     (only if <looks> is 1) ND about 0.15 us after each CK rise, as nd; not looked at (0) where PD changes at this bit
 *   when      (only if <looks> is 1) for the first 65 bits one byte: the time of the look that found ND changed, counted from
 *             up to 10 ticks after the CK rise, an even number; 00 = no change seen up to the last look, 74 to 85 ticks after the CK rise
 */
#include "wires.h"
#include "console.h"

enum { ND = W0, CK = W1, PD = W2, SEL = W3, MINE = CK | PD | SEL };
enum { MAX_X = 330, POOL = 24000, BYTES = 5000, BITS = 184, SECOND = 64, KEPT = 65, NOTES = 4 };
#define AHEAD 150                                   /* ticks before a change of mine: here the watching ends */
#define AHEAD_CK 210                                /* the same before the first CK rise */

typedef struct {                                    /* a transfer of the list */
    tick gap, lead, tail, back, hold, second;
    uint16_t bits;                                  /* where its bits begin in bytes[], those after a missing end behind them */
    uint16_t at;                                    /* the same in pool[] */
    uint8_t clocks, second_clocks, pd, high, looks;
} plan;

typedef struct {                                    /* what came of it */
    tick fall, low, note_t[NOTES];
    uint16_t note_blind[NOTES], lead;
    uint8_t note_level[NOTES];
    uint8_t notes, before, high_min, high_max, low_min, low_max;
} result;

static plan plans[MAX_X];
static result results[MAX_X], nobody;               /* nobody: what happens before the first transfer */
static uint8_t bytes[BYTES];                        /* the bits of the list */
/* One byte for each clock. Before it: 1 = PD changes at this clock, 2 = the bit. After it: 80 = ND at the CK fall, 40 = ND at the early look,
   and half the time of the look that found ND changed. */
static uint8_t pool[POOL + 1];
static uint32_t count, used, clocks, done, seconds; /* used: of bytes[]; clocks: of pool[] */
static tick right_time[BITS + 1];                   /* the CK rise of bit k after that of bit 0 */

static result *r;                                   /* the transfer that runs, or ran last */
static tick sel_fell;
static uint32_t seen;                               /* ND at the last look */
static tick seen_at;                                /* the time of that look */
static uint32_t pd;                                 /* PD now: PD or 0 */

/* ---- ND between the clocks ---- */

static void note(uint32_t lv, tick t, tick call)
{
    uint32_t n = r->notes;
    if (n < NOTES) {
        /* Found by the first look of the call: the change may be as old as the look before it. */
        tick blind = t - call < 30 ? t - seen_at : 14;
        r->note_t[n] = t - sel_fell;
        r->note_level[n] = (uint8_t)lv;
        r->note_blind[n] = (uint16_t)(blind > 60000 ? 60000 : blind);
    }
    if (n < 255)
        r->notes = (uint8_t)(n + 1);
    seen = lv;
}

static void watch(tick until)
{
    for (;;) {
        tick t, call = now();
        uint32_t lv = wait_change(ND, seen, until, &t);
        if (lv == seen)
            break;
        note(lv, t, call);
        seen_at = t;
    }
    seen_at = until;
}

static void my_changes(const edge *e, uint32_t n, uint32_t mask)
{
    int32_t lead = (int32_t)(e[0].t - now());
    play(e, n, mask);
    lead = lead < 0 ? 0 : lead;
    r->lead = (uint16_t)(lead < r->lead ? lead : r->lead);
}

/* ---- the clocks ---- */

/* All changes in a transfer have fixed times, counted from its first CK rise: so the time that this program needs between them never adds up.
   There is no time for calls between two changes: until() is wait_to() without the call. In the last ticks it looks at the clock every 4 or 5
   ticks, and CK changes 6 to 10 ticks after the last look: LATE takes this off. A change of PD needs 7 ticks more. */
enum { LATE = 10 };

static inline int before(tick t)
{
    return (now() - t) >> 31;
}

static inline void until(tick t)
{
    while (before(t - 16))
        ;
    if (before(t) && before(t) && before(t) && before(t) && before(t))
        while (before(t))
            ;
}

/* The compiler moves no work with a and b over this place: such work has to be done before a wait, or after the time behind a change was read. */
#define KEEP_ORDER(a, b) __asm__ volatile("" : "+r"(a), "+r"(b))

/* Exact clocks: CK high and the change of PD as the list says, both to about 4 ticks; ND is taken right after the CK fall. What the next clock
   needs is made ready while CK is high. Returns the last CK fall. */
static __attribute__((noinline)) tick exact(const plan *x, uint8_t *p, uint32_t n, tick first)
{
    const uint8_t *end = p + n;
    const tick *right = right_time;
    const tick zero = first - LATE, high = x->high, pd_later = x->pd - 9u;
    uint32_t nd = seen, last = pd >> 1, b = *p;
    int32_t lead = r->lead;
    tick up = zero, fall = zero;
    while (p != end) {
        int32_t ahead = (int32_t)(up - now());
        lead = ahead < lead ? ahead : lead;
        KEEP_ORDER(lead, up);
        until(up);
        wires_set(CK, CK);
        fall = up + high;
        until(up + pd_later);
        wires_set(PD, b << 1);                      /* the bit: 2 << 1 = PD */
        last = b;
        b = p[1];
        up = zero + *++right;
        until(fall);
        wires_set(CK, 0);
        nd = wires_get() & ND;                      /* ND = 1 */
        *p++ = (uint8_t)(nd << 7);
    }
    seen_at = now();
    seen = nd;
    pd = last << 1 & PD;
    r->lead = (uint16_t)(lead < 0 ? 0 : lead);
    return fall + LATE;
}

/* Clocks with looks at ND while CK is high. CK is high and low for 0.8 us (115 ticks) each, to about 4 ticks; PD changes 0.2 to 0.35 us after
   the CK rise. The time read right behind a change stands for the change. Returns the last CK fall. */
enum { HALF = 115, PD_LATER = 36, MANY = 55, LAST_LOOK = 79 };

static __attribute__((noinline)) tick with_looks(uint8_t *p, uint32_t n, tick first)
{
    const uint8_t *end = p + n;
    const tick *right = right_time;
    const tick zero = first - LATE;
    uint32_t nd = seen, b, least = HALF, most = HALF;
    tick at = zero, up, fell = 0;
    int more = 0;
    do {
        uint32_t early = 0, lv;
        tick t;
        b = *p;
        until(at);
        wires_set(CK, CK);
        up = now();
        KEEP_ORDER(b, at);
        if (b & 1) {
            until(at + PD_LATER);
            wires_set(PD, b << 1);
        } else {
            early = wires_get() & ND;
        }
        do {
            lv = wires_get() & ND;
            t = now();
        } while (lv == nd && (int32_t)(t - at) < MANY);
        if (lv == nd) {                             /* the last look: 0.51 us after the CK rise or a little later */
            until(at + LAST_LOOK);
            lv = wires_get() & ND;
            t = now();
        }
        until(at + HALF);
        wires_set(CK, 0);
        tick down = now();
        KEEP_ORDER(up, lv);
        uint32_t when = lv != nd ? t - up : 0, high = down - up, low = more ? up - fell : high;
        more = 1;
        fell = down;
        nd = wires_get() & ND;
        *p++ = (uint8_t)(nd << 7 | early << 6 | when >> 1);
        at = zero + *++right;
        least = low < least ? low : least;
        most = low > most ? low : most;
        least = high < least ? high : least;
        most = high > most ? high : most;
    } while (p != end);
    seen_at = now();
    seen = nd;
    pd = b << 1 & PD;
    r->high_min = r->low_min = (uint8_t)least;
    r->high_max = r->low_max = (uint8_t)(most > 255 ? 255 : most);
    return first + right[-1] + HALF;
}

/* ---- the list ---- */

/* Gets n clocks ready in pool[]; old = the bit before them. Returns the last bit. */
static uint32_t spread(const uint8_t *b, uint32_t n, uint8_t *to, uint32_t old)
{
    for (uint32_t i = 0; i < n; i++) {
        uint32_t bit = b[i >> 3] >> (i & 7) & 1u;
        to[i] = (uint8_t)(bit << 1 | (bit ^ old));
        old = bit;
    }
    return old;
}

static void run(void)
{
    uint32_t k, i;
    for (k = 0; k < count; k++) {
        const plan *x = &plans[k];
        for (i = 0; i < sizeof(result); i++)
            ((uint8_t *)&results[k])[i] = 0;
        i = spread(bytes + x->bits, x->clocks, pool + x->at, 1);              /* PD is high before the first bit */
        spread(bytes + x->bits + (x->clocks + 7) / 8, x->second_clocks, pool + x->at + x->clocks, i);
    }
    done = 0;
    r = &nobody;
    r->notes = 0;
    tick begin = now(), rise = begin;
    sel_fell = begin;
    seen = wires_get() & ND;
    seen_at = begin;
    for (k = 0; k < count; k++) {
        const plan *x = &plans[k];
        edge e[2];
        tick first, last;
        e[0].t = rise + x->gap;
        e[0].level = 0;
        watch(e[0].t - AHEAD);
        if ((e[0].t - begin) / US(1000000) >= seconds)
            return;
        uint32_t before = seen;
        results[k].lead = 9999;
        play(e, 1, SEL);                            /* a transfer begins; its notes go to its own result */
        r = &results[k];
        sel_fell = e[0].t;
        r->fall = sel_fell - begin;
        r->before = (uint8_t)before;
        first = sel_fell + x->lead;
        watch(first - AHEAD_CK);
        if (x->looks && x->clocks)
            last = with_looks(pool + x->at, x->clocks, first);
        else
            last = exact(x, pool + x->at, x->clocks, first);
        rise = last + x->tail;
        if (x->hold) {                              /* a missing end */
            rise = sel_fell + x->hold;
            if (x->second_clocks) {
                watch(sel_fell + x->second - AHEAD_CK);
                exact(x, pool + x->at + x->clocks, x->second_clocks, sel_fell + x->second);
            }
        }
        watch(rise - AHEAD);
        e[0].t = rise;
        e[0].level = SEL | pd;
        e[1].t = rise + x->back;
        e[1].level = SEL | PD;
        my_changes(e, 2, SEL | PD);
        pd = PD;
        r->low = rise - sel_fell;
        done = k + 1;
    }
    watch(now() + US(3000));                        /* after the last one: its mark, the end of a mark that nobody fetched */
}

/* ---- the lines from the PC ---- */

static int store(const char *p)
{
    uint8_t bits[BITS / 8 + 1], more[SECOND / 8 + 1];
    uint32_t v[11], i;
    plan *x = &plans[count];
    for (i = 0; i < 11; i++)
        if (!get_u(&p, &v[i]))
            return 0;
    int n = get_bytes(&p, bits, sizeof bits), m = get_bytes(&p, more, sizeof more);
    if (count == MAX_X || v[5] > BITS || v[10] > SECOND || n < 0 || m < 0 || (uint32_t)n < (v[5] + 7) / 8 || (uint32_t)m < (v[10] + 7) / 8
        || used + (uint32_t)(n + m) > BYTES || clocks + v[5] + v[10] > POOL)
        return 0;
    x->gap = NS(v[0]);
    x->lead = NS(v[1]);
    x->looks = (uint8_t)v[2];
    x->pd = (uint8_t)v[3];
    x->high = (uint8_t)v[4];
    x->clocks = (uint8_t)v[5];
    x->tail = NS(v[6]);
    x->back = NS(v[7]);
    x->hold = NS(v[8]);
    x->second = NS(v[9]);
    x->second_clocks = (uint8_t)v[10];
    x->bits = (uint16_t)used;
    x->at = (uint16_t)clocks;
    clocks += v[5] + v[10];
    for (i = 0; i < (v[5] + 7) / 8; i++)
        bytes[used++] = bits[i];
    for (i = 0; i < (v[10] + 7) / 8; i++)
        bytes[used++] = more[i];
    count++;
    return 1;
}

static void put_n(uint32_t v)
{
    put_c(' ');
    put_u(v);
}

/* One bit of each of the n bytes at p, eight to a byte, the first one lowest. */
static void put_bits(const uint8_t *p, uint32_t n, uint32_t mask)
{
    for (uint32_t i = 0; i < n; i += 8) {
        uint32_t v = 0, j;
        for (j = 0; j < 8 && i + j < n; j++)
            v |= (p[i + j] & mask ? 1u : 0u) << j;
        put_x(v, 2);
    }
    if (n == 0)
        put_c('-');
}

static void report(uint32_t k)
{
    const result *q = &results[k];
    const plan *x = &plans[k];
    uint32_t i;
    put_c('r');
    put_n(k);
    put_n(q->fall);
    put_n(q->low);
    put_n(q->before);
    put_c(' ');
    put_bits(pool + x->at, x->clocks, 0x80);
    put_c(' ');
    put_bits(pool + x->at + x->clocks, x->second_clocks, 0x80);
    put_n(q->lead);
    put_n(q->high_min);
    put_n(q->high_max);
    put_n(q->low_min);
    put_n(q->low_max);
    put_n(q->notes);
    for (i = 0; i < q->notes && i < NOTES; i++) {
        put_n(q->note_t[i]);
        put_n(q->note_level[i]);
        put_n(q->note_blind[i]);
    }
    put_c(' ');
    if (x->looks && x->clocks) {
        put_bits(pool + x->at, x->clocks, 0x40);
        put_c(' ');
        for (i = 0; i < x->clocks && i < KEPT; i++)
            put_x((pool[x->at + i] & 0x3Fu) * 2, 2);
    } else {
        put_s("- -");
    }
    put_nl();
}

int main(void)
{
    uint32_t k;
    wires_setup(MINE, ND);
    pd = PD;
    wires_set(MINE, PD);                            /* SEL is low until "new": so the chip starts with SEL low (section 6, last line) */
    for (k = 0; k <= BITS; k++)
        right_time[k] = (k * 2304 + 5) / 10;        /* 1600 ns = 230.4 ticks */
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) {
            put_s("P fd ready");
            put_nl();
        } else if (get_word(&p, "new")) {
            count = used = clocks = 0;
            wires_set(MINE, PD | SEL);
            put_s("ok");
            put_nl();
        } else if (get_word(&p, "x")) {
            if (store(p)) {
                put_s("ok ");
                put_u(count - 1);
            } else {
                put_s("no");
            }
            put_nl();
        } else if (get_word(&p, "go") && get_u(&p, &seconds) && seconds) {
            run();
            for (k = 0; k < done; k++)
                report(k);
            put_s("end ");
            put_u(done);
            put_nl();
        }
    }
}
