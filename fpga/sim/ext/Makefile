# 외부 host 최상위(zcu104_pe_ext_top)에 host 라이브러리의 bring-up 을 가하는 cocotb 시뮬레이션(Icarus, primitive 는 xilinx_stubs.v)
# cd fpga/sim/ext && make -B            (CTRL=1: the bench without the gpo0 wire, test_ext_top expects gpio to fail;
#                                        TOP_V=<file>: another copy of the top, for a control with a weakened top)
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(PWD)/../../..

# As fpga/zcu104/build_ext.tcl: every file of src/ except the SRAM macro's blackbox, and
# the RAM models in their place.
VERILOG_SOURCES += $(filter-out %RM_IHPSG13_1P_512x16_c2_bm_bist.v %RM_IHPSG13_1P_1024x16_c2_bm_bist.v,$(wildcard $(ROOT)/src/*.v))
VERILOG_SOURCES += $(ROOT)/fpga/common/RM_IHPSG13_1P_512x16_c2_bm_bist_fpga.v
VERILOG_SOURCES += $(ROOT)/fpga/common/RM_IHPSG13_1P_1024x16_c2_bm_bist_fpga.v
TOP_V ?= $(ROOT)/fpga/zcu104/zcu104_pe_ext_top.v
VERILOG_SOURCES += $(TOP_V)
VERILOG_SOURCES += $(PWD)/xilinx_stubs.v $(PWD)/tb_ext.v
COMPILE_ARGS    += -I$(ROOT)/src
ifneq ($(CTRL),)
COMPILE_ARGS    += -DCTRL_GPO0_OPEN
export EXT_CTRL = 1
endif

TOPLEVEL = tb_ext
COCOTB_TEST_MODULES = test_ext_top
export PYTHONPATH := $(ROOT)/test:$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
