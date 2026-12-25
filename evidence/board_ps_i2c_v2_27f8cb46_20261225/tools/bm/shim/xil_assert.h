/* embeddedsw shim: 단언은 표준 오류에 적고 프로그램을 끝냄(ps_hosts bm) */
#ifndef XIL_ASSERT_H
#define XIL_ASSERT_H
#include <stdio.h>
#include <stdlib.h>
#include "xil_types.h"
#define XIL_ASSERT_NONE 0U
#define XIL_ASSERT_OCCURRED 1U
#define Xil_AssertVoid(e)    do { if (!(e)) { fprintf(stderr, "XIL_ASSERT %s:%d %s\n", __FILE__, __LINE__, #e); exit(70); } } while (0)
#define Xil_AssertNonvoid(e) do { if (!(e)) { fprintf(stderr, "XIL_ASSERT %s:%d %s\n", __FILE__, __LINE__, #e); exit(70); } } while (0)
#define Xil_AssertVoidAlways()    do { fprintf(stderr, "XIL_ASSERT_ALWAYS %s:%d\n", __FILE__, __LINE__); exit(70); } while (0)
#define Xil_AssertNonvoidAlways() do { fprintf(stderr, "XIL_ASSERT_ALWAYS %s:%d\n", __FILE__, __LINE__); exit(70); } while (0)
#endif
