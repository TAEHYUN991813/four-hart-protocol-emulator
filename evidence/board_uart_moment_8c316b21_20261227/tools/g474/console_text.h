// console.h 의 글자 출력과 줄 해석 함수: 하드웨어가 필요 없어 마이크로컨트롤러와 시뮬레이션이 같은 글을 씀
#ifndef CONSOLE_TEXT_H
#define CONSOLE_TEXT_H

TXT_FN void put_s(const char *s) { while (*s) put_c(*s++); }
TXT_FN void put_u(uint32_t v)
{
    char b[10]; int n = 0;
    do { b[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) put_c(b[--n]);
}
TXT_FN void put_x(uint32_t v, int digits)
{
    for (int k = digits - 1; k >= 0; k--) put_c("0123456789abcdef"[(v >> (4 * k)) & 15u]);
}
TXT_FN void put_bytes(const uint8_t *b, uint32_t n)
{
    if (!n) put_c('-');
    for (uint32_t k = 0; k < n; k++) put_x(b[k], 2);
}
TXT_FN void put_nl(void) { put_c('\r'); put_c('\n'); }

TXT_FN const char *con_skip(const char *s) { while (*s == ' ' || *s == '\t') s++; return s; }
TXT_FN int con_end(char c) { return c == 0 || c == ' ' || c == '\t'; }
TXT_FN int con_hex(char c)
{
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
TXT_FN int get_word(const char **p, const char *w)
{
    const char *s = con_skip(*p);
    while (*w) if (*s++ != *w++) return 0;
    if (!con_end(*s)) return 0;
    *p = s;
    return 1;
}
TXT_FN int con_number(const char **p, uint32_t *v, uint32_t base)
{
    const char *s = con_skip(*p), *a = s;
    uint32_t x = 0;
    for (int d; (d = con_hex(*s)) >= 0 && (uint32_t)d < base; s++) x = x * base + (uint32_t)d;
    if (s == a || !con_end(*s)) return 0;
    *p = s; *v = x;
    return 1;
}
TXT_FN int get_u(const char **p, uint32_t *v) { return con_number(p, v, 10u); }
TXT_FN int get_x(const char **p, uint32_t *v) { return con_number(p, v, 16u); }
TXT_FN int get_bytes(const char **p, uint8_t *buf, uint32_t max)
{
    const char *s = con_skip(*p);
    uint32_t n = 0;
    if (*s == '-' && con_end(s[1])) { *p = s + 1; return 0; }
    if (con_end(*s)) return -1;
    for (; !con_end(*s); s += 2, n++) {
        int h = con_hex(s[0]), l = h < 0 ? -1 : con_hex(s[1]);
        if (l < 0 || n >= max) return -1;
        buf[n] = (uint8_t)(h << 4 | l);
    }
    *p = s;
    return (int)n;
}
#endif
