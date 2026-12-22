# Makefile
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
PROJECT_SOURCES = project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v

# Simulation models of the SRAM macros, for RTL and gate level alike (the netlist
# instantiates the macros). src/RM_IHPSG13_1P_*_c2_bm_bist.v are the port-only blackboxes
# for synthesis and are left out here, or the modules would be defined twice.
# -DFUNCTIONAL picks the behavioural model inside the PDK wrapper.
MACRO_DIR     = $(PWD)/../macro/RM_IHPSG13_1P_512x16_c2_bm_bist
MACRO_MODELS  = $(MACRO_DIR)/RM_IHPSG13_1P_core_behavioral_bm_bist.v
MACRO_MODELS += $(MACRO_DIR)/RM_IHPSG13_1P_512x16_c2_bm_bist.v
# The 1024-word program memory (branch int5): the PDK wrapper of the 1024x16 macro, on the
# same behavioural core (compiled once, from the 512x16 folder).
MACRO_MODELS += $(PWD)/../macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
COMPILE_ARGS += -DFUNCTIONAL
VERILOG_SOURCES += $(MACRO_MODELS)

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DSIM
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/verilog/sg13cmos5l_io.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_udp.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v

# this gets copied in by the GDS action workflow
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v

# SDF back-annotation, off by default: SDF=<path to the .sdf of one corner>. Turns on the
# specify blocks of the cell models and takes the SRAM macro's timed model (its specify
# block receives the macro's clock-to-output delays from the SDF) instead of the
# functional one, which has no delay.
ifneq ($(SDF),)
COMPILE_ARGS := $(filter-out -DFUNCTIONAL,$(COMPILE_ARGS))
COMPILE_ARGS += -gspecify -ginterconnect -DSDF_FILE=\"$(SDF)\"
endif

endif

# ETH_PB=1: the 10BASE-T tests on the Protocol Block (tb.v ETH_PB, test/eth_pb_mode.py), own build.
ifneq ($(ETH_PB),)
COMPILE_ARGS += -DETH_PB
SIM_BUILD     = sim_build/ethpb
endif
# v2 C2: WAND=1 builds the wired-AND line model of tb.v (test_v2_c2)
ifeq ($(WAND),1)
WAND_DLY ?= 25
COMPILE_ARGS += -DWAND_BUS -DWAND_DLY=$(WAND_DLY)
SIM_BUILD     = sim_build/wand
endif

# NODUMP=1 leaves out the tb.fst dump of every net (see tb.v).
ifneq ($(NODUMP),)
COMPILE_ARGS += -DNODUMP
endif

# Allow sharing configuration between design and testbench via `include`:
COMPILE_ARGS 		+= -I$(SRC_DIR)

# Include the testbench sources. TB_TOP=tb2 picks the two-chip CAN bench of
# test_can_j7.py (tb2.v); the default is tb.v.
TB_TOP ?= tb
VERILOG_SOURCES += $(PWD)/$(TB_TOP).v
TOPLEVEL = $(TB_TOP)

# Bit-timing audit: EDGE_LOG=<file> logs every pin change with its clock number
# (edge_log.v, read by edge_audit.py).
ifneq ($(EDGE_LOG),)
VERILOG_SOURCES += $(PWD)/edge_log.v
COMPILE_ARGS    += -s edge_log
COCOTB_PLUSARGS += +edgelog=$(EDGE_LOG)
endif

# List test modules to run, separated by commas and without the .py suffix:
COCOTB_TEST_MODULES = test

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim
