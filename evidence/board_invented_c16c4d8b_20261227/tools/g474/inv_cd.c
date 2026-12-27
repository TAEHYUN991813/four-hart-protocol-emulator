// inv_cd 의 파트너: 노드의 클럭을 따라 요청 프레임을 읽고 검사한 뒤, 준비 신호와 답 프레임을 DATA 에 싣고 노드의 시간을 재는 프로그램 (규격서만 보고 씀)
/*
 * W0 = CLK (only the node drives it), W1 = DATA (pulled low or let go).
 *
 * x <mode> <ready> <giveup> <d0> <d1> <stop> <from> <hold> <pulse> <width> <hdr> <len> <px> <py> <chkx> <data>        ok <k>
 *   mode    0: as the text says, a ready only for a request that passes every check of section 5
 *           1: never a ready      2: a ready for every request
 *   ready   ns from R (last rise of the request) to the fall of DATA
 *   giveup  ns from the fall of DATA to letting go when no clock comes (section 6: 50 to 60 us)
 *   d0 d1   ns from a rise to the next answer bit (section 6: 300 to 700), for the even and the odd bits: the earliest time, up to
 *           215 ns more come from the looks (so 300 to 480 is allowed)
 *   stop    ns from the last rise to letting go when the node stops early (section 6: at most 10 us)
 *   from hold    hold: 0, or ns from the last rise up to which DATA is low (missing end); it is low from the last bit on if `from` is 0, else
 *           it is let go as usual and pulled low again `from` ns after the last rise
 *   pulse width  0, or in the pause DATA is pulled low from `pulse` ns after the last rise on, for `width` ns
 *   hdr     HDR of the answer as sent (hex), so it is also the start value of the mixing
 *   len     LEN as sent (hex); the right one is the number of data bytes
 *   px py   0, or 1 + the number of a byte that is sent with a wrong parity bit
 *   chkx    is xored to the right CHK (hex)
 *   data    payload before mixing (hex, or -)
 *
 * r <k> <state> <why> <pulses> <frame> <parity>  l <first> <min> <max> <last>  p <first> <min> <max>
 *       s <falls> <min> <max> <rises> <min> <max> <changes after R> <release> <odd>
 *       w <us from go> <from the last rise> <from both high>  a <ready> <turn> <pulses> <low min> <max> <period min> <max> <fights> <strays>
 *   All times in ticks (144 = 1 us). state 0: no request came. why: the checks that failed (below). frame: HDR LEN data CHK, the
 *   payload unmixed. parity: the parity bits as they came, eight in a byte, the first one lowest.
 */
#include <stddef.h>
#include "wires.h"
#include "console.h"

#define CLK   W0
#define DATA  W1
#define BOTH  (W0 | W1)

/* Why a request is not accepted (section 5). */
enum { WHY_HDR = 1, WHY_LEN = 2, WHY_COUNT = 4, WHY_PARITY = 8, WHY_CHK = 16, WHY_PERIOD = 32, WHY_LOW = 64 };

enum { MOST = 400, BYTES = 70 };

typedef struct {
    uint32_t from, hold, pulse;                         /* ticks */
    uint16_t ready, giveup, d[2], stop, width;          /* ticks */
    uint16_t bits;                                      /* bits of the answer */
    uint8_t  mode;
    uint8_t  wire[1];                                   /* the answer as sent, first bit lowest: 9 bits for each byte */
} plan;

typedef struct {
    uint32_t at;                                        /* the first change, in us from `go` */
    uint32_t from_rise, from_high;                      /* the pause before it */
    uint16_t pulses;
    uint16_t low_first, low_min, low_max, low_last;
    uint16_t per_first, per_min, per_max;
    uint16_t falls, fall_min, fall_max;                 /* DATA goes low before a clock fall: how long before */
    uint16_t rises, rise_min, rise_max;                 /* DATA goes high before a clock fall: how long before */
    uint16_t after, release;                            /* changes of DATA after R; R to the last of them */
    uint16_t odd;                                       /* changes of DATA where none may be */
    uint16_t ready, turn;                               /* R to our ready; our ready to the first answer fall (0: none) */
    uint16_t answer, alow_min, alow_max, aper_min, aper_max;
    uint16_t fights;                                    /* DATA was not what we sent, at a fall or a rise of CLK */
    uint16_t strays;                                    /* changes in the pause that nobody may make */
    uint8_t  state, why;
    uint8_t  bytes;                                     /* whole bytes of the request */
    uint8_t  parity[BYTES / 8 + 1];
    uint8_t  data[BYTES];                               /* only the first `bytes` of them are kept */
} result;

typedef uint32_t __attribute__((may_alias)) word;

static uint8_t  store[60000] __attribute__((aligned(4)));    /* first the plans, then the results */
static uint16_t plan_at[MOST], result_at[MOST];
static uint32_t used, plans, results, full;

static result   now_r;                                  /* the exchange that is running */

static uint32_t go_left;                                /* ms of `go` that are left */
static tick     go_seen;

/* The time at which a long wait has to look at the clock again: the end of `go`, or 10 s from now. */
static tick horizon(void)
{
    tick t = now();
    uint32_t ms = (tick)(t - go_seen) / US(1000);

    go_seen += ms * US(1000);
    go_left = ms < go_left ? go_left - ms : 0;
    return go_seen + (go_left < 10000 ? go_left : 10000) * US(1000);
}

static inline uint16_t cut(uint32_t v)
{
    return v > 65535 ? 65535 : (uint16_t)v;
}

static void clear(void *p, uint32_t bytes)
{
    word *w = p, *end = w + (bytes + 3) / 4;

    while (w != end)
        *w++ = 0;
}

/* ---- the request ------------------------------------------------------------------------------------------------------------- */

#define LESS(a, b)  ((a) < (b) ? (a) : (b))
#define MORE(a, b)  ((a) > (b) ? (a) : (b))

/* The looks after R, called like wait_change. There DATA is let go, and `release` needs its rise more exactly than wait_change notes it
   (0 to 14 ticks late). So: 16 looks right after each other, without a branch between them, each with the clock read just before it.
   They reach to 0.9 us after R or further. If nothing has changed by then, wait_change goes on. */
#define LOOK(k)  at[k] = now(); all = all << 2 | wires_get();

static uint32_t look_close(uint32_t mask, uint32_t was, tick until, tick *when)
{
    tick at[16];
    uint32_t all = 0, other, k, n;

    LOOK(0) LOOK(1) LOOK(2) LOOK(3) LOOK(4) LOOK(5) LOOK(6) LOOK(7)
    LOOK(8) LOOK(9) LOOK(10) LOOK(11) LOOK(12) LOOK(13) LOOK(14) LOOK(15)
    other = all ^ was * 0x55555555u;                    /* two bits for each look, those of the first look highest */
    if (other == 0)
        return wait_change(mask, was, until, when);
    k = (uint32_t)__builtin_clz(other) >> 1;            /* the first look that saw a change */
    n = (all >> (30 - 2 * k)) & BOTH;
    *when = at[k];
    if ((all ^ n * 0x55555555u) << 2 * k)               /* it did not stay so up to the last look: nobody may do that */
        now_r.strays++;
    return n;
}

/* Reads one request frame up to its end: 10 us with both wires high. *first is the first change of a wire, *R the last rise of
   CLK. 0: the time of `go` is over and nothing came. Only few steps lie between two looks: a bit lasts 2.5 us. */
static int read_request(tick *first, tick *R)
{
    result *r = &now_r;
    uint32_t n, lv, changes = 0, odd = 0, pulses = 0, slot, bit, nbit = 0, shift = 0, ones = 0, chk = 0, bad = 0, nbyte = 0, v, why;
    uint32_t low = 0;                                   /* low time of the last pulse */
    uint32_t lmin[3] = {99999, 99999, 99999}, lmax[3] = {0, 0, 0};      /* low times: nothing, the first pulse, all others but the last */
    uint32_t pmin[3] = {99999, 99999, 99999}, pmax[3] = {0, 0, 0};      /* fall to fall, in the same way */
    uint32_t smin[2] = {99999, 99999}, smax[2] = {0, 0}, sets[2] = {0, 0};      /* DATA went low [0] or high [1]: how long before the fall */
    uint32_t last = 0;                                  /* the number of pulses by LEN; the rise of this one is R */
    uint32_t (*look)(uint32_t, uint32_t, tick, tick *);
    tick t, tf = 0, tr = 0, td = 0, end;

    do {
        end = horizon();
        n = wait_change(BOTH, BOTH, end, &t);
    } while (n == BOTH && go_left);
    if (n == BOTH)
        return 0;
    *first = t;
    lv = BOTH;
    for (;;) {
        while (n & CLK) {                               /* CLK is high; lv is the look before, n the look at t */
            if (n == lv) {                              /* no change for 10 us */
                if (lv == BOTH)
                    goto ended;
                n = wait_change(BOTH, lv, end, &t);     /* DATA is low: this is not idle */
                if (n == lv)
                    goto ended;
                continue;
            }
            changes++;
            td = t;
            lv = n;
            n = wait_change(BOTH, lv, t + US(10), &t);
        }
        /* CLK fell at t: DATA is taken in this look. The rise is 1.15 us away or more. */
        bit = n >> 1;
        odd += ((n ^ lv) & DATA) >> 1;
        slot = LESS(pulses, 2);                         /* for the pulse before this one */
        v = t - tf;
        pmin[slot] = LESS(pmin[slot], v);
        pmax[slot] = MORE(pmax[slot], v);
        tf = t;
        pulses++;
        if (changes) {
            v = t - td;
            smin[bit] = LESS(smin[bit], v);
            smax[bit] = MORE(smax[bit], v);
            sets[bit]++;
            odd += changes - 1;
        }
        shift |= bit << nbit;
        ones ^= bit;
        if (++nbit == 9) {
            r->data[nbyte] = (uint8_t)shift;
            r->parity[nbyte >> 3] |= (uint8_t)((shift >> 8) << (nbyte & 7));
            nbyte += nbyte < BYTES - 1;
            chk ^= shift;
            bad |= ones;
            nbit = shift = ones = 0;
            last = 9 * (r->data[1] + 3u);               /* right from the second byte on; before it 27 */
        }
        look = pulses == last ? look_close : wait_change;
        lv = n;                                         /* now the rise */
        while (!((n = wait_change(BOTH, lv, end, &tr)) & CLK)) {
            if (n == lv)
                goto ended;
            odd++;                                      /* DATA moved while CLK was low */
            lv = n;
        }
        odd += ((n ^ lv) & DATA) >> 1;
        lmin[slot] = LESS(lmin[slot], low);             /* DATA may move 0.5 us after the rise */
        lmax[slot] = MORE(lmax[slot], low);
        low = tr - tf;
        lv = n;
        changes = 0;
        n = look(BOTH, lv, tr + US(10), &t);
    }

ended:
    why = (r->data[0] & 0x80 ? WHY_HDR : 0) | (r->data[1] > 64 ? WHY_LEN : 0);
    if (pulses != 9u * (r->data[1] + 3u))
        why |= WHY_COUNT;
    if (bad)
        why |= WHY_PARITY;
    if (chk & 0xFF)
        why |= WHY_CHK;
    if (LESS(pmin[1], pmin[2]) < NS(2200) || MORE(pmax[1], pmax[2]) > NS(2800))     /* 2.4 to 2.6 us is right, 2.0 and 3.0 are not */
        why |= WHY_PERIOD;
    if (MORE(MORE(lmax[1], lmax[2]), low) >= US(5))
        why |= WHY_LOW;
    r->state = 1;
    r->why = (uint8_t)why;
    r->pulses = cut(pulses);
    r->bytes = (uint8_t)nbyte;
    r->low_first = cut(lmax[1]);
    r->low_min = cut(lmin[2]);
    r->low_max = cut(lmax[2]);
    r->low_last = cut(low);
    r->per_first = cut(pmax[1]);
    r->per_min = cut(pmin[2]);
    r->per_max = cut(pmax[2]);
    r->falls = cut(sets[0]);
    r->fall_min = cut(smin[0]);
    r->fall_max = cut(smax[0]);
    r->rises = cut(sets[1]);
    r->rise_min = cut(smin[1]);
    r->rise_max = cut(smax[1]);
    r->after = cut(changes);
    r->release = changes ? cut(td - tr) : 0;
    r->odd = cut(odd);
    *R = tr;
    return 1;
}

/* ---- ready and answer -------------------------------------------------------------------------------------------------------- */

/* From a rise to the change of DATA at least 7 ticks pass by themselves: wait_to returns 3 or more after its time, and the wire
   changes 4 or more after the call of wires_set. At most 31 more come on top: noted late 14, returned late 11, set late 6. */
#define EARLIER 7

/* From the ready on, up to the moment at which DATA is let go for good. Returns the last rise of CLK. */
static tick answer(const plan *p, tick R)
{
    result *r = &now_r;
    uint32_t k = 0, bits = p->bits, level = 0, was, pulses = 0, fights = 0, slot, v;
    uint32_t lmin[2] = {99999, 99999}, lmax[2] = {0, 0}, pmin[2] = {99999, 99999}, pmax[2] = {0, 0};
    tick t, tp, tf = 0, tr = R;

    if (wait_change(BOTH, BOTH, R + p->ready, &t) != BOTH)
        r->strays++;                                            /* the node moves a wire before the ready */
    wait_to(R + p->ready);
    wires_set(DATA, 0);
    tp = now();
    r->ready = cut(tp - R);
    if (wait_change(CLK, CLK, tp + p->giveup, &t) & CLK) {     /* no clock: let go by ourselves */
        wires_free(DATA);
        return R;
    }
    r->turn = cut(t - tp);
    for (;;) {                                                  /* CLK fell at t: first the turn pulse, then one pulse for each bit */
        fights += (wires_get() & DATA) != level;
        slot = pulses != 0;                                     /* the sums of the pulse before; slot 0 is for nothing */
        v = tr - tf;
        lmin[slot] = LESS(lmin[slot], v);
        lmax[slot] = MORE(lmax[slot], v);
        v = t - tf;
        pmin[slot] = LESS(pmin[slot], v);
        pmax[slot] = MORE(pmax[slot], v);
        pulses++;
        tf = t;
        was = level;
        if (k < bits)                                           /* the next bit; after the last one let go, or stay low */
            level = (p->wire[k >> 3] >> (k & 7)) & 1 ? DATA : 0;
        else
            level = p->hold && !p->from ? 0 : DATA;
        v = p->d[k & 1];
        k++;
        if (!(wait_change(CLK, 0, tf + US(100), &tr) & CLK))
            break;                                              /* CLK stays low: nothing more to do here */
        fights += (wires_get() & DATA) != was;
        wait_to(tr + v);
        wires_set(DATA, level);
        if (wait_change(CLK, CLK, tr + p->stop, &t) & CLK)
            break;                                              /* no more pulses */
    }
    v = tr - tf;                                                /* the last pulse */
    if (k <= bits)
        wires_free(DATA);                                       /* the node stopped before our last bit */
    r->answer = cut(pulses);
    r->alow_min = cut(LESS(lmin[1], v));
    r->alow_max = cut(MORE(lmax[1], v));
    r->aper_min = cut(pmin[1]);
    r->aper_max = cut(pmax[1]);
    r->fights = cut(fights);
    if (p->hold && k > bits) {                                  /* missing end: DATA stays or goes low, and no clock may come */
        if (p->from) {
            wait_to(tr + p->from);
            wires_set(DATA, 0);
        }
        if (!(wait_change(CLK, CLK, tr + p->hold, &t) & CLK))
            r->strays++;
        wait_to(tr + p->hold);
        wires_free(DATA);
    }
    return tr;
}

/* ---- all exchanges ----------------------------------------------------------------------------------------------------------- */

/* Puts the finished exchange into the store and clears now_r. It takes about 10 us; the line is quiet for 50 us at least. */
static result *keep(void)
{
    result *kept = (result *)(void *)&store[used];
    uint32_t i, words = ((uint32_t)offsetof(result, data) + now_r.bytes + 3) / 4;
    word *to = (word *)(void *)&store[used];
    const word *from = (const word *)(const void *)&now_r;

    full |= used + 4 * words > sizeof store;
    if (full)                                                   /* no room: this one and all later ones are missing in the log */
        return &now_r;
    for (i = 0; i < words; i++)
        to[i] = from[i];
    result_at[results++] = (uint16_t)used;
    used += 4 * words;
    clear(&now_r, sizeof now_r);
    return kept;
}

/* Nothing may move until `end`. Returns the last level, which was lv before, and counts the changes. */
static uint32_t quiet(uint32_t lv, tick end, uint16_t *changes)
{
    uint32_t n;
    tick t;

    while ((n = wait_change(BOTH, lv, end, &t)) != lv) {
        lv = n;
        ++*changes;
    }
    return lv;
}

static void run(uint32_t seconds)
{
    uint32_t k, known = 0, lv, n, at = 0;
    tick R, first, watch, last_rise = 0, both_high = 0, at_seen;

    go_seen = at_seen = now();
    go_left = seconds * 1000;
    results = full = 0;
    clear(&now_r, sizeof now_r);
    for (k = 0; k < plans; k++) {
        const plan *p = (const plan *)(const void *)&store[plan_at[k]];
        result *kept;

        if (!read_request(&first, &R))
            break;
        n = (first - at_seen) / US(1);
        at_seen += n * US(1);
        now_r.at = at += n;
        if (known) {
            now_r.from_rise = first - last_rise;
            now_r.from_high = first - both_high;
        }
        last_rise = R;
        if (p->mode == 2 || (p->mode == 0 && now_r.why == 0))
            last_rise = answer(p, R);

        /* DATA is let go. Note when both wires are high, then watch: nothing may move until 200 us after the last rise. */
        lv = wait_change(BOTH, 0, now() + US(2), &both_high);
        if (lv != BOTH) {
            tick end = horizon();
            while (lv != BOTH) {
                n = wait_change(BOTH, lv, end, &both_high);
                if (n == lv)
                    break;
                lv = n;
            }
        }
        if (now_r.ready == 0)
            both_high = now_r.after ? R + now_r.release : R;    /* we never pulled DATA: high since the request ended */
        kept = keep();
        known = 1;
        watch = last_rise + US(195);
        if (p->pulse) {                                         /* our mistake: DATA is low for a while, so the 50 us begin again */
            lv = quiet(lv, last_rise + p->pulse, &kept->strays);
            wires_set(DATA, 0);
            wait_to(last_rise + p->pulse + p->width);
            wires_free(DATA);
            lv = wait_change(BOTH, CLK, now() + US(2), &both_high);
            watch = both_high + US(45);
        }
        if (k == plans - 1)
            watch = now() + US(2000);                           /* after the last exchange they must stay as they are */
        quiet(lv, watch, &kept->strays);
    }
}

/* ---- lines ------------------------------------------------------------------------------------------------------------------- */

static void mix(uint8_t *b, uint32_t n, uint32_t hdr)
{
    uint32_t s = hdr & 0x7F, i, k, top;                         /* bit 0 = stage 1 ... bit 6 = stage 7 */

    for (i = 0; i < n; i++)
        for (k = 0; k < 8; k++) {
            top = s >> 6;
            b[i] ^= (uint8_t)(top << k);
            s = ((s << 1) & 0x7F) | (top ^ ((s >> 3) & 1));
        }
}

static uint32_t parity(uint32_t b)
{
    b ^= b >> 4;
    b ^= b >> 2;
    return (b ^ (b >> 1)) & 1;
}

static int store_plan(const char *s)
{
    uint32_t v[10], hdr, len, px, py, chkx, i, k, n, size, chk = 0;
    uint8_t b[67];
    plan *p;
    int got;

    for (i = 0; i < 10; i++)
        if (!get_u(&s, &v[i]))
            return 0;
    if (!get_x(&s, &hdr) || !get_x(&s, &len) || !get_u(&s, &px) || !get_u(&s, &py) || !get_x(&s, &chkx))
        return 0;
    got = get_bytes(&s, b + 2, 64);
    if (got < 0 || plans == MOST)
        return 0;
    n = (uint32_t)got + 3;
    size = ((uint32_t)sizeof(plan) + (9 * n + 7) / 8 + 3) & ~3u;
    if (used + size > sizeof store)
        return 0;
    p = (plan *)(void *)&store[used];
    clear(store + used, size);
    p->mode = (uint8_t)v[0];
    p->ready = (uint16_t)NS(v[1]);
    p->giveup = (uint16_t)NS(v[2]);
    p->d[0] = (uint16_t)(NS(v[3]) - EARLIER);
    p->d[1] = (uint16_t)(NS(v[4]) - EARLIER);
    p->stop = (uint16_t)NS(v[5]);
    p->from = NS(v[6]);
    p->hold = NS(v[7]);
    p->pulse = NS(v[8]);
    p->width = (uint16_t)NS(v[9]);
    p->bits = (uint16_t)(9 * n);
    b[0] = (uint8_t)hdr;
    b[1] = (uint8_t)len;
    mix(b + 2, n - 3, hdr);
    for (i = 0; i < n - 1; i++)
        chk ^= b[i];
    b[n - 1] = (uint8_t)(chk ^ chkx);
    for (i = 0; i < n; i++) {
        uint32_t nine = b[i] | (parity(b[i]) ^ (px == i + 1 || py == i + 1)) << 8;

        for (k = 0; k < 9; k++)
            if ((nine >> k) & 1)
                p->wire[(9 * i + k) >> 3] |= (uint8_t)(1u << ((9 * i + k) & 7));
    }
    plan_at[plans++] = (uint16_t)used;
    used += size;
    return 1;
}

static void put_n(uint32_t v)
{
    put_c(' ');
    put_u(v);
}

static void print_result(uint32_t k)
{
    result *r = (result *)(void *)&store[result_at[k]];
    uint32_t n = r->bytes;

    if (n > 3)
        mix(r->data + 2, n - 3, r->data[0]);
    put_s(" 1 ");
    put_x(r->why, 2);
    put_n(r->pulses);
    put_c(' ');
    put_bytes(r->data, n);
    put_c(' ');
    put_bytes(r->parity, n / 8 + 1);
    put_s(" l");
    put_n(r->low_first); put_n(r->low_min); put_n(r->low_max); put_n(r->low_last);
    put_s(" p");
    put_n(r->per_first); put_n(r->per_min); put_n(r->per_max);
    put_s(" s");
    put_n(r->falls); put_n(r->fall_min); put_n(r->fall_max);
    put_n(r->rises); put_n(r->rise_min); put_n(r->rise_max);
    put_n(r->after); put_n(r->release); put_n(r->odd);
    put_s(" w");
    put_n(r->at); put_n(r->from_rise); put_n(r->from_high);
    put_s(" a");
    put_n(r->ready); put_n(r->turn); put_n(r->answer);
    put_n(r->alow_min); put_n(r->alow_max); put_n(r->aper_min); put_n(r->aper_max);
    put_n(r->fights); put_n(r->strays);
}

int main(void)
{
    wires_setup(0, BOTH);
    for (;;) {
        const char *s = line_get();
        uint32_t k, v;

        if (get_word(&s, "hello")) {
            put_s("P cd ready");
        } else if (get_word(&s, "new")) {
            wires_free(BOTH);
            used = plans = results = 0;
            put_s("ok");
        } else if (get_word(&s, "x")) {
            if (store_plan(s)) {
                put_s("ok ");
                put_u(plans - 1);
            } else {
                put_s("bad line or no room");
            }
        } else if (get_word(&s, "go") && get_u(&s, &v)) {
            uint32_t mark = used;

            run(v);
            for (k = 0; k < plans; k++) {
                put_s("r ");
                put_u(k);
                if (k < results)
                    print_result(k);
                else
                    put_s(" 0");
                put_nl();
            }
            put_s("end ");
            put_u(plans);
            used = mark;                                        /* the plans stay, so `go` may come again */
        } else {
            put_s("what?");
        }
        put_nl();
    }
}
