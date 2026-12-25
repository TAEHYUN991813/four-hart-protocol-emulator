# 입력 장치에서 MSC_SCAN(4,4)과 rc 프로토콜 이벤트를 일정 시간 읽어 출력
import struct,sys,select,time
f=open(sys.argv[1],'rb',buffering=0); end=time.time()+float(sys.argv[2])
fmt='llHHi'; sz=struct.calcsize(fmt)
while time.time()<end:
    r,_,_=select.select([f],[],[],0.2)
    if r:
        d=f.read(sz); _,_,ty,co,va=struct.unpack(fmt,d)
        if ty==4 and co==4: print(f"SCAN 0x{va & 0xffffffff:x}",flush=True)
