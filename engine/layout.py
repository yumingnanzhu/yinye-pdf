"""Bind OCR to physical columns. All parts, including protected source, have an audit trail."""
from __future__ import annotations
import re, math, statistics as st
from collections import defaultdict
from pathlib import Path
import cv2, numpy as np
from scan import read, store, ROOT

def width(b):return b[2]-b[0]
def height(b):return b[3]-b[1]
def area(b):return max(0,width(b))*max(0,height(b))
def mx(b):return (b[2]+b[0])/2
def my(b):return (b[3]+b[1])/2
def union(boxes):
    return [f(q[i] for q in boxes) for i,f in enumerate((min,min,max,max))]
def inter(a,b):
    return [max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])]
def inside(b,a,expand=0):
    return a[0]-expand<=mx(b)<=a[2]+expand and a[1]-expand<=my(b)<=a[3]+expand
def overlap(a,b):return area(inter(a,b))/max(1,area(a))
def clip(b,w,h):return [max(0,int(b[0])),max(0,int(b[1])),min(w,int(b[2])),min(h,int(b[3]))]
def check_recognition(fr):
    ids=[i for b in fr['blocks'] for i in b['ids']]+[i for i,_ in fr['preserved']]
    if sorted(ids)!=list(range(fr['raw_count'])):raise ValueError('原文字框存在重复或遗漏')

def kept_rectangles(frame,items):
    marked=('装饰字标','报头标识','应用标识','署名单位','编号表','谜题原文')
    return [list(items[i][1])for i,reason in frame['preserved'] if 0<=i<len(items) and (
         reason in marked or reason in ('网址','版号','已有中文') and items[i][2]>.82)
         # Very large OCR boxes for ornate mastheads also span the weather
         # column and the dateline. Their actual ink is outside the edit mask.
         and not (reason=='报头标识' and height(items[i][1])>.06*frame['size'][0])
         ]+[list(b['prefix_box'])for b in frame['blocks'] if b.get('prefix_box')]

def clean(s):
    s=s.replace('\u00ad','-').replace('ﬁ','fi').replace('ﬂ','fl').replace('ﬀ','ff').replace('ﬃ','ffi').replace('ﬄ','ffl')
    s=re.sub(r'(?<=[a-z,.;])(?=PAGE [ABCD][1-9Il])',' ',s)
    s=re.sub(r'(?i)\b(page |from )([A-D])[lI](?![a-z])',r'\1\g<2>1',s)
    s=re.sub(r'(?<=\.) (?=[,;:])','',s)
    s=re.sub(r'([,.;!?][”"])(?=[a-zA-Z])',r'\1 ',s)
    s=re.sub(r'([,;])(?=[a-zA-Z])',r'\1 ',s)
    return ' '.join(s.split())
def join_text(lines):
    t=''
    for s in lines:
        s=clean(s)
        if not s:continue
        if t.endswith('-') and s[0].islower() and re.search(r'[A-Za-z]-$',t):
            if not re.search(r'\b(?:well|long|far|anti|half|self|all|full|first|second|high|low|post|ever|non|vice|cross|wide|old|year|two|three|four|five|right|left|short|middle|upper|lower|hard|white|black|state|part|one|real|on|off|out|run)-$',t,re.I):t=t[:-1]
        elif t.endswith('-') and s[0].isupper():
            if re.search(r'\bMc-$',t) and re.match(r'[A-Z][a-z]{2,}\b',s):t=t[:-1]
        elif t and s[0] not in ',.:;?!':t+=' '
        t+=s
    return t.strip()
def file_rules(work,page):
    path=ROOT/'proof'/f'{work.name}.json'
    return read(path).get(str(page),{}) if path.is_file() else {}

def paper_lines(gray,recognition,layout,rule):
    """Rescue typeset paragraphs inside over-broad 'image' detections.

    Require regularly spaced, aligned, horizontal prose on a near-uniform ground.
    A legible sign, an isolated caption in a photograph, a map or a table cannot
    on its own satisfy this. Never release a whole detected picture.
    """
    h,w=gray.shape
    forbid=[a for k,a,s in layout if k in ('chart','table','formula','seal','algorithm') and s>=.32]+rule.get('keep',[])
    candidates=[a for k,a,s in layout if k=='image' and s>=.32 and area(a)>=.065*w*h
                and not any(overlap(a,r)>.45 for r in rule.get('unprotect',[]))]
    if not candidates:return set()
    recovered=set()
    for a in candidates:
        nested=[r for r in candidates if r!=a and overlap(r,a)>.88 and area(r)<area(a)*.69]
        rows=[]
        for i,(t,b,s) in enumerate(recognition):
            if not inside(b,a) or s<.79 or any(inside(b,r) for r in forbid+nested):continue
            x,y,X,Y=box=clip(b,w,h)
            if Y-y<7 or X-x<2.7*(Y-y) or not re.search('[a-zA-Z]{2}',t):continue
            # Restrict recovery to regions composed mostly of paper or a solid
            # ink colour, not a photographic background behind a few letters.
            sample=gray[y:Y:2,x:X:2].ravel()
            if sample.size<30:continue
            hist=np.bincount(sample,minlength=256)
            mode=int(hist.argmax())
            if hist[max(0,mode-13):mode+14].sum()<sample.size*.51 or hist[max(0,mode-46):mode+47].sum()>.965*sample.size:continue
            rows.append((i,t,box,mode))
        if len(rows)<4:continue
        rows.sort(key=lambda r:my(r[2]))
        # Require paper in the margins as well for a small inset. An isolated
        # newspaper photographed on a wall must remain a photograph.
        l,t,r,d=clip(a,w,h)
        field=gray[t:d:5,l:r:5]
        mode=int(np.bincount(field.ravel(),minlength=256).argmax()) if field.size else 128
        ratio=float((cv2.absdiff(field,mode)<17).mean()) if field.size else 0
        full=area(a)>.54*w*h
        if ratio<(.25 if full else .5):continue
        groups=[]
        for item in rows:
            i,t,b,bg=item;z=height(b)
            if len(re.findall(r"[A-Za-z][A-Za-z’'-]+",t))<3 or width(b)<z*6.2:continue
            near=None
            for q in reversed(groups):
                prev=q[-1];c=prev[2]
                if abs(bg-prev[3])>26 or abs(prev[3]-mode)>35:continue
                if not .63*z<=height(c)<=1.53*z or not .67*z<=my(b)-my(c)<=1.85*z:continue
                if abs(b[0]-c[0])>1.52*z and abs(b[2]-c[2])>z*.87:continue
                if min(b[2],c[2])-max(b[0],c[0])<min(width(b),width(c))*.75:continue
                near=q;break
            if near is None:groups.append([item])
            else:near.append(item)
        runs=[]
        for group in groups:
            if len(group)<(3 if full else 4):continue
            txt=' '.join(g[1] for g in group)
            if len(re.findall('[A-Za-z]',txt))<70 or not re.search(r'\b(?:[a-z]{3,}|[A-Z][a-z]+)\b',txt):continue
            if not re.search(r"(?i)\b(?:is|to|was|were|are|on|by|from|they|with|and|that|as|in|the|of|this|a|an|its|at|for|but|had|has|have|it)\b",txt):continue
            if not re.search('[.,!?;:]',txt) and len(group)<6:continue
            runs.append(group)
        if not runs:continue
        for group in runs:
            z=st.median([height(g[2]) for g in group]);box=union([g[2]for g in group])
            recovered.update(g[0]for g in group)
            # A wrapped date, price or percentage may occupy an entire short
            # final line. Only attach it to an unfinished, aligned sentence.
            if not re.search(r'[.?!]["”\x27]?\s*$',group[-1][1]):
                for i,(t,b,s) in enumerate(recognition):
                    if s<.84 or not re.fullmatch(r'[\d$€£%,.:%() /+-]+',t) or not re.search(r'\d',t):continue
                    if not inside(b,a) or any(inside(b,r) for r in forbid+nested):continue
                    if (abs(b[0]-box[0])<z*.85 and -.2*z<=b[1]-box[3]<=.72*z
                        and .68*z<=height(b)<=1.34*z and width(b)<.6*width(box)):
                        recovered.add(i)
            for i,t,b,bg in rows:
                if i in recovered or abs(bg-group[0][3])>22:continue
                # The last short line, lead-in, and headline immediately above.
                if abs(b[0]-box[0])<=1.6*z and -.35*z<=b[1]-box[3]<z and .6*z<height(b)<1.48*z:recovered.add(i)
                if (abs(b[0]-box[0])<1.7*z or box[0]<mx(b)<box[2] or (b[0]<mx(box)<b[2] and width(b)>width(box))) and -.36*z<=box[1]-b[3]<4.8*z and .87*z<height(b)<4.7*z:recovered.add(i)
        # When a mostly-paper page or inset has been mistaken for one image,
        # include remaining well-aligned copy, even if interrupted by a photo.
        if ratio>.69 or full and (ratio>.39 and sum(len(g) for g in runs)>=6):
            em=st.median(height(g[2]) for run in runs for g in run)
            for i,t,b,bg in rows:
                if abs(bg-mode)>19 or not .56*em<height(b)<5*em:continue
                # A short printed label far from every article is usually
                # part of the illustration on a full-bleed page.
                if (t.isupper() and len(t.split())<3 and len(t)<24 and
                    all(min(abs(b[1]-g[-1][2][3]),abs(b[3]-g[0][2][1]))>em*8 for g in runs)):continue
                if any(abs(b[0]-g[0][2][0])<em*1.4 for g in runs) or (abs(mx(b)-mx(a))<width(a)*.08 and height(b)>em*1.15):
                    recovered.add(i)
    return recovered

def protect_reason(t,b,score,kind,images,w,h,rule):
    if any(inside(b,a) for a in rule.get('translate',[])):return ''
    if any(inside(b,a) for a in rule.get('keep',[])):return '选定区域'
    if any(inside(b,a) or overlap(b,a)>.56 for a in images):return '图片与图表'
    if re.fullmatch(r'(the )?new york times[.®]?',t,re.I) and (my(b)<h*.19 or height(b)>w*.015):return '报头标识'
    if re.fullmatch(r'[A-Z]?\s{0,2}\d{1,3}',t) and my(b)<.045*h:return '版号'
    if score<.42:return '低置信度'
    if re.fullmatch(r'[\W\d_]*',t) or (len(t)<=1 and t not in 'AIa'):return '数字与符号'
    if re.fullmatch(r'(?:https?://|www\.)\S+|\S+@\S+\.\w+|(?:[a-z0-9.-]+\.)+(?:com|org|net|edu)(?:/\S*)?',t,flags=re.I):return '网址'
    if re.fullmatch(r'[A-Z]',t) and my(b)<h*.05:return '版号'
    if re.fullmatch(r'[\u3400-\u9fff\d\W]+',t):return '已有中文'
    return ''
def assign(b,anchors):
    best=0; chosen=-1
    for j,(_,a,conf) in enumerate(anchors):
        if not a[1]-3<=my(b)<=a[3]+3:continue
        v=overlap(b,a)
        if v<.42:continue
        score=v+.08*conf+.09*(inside(b,a))+.1*min(1,area(b)/max(1,area(a)))
        if score>best:chosen=j;best=score
    return chosen
def isolate_fields(rows,w,h,base):
    """Do not concatenate a name index into a paragraph, or put a section
    number and label on the final line of the preceding teaser."""
    names=[];sections=[]
    for row in rows:
        t,b=row['t'],row['b']
        if row['conf']<.8:continue
        if (width(b)<.21*w and height(b)<1.32*base and
                re.fullmatch(r"[A-ZÀ-Ž][a-zà-ž’'-]+,\s*[A-ZÀ-Ž][a-zà-ž’'-]+(?: [A-Z]\.)?",t)):
            names.append(row)
        if (b[1]<h*.105 and height(b)<1.3*base and
                re.fullmatch(r'\d{1,2}\s+[A-Z]{3,15}(?: [A-Z]{3,15})?',t)):
            sections.append(row)
    if len(names)>=4:
        for row in names:
            a=row['b']
            across=[r for r in names if abs(my(a)-my(r['b']))<.48*base
                    and .65*base<max(a[0]-r['b'][2],r['b'][0]-a[2])<8*base]
            down=[r for r in names if abs(a[0]-r['b'][0])<.55*base and .72*base<abs(my(a)-my(r['b']))<1.8*base]
            if across and down:row['field']='index'
    if len(sections)>=2:
        for row in sections:row['field']='section'

def coalesce(rows):
    # Read horizontally only on a matching baseline. A full column gutter always wins.
    merged=[]
    for r in sorted(rows,key=lambda r:(r['b'][0],my(r['b']))):
        if r.get('field'):
            merged.append(r);continue
        b=r['b']; cand=None
        for q in reversed(merged):
            if q.get('field'):continue
            a=q['b']; dh=min(height(a),height(b)); gap=max(a[0]-b[2],b[0]-a[2])
            if abs(my(a)-my(b))>dh*.38 or gap<-.8*dh:continue
            if gap>dh*(8 if r['anchor']>=0 and r['anchor']==q['anchor'] else .65):continue
            if min(height(a),height(b))<.53*max(height(a),height(b)):continue
            if q['anchor']!=r['anchor'] and (min(q['anchor'],r['anchor'])>=0 or gap>.12*dh or max(width(a),width(b))>dh*5.5):continue
            cand=q;break
        if cand is None:
            merged.append(r);continue
        q=cand
        if q['b'][0]>b[0]:
            q['t']=r['t']+' '+q['t']
        else:q['t']+=' '+r['t']
        q['b']=union([q['b'],b]);q['ids']+=r['ids'];q['conf']=min(q['conf'],r['conf'])
    return sorted(merged,key=lambda r:(my(r['b']),r['b'][0]))
def byline(t):return bool(re.match(r'^(?:(?:By |BY )[A-ZÀ-Ž]|Written by |Reporting by |This article is by |Photographs? by |Illustrations? by )',t) and len(t)<110)
def nav(t):return bool(re.match(r'^(?:Continued (?:on|from)|From [Pp]age|See [Pp]age|Turn to page)\b',t,re.I))
def continued_display(r,q,block,base):
    """A right-justified deck may start each successive line farther in.

    Require a continued clause, matching type, and a common right edge on
    three or more lines. In particular a nearby credit must stay separate.
    """
    if (not 2<=len(block)<=5 or r['anchor']!=-1 or any(z['anchor']!=-1 for z in block)
            or not q['t'].endswith(',') or not re.match('[a-z]',r['t'])
            or len(r['t'].split())<2 or r.get('field') or q.get('field')):return False
    boxes=[z['b'] for z in block]+[r['b']]
    em=st.median(height(z)for z in boxes)
    if not 1.35*base<em<2.9*base:return False
    if max(z[2]for z in boxes)-min(z[2]for z in boxes)>.28*em:return False
    if min(map(width,boxes))<max(map(width,boxes))*.62:return False
    return (all(abs(height(z)-em)<.19*em for z in boxes) and
            all(.78*em<=my(b)-my(a)<=1.21*em and abs(b[0]-a[0])<=1.14*em
                for a,b in zip(boxes,boxes[1:])))

def same_block(r,q,block,base,anchors,*,continued=True):
    if r.get('field') or q.get('field'):return False
    b=r['b']; a=q['b']
    d=my(b)-my(a); z=(height(b)+height(a))*.5
    if not .52*z<d<1.61*z:return False
    if height(b)/height(a)<.62 or height(a)/height(b)<.62:return False
    t=r['t'];u=q['t']
    if nav(t) or nav(u) or byline(t) or byline(u) and not (t.isupper() or t.startswith(('and ','& ','Jonathan '))):return False
    key=r['anchor'];same=key>=0 and key==q['anchor']
    wide=union([g['b'] for g in block])
    if min(wide[2],b[2])-max(wide[0],b[0])<.37*min(width(wide),width(b)):return False
    if abs(b[0]-wide[0])>max(z*1.7,.38*width(wide)) and not same:return False
    if abs(b[2]-wide[2])>max(z*1.8,.44*width(wide)) and abs(b[0]-wide[0])>z*1.35:return False
    if z<1.35*base and d<1.34*z and re.search(r'\b(?:Mr|Mrs|Ms|Dr|Sen|Rep|Gen|Brig|No|St|Prof|Rev|Gov|Lt|Capt|Col|Jan|Feb|Nov|Dec|Sept|Oct|Aug)\.$',u) and b[0]-wide[0]<.43*base:return True
    if key!=q['anchor'] and q['anchor']>=0 and key>=0:
        if d>z*1.23 or u.endswith(('.','?','!',':','”','"','’')) or b[0]>wide[0]+base*.48 or r['label']!=q['label']:return False
        if abs(height(a)-height(b))>.25*z:return False
        if not u.endswith('-') and not t[:1].islower():return False
    if not same and d>1.33*z:return False
    if not same and key!=q['anchor'] and height(a)>1.23*base and height(b)<1.12*base:return False
    if not same and z>1.35*base and abs(b[0]-a[0])<base*.8 and min(width(a),width(b))>.51*max(width(a),width(b)) and abs(height(b)-height(a))<z*.22 and d<1.24*z and (key==-1 or q['anchor']==-1):return True
    if continued and continued_display(r,q,block,base):return True
    if not same and (z>1.35*base or (u.isupper() and not t.isupper())):return False
    if z<1.33*base and len(block)>=1:
        if u.endswith(('.','?','!','”','"','’')) and (b[0]-wide[0]>base*.5 or a[2]<wide[2]-base*2.8):return False
        if len(block)>=16 and u.endswith(('.','?','!','”','"','’')):return False
    if len(block)>=25:return False
    return True
def make_block(group,base,anchors,w,h,gray):
    boxes=[g['b'] for g in group]
    box=union(boxes)
    med=st.median(map(height,boxes))
    text=join_text([g['t'] for g in group])
    anchor=group[0]['anchor']
    label=group[0]['label']
    n=len(group)
    norm=med/base
    style='body';align='left'
    if label=='header' or (my(box)<.027*h and med<base*1.65):style='running';align='center'
    elif nav(text):style='nav';align='center'
    elif byline(text):style='by';align='center'
    elif 'footnote' in label or label=='figure_title':style='caption'
    elif label=='doc_title' or norm>1.96:style='title';align='center'
    elif (label=='paragraph_title' and norm>.94 and n<=4 and len(text)<160) or norm>1.32 and n<=6:style='sub'
    elif text.isupper() and len(text)<74 and n<=2:style='rubric'
    elif norm<.82:style='small'
    if style in ('caption','small','rubric','body') and (re.search(r'\b(?:FOR |/|VIA |BY )?(?:THE NEW YORK TIMES|REUTERS|GETTY IMAGES|ASSOCIATED PRESS|SHUTTERSTOCK|AGENCE FRANCE-PRESSE)\b',text) and text==text.upper() and len(text)<180):
        style='credit';align='right'
    if style in ('title','sub') and n>1 and max(z[0] for z in boxes)-min(z[0] for z in boxes)>base*.65:align='center'
    if style=='body' and n<=3 and med>base*1.14 and len(text)<110:
        inks=[]
        for x,y,X,Y in boxes:
            roi=gray[y:Y,x:X]
            if roi.size:inks.append(float((roi<120).mean()))
        if inks and st.median(inks)>.23:style='sub'
    frame=list(box)
    if anchor>=0:
        a=anchors[anchor][1]
        if abs(a[0]-box[0])<min(base*1.5,width(box)*.21) and a[0]<box[0] and (style in ('body','caption','sub') or n>1):frame[0]=a[0]
        if abs(a[2]-box[2])<base*2 and a[2]>box[2] and n>1:frame[2]=a[2]
    indent=n>=2 and boxes[0][0]-frame[0]>base*.47 and style=='body'
    return dict(b=frame,lines=boxes,ids=[j for g in group for j in g['ids']],src=text,role=style,align=align,indent=indent,
                conf=round(min(g['conf'] for g in group),4),em=round(med,2),anchor=anchor)
def arrange(img,recognition,layout,rule=None):
    from page_regions import (wordmarks,screenshot_panels,overlay_lines,dark_poster,independent_label,
                              graphic_prefix,margin_headlines,boundary_labels,unanswered_regions)
    rule=rule or {}
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    h,w=gray.shape
    images=[a for k,a,s in layout if k in ('image','chart','table','seal','formula','algorithm','footer_image') and s>=.32 and not any(overlap(a,r)>.45 for r in rule.get('unprotect',[]))]
    images+=rule.get('keep',[])
    screens=screenshot_panels(gray,recognition)+dark_poster(gray,recognition,layout)
    images+=screens
    protected=wordmarks(recognition,layout,w,h)
    anchors=[r for r in layout if r[0] not in ('image','chart','table','number','seal','formula','algorithm')]
    rescued=paper_lines(gray,recognition,layout,rule)|overlay_lines(gray,recognition,layout,rule)
    rescued.update(boundary_labels(gray,recognition,layout,rule))
    entries=[];keep=[]
    for i,(t,b,s) in enumerate(recognition):
        b=clip(b,w,h);t=clean(t)
        key=assign(b,anchors);label=anchors[key][0] if key>=0 else 'unassigned'
        reason=protect_reason(t,b,s,label,images,w,h,rule)
        if reason=='图片与图表' and i in rescued and not any(inside(b,a)for a in screens):
            reason=protect_reason(t,b,s,label,[],w,h,rule)
            if reason=='数字与符号' and re.search(r'\d',t):reason=''
        if reason in ('数字与符号','网址') and key>=0 and height(anchors[key][1])>1.5*height(b) and label=='text' and s>.8:reason=''
        if i in protected and not any(inside(b,a)for a in rule.get('translate',[])):reason=protected[i]
        if not t or area(b)<=0:reason='无效框'
        if reason:keep.append([i,reason]);continue
        entries.append(dict(t=t,b=b,conf=s,anchor=key,label=label,ids=[i]))
    heights=[height(g['b']) for g in entries if width(g['b'])>w*.07 and height(g['b'])<w*.026]
    fallback=[height(g['b']) for g in entries if width(g['b'])>w*.055]
    base=st.median(heights or fallback or [w*.011])
    # Keep edition-specific extra text and its existing frame numbers stable.
    if not rule.get('extra'):isolate_fields(entries,w,h,base)
    groups=[]
    for r in coalesce(entries):
        b=r['b'];best=None;dist=1e9
        for seq in reversed(groups):
            prev=seq[-1];a=prev['b']
            if my(b)-my(a)>max(3*height(b),3*height(a)):continue
            if same_block(r,prev,seq,base,anchors,continued=not rule.get('joins')):
                if (not rule.get('extra') and min(height(a),height(b))>w*.023 and b[1]-a[3]>.31*height(a)
                    and any(prev['anchor']==other[-1]['anchor']==r['anchor']>=0 and
                        a[3]<my(other[-1]['b'])<b[1] and max(a[0],b[0])<mx(other[-1]['b'])<min(a[2],b[2])
                        for other in groups)):continue
                cost=abs(b[0]-a[0])+abs(b[2]-a[2])*.15+(r['anchor']!=prev['anchor'])*w+abs(my(b)-my(a))
                if cost<dist:dist=cost;best=seq
        if best is not None:best.append(r)
        else:groups.append([r])
    blocks=[]
    for seq in groups:
        b=make_block(seq,base,anchors,w,h,gray)
        if (not rule.get('joins') and b['role']in ('title','sub') and len(seq)>=3
                and continued_display(seq[-1],seq[-2],seq[:-1],base)):
            b.update(align='right',continued_display=True)
        if field:=seq[0].get('field'):
            b.update(field=field,b=list(seq[0]['b']),align='left',role='small'if field=='index'else 'rubric')
        if re.fullmatch(r'[\W\d_]*',b['src']):
            keep.extend([i,'数字与符号'] for i in b['ids'])
        else:
            if any(inside(b['b'],z) for z in rule.get('translate',[])):b['overprint']=True
            if rescued.intersection(b['ids']):
                b['overprint']=True
                b['rescued']=True
            blocks.append(b)
    visible=[]
    for block in blocks:
        if not block.get('overprint'):graphic_prefix(block,gray)
        reason=independent_label(block,blocks,images,w,h)
        if reason and not any(inside(block['b'],a)for a in rule.get('translate',[])):
            keep.extend([i,reason] for i in block['ids'])
        else:visible.append(block)
    from weather_tables import promote
    cells,keep=promote(gray,recognition,layout,keep,rule)
    heads,keep=margin_headlines(gray,recognition,layout,visible,keep,rule,base)
    blocks=visible+cells+heads
    blocks.sort(key=lambda c:(c['b'][1],c['b'][0]))
    for j,b in enumerate(blocks):b['id']=j+1
    gaps=unanswered_regions(gray,recognition,layout,images,rule,base)
    return {'size':[w,h],'base':base,'photos':images,'blocks':blocks,'preserved':keep,'raw_count':len(recognition),
            'note':rule.get('note',''),'gaps':gaps}
def arrange_page(work,page,img,mode='small'):
    raw=read(work/mode/f'{page:03}.json')
    lay=read(work/'layout'/f'{page:03}.json')
    if raw['size']!=lay['size'] or raw['size']!=list(img.shape[1::-1]):raise ValueError('底图与文字坐标不匹配')
    items=raw['items']
    if raw.get('restore_spacing'):
        from ocr_spacing import normalize,fix_line_hyphens
        items,fixed=normalize(items,cv2.cvtColor(img,cv2.COLOR_BGR2GRAY),raw.get('native',0))
    rule=file_rules(work,page)
    if (ROOT/'proof'/work.name/f'{page:03}.cells.json').is_file():
        rule=dict(rule,reserved_tables=True)
    result=arrange(img,items,lay['items'],rule)
    if raw.get('restore_spacing'):
        result['ocr_spacing']=fixed
        fix_line_hyphens(result,items)
    check_recognition(result)
    store(work/'frames'/f'{page:03}.json',result)
    return result
if __name__=='__main__':
    import sys
    from scan import fitz,pixels,CACHE,digest
    path=next(ROOT.glob('*.pdf')); work=CACHE/digest(path)[:16]
    with fitz.open(path) as doc:
        for page in list(map(int,sys.argv[1:])) or sorted(int(f.stem) for f in (work/'small').glob('*.json')):
            r=arrange_page(work,page,pixels(doc[page-1]))
            print(page,r['base'],len(r['blocks']),len(r['preserved']),sum(len(b['src'].split()) for b in r['blocks']))
