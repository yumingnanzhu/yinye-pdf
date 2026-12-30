"""Nonprinting, bidirectional PDF links for confirmed continuations.

The article matching contract is shared with translation.  A link is only
written when both its printed label and a unique return label are present
in the export.  PDF page numbers may differ from printed folios.
"""
from __future__ import annotations
from collections import Counter
from scan import fitz,read
from continuation import jumps,folio,resolve

class ReadingLinks:
    def __init__(self):
        self.markers=[]
        self.printed={}

    def collect(self,work,n,frame):
        markers=list(jumps(frame,n))
        if not markers:return
        raw=work/frame.get('mode','small')/f'{n:03}.json'
        self.printed[n]=folio(frame,read(raw)['items'] if raw.is_file() else [])
        blocks={b['id']:b for b in frame['blocks']}
        for m in markers:
            tag=blocks[m['tag']]
            runs=tag.get('runs')
            if not runs or not tag.get('zh','').strip() or tag.get('retain'):continue
            x,y,r,d=tag['b']
            # Occasionally the return label and the first words of the
            # continuation share one frame. Never cover the paragraph itself.
            if m['prefix']:
                first=runs[0]
                if len(runs)<2 or not first[0].strip() or not tag['zh'].startswith(first[0].strip()):continue
                d=min(d,round(first[2]+.22*first[3],3))
                x=max(x,first[1]-2);r=min(r,first[1]+first[6]+2)
            if r<=x or d<=y:continue
            body=blocks[m['id']]['b']
            text=blocks[m['id']].get('zh','').strip()
            if m['prefix'] and '\n' in text:text=text.partition('\n')[2]
            excerpt=(text[-22:] if m['to'] else text[:22]).replace('\n',' ')
            m.update(hit=[x,y,r,d],at=[min(body[0],x),min(body[1],y)],size=frame['size'],excerpt=excerpt)
            self.markers.append(m)

    def add(self,doc,stats):
        count=Counter(row['page'] for row in stats)
        order={row['page']:i for i,row in enumerate(stats) if count[row['page']]==1}
        for row in stats:row['reading_links']=[]
        if not self.markers or len(doc)!=len(stats):return
        pairs,_=resolve(self.markers,self.printed)
        def scale(marker):
            page=doc[order[marker['page']]]
            w,h=marker['size']
            return page.rect.width/w,page.rect.height/h
        for a,b in pairs:
            if a['page'] not in order or b['page'] not in order:continue
            # Do not link isolated excerpts under a guessed page number.
            for src,dest in ((a,b),(b,a)):
                pos=order[src['page']];target=order[dest['page']]
                sx,sy=scale(src);dx,dy=scale(dest)
                x,y,r,d=src['hit'];left,top=dest['at']
                page=doc[pos]
                box=fitz.Rect(sx*x,sy*y,sx*r,sy*d)&page.rect
                point=fitz.Point(max(0,dx*left-12),max(0,dy*top-18))
                if box.is_empty or point not in doc[target].rect:
                    raise ValueError(f"第 {src['page']} 页续文链接坐标无效")
                page.insert_link({'kind':fitz.LINK_GOTO,'from':box,'page':target,'to':point,'zoom':0})
                stats[pos]['reading_links'].append(dict(tag=src['tag'],block=src['id'],
                    target=dest['page'],index=target,target_tag=dest['tag'],target_block=dest['id'],
                    forward=bool(src['to']),area=src['hit'],excerpt=src['excerpt'],
                    rect=[round(v,3)for v in box],point=[round(v,3)for v in point]))

def verify(page,record):
    if 'reading_links' not in record:return
    actual=page.get_links()
    error=f"第 {record['page']} 页跨页链接回读失败"
    def same(a,b):
        return len(a)==len(b) and all(abs(i-j)<.06 for i,j in zip(a,b))
    for link in record['reading_links']:
        match=next((x for x in actual if x['kind']==fitz.LINK_GOTO and x['page']==link['index']
                    and same(x['from'],link['rect']) and same(x['to'],link['point'])),None)
        if match is None:raise ValueError(error)
        actual.remove(match)
    if actual:raise ValueError(error)
