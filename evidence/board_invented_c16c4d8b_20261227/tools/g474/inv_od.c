// inv_od 상대편: 열린 드레인 두 선 CLK, DATA 로 요청 128 비트를 보내고, 응답을 때로는 붙잡으며 읽어 시각과 함께 적는 프로그램
/*
 * Written from specs/od/spec.md alone; the numbers in brackets are its sections. The lines are explained in notes/od.md.
 *
 *   x <pause us> <first> <data> <seed> <how> <stop> <wait> <more> <check> <form> <bytes> <holds>
 *       pause  from the rise of CLK (ready) to the start mark, 5 us or more
 *       first  ticks from the start mark to the first fall, and from the last rise to letting DATA go
 *       data   ticks from a fall to the new DATA, 0 = another one for each bit
 *       how    0 the whole frame; 1 stops after `stop` bits, DATA is let go `wait` ticks after the last rise; 2 stops after `stop`
 *              bits and one more fall, both wires are let go `wait` ticks after the last rise; 3, 4 the rise after `stop` bits comes
 *              `wait` ticks after the one before, 3 = CLK high for so long, 4 = low; 5 like 3, but only `more` bits follow;
 *              6 the whole frame, but before it CLK is pulled for 3 * `wait` ticks, and DATA in the middle of that if `more` is 1
 *       check  the check byte to send, 100 = the right one
 *       form   0: bytes = the payload, coded here; 1: bytes = byte 1 to 15 of the frame as they are
 *       holds  four bytes each: bit (0 = every bit), ticks from its fall to our pull, ticks from its fall to our release (two bytes)
 *   r <k> <flags> <verdict> <bits> <bytes> <pause> <slack> <delay> <first> <ten: smallest and largest of DATA fall, DATA rise, low time,
 *     high time, high time after a hold> <off> <pull> <up> <giveup> <longbit> <long> <strays> <idle>
 *       all times in ticks of 1/144 us; idle = from the last rise of the exchange before to the rise that made the node ready
 */
#include "wires.h"
#include "console.h"

#define CLK    W0
#define DATA   W1
#define BOTH   (W0 | W1)
#define MARK   0x7D
#define JOBS   320
#define POOL   14000
#define RXMAX  420                                  /* an answer has up to 387 changes */
#define HALF   180                                  /* 1.25 us: play sets each change within 4 ticks, so a low time is 1.19 to 1.31 us (5.1) */
#define RISE   14                                   /* a wire that is let go is high about 0.1 us later */
#define NEVER  255

enum { WHOLE, STOP, LOW, SLOW_HIGH, SLOW_LOW, REST, NOISE };                             /* how the request is sent */
enum { RIGHT, BAD_CHECK, NO_END, BAD_LENGTH, ABORTED, REJECTED, NOTHING, NOT_READY };    /* what we say of the answer (7.2) */
enum { EARLY = 1, NODE_HELD = 2, MOVED = 4, TWICE = 8, FULL = 16, NO_PULL = 32, BY_HAND = 64, NO_LOW = 128, CLK_HIGH = 256,
       DATA_LOW = 512, NOT_BUSY = 1024, DATA_SEEN = 2048 };                              /* flags */
enum { FALLS = 0, RISES = 2, LOWS = 4, HIGHS = 6, AFTER_HOLD = 8 };                      /* places in `range` */

typedef struct {
    uint32_t pause, seed;
    uint16_t wait, check, at;                       /* at: the bytes, and the holds behind them */
    uint8_t  first, data, how, stop, more, form, len, holds;
} job;

typedef struct {
    uint32_t idle;
    uint16_t pause, slack, delay, first, range[10], off, pull, up, giveup, high, flags;
    uint8_t  verdict, bits, longbit, strays, bytes[16];
} result;

static job      jobs[JOBS];
static result   res[JOBS];
static uint8_t  pool[POOL];
static uint32_t njobs, used, rnd;

static uint8_t  lev[129], off[128], held[130];      /* DATA for each bit and when it is set; which bits we held */
static edge     rx[RXMAX];
static uint32_t low_seen, up_known;                 /* CLK was low since our last frame (5.2); up = when it rose */
static uint32_t not_busy;                           /* the node was not busy before the first command of its computer (5.2) */
static uint32_t high = DATA;                        /* DATA in the looks between two frames: it must stay high (2) */
static tick     up, last_rise;                      /* the last rise of a bit, ours or the node's */

static uint32_t next(void)
{
    rnd ^= rnd << 13;
    rnd ^= rnd >> 17;
    rnd ^= rnd << 5;
    return rnd;
}

static uint16_t cap(tick t)
{
    return (uint16_t)(t > 65535 ? 65535 : t);
}

static void widen(uint16_t *range, tick t)
{
    uint16_t v = cap(t);
    if (v < range[0])
        range[0] = v;
    if (v > range[1])
        range[1] = v;
}

/* Codes the payload (4); returns the number of coded bytes. `out` has room for any 64 bytes. */
static uint32_t encode(const uint8_t *p, uint32_t n, uint8_t *out)
{
    uint32_t i = 0, k, m = 0, a;
    while (i < n) {
        for (k = 1; i + k < n && p[i + k] == p[i]; k++)
            ;
        if (k >= 3 || p[i] == MARK) {
            out[m++] = MARK;
            out[m++] = (uint8_t)k;
            out[m++] = p[i];
        } else {
            for (a = 0; a < k; a++)
                out[m++] = p[i];
        }
        i += k;
    }
    return m;
}

/* Works out the request before the node gets ready: the frame (3) and the time of each DATA change. */
static void prepare(const job *j)
{
    uint8_t  f[200];
    uint32_t i, sum = 0, place;

    for (i = 0; i < 16; i++)
        f[i] = 0;
    if (j->form)
        for (i = 0; i < 15; i++)
            f[i] = pool[j->at + i];
    else
        f[0] = (uint8_t)encode(&pool[j->at], j->len, f + 1);        /* bit 7 = 0: request */
    for (i = 0; i < 15; i++)
        sum += f[i];
    f[15] = (uint8_t)(j->check > 255 ? sum % 255 : j->check);
    rnd = j->seed;
    lev[0] = 0;                                     /* DATA is low after the start mark */
    for (i = 0; i < 128; i++) {
        place = i < 8 || i >= 120 ? 7 - (i & 7) : i & 7;            /* header and check: most significant bit first */
        lev[i + 1] = (f[i >> 3] >> place) & 1 ? DATA : 0;
        off[i] = (uint8_t)(j->data ? j->data : 80 + next() % 21);   /* 500 to 750 ns, less what play may be off */
        high &= wires_get();
    }
}

/* Sends the request with its start mark at `start`. Returns the time of the last rise that counts, or of the start mark if there
   was none (6); *end = when we let the last wire go. */
static tick send(const job *j, tick start, result *r, tick *end)
{
    edge     e[3];
    uint32_t i, down = 0, slack, s;
    uint32_t cut = j->how == STOP || j->how == LOW || j->how == REST, count = cut ? j->stop : 128;
    uint32_t total = j->how == REST ? (uint32_t)j->stop + j->more : count, gap = j->how >= SLOW_HIGH && j->how <= REST ? j->stop : NEVER;
    tick     fall = start + j->first, rel, rise = start, last = start;

    e[0] = (edge){ start, CLK };                    /* the start mark: DATA low while CLK is high */
    slack = start - now();
    play(e, 1, BOTH);
    for (i = 0; i < total; i++) {
        rel = fall + HALF;
        if (i == gap) {                             /* a late rise */
            rel = rise + j->wait - RISE;
            if (j->how != SLOW_LOW)
                fall = rel - HALF;
        }
        e[0] = (edge){ fall, lev[i] };
        e[1] = (edge){ fall + off[i], lev[i + 1] };
        e[2] = (edge){ rel, lev[i + 1] | CLK };
        if (i)
            wait_to(rise + 40);                     /* 0.37 us after we let CLK go: it is high unless the node holds it */
        down |= ~wires_get() & (CLK | lev[i]);      /* it must leave DATA alone as well */
        s = fall - now();
        if (s < slack || s > US(1000))
            slack = s;                              /* above 1000 us: it was too late */
        play(e, 3, BOTH);
        rise = rel + RISE;
        if (i < count)
            last = rise;
        fall = rise + HALF;
    }
    if (j->how == REST)
        down &= ~(uint32_t)CLK;                     /* it may pull CLK 20 us after the rise before the gap (6) */
    if (down)
        r->flags |= NODE_HELD;                      /* the node never holds CLK during a request (5.2) */
    r->slack = slack > US(1000) ? 0 : cap(slack);
    if (j->how == LOW) {
        e[0] = (edge){ fall, lev[total] };
        play(e, 1, BOTH);
    }
    *end = j->how == STOP || j->how == LOW ? last + j->wait : rise + j->first;
    e[0] = (edge){ *end, BOTH };
    play(e, 1, BOTH);
    return last;
}

/* Reads an answer bit by bit, so that we can hold CLK (5.4); DATA is looked at only at the rises. Returns the number of changes in rx.
   *tail = how many of them came before we let CLK go after a hold that was too long, *level = the wires at that time. */
static uint32_t by_hand(const job *j, tick ref, result *r, uint32_t *tail, uint32_t *level)
{
    const uint8_t *h = &pool[j->at + j->len], *stop = h + 4u * j->holds;
    uint32_t       n = 1, bit, v, mine, data = 0, hold = h[0], every = !h[0], pull = h[1], rel = (uint32_t)h[2] << 8 | h[3];
    tick           t, u, rise;

    v = wait_change(BOTH, BOTH, ref + US(40), &t);
    if (v == BOTH)
        return 0;
    rx[0] = (edge){ t, v };
    if (v != CLK)                                   /* not a start mark */
        return 1 + record(BOTH, US(40), t + US(200), rx + 1, RXMAX - 1);
    rise = t;
    for (bit = 1; bit <= 128; bit++) {
        mine = every | (bit == hold);
        if (wait_change(CLK, CLK, rise + US(40), &t))
            break;                                  /* no fall any more */
        if (mine) {
            wait_to(t + pull);
            wires_set(CLK, 0);
            if (rel > US(100)) {                    /* too long: the node gives up (5.4) */
                rx[n++] = (edge){ t, data };
                wait_to(t + US(2));
                if (!(wires_get() & DATA) && wait_change(DATA, 0, t + rel, &u))
                    r->giveup = cap(u - t);
                wait_to(t + rel);
                wires_free(CLK);
                wait_to(t + rel + NS(500));
                *tail = n;
                *level = wires_get() & BOTH;
                return n + record(BOTH, US(40), now() + US(600), rx + n, RXMAX - n);
            }
            if (t - rise < US(10))
                wait_to(t + rel);
            v = wires_free_rise(&u);                /* the rise that we make ourselves, noted to 2 ticks */
            if (!v)
                v = wait_change(CLK, 0, now() + US(40), &u);
        } else {
            v = wait_change(CLK, 0, t + US(40), &u);
        }
        if (t - rise > US(10)) {                    /* that was no bit: the node is busy (5.3) */
            data = wires_get() & DATA;
            rx[n++] = (edge){ t, data };
            if (v)
                rx[n++] = (edge){ u, CLK | data };
            break;
        }
        rx[n++] = (edge){ t, data };
        if (!v)
            break;                                  /* CLK stays low */
        data = wires_get() & DATA;                  /* we take DATA at the rise (5.1) */
        rx[n++] = (edge){ u, CLK | data };
        rise = u;
        if (mine) {
            held[bit] = 1;
            if (!every) {
                h += 4;
                hold = h < stop ? h[0] : NEVER;
                pull = h < stop ? h[1] : 0;
                rel = h < stop ? (uint32_t)h[2] << 8 | h[3] : 0;
            }
        }
    }
    return n + record(BOTH, US(40), now() + US(600), rx + n, RXMAX - n);
}

/* Reads the n changes in rx; `level` = the wires before the first one, `ref` = the last rise of the request (or its start mark). */
static void decode(result *r, uint32_t n, uint32_t level, tick ref, uint32_t tail, uint32_t tail_level)
{
    enum { WAIT, FRAME, BUSY, READY } state = level & CLK ? WAIT : BUSY;
    uint32_t i, v, c, bits = 0, moved = 0, sum = 0, hand = r->flags & BY_HAND, place;
    tick     t, d, fall = ref, rise = ref, low = ref;

    if (state == BUSY)
        r->flags |= NO_PULL;                        /* the node pulled CLK while we still did: only the end of it can be seen */
    for (i = 0; i <= n; i++) {
        high &= wires_get();
        if (i == tail) {
            level = tail_level;
            state = level & CLK ? READY : BUSY;
            r->flags |= NO_PULL;
        }
        if (i == n)
            break;
        t = rx[i].t;
        v = rx[i].level;
        c = v ^ level;
        level = v;
        if (state == WAIT) {
            if (v == CLK) {                         /* DATA fell while CLK is high: the start mark (5.3) */
                r->delay = cap(t - ref);
                rise = t;
                state = FRAME;
            } else {                                /* CLK fell first: rejected */
                r->pull = cap(t - ref);
                low = t;
                state = BUSY;
            }
        } else if (state == FRAME) {
            if ((c & CLK) && !(v & CLK)) {          /* a fall */
                d = t - rise;
                if (bits == 128 || (bits && d > US(10))) {
                    r->pull = cap(d);               /* not a bit: the node is busy (5.3) */
                    low = t;
                    state = BUSY;
                    continue;
                }
                if (r->off) {                       /* DATA had moved while CLK was high, and that was not the end */
                    r->flags |= MOVED;
                    r->off = 0;
                }
                if (!bits) {
                    r->first = cap(d);
                } else if (d > US(2)) {             /* wrong length (7.2) */
                    r->longbit = (uint8_t)bits;
                    r->high = cap(d);
                } else {
                    widen(&r->range[held[bits] ? AFTER_HOLD : HIGHS], d);
                }
                fall = t;
                moved = 0;
            } else if (c & CLK) {                   /* a rise: here we take DATA */
                if (!held[bits + 1])
                    widen(&r->range[LOWS], t - fall);
                if ((c & DATA) && !hand)
                    r->flags |= MOVED;
                place = bits < 8 || bits >= 120 ? 7 - (bits & 7) : bits & 7;
                if (v & DATA)
                    r->bytes[bits >> 3] |= (uint8_t)(1u << place);
                bits++;
                last_rise = rise = t;
            } else if (v & CLK) {                   /* DATA moved while CLK is high: only at the end of the frame */
                if (r->off || !(v & DATA))
                    r->flags |= MOVED;
                r->off = cap(t - rise);
            } else {                                /* DATA is set */
                if (moved++)
                    r->flags |= TWICE;
                widen(&r->range[v & DATA ? RISES : FALLS], t - fall);
            }
        } else if (state == BUSY && c == CLK) {     /* CLK is let go: ready */
            r->up = cap(t - low);
            state = READY;
            up = t;
            up_known = 1;
        } else if (r->strays < 255) {
            r->strays++;                            /* busy: DATA stays high; ready: the node does nothing */
        }
    }
    low_seen = state >= BUSY;
    r->bits = (uint8_t)bits;
    for (i = 0; i < 15; i++)
        sum += r->bytes[i];
    if (tail <= n)
        r->verdict = ABORTED;
    else if (!bits)
        r->verdict = n ? REJECTED : NOTHING;
    else if (bits < 128)
        r->verdict = NO_END;
    else if (r->longbit)
        r->verdict = BAD_LENGTH;
    else
        r->verdict = sum % 255 == r->bytes[15] ? RIGHT : BAD_CHECK;
}

/* Waits until CLK was low and is high again (5.2); up = when it rose. Returns 0 if that does not come. */
static uint32_t ready(result *r, tick until)
{
    uint32_t v = wires_get() & BOTH, w;
    if (!low_seen && (v & CLK)) {                   /* the node pulls CLK 25 us after a frame at the latest */
        if (wait_change(CLK, CLK, now() + US(2000), 0))
            r->flags |= NO_LOW;                     /* it did not: we go on, but this is noted */
        v = wires_get() & BOTH;
    }
    low_seen = 1;
    if ((v & CLK) && !up_known)
        up = now();                                 /* it rose while we did not look */
    while (!(v & CLK)) {
        w = wait_change(BOTH, v, until, &up);
        if (w == v)
            return 0;
        if (((w ^ v) & DATA) && r->strays < 255)
            r->strays++;                            /* busy: DATA is let go (2) */
        v = w;
    }
    up_known = 1;
    return 1;
}

static void go(uint32_t seconds)
{
    uint64_t left = (uint64_t)seconds * US(1000000);
    tick     before = now(), start, ref, end, limit;
    uint32_t k, i, n, first, tail, tail_level, ok;

    for (k = 0; k < njobs; k++) {
        const job *j = &jobs[k];
        result    *r = &res[k];

        *r = (result){ .range = { 65535, 0, 65535, 0, 65535, 0, 65535, 0, 65535, 0 }, .verdict = NOT_READY };
        if (!k && not_busy)
            r->flags = NOT_BUSY;
        for (i = 0; i < sizeof held; i++)
            held[i] = 0;
        prepare(j);

        limit = now() + US(500000);
        do {                                        /* the node must leave a ready bus alone until our start mark */
            ok = ready(r, limit);
            start = up + US(j->pause) + 5;
            if ((int32_t)(start - now()) < (int32_t)US(3))
                start = now() + US(3);
            if (ok && wait_change(BOTH, BOTH, start - US(1.5), 0) != BOTH) {
                r->strays++;
                up_known = 0;
                ok = 2;
            }
        } while (ok == 2 && (int32_t)(limit - now()) > 0 && r->strays < 100);
        if (left < now() - before)
            break;
        left -= now() - before;
        before = now();
        if (ok != 1)
            continue;                               /* the node did not get ready in 0.5 s */
        if (j->how == NOISE) {                      /* changes on a ready bus that are no start mark (5.2) */
            uint32_t w = j->wait, mid = j->more ? 0 : DATA;
            edge     e[4] = { { start, DATA }, { start + w, mid }, { start + 2 * w, DATA }, { start + 3 * w, BOTH } };
            play(e, 4, BOTH);
            up = start + 3 * w + RISE;
            start = up + US(5) + 5;
        }
        r->pause = cap(start - up);
        r->idle = up - last_rise;

        last_rise = ref = send(j, start, r, &end);
        low_seen = up_known = 0;
        wait_to(end + NS(400));                     /* our DATA is high again */
        first = wires_get() & BOTH;
        tail = RXMAX + 1;
        tail_level = 0;
        if (first == CLK)
            r->flags |= EARLY;                      /* DATA is low already */
        if (j->holds && first == BOTH) {
            r->flags |= BY_HAND;
            n = by_hand(j, ref, r, &tail, &tail_level);
            if (tail <= RXMAX)                      /* after the abort: DATA let go, CLK low until the next command (5.4) */
                r->flags |= (tail_level & CLK ? CLK_HIGH : 0) | (tail_level & DATA ? 0 : DATA_LOW);
        } else {
            n = record(BOTH, US(40), ref + US(600), rx, RXMAX);
        }
        if (n == RXMAX)
            r->flags |= FULL;
        decode(r, n, first, ref, tail, tail_level);
        if (!high)
            r->flags |= DATA_SEEN;
        high = DATA;
    }

    for (n = k, k = 0; k < n; k++) {
        const result  *r = &res[k];
        const uint16_t v[] = { r->pause, r->slack, r->delay, r->first, r->range[0], r->range[1], r->range[2], r->range[3], r->range[4],
                               r->range[5], r->range[6], r->range[7], r->range[8], r->range[9], r->off, r->pull, r->up, r->giveup,
                               r->longbit, r->high, r->strays };
        put_s("r ");
        put_u(k);
        put_c(' ');
        put_x(r->flags, 3);
        put_c(' ');
        put_u(r->verdict);
        put_c(' ');
        put_u(r->bits);
        put_c(' ');
        put_bytes(r->bytes, (r->bits + 7u) >> 3);
        for (i = 0; i < sizeof v / sizeof v[0]; i++) {
            put_c(' ');
            put_u(v[i]);
        }
        put_c(' ');
        put_u(r->idle);
        put_nl();
    }
    put_s("end ");
    put_u(n);
    put_nl();
}

static uint32_t add(const char *p)
{
    uint32_t v[10], i;
    uint8_t  coded[200];
    int      n, m;
    if (njobs == JOBS || used + 200 > POOL)
        return 0;
    for (i = 0; i < 10; i++)
        if (!(i == 3 || i == 8 ? get_x(&p, &v[i]) : get_u(&p, &v[i])))
            return 0;
    n = get_bytes(&p, &pool[used], 64);
    if (n < 0 || (v[9] ? n != 15 : encode(&pool[used], (uint32_t)n, coded) > 14))
        return 0;
    m = get_bytes(&p, &pool[used + (uint32_t)n], 128);
    if (m < 0 || m % 4)
        return 0;
    jobs[njobs++] = (job){ .pause = v[0], .first = (uint8_t)v[1], .data = (uint8_t)v[2], .seed = v[3] | 1, .how = (uint8_t)v[4],
                           .stop = (uint8_t)v[5], .wait = (uint16_t)v[6], .more = (uint8_t)v[7], .check = (uint16_t)v[8],
                           .form = (uint8_t)v[9], .len = (uint8_t)n, .holds = (uint8_t)(m / 4), .at = (uint16_t)used };
    used += (uint32_t)(n + m);
    return 1;
}

int main(void)
{
    uint32_t s;
    wires_setup(0, BOTH);                           /* both open drain: pulled low or let go, never driven high (2) */
    for (;;) {
        const char *p = line_get();
        uint32_t    v = wires_get() & BOTH;
        if (!(v & CLK))
            low_seen = 1;                           /* the node is busy before the first command of its computer (5.2) */
        if (get_word(&p, "hello")) {
            put_s("P od ready");
        } else if (get_word(&p, "new")) {
            njobs = used = 0;
            wires_free(BOTH);
            put_s("ok");
        } else if (get_word(&p, "x")) {
            not_busy = v != DATA;
            if (add(p)) {
                put_s("ok ");
                put_u(njobs - 1);
            } else {
                put_s("error");
            }
        } else if (get_word(&p, "go")) {
            if (!get_u(&p, &s))
                s = 25;
            up_known = 0;
            last_rise = now();
            go(s);
            continue;
        } else {
            put_s("error");
        }
        put_nl();
    }
}
