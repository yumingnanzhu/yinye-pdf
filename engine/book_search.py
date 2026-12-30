"""Search the reader's local text without rendering, recognizing or translating."""
from __future__ import annotations
from functools import lru_cache
from unicodedata import normalize
import re
from scan import read

PAGE_SIZE=20
PUNCT=str.maketrans({'’':"'",'‘':"'",'“':'"','”':'"','‐':'-','‑':'-','–':'-','—':'-','\xad':''})
CJK=re.compile(r'(?<=[\u3400-\u9fff]) +(?=[\u3400-\u9fff])')

def fold(text):
    return CJK.sub('',re.sub(r'\s+',' ',normalize('NFKC',text).translate(PUNCT))).strip().casefold()

def excerpt(s,q,limit=83):
    # Preserve punctuation/case. Reconstruct only the offsets of this match;
    # Unicode case folding and full-width ligatures need not be one-to-one.
    pos=fold(s).find(q) if q else -1
    if pos<0:
        return [s[:limit]+('…' if len(s)>limit else ''),'','']
    end=pos+len(q)
    def locate(at):
        left,right=0,len(s)
        while left<right:
            mid=(left+right)//2
            if len(fold(s[:mid]))<at:left=mid+1
            else:right=mid
        return left
    # Locate the start of the first matching normalized character, not the
    # end of a preceding run of spaces.
    start=max(0,locate(pos+1)-1)
    stop=max(start+1,locate(end))
    lower=max(0,start-28);upper=min(len(s),max(stop+28,lower+limit))
    return [('…' if lower else '')+s[lower:start],s[start:stop],s[stop:upper]+('…' if upper<len(s)else '')]

def rows(frame):
    for b in frame['blocks']:
        src=(b.get('transcript')or b.get('src')or '').strip()
        zh='' if b.get('retain')else b.get('zh','').strip()
        if b.get('covered') or not src and not zh:continue
        box=b['b']
        if b.get('extended') and b.get('frame'):box=[box[0],box[1],b['frame'][2],box[3]]
        yield b['id'],b['role'],src,zh,fold(src),fold(zh),box,frame['size']

@lru_cache(maxsize=96)
def printed(path,stamp,length):
    return tuple(rows(read(path)))

def find(work,data):
    if not isinstance(data,dict):raise ValueError('请提供查找内容')
    text=data.get('q');scope=data.get('scope','both');part=data.get('part',0)
    if not isinstance(text,str)or len(text)>120 or not fold(text):raise ValueError('请输入 1 至 120 个字符')
    if scope not in ('src','zh','both')or type(part)is not int or not 0<=part<=1000000:
        raise ValueError('查找范围或页码无效')
    q=fold(text);total=0;matches=[];page_count=0
    dirty=(work/'unsaved').exists()
    for n in range(1,1+read(work/'project.json')['pages']):
        name=f'{n:03}.json'
        if dirty and (work/'edits'/name).is_file():
            from export import edition_frame
            page=edition_frame(work,n)
            # An unsaved page is composed in memory without rasterizing it.
            # Carry over verified, image-dependent captions only when the
            # underlying source frame still agrees with the printed one.
            previous=work/'print'/name
            if previous.is_file():
                from printed_credit import apply
                ref={b['id']:b for b in read(previous)['blocks']if b.get('verified_credit')}
                for b in page['blocks']:
                    old=ref.get(b['id'])
                    if (not old or b.get('manual')or b.get('retain')or b.get('covered')
                            or old['src']!=b['src']or old['ids']!=b['ids']):continue
                    v=old['verified_credit']
                    if b['b']==v['originalArea']:apply(b,v)
            entries=rows(page)
        else:
            path=work/'print'/name
            if not path.is_file():raise ValueError(f'第 {n} 页缺少排版索引，请重新导出后查找')
            meta=path.stat()
            entries=printed(path,meta.st_mtime_ns,meta.st_size)
        count=total
        for k,role,src,zh,en,cn,b,size in entries:
            left=scope!='zh' and q in en
            right=scope!='src' and q in cn
            if not (left or right):continue
            if total//PAGE_SIZE==part:
                matches.append(dict(page=n,id=k,role=role,b=b,size=size,
                    src=excerpt(src,q if left else ''),zh=excerpt(zh,q if right else '')))
            total+=1
        page_count+=int(total>count)
    return dict(matches=matches,total=total,part=part,parts=(total+PAGE_SIZE-1)//PAGE_SIZE,
                pages=page_count,dirty=dirty)
