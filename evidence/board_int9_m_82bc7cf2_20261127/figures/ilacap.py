# 오프라인 ILA 파형 창을 XTEST 로 끌어 확대하고 창을 찍는 보조 함수(11-27 게시 그림)
import os, sys, time
os.environ['DISPLAY'] = ':97'
os.environ.setdefault('CAP_OUT', os.path.dirname(os.path.abspath(__file__)) + '/cap')
sys.path.insert(0, os.path.expanduser('~/.claude/skills/vivado-gui-capture'))
import vivado_gui as g
from Xlib import X
from Xlib.ext import xtest

def drag(x0, x1, y):
    g.move(x0, y)
    xtest.fake_input(g.dsp, X.ButtonPress, 1); g.dsp.sync(); time.sleep(0.2)
    for x in range(int(x0), int(x1), 8):
        g.move(x, y)
    g.move(x1, y); time.sleep(0.2)
    xtest.fake_input(g.dsp, X.ButtonRelease, 1); g.dsp.sync(); time.sleep(1.5)

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'drag':
        drag(float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])); g.cap(sys.argv[5])
    elif cmd == 'cap':
        g.cap(sys.argv[2])
    elif cmd == 'click':
        g.click(float(sys.argv[2]), float(sys.argv[3])); g.cap(sys.argv[4])
