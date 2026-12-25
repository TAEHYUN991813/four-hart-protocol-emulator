# Vivado ILA 원본 캡처(전체 + 확대)를 이어 붙이고, 눈금을 OCR 로 재서 전체 화면의 빨간 박스를 확대 화면의 실제 샘플 범위에 맞춰 그리는 도구 (영어판, 한국어판)
"""Build docs/board/<name>_ila.png from the raw Vivado Hardware Manager captures.

Usage: make_ila_overview.py <capture dir> <protocol> <lang en|ko> <out.png> [reopened]

The capture dir holds 02_vivado_ila_W_whole_16384.png and the zoom captures
03_..., 04_..., 05_... taken with the board connected.  The captures are pasted
unchanged.  The sample range of every zoom panel and the position of its box on
the whole capture both come from the ruler labels of the captures themselves
(read with tesseract), so a box covers exactly the samples its panel shows.
"""
import itertools, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
RED = (230, 20, 20)
TICK = 3          # a ruler label starts this many pixels right of its tick

# protocol -> crop of the waveform area, zoom panels (file, English, Korean)
P = {
 "eth": ((900, 195, 1885, 470), [
   ("03_vivado_ila_Z1_frame.png", "one whole frame sent by the chip", "칩이 보낸 프레임 하나 전체"),
   ("04_vivado_ila_Z2_preamble_start.png", "start of the preamble, Manchester 10 Mbit/s", "프리앰블 시작, Manchester 10 Mbit/s"),
   ("05_vivado_ila_Z3_frame_end.png", "end of the frame (TP_IDL) and idle", "프레임 끝(TP_IDL)과 유휴")]),
 "can": ((900, 195, 1885, 470), [
   ("03_vivado_ila_Z1_sof_id_control.png", "SOF, identifier 0x100, control field", "SOF, 식별자 0x100, 제어 필드"),
   ("04_vivado_ila_Z2_data.png", "data 01 23 45 67 89 AB CD EF", "데이터 01 23 45 67 89 AB CD EF"),
   ("05_vivado_ila_Z3_crc_ack_eof.png", "CRC, ACK slot (the KD240 acknowledges), EOF", "CRC, ACK 슬롯(KD240 이 ACK), EOF")]),
 "usb": ((900, 195, 1885, 470), [
   ("03_vivado_ila_Z1_transaction.png", "one whole transaction", "한 트랜잭션 전체"),
   ("04_vivado_ila_Z2_host_packet.png", "start of the packet from the PC host", "PC host 가 보낸 패킷 시작"),
   ("05_vivado_ila_Z3_chip_response.png", "reply packet of the chip (device)", "칩(device) 응답 패킷")]),
 "swd_host": ((870, 180, 1900, 470), [
   ("03_vivado_ila_Z1_packet.png", "whole packet", "패킷 전체"),
   ("04_vivado_ila_Z2_header_ack.png", "request header, Trn, ACK", "요청 헤더, Trn, ACK"),
   ("05_vivado_ila_Z3_data_parity.png", "data, parity, SWCLK stops", "데이터, Parity, SWCLK 정지")]),
 "su_spi": ((900, 195, 1885, 470), [
   ("03_vivado_ila_Z1_transfer.png", "SU SPI transfer of 32 bytes, SCK 12.5 MHz; its last bytes run past the right edge", "SU SPI 32 바이트 전송, SCK 12.5 MHz (마지막 바이트들은 오른쪽 끝 밖)"),
   ("04_vivado_ila_Z2_first_bytes.png", "start: SCK driven idle High (mode 3), then the first bytes", "전송 시작: SCK 를 평소 High(mode 3)로 구동한 뒤 첫 바이트들")]),
}
TXT = {
 "en": {"range": "samples %s to %s",
        "foot": "Vivado 2023.1 Hardware Manager screens with the board connected, pasted unchanged. Only the red boxes and labels are added; box Zn on the whole capture covers the samples shown in panel Zn.",
        "foot_reopened": "Vivado 2023.1 Hardware Manager screens of a board ILA capture, reopened from its saved data and pasted unchanged; only the red boxes and labels are added. Box Zn covers the samples of panel Zn."},
 "ko": {"range": "샘플 %s~%s",
        "foot": "Vivado 2023.1 Hardware Manager 화면(보드 연결 상태)을 손대지 않고 이어 붙이고 빨간 박스와 글자만 더했습니다. 전체 캡처의 박스 Zn 은 아래 Zn 화면에 보이는 샘플 범위입니다.",
        "foot_reopened": "보드에서 잡은 ILA 데이터를 Vivado 2023.1 Hardware Manager 에서 다시 열어 찍은 화면을 손대지 않고 이어 붙이고 빨간 박스와 글자만 더했습니다. 전체 캡처의 박스 Zn 은 아래 Zn 화면에 보이는 샘플 범위입니다."},
}

def ocr(path, y0, y1, x0=850, x1=1900):
    im = Image.open(path).convert("L").crop((x0, y0, x1, y1))
    s = 4
    big = im.resize((im.width * s, im.height * s), Image.LANCZOS)
    big = Image.eval(big, lambda v: 255 - v)
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        big.save(f.name)
        out = subprocess.run(["tesseract", f.name, "-", "--psm", "11", "-c",
                              "tessedit_char_whitelist=0123456789,.", "tsv"],
                             capture_output=True, text=True, check=True).stdout
    pts = []
    for ln in out.splitlines()[1:]:
        f = ln.split("\t")
        t = f[11].strip().replace(".", ",") if len(f) > 11 else ""
        if re.fullmatch(r"\d{1,2},\d{3}|\d{2,5}", t):
            pts.append((x0 + int(f[6]) / s, int(t.replace(",", ""))))
    return pts

def ruler(path):
    """x = a + k * sample, fitted to the ruler labels; returns (a, k, labels used)."""
    best = []
    for y0 in range(196, 262, 4):
        pts = [p for p in ocr(path, y0, y0 + 26) if p[1] >= 20]
        for (x1, v1), (x2, v2) in itertools.combinations(pts, 2):
            if v1 == v2 or abs(x2 - x1) < 50 or (x2 - x1) / (v2 - v1) <= 0:
                continue
            k = (x2 - x1) / (v2 - v1)
            inl = [(x, v) for x, v in pts if abs(x1 + (v - v1) * k - x) < 3]
            if len(inl) > len(best):
                best = inl
    if len(best) < 3:
        sys.exit("ruler not read: " + path)
    n = len(best); mx = sum(x for x, _ in best) / n; mv = sum(v for _, v in best) / n
    k = sum((x - mx) * (v - mv) for x, v in best) / sum((v - mv) ** 2 for _, v in best)
    a = mx - k * mv - TICK
    vals = [v for _, v in best]
    # the tick mark left of a label can be read as a leading "1" (7,500 -> 17500):
    # the capture holds 16,384 samples, so a ruler past it lost its first digit
    if (Image.open(path).width - a) / k > 16384 + 2000 and min(vals) >= 10000:
        a += 10000 * k; vals = [v - 10000 for v in vals]
    return a, k, vals

def nice(s):
    return "{:,}".format(int(round(s / 5.0) * 5))

def main():
    d, proto, lang, out = sys.argv[1:5]
    reopened = len(sys.argv) > 5 and sys.argv[5] == "reopened"
    crop, zooms = P[proto]; T = TXT[lang]
    F = ImageFont.truetype(FONT, 22); Fs = ImageFont.truetype(FONT, 18)
    W = Image.open(d + "/02_vivado_ila_W_whole_16384.png").convert("RGB")
    aw, kw, _ = ruler(d + "/02_vivado_ila_W_whole_16384.png")
    pw, ph = crop[2] - crop[0], crop[3] - crop[1]; gap = 70
    H = W.height + len(zooms) * (ph + gap) + 50
    C = Image.new("RGB", (1920, H), "white"); C.paste(W, (0, 0)); dr = ImageDraw.Draw(C)
    rng = []
    for i, (fn, en, ko) in enumerate(zooms):
        a, k, vals = ruler(d + "/" + fn)
        lo, hi = (crop[0] - a) / k, (crop[2] - a) / k
        lo = max(lo, 0.0)
        rng.append((lo, hi))
        print("%s %s: labels %s -> samples %.0f..%.0f" % (proto, fn, vals, lo, hi), file=sys.stderr)
        # box on the whole capture: same rows as the panel, nested boxes inset a little
        x0, x1 = aw + kw * lo, aw + kw * hi
        y0, y1 = crop[1] + 45 + 6 * i, crop[3] - 6 * i
        dr.rectangle((x0 - 2, y0, x1 + 2, y1), outline=RED, width=4)
        # tag below the rows, one line per zoom so tags never overlap
        ty = crop[3] + 12 + 30 * i; cx = (x0 + x1) / 2
        dr.line((cx, y1, cx, ty), fill=RED, width=2)
        tw = dr.textlength("Z%d" % (i + 1), font=F)
        dr.rectangle((cx - tw / 2 - 4, ty, cx + tw / 2 + 4, ty + 28), fill="black", outline=RED, width=2)
        dr.text((cx - tw / 2, ty + 1), "Z%d" % (i + 1), font=F, fill=RED)
    y = W.height + 30
    for i, (fn, en, ko) in enumerate(zooms):
        lo, hi = rng[i]
        Z = Image.open(d + "/" + fn).convert("RGB").crop(crop); x = (1920 - pw) // 2
        C.paste(Z, (x, y + 34)); dr.rectangle((x - 4, y + 30, x + pw + 4, y + 34 + ph + 4), outline=RED, width=5)
        cap = "Z%d: %s (%s)" % (i + 1, en if lang == "en" else ko, T["range"] % (nice(lo), nice(hi)))
        dr.text((x, y), cap, font=F, fill=RED); y += ph + gap
    dr.text((20, H - 40), T["foot_reopened" if reopened else "foot"], font=Fs, fill=(80, 80, 80))
    C.save(out); print(out, C.size)

if __name__ == "__main__":
    main()
