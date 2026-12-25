# Vivado GUI 원본 캡처(Whole, Z1~Z3)를 손대지 않고 이어 붙여, Whole 위 빨간 박스 = 확대 구간으로 보이게 하는 정리본 생성 스크립트 (Ethernet 송신, 보드 연결 상태 화면 배치)
import sys
from PIL import Image, ImageDraw, ImageFont
d = sys.argv[1]
F = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 22)
Fs = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 18)
W = Image.open(d + "/02_vivado_ila_W_whole_16384.png").convert("RGB")
def sx(s): return 908 + s * (1856 - 908) / 16000       # ruler of the whole view: sample 0 at x 908, 16,000 at x 1856
zooms = [("Z1", "03_vivado_ila_Z1_transfer.png", 1990, 3014, "SU SPI 전송 전체 32 바이트 (샘플 약 1,990~3,014, SCK 12.5 MHz)", (250, 318)),
         ("Z2", "04_vivado_ila_Z2_first_bytes.png", 1995, 2123, "전송 시작: SCK 를 평소 High(mode 3)로 구동한 뒤 첫 바이트들 (약 1,995~2,123)", (256, 324))]
crop = (900, 195, 1885, 470); pw = crop[2] - crop[0]; ph = crop[3] - crop[1]; gap = 70
H = W.height + len(zooms) * (ph + gap) + 40
C = Image.new("RGB", (1920, H), "white"); C.paste(W, (0, 0)); dr = ImageDraw.Draw(C)
for tag, fn, a, b, lab, (y0, y1) in zooms:
    dr.rectangle((sx(a) - 2, y0, sx(b) + 2, y1), outline=(230, 20, 20), width=4)
    dr.text((sx(a) - 4, y0 - 28) if tag == "Z1" else (sx(b) + 8, y0 + 2), tag, font=F, fill=(230, 20, 20))
y = W.height + 30
for tag, fn, a, b, lab, _ in zooms:
    Z = Image.open(d + "/" + fn).convert("RGB").crop(crop); x = (1920 - pw) // 2
    C.paste(Z, (x, y + 34)); dr.rectangle((x - 4, y + 30, x + pw + 4, y + 34 + ph + 4), outline=(230, 20, 20), width=5)
    dr.text((x, y), "%s: %s  (원본 %s)" % (tag, lab, fn), font=F, fill=(230, 20, 20)); y += ph + gap
dr.text((20, H - 34), "Vivado 2023.1 Hardware Manager 원본 화면 캡처(보드 연결 상태)를 이어 붙이고 빨간 박스만 그린 정리본입니다. 원본은 같은 폴더의 02~05 번 파일입니다.", font=Fs, fill=(80, 80, 80))
C.save(d + "/01_overview_whole_with_zoom_boxes.png"); print(C.size)
