# 웹 프로그램 시험 도우미: 조각을 이어 어셈블하고, 설정과 페이지를 올리고, scapy 로 만든 패킷을 주고받음
import sys, random
from lib import *
def http(body,ctype=True): return b""
def texts():
    h=open(K+"/chip/page.html","rb").read()
    p=b"HTTP/1.1 200 OK\r\nContent-Type: text/html;charset=utf-8\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"%len(h)+h
    return p,b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
def settings(b,ip="<private address>",b1=None):
    n,k,m,_=rate(b); from fractions import Fraction as F
    if b1 is None: b1=int(1.5*(n+k/m))-11
    d=[n,k,m,b1]+[0]*28; d[0x14:0x18]=[int(x) for x in ip.split(".")]
    return {0:d,0xA0:list(texts()[1]),0xE0:list(b"0000000\0")}
def start(b,src,name="w",text=None,**o):
    s=Sim(name,**o); s.baud(b); n=s.load(src,settings(b)); s.words=n
    s.chip.fifo_write(text if text is not None else texts()[0]); 
    for _ in range(100):
        if s.chip.data_read(4,1)[0]==1: break
    else: raise SystemExit("not ready")
    return s
def counters(s):
    d=s.chip.data_read(0,32); c=lambda a:d[a]|d[a+1]<<8
    return dict(drop=c(0x0B),good=c(0x0D),bad=c(0x0F),skip=c(0x11),digits=bytes(s.chip.data_read(0xE0,7)).decode("latin1"),late=s.chip.late(0))
