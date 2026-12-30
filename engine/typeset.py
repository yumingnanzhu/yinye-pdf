"""Compose real, extractable CJK text at the print coordinates of the source."""
from __future__ import annotations
import re, math, statistics, functools, itertools, collections, struct
import spacing
from scan import ROOT,fitz,store,read,cv2,np
from layout import width,height,inter,area,inside,file_rules
from typefaces import DEST,FACES
from editorial import conversation_ids
from facts import CONTACT
FORBID_START=set('！，。？：；、…）》】」』”’〉〕％.,!?:;)]%～·')
FORBID_END=set('《【「『“‘〈（〔([{￥$')
@functools.lru_cache(None)
def font(face):
    return fitz.Font(fontfile=str(DEST/(face+'.ttf')))
@functools.lru_cache(50000)
def glyph(face,c):
    f=font(face);i=ord(c)
    return f.has_glyph(i),f.glyph_advance(i)
def measure(face,t):
    return sum(glyph(face,c)[1] for c in t)
@functools.lru_cache(None)
def vertical_metrics(face):
    """Read the bundled TrueType fonts only. Font-wide bboxes overestimate Noto SC
    while the em square misses comma tails, accented capitals and Latin descenders."""
    raw=(DEST/(face+'.ttf')).read_bytes()
    count=struct.unpack_from('>H',raw,4)[0]
    table={name:offset for name,checksum,offset,size in struct.iter_unpack('>4sIII',raw[12:12+16*count])}
    head=table[b'head']
    em=struct.unpack_from('>H',raw,head+18)[0]
    number=struct.unpack_from('>H',raw,table[b'maxp']+4)[0]
    long_offsets=struct.unpack_from('>h',raw,head+50)[0]
    positions=struct.unpack_from('>'+str(number+1)+('I' if long_offsets else 'H'),raw,table[b'loca'])
    if not long_offsets:positions=[2*x for x in positions]
    boxes=[]
    for start,stop in zip(positions,positions[1:]):
        if start==stop:boxes.append((0,0));continue
        bottom,top=struct.unpack_from('>h2xh',raw,table[b'glyf']+start+4)
        boxes.append((top/em,-bottom/em))
    return boxes
@functools.lru_cache(25000)
def ink(face,text):
    metrics=vertical_metrics(face)
    values=[metrics[glyph(face,c)[0]] for c in text]
    return max(v[0] for v in values),max(v[1] for v in values)
_ATOMS=re.compile(r'(?:[$￥¥£€]?[+-]?\d+(?:[,.，]\d{3})*(?:\.\d+)?(?:[%％]|年|月|日|万亿|亿|万|岁|时|分|秒|倍|°[CF]?)?|[A-Za-z][A-Za-z0-9]*(?:[’\x27.][A-Za-z0-9]+)*|——|……)')
@functools.lru_cache(maxsize=5120)
def atom_edges(t,face):
    """Map breaks inside decimals, date parts and ordinary Latin words to their edges."""
    edges={}
    for m in _ATOMS.finditer(t):
        if m.end()-m.start()<2:continue
        total=measure(face,m[0])
        for j in range(m.start()+1,m.end()):
            edges[j]=(m.start(),total)
    return edges
_DATES=re.compile(r'(?:\d{4}年)?(?:1[0-2]|0?[1-9])月(?:[12]\d|3[01]|0?[1-9])日|'
                  r'\d{4}年(?:1[0-2]|0?[1-9])月|(?<!\d)(?:[01]?\d|2[0-3])[:：][0-5]\d(?:[:：][0-5]\d)?|'
                  r'(?<!\d)\d{1,2}时\d{1,2}分|(?<!\d)\d+(?:\.\d+)?(?:万亿|亿|万)?(?:美元|欧元|英镑|日元|港元|元人民币|个百分点|个基点|千卡|公里|英里|英尺|海里|摄氏度|华氏度)')
@functools.lru_cache(maxsize=4096)
def group_edges(t,face):
    """Prefer unbroken contact details and dates. Give long ones back to the
    ordinary decimal/word rules when they cannot fit the current column."""
    edges={}
    for regex,limit in ((_DATES,.77),(CONTACT,1.)):
        for m in regex.finditer(t):
            total=measure(face,m[0])
            for j in range(m.start()+1,m.end()):
                edges[j]=m.start(),total,limit
    return edges
def flow(t,face,cap,indent=0):
    rows=[]
    start=0
    atoms=atom_edges(t,face)
    spans=group_edges(t,face)
    while start<len(t):
        n=start;wid=0;lim=cap-(indent if not rows else 0)
        while n<len(t):
            adv=glyph(face,t[n])[1]
            if wid+adv>lim+.0001:break
            wid+=adv;n+=1
        if n<=start:n=start+1
        if n<len(t) and n>start+1:
            while n>start+1:
                if t[n] in FORBID_START or t[n-1] in FORBID_END:
                    n-=1;continue
                if n in spans:
                    k,total,limit=spans[n]
                    if k>start and total<=limit*cap+.0001:
                        n=k;continue
                if n in atoms:
                    k,total=atoms[n]
                    # A long URL or serial is allowed to wrap if it cannot fit a full line.
                    if k>start and total<=cap+.0001:
                        n=k;continue
                break
        a=t[start:n].strip()
        if a:rows.append(a)
        start=n
        while start<len(t) and t[start].isspace():start+=1
    return rows
def short_ending(row):
    return len(re.findall(r'[A-Za-z0-9\u3400-\u9fff]',row))<2 and len(row)<6

def rebalance_end(t,rows,face,cap,indent):
    """Keep a single Chinese character and its punctuation off a line of their own.

    Use the exact source string to preserve Latin spaces. Move at most a
    short phrase and decline breaks through a date, word or contact address.
    """
    if len(rows)<2 or not short_ending(rows[-1]):return rows
    start=last=0
    for r in rows:
        while start<len(t) and t[start].isspace():start+=1
        if not t.startswith(r,start):return rows
        if start+len(r)==len(t):break
        last=start
        start+=len(r)
    if start+len(rows[-1])!=len(t) or start<=0:return rows
    atoms=atom_edges(t,face);spans=group_edges(t,face)
    available=cap-(indent if len(rows)==2 else 0)
    original=measure(face,rows[-2]);choices=[]
    for cut in range(start-1,max(last,start-7),-1):
        a=t[last:cut].strip();b=t[cut:].strip()
        if not a or not b or short_ending(a) or short_ending(b):continue
        if cut in atoms or cut in spans or b[0]in FORBID_START or a[-1]in FORBID_END:continue
        first=measure(face,a);end=measure(face,b)
        if first<min(original*.69,available*.60) or first>available+.0001 or end>cap+.0001:continue
        # One natural phrasing break is worth a little extra tracking.
        ragged=max(0,available-first-.15*(len(a)-1))
        penalty=ragged*1.55+abs(end-min(cap/2,4.1))*.52
        if a[-1]in '，。！？；、：':penalty-=.78
        if b[0]in '的了着过':penalty+=.48
        choices.append((penalty,a,b))
    if not choices:return rows
    _,a,b=min(choices)
    return rows[:-2]+[a,b]

def choose(b,base,framebox):
    t=b['zh'].strip();role=b['role'];w=width(framebox);h=height(framebox)
    head=b.get('heading_lines',0)
    if 0<head<len(b['lines']) and '\n' in t and h>base*1.8:
        label,body=t.split('\n',1)
        cut=(b['lines'][head-1][3]+b['lines'][head][1])/2
        l,y,r,Y=framebox
        if y+.4*base<cut<Y-.5*base:
            title=dict(b,zh=label,lines=b['lines'][:head],face='Strong',align=b.get('align','left'),indent=False,role='sub',heading_lines=0)
            rest=dict(b,zh=body,lines=b['lines'][head:],heading_lines=0)
            return choose(title,base,[l,y,r,cut-.5])+choose(rest,base,[l,cut+.5,r,Y])
    tail=b.get('tail_lines',0)
    if 0<tail<len(b['lines']) and '\n' in t and h>base*1.8:
        top,footer=t.rsplit('\n',1)
        cut=(b['lines'][-tail-1][3]+b['lines'][-tail][1])/2
        l,y,r,Y=framebox
        if y+.5*base<cut<Y-.4*base:
            main=dict(b,zh=top,lines=b['lines'][:-tail],tail_lines=0)
            sub=dict(b,zh=footer,role='small',lines=b['lines'][-tail:],indent=False,em=statistics.median(height(g)for g in b['lines'][-tail:]),face='Hei',tail_lines=0)
            if CONTACT.fullmatch(footer.strip()):
                # Keep a stand-alone address at the bottom of a notice on
                # one line if a legible size will fit. Do not shorten a URL.
                natural=measure('Hei',footer.strip())
                if natural and w/natural>=max(9,base*.58):
                    sub['scale']=min(sub.get('scale',1),w/natural/(sub['em']*.9*1.035))
            return choose(main,base,[l,y,r,cut-1])+choose(sub,base,[l,cut+1,r,Y])
    lead=b.get('question_lines',0)
    end=t.find('？')
    if lead and 0<end<len(t)-2 and 0<lead<len(b['lines']) and h>base*1.55:
        cut=(b['lines'][lead-1][3]+b['lines'][lead][1])/2
        l,y,r,Y=framebox
        if y+.45*base<cut<Y-.45*base:
            heading=dict(b,zh=t[:end+1],lines=b['lines'][:lead],indent=False,face='Strong',question_lines=0)
            answer=dict(b,zh=t[end+1:].lstrip(),lines=b['lines'][lead:],indent=False,face='Song',question_lines=0)
            return choose(heading,base,[l,y,r,cut-.3])+choose(answer,base,[l,cut+.3,r,Y])
    if b.get('drop') and len(t)>1 and w>5*base and h>2.3*base:
        # Align the large initial at the top of the original drop-cap area.
        unit=min(h*.63,base*2.36,w*.18)
        left,top,right,bottom=framebox
        tail=choose(dict(b,drop=False,zh=t[1:],indent=False),base,[left+unit+base*.19,top,right,bottom])
        return [[t[0],left,top+.89*unit,unit,'Strong',0,unit]]+tail
    forced=[q.strip() for q in t.split('\n') if q.strip()] if '\n' in t else []
    t=t.replace('\n','')
    nsrc=len(b['lines']) or 1
    strong=role in ('title','sub')
    face='Strong' if strong else 'Hei' if role in ('nav','by','running','rubric','credit') else 'Song'
    if b.get('face') in FACES:face=b['face']
    h0=b['em']
    if role=='body':
        pitch=h/nsrc
        target=min(base*1.02,max(base*.82,pitch*.93)) if nsrc>1 else min(base*.99,h0*.94)
    elif strong:target=min(h*.94,max(h0*.96,h/nsrc*.93))
    elif role in ('credit','by','nav','running'):target=h0*.85
    else:target=h0*.9
    tar=target*float(b.get('scale',1))
    indent=1.18 if b.get('indent') and w>tar*6 else 0
    # The top line may start to the right of an inset label. Its offset is in
    # source pixels and stays fixed while the font size is being fitted.
    inset=b.get('inset',0)
    def first(size):return inset/size if inset else indent
    # Keep a line within its column even if the translation expands.
    full=measure(face,t)
    capheight=1.055 if strong else 1.105 if role=='body' else 1.075
    maxrows=max(1,math.ceil(h/max(3,tar*.56)))
    def get_rows(size):
        if not forced:return flow(t,face,w/size,first(size))
        return [line for index,part in enumerate(forced) for line in flow(part,face,w/size,0 if index else first(size))]
    def fits(size):
        if size>w or (size*.99>h):return False
        nmax=math.floor((h/size-.985)/capheight+1.000001)
        if nmax*w/size+.01<full+first(size):return False
        return len(get_rows(size))<=nmax
    left=min(1.,w/(full+indent+1),h*.49);right=min(tar*1.035,h*1.005,w*.999)
    if strong or role in ('by','running','rubric'):
        # In a narrow display column give English names room before balancing.
        # Very long URLs/identifiers can still wrap instead of shrinking a whole title.
        widest=max((measure(face,m[0]) for m in _ATOMS.finditer(t)),default=0.)
        if widest and w/(widest+indent)>=right*.72:right=min(right,w/(widest+indent))
    if fits(right):left=right
    else:
        for _ in range(12):
            mid=(left+right)/2
            if fits(mid):left=mid
            else:right=mid
    size=left
    rows=get_rows(size)
    if forced:
        limit=min(w/(max(measure(face,r) for r in forced)+indent),h/(.99+(len(forced)-1)*capheight))
        if limit>(.58 if strong else .81)*size:
            size=min(tar*1.04,limit)
            rows=forced
            if (strong or role=='by') and not b.get('align'):b['align']='center'
        # A user newline is always a paragraph break. Long paragraphs can
        # occupy multiple rows without running the next paragraph into them.
    elif (strong or role in ('by','running')) and len(rows)>1:
        # Balance short headline lines, including punctuation, without changing the count.
        count=len(rows);low=max(full/count,min(widest,w/size));high=w/size
        for _ in range(9):
            cap=(low+high)/2
            trial=flow(t,face,cap)
            if len(trial)<=count:high=cap;rows=trial
            else:low=cap
    elif role in ('body','caption') and len(rows)>1 and measure(face,rows[-1])<3.2 and full>6:
        # Avoid a one-character last line by gently rebalancing earlier lines.
        for ratio in (1.025,1.05,1.08,1.11):
            trial=flow(t,face,w/size/ratio,first(size))
            if len(trial)==len(rows):rows=trial
            if measure(face,rows[-1])>=3.2:break
    elif role=='body' and len(rows)>1 and len(rows)<nsrc and full>10:
        # Spread shorter Chinese across the available depth, no blank last third of a column.
        count=min(nsrc,math.floor((h/size-.985)/capheight+1.0001))
        if count>len(rows):
            trial=flow(t,face,w/size/1.075,first(size))
            if len(rows)<len(trial)<=count:
                if b.get('_legacy_wrap') or not short_ending(trial[-1]):rows=trial
                elif h/size>1.5+(len(rows)-1)*1.58:
                    # The shorter setting would leave a visible gap between
                    # paragraphs. Keep the depth if the ending can be repaired.
                    trial=rebalance_end(t,trial,face,w/size,first(size))
                    if not short_ending(trial[-1]):rows=trial
    if not b.get('_legacy_wrap') and not forced and role in ('body','caption','small','title','sub') and not b.get('auto_cell'):
        rows=rebalance_end(t,rows,face,w/size,first(size))
    n=len(rows)
    rows_ink=[ink(face,text) for text in rows]
    top=max(.868,rows_ink[0][0]+.012)
    bottom=max(.103,rows_ink[-1][1]+.012)
    step=max([capheight]+[a[1]+b[0]+.024 for a,b in zip(rows_ink,rows_ink[1:])])
    size=min(size,h/(top+bottom+(n-1)*step))
    spacing=min((h-(top+bottom)*size)/(n-1),size*(1.58 if not strong else 1.45)) if n>1 else 0
    slack=max(0,h-size*(top+bottom)-(n-1)*spacing)
    baseline=framebox[1]+size*top+slack*.5
    result=[]
    for i,row in enumerate(rows):
        pad=first(size)*size if i==0 else 0
        span=w-pad
        length=measure(face,row)*size
        spare=max(0,span-length)
        align=b.get('align','left')
        justify=role in ('body','caption','small') and (i<n-1 or (b.get('chain') and b['id']!=b['chain'][-1]))
        tracking=min(spare/max(1,len(row)-1),size*(.16 if justify else .135 if strong else .028 if role=='body' else .045))
        if len(row)==1:tracking=0
        length+=tracking*(len(row)-1)
        x=framebox[0]+pad
        if align=='center':x+=(span-length)/2
        elif align=='right':x+=span-length
        y=baseline+i*spacing
        result.append([row,round(x,3),round(y,3),round(size,4),face,round(tracking,4),round(length,3)])
    return result
def clean_text(text):
    t=text.replace('\u00ad','').replace('\u200b','').replace('\u2060','').replace('\uFEFF','')
    return '\n'.join(' '.join(line.split()) for line in t.splitlines() if line.strip()).translate(str.maketrans({'‐':'-','‑':'-','‒':'–','…':'…','‧':'·','・':'·','⁠':'',' ':' ',' ':' ',' ':' ','':'苹果','✓':'√','✕':'×','ﬁ':'fi','ﬂ':'fl','➔':'→','‖':'Ⅱ'}))
def bounds(b,others,photos,w,h):
    # OCR rectangles can overlap by the ascenders of two rows. Split the overlap in half.
    x,y,X,Y=b['b'];m=b['em'];L,T,R,B=x,y,X,Y
    for q in others:
        if q is b:continue
        a=q['b'];l,t,r,d=a
        if r<=x or X<=l or d<=y or Y<=t:continue
        if min(r,X)-max(x,l)>.4*min(X-x,r-l):
            if y<t<Y<d and Y-t<m*.74:B=min(B,(t+Y)*.5)
            if t<y<d<Y and d-y<m*.74:T=max(T,(y+d)*.5)
        if min(Y,d)-max(t,y)>.4*min(Y-y,d-t):
            if x<l<X<r and X-l<m*.7:R=min(R,(X+l)*.5)
            if l<x<r<X and r-x<m*.7:L=max(L,(x+r)*.5)
    # Body text can wrap around a cut-out figure. Its bounding rectangle
    # includes some pixels outside the line ends actually used for print.
    # Use the shared column over the lines beside the figure; retain the
    # original line masks so no source glyphs survive at the wider edge.
    if (b.get('rescued') and b.get('overprint') and b['role']=='body'
            and not (b.get('manual') or b.get('reviewed')) and len(b['lines'])>=3):
        before=L,R
        for l,t,r,d in photos:
            if not (x<l<X<=r or l<=x<r<X):continue
            rows=[q for q in b['lines'] if min(q[3],d)-max(q[1],t)>.45*height(q)]
            if len(rows)<2:continue
            usable=[q for q in rows if width(q)>=.60*(X-x)]
            if len(usable)<2:continue
            if x<l<X<=r and min(q[2]for q in usable)>l:
                R=min(R,min(q[2]for q in usable))
            if l<=x<r<X and max(q[0]for q in usable)<r:
                L=max(L,max(q[0]for q in usable))
        if R-L<.53*(X-x):
            L,R=before
    if not b.get('overprint'):
        for a in photos:
            l,t,r,d=a
            if r<=x or X<=l or d<=y or Y<=t:continue
            if min(r,X)-max(x,l)>.3*(X-x):
                if y<t<Y<=d and t-y>.5*(Y-y):B=min(B,t)
                if t<=y<d<Y and Y-d>.5*(Y-y):T=max(T,d)
            if min(d,Y)-max(y,t)>.5*(Y-y):
                if x<l<X<=r and l-x>.5*(X-x):R=min(R,l)
                if l<=x<r<X and X-r>.5*(X-x):L=max(L,r)
    return [max(0,L+.5),max(0,T+.23),min(w,R-.5),min(h,B-.23)]
def scan_style(img,b,base):
    """Distinguish heavier print from column text, including mixed-weight interview Q and A."""
    if b.get('face') or b.get('inverse') or b.get('manual') or not b.get('lines'):return
    x,y,X,Y=b['lines'][0]
    piece=img[y:Y,x:X]
    if not piece.size:return
    if b['role'] in ('title','sub','rubric','running','nav') and not b.get('color'):
        sample=piece[::max(1,(Y-y)//65),::max(1,(X-x)//300)].astype(np.float32).reshape(-1,3)
        color=sample[(sample.mean(1)<178)&(sample.max(1)-sample.min(1)>54)]
        if len(color)>.045*len(sample) and (sample.min(1)>210).mean()>.45:
            b['color']=list(map(int,np.median(color,axis=0)[::-1]))
    if b['role']!='body' or len(b['src'])>2000 or len(b['lines'])<1 or '\n' in b.get('zh',''):return
    def weight(line):
        x,y,X,Y=line
        if Y-y<11 or X-x<16 or X-x>180*(Y-y):return False
        a=cv2.cvtColor(img[y:Y,x:X],cv2.COLOR_BGR2GRAY)
        if a.shape[0]<19 or a.shape[0]>24:
            a=cv2.resize(a,(max(1,int(a.shape[1]*22/a.shape[0])),22),interpolation=cv2.INTER_AREA)
        ink=(a<154).astype(np.uint8)
        density=ink.mean()
        if density<.216 or density>.46:return False
        dist=cv2.distanceTransform(ink,cv2.DIST_L2,3)
        return np.count_nonzero(dist>1.5)>np.count_nonzero(ink)*.094
    if not weight(b['lines'][0]):return
    lead=1
    for box in b['lines'][1:]:
        if not weight(box):break
        lead+=1
    if lead==len(b['lines']):b['face']='Strong'
    elif '?' in b['src'] and '？' in b['zh'] and .35<((b['zh'].index('？')+1)/len(b['zh']))/(lead/len(b['lines']))<1.86:
        b['question_lines']=lead
def ink_boxes(runs):
    for row,x,y,size,face,_,length in runs:
        ascent,descent=ink(face,row)
        yield [x,y-ascent*size,x+length,y+descent*size],size

def overlap_ink(a,s,b,t):
    box=inter(a,b)
    return width(box)>.17*min(s,t) and height(box)>.08*min(s,t)

def wrap_insets(b,base,small,photos):
    """Keep short labels inside a larger OCR envelope in their original place.
    Only reflow text when the actual glyphs would overlap. Never change source
    lines, masking, translation order or the copy of the neighbouring label.
    """
    f=b['frame'];x,y,X,Y=f
    nearby=[q for q in small if area(inter(f,q['frame']))>0]
    if not nearby:return
    obstacles=[(box,size,q)for q in nearby for box,size in ink_boxes(q['runs'])]
    def hits(runs):
        return [q for a,s in ink_boxes(runs)for box,t,q in obstacles if overlap_ink(a,s,box,t)]
    blocked=hits(b['runs'])
    if not blocked:return
    options=[]
    def offer(runs,key,prefer=0):
        if not runs or hits(runs):return
        if ''.join(z[0]for z in runs).replace(' ','')!=''.join(b['zh'].split()):return
        if any(r[0][0] in FORBID_START for r in runs[1:]):return
        for box,s in ink_boxes(runs):
            if area(inter(box,f))<.997*area(box):return
            if not b.get('overprint') and any(area(inter(box,p))>max(3,area(box)*.02)for p in photos):return
        size=min(r[3]for r in runs)
        if size<.52*min(r[3]for r in b['runs']):return
        options.append((size*(1+prefer),key,runs))
    top=min(q['frame'][1]for q in blocked)-1
    end=max(q['frame'][3]for q in blocked)+1
    right=max(q['frame'][2]for q in blocked)+1
    lines=b['lines']
    if (len(lines)>1 and b['role'] in ('body','caption','small') and '\n' not in b['zh']
        and lines[0][0]>=right and X-lines[0][0]>3*b['em'] and end<=lines[1][1]+1):
        offer(choose(dict(b,inset=lines[0][0]-x,indent=False),base,f),'around',.09)
    for band in ([x,y,X,top],[x,end,X,Y]):
        if height(band)>=height(f)*.48:
            offer(choose(dict(b),base,band),'band')
    # A separate strapline may sit between two display lines. Prefer natural
    # punctuation near the original break, never split a contact or a number.
    if (b['role'] in ('title','sub') and min(top-y,Y-end)>.48*b['em']
        and len(lines)>1 and '\n' not in b['zh'] and not b.get('drop')):
        up=[a for a in lines if a[1]+a[3]<top+end]
        down=lines[len(up):]
        if up and down:
            text=b['zh'];face=b['runs'][0][4]
            target=measure(face,text)*sum(map(width,up))/max(1,sum(map(width,lines)))
            safe=[i for i in range(1,len(text)) if i not in atom_edges(text,face)
                  and i not in group_edges(text,face) and text[i] not in FORBID_START
                  and text[i-1] not in FORBID_END and text[:i].strip() and text[i:].strip()]
            for i in sorted(safe,key=lambda j:abs(measure(face,text[:j])-target))[:6]:
                a=choose(dict(b,zh=text[:i],lines=up),base,[x,y,X,top])
                c=choose(dict(b,zh=text[i:],lines=down,indent=False),base,[x,end,X,Y])
                offer(a+c,'split',.14 if text[i-1] in '。；，、：！？ ' else .06)
    if options:
        _,b['wrap'],b['runs']=max(options,key=lambda z:z[0])

def line_room(b,f,frame,img):
    """Use clear paper after a short last line, within its own column.

    Keep the OCR and erase rectangles untouched. Two aligned paragraphs must
    support the new edge, otherwise permit at most one and a half em. Never
    cross a printed rule, a photo, a coloured background or another text box.
    """
    if (img is None or b['role']!='body' or len(b['lines'])!=1 or b.get('align','left')!='left'
        or any(b.get(k) for k in ('inverse','manual','overprint','reviewed','drop','addition'))
        or '\n' in b['zh']):return f
    x,y,X,Y=f;base=frame['base']
    if height(f)<base*.71 or width(f)>base*23:return f
    edge=min(frame['size'][0]-1, X+base*5)
    aligned=[]
    for q in frame['blocks']:
        if q is b:continue
        l,t,r,d=q['b']
        if t<Y and d>y and r>X:edge=min(edge,l-.22*base)
        if (q['role']=='body' and abs(l-x)<.75*base and min(abs(t-Y),abs(d-y))<12*base
            and r>X and len(q['lines'])>=2):aligned.append(r)
    for l,t,r,d in frame['photos']+frame.get('preserve_boxes',[]):
        if t<Y+1 and d>y-1 and r>X:edge=min(edge,l-.24*base)
    edge=min(edge,(sorted(aligned)[-2]-.5 if len(aligned)>=2 else X+1.5*base))
    if edge<X+.2*base:return f
    start=math.ceil(X)
    paper=img[max(0,int(y)):math.ceil(Y),start:math.ceil(edge)]
    if not paper.size:return f
    # Speckles may reduce expansion. They must never cause us to paint over ink.
    dark=np.flatnonzero((paper<221).any(axis=(0,2)))
    if len(dark):edge=min(edge,start+int(dark[0])-.18*base)
    return [x,y,edge,Y] if edge>X+.18*base else f

def inline_weight(b,img):
    """Place a short heavy lead-in and the following prose on one baseline.

    Require separate evidence in the source pixels and in the translation.
    Do not guess where a translated name ends. Keep the continuation's
    width, font, indent, coordinates and extraction order unchanged.
    """
    if (b['role'] not in ('body','caption') or not b.get('runs') or not b.get('lines')
            or any(b.get(k) for k in ('face','inverse','overprint','manual','addition','wrap',
                                        'drop','question_lines','heading_lines','auto_cell','table_label'))):return
    text,x,base,size,face,tracking,extent=b['runs'][0]
    if face!='Song' or len(text)<6:return
    match=re.match(r'^([\u3400-\u9fff·]{2,11})(?=[ ：　].{2})',text)
    if not match:return
    from ocr_spacing import lead_extent
    l,t,r,d=b['lines'][0]
    line=img[t:d,l:r]
    if not line.size:return
    label=lead_extent(cv2.cvtColor(line,cv2.COLOR_BGR2GRAY))
    if not label:return
    left=match[1];right=text[len(left):]
    emphasis='Strong' if '·' in left else 'Hei'
    if any(not glyph(emphasis,c)[0]for c in left):return
    # Use the original run advance, including the space on its right.
    first=measure(face,left)*size+tracking*(len(left)-1)
    after=x+first+tracking
    adjust=(first-measure(emphasis,left)*size)/(len(left)-1)
    asc,desc=ink(emphasis,left)
    if not (-.01*size<=adjust<=.17*size and
            base-size*asc>=b['frame'][1]-.1 and base+size*desc<=b['frame'][3]+.1):return
    if len(b['runs'])>1:
        next_row=b['runs'][1]
        if base+size*desc+.01*size>next_row[2]-ink(next_row[4],next_row[0])[0]*next_row[3]:return
    b['runs'][:1]=[[left,x,base,size,emphasis,round(adjust,4),round(first,3)],
                   [right,round(after,3),base,size,face,tracking,round(extent-first-tracking,3)]]
    b['inline_label']=dict(text=left,words=label[0],end=l+label[1])

def compose(frame,img=None):
    w,h=frame['size'];base=frame['base'];blocks=frame['blocks']
    chat=conversation_ids(blocks,base)
    for b in blocks:
        b.pop('tracking_applied',None)
        b['flags']=list(dict.fromkeys(b.get('flags',[])))
        if b.get('retain'):b['runs']=[];continue
        b['zh']=clean_text(b['zh'])
        if not b['zh']:raise ValueError('空译文 '+str(b['id']))
        if chat and (b['id'] in chat or re.search(r'(?i)^(?:iOS Messages|iMessage|Snapchat|WhatsApp|Telegram)\b',b['src'])):
            if b['role']=='sub' and b['id'] in chat:b['role']='body'
            if not b.get('face'):b['face']='Sans'
        if img is not None:scan_style(img,b,base)
        if not frame.get('balance_ends',True):b['_legacy_wrap']=True
        f=bounds(b,blocks,frame['photos'],w,h)
        if min(width(f),height(f))<1:raise ValueError('无效排版区域 '+str(b['id']))
        b['frame']=f
        b.pop('wrap',None)
        b.pop('extended',None)
        b['runs']=choose(b,base,f)
        if b['runs'][0][3]<base*.635:
            wide=line_room(b,f,frame,img)
            if wide!=f:
                trial=choose(dict(b),base,wide)
                if trial[0][3]>b['runs'][0][3]*1.04 and all(z[0][0] not in FORBID_START for z in trial[1:]):
                    b.update(runs=trial,frame=wide,extended=True)
    placed=[]
    for b in sorted((b for b in blocks if b['runs']),key=lambda b:area(b['frame'])):
        wrap_insets(b,base,placed,frame['photos'])
        b.pop('_legacy_wrap',None)
        b.pop('inline_label',None)
        if img is not None and frame.get('inline_labels',True):inline_weight(b,img)
        placed.append(b)
        runs=b['runs']
        if ''.join(t[0] for t in runs).replace(' ','')!=''.join(b['zh'].split()):raise ValueError('排版漏字')
        if b['role']=='body' and runs[0][3]<base*.635:b['flags'].append('字号偏小')
        if any(z[0][0] in FORBID_START for z in runs[1:]):b['flags'].append('行首标点')
    if frame.get('optical_spacing',True):
        from linebreaks import refine
        for b in blocks:
            forced=refine(b)
            spacing.apply(b,forced)
    return frame
def stream(doc,page,text):
    n=doc.get_new_xref()
    doc.update_object(n,'<<>>')
    doc.update_stream(n,text.encode('ascii'))
    doc.xref_set_key(page.xref,'Contents','['+' '.join(f'{i} 0 R' for i in page.get_contents()+[n])+']')
def paint(page,frame):
    w,h=frame['size'];sx=page.rect.width/w;sy=page.rect.height/h
    used={run[4] for b in frame['blocks'] for run in b['runs']}
    for face in used:page.insert_font(fontname=face,fontfile=str(DEST/(face+'.ttf')))
    missing=set()
    chunks=['q','BT']
    for b in frame['blocks']:
        if not b['runs']:continue
        color=1 if b.get('inverse') else .225 if b['role']=='credit' else .077 if b['role'] in ('body','caption','small') else .035
        if b.get('color') and not b.get('inverse'):chunks.append(' '.join(f'{x/255:.4f}' for x in b['color'])+' rg')
        else:chunks.append(f'{color} g')
        for j,(row,x,y,size,face,tracking,length) in enumerate(b['runs']):
            glyphs=[]
            for c in row:
                code=glyph(face,c)[0]
                if not code:
                    missing.add(c);b['flags'].append('字形缺失 '+c)
                    code=glyph(face,'？')[0]
                glyphs.append(f'{code:04x}')
            show=spacing.command(glyphs,b.get('tracking_applied',{}).get(str(j)))
            chunks.append(f'/{face} {size*sy:.4f} Tf {tracking*sy:.5f} Tc {sx/sy:.7f} 0 0 1 {x*sx:.3f} {(h-y)*sy:.3f} Tm {show}')
    chunks.extend(['ET','Q'])
    stream(page.parent,page,'\n'.join(chunks))
    return ''.join(sorted(missing))
def table_labels(frame,work,p):
    """Promote only proofed cells inside a protected table. Never repaint its values.

    A recognition box can contain both label and number. The erase rectangle
    covers just the letters, not the entire OCR box. The page and the ordered
    list of source text and coordinates must still match the proof.
    """
    path=ROOT/'proof'/work.name/f'{p:03}.cells.json'
    if not path.is_file():return
    import hashlib,json
    data=read(path)
    mode=frame.get('mode','small')
    raw=work/mode/f'{p:03}.json'
    if data['size']!=frame['size'] or mode!=data['mode'] or not raw.exists():return
    items=read(raw)['items']
    token=hashlib.sha256(json.dumps([r[:2] for r in items],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    preserved=dict(frame['preserved'])
    take=[k for cell in data['cells'] for k in cell['ids']]
    if data['digest']!=token or any(k not in preserved for k in take) or len(take)!=len(set(take)):
        frame['note']=(frame.get('note','')+' 表格结构已变化，保留原表。').strip()
        return
    blocks=frame['blocks']
    for cell in data['cells']:
        for idx in cell['ids']:del preserved[idx]
        b=cell['b']
        blocks.append(dict(id=len(blocks)+1,b=b,src=cell['src'],zh=cell['zh'],ids=cell['ids'],
                           face=cell.get('face','Sans'),role='small',em=cell.get('em',14.8),
                           lines=cell.get('lines',[b]),align=cell.get('align','left'),
                           overprint=True,table_label=True,indent=False,conf=1,flags=[],reviewed=True))
    frame['preserved']=[[k,v] for k,v in preserved.items()]
    frame['note']=data.get('note',frame.get('note',''))
def review(frame,work,p,personal=True):
    rule=file_rules(work,p)
    blocks=frame['blocks']
    for add in rule.get('extra',[]):
        b=add['b']
        blocks.append({**dict(id=len(blocks)+1,addition=True,em=height(b)*.94,lines=[],ids=[],align='center',conf=1,indent=False,flags=[]),**add})
    table_labels(frame,work,p)
    notes=ROOT/'proof'/work.name/f'{p:03}.json'
    edits=read(notes) if notes.is_file() else {}
    custom=work/'edits'/f'{p:03}.json'
    if personal and custom.is_file():edits.update(read(custom))
    for idx,entry in edits.items():
        if isinstance(entry,dict) and entry.get('manual'):
            box=entry['b']
            for old in blocks:
                if area(inter(box,old['b']))>area(old['b'])*.63:
                    old['retain']=True;old['covered']=True
            blocks.append(dict(id=int(idx),em=min(height(box),frame['base']*1.08),lines=[box],ids=[],align=entry.get('align','left'),conf=1,indent=False,flags=[],role='body',src=entry['src'],manual=True,b=box,overprint=True))
    for b in blocks:
        e={} if b.get('table_label') else edits.get(b['src'],{})
        if isinstance(e,str):e={'zh':e}
        personal_edit=edits.get(str(b['id']))
        if personal_edit:
            if isinstance(personal_edit,str):personal_edit={'zh':personal_edit}
            if personal_edit.get('original',b['src'])==b['src']:e={**e,**personal_edit}
            else:b.setdefault('flags',[]).append('原文已变化')
        if not e:continue
        if e.get('original') and e['original']!=b['src']:
            b['flags'].append('原文已变化');continue
        for k in ['role','align','face','indent','zh','retain','scale','b','lines','overprint','drop','blend','inverse','em','color','question_lines','transcript','tail_lines','heading_lines','proof_edges']:
            if k in e:b[k]=e[k]
        if 'zh' in e or e.get('retain'):b['flags']=[];b['reviewed']=True
    return frame
