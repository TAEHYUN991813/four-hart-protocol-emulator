# 함께 시뮬레이션을 띄워 둠: 프로그램을 올리고 준비되면 READY 를 적고, STOP 파일이 생기면 셈을 적고 끝냄
import time
from web import *
b=int(sys.argv[1]); src=sys.argv[2]; name=sys.argv[3]; opt=dict(a.split("=") for a in sys.argv[4:])
d=RUN+"/run_"+name
for f in ("READY","STOP"):
    try: os.remove(d+"/"+f)
    except OSError: pass
s=start(b,src,name,**opt); os.close(s.fd); open(d+"/READY","w").write("1"); print("SERVE ready",s.words,"words",flush=True)
while not os.path.exists(d+"/STOP"): time.sleep(0.2)
print("SERVE end",counters(s),s.stat(),flush=True); s.io.ask("Q")
