# 개발용 시험 도우미: 모사를 띄우고 프로그램을 올리고 가상 터미널로 SLIP 바이트를 주고받음
import os, sys, subprocess, time, tty, termios, struct, fcntl, select, json
J="<work>"; MINI=not os.path.isdir(J)
if MINI: B="<home>/jane_sim/web_director"; K=B+"/K"; W=B; TOOLS=B+"/lib/tools"; HOST=B+"/lib/host"; PED=B+"/lib/pe_demo_real.py"; sys.path.insert(0,B+"/lib")
else: K=J+"/GATE/v3v4_20261222/board_web_director_20261227"; W="<tmp>/web"; TOOLS=J+"/07_WT/c_director_20261227/tools"; HOST=J+"/07_WT/v4_pelper_20261222/host"; PED=J+"/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py"
sys.dont_write_bytecode=True
sys.path.insert(0,TOOLS); import peasm
os.environ.setdefault("PEHOST",HOST); os.environ.setdefault("PE_DEMO_REAL",PED)
RUN="/dev/shm/jane_web" if MINI else W
END,ESC=0xC0,0xDB
def enc(p): return bytes([END])+bytes(p).replace(b"\xdb",b"\xdb\xdd").replace(b"\xc0",b"\xdb\xdc")+bytes([END])
class Dec:
    def __init__(s): s.b=bytearray(); s.e=False; s.out=[]
    def feed(s,d):
        for c in d:
            if c==END:
                if s.b: s.out.append(bytes(s.b)); s.b=bytearray()
            elif c==ESC: s.e=True
            elif s.e: s.b.append({0xDC:END,0xDD:ESC}.get(c,c)); s.e=False
            else: s.b.append(c)
SIMS=[]
class Sim:
    def __init__(s,name="a",**o):
        s.d="%s/run_%s"%(RUN,name); os.makedirs(s.d,exist_ok=True)
        s.p=subprocess.Popen([W+"/vl/websim","out="+s.d]+["%s=%s"%(k,v) for k,v in o.items()],stdout=subprocess.PIPE,universal_newlines=True)
        SIMS.append(s)
        assert s.p.stdout.readline().strip()=="SIM_READY"
        os.environ["WEB_HOST"]=s.d+"/host"
        sys.path.insert(0,K+"/sim")
        import pe_demo; s.chip=pe_demo.open_chip(); s.io=s.chip.p.io
        s.fd=os.open(s.d+"/tty",os.O_RDWR|os.O_NOCTTY); tty.setraw(s.fd); s.dec=Dec()
    def baud(s,b):
        TCGETS2,TCSETS2=0x802C542A,0x402C542B
        t=bytearray(44); fcntl.ioctl(s.fd,TCGETS2,t); f=list(struct.unpack("4I20B2I",t)); f[2]=(f[2]&~0o10017)|0o10000; f[-1]=f[-2]=b
        fcntl.ioctl(s.fd,TCSETS2,struct.pack("4I20B2I",*f))
    def load(s,src,data):
        words,labels=peasm.assemble(open(src).read(),None); s.labels=labels
        s.chip.p.preset(11); s.chip.load(words,labels["hart1"],data,3,0); return len(words)
    def send(s,b): os.write(s.fd,b)
    def recv(s,n,t=20.0):
        e=time.time()+t
        while len(s.dec.out)<n and time.time()<e:
            if select.select([s.fd],[],[],0.05)[0]: s.dec.feed(os.read(s.fd,65536))
        o,s.dec.out=s.dec.out[:n],s.dec.out[n:]; return o
    def stat(s): return dict(zip(*[iter(s.io.ask("S").split())]*2))
    def close(s):
        os.close(s.fd)
        try: s.io.ask("Q")
        except Exception: pass
        s.p.wait()
def osum(b):
    b=bytes(b)+(b"\0" if len(b)&1 else b""); t=sum(struct.unpack(">%dH"%(len(b)//2),b))
    while t>>16: t=(t&0xFFFF)+(t>>16)
    return t
def rate(b,b1=None):
    d3=(8*120000000+10*b//2)//(10*b); from fractions import Fraction as F
    c=F(50000000*d3,96000000); n=int(c); f=(c-n).limit_denominator(255); return [n,f.numerator if f else 0,f.denominator if f else 1, b1 if b1 is not None else int(1.5*c)-8]
