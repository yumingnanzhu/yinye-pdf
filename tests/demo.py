"""Build an original Apollo 11 newspaper front page and typeset it with YinYe.

No network, OCR or MT. Reuse the three unmodified NASA JPEGs embedded in
the public demo PDF. See README for credits, sources and scope.
"""
import hashlib
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
from scan import fitz, np, cv2
from export import render_page, collect_text, read_overlay, subset_save
from project import isolate

W, H, Z = 900, 1280, 3
BLACK, RED, GREY, LIGHT = (23, 26, 31), (168, 42, 31), (65, 72, 79), (156, 159, 161)
IMAGES = {
    'as11-40-5875': '7dd5e5efabf515286e5cf6a98fd47f95dc4eab31a31781fe89e9b9dc5621a640',
    'S69-39593': '81f9c78084b8f9866d4efea7bc56515d17855163fdfd82101951a0df5f94deb3',
    'as11-44-6642': 'beb1530bd933bd1f0f1bea5355479c4b2a60fe5690eccc0c64ff1632346672ca',
}


def photos(pdf):
    files = {}
    if pdf.exists():
        with fitz.open(pdf) as doc:
            for ref, *_ in doc[0].get_images():
                data = doc.xref_stream_raw(ref)
                files[hashlib.sha256(data).hexdigest()] = data
    result = {}
    for name, digest in IMAGES.items():
        if digest in files:
            result[name] = files[digest]
        else:
            path = ROOT / 'tmp/pdfs' / (name + '.jpg')
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError('Unexpected photo: ' + name)
            result[name] = data
    return result


def rgb(color):
    return tuple(x / 255 for x in color)


def pixels(rect):
    return [round(x * Z) for x in rect]


def render(page):
    pix = page.get_pixmap(matrix=fitz.Matrix(Z, Z), alpha=False)
    return cv2.cvtColor(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3),
                        cv2.COLOR_RGB2BGR)


class FrontPage:
    def __init__(self, doc, images):
        self.page = doc.new_page(width=W, height=H)
        self.images = images
        self.pictures = []
        self.blocks = []
        self.count = 0

    def rule(self, x, y, r, bottom=None, thickness=.65, color=BLACK):
        self.page.draw_line((x, y), (r, bottom if bottom is not None else y),
                            width=thickness, color=rgb(color))

    def photo(self, name, box, center=.5):
        # Set the print window in the PDF. Preserve the original JPEG stream.
        target = fitz.Rect(box)
        data = self.images[name]
        pixmap = fitz.Pixmap(data)
        w, h = pixmap.width, pixmap.height
        with fitz.open() as art:
            pic = art.new_page(width=w, height=h)
            pic.insert_image(pic.rect, stream=data)
            scale = max(target.width / w, target.height / h)
            x, y = (w - target.width / scale) / 2, (h - target.height / scale) * center
            clip = fitz.Rect(x, y, w - x, y + target.height / scale)
            self.page.show_pdf_page(target, art, 0, clip=clip)
        self.pictures.append(pixels(box))

    def text(self, box, en, zh, size, role='body', font='tiro', align='left',
             color=BLACK, face=None, scale=1):
        x, y, right, end = box
        width = right - x
        def length(t):
            return fitz.get_text_length(t, fontname=font, fontsize=size)
        if role == 'body':
            while True:
                rows = ['']
                for word in en.split():
                    candidate = (rows[-1] + ' ' + word).strip()
                    if length(candidate) <= width:
                        rows[-1] = candidate
                    else:
                        rows.append(word)
                if len(rows) * size * 1.115 <= end - y:
                    break
                size -= .1
            if size < 10.4:
                raise ValueError((en[:30], size))
        else:
            rows = en.split('\n')
            size *= min(1, width / max(length(row) for row in rows))
        pitch = (end - y) / len(rows)
        cells = []
        shape = self.page.new_shape()
        for i, row in enumerate(rows):
            extra = width - length(row)
            start = x + extra * {'left': 0, 'center': .5, 'right': 1}[align]
            mid = y + (i + .5) * pitch
            baseline = mid + size * .325
            spread = role == 'body' and i < len(rows) - 1 and row.count(' ') > 0
            if spread and extra / row.count(' ') < .52 * size:
                pos = start
                for word in row.split():
                    shape.insert_text((pos, baseline), word, fontname=font, fontsize=size, color=rgb(color))
                    pos += length(word + ' ') + extra / row.count(' ')
            else:
                shape.insert_text((start, baseline), row, fontname=font, fontsize=size, color=rgb(color))
            cells.append(pixels((x, mid - .54 * size, right, mid + .54 * size)))
        shape.commit()
        block = dict(id=len(self.blocks) + 1, src=' '.join(rows), zh=zh, role=role, b=pixels(box),
                     em=size * Z, align=align, indent=False, conf=1, lines=cells, color=list(color),
                     ids=list(range(self.count, self.count + len(rows))), scale=scale)
        if face:
            block['face'] = face
        self.count += len(rows)
        self.blocks.append(block)

    def front(self):
        t, rule = self.text, self.rule
        def section(box, en, zh, align='left'):
            t(box, en, zh, 11.5, 'rubric', 'hebo', align, RED, 'Hei', 1.18)
        def copy(col, top, end, en, zh):
            x = 32 + 170 * col
            t((x, top, x+156, end), en, zh, 13.3, scale=1.17)
        def caption(box, en, zh):
            t(box, en, zh, 10.8, 'caption', 'helv', color=GREY, face='Sans', scale=1.13)

        # Masthead. The orbital mark and all printer's rules are vector artwork.
        rule(32, 24, 868, thickness=2)
        rule(32, 28, 868)
        for x in (217, 683):
            rule(x, 41, x, 87, color=LIGHT)
        self.page.draw_circle((58, 64), 22, fill=rgb(RED), color=None)
        for off in (-8, -3, 2, 7):
            self.rule(36, 69+off, 80, 59+off, .95, (255, 255, 255))
        self.page.draw_circle((77, 50), 4, fill=rgb(BLACK), color=(1, 1, 1))
        section((92, 45, 209, 61), 'SPACE SPECIAL', '航天特刊')
        t((92, 65, 209, 81), 'Vol. 1   ·   No. 11', '第 1 卷  ·  第 11 期', 12, 'running')
        t((225, 32, 675, 93), 'The Meridian', '子午线报', 65, 'title', 'tibo', 'center')
        section((693, 45, 868, 61), 'FRIDAY   /   JULY 25, 1969', '1969 年 7 月 25 日　星期五', 'right')
        t((693, 65, 868, 81), 'Morning Edition     ·     10 cents', '早刊　·　每份 10 美分',
          12.5, 'running', align='right')
        rule(32, 100, 868, thickness=2.5)
        rule(32, 116, 316, color=LIGHT)
        rule(584, 116, 868, color=LIGHT)
        section((320, 106, 580, 126), 'A P O L L O   1 1    /    T H E   R E T U R N', '阿波罗 11 号  ·  返航特报', 'center')
        t((32, 127, 868, 205), 'Home from the Moon', '登月宇航员平安归来', 85, 'title', 'tibo', 'center')
        t((32, 210, 868, 237), 'Armstrong, Aldrin and Collins splash down in the Pacific after eight days in space',
          '历经八天太空飞行，阿姆斯特朗、奥尔德林和柯林斯乘指令舱溅落太平洋',
          22.5, 'sub', 'tiit', 'center', GREY, 'Song', .97)
        rule(32, 244, 868)
        self.photo('as11-40-5875', (32, 255, 528, 595), .49)
        caption((32, 601, 528, 630),
                'Buzz Aldrin stands beside the flag at Tranquility Base. At left is a leg of the lunar module\nEagle. Photograph by Neil Armstrong.    NASA  /  AS11-40-5875',
                '巴兹·奥尔德林站在静海基地的美国国旗旁。左侧是“鹰”号登月舱的支腿。\n尼尔·阿姆斯特朗摄，NASA 供图（AS11-40-5875）。')
        rule(535, 255, 535, 631, color=LIGHT)
        section((542, 254, 868, 270), 'RECOVERY    /    CENTRAL PACIFIC', '海上回收　／　太平洋中部')
        t((542, 278, 868, 347), 'Three parachutes,\nthen a rise and fall at sea',
          '三顶降落伞张开\n指令舱落海随浪起伏', 32, 'title', 'tibo')
        rule(542, 356, 868)
        t((542, 362, 868, 378), 'FROM THE SCIENCE DESK     ·     JULY 24', '本报科学组　7月24日电',
          10.8, 'by', 'hebo', color=GREY, scale=1.1)
        rule(705, 388, 705, 629, color=LIGHT)
        copy(3, 387, 630,
             'Three orange and white parachutes checked the fall of Columbia on Thursday. The command module struck the Pacific about 13 miles from the carrier Hornet and came to rest upside down. Inflatable bags soon rolled it upright. Four days earlier, two of the men bobbing in that small cabin had walked on the Moon. Now all three waited for a swimmer to open the hatch.',
             '周四，三顶橙白相间的降落伞托着“哥伦比亚”号缓缓下落。指令舱在距“大黄蜂”号航母约13英里处倒扣入海，随即靠充气浮囊翻正。就在四天前，三人中有两人还在月面行走。此刻，座舱随波起伏，三人正等着潜水员打开舱门。')
        copy(4, 387, 630,
             'A Navy swimmer handed isolation suits through the hatch. One by one the men climbed into a raft, then rode a helicopter lift out of the water. A short flight took them to the carrier. There, a few steps on a blue carpet led to a silver trailer. The crew will live in isolation while doctors watch for any sign of illness after the first visit to the lunar surface.',
             '海军潜水员从舱口递进隔离服。三人依次爬上救生筏，由直升机逐一吊起。几分钟后，他们抵达航母，沿蓝地毯走了几步，就进了银色隔离拖车。人类首次探访月球归来，三名宇航员还得隔离一段时间，由医生观察他们是否有患病迹象。')

        # Three narrow news columns next to a separately translated flight log.
        rule(32, 645, 868, thickness=1.7)
        section((32, 655, 528, 672), 'AT TRANQUILITY BASE    /    LUNAR SCIENCE', '静海基地　／　月球科学')
        t((32, 678, 528, 716), 'The first samples went into a pocket', '第一批月壤，先装进口袋',
          33, 'title', 'tibo')
        for x in (195, 365):
            rule(x, 728, x, 896, color=LIGHT)
        copy(0, 727, 896,
             'One of the first jobs on the Moon took only a few minutes. Armstrong reached out with a small scoop, drew it across the ground and slipped the bag of dust and stones into a pocket of his suit. If he had to leave in a hurry, he would have something to bring home.',
             '登月后的头几项工作中，有一项只用了几分钟。阿姆斯特朗伸出小铲，刮过月面，把装着尘土和碎石的袋子塞进航天服口袋。这样，即使得匆忙撤离，他也能带回一些样本。')
        copy(1, 727, 896,
             'There was time for more. The two men photographed the ground, collected rocks and drove hollow tubes into the soil. Inside each tube, grains from different depths stayed in much the same order in which they had lain on the Moon.',
             '时间还够。两人拍下月面，采集岩石，又把空心管打进月壤。这样取出的土芯里，不同深度的颗粒依然大体保持着它们原先在月球上的上下层次。')
        copy(2, 727, 896,
             'The crew left instruments behind as well. A seismometer can pick up vibrations in the ground. An array of small reflectors gives observatories on Earth a target for laser pulses. Timing the return trip tells scientists how far away the Moon is.',
             '两人还把仪器留在月面。月震仪可以记录地面震动。一组小反射器则为地球上的天文台提供了激光靶标。科学家只要测出激光脉冲往返所用的时间，就能算出地月距离。')
        rule(535, 657, 535, 896, color=LIGHT)
        rule(545, 660, 868, thickness=3, color=RED)
        t((545, 668, 868, 699), 'The flight log', '飞行大事记', 25, 'title', 'tibo')
        t((547, 706, 642, 722), 'DATE  /  UTC', '日期（UTC）', 10, 'nav', 'hebo', color=RED, scale=1.15)
        t((649, 706, 868, 722), 'MISSION EVENT', '任务节点', 10, 'nav', 'hebo', color=RED, scale=1.15)
        for i, (day, event, zh) in enumerate([
                (16, 'Saturn V lifts off from Florida', '土星五号火箭从佛罗里达升空'),
                (19, 'Apollo 11 enters lunar orbit', '阿波罗11号进入环月轨道'),
                (20, 'Eagle lands in the Sea of Tranquility', '“鹰”号在静海着陆'),
                (21, 'Armstrong steps onto the Moon', '阿姆斯特朗踏上月面'),
                (22, 'The crew heads back to Earth', '三名宇航员启程返回地球'),
                (24, 'Columbia splashes down', '“哥伦比亚”号溅落太平洋')]):
            top = 727 + 28 * i
            rule(545, top, 868, color=LIGHT)
            t((547, top+4, 639, top+24), f'July {day}', f'7月{day}日', 12.7, 'running', 'hebo', scale=1.15)
            t((649, top+4, 868, top+24), event, zh, 12.5, 'small', 'helv', face='Sans', scale=1.09)
        rule(545, 895, 868)

        # Bottom rail, with a separate picture story and an inset portrait-format photo.
        rule(32, 911, 868, thickness=1.8)
        section((32, 921, 358, 939), 'HOUSTON    /    MISSION CONTROL', '休斯敦　／　任务控制中心')
        section((372, 921, 868, 939), 'IN ORBIT    /    MICHAEL COLLINS', '环月飞行　／　迈克尔·柯林斯')
        rule(365, 925, 365, 1229, color=LIGHT)
        t((32, 944, 358, 978), 'A room full of listeners', '凝神倾听的控制大厅', 28.5, 'title', 'tibo')
        self.photo('S69-39593', (32, 989, 358, 1179))
        caption((32, 1186, 358, 1231),
                'Controllers at their consoles in Houston. Only the designated\ncapsule communicator spoke directly to the astronauts\non behalf of the flight team.     NASA  /  S69-39593',
                '休斯敦的飞控人员守在控制台前。只有指定的航天器通信员代表飞控团队与宇航员直接通话。\nNASA 供图（S69-39593）。')
        t((372, 944, 868, 978), 'Alone on the far side of the Moon', '独自飞越月球背面', 30.5, 'title', 'tibo')
        copy(2, 989, 1231,
             'While his companions worked below, Michael Collins flew Columbia alone. Each time he passed behind the Moon, the radio link with Earth went quiet. On the near side he searched for Eagle through a sextant, but could not find it on the plain. The sight was clearer when the little craft rose to meet him. He picked up his camera.',
             '两名同伴在月面忙碌时，迈克尔·柯林斯独自驾驶“哥伦比亚”号。每次飞到月球背面，他与地球的无线电联络都会中断。转回正面，他用六分仪寻找“鹰”号，却始终没能在平原上找到它。等小小的登月舱升空与他会合，目标清晰多了。他举起了相机。')
        self.photo('as11-44-6642', (542, 989, 868, 1196), .68)
        caption((542, 1201, 868, 1231),
                'Eagle approaches Columbia with Earth on the horizon.\nPhotograph by Michael Collins.    NASA  /  AS11-44-6642',
                '“鹰”号飞近“哥伦比亚”号，远处是地球。\n迈克尔·柯林斯摄，NASA 供图（AS11-44-6642）。')
        rule(32, 1243, 868, thickness=1.6)
        rule(32, 1247, 868)
        section((32, 1250, 290, 1268), 'THE MERIDIAN   /   SCIENCE', '子午线报　／　科学')
        t((304, 1250, 720, 1268), 'YinYe PDF   ·   Reconstructed front page   ·   Images: NASA',
          '印页 PDF　·　历史新闻模拟版　·　图片来源 NASA', 10, 'running', 'helv', 'center', GREY, scale=1.12)
        t((762, 1250, 868, 1268), 'PAGE   A1', '第 A1 版', 11, 'nav', 'hebo', 'right')
        return dict(blocks=self.blocks, photos=self.pictures, preserved=[], size=[W*Z, H*Z],
                    raw_count=self.count, base=13.3*Z, method='原生文字')


def demo(folder):
    isolate()
    pdf = folder / 'apollo-11.pdf'
    with tempfile.TemporaryDirectory() as tmp, fitz.open() as src, fitz.open() as out:
        frame = FrontPage(src, photos(pdf)).front()
        original = render(src[0])
        fr, info = render_page(out, src[0], Path(tmp), 1, original, frame, personal=False,
                               settings={'enhance': False})
        assert not info['geometry'] and not info['missing_glyphs'], info
        used = {}
        text = collect_text(fr, used)
        edited = Path(tmp) / 'translation.pdf'
        subset_save(out, edited, used)
        with fitz.open(edited) as zh:
            src.insert_pdf(zh)
        # The overlay also has its own ink mask. Share only identical source JPEGs.
        originals = {src.xref_stream_raw(ref): ref for ref, *_ in src[0].get_images()}
        for item in src[1].get_images(full=True):
            ref, name, parent = item[0], item[7], item[-1]
            shared = originals.get(src.xref_stream_raw(ref))
            if shared and parent and shared != ref:
                src.xref_set_key(parent, 'Resources/XObject/' + name, f'{shared} 0 R')
        src.set_metadata({'title': 'The Meridian | Apollo 11 · 子午线报 | 阿波罗11号',
                          'author': 'YinYe PDF · Photographs: NASA'})
        src.set_toc([[1, 'English · The Meridian', 1], [1, '简体中文 · 子午线报', 2]])
        pair = Path(tmp) / 'pair.pdf'
        src.save(pair, garbage=4, deflate=True, no_new_id=True)
        with fitz.open(pair) as checked, fitz.open() as spread:
            assert ''.join(read_overlay(checked[1]).split()) == ''.join(text.split())
            assert 'Home from the Moon' not in checked[1].get_text()
            assert checked[0].rect == checked[1].rect
            result = render(checked[1])
            for x, y, r, b in frame['photos']:
                assert np.array_equal(original[y:b, x:r], result[y:b, x:r])
            page = spread.new_page(width=2*W+42, height=H+28)
            page.draw_rect(page.rect, fill=(.87,.88,.89), color=None)
            for i in range(2):
                left = 14 + (W+14)*i
                area = fitz.Rect(left, 14, left+W, 14+H)
                page.draw_rect(area, fill=(1,1,1), color=None)
                page.show_pdf_page(area, checked, i)
            pix = page.get_pixmap(matrix=fitz.Matrix(1.45, 1.45))
            preview = pix.tobytes('jpeg', jpg_quality=90)
        with fitz.open(pair) as saved:
            for page in saved:
                hashes = {hashlib.sha256(saved.xref_stream_raw(ref)).hexdigest()
                          for ref, *_ in page.get_images()}
                assert set(IMAGES.values()) <= hashes
        pdf.write_bytes(pair.read_bytes())
        (folder / 'preview.jpg').write_bytes(preview)
        print(info['translated_frames'], 'blocks,', info['printed_lines'], 'lines,',
              len(frame['photos']), 'photos preserved, text layer verified')


if __name__ == '__main__':
    demo(ROOT / 'docs')
