// Slowtail(w2) 상대편: 요청 프레임을 P2N 으로 보내고 N2P 의 응답을 읽어 시각과 함께 적는 프로그램
/*
 * Written from specs/w2/spec.md alone; the numbers in brackets are its sections. The lines are explained in notes/w2.md.
 *
 *   x <pause us> <kind> <cx> <nbits> <hold us> <mode> <jitter ns> <drop> <seed> <payload>
 *       pause   from the last change on either wire (first exchange: from "go") to the start change of this request
 *       cx      is XORed into the check: 0 = right
 *       nbits   data bits to send, 999 = the whole frame; more than the frame has: random bits follow
 *       hold    0 = right end; else no return: the wire stays low so long after the last change, then it is raised
 *       drop    1 = act as if the answer had been lost
 *   r <k> <dt> <count> <sent> <late> <flags> <strays> <delay> <changes> <bits> <bytes> <dev> [raw ...]
 *       times in ticks of 1/144 us; dt = from the start change before (first: from "go") to this one
 */
#include "wires.h"
#include "console.h"

#define P2N    W0
#define N2P    W1
#define JOBS   400
#define WHOLE  999
#define BYTES  48                                   /* a too long request has up to 44 bytes */
#define TXMAX  (2 * (1 + 8 * BYTES) + 1)
#define RXMAX  600                                  /* a right answer has up to 450 changes */
#define POOL   14000
#define RAWS   3
#define RAWMAX 480

enum { GOOD = 1, LOW_BEFORE = 2, FULL = 4, TWICE = 8, LOW_END = 16, FIRST_UP = 32, LOW_SEEN = 64 };   /* flags */

typedef struct {
    uint32_t pause, seed;
    uint16_t nbits, hold, at;
    uint8_t  len, kind, cx, mode, jitter, drop;
} job;

typedef struct {
    uint32_t dt;
    uint16_t count, sent, delay, changes, bits, at;
    uint8_t  late, flags, strays, nbytes;
    int8_t   dev[8];                                /* smallest and largest: header border, header middle, later border, later middle */
} result;

static job      jobs[JOBS];
static result   res[JOBS];
static uint8_t  jpool[POOL], rpool[POOL];
static uint32_t njobs, jused, rused;
static uint8_t  tb[BYTES], rb[RXMAX / 8 + 1];
static edge     tx[TXMAX], rx[RXMAX];
static uint16_t raw[RAWS][RAWMAX], rawn[RAWS], rawk[RAWS];
static uint32_t nraw, rnd;
static uint16_t cut[BYTES];                         /* where the sending of tx is cut for a look at N2P */
static uint32_t ncut;
static uint32_t high = N2P;                         /* N2P in all looks of look(): it is high while the node sends no answer (1) */

static uint32_t next(void)
{
    rnd ^= rnd << 13;
    rnd ^= rnd >> 17;
    rnd ^= rnd << 5;
    return rnd;
}

/* The check of n bytes (3): byte i is rotated left by i mod 8. */
static uint32_t check(const uint8_t *b, uint32_t n)
{
    uint32_t i, c = 0;
    for (i = 0; i < n; i++)
        c ^= ((uint32_t)b[i] << (i & 7)) | ((uint32_t)b[i] >> (8 - (i & 7)));
    return c & 255;
}

/* Ticks from one planned middle change to the next change. Each step is rounded by itself: with a shift of at most 2 ns it is
   at most 0.6 ticks off, and with 4 ticks of play() for each of the two changes that is 60 ns, the most that (2) allows. */
static uint32_t step(uint32_t ns, int32_t shift_ns)
{
    return ((ns + (uint32_t)shift_ns) * 144 + 500) / 1000;
}

/* ns added to the time of a change; border = 1 for a border change or the return, 0 for a middle change */
static int32_t shift(const job *j, int border)
{
    int32_t a = j->jitter;
    switch (j->mode) {
    case 1:  return (int32_t)(next() % (2 * (uint32_t)a + 1)) - a;
    case 2:  return a;
    case 3:  return -a;
    case 4:  return border ? a : -a;
    case 5:  return border ? -a : a;
    case 6:  return next() & 1 ? a : -a;
    default: return 0;
    }
}

static void look(void)
{
    high &= wires_get();
}

static uint32_t bit(uint32_t i)
{
    return (tb[i >> 3] >> (i & 7)) & 1;             /* least significant bit first (3) */
}

/* Works out all changes of the request (2). Returns how many; *sent = its data bits. */
static uint32_t build(const job *j, uint32_t count, tick start, uint32_t *sent)
{
    uint32_t i, n = 0, bytes = 3u + j->len, nbits, m, b, level = 0, mid = 0, next_cut = 28;

    rnd = j->seed;
    tb[0] = j->kind;
    tb[1] = (uint8_t)count;
    tb[2] = (uint8_t)(count >> 8);
    for (i = 0; i < j->len; i++)
        tb[3 + i] = jpool[j->at + i];
    tb[bytes] = (uint8_t)(check(tb, bytes) ^ j->cx);
    bytes++;
    tb[bytes] = (uint8_t)next();                    /* what follows if nbits asks for more */
    nbits = j->nbits == WHOLE ? 8 * bytes : j->nbits;
    m = nbits / 8;
    if (nbits < 8 * bytes && nbits >= 32 && nbits % 8 == 0 && check(tb, m - 1) == tb[m - 1])
        tb[m - 1] ^= 1;                             /* whole bytes are missing: the last one must not fit as a check by chance */
    if (j->hold)
        while (nbits && bit(nbits - 1))             /* the wire can only stay low after a 0 */
            nbits--;

    ncut = 0;
    tx[n].t = start;                                /* the middle change of the start bit */
    tx[n++].level = 0;
    for (i = 0; i < nbits; i++) {
        b = bit(i);
        if (level == b) {                           /* the first half of the cell has the inverse */
            tx[n].t = start + mid + step(i <= 24 ? 400 : 800, shift(j, 1));
            tx[n++].level = b ? 0 : P2N;
        }
        mid += step(i < 24 ? 800 : i == 24 ? 1200 : 1600, shift(j, 0));
        tx[n].t = start + mid;
        tx[n++].level = b ? P2N : 0;
        level = b;
        if (i >= next_cut && i + 1 < nbits && bit(i + 1) != b) {
            cut[ncut++] = (uint16_t)n;              /* the next change comes 1.6 us later */
            next_cut = i + 8;
        }
        look();
    }
    if (level == 0 && !j->hold) {                   /* the return */
        tx[n].t = start + mid + step(nbits <= 24 ? 400 : 800, shift(j, 1));
        tx[n++].level = P2N;
    }
    *sent = nbits;
    return n;
}

/* Sends the n changes of tx, with a look at N2P at every cut. Returns how late it was. */
static uint32_t send(uint32_t n)
{
    uint32_t i, from = 0, to, late = 0, d;
    for (i = 0; i <= ncut; i++) {
        to = i < ncut ? cut[i] : n;
        d = (int32_t)(tx[from].t - now()) < 45 ? 255 : 0;           /* called too late */
        play(&tx[from], to - from, P2N);
        d += now() - tx[to - 1].t;
        look();
        if (d > late)
            late = d;
        from = to;
    }
    return late;
}

/* Looks at N2P until `until`: it must stay high (1). Moves *last on if it does not. */
static void watch(result *r, tick until, tick *last)
{
    tick t;
    while (wait_change(N2P, N2P, until, &t) != N2P) {
        if (r->strays < 255)
            r->strays++;
        *last = t;
        if (wait_change(N2P, 0, until, &t) == 0)
            return;                                 /* still low at the end */
        *last = t;
    }
}

static void widen(int8_t *range, tick measured, tick nominal)
{
    int32_t d = (int32_t)(measured - nominal);
    if (d > 126)
        d = 126;
    if (d < -127)
        d = -127;
    if (d < range[0])
        range[0] = (int8_t)d;
    if (d > range[1])
        range[1] = (int8_t)d;
}

/* Reads the n changes in rx as an answer (2, 3). Returns 1 if check and layout are right. */
static uint32_t decode(result *r, uint32_t n)
{
    uint32_t i, bits = 0, half = 0, d, nb;
    tick mid = rx[0].t;

    if (rx[0].level)
        r->flags |= FIRST_UP;
    for (i = 0; i < sizeof rb; i++)
        rb[i] = 0;
    for (i = 1; i < n; i++) {
        look();
        d = rx[i].t - mid;
        if (d < (bits < 24 ? NS(600) : bits == 24 ? NS(800) : NS(1200))) {
            if (half)
                r->flags |= TWICE;                  /* two border changes in one cell */
            half = 1;
            widen(bits <= 24 ? &r->dev[0] : &r->dev[4], d, bits <= 24 ? NS(400) : NS(800));
        } else {
            half = 0;
            widen(bits < 24 ? &r->dev[2] : &r->dev[6], d, bits < 24 ? NS(800) : bits == 24 ? NS(1200) : NS(1600));
            if (rx[i].level)
                rb[bits >> 3] |= (uint8_t)(1u << (bits & 7));
            bits++;
            mid = rx[i].t;
        }
    }
    if (!rx[n - 1].level)
        r->flags |= LOW_END;
    r->bits = (uint16_t)bits;
    nb = bits >> 3;
    return !r->flags && (bits & 7) == 0 && nb >= 4 && nb <= 28 && check(rb, nb - 1) == rb[nb - 1]
           && (rb[0] == 0x81 || (rb[0] == 0x80 && nb == 4));
}

static void keep_raw(uint32_t k, uint32_t n, tick from)
{
    uint32_t i;
    if (nraw == RAWS)
        return;
    if (n > RAWMAX)
        n = RAWMAX;
    for (i = 0; i < n; i++) {
        tick d = rx[i].t - (i ? rx[i - 1].t : from);
        raw[nraw][i] = (uint16_t)(d > 65535 ? 65535 : d);
    }
    rawk[nraw] = (uint16_t)k;
    rawn[nraw++] = (uint16_t)n;
}

static void print(uint32_t done)
{
    uint32_t i, k, w = 0;
    for (k = 0; k < done; k++) {
        const result *r = &res[k];
        put_s("r ");
        put_u(k);
        put_c(' ');
        put_u(r->dt);
        put_c(' ');
        put_x(r->count, 4);
        put_c(' ');
        put_u(r->sent);
        put_c(' ');
        put_u(r->late);
        put_c(' ');
        put_x(r->flags, 2);
        put_c(' ');
        put_u(r->strays);
        put_c(' ');
        put_u(r->delay);
        put_c(' ');
        put_u(r->changes);
        put_c(' ');
        put_u(r->bits);
        put_c(' ');
        put_bytes(&rpool[r->at], r->nbytes);
        put_c(' ');
        put_bytes((const uint8_t *)r->dev, 8);
        if (w < nraw && rawk[w] == k) {
            put_s(" raw");
            for (i = 0; i < rawn[w]; i++) {
                put_c(' ');
                put_u(raw[w][i]);
            }
            w++;
        }
        put_nl();
    }
    put_s("end ");
    put_u(done);
    put_nl();
}

static void go(uint32_t seconds)
{
    uint64_t left = (uint64_t)seconds * US(1000000);
    tick     last = now(), prev = last, zero = 0;
    uint32_t have_zero = 0, full = 0, k, i, n, sent, late, steps;

    nraw = rused = 0;
    for (k = 0; k < njobs; k++) {
        const job *j = &jobs[k];
        result    *r = &res[k];
        tick       start = last + US(j->pause) + 8, own;       /* 8 ticks: play() may be 4 off at both ends */

        *r = (result){ .dt = start - prev, .at = (uint16_t)rused, .dev = { 127, -128, 127, -128, 127, -128, 127, -128 } };
        if (left < r->dt)
            break;
        left -= r->dt;
        prev = start;

        steps = (start - zero) / US(100);           /* the count (4) */
        if (!have_zero || steps >= 65535)
            full = 1;                               /* stays there until a reset */
        r->count = (uint16_t)(full ? 65535 : steps);

        n = build(j, r->count, start, &sent);
        r->sent = (uint16_t)sent;
        watch(r, start - US(2), &last);
        late = send(n);
        own = tx[n - 1].t;
        r->late = (uint8_t)(late > 255 ? 255 : late);
        last = own;

        if (!(wires_get() & N2P))
            r->flags |= LOW_BEFORE;
        n = record(N2P, US(30), own + US(1200), rx, RXMAX);     /* no change within 30 us: no answer (5) */
        if (j->hold) {
            watch(r, own + US(j->hold), &last);
            wait_to(own + US(j->hold));
            wires_set(P2N, P2N);
            last = now();
        }
        if (n == RXMAX)
            r->flags |= FULL;
        r->changes = (uint16_t)n;
        if (n) {
            tick d = rx[0].t - own;
            r->delay = (uint16_t)(d > 65535 ? 65535 : d);
            if ((int32_t)(rx[n - 1].t - last) > 0)
                last = rx[n - 1].t;
            if (decode(r, n))
                r->flags |= GOOD;
            else
                keep_raw(k, n, own);
            r->nbytes = (uint8_t)((r->bits + 7u) >> 3);
            if (r->nbytes > 32)
                r->nbytes = 32;
            for (i = 0; i < r->nbytes && rused < POOL; i++)
                rpool[rused++] = rb[i];
            if ((r->flags & GOOD) && j->kind == 1 && !j->drop) {
                zero = start;                       /* a good answer to a reset request moves the zero point (4) */
                have_zero = 1;
                full = 0;
            }
        }
        watch(r, last + US(600), &last);            /* nothing may follow; later the next frame is worked out */
        if (!high)
            r->flags |= LOW_SEEN;
        high = N2P;
    }
    if (k)
        watch(&res[k - 1], last + US(3000), &last);
    print(k);
}

static uint32_t add(const char *p)
{
    uint32_t v[9], i;
    int      n;
    job     *j = &jobs[njobs];
    if (njobs == JOBS || jused + BYTES > POOL)
        return 0;
    for (i = 0; i < 9; i++)
        if (!(i == 1 || i == 2 || i == 8 ? get_x(&p, &v[i]) : get_u(&p, &v[i])))
            return 0;
    n = get_bytes(&p, &jpool[jused], BYTES - 5);
    if (n < 0)
        return 0;
    *j = (job){ .pause = v[0], .kind = (uint8_t)v[1], .cx = (uint8_t)v[2], .nbits = (uint16_t)v[3], .hold = (uint16_t)v[4],
                .mode = (uint8_t)v[5], .jitter = (uint8_t)v[6], .drop = (uint8_t)v[7], .seed = v[8] | 1, .len = (uint8_t)n,
                .at = (uint16_t)jused };
    jused += (uint32_t)n;
    njobs++;
    return 1;
}

int main(void)
{
    uint32_t s;
    wires_setup(P2N, N2P);                          /* N2P is only read: named as open drain, never pulled */
    wires_set(P2N, P2N);
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) {
            put_s("P w2 ready");
        } else if (get_word(&p, "new")) {
            njobs = jused = 0;
            wires_set(P2N, P2N);
            put_s("ok");
        } else if (get_word(&p, "x")) {
            look();                                 /* it is high from the start of the node on */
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
