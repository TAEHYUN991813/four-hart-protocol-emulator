// 상대 장치의 C 프로그램이 PC 와 주고받는 직렬 선(115200 baud)의 줄 입력과 출력 함수: 마이크로컨트롤러와 함께 시뮬레이션이 같은 이름을 씀
/*
 * One command a line, one answer a line. The PC waits for the answer before it sends the next line (after "go" it waits for "end").
 * A character needs 87 us on the serial line, and put_* waits when more than 8 are on their way: never print while the partner has
 * to watch the wires.
 */
#ifndef CONSOLE_H
#define CONSOLE_H
#include <stdint.h>

#define LINE_SIZE 1024                               /* a line has at most 1023 characters; what is beyond is dropped */

#ifdef WIRES_SIM
#define CON_FN extern
#else
#define CON_FN static inline __attribute__((unused))
#endif
#define TXT_FN static inline __attribute__((unused))

/* Is a whole line there? Never waits. */
CON_FN int line_poll(void);

/* The next line, without its end; waits for it. The text stays until the next call of line_get or line_poll. */
CON_FN const char *line_get(void);

CON_FN void put_c(char c);
TXT_FN void put_s(const char *s);
TXT_FN void put_u(uint32_t v);                       /* decimal */
TXT_FN void put_x(uint32_t v, int digits);           /* hexadecimal, 0-9a-f, the lowest `digits` digits (1 to 8) */
TXT_FN void put_bytes(const uint8_t *b, uint32_t n); /* two digits for each byte, "-" for none: what get_bytes reads */
TXT_FN void put_nl(void);                            /* ends the line */

/* Readers: each skips blanks, reads at *p, and moves *p behind what it took. If there is nothing for it, *p stays where it was. */
TXT_FN int get_word(const char **p, const char *w);  /* 1 if the next word is w, else 0 */
TXT_FN int get_u(const char **p, uint32_t *v);       /* decimal; 1 = yes, 0 = no number there */
TXT_FN int get_x(const char **p, uint32_t *v);       /* hexadecimal, both cases, no 0x in front; 1 = yes, 0 = no */
TXT_FN int get_bytes(const char **p, uint8_t *buf, uint32_t max);
                                                     /* two digits for each byte, no blanks between them; returns how many bytes; 0 for a
                                                        lone "-"; -1 if there is no hex string, an odd number of digits or more than max bytes */

#ifndef WIRES_SIM
#include "console_g474.h"
#endif
#include "console_text.h"                            /* the functions that need no hardware: the same text in both builds */
#endif
