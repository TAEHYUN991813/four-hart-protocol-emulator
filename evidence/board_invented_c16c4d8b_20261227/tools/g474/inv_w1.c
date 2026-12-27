// inv_w1 의 파트너: 한 줄 선에서 노드의 프레임을 읽어 검사하고 답 프레임을 보내며, 시작이 겹치면 자기 프레임으로 겨루고 노드의 시간을 재는 프로그램 (규격서만 보고 씀)
/*
 * W0 = W, pulled low or let go. All times of the text are in us; here ns, 144 ticks are 1 us.
 *
 * x <look> <step0> <step1> <dev0> <dev1> <delay>  <hold> <kind> <at> <before> <last>  <clash> <bit> <from> <to> <on>
 *   <joins> { <join> <alone> <frame> }  <answers> [ <frame> ]                                               ok <k>
 * One x line is for one command of the node: up to four starts of node frames, then the answer.
 *   look         ns from the beginning of a bit to our look at it (section 5: 10 to 16 us)
 *   step0 step1  ns from a start edge to our next one, in turn (section 5: 286.2 to 300 us)
 *   dev0 dev1    20000 + ns by which our changes at even and odd bits come later than 26 x k (section 5: within 500)
 *   delay        ns from E to the start edge of the answer (section 7: 100 to 1000 us)
 *   hold         0, or us for which we keep W busy: kind 1 low all the time, kind 2 low and high in turn, high for 1.4 ms at most.
 *                It begins `at` us after the last rise, before the start number `before` (0 to 3). last = 1: the exchange ends with it.
 *   clash        0, or the number of the character (1 is the first after the header) of the node's frame in which we pull W low,
 *   bit from to  from `from` to `to` ns after the beginning of that bit. on = 0: the node looks at that time and gives up;
 *   on           on = 1: it does not look at that time, so its frame goes on
 *   joins        how many of the node's starts we join (0 to 4), and for each one:
 *   join         ns from the node's start edge to ours (section 5: 200 to 800)
 *   alone        the bit of our header at which the node loses, by the list: from there on only we may drive W. 11: the node does not lose
 *                before the end of the header. Then our frame.
 *   answers      1: an answer frame follows; 0: we stay silent
 * frame:
 *   f <hdr> <chkx> <payload> <mistake> <c> <v>     we find the runs, the check and the marks; chkx is xored to the right check
 *   c <characters> <mistake> <c> <v>               as they are: four digits each, 00 or 01 for K, then the byte
 *   mistake 0: none     1: only the first c characters are sent     2: the stop bit of character c is low, nothing comes after it
 *           3: the start bit of character c is only v ns long, nothing comes after it     4: v ns from the start edge before to that of c
 *
 * r <k> <state> <us from go> n <starts> <won> <lost> <why> p <pause 1> ... <pause of the last start> c <characters>
 *   t <falls> <min> <max> <rises> <min> <max> <steps> <min> <max>  e <fights> <strays>
 *   state 0: nothing came, 1: ended by the time of `go`, 2: done. starts: start edges of the node; won: how many of them we won;
 *   lost: the bit at which we lost the last one (0: not joined, or won). why: 0, or the code of section 9 for the node's frame.
 *   pauses in ticks from the last rise of W to the start edge. characters: the node's, three digits each, K first.
 *   falls, rises: changes in the node's characters, 1000 + ticks from the nearest 26 x k. Where both send the same bits of a header, W falls
 *   with the first of them, ours is the later one: such falls count for the maximum only. steps: start edge to start edge, in ticks.
 *   fights: W was low, fell, or rose late where we had let it go and the node must be silent, that is in our answer, and in our partner
 *   frame from bit `alone` of its header on.
 *   strays: falls in a pause, or between the node's frame and our answer; also W still low 1 us after our pull of a clash.
 */
#include <stddef.h>
#include "wires.h"
#include "console.h"

#define BIT   US(26)
#define END   0x0Fu
#define RUN   0xF0u

enum { MOST = 400, CHARS = 72 };
enum { WHY_CHECK = 1, WHY_END = 2, WHY_BIT = 3, WHY_FORMAT = 4 };
enum { M_NONE, M_CUT, M_STOP, M_GLITCH, M_GAP };

typedef struct {
    uint32_t v;                                         /* ticks */
    uint8_t  n;                                         /* characters */
    uint8_t  mistake, c;
    uint8_t  nine[1];                                   /* 9 bits for each: K first, then the byte, lowest bit first */
} frame;

typedef struct {
    uint32_t delay, hold;                               /* ticks */
    uint16_t look, step[2], from, to, at;               /* ticks; at: us */
    int16_t  dev[2];                                    /* ticks */
    uint8_t  kind, before, last, clash, bit, on, joins, answers;
    uint8_t  join[4], alone[4];                         /* join: ticks */
} plan;                                                 /* its frames follow in the store, joins first */

typedef struct {
    uint32_t at;                                        /* the first start edge, in us from `go` */
    uint32_t pause[4];
    uint16_t falls, fall_min, fall_max, rises, rise_min, rise_max;
    uint16_t steps, step_min, step_max;
    uint16_t fights, strays;
    uint8_t  state, starts, won, lost, why;
    uint8_t  n;                                         /* whole characters of the node's frame */
    uint8_t  nine[CHARS * 9 / 8 + 1];                   /* only what is used is kept */
} result;

typedef uint32_t __attribute__((may_alias)) word;

static uint8_t  store[60000] __attribute__((aligned(4)));    /* first the plans, then the results */
static uint16_t plan_at[MOST], result_at[MOST];
static uint32_t used, plans, results, full;

static result   now_r;                                  /* the exchange that is running */
static uint32_t lv;                                     /* W at the last look: W0 or 0 */
static tick     up;                                     /* the last rise of W */

static uint32_t go_left;                                /* ms of `go` that are left */
static tick     go_seen;

#define LESS(a, b)  ((a) < (b) ? (a) : (b))
#define MORE(a, b)  ((a) > (b) ? (a) : (b))

/* The time at which a long wait has to look at the clock again: the end of `go`, or 10 s from now. */
static tick horizon(void)
{
    tick t = now();
    uint32_t ms = (tick)(t - go_seen) / US(1000);

    go_seen += ms * US(1000);
    go_left = ms < go_left ? go_left - ms : 0;
    return go_seen + (go_left < 10000 ? go_left : 10000) * US(1000);
}

static uint32_t get9(const uint8_t *p, uint32_t i)
{
    return ((p[i + (i >> 3)] | (uint32_t)p[i + (i >> 3) + 1] << 8) >> (i & 7)) & 0x1FF;
}

static void put9(uint8_t *p, uint32_t i, uint32_t v)            /* the place holds zeros before */
{
    v <<= i & 7;
    p[i + (i >> 3)] |= (uint8_t)v;
    p[i + (i >> 3) + 1] |= (uint8_t)(v >> 8);
}

static uint32_t turned(uint32_t b)                              /* the bits of a byte in the other order */
{
    b = (b & 0xF0) >> 4 | (b & 0x0F) << 4;
    b = (b & 0xCC) >> 2 | (b & 0x33) << 2;
    return (b & 0xAA) >> 1 | (b & 0x55) << 1;
}

static uint32_t rotl(uint32_t b, uint32_t n)
{
    n &= 7;
    return (b << n | b >> (8 - n)) & 0xFF;
}

/* ---- looking ----------------------------------------------------------------------------------------------------------------- */

static uint32_t timing;                                 /* 1: only the node drives W now, so its changes are timed. 2: both send the same */
static uint32_t ours, pulling;                          /* ours = 1: only we may drive W now; pulling: we do */
static tick     let_go;                                 /* when we let W go */
static tick     char_edge;                              /* the start edge they are counted from */

static void note(tick e)
{
    uint32_t d = (e - char_edge + BIT / 2) % BIT + 1000 - BIT / 2;      /* 1000 + ticks from the nearest 26 x k */

    if (timing == 2 && lv)
        return;
    if (lv) {
        now_r.rises++;
        now_r.rise_min = (uint16_t)LESS(now_r.rise_min, d);
        now_r.rise_max = (uint16_t)MORE(now_r.rise_max, d);
    } else {
        now_r.falls++;
        if (timing == 1)
            now_r.fall_min = (uint16_t)LESS(now_r.fall_min, d);
        now_r.fall_max = (uint16_t)MORE(now_r.fall_max, d);
    }
}

/* Follows W up to t and returns its level there. */
static uint32_t level_at(tick t)
{
    tick e;

    while (wait_change(W0, lv, t, &e) != lv) {
        lv ^= W0;
        if (lv)
            up = e;
        if (timing)
            note(e);
        if (ours && (lv ? (int32_t)(e - let_go) > (int32_t)US(1) : !pulling))
            now_r.fights++;
    }
    return lv;
}

/* The same where nobody may pull W low. */
static void quiet_until(tick t)
{
    tick e;

    while (wait_change(W0, lv, t, &e) != lv) {
        lv ^= W0;
        if (lv)
            up = e;
        else
            now_r.strays++;
    }
}

/* ---- sending ----------------------------------------------------------------------------------------------------------------- */

/* wait_to returns 3 to 14 ticks late, and the wire changes 4 to 10 after the call of wires_set: 15 in the middle.
   A wire that is let go rises 0.1 to 0.2 us later: it is let go so much earlier. */
#define EARLIER 15
#define SLOPE   NS(140)

static void drive(uint32_t level)
{
    wires_set(W0, level);
    pulling = !level;
    let_go = now();
}

/* Sends the bits from k on of a character (11 bits, the start bit lowest) whose start edge is at base. Looks at each own bit.
   Before bit `alone` the node sends the same bits, from there on nobody else may drive W. Returns the first bit that was sent as 1 and
   read as 0, or 0. */
static uint32_t send_char(const plan *p, tick base, uint32_t k, uint32_t bits, uint32_t alone)
{
    uint32_t bit, before = k ? (bits >> (k - 1)) & 1 : 1;

    for (; k < 11; k++) {
        bit = (bits >> k) & 1;
        timing = k < alone ? 2 : 0;
        if (bit != before) {
            tick edge = base + k * BIT + (k ? (tick)(int32_t)p->dev[k & 1] : 0) - EARLIER - (bit ? SLOPE : 0);

            if (timing && !bit) {                               /* the node pulls W low as well, most times before us */
                tick e;

                timing = 0;
                if (!wait_change(W0, W0, edge - NS(200), &e)) {
                    lv = 0;
                    now_r.falls++;
                } else {
                    e -= NS(100);                               /* our own fall hides it, but it is later than this */
                }
                wait_to(edge);
                drive(0);
                now_r.fall_max = (uint16_t)MORE((int32_t)now_r.fall_max, 1000 + (int32_t)(e - char_edge - k * BIT));
            } else {
                wait_to(edge);
                drive(bit ? W0 : 0);
            }
        }
        ours = k >= alone;
        before = bit;
        if (!level_at(base + k * BIT + p->look) && bit)
            return k;
    }
    return 0;
}

static uint32_t char_bits(const frame *f, uint32_t i)
{
    uint32_t bits = get9(f->nine, i) << 1 | 1u << 10;

    return f->mistake == M_STOP && f->c == i ? bits & 0x3FF : bits;
}

/* Sends the characters from i on, the first one with its start edge at base. */
static void send_frame(const plan *p, const frame *f, uint32_t i, tick base)
{
    for (; i < f->n; i++) {
        uint32_t here = f->c == i ? f->mistake : M_NONE;

        if (here == M_CUT)
            break;
        if (here == M_GLITCH) {
            wait_to(base - EARLIER);
            drive(0);
            wait_to(base + f->v - EARLIER);
            break;
        }
        if (send_char(p, base, 0, char_bits(f, i), 0))
            now_r.fights++;
        if (here == M_STOP) {
            wait_to(base + 11 * BIT);
            break;
        }
        base += f->mistake == M_GAP && f->c == i + 1 ? f->v : p->step[i & 1];
    }
    drive(W0);
    level_at(now() + US(1));                                    /* sees the last rise */
    ours = 0;
}

/* ---- the node's frame -------------------------------------------------------------------------------------------------------- */

static uint32_t held, holding, run, count, place, check;        /* section 4: reading */

static void payload(uint32_t b, uint32_t n)
{
    if (place + n > 65)
        now_r.why = WHY_FORMAT;
    if (n & 8)                                                  /* eight turns of a byte give 0x00 or 0xFF */
        check ^= (b ^ b >> 1 ^ b >> 2 ^ b >> 3 ^ b >> 4 ^ b >> 5 ^ b >> 6 ^ b >> 7) & 1 ? 0xFF : 0;
    place += n & ~7u;
    for (n &= 7; n; n--)
        check ^= rotl(b, place++);
}

/* Takes character i: K in bit 0, then the eight bits in the order of the wire. Returns 1 after END. */
static int take(uint32_t i, uint32_t c)
{
    uint32_t mark = c & 1, b = i ? c >> 1 : turned(c >> 1);

    if (i < CHARS) {
        put9(now_r.nine, i, mark | b << 1);
        now_r.n++;
    }
    if (i == 0) {
        holding = run = 0;
        place = 1;
        check = b;
        if (mark || b & 0x20)                                   /* the node's S is 0 */
            now_r.why = WHY_FORMAT;
    } else if (run == 1) {
        if (mark || b < 3 || b > 64)
            now_r.why = WHY_FORMAT;
        count = b;
        run = 2;
    } else if (run == 2) {
        if (mark)
            now_r.why = WHY_FORMAT;
        else
            payload(b, count);
        run = 0;
    } else if (mark && b == END) {
        if (!holding)
            now_r.why = WHY_FORMAT;
        else if (held != check)
            now_r.why = WHY_CHECK;
        return 1;
    } else {
        if (holding)
            payload(held, 1);
        holding = !mark;
        held = b;
        if (mark && b != RUN)
            now_r.why = WHY_FORMAT;
        run = mark;
    }
    return 0;
}

/* Our mistake: pulls a 1 of the node low, then lets go. */
static void pull(const plan *p, tick bit)
{
    level_at(bit + p->from);
    timing = 0;
    wires_set(W0, 0);
    wait_to(bit + p->to);
    wires_free(W0);
    lv = 0;
    if (!level_at(now() + US(1)))                               /* sees the rise; the node has to let go as well */
        now_r.strays++;
}

/* Reads a node frame. The time base of its header is `base`; the bits below k are known: bits. edge: the node's own start edge.
   Returns 1 if it is good; *E is the end of its END character. */
static int read_frame(const plan *p, tick base, uint32_t k, uint32_t bits, tick edge, tick *E)
{
    uint32_t i, d;
    tick t;

    char_edge = edge;
    timing = 1;
    for (i = 0;; i++) {
        for (; k < 11; k++) {
            uint32_t here = i && i == p->clash && k == p->bit;

            if (here && (!p->on || p->from < p->look))
                pull(p, base + k * BIT);
            if (here && !p->on)
                return 0;
            timing = 1;
            bits |= (level_at(base + k * BIT + p->look) ? 1u : 0u) << k;
            if (here && p->from >= p->look)
                pull(p, base + k * BIT);
        }
        timing = 1;
        if ((bits & 1) || !(bits >> 10)) {
            now_r.why = WHY_BIT;
            break;
        }
        if (take(i, (bits >> 1) & 0x1FF) || now_r.why)
            break;
        if (wait_change(W0, W0, char_edge + US(402), &t)) {     /* 400 to 405: the frame has no end */
            now_r.why = WHY_END;
            break;
        }
        lv = 0;
        d = t - char_edge;
        now_r.steps++;
        now_r.step_min = (uint16_t)LESS(now_r.step_min, d);
        now_r.step_max = (uint16_t)MORE(now_r.step_max, d);
        base = char_edge = t;
        k = bits = 0;
    }
    timing = 0;
    *E = char_edge + US(286);
    return !now_r.why;
}

/* ---- one command of the node ------------------------------------------------------------------------------------------------- */

/* Waits for a start: a fall after 1400 us or more of high wire. 0: the time of `go` is over. */
static int wait_start(tick *t)
{
    tick end = horizon();

    for (;;) {
        if (!lv) {
            if (!wait_change(W0, 0, end, &up))
                return 0;
            lv = W0;
        }
        if (wait_change(W0, W0, up + US(1400), t))
            break;
        now_r.strays++;
        lv = 0;
    }
    do {
        if (!wait_change(W0, W0, end, t)) {
            lv = 0;
            return 1;
        }
        end = horizon();
    } while (go_left);
    return 0;
}

/* Our mistake: W is busy for p->hold. */
static void keep_busy(const plan *p)
{
    tick end, t;
    uint32_t i;

    quiet_until(up + p->at * US(1));
    end = now() + p->hold;
    for (i = 0; i == 0 || (int32_t)(now() - end) < 0; i++) {
        wires_set(W0, 0);
        t = p->kind == 1 ? end : now() + US(20) + i * 7 % 50 * US(8);           /* low for 20 to 412 us */
        wait_to(t);
        wires_free(W0);
        lv = 0;
        level_at(now() + US(1));                                                /* sees the rise */
        if (p->kind == 1)
            break;
        quiet_until(up + US(300) + i * 11 % 23 * US(50));                       /* high for 300 to 1400 us */
    }
}

static const frame *next_frame(const frame *f)
{
    return (const frame *)(const void *)((const uint8_t *)f + ((offsetof(frame, nine) + f->n + (f->n >> 3) + 1 + 3) & ~3u));
}

/* 0: the time of `go` is over. */
static int exchange(const plan *p, uint32_t *at, tick *at_seen)
{
    result *r = &now_r;
    const frame *f = (const frame *)(const void *)(p + 1);
    uint32_t s, k, bits, us;
    tick t, own, E;

    for (s = 0; s < 4; s++) {
        uint32_t joined = s < p->joins, wire = joined ? char_bits(f, 0) : 0;
        tick shift = joined ? (tick)p->join[s] - EARLIER : 0;

        if (p->hold && p->before == s) {
            keep_busy(p);
            if (p->last)
                break;
        }
        if (!wait_start(&t))
            return 0;
        own = t;
        if (joined) {                                           /* 0.2 to 0.8 us after t: nothing may come before this */
            wait_to(t + shift);
            wires_set(W0, 0);
            own = now() - 10;                                   /* the wire has changed about 10 ticks before */
        }
        pulling = joined;
        r->state = 1;
        r->pause[s] = t - up;
        r->starts = (uint8_t)(s + 1);
        if (s == 0) {
            us = (t - *at_seen) / US(1);
            *at_seen += us * US(1);
            r->at = *at += us;
        }
        k = bits = 0;
        char_edge = t;
        if (joined) {
            uint32_t half = f->mistake == M_STOP && f->c == 0;  /* a header with a low stop bit: the node may drive up to there */

            k = send_char(p, own, 1, wire, p->alone[s]);
            if (k == 0) {                                       /* we won: the node reads our frame and starts again later */
                r->won++;
                if (half) {
                    wait_to(own + 11 * BIT);
                    drive(W0);
                    ours = 1;
                    timing = 0;
                    level_at(now() + US(1));
                    ours = 0;
                } else {
                    send_frame(p, f, 1, t + (f->mistake == M_GAP && f->c == 1 ? f->v : p->step[0]));
                }
                f = next_frame(f);
                continue;
            }
            r->lost = (uint8_t)k;                               /* we read on with the time base of our own start edge */
            bits = wire & ((1u << k) - 1);
            k++;
        }
        while (joined && s + 1 < p->joins) {                    /* frames that are not needed any more */
            f = next_frame(f);
            s++;
        }
        if (joined)
            f = next_frame(f);
        if (read_frame(p, own, k, bits, t, &E) && p->answers) {
            quiet_until(E + p->delay - US(5));
            send_frame(p, f, 0, E + p->delay);
        }
        break;
    }
    r->state = 2;
    return 1;
}

/* ---- all exchanges ----------------------------------------------------------------------------------------------------------- */

static void clear_result(void)
{
    word *w = (word *)(void *)&now_r, *end = w + (sizeof now_r + 3) / 4;

    while (w != end)
        *w++ = 0;
    now_r.fall_min = now_r.rise_min = now_r.step_min = 65535;
}

/* Puts the finished exchange into the store and clears now_r. It takes about 10 us. */
static void keep(void)
{
    uint32_t i, words = ((uint32_t)offsetof(result, nine) + now_r.n + (now_r.n >> 3) + 1 + 3) / 4;
    word *to = (word *)(void *)&store[used];
    const word *from = (const word *)(const void *)&now_r;

    full |= used + 4 * words > sizeof store;
    if (!full) {                                                /* no room: this one and all later ones are missing in the log */
        for (i = 0; i < words; i++)
            to[i] = from[i];
        result_at[results++] = (uint16_t)used;
        used += 4 * words;
    }
    clear_result();
}

static void run_all(uint32_t seconds)
{
    uint32_t k, at = 0;
    tick at_seen;

    go_seen = at_seen = now();
    go_left = seconds * 1000;
    results = full = 0;
    lv = W0;
    up = at_seen - US(1400);                                    /* W has been high for long before `go` */
    clear_result();
    for (k = 0; k < plans; k++) {
        int more = exchange((const plan *)(const void *)&store[plan_at[k]], &at, &at_seen);

        if (more && k == plans - 1)
            quiet_until(now() + US(3000));                      /* after the last exchange W must stay as it is */
        if (more || now_r.state)
            keep();
        if (!more)
            break;
    }
}

/* ---- lines ------------------------------------------------------------------------------------------------------------------- */

/* Section 4: the characters of a frame, with the longest runs. Returns how many. */
static uint32_t code(uint8_t *nine, const uint8_t *b, uint32_t n, uint32_t hdr, uint32_t chkx)
{
    uint32_t i, j, c = 0, chk = hdr;

    put9(nine, c++, turned(hdr) << 1);
    for (i = 0; i < n; i = j) {
        for (j = i; j < n && b[j] == b[i]; j++)
            chk ^= rotl(b[j], j + 1);
        if (j - i >= 3) {
            put9(nine, c++, RUN << 1 | 1);
            put9(nine, c++, (j - i) << 1);
            put9(nine, c++, (uint32_t)b[i] << 1);
        } else {
            put9(nine, c++, (uint32_t)b[i] << 1);
            if (j - i == 2)
                put9(nine, c++, (uint32_t)b[i] << 1);
        }
    }
    put9(nine, c++, (chk ^ chkx) << 1);
    put9(nine, c++, END << 1 | 1);
    return c;
}

/* Reads one frame of an x line into the store. */
static int store_frame(const char **s)
{
    frame *f = (frame *)(void *)&store[used];
    uint8_t b[2 * CHARS];
    uint32_t hdr, chkx, mistake, c, v, i, n;
    int got, raw = get_word(s, "c");

    if (used + sizeof *f + CHARS * 9 / 8 + 4 > sizeof store)
        return 0;
    for (i = 0; i < sizeof *f + CHARS * 9 / 8 + 4; i++)
        store[used + i] = 0;
    if (raw) {
        got = get_bytes(s, b, sizeof b);
        if (got < 2 || got & 1)
            return 0;
        n = (uint32_t)got / 2;
        for (i = 0; i < n; i++)
            put9(f->nine, i, (b[2 * i] & 1) | (i ? b[2 * i + 1] : turned(b[2 * i + 1])) << 1);
    } else {
        if (!get_word(s, "f") || !get_x(s, &hdr) || !get_x(s, &chkx))
            return 0;
        got = get_bytes(s, b, 64);
        if (got < 0)
            return 0;
        n = code(f->nine, b, (uint32_t)got, hdr, chkx);
    }
    if (!get_u(s, &mistake) || !get_u(s, &c) || !get_u(s, &v))
        return 0;
    f->n = (uint8_t)n;
    f->mistake = (uint8_t)mistake;
    f->c = (uint8_t)c;
    f->v = NS(v);
    used = (uint32_t)((const uint8_t *)next_frame(f) - store);
    return 1;
}

static int store_plan(const char *s)
{
    uint32_t v[17], i, j, start = used;
    plan *p = (plan *)(void *)&store[used];

    for (i = 0; i < 17; i++)
        if (!get_u(&s, &v[i]))
            return 0;
    if (plans == MOST || used + sizeof *p > sizeof store || v[16] > 4)
        return 0;
    p->look = (uint16_t)NS(v[0]);
    p->step[0] = (uint16_t)NS(v[1]);
    p->step[1] = (uint16_t)NS(v[2]);
    p->dev[0] = (int16_t)((int32_t)NS(v[3]) - (int32_t)NS(20000));
    p->dev[1] = (int16_t)((int32_t)NS(v[4]) - (int32_t)NS(20000));
    p->delay = NS(v[5]);
    p->hold = v[6] * US(1);
    p->kind = (uint8_t)v[7];
    p->at = (uint16_t)v[8];
    p->before = (uint8_t)v[9];
    p->last = (uint8_t)v[10];
    p->clash = (uint8_t)v[11];
    p->bit = (uint8_t)v[12];
    p->from = (uint16_t)NS(v[13]);
    p->to = (uint16_t)NS(v[14]);
    p->on = (uint8_t)v[15];
    p->joins = (uint8_t)v[16];
    used += sizeof *p;
    for (i = 0; i < p->joins; i++) {
        uint32_t alone;

        if (!get_u(&s, &j) || !get_u(&s, &alone) || !store_frame(&s)) {
            used = start;
            return 0;
        }
        p->join[i] = (uint8_t)NS(j);
        p->alone[i] = (uint8_t)alone;
    }
    if (!get_u(&s, &j) || (j && !store_frame(&s))) {
        used = start;
        return 0;
    }
    p->answers = (uint8_t)j;
    plan_at[plans++] = (uint16_t)start;
    return 1;
}

static void put_n(uint32_t v)
{
    put_c(' ');
    put_u(v);
}

static void print_result(uint32_t k)
{
    const result *r = (const result *)(const void *)&store[result_at[k]];
    uint32_t i, c;

    put_n(r->state); put_n(r->at);
    put_s(" n");
    put_n(r->starts); put_n(r->won); put_n(r->lost); put_n(r->why);
    put_s(" p");
    for (i = 0; i < r->starts; i++)
        put_n(r->pause[i]);
    put_s(" c ");
    if (!r->n)
        put_c('-');
    for (i = 0; i < r->n; i++) {
        c = get9(r->nine, i);
        put_x((c & 1) << 8 | c >> 1, 3);
    }
    put_s(" t");
    put_n(r->falls); put_n(r->fall_min); put_n(r->fall_max);
    put_n(r->rises); put_n(r->rise_min); put_n(r->rise_max);
    put_n(r->steps); put_n(r->step_min); put_n(r->step_max);
    put_s(" e");
    put_n(r->fights); put_n(r->strays);
}

int main(void)
{
    wires_setup(0, W0);
    for (;;) {
        const char *s = line_get();
        uint32_t k, v;

        if (get_word(&s, "hello")) {
            put_s("P w1 ready");
        } else if (get_word(&s, "new")) {
            wires_free(W0);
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

            run_all(v);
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
