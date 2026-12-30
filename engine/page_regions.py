"""Separate article text, display marks and tightly typeset identifiers.

All decisions use printed ink, OCR geometry and layout classes. A detected
illustration stays protected even if a small typeset overlay is recovered.
"""
from __future__ import annotations
import re
import numpy as np,cv2
from layout import area,clip,height,width,inside,mx,my,overlap

def series(items,w,h):
    """A column of alphanumeric serials, sometimes with year/make to its left."""
    codes=[];keep={}
    for i,(text,b,s)in enumerate(items):
        compact=''.join(text.split())
        if (12<=len(compact)<=24 and width(b)<.18*w and height(b)<.012*h and
            re.fullmatch('[A-Z0-9]+',compact)and re.search('[A-Z]',compact)and
            len(re.findall('[0-9]',compact))>=6):codes.append((i,b))
    if len(codes)<3:return keep
    group=[(i,b)for i,b in codes if sum(abs(b[0]-q[0])<w*.026 and
               abs(my(q)-my(b))<6*height(b)for _,q in codes)>=3]
    for i,b in group:
        keep[i]='编号表'
        for j,(t,a,_) in enumerate(items):
            if (abs(my(a)-my(b))<.55*height(b) and -.2*height(b)<b[0]-a[2]<.045*w
                and re.fullmatch(r'\d{1,4}\s+[A-Z][A-Z0-9./-]{1,9}',t.strip())):
                keep[j]='编号表'
    # Fold in broken columns only inside the established table extent.
    for j,(t,a,_)in enumerate(items):
        if j in keep or not re.fullmatch(r'(?:\d{1,4}\s+)?[A-Z0-9./-]{3,24}',t.strip()):continue
        if any(-.055*w<a[0]-b[0]<.017*w and abs(my(a)-my(b))<2.15*height(b)
               and a[2]<b[2]+.017*w and height(a)<height(b)*1.55 for i,b in group):
            keep[j]='编号表'
    return keep

def wordmarks(items,layout,w,h):
    keep=series(items,w,h)
    pictures=[b for k,b,s in layout if k=='image' and s>.48]
    max_photo=max((area(b)/(w*h) for b in pictures),default=0)
    sparse=len([t for t,b,_ in items if len(t.split())>5 and not any(inside(b,a)for a in pictures)])<9
    poster=max_photo>.39 and sparse
    headings=[b for k,b,s in layout if k=='doc_title'and s>=.32]
    labels=[b for k,b,s in layout if k=='vision_footnote'and s>=.5]
    titles=[b for k,b,s in layout if k=='paragraph_title'and s>=.45]
    puzzles=[b for t,b,_ in items if t.lower().strip() in ('cryptogram','cryptograms','cryptoquote')]
    for i,(t,b,_)in enumerate(items):
        if (poster and height(b)>w*.084 and len(t.split())==1 and len(t)<=9 and
            any(inside(b,r)for r in headings) and not any(inside(b,r)for r in pictures)):
            keep[i]='装饰字标'
        if re.fullmatch('[A-Za-z]{3,14}',t) and any(inside(b,r)for r in labels) and any(
                width(p)<.065*w and abs(mx(p)-mx(b))<.26*width(p) and .6<width(b)/width(p)<1.4
                and -.25*height(b)<b[1]-p[3]<height(b) for p in pictures):
            keep[i]='装饰字标'
        # Repeated, unspaced store wordmark centred over a product illustration.
        if re.fullmatch('[A-Z]{10,25}',t) and any(inside(b,r)for r in titles) and any(
                0<=p[1]-b[3]<height(b) and abs(mx(p)-mx(b))<.055*width(p) for p in pictures):
            if any(j!=i and t in ''.join(u.split()) and abs(mx(a)-mx(b))<height(b)
                   for j,(u,a,_)in enumerate(items)):keep[i]='装饰字标'
        # Require the lower half of a stacked logo to repeat the running
        # masthead. CamelCase in a stand-alone article title is insufficient.
        if poster and height(b)>.015*w and re.fullmatch(r'[A-Z][a-z]+[A-Z][a-z]+',t):
            for v,r,_ in items:
                if not (0<r[1]-b[3]<height(b)*.5 and abs(r[0]-b[0])<height(b)
                        and .78*height(b)<height(r)<1.28*height(b)):continue
                name=''.join(v.lower().split())
                if len(name)>=8 and any(a[3]<.045*h and name in ''.join(s.lower().split()) for s,a,_ in items):
                    keep[i]='报头标识'
        if (len(t)>30 and t.isupper() and
            any(abs(b[0]-a[0])<.033*w and 0<=b[1]-a[3]<=height(a)*3 for a in puzzles)):
            keep[i]='谜题原文'
    return keep

def graphic_prefix(block,gray):
    """A boxed year may be glued to a following section name in one OCR line.
    Leave those printed digits in place only when four adjacent reverse squares,
    counters in each square, and a paper gap are actually present.
    """
    if block['role']not in ('sub','title','rubric') or len(block['lines'])!=1:return
    match=re.fullmatch(r'((?:19|20)\d{2})\s*([A-Z][A-Za-z ]{3,36})',block['src'])
    if not match:return
    x,y,X,Y=block['lines'][0]
    patch=gray[y:Y,x:X];z=Y-y
    if z<12 or X-x<4*z:return
    stats=cv2.connectedComponentsWithStats((patch<206).astype('uint8'))[2][1:].tolist()
    for l,t,w,h,N in stats:
        if l>.23*z or not (.51*z<h<=z and 3.75*h<=w<=4.25*h and N>.72*w*h):continue
        tiles=np.array_split(patch[t:t+h,l:l+w],4,axis=1)
        levels=[np.median(tile)for tile in tiles]
        if not (max(levels)<200 and abs(levels[0]-levels[2])<31 and abs(levels[1]-levels[3])<31
                and abs(levels[0]-levels[1])>50 and all(.025<(a>212).mean()<.34 for a in tiles)):continue
        gap=(patch[:,l+w:min(l+w+int(z*.56),patch.shape[1])]<190).sum(axis=0)
        ink=np.flatnonzero(gap>1)
        if not len(ink) or ink[0]<.2*z:continue
        left=int(x+l+w+ink[0]-min(3,.13*z))
        block.update(kept_prefix=match[1],prefix_box=[x+l,y+t,x+l+w,y+t+h],
                     src=match[2],b=[left,y,X,Y],lines=[[left,y,X,Y]],align='left')
        return

def independent_label(block,blocks,pictures,w,h):
    """Preserve stand-alone marks only after grouping. A link or byline
    embedded in prose must not cause the surrounding sentence to disappear.
    """
    t=block['src'].strip();b=block['b'];z=block['em'];role=block['role']
    site=r'(?:(?:https?://|www\.)[^\s]+|(?:[a-z0-9-]+\.)+(?:com|org|net|edu|gov|info|io|co|uk|cn)(?:/\S*)?)'
    if re.fullmatch(r'(?:Copyright\s+©\s+\d{4}\s+)?'+site+r'(?:\s+\+?\d[\d ().-]{6,}\d)?',t,re.I):
        return '网址'
    if len(block['ids'])!=1:return ''
    if (role=='running' and b[1]<.043*h and width(b)<.05*w and (b[0]<w*.1 or b[2]>w*.9)
        and re.fullmatch(r'[A-Z][lI]\d{1,2}',t)):
        return '版号'
    if role in ('sub','title') and b[1]>.85*h and re.fullmatch(r'(?:The )?[A-Z][a-z]+(?: [A-Z][a-z]+){1,4}',t):
        name=''.join(t.lower().split())
        if len(name)>=9 and any(d['b'][3]<.047*h and name in ''.join(d['src'].lower().split())for d in blocks):
            return '报头标识'
    if role in ('body','small') and re.fullmatch(r'The [A-Z][a-z]+(?: [A-Z][a-z]+){0,2}',t):
        if any(d['role']=='by' and -.22*z<b[1]-d['b'][3]<.53*z and
               abs(mx(b)-mx(d['b']))<.61*z and z<d['em'] for d in blocks):
            return '署名单位'
    if t in ('Snapchat','WhatsApp','Telegram','iMessage','Instagram','Signal') and any(
         0<=d['b'][1]-b[3]<.57*z and abs(mx(b)-mx(d['b']))<z and
         re.search(r'\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),?.*\d:\d\d',d['src']) for d in blocks):
        return '应用标识'
    if role in ('title','sub') and re.fullmatch(r'[A-Z0-9]{3,19}',t) and any(
           d['src'].upper() in ('POWERED BY','PRESENTED BY','IN PARTNERSHIP WITH') and
           -.22*z<b[1]-d['b'][3]<.6*z and abs(b[0]-d['b'][0])<z for d in blocks):
        return '装饰字标'
    if role in ('title','sub') and z>.013*w and re.fullmatch(r'[A-Z]{2,}(?: [A-Z]{2,}){1,4}',t):
        # A widely letter-spaced wordmark between an aligned product photo
        # and the store's smaller contact details.
        if (width(b)>z*len(t)*.67 and any(.0<b[1]-q[3]<11*z and
                abs(mx(b)-mx(q))<.71*z and height(q)>z*5 for q in pictures)
            and any(0<=d['b'][1]-b[3]<1.6*z and abs(mx(b)-mx(d['b']))<.7*z and d['em']<.76*z
                    and re.search(r'\.(?:com|org|net)\b|\d[.() -]\d{3}|^\d+\s+[A-Z]',d['src'],re.I) for d in blocks)):
            return '装饰字标'
    if (role=='caption' and re.match(r"(?i)^(?:yesterday[’']s|last (?:week|month)[’']s) answers?\s*1[.)]",t)
            and re.search(r'\b2[.)].*\b3[.)]',t)and any('PUZZLE BY'in d['src'].upper()for d in blocks)):
        return '谜题原文'
    if (role=='title' and re.fullmatch(r'([A-Z][a-z]{1,6})\1',t) and any(
        b[0]-z<a[0]<b[2] and 0<a[1]-b[3]<z*.62 and width(a)>width(b)*1.75 for a in pictures)
        and any('PUZZLE BY'in d['src'].upper()for d in blocks)):
        return '装饰字标'
    return ''

def dark_poster(gray,items,layout):
    """Small logo surrounded by a few centered lines on a solid dark panel."""
    h,w=gray.shape
    icons=[a for k,a,s in layout if k=='image' and s>=.42 and
           .02*w<width(a)<.12*w and .6*width(a)<height(a)<1.45*width(a)]
    if not icons:return []
    mask=(gray[::4,::4]<32).astype('uint8')
    _,_,stats,_=cv2.connectedComponentsWithStats(mask)
    boxes=[]
    for x,y,W,H,count in stats[1:].tolist():
        if count<.83*W*H or W*H<.024*mask.size or 4*W>w*.48 or H<.9*W:continue
        box=clip([4*x,4*y,4*(x+W),4*(y+H)],w,h)
        logo=next((p for p in icons if inside(p,box)and abs(mx(p)-mx(box))<.06*width(box)),None)
        if logo is None:continue
        lines=[(t,b)for t,b,s in items if s>.72 and inside(b,box)and not inside(b,logo)]
        if not 2<=len(lines)<=6 or sum(len(t.split())for t,b in lines)>24:continue
        if not all(abs(mx(b)-mx(box))<.08*width(box)for t,b in lines):continue
        if any(my(b)<logo[1]for t,b in lines) and any(my(b)>logo[3]for t,b in lines):boxes.append(box)
    return boxes

def screenshot_panels(gray,items):
    """On a predominantly text transcript, keep inset phone *screenshots*
    with a dark header and a lighter screen. Ordinary speech bubbles remain text."""
    from editorial import is_conversation
    if not is_conversation([{'src':t}for t,_,_ in items]):return []
    h,w=gray.shape
    # Look for a rectangular, darker bar over a lighter, continuous grey panel.
    def components(mask):
        z=cv2.morphologyEx(mask.astype('uint8'),cv2.MORPH_OPEN,np.ones((9,9),np.uint8))
        _,_,stats,_=cv2.connectedComponentsWithStats(z)
        return stats[1:].tolist()
    panels=components(gray<246)
    out=[]
    for x,y,W,H,N in components((gray<201)&(gray>90)):
        if not (.1*w<W<.48*w and H>.17*W and N>W*H*.72):continue
        for l,t,L,T,S in panels:
            if abs(x-l)>.05*W or abs(W-L)>.06*W or abs(y-t)>.07*W:continue
            if not .7*L<T<2.5*L or T<H+.18*L or S<.66*L*T:continue
            top=gray[y:y+H,x:x+W];lower=gray[y+H:t+T,x:x+W]
            if not lower.size or np.median(lower)-np.median(top)<18:continue
            if not any(inside(b,[x,y,x+W,y+H]) for _,b,_ in items):continue
            out.append(clip([l-1,t-1,l+L+1,t+T+1],w,h))
            break
    return out

def ink_mode(gray,b):
    x,y,X,Y=b
    z=gray[y:Y,x:X]
    if z.size<60:return None
    hist=np.bincount(z.ravel(),minlength=256);mode=int(hist.argmax())
    if hist[max(0,mode-15):mode+16].sum()/z.size<.50:return None
    if hist[max(0,mode-55):mode+56].sum()/z.size>.954:return None
    return mode

def unanswered_regions(gray,items,layout,images,rule,base):
    """Find independent text regions with printed ink and zero OCR coverage.

    A doubtful detection only triggers a retry or review. It does not authorize
    erasing the region, and it does not create a fictitious line of source text.
    """
    h,w=gray.shape
    kinds={'vision_footnote':'图片署名或图注','figure_title':'图题','doc_title':'标题',
           'paragraph_title':'小标题','text':'正文'}
    out=[]
    occupied=[b for t,b,c in items if t.strip()]+[b['b'] for b in rule.get('extra',[])if b.get('b')]
    for k,b,score in layout:
        if k not in kinds or score<.5:continue
        b=clip(b,w,h);x,y,X,Y=b
        if X-x<max(26,base*3)or Y-y<max(6,.38*base):continue
        if any(overlap(b,q)>.05 or inside(b,q)for q in images):continue
        if any(min(X,a[2])-max(x,a[0])>.20*min(X-x,width(a))
               and min(Y,a[3])-max(y,a[1])>.40*min(Y-y,height(a)) for a in occupied):continue
        patch=gray[y:Y,x:X]
        dark=patch<175
        if not .012<dark.mean()<.48 or (patch>=215).mean()<.48:continue
        if dark.any(1).sum()<min(.3*(Y-y),.36*base) or dark.any(0).sum()<.21*(X-x):continue
        out.append(dict(b=b,label=kinds[k]))
        occupied.append(b)
    return out

def margin_headlines(gray,items,layout,blocks,keep,rule,base):
    """Add a translation in paper space above a lead photograph.

    Never erase the source caption or paint over the photograph. Require a
    newspaper header, multiple columns of article copy and large, reversed,
    title-case type at a photograph edge. A sign, a logo, small photo text or
    a full-page advert must not qualify on its own.
    """
    h,w=gray.shape
    if not base or sum(q['role']=='body'for q in blocks)<10:return [],keep
    headers=[q['b'] for q in blocks if q['role']=='running'and q['b'][3]<.085*h]
    if not headers:return [],keep
    top=max(a[3]for a in headers)
    bad=rule.get('keep',[])+[v['b']for v in rule.get('extra',[])if v.get('b')]
    for kind,photo,confidence in layout:
        if (kind!='image' or confidence<.6 or width(photo)<.8*w or height(photo)<.26*h
            or photo[1]>.115*h or photo[1]-top<1.5*base
            or any(overlap(photo,a)>.1 for a in bad)):continue
        # Detection can end a few text lines inside the actual picture.
        # Look for uninterrupted blank rows rather than trusting its edge.
        l=max(photo[0],int(.045*w));r=min(photo[2],int(.955*w))
        up=max(0,round(top+.15*base));end=min(h,int(photo[1]))
        lines=gray[up:end,l:r]
        if not lines.size:continue
        ok=(lines.min(axis=1)>=205)&(lines.mean(axis=1)>241)
        spans=np.flatnonzero(np.diff(np.r_[False,ok,False].astype('i1'))).reshape(-1,2)
        spans=[(int(a),int(b))for a,b in spans if b-a>=1.5*base and len(ok)-b<2*base]
        if not spans:continue
        a,b=spans[-1]
        lower=up+b-max(2,round(.12*base))
        upper=max(up+a+2,round(lower-1.95*base))
        paper=[l,upper,r,lower]
        busy=bad+[q['b'] for q in blocks]+[u for _,u,_ in items]
        if height(paper)<1.24*base or any(overlap(paper,q)>0 for q in busy):continue
        if any(overlap(paper,v)>0 for k,v,c in layout if k in ('image','table','chart','seal') and c>.3):continue
        matches=[]
        for i,why in keep:
            if why!='图片与图表':continue
            t,q,c=items[i]
            if (c<.9 or overlap(q,photo)<.97 or width(q)<.3*w or height(q)<max(2.15*base,.023*w)
                or height(q)>.069*w or len(t.split())<3
                or min(q[1]-photo[1],photo[3]-q[3])>.135*height(photo)):continue
            x,y,X,Y=clip(q,w,h);ink=gray[y:Y,x:X]
            if (ink.size==0 or not .05<(ink>=239).mean()<.41 or
                sum((m>=239).mean()>.03 for m in np.array_split(ink,10,1))<9):continue
            matches.append((i,t,q,c))
        matches.sort(key=lambda t:t[2][1])
        if not 1<=len(matches)<=3:continue
        _,_,first,_=matches[0]
        if any(not .58*height(prev)<q[1]-prev[1]<1.72*height(prev)
               or abs(q[0]-first[0])>.17*w
               for (_,_,prev,_),(_,_,q,_) in zip(matches,matches[1:])):continue
        text=' '.join(t.strip() for _,t,_,_ in matches)
        words=re.findall(r"[a-zA-ZÀ-ž][a-zA-ZÀ-ž’'-]*",text)
        if not 7<=len(words)<=30 or sum(t[0].isupper()for t in words)<.56*len(words):continue
        linked=any(k=='doc_title'and c>.5 and overlap(first,v)>.78 for k,v,c in layout)
        if not linked and (len(matches)!=1 or width(first)<.73*w or len(words)<9):continue
        ids=[i for i,_,_,_ in matches]
        block=dict(b=paper,ids=ids,role='title',src=text,lines=[],em=round(.94*height(paper),2),
                   conf=min(c for _,_,_,c in matches),indent=False,anchor=-1,align='center',
                   margin_title=True,addition=True,source_boxes=[q for _,_,q,_ in matches])
        return [block],[[i,t]for i,t in keep if i not in ids]
    return [],keep

def boundary_labels(gray,items,layout,rule):
    """Only allow attributed print or repeated stock headings on white paper
    at a disputed image/table edge. Leave numeric rows and chart labels alone.
    """
    photos=[q for k,q,c in layout if k=='image' and c>=.45]
    credits=[q for k,q,c in layout if k=='vision_footnote' and c>=.35]
    tables=[q for k,q,c in layout if k in ('table','chart') and c>=.32]
    if not (tables or (credits and photos)):return set()
    bad=rule.get('keep',[])+[v['b']for v in rule.get('extra',[]) if v.get('b')]
    out=set()
    for i,(t,b,c) in enumerate(items):
        if c<.91 or len(t)>80 or height(b)<7 or any(inside(b,v)for v in bad):continue
        if re.search(r'/(?:REUTERS|AP|GETTY IMAGES|ASSOCIATED PRESS)$',t) and t==t.upper():
            if (any(overlap(b,q)>.8 for q in credits)
                and any(q[3]<b[3] and b[1]<q[3] and overlap(b,q)>.53 for q in photos)
                and (ink_mode(gray,b)or 0)>238):out.add(i)
        if not tables:continue
        label=' '.join(t.upper().split())
        m=re.fullmatch(r'(S&P 500 COMPANIES|CLOSE CHANGE)( IN MIL\.?)?|(\d+)[ -]MONTHS? PERFORMANCE:\s*[+−-]?\d+(?:\.\d+)?%',label)
        if not m:continue
        if not any(-height(b)<=b[1]-q[1]<=height(b)*.5 and inside(b,q)for q in tables):continue
        if any(overlap(b,q)>.1 for q in photos)or (ink_mode(gray,b)or 0)<238:continue
        key=m[1] or label.split(':')[0]+':'
        others=[(s,v)for j,(s,v,d) in enumerate(items)if i!=j and d>=.9 and abs(my(b)-my(v))<height(b)*.62
                and abs(mx(b)-mx(v))>width(b)*1.5 and s.upper().startswith(key)]
        if not others:continue
        if m[2]and not (m[1]=='CLOSE CHANGE' and
            any(s.strip().upper()=='VOLUME' and b[0]<mx(v)<b[2]+height(b)and 0<b[1]-my(v)<2*height(b)for s,v,_ in items)):continue
        out.add(i)
    return out

def overlay_lines(gray,items,layout,rule):
    """Accept independent editorial print in an over-broad image rectangle.
    Exclude tables and require both a uniform substrate and editorial evidence.
    """
    h,w=gray.shape
    photos=[a for k,a,s in layout if k=='image' and s>=.32 and area(a)>.018*w*h]
    avoid=[a for k,a,s in layout if k in ('table','chart','formula','seal','algorithm') and s>=.32]+rule.get('keep',[])
    text=[(k,a) for k,a,s in layout if k in ('vision_footnote','text','paragraph_title','doc_title')and s>=.38]
    out=set()
    if not photos:return out
    for photo in photos:
        nested=[a for a in photos if a!=photo and overlap(a,photo)>.88 and area(a)<.63*area(photo)]
        candidates=[]
        for i,(s,b,conf) in enumerate(items):
            if conf<.77 or not inside(b,photo) or any(inside(b,q)for q in avoid+nested):continue
            if height(b)<7 or width(b)<2*height(b)or not re.search('[a-zA-Z]{2}',s):continue
            bg=ink_mode(gray,b)
            if bg is None:continue
            candidates.append((i,s,b,bg))
        if not candidates:continue
        for i,s,b,bg in candidates:
            z=height(b)
            near=any(l<=mx(b)<=r and min(abs(b[1]-y),abs(b[3]-d))<1.2*z for l,y,r,d in [photo])
            # Photo credits touching the boundary should not disappear into the photo.
            if near and bg>=222 and (re.search(r'\bFOR THE [A-Z ]{5,}$|(?:GETTY IMAGES|ASSOCIATED PRESS|REUTERS)$',s)
                                    or s.strip().upper()in ('PREVIOUS PUZZLE','PREVIOUS PUZZLES')):
                out.add(i);continue
            for k,a in text:
                if not inside(b,a)or overlap(b,a)<.64:continue
                if k=='vision_footnote' and bg>226 and (b[0]<photo[0] or b[2]>photo[2]) and len(s.split())>=4:
                    out.add(i);continue
                if k!='text' or bg<188:continue
                # A text column continues across the outline of a silhouette.
                if overlap(a,photo)<.40 and len(s.split())>=3 and (
                    b[0]<photo[0]-.15*width(b)or b[2]>photo[2]+.15*width(b)):
                    out.add(i);continue
                # A newspaper kicker sitting on white paper, corroborated by a
                # separate text object and a nearby printed callout.
                if (s.isupper() and 2<=len(s.split())<=5 and bg>=247 and z>=w*.009
                    and b[1]<photo[1]+.07*height(photo) and
                    any(t=='vision_footnote' and 0<d[1]-b[3]<7*z and d[0]<mx(b)<d[2]for t,d in text)):
                    out.add(i);continue
                # Independent title and explanatory copy on a solid ad panel.
                if (a[1]<photo[1]+.13*height(photo) and height(a)>w*.042 and width(a)>.21*width(photo)
                    and not any(inside(a,box)for box in nested) and .16<height(photo)/width(photo)<.66):
                    lines=[j for j,t,g,c in candidates if inside(g,a) and abs(c-bg)<16 and len(t.split())>=3]
                    if len(lines)>=2:out.update(lines)
        # Newspaper teaser superimposed on a dark plaque in a full-width photo.
        # Require a byline plus a printed page reference, not just text on a sign.
        for i,s,b,bg in candidates:
            if not (re.search(r'(?i)\bby\s+\w+.*\bpage\s*[A-Z]?\d+\b',s) and bg<88):continue
            group=[(j,t,a)for j,t,a,c in candidates if abs(c-bg)<18 and
                  abs(a[2]-b[2])<height(b)*1.4 and 0<=b[3]-a[3]<height(b)*16
                  and a[0]>b[0]-height(b)*5 and width(a)<width(b)*1.6]
            if len(group)>=5 and sum(len(t.split())for _,t,_ in group)>=20:
                out.update(j for j,t,a in group)
    return out
