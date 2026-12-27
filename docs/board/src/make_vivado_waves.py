#!/usr/bin/env python3
# 손대지 않은 Vivado 파형 화면(vivado_v4/<이름>.png) 아래에, 공개 프로그램 sigrok 이 같은 녹화에서 읽은 값을 붙여 docs/board 의 그림을 만드는 도구
"""Build ../vivado_v4_<name>.png from the Vivado waveform screens in vivado_v4/.

Usage: python3 make_vivado_waves.py <folder of the .vcd files> [name ...]     (needs Pillow, sigrok-cli and the font DejaVu Sans)

A screen is cut to its waveform window. Nothing in it is changed. The rows below the signals are added: the values
that sigrok reads in the recording, at the samples that sigrok names. vivado_v4/<name>.json says where the samples
stand on the screen; it was fitted to the edges of the same recording."""
import json, os, re, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
SPI = 'spi:clk=SCK:mosi=MOSI:miso=MISO:cs=CS'
BOTH = [('MOSI', 'spi=mosi-data', '#C8C8C8'), ('MISO', 'spi=miso-data', '#FFD400')]
ROWS = {                                                       # decoder, then rows: name, annotations, color
    'uart': ('uart:rx=TO_CHIP:tx=FROM_CHIP:baudrate=1000000:format=hex', [('to chip', 'uart=rx-data', '#C8C8C8'), ('from chip', 'uart=tx-data', '#FFD400')]),
    'i2c': ('i2c:scl=SCL:sda=SDA', [('bytes', 'i2c=address-read:address-write:data-read:data-write:ack:nack', '#FFD400')]),
    'can': ('can:can_rx=CAN:nominal_bitrate=500000', [('fields', 'can=fields', '#FFD400')]),
    'spi': (SPI, BOTH), 'sd': (SPI, BOTH),
}
SHORT = [(r'^Address (read|write): (\w+)$', lambda m: f'{m[2]} {m[1]}'), (r'^Data (read|write): (\w+)$', lambda m: m[2]),
         (r'^ACK$', lambda m: 'A'), (r'^NACK$', lambda m: 'N'), (r'^Identifier: (\d+) \((0x\w+)\)$', lambda m: 'ID ' + m[2]),
         (r'^Data byte (\d+): (0x\w+)$', lambda m: m[2][2:].upper()), (r'^CRC-15 sequence: (0x\w+)$', lambda m: 'CRC'), (r'^ACK slot: ACK$', lambda m: 'ACK')]
font = lambda n: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', n)


def picture(name, vcd, out):
    g = json.load(open(f'{HERE}/vivado_v4/{name}.json')); im = Image.open(f'{HERE}/vivado_v4/{name}.png').convert('RGB'); d = ImageDraw.Draw(im)
    assert g['fitted'] > 2 and g['worst'] < 4, (name, 'the picture does not fit the recording', g)
    x = lambda sample: g['x0'] + sample * g['dx']
    y = g['line'] + 6                                          # below the line that ends the signals
    dec, rows = ROWS['spi' if name.startswith('spi') else name]; n = left = 0
    for title, ann, color in rows:
        txt = subprocess.run(['sigrok-cli', '-i', vcd, '-I', 'vcd', '-P', dec, '-A', ann, '--protocol-decoder-samplenum'], capture_output=True, text=True).stdout
        h = 32; d.text((36, y + h / 2), 'sigrok', font=font(23), fill=color, anchor='lm'); d.text((g['wave0'] - 135, y + h / 2), title, font=font(23), fill=color, anchor='lm')
        for a, b, t in re.findall(r'^(\d+)-(\d+) [\w-]+: (.*)$', txt, re.M):
            xa, xb = x(int(a) / 2), x(int(b) / 2)              # the VCD counts 10 ns, a sample is 20 ns
            if xb < g['wave0'] + 2 or xa > g['wave1'] - 4: continue
            for rx, f in SHORT:
                m = re.match(rx, t)
                if m: t = f(m)
            t = t if len(t) <= 14 else ''
            xa, xb = max(xa, g['wave0'] + 1), min(xb, g['wave1'] - 2); s = min(7, (xb - xa) / 3)
            d.polygon([(xa, y + h / 2), (xa + s, y), (xb - s, y), (xb, y + h / 2), (xb - s, y + h), (xa + s, y + h)], fill='#101010', outline=color, width=2)
            size = next((k for k in (23, 21, 19) if d.textlength(t, font=font(k)) < xb - xa - 8), 0)
            if size and t: d.text(((xa + xb) / 2, y + h / 2), t, font=font(size), fill=color, anchor='mm'); n += 1
            else: left += 1
        y += h + 4
    W, H = g['size']; bottom = next(k for k in range(int(y), H) if im.getpixel((40, k))[2] > 180 and im.getpixel((40, k))[0] < 120) + 6      # the blue frame
    im.crop((8, 238, W - 14, min(H, bottom))).save(out, optimize=True)
    print(os.path.basename(out), Image.open(out).size, f'{n} values written, {left} too narrow for their text')


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    names = sys.argv[2:] or sorted(f[:-5] for f in os.listdir(HERE + '/vivado_v4') if f.endswith('.json'))
    for q in names: picture(q, f'{sys.argv[1]}/{q}.vcd', f'{HERE}/../vivado_v4_{q}.png')
