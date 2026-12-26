# G474 의 직렬 포트로 명령 하나를 보내고 기다리는 답이 올 때까지(최대 3 초) 받은 글자를 한 줄로 출력하는 도구
# usage: python3 -B vcp_cmd.py <port> <command> <answer to wait for>
import serial, sys, time

s = serial.Serial(sys.argv[1], 115200, timeout=0.05)
s.reset_input_buffer()
s.write(sys.argv[2].encode())
buf, t0 = b"", time.time()
while time.time() - t0 < 3 and sys.argv[3].encode() not in buf:
    buf += s.read(64)
print(buf.decode(errors="replace").strip().replace("\r\n", " | "))
