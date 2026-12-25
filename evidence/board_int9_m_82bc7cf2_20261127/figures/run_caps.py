# .ila 원본을 GUI 에서 차례로 열어 전체와 확대 화면을 찍는 자동화(make_ila_overview.py 입력 파일 이름으로 저장)
import os, sys, time, shutil
sys.path.insert(0, '/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/ilagui'); sys.path.insert(0, '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/pub_int9_mem512/docs/board/src')
import ilacap as c
import make_ila_overview as mo
from Xlib import X
from Xlib.ext import xtest
g = c.g
E = '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/40_BOARD_EVIDENCE_20261119'
JOBS = {
 's1':   (E+'/s1_read_20261127_1447/04_capture_data/82bc7cf2/y0_trig.ila', [('03_vivado_ila_Z1_s1_falls.png', 150, 1450, None)]),
 'g5a_sum8': (E+'/regress_g5a_82bc7cf2_20261127_1450/04_capture_data/sum8_first_0x55.ila', [('03_vivado_ila_Z1_burst.png', 380, 1250, None), ('04_vivado_ila_Z2_first_bytes.png', 400, 640, 0)]),
 'g5a_cls': (E+'/regress_g5a_82bc7cf2_20261127_1450/04_capture_data/classify_manchester.ila', [('03_vivado_ila_Z1_burst.png', 380, 1230, None), ('04_vivado_ila_Z2_first_bits.png', 400, 640, 0)]),
 'jtag': (E+'/regress_82bc7cf2_f446_jtag_swd_v2_20261127_1453/04_capture_data/jtag_h10.ila', [('03_vivado_ila_Z1_start.png', 0, 2000, None), ('04_vivado_ila_Z2_first_shifts.png', 40, 440, 0)]),
 'swd':  (E+'/regress_82bc7cf2_f446_jtag_swd_v2_20261127_1453/04_capture_data/swd_h10.ila', [('03_vivado_ila_Z1_packets.png', 3, 1900, None), ('04_vivado_ila_Z2_first_packet.png', 3, 400, 0)]),
}
Y0, Y1 = 300, 420
def tcl(cmd):
    g.click(400, 1040); g.typestr(cmd); g.key('Return'); time.sleep(6)
def diag(x0, x1):
    g.move(x0, Y0); xtest.fake_input(g.dsp, X.ButtonPress, 1); g.dsp.sync(); time.sleep(0.2)
    n = 20
    for i in range(1, n + 1): g.move(x0 + (x1 - x0) * i / n, Y0 + (Y1 - Y0) * i / n)
    time.sleep(0.2); xtest.fake_input(g.dsp, X.ButtonRelease, 1); g.dsp.sync(); time.sleep(2)
def shot(d, name):
    g.move(1910, 1075); time.sleep(0.8); p = g.cap('tmp'); shutil.copy(p, os.path.join(d, name)); return os.path.join(d, name)
for job in sys.argv[1:]:
    ila, zooms = JOBS[job]; d = '/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/ilagui/out/' + job; os.makedirs(d, exist_ok=True)
    if os.environ.get('NOOPEN') != '1': tcl('display_hw_ila_data [read_hw_ila_data %s]' % ila)
    g.click(519, 166); time.sleep(2)
    whole = shot(d, '02_vivado_ila_W_whole_16384.png')
    a, k, _ = mo.ruler(whole); print(job, 'whole ruler', round(a, 1), round(k, 5))
    prev = whole
    for fn, lo, hi, base in zooms:
        if base is None:
            g.click(519, 166); time.sleep(2); a, k, _ = mo.ruler(whole)
        else:
            a, k, _ = mo.ruler(prev)
        diag(max(a + k * lo, 870), a + k * hi)
        prev = shot(d, fn); a2, k2, v = mo.ruler(prev)
        print(job, fn, 'shows', round((862 - a2) / k2), round((1890 - a2) / k2))
