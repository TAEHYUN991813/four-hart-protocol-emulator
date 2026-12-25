// ka_core.h 를 PC 에서 시험: 봉투와 해시를 찍어 test_core.py 가 hashlib 과 대조하고, 뽑힌 설정의 범위와 가짜 봉투의 비율을 셈
#include <stdio.h>
#include <stdlib.h>
#include "ka_core.h"
static uint32_t x = 2463534242u;
static uint32_t rnd(void) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }
int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 1000;
    for (int i = 0; i < n; i++) {
        setting_t u, s; uint8_t e[16], h[32];
        draw_trial(rnd, &u, &s); envelope(rnd, s, e); sha256_16(e, h);
        printf("%u %u %u %u ", u.t, u.s, s.t, s.s);
        for (int k = 0; k < 16; k++) printf("%02x", e[k]);
        printf(" ");
        for (int k = 0; k < 32; k++) printf("%02x", h[k]);
        printf("\n");
    }
    return 0;
}
