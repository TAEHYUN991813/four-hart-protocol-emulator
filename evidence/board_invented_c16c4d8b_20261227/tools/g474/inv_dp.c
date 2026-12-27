// inv_dp 상대편: 두 선 A, B 로 WRITE 와 ASK 프레임을 보내고 노드의 프레임을 비트마다 읽어 시각과 함께 적는 프로그램
/*
 * Written from specs/dp/spec.md alone; the numbers in brackets are its sections. The lines are explained in notes/dp.md.
 *
 *   x <pause us> <T> <gap> <mark> <mode> <jitter> <space> <rel> <back> <fail> <seed> <head> <cx> <fault> <a> <b> <chain>
 *     <payload> <urgents>
 *       all other times in ticks of 1/144 us; pause = from driving level 1 again (first: "go") to the low gap;
 *       rel = release after E; back = level 1 again after the end of the node's frame; fail = the same after E without an answer;
 *       head = 12 header bits; cx is XORed into the check; urgents = pairs <payload index> <byte>
 *   r <k> <flags> <start> <gap> <mark> <dmin> <dmax> <smin> <smax> <rel> <fights> <strays> <act> <characters>
 *       times of the node in ticks: start = its low gap after E; dmin, dmax = change - its place on the 26 us grid (+2000);
 *       smin, smax = from start edge to start edge; rel = its release after its own E (+2000); act = longest time from the
 *       stop bit of an urgent character to our use of it; characters = 12-bit values, four digits each
 */
#include "wires.h"
#include "console.h"

#define AB    (W0 | W1)
#define JOBS  320
#define POOL  9000
#define CPOOL 7000
#define LEAD  15                                    /* wait_to and wires_set together change a wire 7 to 23 ticks after the time */
#define NEAR  8                                     /* two changes made by play are up to 8 ticks nearer or farther than planned */
#define NODE  US(26)                                /* the node's bit time (1) */
#define OFFS  2000

enum { ONE = W0, ZERO = W1, LOW = 0, FREE = W0 | W1 };                                       /* levels (1) */
enum { NONE, STOP, WAIT, LOOK, VALUE, EDGE, SPEED, PSTOP, HALT, MOVE, PULSE };               /* faults of the partner */
enum { GOOD = 1, BADLOOK = 2, SHAPE = 4, TIMEOUT = 8, HELD = 16, TWICE = 32, CHAINED = 64, ANSWER = 128,
       LATE = 512 };                                                /* flags */

typedef struct {
    uint32_t pause, seed, b, back, fail;
    uint16_t T, gap, mark, jitter, rel, head, cx, chain, at, urgents_at;
    uint8_t  mode, space, fault, a, len, urgents;
} job;

typedef struct {
    uint32_t start;
    uint16_t flags, gap, mark, dmin, dmax, smin, smax, rel, act, at, n;
    uint8_t  fights, strays;
} result;

static job      jobs[JOBS];
static result   res[JOBS];
static uint8_t  pool[POOL];
static uint16_t chars[CPOOL];
static uint32_t njobs, used, cused, rnd;

static uint32_t level;                              /* what we drive now; FREE = let go */
static uint32_t broken, limited, fights, late;      /* broken: the next low gap has cut the frame off; late: we were too slow */
static tick     limit, last;                        /* the time of that gap; our last change */

static uint32_t next(void)
{
    rnd ^= rnd << 13;
    rnd ^= rnd >> 17;
    rnd ^= rnd << 5;
    return rnd;
}

/* One input bit of the check (3) */
static uint32_t crc_bit(uint32_t r, uint32_t b)
{
    uint32_t f = ((r >> 11) ^ b) & 1;
    r = (r << 1) & 0xFFF;
    return f ? r ^ 0xE09 : r;
}

static uint32_t crc_bits(uint32_t r, uint32_t v, uint32_t n)
{
    uint32_t i;
    for (i = 0; i < n; i++)
        r = crc_bit(r, v >> i);
    return r;
}

/* Drives level lv from time t on. Until then the wires must show what we drive: the node may not touch them (1). */
static void put(tick t, uint32_t lv)
{
    if (broken)
        return;
    if (limited && (int32_t)(t + US(4) - limit) >= 0) {     /* we need some time to begin the next frame */
        broken = 1;
        return;
    }
    if (lv == level)
        return;
    if (wait_change(AB, level, t - US(1), 0) != level)
        fights++;
    if ((int32_t)(t - now()) < 45)
        late = 1;
    play(&(edge){ t, lv }, 1, AB);
    level = lv;
    last = t;
}

/* ticks added to the time of a change: within 1 us of its place (4); pre = 1 for the preamble, which gives the node its T */
static uint32_t shift(const job *j, uint32_t pre)
{
    uint32_t a = j->jitter;
    switch (j->mode) {
    case 1:  return next() % (2 * a + 1) - a;
    case 2:  return a;
    case 3:  return 0u - a;
    case 4:  return next() & 1 ? a : 0u - a;
    case 5:  return pre ? a : 0u - a;               /* the node's T is long, and the changes in the characters are early */
    case 6:  return pre ? 0u - a : a;
    default: return 0;
    }
}

/* ticks between a stop bit and the next start edge: 0 to 3 T (4) */
static uint32_t space(const job *j)
{
    uint32_t most = 3u * j->T - 2 * NEAR;
    switch (j->space) {
    case 1:  return NEAR + next() % most;
    case 2:  return NEAR + most;
    case 3:  return next() % 8 ? NEAR : NEAR + next() % most;
    default: return NEAR;
    }
}

/* One character (2) with its start edge at s; w = the 14 bits, first one in bit 0. */
static void send(const job *j, tick s, uint32_t w, uint32_t fault_here)
{
    uint32_t k, lv;
    for (k = 0; k < 14 && !broken; k++) {
        lv = (w >> k) & 1 ? ONE : ZERO;
        if (fault_here && j->fault == HALT && k > j->b)
            return;                                 /* broken off inside the character: the level stays */
        if (fault_here && j->fault == LOOK && k == (j->b & 15)) {
            switch (j->b >> 4) {
            case 0:  lv ^= AB; break;               /* the wrong level, for a stop bit of 0 */
            case 1:  lv = FREE; break;              /* both high */
            case 2:  lv = LOW; break;               /* both low for one bit */
            default:                                /* a start bit that is over before anybody looks at it */
                put(s, ZERO);
                put(s + 3u * j->T / 10 - 2 * NEAR, ONE);
                continue;
            }
        }
        put(k ? s + k * j->T + shift(j, 0) : s, lv);
    }
}

/* Sends the frame of job j from time `start` on. Sets *e = E (4) and *over = when its last character is over. Returns 1 if the
   frame was broken off. */
static uint32_t frame(const job *j, tick start, tick *e, tick *over)
{
    const uint8_t *p = &pool[j->at], *u = &pool[j->urgents_at];
    uint32_t       c, k, v, w, i = 0, nu = 0, crc, T = j->T, stopped = 0, total = 2u + j->len + j->urgents, kind;
    tick           e0 = start + j->gap + j->mark, t = e0, s = e0;

    rnd = j->seed;
    *e = *over = start;
    broken = limited = 0;
    put(start, LOW);
    crc = crc_bits(0, j->head, 12);
    if (j->chain && j->chain < 16) {                /* the next low gap comes in the mark or the preamble */
        limit = e0 + (j->chain - 1u) * T;
        limited = 1;
    }
    put(start + j->gap, ONE);
    put(e0, ZERO);
    for (k = 1; k <= 8; k++) {                      /* edge 8 is the start edge of the header */
        if (j->fault == PSTOP && k > j->a) {
            *e = *over = last;
            return 1;
        }
        if (j->fault == SPEED)
            t = e0 + k * j->b;
        else if (j->fault == EDGE && k >= j->a)
            t = k == j->a ? t + j->b : t + T;
        else if (j->fault == MOVE && k == j->a)     /* only this edge, the next ones are in their places */
            t += j->b;
        else
            t = e0 + k * T + shift(j, 1);
        if (k < 8)
            put(t, k & 1 ? ONE : ZERO);
    }
    for (c = 0; c < total; c++) {
        if (j->fault == STOP && c == j->a) {
            stopped = 1;
            break;
        }
        s = c ? s + 14 * T + space(j) : t;
        if (j->fault == WAIT && c == j->a)
            s += j->b;
        if (j->fault == LOOK && (j->b & 15) == 13 && c == j->a + 1u)
            s += T;                                 /* after a wrong stop bit A must rise before it can fall */
        if (j->chain >= 16 && c == j->chain / 16u - 1) {
            limit = s + (j->chain % 16u) * T + (j->fault == NONE ? j->b : 0);
            limited = 1;
        }
        kind = 0;
        if (c == 0) {
            v = j->head;
        } else if (nu < j->urgents && u[2 * nu] == i) {
            v = 0xF00u | u[2 * nu + 1];
            nu++;
        } else if (i < j->len) {
            v = p[i++];
            kind = 1;
        } else {
            v = crc ^ j->cx;
        }
        if (kind)
            crc = crc_bits(crc, v, 8);
        if (j->fault == VALUE && c == j->a)
            v = j->b;
        w = v;
        if (c == 0)                                 /* only the header goes most significant bit first (2) */
            for (w = 0, k = 0; k < 12; k++)
                w |= ((v >> k) & 1) << (11 - k);
        send(j, s, w << 1 | 1u << 13, c == j->a);
        if (j->fault == HALT && c == j->a) {
            stopped = 1;
            break;
        }
        put(s + 14 * T, ONE);                       /* level 1 lasts between characters */
        if (broken)
            return 0;
    }
    *over = s + 14 * T;
    *e = stopped ? last : *over;
    if (j->fault == STOP && j->a == 0)
        *over = last;
    return stopped;
}

/* ------------------------------------------------------------------ the node's frame */

static uint32_t cur;                                /* the level that we saw last */

/* Waits for the next change until `until`. The second wire follows the first within 100 ns (1): the level is taken 15 to 46 ticks
   after the first one, and a wire that comes later counts as another change. */
static uint32_t change(tick until, tick *t)
{
    if (wait_change(AB, cur, until, t) == cur)
        return 0;
    wait_to(*t + 10);
    cur = wires_get() & AB;
    return 1;
}

static void off_grid(result *r, tick t, tick place)
{
    int32_t d = (int32_t)(t - place) + OFFS;
    d = d < 0 ? 0 : d > 65535 ? 65535 : d;
    if (d < r->dmin)
        r->dmin = (uint16_t)d;
    if (d > r->dmax)
        r->dmax = (uint16_t)d;
}

/* Reads the node's frame; its low gap began at t0. Returns the end of the frame (its E), or the time at which we gave up. */
static tick receive(result *r, tick t0)
{
    tick     e0, t, s, seen;
    uint32_t k, T, w, v, count = 0, total = 0, crc = 0, first = 1, urgent = 0, done = 0;

    r->flags |= ANSWER;
    wait_to(t0 + 10);
    cur = wires_get() & AB;
    if (cur != LOW || !change(t0 + US(80), &t) || cur != ONE) {
        r->flags |= SHAPE;
        return now();
    }
    r->gap = (uint16_t)(t - t0);
    if (!change(t + US(60), &e0) || cur != ZERO) {
        r->flags |= SHAPE;
        return now();
    }
    r->mark = (uint16_t)(e0 - t);
    for (k = 1, seen = e0; k <= 8; k++) {           /* preamble and start edge of the header (2) */
        if (!change(e0 + k * NODE + US(13), &t) || cur != (k & 1 ? ONE : ZERO)) {
            r->flags |= SHAPE;
            return now();
        }
        off_grid(r, t, e0 + k * NODE);
        if (k == 7)
            seen = t;
    }
    s = t;
    T = (seen - e0) / 7;                            /* a receiver takes T = M / 7 (4) */
    while (!done) {
        for (w = 0, k = 0; k < 14; k++) {           /* one look in the middle of each bit; the changes before it are timed */
            uint32_t many = 0;
            while (change(s + k * T + T / 2, &t)) {
                off_grid(r, t, s + k * NODE);
                if (many++)
                    r->flags |= TWICE;
            }
            if (cur != ONE && cur != ZERO)
                r->flags |= BADLOOK;
            if (cur == ONE)
                w |= 1u << k;
        }
        if ((w & 1) || !(w >> 13))
            r->flags |= BADLOOK;
        v = (w >> 1) & 0xFFF;
        if (first) {                                /* the header comes most significant bit first */
            for (w = v, v = 0, k = 0; k < 12; k++)
                v |= ((w >> k) & 1) << (11 - k);
            total = v & 127;
            crc = crc_bits(0, v, 12);
        } else if (count == total) {
            done = 1;                               /* the first character after the last payload is the check (2) */
            if (v == crc && !(r->flags & ~(uint32_t)ANSWER))
                r->flags |= GOOD;
        } else if (v >> 8 == 15 && !urgent) {       /* an urgent byte: we act on it now (5) */
            uint32_t a = now() - (s + 13 * NODE);
            if (a > r->act)
                r->act = (uint16_t)a;
            urgent = 1;
        } else {
            if (v >> 8)
                r->flags |= BADLOOK;
            crc = crc_bits(crc, v, 8);
            count++;
            urgent = 0;
        }
        first = 0;
        if (cused < CPOOL) {
            chars[cused++] = (uint16_t)v;
            r->n++;
        }
        if (r->flags & BADLOOK)
            return now();
        if (!done) {
            tick was = s;
            if (!change(s + US(500), &s) || cur != ZERO) {
                r->flags |= TIMEOUT;
                return now();
            }
            t = s - was;
            if (t < r->smin)
                r->smin = (uint16_t)t;
            if (t > r->smax)
                r->smax = (uint16_t)(t > 65535 ? 65535 : t);
        }
    }
    s += 14 * NODE;
    if (change(s + US(150), &t) && cur == FREE)     /* the node lets go (4) */
        r->rel = (uint16_t)(t - s + OFFS);
    else
        r->flags |= HELD;
    return s;
}

/* ------------------------------------------------------------------ the exchanges */

/* The wires must stay as they are (level `is`) until `until`. */
static void quiet(result *r, uint32_t is, tick until)
{
    while (wait_change(AB, is, until, 0) != is) {
        if (r->strays < 255)
            r->strays++;
        if ((int32_t)(until - now()) < (int32_t)US(20))
            return;
        wait_to(now() + US(20));
    }
}

static void go(uint32_t seconds)
{
    uint64_t left = (uint64_t)seconds * US(1000000);
    tick     rest = now(), before = rest;
    uint32_t k;

    cused = 0;
    limited = 0;
    for (k = 0; k < njobs; k++) {
        const job *j = &jobs[k];
        result    *r = &res[k];
        tick       start = k && limited ? limit : rest + US(j->pause) + LEAD, e, over, t;
        uint32_t   stopped;

        *r = (result){ .dmin = 65535, .smin = 65535, .at = (uint16_t)cused };
        if (left < start - before)
            break;
        left -= start - before;
        before = start;
        fights = late = 0;
        if (j->fault == PULSE) {                    /* both wires low at rest, but too short for a low gap (6) */
            broken = limited = 0;
            put(start, LOW);
            put(start + j->b, ONE);
            start += j->b + US(200) + NEAR;
        }
        stopped = frame(j, start, &e, &over);
        r->fights = (uint8_t)fights;
        if (broken) {                               /* the next frame begins at once, with its low gap at `limit` */
            r->flags |= late ? CHAINED | LATE : CHAINED;
            continue;
        }
        limited = 0;
        t = e + j->rel;                             /* we let go (4) */
        if (stopped && (int32_t)(t - over) < 0)
            t = over + (j->rel - US(26)) * 4 / 3;   /* 0 to 100 us after the broken character */
        if (wait_change(AB, level, t - US(1), 0) != level)
            r->fights++;
        wait_to(t - 11);
        wires_free(AB);
        level = FREE;
        wait_to(t + US(1));

        if (wait_change(AB, FREE, e + US(1000), &t) == FREE) {
            quiet(r, FREE, e + j->fail - US(1));                 /* it failed: a later answer is not looked at, only noted (4) */
            rest = e + j->fail;
        } else {
            r->start = t - e;
            e = receive(r, t);
            if ((r->flags & ~(uint32_t)GOOD) != ANSWER) {        /* not a right frame: wait until the node is silent */
                tick stop = now() + US(60000);
                while ((int32_t)(now() - stop) < 0
                       && ((wires_get() & AB) != FREE || wait_change(AB, FREE, now() + US(700), 0) != FREE))
                    ;
                e = now();
            }
            rest = e + j->back;
            quiet(r, FREE, rest - US(1));
        }
        wait_to(rest - LEAD);
        wires_set(AB, ONE);
        level = ONE;
        if (late)
            r->flags |= LATE;
    }
    if (k) {
        quiet(&res[k - 1], ONE, now() + US(1000));
        limited = 0;
    }
    for (before = k, k = 0; k < before; k++) {
        const result *r = &res[k];
        uint32_t      i;
        const uint32_t v[12] = { r->flags, r->start, r->gap, r->mark, r->dmin, r->dmax, r->smin, r->smax, r->rel, r->fights,
                                 r->strays, r->act };
        put_s("r ");
        put_u(k);
        for (i = 0; i < 12; i++) {
            put_c(' ');
            put_u(v[i]);
        }
        put_c(' ');
        for (i = 0; i < r->n; i++)
            put_x(chars[r->at + i], 4);
        if (!r->n)
            put_c('-');
        put_nl();
    }
    put_s("end ");
    put_u(before);
    put_nl();
}

static uint32_t add(const char *p)
{
    uint32_t v[17], i;
    int      n, m;
    if (njobs == JOBS || used + 200 > POOL)
        return 0;
    for (i = 0; i < 17; i++)
        if (!(i >= 10 && i <= 12 ? get_x(&p, &v[i]) : get_u(&p, &v[i])))
            return 0;
    n = get_bytes(&p, &pool[used], 70);
    if (n < 0)
        return 0;
    m = get_bytes(&p, &pool[used + (uint32_t)n], 130);
    if (m < 0)
        return 0;
    jobs[njobs++] = (job){ .pause = v[0], .T = (uint16_t)v[1], .gap = (uint16_t)v[2], .mark = (uint16_t)v[3], .mode = (uint8_t)v[4],
                           .jitter = (uint16_t)v[5], .space = (uint8_t)v[6], .rel = (uint16_t)v[7], .back = v[8],
                           .fail = v[9], .seed = v[10] | 1, .head = (uint16_t)v[11], .cx = (uint16_t)v[12],
                           .fault = (uint8_t)v[13], .a = (uint8_t)v[14], .b = v[15], .chain = (uint16_t)v[16],
                           .len = (uint8_t)n, .urgents = (uint8_t)(m / 2), .at = (uint16_t)used, .urgents_at = (uint16_t)(used + (uint32_t)n) };
    used += (uint32_t)(n + m);
    return 1;
}

int main(void)
{
    uint32_t s;
    wires_setup(AB, 0);
    wires_set(AB, ONE);                             /* at rest the partner drives level 1 (1) */
    level = ONE;
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) {
            put_s("P dp ready");
        } else if (get_word(&p, "new")) {
            njobs = used = 0;
            wires_set(AB, ONE);
            level = ONE;
            put_s("ok");
        } else if (get_word(&p, "x")) {
            if (add(p)) {
                put_s("ok ");
                put_u(njobs - 1);
            } else {
                put_s("error");
            }
        } else if (get_word(&p, "go")) {
            if (!get_u(&p, &s))
                s = 25;
            go(s);
            continue;
        } else {
            put_s("error");
        }
        put_nl();
    }
}
