# SPWLOOP .ila 세 개를 GUI 에서 열어 spw_peer_probe 를 펼치고 전체와 확대 화면을 찍는 자동화(make_ila_overview.py 입력 이름)
import os, sys, time, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/pub_int9_mem512/docs/board/src')
import ilacap as c
import make_ila_overview as mo
from Xlib import X
from Xlib.ext import xtest
g = c.g
E = '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/40_BOARD_EVIDENCE_20261119'
JOBS = {
 'spw_link': (E + '/spwloop_ila1_2d74296b_20261128_0211/04_capture_data/link_start.ila',
              [('03_vivado_ila_Z1_link_start.png', 12400, 14300, None), ('04_vivado_ila_Z2_peer_first_null.png', 13560, 13820, 0)]),
 'spw_c1':   (E + '/spwloop_ila_2d74296b_20261128_0201/04_capture_data/c1_data.ila',
              [('03_vivado_ila_Z1_data.png', 2000, 2500, None)]),
 'spw_e1b':  (E + '/spwloop_ila_2d74296b_20261128_0201/04_capture_data/e1b_inject.ila',
              [('03_vivado_ila_Z1_inject_relink.png', 900, 2700, None), ('04_vivado_ila_Z2_inject_cell.png', 960, 1060, 0)]),
}
Y0, Y1 = 300, 420
def tcl(cmd):
    g.click(400, 1040); g.typestr(cmd); g.key('Return'); time.sleep(8)
def diag(x0, x1):
    g.move(x0, Y0); xtest.fake_input(g.dsp, X.ButtonPress, 1); g.dsp.sync(); time.sleep(0.2)
    n = 20
    for i in range(1, n + 1): g.move(x0 + (x1 - x0) * i / n, Y0 + (Y1 - Y0) * i / n)
    time.sleep(0.2); xtest.fake_input(g.dsp, X.ButtonRelease, 1); g.dsp.sync(); time.sleep(2)
def shot(d, name):
    g.move(1910, 1075); time.sleep(0.8); p = g.cap('tmp'); shutil.copy(p, os.path.join(d, name)); return os.path.join(d, name)
for job in sys.argv[1:]:
    ila, zooms = JOBS[job]; d = os.path.dirname(os.path.abspath(__file__)) + '/out/' + job; os.makedirs(d, exist_ok=True)
    if os.environ.get('NOOPEN') != '1':
        tcl('display_hw_ila_data [read_hw_ila_data %s]' % ila)
        g.click(375, 471); time.sleep(2)        # expand spw_peer_probe[7:0]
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
