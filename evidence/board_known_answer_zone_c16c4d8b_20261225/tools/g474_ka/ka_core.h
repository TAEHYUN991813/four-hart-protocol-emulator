// 정답을 아는 시험(SCK 상승 근처 자리 판)의 순수 계산 부분: 난수에서 클록 주기 T 와 읽는 순간 S 를 SCK 상승 근처 자리에서 고르고, 봉투(16 바이트)를 만들고, SHA-256 으로 봉인하는 함수 (G474 펌웨어와 PC 단위 시험이 함께 씀)
//
// A setting is (T, S) in ticks of the 144 MHz timer: one SPI bit lasts T ticks, SCK falls at 0 and
// rises at T / 2, and the host reads MISO S ticks after the fall (plus the fixed DMA delay).
#ifndef KA_CORE_H
#define KA_CORE_H
#include <stdint.h>

#define T_MIN 128u                       // 1.125 MHz
#define T_MAX 256u                       // 562.5 kHz
#define S_LOW 48u                        // the chip's firmware arms the next launch about 14 clocks after an SCK fall
#define SHAM_APART 24u                   // a false envelope differs by at least this many ticks in S (8.3 chip clocks)

static uint32_t s_min(uint32_t t) { return t > S_LOW + 170u ? t - 170u : S_LOW; }
static uint32_t s_max(uint32_t t) { return t - 16u < 185u ? t - 16u : 185u; }
// The zone: reading moments from 4 ticks before to 10 ticks after the host's own SCK rise (28 to 69 ns), where an ordinary
// SPI host reads. The first known-answer test left it out (the rise pushes the slowly rising MISO line over the input threshold,
// so the last good launch no longer follows S); this test draws the used setting only from it.
static int near_rise(uint32_t t, uint32_t s) { return 2u * s + 8u >= t && 2u * s <= t + 20u; }

typedef struct { uint16_t t, s; } setting_t;

// 0 .. n - 1, every value equally likely (words of the incomplete last block are drawn again)
static uint32_t below(uint32_t n, uint32_t (*rnd)(void))
{
    uint32_t lim = 0xFFFFFFFFu - 0xFFFFFFFFu % n, r;
    do r = rnd(); while (r >= lim);
    return r % n;
}

// zone_only 1: only settings in the zone (the used setting); 0: anywhere in the outer range (the other value of a false envelope)
static setting_t draw(uint32_t (*rnd)(void), int zone_only)
{
    setting_t x;
    x.t = (uint16_t)(T_MIN + below(T_MAX - T_MIN + 1u, rnd));
    do x.s = (uint16_t)(s_min(x.t) + below(s_max(x.t) - s_min(x.t) + 1u, rnd));
    while (zone_only && !near_rise(x.t, x.s));
    return x;
}

// used: the setting the host reads with. sealed: what the envelope says. In 1 trial of 16, chosen by the
// random generator, the two differ (a false envelope), which the judgement has to notice. The used setting is in the zone;
// the false one is drawn from the whole outer range (the first test's range and the zone together), S at least SHAM_APART away.
static void draw_trial(uint32_t (*rnd)(void), setting_t *used, setting_t *sealed)
{
    *used = *sealed = draw(rnd, 1);
    if (below(16u, rnd) == 0)
        do *sealed = draw(rnd, 0);
        while (sealed->s + SHAM_APART > used->s && used->s + SHAM_APART > sealed->s);
}

// 12 random bytes, then T and S of the envelope, big-endian
static void envelope(uint32_t (*rnd)(void), setting_t x, uint8_t e[16])
{
    for (int i = 0; i < 3; i++) {
        uint32_t r = rnd();
        for (int k = 0; k < 4; k++) e[4 * i + k] = (uint8_t)(r >> (24 - 8 * k));
    }
    e[12] = (uint8_t)(x.t >> 8); e[13] = (uint8_t)x.t;
    e[14] = (uint8_t)(x.s >> 8); e[15] = (uint8_t)x.s;
}

// SHA-256 (FIPS 180-4) of the 16 bytes of an envelope: one block
static void sha256_16(const uint8_t m[16], uint8_t out[32])
{
    static const uint32_t K[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
        0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
        0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
        0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
        0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2 };
    uint32_t h[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
    uint32_t w[64], v[8];
#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))
    for (int i = 0; i < 4; i++)
        w[i] = (uint32_t)m[4 * i] << 24 | (uint32_t)m[4 * i + 1] << 16 | (uint32_t)m[4 * i + 2] << 8 | m[4 * i + 3];
    w[4] = 0x80000000u;
    for (int i = 5; i < 15; i++) w[i] = 0;
    w[15] = 128;                         // message length in bits
    for (int i = 16; i < 64; i++) {
        uint32_t a = w[i - 15], b = w[i - 2];
        w[i] = w[i - 16] + (ROR(a, 7) ^ ROR(a, 18) ^ (a >> 3)) + w[i - 7] + (ROR(b, 17) ^ ROR(b, 19) ^ (b >> 10));
    }
    for (int i = 0; i < 8; i++) v[i] = h[i];
    for (int i = 0; i < 64; i++) {
        uint32_t t1 = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
        uint32_t t2 = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        for (int k = 7; k > 0; k--) v[k] = v[k - 1];
        v[4] += t1; v[0] = t1 + t2;
    }
    for (int i = 0; i < 8; i++) {
        h[i] += v[i];
        for (int k = 0; k < 4; k++) out[4 * i + k] = (uint8_t)(h[i] >> (24 - 8 * k));
    }
#undef ROR
}
#endif
