// inv_cb 의 파트너: 반송파 펄스 묶음으로 요청 프레임을 보내고, 노드의 답 프레임을 펄스마다 재면서 읽는 프로그램 (규격서만 보고 씀)
/*
 * W0 = REQ, ours. W1 = ANS, the node's. Both are pulled low or let go. Times of the text are in us; here ns or us, 144 ticks are 1 us.
 *
 * x <wait> <look> <per0> <per1> <low> <gap0> <gap1>  <z0> <z1> <o0> <o1> <end>  <odd> <len>  <hold> <noise> <pulses> <late> <lates>
 *   <ref> <frame> <bits>
 * One x line is one request and what follows it.                                                          ok <k>
 *   wait        us from the last falling edge of the exchange before (on either wire) to our first falling edge. If no answer came,
 *               it is made 4 ms at least (section 5, partner rules). The first exchange counts from `go`.
 *   look        us from the request's last falling edge for which we wait for the answer: 3000 (section 5); less if the list knows that
 *               none comes and the next request is quicker than the partner's rules allow. ANS is watched all the time.
 *   per0 per1   ns from falling edge to falling edge in a burst, in turn (section 1: 27.5 to 28.1 us)
 *   low         ns of low in each pulse (13.4 to 14.4 us)
 *   gap0 gap1   ns from the last rising edge of a burst to the next burst, in turn (330 to 370 us)
 *   z0 z1       periods of a 0, for even and odd bits (section 2: 12)
 *   o0 o1       periods of a 1, for even and odd bits (24)
 *   end         periods of the end mark (48); 0: no end mark
 *   odd len     burst number odd - 1 has len periods, whatever it stands for; odd = 0: no such burst
 *   hold        us for which the last pulse stays low; 0: as the others
 *   noise       us from the request's last falling edge to the first of `pulses` pulses that do not belong to a frame.
 *               pulses = 255: one falling edge, and REQ stays low until the answer is over. 254: REQ repeats every edge of the answer
 *   late lates  the same after the answer: us from its last falling edge to the first of `lates` pulses; with pulses = 255 and lates = 0:
 *               to the moment at which we let REQ go
 *   ref         1: this is a good request with C = 80, so its last falling edge is the reference event (section 4)
 *   frame       f <C> <T> <kx> <data>    T is four digits, or - for our own count. K is worked out here and xored with kx.
 *               b <bytes>                these bytes, as they are
 *   bits        how many bits are sent before the end mark; 0: all bits of the frame
 *
 * r <k> <state> <us from go> t <T as sent> <since> a <turn> <since> <bursts> <end> <odds> <odd> <len> <bits>
 *   p <periods> <min> <max> l <lows> <min> <max> g <gaps> <min> <max> z <strays> <between>
 *   state 0: not reached in the time of `go`, 2: done.
 *   since: us from the reference event to the first falling edge of the request, and of the answer; - before the first reference event.
 *   turn: ticks from the request's last falling edge to the answer's first one; 0: no answer. bursts: how many bursts the answer has.
 *   end: periods of its last burst, if they are more than 36. odds: bursts that are not 12, 24 or 48 long; odd, len: the first of them.
 *   bits: a digit for four bursts, first one highest: 1 for more than 18 periods. The end mark is not among them.
 *   periods, lows, gaps in ticks. strays: falling edges of ANS where the node must be silent. between: falling edges 40 to 100 us after
 *   the one before, and a wire that stays low.
 */
#include <stddef.h>
#include "wires.h"
#include "console.h"

enum { MOST = 400, BYTES = 66 };                        /* 65 bytes are one too many for the node */
enum { OWN_T = 1, OWN_K = 2 };

typedef struct {
    uint32_t wait, gap[2];                              /* ticks */
    uint16_t per[2], low;                               /* ticks */
    uint16_t bits, odd, hold, noise, late, look;        /* the last four: us */
    uint8_t  len, pulses, lates, end, ref, how, n;      /* n: bytes of the frame */
    uint8_t  z[2], o[2];
    uint8_t  b[];                                       /* C, T, data, K (or what K is xored with) */
} plan;

typedef struct {
    uint32_t at, since_q, since_a, turn;
    uint32_t gap_min, gap_max;
    uint16_t t, bursts, odds, odd, len, end;
    uint16_t periods, per_min, per_max, lows, low_min, low_max, gaps, strays, between;
    uint8_t  state;
    uint8_t  bit[BYTES];                                /* only what is used is kept */
} result;

typedef uint32_t __attribute__((may_alias)) word;

static uint8_t  store[60000] __attribute__((aligned(4)));    /* first the plans, then the results */
static uint16_t plan_at[MOST], result_at[MOST];
static uint32_t used, plans, results, full;

static result   now_r;                                  /* the exchange that is running */
static uint32_t lv;                                     /* ANS at the last look: W1 or 0 */
static tick     last;                                   /* the last falling edge of the exchange */

#define LESS(a, b)  ((a) < (b) ? (a) : (b))
#define MORE(a, b)  ((a) > (b) ? (a) : (b))
#define NEVER 0xFFFFFFFFu

/* ---- the time since the reference event ---------------------------------------------------------------------------------------- */

static uint32_t counting, ref_ms;                       /* whole ms from the reference event to ref_at */
static tick     ref_at;

/* us from the reference event to t. Asked for every few 100 ms, so ref_at is never far behind. */
static uint32_t since_ref(tick t)
{
    uint32_t ms = (tick)(t - ref_at) / US(1000);

    if (!counting)
        return NEVER;
    ref_at += ms * US(1000);
    ref_ms += ms;
    return ref_ms * 1000 + (tick)(t - ref_at) / US(1);
}

/* ---- the request --------------------------------------------------------------------------------------------------------------- */

/* wait_to returns 3 to 14 ticks late, and the wire changes 4 to 10 after the call of wires_set: 15 in the middle. */
#define EARLIER 15

/* Until t the node has to be silent. */
static void quiet_until(tick t)
{
    tick e;

    while (wait_change(W1, lv, t, &e) != lv) {
        lv ^= W1;
        if (!lv)
            now_r.strays++;
    }
}

static uint8_t out[BYTES];

/* Section 3: the bytes of the frame, with our count and the check. It takes about 20 us at most. */
static void make_frame(const plan *p)
{
    uint32_t i, k = 0, c, n = p->n;

    for (i = 0; i < n; i++)
        out[i] = p->b[i];
    if (p->how & OWN_T) {
        out[1] = (uint8_t)(now_r.t >> 8);
        out[2] = (uint8_t)now_r.t;
    }
    if (p->how & OWN_K) {
        for (i = 0; i + 1 < n; i++) {
            c = (uint32_t)out[i] << (i & 7);
            k ^= c | c >> 8;
        }
        out[n - 1] ^= (uint8_t)k;
    }
}

/* One pulse: low at t, let go at t + low. The node has to be silent before and during it. */
static void pulse(tick t, tick low)
{
    quiet_until(t - US(1));
    wait_to(t - EARLIER);
    wires_set(W0, 0);
    quiet_until(t + low - US(1));
    wait_to(t + low - EARLIER);
    wires_free(W0);
}

/* Sends the request. t: its first falling edge. Leaves the last one in `last`. */
static void send_request(const plan *p, tick t)
{
    uint32_t i, j, n, bits = p->bits ? p->bits : 8u * p->n, bursts = bits + (p->end != 0);

    for (i = 0; i < bursts; i++) {
        n = i == bits ? p->end : out[i >> 3] >> (7 - (i & 7)) & 1 ? p->o[i & 1] : p->z[i & 1];
        if (i + 1 == p->odd)
            n = p->len;
        for (j = 0; j < n; j++) {
            last = t;
            if (p->hold && i + 1 == bursts && j + 1 == n)
                break;
            pulse(t, p->low);
            t += p->per[j & 1];
        }
        t = last + p->low + p->gap[i & 1];
    }
    if (p->hold)
        pulse(last, US(1) * p->hold);
}

/* ---- the answer ---------------------------------------------------------------------------------------------------------------- */

static void take_burst(uint32_t i, uint32_t n)
{
    if (i < 8 * BYTES && n > 18)
        now_r.bit[i >> 3] |= (uint8_t)(0x80 >> (i & 7));
    if (n != 12 && n != 24 && n != 48) {
        if (!now_r.odds) {
            now_r.odd = (uint16_t)i;
            now_r.len = (uint16_t)n;
        }
        now_r.odds++;
    }
}

/* Reads the answer up to 1.0 ms after its last falling edge, or 60 us behind an end mark: a later edge does not belong to it any more.
 * t: its first falling edge. echo: W0 if REQ repeats every edge, or 0. */
static void read_answer(tick t, uint32_t echo)
{
    result *r = &now_r;
    uint32_t i, n, d;
    tick rise, next = t;

    last = t;
    for (i = 0;; i++) {
        for (n = 1;; n++) {                                     /* ANS is low since `last` */
            wires_set(echo, 0);
            if (!wait_change(W1, 0, last + US(100), &rise)) {
                r->between++;                                   /* it stays low: no carrier any more */
                return;
            }
            wires_free(echo);
            d = rise - last;
            r->lows++;
            r->low_min = (uint16_t)LESS(r->low_min, d);
            r->low_max = (uint16_t)MORE(r->low_max, d);
            lv = wait_change(W1, W1, last + (n > 36 ? US(60) : US(1000)), &next);
            d = next - last;
            if (lv || d > US(70))
                break;
            last = next;
            r->between += d > US(40);
            r->periods++;
            r->per_min = (uint16_t)LESS(r->per_min, d);
            r->per_max = (uint16_t)MORE(r->per_max, d);
        }
        r->bursts++;
        if (lv && n > 36) {                                     /* an end mark is the last burst */
            r->end = (uint16_t)n;
            if (n != 48)
                take_burst(8 * BYTES, n);
        } else {
            take_burst(i, n);
        }
        if (lv)
            return;
        r->between += next - last < US(100);
        d = next - rise;
        r->gaps++;
        r->gap_min = LESS(r->gap_min, d);
        r->gap_max = MORE(r->gap_max, d);
        last = next;
    }
}

/* ---- one exchange -------------------------------------------------------------------------------------------------------------- */

/* Falling edges on REQ that belong to no frame, the first one at t. */
static void noise(tick t, uint32_t n)
{
    for (; n; n--) {
        last = t;
        pulse(t, US(14));
        t += US(28);
    }
}

static void exchange(const plan *p, tick start)
{
    result *r = &now_r;
    tick t, q;

    quiet_until(start - US(60));
    r->since_q = since_ref(start);
    r->t = (uint16_t)(p->how & OWN_T ? r->since_q / 1000 < 0xFFFF ? r->since_q / 1000 : 0xFFFF : (uint32_t)p->b[1] << 8 | p->b[2]);
    make_frame(p);
    send_request(p, start);
    q = last;
    if (p->ref) {
        counting = 1;
        ref_ms = 0;
        ref_at = q;
    }
    if (p->pulses == 255) {
        last = q + US(1) * p->noise;
        quiet_until(last);
        wires_set(W0, 0);
    } else if (p->pulses != 254) {
        noise(q + US(1) * p->noise, p->pulses);
    }
    if (!wait_change(W1, W1, q + US(1) * p->look, &t)) {        /* section 5: later than 3 ms there is no answer */
        lv = 0;
        r->turn = t - q;
        r->since_a = since_ref(t);
        read_answer(t, p->pulses == 254 ? W0 : 0);
        t = last;
        noise(t + US(1) * p->late, p->lates);
        if (p->pulses == 255)
            quiet_until(t + US(1) * p->late);
        last = t;
    }
    wires_free(W0);
    r->state = 2;
}

/* ---- all exchanges ------------------------------------------------------------------------------------------------------------- */

static void clear_result(void)
{
    word *w = (word *)(void *)&now_r, *end = w + (sizeof now_r + 3) / 4;

    while (w != end)
        *w++ = 0;
    now_r.per_min = now_r.low_min = 65535;
    now_r.gap_min = NEVER;
}

/* Puts the finished exchange into the store and clears now_r. It takes about 10 us. */
static void keep(void)
{
    uint32_t i, words = ((uint32_t)offsetof(result, bit) + LESS(now_r.bursts + 7u, 8u * BYTES) / 8 + 3) / 4;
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
    uint32_t k, ms = 0, us = 0, d;
    tick at = now(), start;

    last = at;
    lv = W1;
    counting = results = full = 0;
    clear_result();
    for (k = 0; k < plans; k++) {
        const plan *p = (const plan *)(const void *)&store[plan_at[k]];

        start = last + p->wait;
        d = (start - at) / US(1);                               /* the time since `go`: the clock wraps after 29.8 s */
        at += d * US(1);
        us += d;
        ms = us / 1000;
        if (ms >= seconds * 1000)
            break;
        now_r.at = us;
        exchange(p, start);
        if (!now_r.turn && p->look >= 3000 && k + 1 < plans) {  /* no answer: 4 ms at least, also where the list expects one */
            const plan *q = (const plan *)(const void *)&store[plan_at[k + 1]];

            if (q->wait < US(4000))
                last += US(4000) - q->wait;
        }
        if (k + 1 == plans)
            quiet_until(last + US(5000));                       /* after the last exchange ANS must stay as it is */
        keep();
    }
}

/* ---- lines --------------------------------------------------------------------------------------------------------------------- */

static int get_ns(const char **s, uint32_t *ticks)
{
    uint32_t v;

    if (!get_u(s, &v))
        return 0;
    *ticks = v / 1000 * US(1) + NS(v % 1000);
    return 1;
}

static int get_small(const char **s, uint32_t most, uint32_t *v)
{
    return get_u(s, v) && *v <= most;
}

/* Stores an x line. 0: something is wrong with it, or there is no room. */
static int store_plan(const char *s)
{
    plan *p = (plan *)(void *)&store[used];
    uint32_t v[8], i, size;
    int n;

    if (plans == MOST || used + offsetof(plan, b) + BYTES > sizeof store)
        return 0;
    if (!get_u(&s, &v[0]) || v[0] > 10000000 || !get_small(&s, 60000, &v[1]))
        return 0;
    p->wait = v[0] * US(1);
    p->look = (uint16_t)v[1];
    if (!get_ns(&s, &v[0]) || !get_ns(&s, &v[1]) || !get_ns(&s, &v[2]) || !get_ns(&s, &p->gap[0]) || !get_ns(&s, &p->gap[1]))
        return 0;
    p->per[0] = (uint16_t)v[0];
    p->per[1] = (uint16_t)v[1];
    p->low = (uint16_t)v[2];
    for (i = 0; i < 5; i++)
        if (!get_small(&s, 255, &v[i]))
            return 0;
    p->z[0] = (uint8_t)v[0];
    p->z[1] = (uint8_t)v[1];
    p->o[0] = (uint8_t)v[2];
    p->o[1] = (uint8_t)v[3];
    p->end = (uint8_t)v[4];
    if (!get_small(&s, 600, &v[0]) || !get_small(&s, 255, &v[1]) || !get_small(&s, 60000, &v[2]) || !get_small(&s, 60000, &v[3]) ||
        !get_small(&s, 255, &v[4]) || !get_small(&s, 60000, &v[5]) || !get_small(&s, 255, &v[6]) || !get_small(&s, 1, &v[7]))
        return 0;
    p->odd = (uint16_t)v[0];
    p->len = (uint8_t)v[1];
    p->hold = (uint16_t)v[2];
    p->noise = (uint16_t)v[3];
    p->pulses = (uint8_t)v[4];
    p->late = (uint16_t)v[5];
    p->lates = (uint8_t)v[6];
    p->ref = (uint8_t)v[7];
    if (get_word(&s, "f")) {
        p->how = OWN_K;
        if (!get_x(&s, &v[0]))
            return 0;
        v[1] = 0;
        if (get_word(&s, "-"))
            p->how |= OWN_T;
        else if (!get_x(&s, &v[1]))
            return 0;
        if (!get_x(&s, &v[2]) || (n = get_bytes(&s, &p->b[3], BYTES - 4)) < 0)
            return 0;
        p->b[0] = (uint8_t)v[0];
        p->b[1] = (uint8_t)(v[1] >> 8);
        p->b[2] = (uint8_t)v[1];
        p->b[n + 3] = (uint8_t)v[2];
        p->n = (uint8_t)(n + 4);
    } else if (get_word(&s, "b")) {
        p->how = 0;
        if ((n = get_bytes(&s, p->b, BYTES)) < 0)
            return 0;
        p->n = (uint8_t)n;
    } else {
        return 0;
    }
    if (!get_small(&s, 8u * p->n, &v[0]))
        return 0;
    p->bits = (uint16_t)v[0];
    size = ((uint32_t)offsetof(plan, b) + p->n + 3) & ~3u;
    plan_at[plans++] = (uint16_t)used;
    used += size;
    return 1;
}

static void put_num(uint32_t v)
{
    put_c(' ');
    put_u(v);
}

static void put_since(uint32_t v)
{
    if (v == NEVER)
        put_s(" -");
    else
        put_num(v);
}

static void put_result(uint32_t k)
{
    const result *r = (const result *)(const void *)&store[result_at[k]];

    put_s("r");
    put_num(k);
    if (k >= results) {
        put_s(" 0");
        put_nl();
        return;
    }
    put_num(r->state);
    put_num(r->at);
    put_s(" t ");
    put_x(r->t, 4);
    put_since(r->since_q);
    put_s(" a");
    put_num(r->turn);
    put_since(r->since_a);
    put_num(r->bursts);
    put_num(r->end);
    put_num(r->odds);
    put_num(r->odd);
    put_num(r->len);
    put_c(' ');
    put_bytes(r->bit, LESS((r->bursts - (r->end != 0) + 7u) / 8, (uint32_t)BYTES));
    put_s(" p");
    put_num(r->periods);
    put_num(r->per_min);
    put_num(r->per_max);
    put_s(" l");
    put_num(r->lows);
    put_num(r->low_min);
    put_num(r->low_max);
    put_s(" g");
    put_num(r->gaps);
    put_num(r->gap_min);
    put_num(r->gap_max);
    put_s(" z");
    put_num(r->strays);
    put_num(r->between);
    put_nl();
}

int main(void)
{
    const char *s;
    uint32_t v, k, plans_end = 0;

    wires_setup(0, W0 | W1);
    for (;;) {
        s = line_get();
        if (get_word(&s, "hello")) {
            put_s("P cb ready");
            put_nl();
        } else if (get_word(&s, "new")) {
            wires_free(W0 | W1);
            plans = results = used = plans_end = 0;
            put_s("ok");
            put_nl();
        } else if (get_word(&s, "x")) {
            if (results || !store_plan(s)) {
                put_s("error x");
            } else {
                plans_end = used;
                put_s("ok");
                put_num(plans - 1);
            }
            put_nl();
        } else if (get_word(&s, "go") && get_u(&s, &v)) {
            used = plans_end;
            run_all(v);
            for (k = 0; k < plans; k++)
                put_result(k);
            put_s("end");
            put_num(plans);
            put_nl();
        } else {
            put_s("error");
            put_nl();
        }
    }
}
