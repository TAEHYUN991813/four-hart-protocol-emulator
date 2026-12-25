# 오프라인으로 다시 연 ILA 화면을 make_ila_overview.py 로 합치는 보조 스크립트(콘솔 흐림, 눈금 판독 보정 두 장)
import sys, os, shutil
from PIL import Image, ImageFilter
sys.path.insert(0, '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/pub_int9_mem512/docs/board/src')
import make_ila_overview as mo
OUT = '/tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/ilagui/out'
C = (862, 195, 1890, 470)
mo.P.update({
 's1': (C, [("03_vivado_ila_Z1_s1_falls.png", "S1 (pad_in[3], J87-8) falls at the trigger: the G474 drives 0", "트리거에서 S1(pad_in[3], J87-8)이 0 으로: G474 가 0 을 몲")]),
 'g5a_sum8': (C, [("03_vivado_ila_Z1_burst.png", "the G474's SPI1 MOSI burst on S0 (pad_in[2]), read by P6", "S0(pad_in[2])의 G474 SPI1 MOSI 묶음, P6 가 읽음"),
                  ("04_vivado_ila_Z2_first_bytes.png", "first bytes 0x55: the edges the learning firmware times", "첫 바이트 0x55: 학습 펌웨어가 재는 edge")]),
 'g5a_cls': (C, [("03_vivado_ila_Z1_burst.png", "Manchester burst on S0 (pad_in[2]), read by P6", "S0(pad_in[2])의 Manchester 묶음, P6 가 읽음"),
                 ("04_vivado_ila_Z2_first_bits.png", "first bits: two edges per bit", "첫 비트들: 비트마다 edge 두 번")]),
 'jtag': (C, [("03_vivado_ila_Z1_start.png", "start of the chip's JTAG scan of the F446 (TCK on S3, TMS on S0)", "칩이 F446 을 JTAG 로 읽기 시작(TCK 는 S3, TMS 는 S0)"),
              ("04_vivado_ila_Z2_first_shifts.png", "TCK cycles: pad_in 2d/3d with uio_out 02/03", "TCK 주기: pad_in 2d/3d, uio_out 02/03")]),
 'swd': (C, [("03_vivado_ila_Z1_packets.png", "the chip's SWD packets (SWCLK on S3, SWDIO on S0)", "칩의 SWD 패킷(SWCLK 는 S3, SWDIO 는 S0)"),
             ("04_vivado_ila_Z2_first_packet.png", "at the trigger the chip releases SWDIO (pad_oe 14 -> 10) for the target's reply", "트리거에서 칩이 SWDIO 를 놓음(pad_oe 14 -> 10), 대상의 응답 차례")]),
})
CS = (862, 195, 1890, 665)   # spwloop: down to spw_peer_probe[0]
mo.P.update({
 'spw_link': (CS, [("03_vivado_ila_Z1_link_start.png", "link start: chip D/S out ([7] din, [6] sin) sends Nulls; the peer goes Started [1], Connecting [2], Run [3]", "링크 시작: 칩 D/S 출력([7] din, [6] sin)이 Null 을 보냄; 상대가 Started [1], Connecting [2], Run [3]"),
                   ("04_vivado_ila_Z2_peer_first_null.png", "the peer's first Nulls on [5] dout, [4] sout after Started", "Started 뒤 상대의 첫 Null([5] dout, [4] sout)")]),
 'spw_c1': (CS, [("03_vivado_ila_Z1_data.png", "C1: data characters both ways at 10 Mbit/s, both in Run [3]", "C1: 10 Mbit/s 로 양방향 data 문자, 둘 다 Run [3]")]),
 'spw_e1b': (CS, [("03_vivado_ila_Z1_inject_relink.png", "E1b: one injected cell [0], the link leaves Run [3] and starts again (Started, Connecting, Run)", "E1b: 주입 한 칸 [0], 링크가 Run [3] 을 떠났다가 다시 시작(Started, Connecting, Run)"),
                  ("04_vivado_ila_Z2_inject_cell.png", "the injected cell: D and S to the chip ([5], [4]) inverted for one bit while [0] is high", "주입 칸: [0] 이 1 인 동안 칩으로 가는 D 와 S([5], [4])가 한 bit 뒤집힘")]),
})
FIX = {'g5a_sum8_b/04_vivado_ila_Z2_first_bytes.png': (397, 637), 'g5a_cls_b/04_vivado_ila_Z2_first_bits.png': (397, 638)}
orig = mo.ruler
def ruler(path):
    for k, (lo, hi) in FIX.items():
        if path.endswith(k):
            kk = (1890 - 862) / (hi - lo); return 862 - kk * lo, kk, ['eye %d..%d' % (lo, hi)]
    return orig(path)
mo.ruler = ruler
for job in sys.argv[1:]:
    d = OUT + '/' + job; b = d + '_b'; shutil.rmtree(b, ignore_errors=True); shutil.copytree(d, b)
    for f in os.listdir(b):
        im = Image.open(os.path.join(b, f)).convert('RGB'); box = (0, 880, 1920, 1035)
        im.paste(im.crop(box).filter(ImageFilter.GaussianBlur(9)), box); im.save(os.path.join(b, f))
    for lang in ('en', 'ko'):
        sys.argv = ['x', b, job, lang, '%s/%s_ila_%s.png' % (OUT, job, lang), 'reopened']; mo.main()
