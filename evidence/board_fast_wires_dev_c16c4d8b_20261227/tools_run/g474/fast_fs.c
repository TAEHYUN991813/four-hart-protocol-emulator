// 규약을 전혀 모르는 재생 프로그램: PC 가 준 높낮이와 시각을 fast.h 로 그대로 내보내고 W0, W1 에 적힌 변화를 그대로 돌려줌
/*
 *   x n <mask of wires> <start, us after go> <end, us> <push-pull from, ns> <push-pull to, ns, 0 = none>    a new exchange
 *   x e <ns> <level> <ns> <level> ...                                                                       more of its list
 *   setup <push_pull> <shared> <rest>  as "x s ..", first
 * After "go": r <k> <fast_load> <fast_wait> <strays W0> <strays W1> <own edges> <worst> <n0> <n1> then <tick>:<level> of W0 and of W1
 */
#include "fast.h"
#include "console.h"
#define EX 24
static edge list[3000], heard[1024];
static struct { uint32_t mask, at, end, from, to, first, n; } ex[EX];
static uint32_t exs, edges, stored;

int main(void)
{
    uint32_t a[5];
    fast_setup(W0 | W2 | W3, 0, W2 | W3);
    for (;;) {
        const char *p = line_get();
        if (get_word(&p, "hello")) put_s("P fs ready\n");
        else if (get_word(&p, "new")) { exs = edges = stored = 0; put_s("ok\n"); }
        else if (get_word(&p, "x")) {
            if (get_word(&p, "s")) { for (uint32_t i = 0; i < 3; i++) get_u(&p, &a[i]); fast_setup(a[0], a[1], a[2]); }
            else if (get_word(&p, "n")) {
                for (uint32_t i = 0; i < 5; i++) get_u(&p, &a[i]);
                ex[exs].mask = a[0]; ex[exs].at = a[1]; ex[exs].end = a[2]; ex[exs].from = a[3]; ex[exs].to = a[4]; ex[exs].first = edges; ex[exs++].n = 0;
            } else if (get_word(&p, "e")) while (get_u(&p, &a[0]) && get_u(&p, &a[1])) { list[edges].t = NS(a[0]); list[edges++].level = a[1]; ex[exs - 1].n++; }
            put_s("ok "); put_u(stored++); put_nl();
        } else if (get_word(&p, "go")) {
            tick t0 = now();
            static uint32_t res[EX][6], where[EX][3];
            static edge all[4000];
            uint32_t m = 0;
            for (uint32_t k = 0; k < exs; k++) {
                res[k][2] = k ? fast_strays(W0) : 0; res[k][3] = k ? fast_strays(W1) : 0;
                res[k][0] = fast_load(ex[k].mask, list + ex[k].first, ex[k].n);
                if (ex[k].to) fast_drive(NS(ex[k].from), NS(ex[k].to));
                fast_go(t0 + US(ex[k].at));
                res[k][1] = fast_wait(US(ex[k].end));
                res[k][4] = fast_own; res[k][5] = fast_worst;
                for (uint32_t w = 0; w < 2; w++) {
                    uint32_t n = fast_edges(w ? W1 : W0, heard, 1024);
                    where[k][w] = m;
                    for (uint32_t i = 0; i < n && m < 4000; i++) all[m++] = heard[i];
                    where[k][w + 1] = m;
                }
            }
            for (uint32_t k = 0; k < exs; k++) {
                put_s("r "); put_u(k);
                for (uint32_t i = 0; i < 6; i++) { put_s(" "); put_u(res[k][i]); }
                put_s(" "); put_u(where[k][1] - where[k][0]); put_s(" "); put_u(where[k][2] - where[k][1]);
                for (uint32_t i = where[k][0]; i < where[k][2]; i++) { put_s(" "); put_u(all[i].t); put_s(":"); put_u(all[i].level != 0); }
                put_nl();
            }
            put_s("end "); put_u(exs); put_nl();
        } else put_s("?\n");
    }
}
