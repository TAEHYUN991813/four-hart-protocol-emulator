# coverage 빌드에 ccache 를 쓰게 하는 환경: 같은 컴파일을 되풀이하지 않음(Verilator 의 OBJCACHE 변수)
export LD_LIBRARY_PATH=/home/th/jane_sim/gitbin CCACHE_DIR=/home/th/jane_covmut_v4_prep/ccache CCACHE_TEMPDIR=/home/th/jane_covmut_v4_prep/ccache/tmp CCACHE_MAXSIZE=8G CCACHE_SLOPPINESS=pch_defines,time_macros OBJCACHE=ccache
