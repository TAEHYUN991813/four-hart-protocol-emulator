// inv_ds 의 상대(partner) 프로그램: 노드의 요청 프레임을 받으며 검사하고, 정해진 시각에 답 프레임(또는 정해진 실수)을 보냄
/*
 * Written from specs/ds/spec.md alone. ND = W0, NS = W1 (the node drives), PD = W2, PS = W3 (this program drives).
 *
 * x <kind> <start ns> <pattern> <amp> <bits> <pause bit> <pause ns> <return> <tail> <data>       (see lists/ds.py)
 *   kind 0: no answer. 1: <data> is the payload, this program codes it. 2: <data> is the whole answer frame, 16 bytes.
 *
 * r <k> <at> <request> <bits> <verdict> <low> <high> <both> <before> <stray> <quiet> <after> <t> <level> <blind> <t> <level> <blind>
 *   <start> <lead> <changes> <end level> <answer>          (all times in ticks of 1/144 us)
 *   at        the first change of the request, counted from "go"
 *   request   the 16 bytes as they came; bits: how many changes were taken as bits
 *   verdict   of this partner: 0 good, 1 wrong check, 2 wrong header, 3 wrong coding, 4 the frame broke off
 *   low, high the smallest and the largest deviation of a bit from (first change + k * 1600 ns)
 *   both      1 = ND and NS changed in the same look
 *   before    ND and NS before the first change (k = 0: 1 = one of them was high for more than 1000 us after "go")
 *   stray     changes before the request that belong to no frame
 *   quiet     from the last change of PD or PS to the first change of the request (0 for the first request)
 *   after     changes of ND or NS after bit 127, until this exchange is over; the first two with their time after the first change of
 *             the request, the levels then, and how long before that look the wires were last seen unchanged
 *   start     from the change of bit 127 to the first change of the answer
 *   lead      the shortest time from a call of play() to its change: from 45 ticks on play() is exact
 *   changes   of PD and PS in this exchange, and their level at its end (4 = PD high, 8 = PS high)
 */
#include "wires.h"
#include "console.h"

enum { ND = W0, NS = W1, PD = W2, PS = W3, NODE = ND | NS, MINE = PD | PS };
enum { MARK = 0xB7, MAX_X = 360, POOL = 8000, BITS = 128 };
enum { GOOD, BAD_CHECK, BAD_HEADER, BAD_CODING, BROKEN };
#define AHEAD 150                                   /* ticks before a change of mine: here the watching ends */

typedef struct {
    uint32_t word[4];                               /* the answer's bits in their order on the wire, the first bit on top */
    tick start, pause;
    uint16_t sum;                                   /* kind 1: the sum of bytes 1 to 14 */
    uint16_t tail;                                  /* where its further changes begin in pool[] */
    uint8_t kind, pattern, amp, bits, pause_bit, back, tails;
} plan;

typedef struct {
    tick at, quiet, start, after_t[2];
    int32_t low, high;
    uint16_t after_blind[2], lead, changes;
    uint8_t after_level[2], raw[16];
    uint8_t bits, verdict, both, before, stray, after, end, h0, check;
} result;

static plan plans[MAX_X];
static result results[MAX_X];
static uint8_t pool[POOL];
static uint32_t count, used, done;

static uint8_t mirror[256];                         /* a byte with its bits in the other order */
static tick right_time[BITS + 2];                   /* bit k; then the two changes that take a pair low */
static int8_t spread[16][BITS + 2];                 /* how the partner spreads its changes, -16 to 16 for the whole amplitude */

static result *r;                                   /* the exchange that runs */
static uint32_t seen;                               /* ND and NS at the last look */
static tick seen_at;                                /* the time of that look */
static tick first;                                  /* first change of the request */
static uint32_t level;                              /* PD and PS */
static tick last_change;                            /* of PD or PS */
static uint32_t begun;                              /* 1 = the answer's first change is made already */
static tick second;                                 /* the running second of "go" */
static uint32_t seconds;                            /* how many are left */

static void tables(void)
{
    uint32_t i, k, noise = 0x2A6D365B;
    for (i = 0; i < 256; i++) {
        uint32_t v = 0;
        for (k = 0; k < 8; k++)
            v |= (i >> k & 1) << (7 - k);
        mirror[i] = (uint8_t)v;
    }
    for (k = 0; k < BITS; k++)
        right_time[k] = (k * 2304 + 5) / 10;        /* 1600 ns = 230.4 ticks */
    right_time[BITS] = NS(204800);
    right_time[BITS + 1] = NS(205600);
    for (i = 0; i < 16; i++) {
        for (k = 1; k < BITS + 2; k++) {
            int32_t v = 0;
            noise ^= noise << 13;
            noise ^= noise >> 17;
            noise ^= noise << 5;
            if (i >= 1 && i <= 6)
                v = (int32_t)((noise >> 8) % 33) - 16;
            else if (i == 7 || i == 8)
                v = noise >> 20 & 1 ? 16 : -16;
            else if (i == 9)
                v = 16;
            else if (i == 10)
                v = -16;
            else if (i == 11)
                v = k & 1 ? 16 : -16;
            else if (i == 12)
                v = k & 1 ? -16 : 16;
            else if (i == 13)
                v = (int32_t)(k * 32 / (BITS + 1)) - 16;
            else if (i == 14)
                v = 16 - (int32_t)(k * 32 / (BITS + 1));
            else if (i == 15)
                v = k >> 3 & 1 ? 16 : -16;
            spread[i][k] = (int8_t)v;
        }
    }
}

/* ---- the wires ---- */

static void note_after(uint32_t lv, tick t, tick call)
{
    uint32_t n = r->after;
    if (n < 2) {
        /* Found by the first look of the call: the change may be as old as the look before it. */
        tick blind = t - call < 30 ? t - seen_at : 14;
        r->after_t[n] = t - first;
        r->after_level[n] = (uint8_t)lv;
        r->after_blind[n] = (uint16_t)(blind > 60000 ? 60000 : blind);
    }
    if (n < 255)
        r->after = (uint8_t)(n + 1);
    seen = lv;
    seen_at = t;
}

/* Watches the node's wires until then. After bit 127 of its request each change is noted. */
static inline void watch(tick until)
{
    for (;;) {
        tick t, call = now();
        uint32_t lv = wait_change(NODE, seen, until, &t);
        if (lv == seen)
            break;
        note_after(lv, t, call);
    }
    seen_at = until;
}

/* One look at the node's wires. */
static inline void look(void)
{
    uint32_t lv = wires_get() & NODE;
    tick t = now();
    if (lv != seen)
        note_after(lv, t, t);
    seen_at = t;
}

static inline void my_changes(const edge *e, uint32_t n)
{
    int32_t lead = (int32_t)(e[0].t - now());
    play(e, n, MINE);
    last_change = e[n - 1].t;
    lead = lead < 0 ? 0 : lead;
    r->lead = (uint16_t)(lead < r->lead ? lead : r->lead);
}

/* Section 2: the data wire changes if its level differs from the bit, otherwise the strobe wire. */
static void send_bits(const uint32_t *word, uint32_t from, uint32_t to, tick base, const int8_t *off, int32_t amp)
{
    edge e;
    watch(base + right_time[from] - AHEAD);
    for (uint32_t k = from; k < to; k++) {
        uint32_t bit = word[k >> 5] >> (31 - (k & 31)) & 1;
        level ^= (uint32_t)PS >> (bit ^ (level / PD & 1));          /* PS / 2 = PD */
        e.level = level;
        e.t = base + right_time[k] + (tick)((off[k] * amp) >> 4);
        my_changes(&e, 1);
        look();
    }
}

/* The changes of the tail, each counted from the one before. Two that are less than 1.4 us apart go into one call of play(). */
static void send_tail(const uint8_t *p, uint32_t n)
{
    edge e[2];
    tick t = last_change;
    while (n) {
        uint32_t m = 0, gap = 0;
        do {
            level ^= p[0] & 0x80 ? PS : PD;
            t += NS(((p[0] & 0x7Fu) << 8 | p[1]) * 10);
            e[m].t = t;
            e[m++].level = level;
            p += 2;
            n--;
            gap = n ? ((p[0] & 0x7Fu) << 8 | p[1]) : 0xFFFF;
        } while (m < 2 && gap < 140);
        if ((int32_t)(e[0].t - now()) > 400)
            watch(e[0].t - AHEAD);
        my_changes(e, m);
        look();
        r->changes = (uint16_t)(r->changes + m);
    }
}

static void answer(const plan *x, const uint32_t *word, tick z)
{
    const int8_t *off = spread[x->pattern];
    int32_t amp = x->amp;
    tick base = begun ? last_change : z + x->start;
    r->start = base - z;
    r->changes = x->bits;
    if (x->pause_bit) {
        send_bits(word, begun, x->pause_bit, base, off, amp);
        send_bits(word, x->pause_bit, x->bits, base + x->pause, off, amp);
        base += x->pause;
    } else {
        send_bits(word, begun, x->bits, base, off, amp);
    }
    if (x->back && level == MINE) {
        edge e;
        e.t = base + right_time[BITS] + (tick)((off[BITS] * amp) >> 4);
        e.level = level = PD;
        my_changes(&e, 1);
        e.t = base + right_time[BITS + 1] + (tick)((off[BITS + 1] * amp) >> 4);
        e.level = level = 0;
        my_changes(&e, 1);
        r->changes = (uint16_t)(r->changes + 2);
    }
    if (x->tails)
        send_tail(pool + x->tail, x->tails);
}

/* ---- the request ---- */

/* Takes the frame whose first change came at t0 and led to the levels lv. Tests it while it comes in (5.2) and fills in the answer.
   Returns the time of bit 127. */
static tick request(const plan *x, uint32_t lv, tick t0, uint32_t *word)
{
    uint32_t k = 0, w = 0, sum = 0, used_bytes = 0, place = 0, length = 0, want = 0, header = 0, coding = 0, both = 0;
    int32_t low = 0, high = 0;
    tick t = t0;
    for (;;) {
        w = w << 1 | (lv & ND);                     /* every change is a bit: the level of the data wire */
        int32_t d = (int32_t)(t - t0 - right_time[k]);
        low = d < low ? d : low;
        high = d > high ? d : high;
        k++;
        uint32_t part = k & 7, at = k >> 3;
        if (part == 0) {
            r->raw[at - 1] = (uint8_t)w;
            if (k == BITS) {
                if (x->kind && x->start < US(2)) {  /* a mistake: an answer so early that it does not wait for the tests */
                    edge e;
                    e.t = last_change = t + x->start;
                    e.level = level = (uint32_t)PS >> (word[0] >> 31);
                    play(&e, 1, MINE);
                    begun = 1;
                }
                break;
            }
        } else if (part == 2 && at) {               /* time for the byte before */
            uint32_t v = r->raw[at - 1];
            if (at == 1) {
                header = v >> 7;
                r->h0 = (uint8_t)(v | 0x80);        /* the answer's H0: the request's plus 80 */
            } else if (at == 2) {
                header |= v > 13;
                used_bytes = v;
            } else {
                v = mirror[v];
                if (at - 2 <= used_bytes) {
                    if (place == 1) {               /* the count of a triple */
                        coding |= v - 1 > 63;
                        length += v;
                        place = 2;
                    } else if (place == 2) {        /* its value */
                        place = 0;
                    } else if (v == MARK) {
                        place = 1;
                    } else {
                        length++;
                    }
                }
            }
            sum += v;
            if (at == 15) {
                want = sum % 255;
                coding |= place != 0 || length > 64;
            }
        } else if (k == 20) {
            word[0] = x->word[0];
            word[1] = x->word[1];
            word[2] = x->word[2];
            word[3] = x->word[3];
            if (x->kind == 1) {
                uint32_t c = ((uint32_t)x->sum + r->h0) % 255;
                word[0] |= (uint32_t)r->h0 << 24;
                word[3] |= c;
            }
            r->h0 = (uint8_t)(word[0] >> 24);
            r->check = (uint8_t)word[3];
        }
        uint32_t old = lv;
        lv = wait_change(NODE, old, t + US(4), &t);
        if (lv == old)
            break;
        both |= (lv ^ old) == NODE;
    }
    seen = lv;
    seen_at = t;
    r->bits = (uint8_t)k;
    r->verdict = k < BITS ? BROKEN : (w & 255) != want ? BAD_CHECK : header ? BAD_HEADER : coding ? BAD_CODING : GOOD;
    r->low = low;
    r->high = high;
    r->both = (uint8_t)both;
    return t;
}

/* Waits for the next change of the node's wires. 0 = the time of the run is over. */
static int wait_node(tick *t)
{
    while (seconds) {
        uint32_t lv = wait_change(NODE, seen, second + US(1000000), t);
        if (lv != seen) {
            seen = lv;
            return 1;
        }
        second += US(1000000);
        seconds--;
    }
    return 0;
}

static void run(void)
{
    uint32_t k, word[4];
    tick t, z, begin = now();
    done = 0;
    second = begin;
    seen = wires_get() & NODE;
    t = begin;
    while (seen)                                    /* as long as no node drives them, the resistors hold its wires high */
        if (!wait_node(&t))
            return;
    uint32_t high_long = t - begin > US(1000);      /* 5.1: low within 1000 us of the node's start, and that was before "go" */
    for (k = 0; k < count; k++) {
        const plan *x = &plans[k];
        r = &results[k];
        r->after = r->stray = 0;
        r->lead = 9999;
        r->changes = 0;
        r->start = 0;
        r->before = (uint8_t)(k ? seen : high_long);
        do {
            if (!wait_node(&t))
                return;
            first = t;
            r->at = t - begin;
            r->quiet = k ? t - last_change : 0;
            z = request(x, seen, t, word);
            if (r->bits < BITS / 2)                 /* a few changes are no frame: count them and wait on */
                r->stray = (uint8_t)(r->stray + r->bits > 255 ? 255 : r->stray + r->bits);
        } while (r->bits < BITS / 2);
        if (!begun && x->start > US(6))
            watch(z + US(4));                       /* the end of the request, before the answer is prepared */
        if (begun || (r->verdict == GOOD && x->kind))
            answer(x, word, z);
        begun = 0;
        watch(z + US(6));
        if (k + 1 == count)
            watch(now() + US(2000));                /* after the last one: is anything sent twice? */
        r->end = (uint8_t)level;
        done = k + 1;
    }
}

/* ---- the lines from the PC ---- */

/* Section 4, the sender. Returns the coded length. */
static uint32_t code_payload(const uint8_t *p, uint32_t n, uint8_t *out)
{
    uint32_t i = 0, m = 0;
    while (i < n) {
        uint32_t run = 1;
        while (i + run < n && p[i + run] == p[i])
            run++;
        if (run >= 3 || p[i] == MARK) {
            out[m++] = MARK;
            out[m++] = (uint8_t)run;
            out[m++] = p[i];
        } else {
            out[m++] = p[i];
            if (run == 2)
                out[m++] = p[i];
        }
        i += run;
    }
    return m;
}

static int store(const char *p)
{
    static uint8_t data[64], coded[192], tail[128];
    uint32_t v[8], i, n = 0;
    plan *x = &plans[count];
    if (count == MAX_X)
        return 0;
    for (i = 0; i < 8; i++)
        if (!get_u(&p, &v[i]))
            return 0;
    int tails = get_bytes(&p, tail, sizeof tail), size = get_bytes(&p, data, sizeof data);
    if (tails < 0 || size < 0 || used + (uint32_t)tails > POOL || v[2] > 15 || v[4] > BITS)
        return 0;
    x->kind = (uint8_t)v[0];
    x->start = NS(v[1]);
    x->pattern = (uint8_t)v[2];
    x->amp = (uint8_t)v[3];
    x->bits = (uint8_t)v[4];
    x->pause_bit = (uint8_t)v[5];
    x->pause = NS(v[6]);
    x->back = (uint8_t)v[7];
    x->tail = (uint16_t)used;
    x->tails = (uint8_t)(tails / 2);
    for (i = 0; i < (uint32_t)tails; i++)
        pool[used++] = tail[i];
    for (i = 0; i < 4; i++)
        x->word[i] = 0;
    x->sum = 0;
    if (x->kind == 1) {
        n = code_payload(data, (uint32_t)size, coded);
        if (n > 13)
            return 0;
        x->word[0] = n << 16;                       /* H1; H0 and the check follow from the request */
        x->sum = (uint16_t)n;
        for (i = 0; i < n; i++) {
            x->sum = (uint16_t)(x->sum + coded[i]);
            x->word[(i + 2) >> 2] |= (uint32_t)mirror[coded[i]] << (24 - 8 * ((i + 2) & 3));
        }
    } else if (x->kind == 2) {
        if (size != 16)
            return 0;
        for (i = 0; i < 16; i++)
            x->word[i >> 2] |= (uint32_t)(i >= 2 && i <= 14 ? mirror[data[i]] : data[i]) << (24 - 8 * (i & 3));
    }
    count++;
    return 1;
}

static void put_d(int32_t v)
{
    if (v < 0)
        put_c('-');
    put_u(v < 0 ? (uint32_t)-v : (uint32_t)v);
    put_c(' ');
}

static void report(uint32_t k)
{
    const result *q = &results[k];
    const plan *x = &plans[k];
    uint32_t i;
    put_s("r ");
    put_d((int32_t)k);
    put_u(q->at);
    put_c(' ');
    for (i = 0; i < 16; i++)
        put_x(i * 8 + 8 > q->bits ? 0 : i >= 2 && i <= 14 ? mirror[q->raw[i]] : q->raw[i], 2);
    put_c(' ');
    put_d(q->bits);
    put_d(q->verdict);
    put_d(q->low);
    put_d(q->high);
    put_d(q->both);
    put_d(q->before);
    put_d(q->stray);
    put_u(q->quiet);
    put_c(' ');
    put_d(q->after);
    for (i = 0; i < 2; i++) {
        put_d(i < q->after ? (int32_t)q->after_t[i] : 0);
        put_d(i < q->after ? q->after_level[i] : 0);
        put_d(i < q->after ? q->after_blind[i] : 0);
    }
    put_d((int32_t)q->start);
    put_d(q->lead);
    put_d(q->changes);
    put_d(q->end);
    if (q->changes) {
        for (i = 0; i < 16; i++) {
            uint32_t v = i == 0 ? q->h0 : i == 15 ? q->check : x->word[i >> 2] >> (24 - 8 * (i & 3)) & 255;
            put_x(i >= 2 && i <= 14 ? mirror[v] : v, 2);
        }
    } else {
        put_c('-');
    }
    put_nl();
}

int main(void)
{
    wires_setup(MINE, NODE);                        /* ND and NS are only read: they stay let go */
    wires_set(MINE, 0);
    tables();
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) {
            put_s("P ds ready");
            put_nl();
        } else if (get_word(&p, "new")) {
            count = used = 0;
            level = 0;
            wires_set(MINE, 0);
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
            for (uint32_t k = 0; k < done; k++)
                report(k);
            put_s("end ");
            put_u(done);
            put_nl();
        }
    }
}
