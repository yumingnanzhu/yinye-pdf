"""Recover editorial labels in densely printed weather tables.

Localization is based on table structure and typography. The original image
(including all figures and numerical columns) stays in the PDF. When structural
evidence is insufficient, the table is left alone. No issue IDs, page numbers,
source positions, city lists, or language-model calls are used here.
"""
from __future__ import annotations
from statistics import median
import re
import numpy as np
from layout import inside, height, width, clip, my, mx, overlap, union, join_text

TEMP=re.compile(r'^[−+-]?\s*\d{1,3}\s*/\s*[−+-]?\s*\d{1,3}')
CLOCK=re.compile(r'\b\d{1,2}:\d\d\s*[ap]\.?\s*m',re.I)
DATE={'today','tomorrow','yesterday','tonight'}
PLANETS={'sun':'日','moon':'月','mercury':'水星','venus':'金星','mars':'火星',
         'jupiter':'木星','saturn':'土星','uranus':'天王星','neptune':'海王星'}
LEGEND={'sun':'晴','rain':'雨','snow':'雪','snow showers':'阵雪','showers':'阵雨','haze':'霾',
        'windy':'有风','fog':'雾','ice':'结冰','partly cloudy':'局部多云','clouds':'多云',
        'cloudy':'多云','thunderstorms':'雷暴','trace':'微量','not available':'暂无数据',
        'drizzle':'毛毛雨','freezing rain':'冻雨','clear':'晴','overcast':'阴','sleet':'雨夹雪'}
HEADINGS={'yesterday':'昨天','today':'今天','tomorrow':'明天','tonight':'今晚',
          'north america':'北美洲','south america':'南美洲','europe':'欧洲','asia':'亚洲',
          'united states':'美国','africa':'非洲','asia/pacific':'亚太地区','oceania':'大洋洲'}
def fixed(text):
    k=text.lower().strip()
    if k in HEADINGS:return HEADINGS[k]
    if k in LEGEND:return LEGEND[k]
    key=re.fullmatch(r'(next )?([a-z]+) (rise|set)',k)
    if key and key[2] in PLANETS:
        name=PLANETS[key[2]]
        end=('出' if key[3]=='rise' else '落') if key[2]in ('sun','moon') else ('升起' if key[3]=='rise' else '落下')
        return ('下次' if key[1]else '')+name+end

def forecast_term(block):
    """Disambiguate isolated labels using table structure, never ordinary prose.

    A normal is a historical baseline, not a judgement about today's value.
    Keep raw responses in the translation cache. This runs before user edits.
    """
    kind=block.get('auto_cell')
    if not kind or block.get('retain'):return None
    src=' '.join(block['src'].lower().split()).strip(' .…')
    if kind=='度日数':
        h=re.search(r'\b(heating|cooling) degree days?\b',block.get('context',''),re.I)
        if not h:return None
        season='采暖季' if h[1].lower()=='heating' else '制冷季'
        tokens={'season':season,'month':'本月','year':'本年','week':'本周'}
        term=r'(season|month|year|week)'
        for form in (r'normal to date (?:for the |for this |this )?'+term,
                     r'(?:this )?'+term+r'[- ]to[- ]date normal',
                     r'normal (?:for )?(?:the |this )?'+term+r'[- ]to[- ]date'):
            m=re.fullmatch(form,src)
            if m:return tokens[m[1]]+'同期常年值'
        if src=='normal to date':return '同期常年值'
    if kind=='潮汐站' and re.fullmatch(r"[a-zà-ÿ][a-zà-ÿ .’'-]+ inlet",src):
        # Tidal inlet is a channel. Retain the translated proper noun.
        m=re.fullmatch(r'([一-鿿·]{2,18})(?:入口|进口|进气口)',block.get('zh','').strip())
        if m:return m[1]+'水道'
    return None

def region_heading(rows,table):
    x,t,X,d=table
    pre=[(t-b[3],s) for s,b,_ in rows if -.025*width(table)<t-b[3]<.14*width(table)
         and x-.04*width(table)<=b[0]<x+.24*width(table)and len(s)<58]
    return min(pre,default=(0,''))[1].casefold()

def fit_rows(labels,gray):
    """Use paper between successive labels, not the ascender boxes of a
    detector. Leave at least a pixel of clearance at the data boundary.
    """
    labels.sort(key=lambda q:my(q['raw']))
    mids=[my(q['raw'])for q in labels]
    for i,b in enumerate(labels):
        l,t,r,d=b['raw'];e=height(b['raw'])
        a=max(0,int(t-.28*e));z=min(gray.shape[0],int(d+.28*e+1))
        strip=gray[a:z,l:r]
        density=(strip<176).sum(axis=1)
        if not density.any():continue
        def gap(anchor,up):
            lower=max(a,round(anchor-.20*e));upper=min(z-1,round(anchor+.20*e))
            return min(range(lower,upper+1),key=lambda j:(density[j-a],abs(j-anchor),j if up else -j))
        top=gap((mids[i-1]+mids[i])/2 if i and mids[i]-mids[i-1]<1.34*e else t,True)
        bottom=gap((mids[i+1]+mids[i])/2 if i+1<len(labels)and mids[i+1]-mids[i]<1.34*e else d,False)
        if bottom-top<.50*e or not top<mids[i]<bottom:continue
        box=[l,top,r,bottom]
        b.update(b=box,lines=[list(box)],em=round(min(e,bottom-top),2))

def promote(gray,items,layout,kept,rule):
    if rule.get('reserved_tables'):return [],kept
    tables=[a for k,a,s in layout if k=='table'and s>=.32 and width(a)>=100]
    if not tables:return [],kept
    text=' '.join(s for s,b,c in items if c>.70 and len(s)<75).lower()
    if not re.search(r'\b(?:weather|forecast|temperatures?|precipitation|climate)\b',text):return [],kept
    if sum(bool(TEMP.match(s))for s,_,_ in items)<14:return [],kept
    skip=[q for k,q,c in layout if k in ('image','chart','seal','formula')and c>=.34]+rule.get('keep',[])
    eligible={i for i,s in kept if s=='图片与图表'}
    used=set();cells=[];h,w=gray.shape
    def label(ids,src,b,kind,*,bold=False,align='left',context='',lines=None):
        box=clip(b,w,h)
        if not src or width(box)<8 or height(box)<7 or not all(i in eligible-used for i in ids):return None
        if any(inside(box,q)for q in skip):return None
        cell=dict(b=box,raw=list(box),ids=list(ids),src=src,lines=lines or [list(box)],role='small',
                  auto_cell=kind,face='Strong' if bold else 'Sans',align=align,em=height(box),
                  context=context,indent=False,overprint=True,conf=round(min(items[i][2]for i in ids),4),anchor=-1)
        cells.append(cell);used.update(ids)
        return cell
    def local_rows(table):
        return sorted([(i,s,b)for i,(s,b,c)in enumerate(items) if i in eligible and inside(b,table)],
                      key=lambda q:my(q[2]))
    region=''
    for box in sorted(tables,key=lambda b:(b[0]//max(12,w//48),b[1])):
        if any(overlap(box,q)>.25 for q in skip):continue
        x,y,X,Y=box;W=width(box);H=height(box)
        row=local_rows(box)
        if len(row)<4:continue
        nums=[b for i,s,b in row if TEMP.match(s)]
        if len(nums)>=9 and len(nums)>.24*len(row):
            # First column contains place names. Infer the next column from
            # repeated high/low pairs, never from a document-specific offset.
            starts=[b[0]for b in nums if .20*W<b[0]-x<.49*W]
            if len(starts)<4:continue
            launch=int(median(starts));e=median(map(height,nums))
            if sum(abs(u-launch)<.45*e for u in starts)<len(starts)*.77:continue
            left=[(i,s,b)for i,s,b in row if x-.04*W<=b[0]<x+.075*W and b[2]<=launch-.14*e
                   and items[i][2]>=.78 and re.fullmatch(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .,’'()/–-]{1,37}",s)]
            if len(left)<4 or len(left)*5<len(starts):continue
            days=[(i,s,b)for i,s,b in row if b[0]>launch-.24*e and s.casefold().rstrip('.')in DATE]
            side=[]
            limit=launch-max(6,round(e*.44))
            for i,s,b in left:
                header=any(abs(my(b)-my(a))<.65*e for _,_,a in days)
                if header:region=s
                elif not any(abs(my(b)-my(a))<.75*e for a in nums):continue
                if b[2]>launch-1 or b[0]>=limit:continue
                l=min(b[0],max(x,b[0]-2))
                cell=label([i],s,[l,b[1],limit,b[3]],'地区' if header else '地名',bold=header,
                       context='天气预报表的地区栏目' if header else
                           '天气预报表，城市或地区名称。'+('所属栏目：'+region if region else ''))
                if cell:side.append(cell)
            fit_rows(side,gray)
            for i,s,b in days:
                if not any(abs(my(a)-my(b))<.75*e for _,_,a in left):continue
                center=round(my(b));half=max(6,round(e*.40))
                label([i],s,[b[0],center-half,b[2],center+half],'表头',bold=True,align='center')
            continue
        def legend_name(s):return re.sub(r'^[.· …\-–]+','',s).strip()
        if sum(legend_name(s).casefold()in LEGEND for _,s,b in row)>=5:
            groups=[]
            for i,s,b in row:
                name=legend_name(s)
                if name.casefold()not in LEGEND:continue
                group=next((g for g in groups if abs(g[0][2][2]-b[2])<height(b)),None)
                if group is None:group=[];groups.append(group)
                group.append((i,name,b))
            for group in groups:
                if len(group)<3:continue
                labels=[]
                for i,name,b in group:
                    l,t,r,d=b
                    ink=(gray[t:d,l:r]<158).sum(axis=0)
                    starts=np.flatnonzero(ink>=max(3,.17*height(b)))
                    if not len(starts):continue
                    l+=max(0,int(starts[0])-2)
                    cell=label([i],name,[l,t,r,d],'天气图例',align='right')
                    if cell:labels.append(cell)
                fit_rows(labels,gray)
            continue
        heading=region_heading(items,box)
        if ('tide' in heading and sum(bool(CLOCK.search(s))for _,s,b in row)>=5):
            # Tide tables often OCR a dotted leader, place name and two
            # clock times as one line. Retain the entire time columns.
            group=[]
            for i,s,b in row:
                if b[0]>x+.08*W:continue
                place=CLOCK.split(s,maxsplit=1)[0].rstrip()
                plain=re.sub(r'(?:\s+[.…· ]+|\.{2,}|…+)$','',place).strip()
                if not re.fullmatch(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'’–-]{2,32}",plain):continue
                l,t,r,d=b;limit=int(x+.336*W)
                zone=gray[t:d,l:limit]
                if not zone.size:continue
                text_cols=np.flatnonzero((zone<157).sum(axis=0)>=max(3,.20*height(b)))
                if len(text_cols)<4 or text_cols[-1]>=limit-l-2:continue
                edge=l+int(text_cols[-1])+2
                if edge-l<height(b)*1.4:continue
                cell=label([i],plain,[l,t,min(limit,edge),d],'潮汐站',context='潮汐预报表中的站点地名')
                if cell:group.append(cell)
            fit_rows(group,gray)
            continue
        if (sum(s.casefold()in PLANETS for i,s,b in row)>=3 and
            sum(bool(CLOCK.search(s))for _,s,b in row)>=6 and
            any(s.upper()in ('RISE','SET') for _,s,b in row)):
            stars=[q for q in row if q[1].casefold() in PLANETS]
            for n,sun,star in stars:
                other=[(k,s,a)for k,s,a in row if s.upper()in ('R','S','SET','RISE','NEXT R')and
                    star[2]-.12*height(star)<a[0] and a[2]-star[0]<.31*W and
                    -.5*height(star)<my(a)-my(star)<2.7*height(star) and
                    not any(b[0]<a[0] and abs(b[0]-star[0])<height(star) and
                       my(star)+height(star)*.6<my(b)<=my(a)+.5*height(star)for _,_,b in stars)]
                if not other or abs(my(other[0][2])-my(star))>.5*height(star):continue
                group=[]
                for j,(k,s,a) in enumerate(other):
                    ids=[n,k] if not j else [k]
                    text=('Next 'if s.upper()=='NEXT R' or j==2 else '')+sun+(' rise' if s.upper().endswith(('R','RISE'))else ' set')
                    q=union([star,a])if not j else a
                    cell=label(ids,text,[star[0],q[1],a[2],q[3]],'天体时刻',bold=True)
                    if cell:group.append(cell)
                fit_rows(group,gray)
            continue
        if sum('departure' in s.casefold()for i,s,b in row)>=2 and 'normal'in ' '.join(s.lower()for i,s,b in row):
            for i,s,b in row:
                if 'departure'not in s.casefold():continue
                near=[(k,v,a)for k,v,a in row if abs(a[0]-b[0])<height(b) and my(b)<=my(a)]
                if len(near)!=3:continue
                last=re.split(r'[.·… ]{2,}|[+−-]\d',near[-1][1])[0].rstrip(' .…')
                if not re.fullmatch('this (?:month|year|week)',last,re.I):continue
                rect=union([a for _,_,a in near]);rect[2]=max(b[2],near[1][2][2])
                if rect[2]-rect[0]>.37*W:continue
                rect[2]=min(rect[2],int(b[0]+.31*W))
                core=label([k for k,_,_ in near],join_text([s,near[1][1],last]),rect,'温差',
                           context='天气统计，气温与常年平均值的偏差')
                if core:core['em']=height(b)
            continue
        if re.search(r'\b(?:heating|cooling) degree days?\b',heading):
            header=[(i,s,b)for i,s,b in row if len(s)>33 and b[0]<x+.045*W and my(b)<y+.3*H]
            if len(header)==2:
                u=label([i for i,_,_ in header],join_text([s for _,s,_ in header]),
                    union([b for _,_,b in header]),'度日数说明',context=heading)
                if u:u['em']=median(height(b)for i,s,b in header)
            labels=[]
            for i,s,b in row:
                if i in used or b[0]>x+.08*W or b[2]>x+.75*W:continue
                text=re.sub(r'[.…· ]+$','',s)
                if not re.match(r'^(?:yesterday|so far |normal |since |to date)',text,re.I):continue
                strip=list(b)
                if s!=text:
                    l,t,r,d=b
                    ink=(gray[t:d,l:r]<179).sum(axis=0)
                    ends=np.flatnonzero(ink>=max(3,.17*height(b)))
                    if not len(ends):continue
                    strip[2]=min(r,l+int(ends[-1])+2)
                cell=label([i],text,strip,'度日数',context=heading)
                if cell:labels.append(cell)
            fit_rows(labels,gray)
    for b in cells:b.pop('raw')
    return cells,[[i,s]for i,s in kept if i not in used]
