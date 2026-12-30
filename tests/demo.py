"""Render a fictional clipping with known text and boxes, without OCR or MT."""
from pathlib import Path
import sys, tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'))
from scan import fitz, np, cv2
from export import render_page, collect_text, read_overlay, subset_save
from project import isolate

def demo(dest):
    isolate()
    with tempfile.TemporaryDirectory() as tmp, fitz.open() as src, fitz.open() as out:
        p=src.new_page(width=420,height=292)
        navy=(.06,.17,.23)
        teal=(.02,.42,.40)
        def segment(a,b,c=navy,w=.6):
            p.draw_line(a,b,color=c,width=w)
        def put(x,y,s,size,font='tiro',color=navy):
            p.insert_text((x,y),s,fontname=font,fontsize=size,color=color)
        put(18,23,'HARBOR   /   CITY DESK',9,'hebo',teal)
        put(347,23,'VOL. 1     03',9,'hebo',teal)
        segment((18,31),(402,31),navy,1.4)
        segment((18,76),(402,76))
        segment((210,176),(210,271),(.66,.70,.71))
        # Map labels are part of the artwork and stay in the source language.
        p.draw_rect((18,88,402,159),color=None,fill=(.91,.96,.95))
        path=[(48,120),(139,120),(177,137),(272,137),(328,115),(373,115)]
        for a,b in zip(path,path[1:]):segment(a,b,teal,2.5)
        for x,y,station in [(48,120,'West Pier'),(177,137,'Old Port'),(272,137,'Island'),(373,115,'Museum')]:
            p.draw_circle((x,y),4,color=teal,fill=(1,1,1),width=2)
            put(x-19,y-11,station,8,'hebo')
        blocks=[]
        def box(x,y,lines,zh,role='body',size=13,step=16):
            font='tibo' if role=='title' else 'tiro'
            cells=[]
            for row in lines:
                put(x,y,row,size,font)
                w=fitz.get_text_length(row,fontname=font,fontsize=size)
                cells.append([round(x*3),round((y-size*.9)*3),round((x+w)*3),round((y+size*.25)*3)])
                y+=step
            b=[cells[0][0],cells[0][1],max(r[2] for r in cells),cells[-1][-1]]
            i=sum(len(v['ids']) for v in blocks)
            blocks.append(dict(id=len(blocks)+1,src=' '.join(lines),zh=zh,role=role,
                               b=b,em=3*size,align='left',indent=False,conf=1,lines=cells,
                               ids=list(range(i,i+len(cells)))))
        box(18,64,['A ferry for the early shift'],'早班轮渡，赶在城市醒来前','title',30)
        box(18,189,['The first ferry will leave West','Pier at 6 a.m. on Monday. With','two new stops, the boat will','carry workers to the museum','before its doors open.'],
            '周一清晨6点，首班轮渡将驶离西码头。航线新增两站，员工们可以赶在博物馆开门前乘船抵达。',step=19)
        box(223,189,['A crossing takes 25 minutes.','Passengers can bring bicycles','at no extra charge. On windy','days, crews will post updates','at each of the four stops.'],
            '全程25分钟，乘客可免费携带自行车。遇到大风天气，船员会在沿途四座码头张贴最新航班信息。',step=19)
        def render(page):
            bitmap=page.get_pixmap(matrix=fitz.Matrix(3,3),alpha=False)
            return cv2.cvtColor(np.frombuffer(bitmap.samples,np.uint8).reshape(bitmap.height,bitmap.width,3),cv2.COLOR_RGB2BGR)
        image=render(p)
        h,w=image.shape[:2]
        frame=dict(blocks=blocks,photos=[[54,264,1206,477]],preserved=[],size=[w,h],
                   raw_count=sum(len(v['ids']) for v in blocks),base=39,method='原生文字')
        fr,info=render_page(out,p,Path(tmp),1,image,frame,personal=False,settings={'enhance':False})
        assert not info['geometry'] and not info['missing_glyphs'],info
        used={}
        text=collect_text(fr,used)
        pdf=Path(tmp)/'demo.pdf'
        subset_save(out,pdf,used)
        with fitz.open(pdf) as checked:
            assert ''.join(read_overlay(checked[0]).split())==''.join(text.split())
            assert 'first ferry' not in checked[0].get_text()
            result=render(checked[0])
        assert np.array_equal(image[270:470,60:1200],result[270:470,60:1200])
        side=cv2.resize(np.hstack((image,np.full((h,45,3),239,np.uint8),result)),
                        (1534,524),interpolation=cv2.INTER_AREA)
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(cv2.imencode('.png',side,[cv2.IMWRITE_PNG_COMPRESSION,9])[1].tobytes())
        print(info['translated_frames'],'blocks, map preserved, text layer verified')
if __name__=='__main__':
    demo(ROOT/'docs/preview.png')
