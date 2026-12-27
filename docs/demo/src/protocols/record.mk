# test/Makefile 에 기록기(rec.v)를 더해 시험 하나를 Verilator 로 돌리는 make 파일. test/ 에서 부름 (record.sh)
SIM = verilator
VERILOG_SOURCES += $(PWD)/../docs/demo/src/protocols/rec.v
COCOTB_PLUSARGS += +rec=$(REC)
# SYNTHESIS: the fine delay lines are plain wires, as in the model of the page. Only the signals of tb are public.
COMPILE_ARGS    += --timing -O3 --x-assign fast --x-initial fast --noassert -DSYNTHESIS -Wno-fatal -Wno-lint -Wno-style
EXTRA_ARGS      += --no-public-flat-rw --public-depth 1
BUILD_ARGS      += OPT_FAST=-O2 OPT_SLOW=-O0 OPT_GLOBAL=-O2
export PYTHONPATH := $(PWD):$(PWD)/../tools:$(PWD)/../docs/demo/src/protocols:$(PWD)/../heldout/sigrok_list/test:$(PYTHONPATH)
include Makefile
